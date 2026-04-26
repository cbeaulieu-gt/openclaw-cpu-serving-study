"""Aggregate baseline JSONL into a human-readable markdown summary.

Reads ``docs/perf-logs/baseline-runs.jsonl``, drops warmup rows
(``is_warmup: true``), and writes a markdown summary to
``docs/perf-logs/baseline-summary.md``.

Computations
------------
For each task in {t1, t2, t3}:

1. Per-task per-session speed/memory stats (Session 1 and Session 2
   separately):

   - Metrics: ``runtime_ms``, ``decode_tps``, ``peak_rss_mib``,
     ``prefill_ms``
   - Aggregates: median, min, max

2. Per-task combined correctness rollups (both sessions pooled):

   - **Test-case pass rate (primary):**
     ``sum(tests_passed) / sum(tests_total) * 100``
   - **Full-pass rate (secondary):**
     ``count(functional_score == 30.0) / count(runs) * 100``
   - Per-session breakdown included as a footnote table.

3. Determinism deltas:

   - For each metric in {runtime_ms, decode_tps, peak_rss_mib}:
     ``abs(S1_median - S2_median) / S1_median * 100``
   - Reported as a percentage; not judged (interpretation left to
     the write-up).

Usage
-----
    uv run python scripts/aggregate_baseline.py
    uv run python scripts/aggregate_baseline.py \\
        --input path/to/runs.jsonl \\
        --output path/to/summary.md
"""

from __future__ import annotations

import argparse
import json
import statistics
from datetime import date
from pathlib import Path
from typing import Any


# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------

Row = dict[str, Any]

SPEED_METRICS = ["runtime_ms", "decode_tps", "peak_rss_mib", "prefill_ms"]
DELTA_METRICS = ["runtime_ms", "decode_tps", "peak_rss_mib"]
TASKS = ["t1", "t2", "t3"]
SESSIONS = [1, 2]


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------


def load_measurement_rows(input_path: Path) -> list[Row]:
    """Read and filter the JSONL to non-warmup rows only.

    Args:
        input_path: Path to the baseline JSONL file.

    Returns:
        List of row dicts with ``is_warmup`` false.

    Raises:
        FileNotFoundError: If ``input_path`` does not exist.
        json.JSONDecodeError: If any line is malformed JSON.
    """
    rows: list[Row] = []
    with input_path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            if not row.get("is_warmup", False):
                rows.append(row)
    return rows


# ---------------------------------------------------------------------------
# Aggregation helpers
# ---------------------------------------------------------------------------


def _rows_for(
    rows: list[Row],
    task: str,
    session: int | None = None,
) -> list[Row]:
    """Filter rows by task and optionally session.

    Args:
        rows: All measurement rows (warmup already dropped).
        task: Task identifier, e.g. ``"t1"``.
        session: Session number (1 or 2). If None, both sessions are
            returned.

    Returns:
        Filtered list of rows.
    """
    result = [r for r in rows if r["task"] == task]
    if session is not None:
        result = [r for r in result if r["session"] == session]
    return result


def compute_session_stats(
    rows: list[Row],
    task: str,
    session: int,
) -> dict[str, dict[str, float]]:
    """Compute median, min, max for each speed/memory metric.

    Args:
        rows: All measurement rows.
        task: Task identifier.
        session: Session number.

    Returns:
        Nested dict: ``{metric: {"median": v, "min": v, "max": v}}``.
        Returns empty inner dict values (all NaN-ish 0.0) if no rows
        are found for the combination.
    """
    subset = _rows_for(rows, task, session)
    result: dict[str, dict[str, float]] = {}
    for metric in SPEED_METRICS:
        values = [r[metric] for r in subset if metric in r]
        if values:
            result[metric] = {
                "median": statistics.median(values),
                "min": min(values),
                "max": max(values),
            }
        else:
            result[metric] = {"median": 0.0, "min": 0.0, "max": 0.0}
    return result


def compute_correctness(
    rows: list[Row],
    task: str,
    session: int | None = None,
) -> dict[str, float]:
    """Compute test-case pass rate and full-pass rate.

    Per D-027 (methodology.md § 1):
    - Test-case pass rate: ``sum(tests_passed) / sum(tests_total) * 100``
    - Full-pass rate: ``count(functional_score == 30.0) / count(runs) * 100``

    Args:
        rows: All measurement rows.
        task: Task identifier.
        session: If provided, restrict to that session; otherwise both.

    Returns:
        Dict with keys ``"tc_pass_rate"`` and ``"full_pass_rate"``
        (both in percent, one decimal precision).
    """
    subset = _rows_for(rows, task, session)
    if not subset:
        return {"tc_pass_rate": 0.0, "full_pass_rate": 0.0}

    total_passed = sum(r["tests_passed"] for r in subset)
    total_tests = sum(r["tests_total"] for r in subset)
    full_passes = sum(1 for r in subset if r["functional_score"] == 30.0)

    tc_rate = (total_passed / total_tests * 100) if total_tests > 0 else 0.0
    full_rate = full_passes / len(subset) * 100

    return {"tc_pass_rate": round(tc_rate, 1), "full_pass_rate": round(full_rate, 1)}


def compute_determinism_delta(
    s1_stats: dict[str, dict[str, float]],
    s2_stats: dict[str, dict[str, float]],
) -> dict[str, float]:
    """Compute per-metric determinism delta between two sessions.

    Delta = ``abs(S1_median - S2_median) / S1_median * 100``

    Args:
        s1_stats: Session 1 stats dict from ``compute_session_stats``.
        s2_stats: Session 2 stats dict from ``compute_session_stats``.

    Returns:
        Dict mapping metric name to delta percentage, for each metric
        in ``DELTA_METRICS``.
    """
    deltas: dict[str, float] = {}
    for metric in DELTA_METRICS:
        s1_med = s1_stats[metric]["median"]
        s2_med = s2_stats[metric]["median"]
        if s1_med != 0.0:
            delta = abs(s1_med - s2_med) / s1_med * 100
        else:
            delta = 0.0
        deltas[metric] = round(delta, 1)
    return deltas


# ---------------------------------------------------------------------------
# Markdown rendering helpers
# ---------------------------------------------------------------------------


def _fmt(value: float, decimals: int = 1) -> str:
    """Format a float to a fixed number of decimal places.

    Args:
        value: The float to format.
        decimals: Number of decimal places.

    Returns:
        Formatted string.
    """
    return f"{value:.{decimals}f}"


def render_speed_table(
    all_stats: dict[int, dict[str, dict[str, float]]],
    task: str,
) -> str:
    """Render the per-session speed/memory table for one task.

    Args:
        all_stats: Nested dict ``{session: {metric: {agg: value}}}``.
        task: Task identifier (used in section heading).

    Returns:
        Markdown string for the table block.
    """
    lines: list[str] = [
        f"### Task {task.upper()}",
        "",
        "| Metric | S1 Median | S1 Min | S1 Max"
        " | S2 Median | S2 Min | S2 Max |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    metric_labels = {
        "runtime_ms": r"runtime\_ms",
        "decode_tps": r"decode\_tps",
        "peak_rss_mib": r"peak\_rss\_mib",
        "prefill_ms": r"prefill\_ms",
    }
    for metric in SPEED_METRICS:
        s1 = all_stats[1][metric]
        s2 = all_stats[2][metric]
        label = metric_labels.get(metric, metric)
        row = (
            f"| {label}"
            f" | {_fmt(s1['median'])}"
            f" | {_fmt(s1['min'])}"
            f" | {_fmt(s1['max'])}"
            f" | {_fmt(s2['median'])}"
            f" | {_fmt(s2['min'])}"
            f" | {_fmt(s2['max'])} |"
        )
        lines.append(row)
    lines.append("")
    return "\n".join(lines)


def render_correctness_table(
    rows: list[Row],
) -> str:
    """Render the combined correctness rollup table for all tasks.

    Args:
        rows: All measurement rows (warmup dropped).

    Returns:
        Markdown string for the correctness section.
    """
    lines: list[str] = [
        "| Task | TC Pass Rate (combined) | Full-Pass Rate (combined)"
        " | TC Pass S1 | TC Pass S2 | Full-Pass S1 | Full-Pass S2 |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for task in TASKS:
        combined = compute_correctness(rows, task)
        s1 = compute_correctness(rows, task, session=1)
        s2 = compute_correctness(rows, task, session=2)
        row = (
            f"| {task.upper()}"
            f" | {_fmt(combined['tc_pass_rate'])}%"
            f" | {_fmt(combined['full_pass_rate'])}%"
            f" | {_fmt(s1['tc_pass_rate'])}%"
            f" | {_fmt(s2['tc_pass_rate'])}%"
            f" | {_fmt(s1['full_pass_rate'])}%"
            f" | {_fmt(s2['full_pass_rate'])}% |"
        )
        lines.append(row)
    lines.append("")
    return "\n".join(lines)


def render_delta_table(
    all_deltas: dict[str, dict[str, float]],
) -> str:
    """Render the determinism delta table across all tasks and metrics.

    Args:
        all_deltas: Nested dict ``{task: {metric: delta_pct}}``.

    Returns:
        Markdown string for the delta table.
    """
    metric_labels = {
        "runtime_ms": r"runtime\_ms",
        "decode_tps": r"decode\_tps",
        "peak_rss_mib": r"peak\_rss\_mib",
    }
    header = (
        "| Metric | T1 |S1−S2|/S1 % | T2 |S1−S2|/S1 %"
        " | T3 |S1−S2|/S1 % |"
    )
    sep = "|---|---:|---:|---:|"
    lines = [header, sep]
    for metric in DELTA_METRICS:
        label = metric_labels.get(metric, metric)
        t1_d = _fmt(all_deltas["t1"][metric])
        t2_d = _fmt(all_deltas["t2"][metric])
        t3_d = _fmt(all_deltas["t3"][metric])
        lines.append(f"| {label} | {t1_d}% | {t2_d}% | {t3_d}% |")
    lines.append("")
    return "\n".join(lines)


def render_noise_floor(
    all_deltas: dict[str, dict[str, float]],
) -> str:
    """Render the observed noise floor paragraph.

    Identifies the largest delta per metric across all tasks and
    states it as the noise floor that Phase 2 deltas must clear.

    Args:
        all_deltas: Nested dict ``{task: {metric: delta_pct}}``.

    Returns:
        Markdown paragraph string.
    """
    worst: dict[str, tuple[str, float]] = {}
    for metric in DELTA_METRICS:
        best_task = max(TASKS, key=lambda t: all_deltas[t][metric])
        worst[metric] = (best_task, all_deltas[best_task][metric])

    rt_task, rt_val = worst["runtime_ms"]
    tps_task, tps_val = worst["decode_tps"]
    rss_task, rss_val = worst["peak_rss_mib"]

    return (
        f"The largest session-to-session swing in **runtime\\_ms** is "
        f"**{_fmt(rt_val)}%** (task {rt_task.upper()}). "
        f"For **decode\\_tps** it is **{_fmt(tps_val)}%** "
        f"(task {tps_task.upper()}). "
        f"For **peak\\_rss\\_mib** it is **{_fmt(rss_val)}%** "
        f"(task {rss_task.upper()}). "
        "Phase 2 iteration deltas must exceed these values to be "
        "claimable as real improvements rather than measurement noise. "
        "All three metrics should be consulted together; a 2% runtime "
        "gain that falls below the runtime noise floor is not reportable "
        "without a second confirming session."
    )


# ---------------------------------------------------------------------------
# Top-level assembly
# ---------------------------------------------------------------------------


def build_summary(rows: list[Row], source_path: Path) -> str:
    """Assemble the full markdown summary document.

    Args:
        rows: All measurement rows (warmup dropped).
        source_path: Path to the source JSONL (for the metadata line).

    Returns:
        Complete markdown string.
    """
    today = date.today().isoformat()

    # Pre-compute all stats so rendering functions stay pure.
    session_stats: dict[str, dict[int, dict[str, dict[str, float]]]] = {}
    for task in TASKS:
        session_stats[task] = {}
        for session in SESSIONS:
            session_stats[task][session] = compute_session_stats(
                rows, task, session
            )

    all_deltas: dict[str, dict[str, float]] = {}
    for task in TASKS:
        all_deltas[task] = compute_determinism_delta(
            session_stats[task][1], session_stats[task][2]
        )

    parts: list[str] = [
        "# Baseline Performance Summary",
        "",
        f"**Generated:** {today}  ",
        f"**Source data:** `{source_path.name}`  ",
        "**Methodology:** `docs/methodology.md`  ",
        "**Warmup rows excluded.** "
        "All stats are over measurement runs only (N=3 per task per session).",
        "",
        "---",
        "",
        "## Per-Task Speed and Memory",
        "",
        "Median, min, and max per session. "
        "Units: `runtime_ms` and `prefill_ms` in milliseconds; "
        "`decode_tps` in tokens/second; `peak_rss_mib` in MiB.",
        "",
    ]

    for task in TASKS:
        parts.append(
            render_speed_table(session_stats[task], task)
        )

    parts += [
        "---",
        "",
        "## Per-Task Correctness",
        "",
        "**TC Pass Rate** (primary, per D-027): "
        "`sum(tests_passed) / sum(tests_total)` across all measurement runs.  ",
        "**Full-Pass Rate** (secondary): "
        "fraction of runs where `functional_score == 30.0`.  ",
        "Both rates are per-task only — never aggregated across tasks.",
        "",
        render_correctness_table(rows),
        "---",
        "",
        "## Determinism Deltas",
        "",
        "Delta = `|S1_median − S2_median| / S1_median × 100`. "
        "Reported for reference only; "
        "interpretation is in the write-up, not here.",
        "",
        render_delta_table(all_deltas),
        "---",
        "",
        "## Observed Noise Floor",
        "",
        render_noise_floor(all_deltas),
        "",
    ]

    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments.

    Returns:
        Parsed namespace with ``input`` and ``output`` Path attributes.
    """
    parser = argparse.ArgumentParser(
        description=(
            "Aggregate baseline JSONL into a markdown summary. "
            "Drops warmup rows; computes per-task per-session stats, "
            "correctness rollups, and determinism deltas."
        )
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("docs/perf-logs/baseline-runs.jsonl"),
        help=(
            "Path to the baseline JSONL file "
            "(default: docs/perf-logs/baseline-runs.jsonl)"
        ),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("docs/perf-logs/baseline-summary.md"),
        help=(
            "Destination for the markdown summary "
            "(default: docs/perf-logs/baseline-summary.md)"
        ),
    )
    return parser.parse_args()


def main() -> None:
    """Load, aggregate, and write the baseline summary.

    Returns:
        None
    """
    args = parse_args()
    rows = load_measurement_rows(args.input)
    summary = build_summary(rows, args.input)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(summary, encoding="utf-8")
    print(f"Written: {args.output}")


if __name__ == "__main__":
    main()

"""Aggregate baseline JSONL into a human-readable markdown summary.

Reads ``artifacts/perf-logs/baseline-runs.jsonl``, drops warmup rows
(``is_warmup: true``), and writes a markdown summary to
``artifacts/perf-logs/baseline-summary.md``.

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

3. Determinism deltas (baseline mode only):

   - For each metric in {runtime_ms, decode_tps, peak_rss_mib}:
     ``abs(S1_median - S2_median) / S1_median * 100``
   - Reported as a percentage; not judged (interpretation left to
     the write-up).

Iter mode (``--iteration iter-N``)
-----------------------------------
When ``--iteration iter-N`` is passed, the script switches to iter mode:

- Reads the same JSONL as baseline mode.
- Splits rows into ``baseline`` rows and ``iter-N`` rows.
- Re-aggregates baseline medians from baseline rows (NOT from the
  pre-written summary file) so the comparison reference never drifts.
- Computes per-task per-metric percent change:
  ``(iter_median - baseline_median) / baseline_median * 100``.
- Computes per-task correctness pp deltas vs baseline.
- Writes ``artifacts/perf-logs/iter-N-summary.md``.

Usage
-----
    uv run python scripts/aggregate_baseline.py
    uv run python scripts/aggregate_baseline.py \\
        --input path/to/runs.jsonl \\
        --output path/to/summary.md
    uv run python scripts/aggregate_baseline.py --iteration iter-1
    uv run python scripts/aggregate_baseline.py --iteration iter-1 \\
        --input path/to/runs.jsonl \\
        --output path/to/iter-1-summary.md
"""

from __future__ import annotations

import argparse
import json
import re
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

# Regex for valid iter-mode labels.  Baseline mode uses "baseline";
# iter mode uses "iter-N" where N is a positive integer.
_ITER_LABEL_RE = re.compile(r"^iter-[1-9]\d*$")


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------


_DIAGNOSTIC_PREFIXES = ("triage-", "diag-")


def _is_diagnostic_row(row: Row) -> bool:
    """Return True if the row's iteration label marks it as diagnostic.

    Diagnostic rows (``triage-*`` and ``diag-*``) are deliberate
    out-of-band measurements and must be excluded from the canonical
    baseline summary so they do not skew the aggregated numbers.

    Args:
        row: A parsed JSONL row dict.

    Returns:
        True if the ``iteration`` field starts with ``"triage-"`` or
        ``"diag-"``; False otherwise (including missing field).
    """
    return row.get("iteration", "").startswith(_DIAGNOSTIC_PREFIXES)


def _validate_iteration_for_aggregator(label: str) -> str:
    """Validate and return an aggregator iteration label.

    Accepted values are ``"baseline"`` and ``"iter-N"`` (where N is a
    positive integer, e.g. ``"iter-1"``, ``"iter-12"``).  Diagnostic
    labels (``"triage-*"``, ``"diag-*"``) and any other arbitrary strings
    are rejected — they have no canonical aggregation output and must not
    silently produce empty or misleading summaries.

    Args:
        label: The iteration label string to validate.

    Returns:
        The label unchanged when valid.

    Raises:
        ValueError: When the label is not ``"baseline"`` or an
            ``iter-N`` pattern.
    """
    if label == "baseline":
        return label
    if _ITER_LABEL_RE.match(label):
        return label
    raise ValueError(
        f"Invalid --iteration value: {label!r}. "
        "Accepted values are 'baseline' or 'iter-N' "
        "(e.g. 'iter-1', 'iter-2'). "
        "Diagnostic labels ('triage-*', 'diag-*') are not valid for "
        "canonical aggregation."
    )


def load_measurement_rows(input_path: Path) -> list[Row]:
    """Read and filter the JSONL to non-warmup, non-diagnostic rows only.

    Drops rows where ``is_warmup`` is true and rows whose ``iteration``
    field starts with ``"triage-"`` or ``"diag-"`` (diagnostic runs).
    Diagnostic rows are silently skipped — they are deliberately
    out-of-band and must not pollute the canonical baseline summary.

    Args:
        input_path: Path to the baseline JSONL file.

    Returns:
        List of row dicts with ``is_warmup`` false and ``iteration``
        not matching a diagnostic prefix.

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
            if row.get("is_warmup", False):
                continue
            if _is_diagnostic_row(row):
                continue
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
) -> dict[str, dict[str, float | None]]:
    """Compute median, min, max for each speed/memory metric.

    Rows with ``None`` for a given metric are excluded from that
    metric's computation only.  This handles runs that timed out or
    otherwise produced no timing data — those rows may still carry
    valid values for other metrics (e.g. ``runtime_ms`` may be set
    even when ``decode_tps`` is null).  Filtering is applied
    per-metric, not per-row, so no data is discarded unnecessarily.

    If every row for a session+metric pair has a ``None`` value (e.g.
    all three measurement runs timed out before decoding began), all
    three aggregates are returned as ``None`` rather than crashing.
    Callers should render ``None`` as ``"—"`` or ``"N/A"`` in output
    tables.

    Args:
        rows: All measurement rows (warmup and diagnostic rows already
            dropped by ``load_measurement_rows``).
        task: Task identifier, e.g. ``"t1"``.
        session: Session number (1 or 2).

    Returns:
        Nested dict: ``{metric: {"median": v, "min": v, "max": v}}``.
        Values are ``float`` when non-null data exists, ``None`` when
        every row for that metric was null.  Returns an all-``None``
        inner dict for each metric when no rows match the task+session
        combination.
    """
    subset = _rows_for(rows, task, session)
    result: dict[str, dict[str, float | None]] = {}
    for metric in SPEED_METRICS:
        non_null = [
            r[metric]
            for r in subset
            if metric in r and r[metric] is not None
        ]
        if non_null:
            result[metric] = {
                "median": statistics.median(non_null),
                "min": min(non_null),
                "max": max(non_null),
            }
        else:
            result[metric] = {"median": None, "min": None, "max": None}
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
    s1_stats: dict[str, dict[str, float | None]],
    s2_stats: dict[str, dict[str, float | None]],
) -> dict[str, float | None]:
    """Compute per-metric determinism delta between two sessions.

    Delta = ``abs(S1_median - S2_median) / S1_median * 100``

    Returns ``None`` for a metric when either session's median is
    ``None`` (i.e. all rows for that metric timed out), since the delta
    is undefined without two data points to compare.

    Args:
        s1_stats: Session 1 stats dict from ``compute_session_stats``.
        s2_stats: Session 2 stats dict from ``compute_session_stats``.

    Returns:
        Dict mapping metric name to delta percentage (float) or
        ``None`` (if either session median is null), for each metric
        in ``DELTA_METRICS``.
    """
    deltas: dict[str, float | None] = {}
    for metric in DELTA_METRICS:
        s1_med = s1_stats[metric]["median"]
        s2_med = s2_stats[metric]["median"]
        if s1_med is None or s2_med is None:
            deltas[metric] = None
        elif s1_med != 0.0:
            deltas[metric] = round(
                abs(s1_med - s2_med) / s1_med * 100, 1
            )
        else:
            deltas[metric] = 0.0
    return deltas


# ---------------------------------------------------------------------------
# Markdown rendering helpers
# ---------------------------------------------------------------------------


def _fmt(value: float | None, decimals: int = 1) -> str:
    """Format a float to a fixed number of decimal places.

    Returns an em dash (``"—"``) when ``value`` is ``None``, which
    occurs when all rows for a metric in a given session were null
    (e.g. every run timed out before producing decode timing).  Using
    an em dash keeps the markdown table parseable without introducing a
    Python ``"None"`` string that would confuse downstream readers.

    Args:
        value: The float to format, or ``None`` for a missing metric.
        decimals: Number of decimal places.

    Returns:
        Formatted string, or ``"—"`` if ``value`` is ``None``.
    """
    if value is None:
        return "—"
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


def _fmt_pct(value: float | None) -> str:
    """Format a percentage value, appending '%' when non-null.

    Delegates null handling to ``_fmt``, then appends the percent sign
    only for real values.  A null delta (both sessions had no timing
    data) renders as ``"—"`` without a trailing ``"%"`` so the table
    cell is unambiguous.

    Args:
        value: The percentage float, or ``None`` for a missing delta.

    Returns:
        Formatted string with ``%`` suffix, or ``"—"`` if null.
    """
    raw = _fmt(value)
    return raw if value is None else f"{raw}%"


def render_delta_table(
    all_deltas: dict[str, dict[str, float | None]],
) -> str:
    """Render the determinism delta table across all tasks and metrics.

    Cells where the delta is ``None`` (both sessions had no timing data
    for that metric) are rendered as ``"—"`` without a ``%`` suffix.

    Args:
        all_deltas: Nested dict ``{task: {metric: delta_pct_or_none}}``.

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
        t1_d = _fmt_pct(all_deltas["t1"][metric])
        t2_d = _fmt_pct(all_deltas["t2"][metric])
        t3_d = _fmt_pct(all_deltas["t3"][metric])
        lines.append(f"| {label} | {t1_d} | {t2_d} | {t3_d} |")
    lines.append("")
    return "\n".join(lines)


def render_noise_floor(
    all_deltas: dict[str, dict[str, float | None]],
) -> str:
    """Render the observed noise floor paragraph.

    Identifies the largest delta per metric across all tasks and
    states it as the noise floor that Phase 2 deltas must clear.
    Tasks with a ``None`` delta for a given metric (both sessions
    lacked timing data) are excluded from the ``max`` comparison for
    that metric; if all tasks are null for a metric, the paragraph
    reports ``"—"`` for that metric.

    Args:
        all_deltas: Nested dict ``{task: {metric: delta_pct_or_none}}``.

    Returns:
        Markdown paragraph string.
    """
    worst: dict[str, tuple[str, float | None]] = {}
    for metric in DELTA_METRICS:
        tasks_with_data = [
            t for t in TASKS if all_deltas[t][metric] is not None
        ]
        if tasks_with_data:
            best_task = max(
                tasks_with_data,
                key=lambda t: all_deltas[t][metric],  # type: ignore[arg-type]
            )
            worst[metric] = (best_task, all_deltas[best_task][metric])
        else:
            worst[metric] = ("—", None)

    rt_task, rt_val = worst["runtime_ms"]
    tps_task, tps_val = worst["decode_tps"]
    rss_task, rss_val = worst["peak_rss_mib"]

    def _metric_clause(
        label: str,
        val: float | None,
        task: str,
    ) -> str:
        """Format one metric clause for the noise-floor paragraph.

        Args:
            label: Escaped markdown label for the metric.
            val: Delta value, or ``None`` if no data.
            task: Task identifier, or ``"—"`` if no data.

        Returns:
            Formatted clause string.
        """
        if val is None:
            return f"For **{label}** no delta is available (all runs null)."
        return (
            f"The largest session-to-session swing in **{label}** is "
            f"**{_fmt(val)}%** (task {task.upper()})."
        )

    rt_clause = _metric_clause(r"runtime\_ms", rt_val, rt_task)
    tps_clause = _metric_clause(r"decode\_tps", tps_val, tps_task)
    rss_clause = _metric_clause(r"peak\_rss\_mib", rss_val, rss_task)

    return (
        f"{rt_clause} "
        f"{tps_clause} "
        f"{rss_clause} "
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
        "**Methodology:** `docs/references/methodology.md`  ",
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
# Iter-mode aggregation helpers
# ---------------------------------------------------------------------------

# Direction annotations for each metric — documents which direction means
# "better" so the summary is self-explanatory for evaluators reading without
# project context.
_METRIC_DIRECTION = {
    "runtime_ms": "lower is better",
    "decode_tps": "higher is better",
    "peak_rss_mib": "lower is better",
    "prefill_ms": "lower is better",
}


def compute_iter_medians(
    rows: list[Row],
    task: str,
) -> dict[str, float | None]:
    """Compute per-metric medians for a task across all sessions.

    Used for both baseline-reference medians and iter-N medians in iter
    mode.  All sessions are pooled (iter mode uses single sessions by
    default, but pooling keeps the formula symmetric with baseline).

    Args:
        rows: Rows filtered to a specific iteration label already (caller
            is responsible for pre-filtering by iteration).
        task: Task identifier, e.g. ``"t1"``.

    Returns:
        Dict mapping metric name to median float or ``None`` when all
        rows for that metric are null.
    """
    subset = _rows_for(rows, task, session=None)
    result: dict[str, float | None] = {}
    for metric in SPEED_METRICS:
        non_null = [
            r[metric]
            for r in subset
            if metric in r and r[metric] is not None
        ]
        result[metric] = (
            statistics.median(non_null) if non_null else None
        )
    return result


def compute_pct_change(
    baseline_val: float | None,
    iter_val: float | None,
) -> float | None:
    """Compute signed percent change from baseline to iter.

    Formula: ``(iter - baseline) / baseline * 100``.  A negative value
    means iter is lower (better for runtime_ms/peak_rss_mib/prefill_ms,
    worse for decode_tps).  A positive value means iter is higher.

    Args:
        baseline_val: Baseline median, or ``None`` if no data.
        iter_val: Iter median, or ``None`` if no data.

    Returns:
        Signed percent change rounded to one decimal, or ``None`` when
        either input is null.
    """
    if baseline_val is None or iter_val is None:
        return None
    if baseline_val == 0.0:
        return None
    return round((iter_val - baseline_val) / baseline_val * 100, 1)


def _fmt_pct_change(value: float | None) -> str:
    """Format a signed percent change for the iter-mode summary table.

    Positive values are prefixed with ``+`` for clarity.  Null values
    render as ``"—"`` (em dash) matching the existing ``_fmt`` convention.

    Args:
        value: Signed percent change float, or ``None``.

    Returns:
        Formatted string, e.g. ``"-20.0%"``, ``"+5.3%"``, or ``"—"``.
    """
    if value is None:
        return "—"
    prefix = "+" if value > 0 else ""
    return f"{prefix}{value:.1f}%"


def _fmt_pp_change(value: float | None) -> str:
    """Format a signed percentage-point correctness delta.

    Args:
        value: Signed pp change, or ``None``.

    Returns:
        Formatted string, e.g. ``"+5.0 pp"``, ``"-3.3 pp"``, or ``"—"``.
    """
    if value is None:
        return "—"
    prefix = "+" if value > 0 else ""
    return f"{prefix}{value:.1f} pp"


def render_iter_speed_table(
    baseline_medians: dict[str, float | None],
    iter_medians: dict[str, float | None],
    task: str,
    iter_label: str,
) -> str:
    """Render the per-task iter-vs-baseline speed table.

    Args:
        baseline_medians: Per-metric baseline medians for this task.
        iter_medians: Per-metric iter medians for this task.
        task: Task identifier, e.g. ``"t1"``.
        iter_label: Iteration label, e.g. ``"iter-1"``.

    Returns:
        Markdown string for the table block.
    """
    metric_labels = {
        "runtime_ms": r"runtime\_ms",
        "decode_tps": r"decode\_tps",
        "peak_rss_mib": r"peak\_rss\_mib",
        "prefill_ms": r"prefill\_ms",
    }
    lines: list[str] = [
        f"### Task {task.upper()}",
        "",
        f"| Metric | Baseline median | {iter_label} median"
        " | % change | Direction |",
        "|---|---:|---:|---:|---|",
    ]
    for metric in SPEED_METRICS:
        b_val = baseline_medians[metric]
        i_val = iter_medians[metric]
        pct = compute_pct_change(b_val, i_val)
        label = metric_labels.get(metric, metric)
        direction = _METRIC_DIRECTION.get(metric, "")
        row = (
            f"| {label}"
            f" | {_fmt(b_val)}"
            f" | {_fmt(i_val)}"
            f" | {_fmt_pct_change(pct)}"
            f" | ({direction}) |"
        )
        lines.append(row)
    lines.append("")
    return "\n".join(lines)


def render_iter_correctness_table(
    baseline_rows: list[Row],
    iter_rows: list[Row],
    iter_label: str,
) -> str:
    """Render the per-task correctness delta table for iter mode.

    Args:
        baseline_rows: All baseline measurement rows (warmup dropped).
        iter_rows: All iter-N measurement rows (warmup dropped).
        iter_label: Iteration label, e.g. ``"iter-1"``.

    Returns:
        Markdown string for the correctness section.
    """
    lines: list[str] = [
        f"| Task | Baseline TC pass rate | {iter_label} TC pass rate"
        f" | Δ (pp) | Baseline Full-pass | {iter_label} Full-pass"
        " | Δ (pp) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for task in TASKS:
        b_corr = compute_correctness(baseline_rows, task)
        i_corr = compute_correctness(iter_rows, task)
        tc_delta = round(
            i_corr["tc_pass_rate"] - b_corr["tc_pass_rate"], 1
        )
        fp_delta = round(
            i_corr["full_pass_rate"] - b_corr["full_pass_rate"], 1
        )
        row = (
            f"| {task.upper()}"
            f" | {_fmt(b_corr['tc_pass_rate'])}%"
            f" | {_fmt(i_corr['tc_pass_rate'])}%"
            f" | {_fmt_pp_change(tc_delta)}"
            f" | {_fmt(b_corr['full_pass_rate'])}%"
            f" | {_fmt(i_corr['full_pass_rate'])}%"
            f" | {_fmt_pp_change(fp_delta)} |"
        )
        lines.append(row)
    lines.append("")
    return "\n".join(lines)


def build_iter_summary(
    all_rows: list[Row],
    iteration: str,
    source_path: Path,
) -> str:
    """Assemble the full iter-mode markdown summary.

    Splits ``all_rows`` into baseline rows and iter-N rows, re-aggregates
    baseline medians from the JSONL (not from the pre-written summary
    file), and computes per-task per-metric percent changes and
    correctness pp deltas.

    Args:
        all_rows: All measurement rows (warmup and diagnostic rows already
            dropped by ``load_measurement_rows``).
        iteration: The iter-N label, e.g. ``"iter-1"``.
        source_path: Path to the source JSONL (for the metadata line).

    Returns:
        Complete iter-mode markdown string, or an empty-summary sentinel
        string when no iter-N rows are found.

    Raises:
        SystemExit: When no iter-N rows are found, prints a friendly
            message and exits with code 1.
    """
    import sys

    baseline_rows = [
        r for r in all_rows if r.get("iteration") == "baseline"
    ]
    iter_rows = [
        r for r in all_rows if r.get("iteration") == iteration
    ]

    if not iter_rows:
        print(
            f"ERROR: No {iteration!r} rows found in {source_path}. "
            f"Found {len(baseline_rows)} baseline rows and "
            f"0 {iteration} rows. "
            "Run the measurement first, then re-aggregate.",
            file=sys.stderr,
        )
        sys.exit(1)

    today = date.today().isoformat()
    # Extract numeric suffix for the title (iter-1 -> "1").
    iter_n = iteration.split("-", 1)[1]

    parts: list[str] = [
        f"# Iter-{iter_n} Performance Summary",
        "",
        f"**Iteration:** {iteration}  ",
        "**Configuration:** (see iteration wrapper script and decision log)  ",
        f"**Generated:** {today}  ",
        f"**Source:** {source_path.name}  ",
        "**Comparison reference:** baseline rows from same JSONL  ",
        "**Reasoning budget:** 4096 (per D-033 / D-034)",
        "",
        "---",
        "",
        f"## Per-Task Speed and Memory — {iteration} vs baseline",
        "",
        "Median values only (N = runs for that iteration × task).  "
        "Units: `runtime_ms` and `prefill_ms` in milliseconds; "
        "`decode_tps` in tokens/second; `peak_rss_mib` in MiB.  "
        "% change = (iter − baseline) / baseline × 100.",
        "",
    ]

    for task in TASKS:
        b_medians = compute_iter_medians(baseline_rows, task)
        i_medians = compute_iter_medians(iter_rows, task)
        parts.append(
            render_iter_speed_table(b_medians, i_medians, task, iteration)
        )

    parts += [
        "---",
        "",
        f"## Per-Task Correctness — {iteration} vs baseline",
        "",
        "**TC pass rate:** `sum(tests_passed) / sum(tests_total)` "
        "across all measurement runs (per D-027).  "
        "**Full-pass rate:** fraction of runs where "
        "`functional_score == 30.0`.  "
        "Δ in percentage points (pp), not relative percent.",
        "",
        render_iter_correctness_table(
            baseline_rows, iter_rows, iteration
        ),
        "---",
        "",
        "## Notes",
        "",
        "- Per D-034, T3 percent-change values need to clear the "
        "recalibrated noise floor (~76% runtime, ~54% decode\\_tps) "
        "to be confidently attributable; smaller values reported with "
        "explicit \"within-noise\" caveats.",
        "- Per D-027, correctness reported per-task only; never "
        "aggregated across tasks.",
        "",
    ]

    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments.

    Returns:
        Parsed namespace with ``input``, ``output``, and ``iteration``
        attributes.  ``iteration`` defaults to ``"baseline"`` which
        preserves the existing behavior.
    """
    parser = argparse.ArgumentParser(
        description=(
            "Aggregate baseline JSONL into a markdown summary. "
            "Drops warmup rows; computes per-task per-session stats, "
            "correctness rollups, and determinism deltas. "
            "Pass --iteration iter-N to produce a per-iter summary "
            "with percent-change deltas vs baseline rows."
        )
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("artifacts/perf-logs/baseline-runs.jsonl"),
        help=(
            "Path to the baseline JSONL file "
            "(default: artifacts/perf-logs/baseline-runs.jsonl)"
        ),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help=(
            "Destination for the markdown summary. "
            "Defaults to artifacts/perf-logs/baseline-summary.md in baseline "
            "mode, or artifacts/perf-logs/iter-N-summary.md in iter mode."
        ),
    )
    parser.add_argument(
        "--iteration",
        type=_validate_iteration_for_aggregator,
        default="baseline",
        help=(
            "Iteration label to aggregate. 'baseline' (default) produces "
            "the canonical baseline summary. 'iter-N' produces a "
            "per-iter summary with percent-change deltas vs baseline rows "
            "in the same JSONL."
        ),
    )
    return parser.parse_args()


def _resolve_output(args: argparse.Namespace) -> Path:
    """Resolve the output path from parsed args.

    When ``--output`` is not specified, the default depends on the
    iteration mode: baseline mode writes ``baseline-summary.md``;
    iter-N mode writes ``iter-N-summary.md`` in the same directory.

    Args:
        args: Parsed argparse namespace.

    Returns:
        Resolved output ``Path``.
    """
    if args.output is not None:
        return args.output
    perf_dir = Path("artifacts/perf-logs")
    if args.iteration == "baseline":
        return perf_dir / "baseline-summary.md"
    # iter-N → iter-N-summary.md
    return perf_dir / f"{args.iteration}-summary.md"


def main() -> None:
    """Load, aggregate, and write the baseline or iter-mode summary.

    In baseline mode (``--iteration baseline``, the default), produces the
    canonical two-session summary with determinism deltas.  In iter mode
    (``--iteration iter-N``), produces a per-iter summary with
    percent-change deltas vs baseline rows from the same JSONL.

    Returns:
        None
    """
    args = parse_args()
    output_path = _resolve_output(args)
    rows = load_measurement_rows(args.input)

    if args.iteration == "baseline":
        summary = build_summary(rows, args.input)
    else:
        summary = build_iter_summary(rows, args.iteration, args.input)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(summary, encoding="utf-8")
    print(f"Written: {output_path}")


if __name__ == "__main__":
    main()

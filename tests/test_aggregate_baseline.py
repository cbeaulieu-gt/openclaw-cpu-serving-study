"""Tests for scripts/aggregate_baseline.py.

Smoke tests that verify the aggregation script produces a well-formed
markdown summary from the committed baseline JSONL.  Does NOT test
numerical precision exhaustively — the sanity ranges below catch gross
bugs and schema mismatches without hard-coding every median.

Regression tests for None-value handling (timeout/failed rows) are
included as unit tests against the imported functions so they run fast
and do not depend on the JSONL fixture.
"""

from __future__ import annotations

import importlib.util
import re
import subprocess
from pathlib import Path
from typing import Any

WORKTREE = Path(__file__).parent.parent
SCRIPT = WORKTREE / "scripts" / "aggregate_baseline.py"
INPUT_JSONL = WORKTREE / "docs" / "perf-logs" / "baseline-runs.jsonl"
OUTPUT_MD = WORKTREE / "docs" / "perf-logs" / "baseline-summary.md"

EXPECTED_HEADERS = [
    "## Per-Task Speed and Memory",
    "## Per-Task Correctness",
    "## Determinism Deltas",
    "## Observed Noise Floor",
]


def _run_script(tmp_output: Path) -> subprocess.CompletedProcess[str]:
    """Invoke the aggregation script via uv run.

    Args:
        tmp_output: Path to write the summary markdown to.

    Returns:
        Completed process result.
    """
    return subprocess.run(
        [
            "uv",
            "run",
            "--project",
            str(WORKTREE),
            "python",
            str(SCRIPT),
            "--input",
            str(INPUT_JSONL),
            "--output",
            str(tmp_output),
        ],
        capture_output=True,
        text=True,
    )


def test_script_produces_output(tmp_path: Path) -> None:
    """Script exits zero and writes a non-empty output file."""
    out = tmp_path / "summary.md"
    result = _run_script(out)
    assert result.returncode == 0, (
        f"Script exited {result.returncode}\n"
        f"stdout: {result.stdout}\n"
        f"stderr: {result.stderr}"
    )
    assert out.exists(), "Output file was not created"
    assert out.stat().st_size > 0, "Output file is empty"


def test_expected_section_headers_present(tmp_path: Path) -> None:
    """All required section headers appear in the output."""
    out = tmp_path / "summary.md"
    result = _run_script(out)
    assert result.returncode == 0
    content = out.read_text(encoding="utf-8")
    for header in EXPECTED_HEADERS:
        assert header in content, (
            f"Expected header not found: {header!r}"
        )


def test_pass_rates_are_numeric_and_in_range(tmp_path: Path) -> None:
    """All percentage values in the correctness table are in [0, 100]."""
    out = tmp_path / "summary.md"
    result = _run_script(out)
    assert result.returncode == 0
    content = out.read_text(encoding="utf-8")

    # Find all decimal percentages like "66.7%" or "100.0%"
    pct_pattern = re.compile(r"(\d+\.\d+)%")
    matches = pct_pattern.findall(content)
    assert len(matches) > 0, "No percentage values found in output"
    for raw in matches:
        value = float(raw)
        assert 0.0 <= value <= 100.0, (
            f"Percentage out of range [0, 100]: {value}"
        )


def test_determinism_deltas_are_numeric_and_nonneg(tmp_path: Path) -> None:
    """Determinism delta values are non-negative numbers."""
    out = tmp_path / "summary.md"
    result = _run_script(out)
    assert result.returncode == 0
    content = out.read_text(encoding="utf-8")

    # Locate the determinism section and extract numbers from it.
    # Section ends at the next "##" header.
    delta_section_match = re.search(
        r"## Determinism Deltas(.*?)(?=^##|\Z)",
        content,
        re.DOTALL | re.MULTILINE,
    )
    assert delta_section_match, "Determinism Deltas section not found"
    section = delta_section_match.group(1)

    # Extract decimal numbers (the delta percentages, not header text).
    num_pattern = re.compile(r"\b(\d+\.\d+)\b")
    numbers = [float(m) for m in num_pattern.findall(section)]
    assert len(numbers) > 0, (
        "No numeric delta values found in Determinism Deltas section"
    )
    for val in numbers:
        assert val >= 0.0, f"Determinism delta is negative: {val}"


def test_task_labels_present(tmp_path: Path) -> None:
    """All three task labels (T1, T2, T3) appear in the output."""
    out = tmp_path / "summary.md"
    result = _run_script(out)
    assert result.returncode == 0
    content = out.read_text(encoding="utf-8")
    for label in ("t1", "t2", "t3"):
        assert label in content.lower(), (
            f"Task label {label!r} not found in output"
        )


# ---------------------------------------------------------------------------
# Unit tests — None-value / timeout-row regression coverage
# ---------------------------------------------------------------------------

def _import_aggregator() -> Any:
    """Import aggregate_baseline as a module without installing it.

    Uses importlib so we don't need the script on sys.path.

    Returns:
        The imported module object.
    """
    script_path = WORKTREE / "scripts" / "aggregate_baseline.py"
    spec = importlib.util.spec_from_file_location(
        "aggregate_baseline", script_path
    )
    module = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    return module


def _make_row(
    task: str,
    session: int,
    decode_tps: float | None = 50.0,
    runtime_ms: float | None = 1000.0,
    prefill_ms: float | None = 200.0,
    peak_rss_mib: float | None = 512.0,
    tests_passed: int = 3,
    tests_total: int = 3,
    functional_score: float = 30.0,
    is_warmup: bool = False,
    iteration: str = "baseline",
) -> dict[str, Any]:
    """Build a synthetic measurement row for unit testing.

    Args:
        task: Task identifier, e.g. ``"t1"``.
        session: Session number (1 or 2).
        decode_tps: Decode tokens-per-second, or None to simulate a
            timeout row with no timing data.
        runtime_ms: Wall-clock run time in ms, or None.
        prefill_ms: Prefill latency in ms, or None.
        peak_rss_mib: Peak resident memory in MiB, or None.
        tests_passed: Number of passing test cases.
        tests_total: Total number of test cases.
        functional_score: Score for the full-pass metric.
        is_warmup: Whether this is a warmup row.
        iteration: Iteration label (``"triage-*"`` rows are filtered by
            the loader, but these unit tests bypass the loader).

    Returns:
        A dict matching the JSONL row schema.
    """
    return {
        "task": task,
        "session": session,
        "decode_tps": decode_tps,
        "runtime_ms": runtime_ms,
        "prefill_ms": prefill_ms,
        "peak_rss_mib": peak_rss_mib,
        "tests_passed": tests_passed,
        "tests_total": tests_total,
        "functional_score": functional_score,
        "is_warmup": is_warmup,
        "iteration": iteration,
    }


def test_compute_session_stats_filters_none_values_per_metric() -> None:
    """None metric values are excluded; median is over remaining rows.

    Regression for: TypeError: '<' not supported between instances of
    'NoneType' and 'float' in statistics.median() when a timed-out run
    produces None for decode_tps (or similar timing fields).

    Three rows: two with valid decode_tps (40.0, 60.0) and one with
    None.  Expected median is 50.0 (median of [40.0, 60.0]).
    """
    agg = _import_aggregator()
    rows = [
        _make_row("t1", session=1, decode_tps=40.0),
        _make_row("t1", session=1, decode_tps=60.0),
        _make_row("t1", session=1, decode_tps=None),  # timeout row
    ]
    stats = agg.compute_session_stats(rows, "t1", session=1)

    # The None row must not participate in the median computation.
    assert stats["decode_tps"]["median"] == 50.0, (
        f"Expected median 50.0, got {stats['decode_tps']['median']}"
    )
    assert stats["decode_tps"]["min"] == 40.0
    assert stats["decode_tps"]["max"] == 60.0

    # Other metrics on the same rows still have data (all non-None).
    assert stats["runtime_ms"]["median"] is not None


def test_compute_session_stats_all_none_emits_sentinel() -> None:
    """When every row for a metric is None, emit None not crash.

    Regression for: TypeError when statistics.median([]) is called on
    an empty list (which is what results after filtering all None values
    for a metric where every row timed out).

    All three rows have decode_tps=None.  The aggregator must return
    None (not raise) for that metric's median/min/max.
    """
    agg = _import_aggregator()
    rows = [
        _make_row("t1", session=1, decode_tps=None),
        _make_row("t1", session=1, decode_tps=None),
        _make_row("t1", session=1, decode_tps=None),
    ]
    stats = agg.compute_session_stats(rows, "t1", session=1)

    # All three aggregates for the all-null metric must be None.
    assert stats["decode_tps"]["median"] is None, (
        "Expected None sentinel for all-null metric, got "
        f"{stats['decode_tps']['median']}"
    )
    assert stats["decode_tps"]["min"] is None
    assert stats["decode_tps"]["max"] is None

    # Other metrics that have values are unaffected.
    assert stats["runtime_ms"]["median"] is not None


def test_render_speed_table_renders_sentinel_as_em_dash() -> None:
    """None sentinel in stats is rendered as an em dash in the table.

    Ensures the markdown table stays parseable (no Python 'None' string,
    no crash) when a metric has no non-null values for a session.
    """
    agg = _import_aggregator()
    # Build all_stats with decode_tps fully null for session 1 but
    # valid for session 2, so the table must handle the mixed case.
    null_metric: dict[str, Any] = {
        "median": None,
        "min": None,
        "max": None,
    }
    valid_metric: dict[str, Any] = {
        "median": 50.0,
        "min": 40.0,
        "max": 60.0,
    }
    valid_other: dict[str, Any] = {
        "median": 1000.0,
        "min": 900.0,
        "max": 1100.0,
    }
    all_stats: dict[int, dict[str, dict[str, Any]]] = {
        1: {
            "decode_tps": null_metric,
            "runtime_ms": valid_other,
            "peak_rss_mib": valid_other,
            "prefill_ms": valid_other,
        },
        2: {
            "decode_tps": valid_metric,
            "runtime_ms": valid_other,
            "peak_rss_mib": valid_other,
            "prefill_ms": valid_other,
        },
    }
    table_md = agg.render_speed_table(all_stats, "t1")

    # The None sentinel must not appear as the string "None".
    assert "None" not in table_md, (
        "render_speed_table emitted literal 'None' instead of a sentinel"
    )
    # The em dash must appear for the null cells.
    assert "—" in table_md or "N/A" in table_md, (
        "Expected em dash or N/A for null metric cells, found neither"
    )

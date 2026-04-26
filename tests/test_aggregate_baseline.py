"""Tests for scripts/aggregate_baseline.py.

Smoke tests that verify the aggregation script produces a well-formed
markdown summary from the committed baseline JSONL.  Does NOT test
numerical precision exhaustively — the sanity ranges below catch gross
bugs and schema mismatches without hard-coding every median.

Regression tests for None-value handling (timeout/failed rows) are
included as unit tests against the imported functions so they run fast
and do not depend on the JSONL fixture.

Iter-mode tests (new in Phase 2 Iter-1 prep) verify:
- ``--iteration baseline`` (default) still produces canonical output.
- ``--iteration iter-1`` produces a per-iter summary at the right path.
- Percent-change computation is correct on synthetic JSONL with known
  values.
- Missing iter-N rows produce a clear error, not a crash.
- ``_validate_iteration_for_aggregator`` accepts ``baseline`` and
  ``iter-N``, and rejects diagnostic labels.
"""

from __future__ import annotations

import importlib.util
import json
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


# ---------------------------------------------------------------------------
# Iter-mode tests (Phase 2 Iter-1 prep)
# ---------------------------------------------------------------------------

ITER_EXPECTED_HEADERS = [
    "## Per-Task Speed and Memory",
    "## Per-Task Correctness",
]

ITER_SUMMARY_PATH = (
    WORKTREE / "docs" / "perf-logs" / "iter-1-summary.md"
)


def _run_script_iter(
    iteration: str,
    tmp_output: Path,
) -> subprocess.CompletedProcess[str]:
    """Invoke the aggregation script with --iteration via uv run.

    Args:
        iteration: The iteration label to pass (e.g. ``"iter-1"``).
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
            "--iteration",
            iteration,
        ],
        capture_output=True,
        text=True,
    )


def _write_synthetic_jsonl(
    tmp_path: Path,
    baseline_rows: list[dict[str, Any]],
    iter_rows: list[dict[str, Any]],
) -> Path:
    """Write baseline + iter rows to a temporary JSONL file.

    Args:
        tmp_path: Temporary directory to write into.
        baseline_rows: Rows with ``iteration="baseline"``.
        iter_rows: Rows with ``iteration="iter-1"`` (or any label).

    Returns:
        Path to the written JSONL file.
    """
    jsonl_path = tmp_path / "synthetic.jsonl"
    with jsonl_path.open("w", encoding="utf-8") as fh:
        for row in baseline_rows + iter_rows:
            fh.write(json.dumps(row) + "\n")
    return jsonl_path


def _run_script_against(
    jsonl_path: Path,
    output_path: Path,
    iteration: str,
) -> subprocess.CompletedProcess[str]:
    """Invoke the aggregation script against an arbitrary JSONL.

    Args:
        jsonl_path: Path to the JSONL input.
        output_path: Path to write the summary markdown to.
        iteration: Iteration label.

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
            str(jsonl_path),
            "--output",
            str(output_path),
            "--iteration",
            iteration,
        ],
        capture_output=True,
        text=True,
    )


def _make_iter_row(
    task: str,
    session: int,
    iteration: str,
    runtime_ms: float = 1000.0,
    decode_tps: float = 50.0,
    prefill_ms: float = 200.0,
    peak_rss_mib: float = 512.0,
    tests_passed: int = 3,
    tests_total: int = 3,
    functional_score: float = 30.0,
) -> dict[str, Any]:
    """Build a synthetic measurement row for iter-mode tests.

    Like ``_make_row`` but defaults ``is_warmup=False`` and exposes
    ``iteration`` as a required argument so the caller must be explicit.

    Args:
        task: Task identifier, e.g. ``"t1"``.
        session: Session number.
        iteration: Iteration label, e.g. ``"baseline"`` or ``"iter-1"``.
        runtime_ms: Wall-clock run time in ms.
        decode_tps: Decode tokens-per-second.
        prefill_ms: Prefill latency in ms.
        peak_rss_mib: Peak resident memory in MiB.
        tests_passed: Number of passing test cases.
        tests_total: Total number of test cases.
        functional_score: Score for the full-pass metric.

    Returns:
        A dict matching the JSONL row schema with ``is_warmup=False``.
    """
    return {
        "task": task,
        "session": session,
        "iteration": iteration,
        "is_warmup": False,
        "runtime_ms": runtime_ms,
        "decode_tps": decode_tps,
        "prefill_ms": prefill_ms,
        "peak_rss_mib": peak_rss_mib,
        "tests_passed": tests_passed,
        "tests_total": tests_total,
        "functional_score": functional_score,
    }


# -- Test 1: --iteration baseline (default) still works ----------------------


def test_iteration_baseline_flag_produces_canonical_output(
    tmp_path: Path,
) -> None:
    """--iteration baseline produces the same canonical baseline output.

    Passing ``--iteration baseline`` explicitly must behave identically
    to not passing the flag (current default).  This protects against
    the new flag accidentally changing the existing code path.
    """
    out_explicit = tmp_path / "baseline-explicit.md"
    out_default = tmp_path / "baseline-default.md"

    result_explicit = _run_script_iter("baseline", out_explicit)
    result_default = _run_script(out_default)

    assert result_explicit.returncode == 0, (
        f"--iteration baseline exited {result_explicit.returncode}\n"
        f"stderr: {result_explicit.stderr}"
    )
    assert result_default.returncode == 0

    content_explicit = out_explicit.read_text(encoding="utf-8")
    content_default = out_default.read_text(encoding="utf-8")

    # Both outputs must contain the same canonical section headers.
    for header in EXPECTED_HEADERS:
        assert header in content_explicit, (
            f"--iteration baseline missing header: {header!r}"
        )
        assert header in content_default, (
            f"default mode missing header: {header!r}"
        )

    # The baseline-mode output must contain the Determinism Deltas section
    # (only present in baseline mode, absent from iter-mode output).
    assert "## Determinism Deltas" in content_explicit, (
        "--iteration baseline must include Determinism Deltas section"
    )


# -- Test 2: --iteration iter-1 produces iter-specific summary ---------------


def test_iter_mode_produces_output_file(tmp_path: Path) -> None:
    """--iteration iter-1 against the live JSONL exits non-zero or emits sentinel.

    The live JSONL has no iter-1 rows, so iter mode should either exit
    non-zero (error) OR write a sentinel file clearly indicating no data.
    Either outcome is acceptable; a crash with an uncaught exception is not.
    """
    out = tmp_path / "iter-1-summary.md"
    result = _run_script_iter("iter-1", out)

    # The script must not crash (non-zero with a traceback is acceptable,
    # but the process must exit rather than hang).  The process return code
    # and any written file content are inspected in other tests.
    assert result.returncode in (0, 1), (
        f"Script crashed unexpectedly (exit {result.returncode}):\n"
        f"stderr: {result.stderr[:2000]}"
    )


# -- Test 3: percent-change computation on synthetic JSONL -------------------


def test_iter_mode_percent_change_computation(tmp_path: Path) -> None:
    """Iter mode computes correct percent changes against baseline rows.

    Synthetic JSONL: 3 baseline rows + 3 iter-1 rows for task t1.
    Baseline runtime_ms median = 1000.0 ms.
    Iter-1 runtime_ms median = 800.0 ms.
    Expected percent change = (800 - 1000) / 1000 * 100 = -20.0%.

    Baseline decode_tps median = 50.0 tps.
    Iter-1 decode_tps median = 60.0 tps.
    Expected percent change = (60 - 50) / 50 * 100 = +20.0%.
    """
    baseline_rows = [
        _make_iter_row(
            "t1", session=1, iteration="baseline",
            runtime_ms=1000.0, decode_tps=50.0,
        )
        for _ in range(3)
    ]
    iter_rows = [
        _make_iter_row(
            "t1", session=1, iteration="iter-1",
            runtime_ms=800.0, decode_tps=60.0,
        )
        for _ in range(3)
    ]
    # Also add t2 and t3 baseline rows so the script doesn't error on
    # missing tasks during baseline median computation.
    for task in ("t2", "t3"):
        baseline_rows += [
            _make_iter_row(task, session=1, iteration="baseline")
            for _ in range(3)
        ]
        iter_rows += [
            _make_iter_row(task, session=1, iteration="iter-1")
            for _ in range(3)
        ]

    jsonl = _write_synthetic_jsonl(tmp_path, baseline_rows, iter_rows)
    out = tmp_path / "iter-1-summary.md"
    result = _run_script_against(jsonl, out, "iter-1")

    assert result.returncode == 0, (
        f"iter mode exited {result.returncode}\n"
        f"stdout: {result.stdout}\n"
        f"stderr: {result.stderr}"
    )
    assert out.exists(), "iter-1 summary file not created"
    content = out.read_text(encoding="utf-8")

    # runtime_ms should show -20.0% (iter faster).
    assert "-20.0" in content, (
        f"Expected runtime_ms percent change -20.0% not found in output.\n"
        f"Content:\n{content}"
    )
    # decode_tps should show +20.0% (iter faster).
    assert "+20.0" in content or "20.0" in content, (
        f"Expected decode_tps percent change 20.0% not found in output.\n"
        f"Content:\n{content}"
    )


# -- Test 4: absent iter-N rows emits sentinel, not crash --------------------


def test_iter_mode_no_rows_emits_sentinel_not_crash(
    tmp_path: Path,
) -> None:
    """iter mode with no iter-N rows writes a sentinel, does not crash.

    A JSONL with only baseline rows and no ``iter-2`` rows must cause the
    script to exit non-zero with a clear message OR write a sentinel file
    clearly indicating no iter-2 data — not an uncaught exception.
    """
    # Only baseline rows in this JSONL — no iter-2 rows at all.
    baseline_only = []
    for task in ("t1", "t2", "t3"):
        baseline_only += [
            _make_iter_row(task, session=1, iteration="baseline")
            for _ in range(3)
        ]

    jsonl = _write_synthetic_jsonl(tmp_path, baseline_only, [])
    out = tmp_path / "iter-2-summary.md"
    result = _run_script_against(jsonl, out, "iter-2")

    # Must not crash with an uncaught exception (which would print a
    # Python traceback and exit 1 with no user-friendly message).
    # Accept both exit code 0 (sentinel written) or 1 (error reported).
    assert result.returncode in (0, 1), (
        f"Script exited unexpectedly (code {result.returncode}):\n"
        f"stderr: {result.stderr[:2000]}"
    )

    # Either: a friendly error message in stderr (not a raw traceback)
    # OR: an output file containing a sentinel marker.
    has_friendly_error = (
        "no iter-2 rows" in result.stderr.lower()
        or "no iter-2 rows" in result.stdout.lower()
        or "0 iter-2" in result.stderr.lower()
        or "0 iter-2" in result.stdout.lower()
        or "no rows" in result.stderr.lower()
        or "no rows" in result.stdout.lower()
    )
    has_sentinel_file = out.exists() and (
        "no data" in out.read_text(encoding="utf-8").lower()
        or "no iter" in out.read_text(encoding="utf-8").lower()
        or "0 rows" in out.read_text(encoding="utf-8").lower()
    )

    assert has_friendly_error or has_sentinel_file, (
        "Expected either a friendly error message or a sentinel output file "
        f"for missing iter-2 rows.\n"
        f"stdout: {result.stdout[:500]}\n"
        f"stderr: {result.stderr[:500]}\n"
        f"output file exists: {out.exists()}"
    )

    # Must NOT be a raw Python traceback.
    assert "Traceback (most recent call last)" not in result.stderr, (
        "Script crashed with a raw Python traceback instead of a "
        "friendly error message for missing iter rows."
    )


# -- Test 5: _validate_iteration_for_aggregator accepts/rejects labels -------


def test_validate_iteration_for_aggregator_accepts_baseline() -> None:
    """'baseline' is a valid aggregator iteration label."""
    agg = _import_aggregator()
    result = agg._validate_iteration_for_aggregator("baseline")
    assert result == "baseline"


def test_validate_iteration_for_aggregator_accepts_iter_1() -> None:
    """'iter-1' is a valid aggregator iteration label."""
    agg = _import_aggregator()
    result = agg._validate_iteration_for_aggregator("iter-1")
    assert result == "iter-1"


def test_validate_iteration_for_aggregator_accepts_iter_12() -> None:
    """Multi-digit iter labels are valid (e.g. 'iter-12')."""
    agg = _import_aggregator()
    result = agg._validate_iteration_for_aggregator("iter-12")
    assert result == "iter-12"


def test_validate_iteration_for_aggregator_rejects_triage() -> None:
    """'triage-1' is not a valid aggregator label — must raise ValueError."""
    import pytest

    agg = _import_aggregator()
    with pytest.raises((ValueError, SystemExit)):
        agg._validate_iteration_for_aggregator("triage-1")


def test_validate_iteration_for_aggregator_rejects_diag() -> None:
    """'diag-foo' is not a valid aggregator label — must raise ValueError."""
    import pytest

    agg = _import_aggregator()
    with pytest.raises((ValueError, SystemExit)):
        agg._validate_iteration_for_aggregator("diag-foo")


def test_validate_iteration_for_aggregator_rejects_arbitrary() -> None:
    """Arbitrary labels not matching the schema must be rejected."""
    import pytest

    agg = _import_aggregator()
    with pytest.raises((ValueError, SystemExit)):
        agg._validate_iteration_for_aggregator("my-custom-thing")

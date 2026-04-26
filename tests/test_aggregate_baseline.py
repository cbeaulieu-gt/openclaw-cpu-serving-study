"""Tests for scripts/aggregate_baseline.py.

Smoke tests that verify the aggregation script produces a well-formed
markdown summary from the committed baseline JSONL.  Does NOT test
numerical precision exhaustively — the sanity ranges below catch gross
bugs and schema mismatches without hard-coding every median.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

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

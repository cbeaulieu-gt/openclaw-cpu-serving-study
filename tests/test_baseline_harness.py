"""Tests for the --iteration and --session validators in scripts/baseline.py.

Covers:
- ``_validate_iteration``: the ``type=`` callable for
  ``argparse.add_argument("--iteration")``.  Must accept canonical
  labels (``baseline``, ``iter-N``) and the new diagnostic prefixes
  (``triage-<suffix>``, ``diag-<suffix>``), and reject anything else.
- ``_validate_session``: the ``type=`` callable for
  ``argparse.add_argument("--session")``.  Must accept any positive
  integer (not just 1 and 2) so that out-of-band triage runs can use
  session ≥ 3 without polluting the canonical baseline rows.
- ``_run_pytest`` / ``_run_ruff``: subprocess timeout paths added in
  #10.  When the subprocess exceeds its timeout, the harness must
  return the zero/sentinel result cleanly without raising or hanging.

Neither import triggers the harness's runtime prerequisites (llama-server,
Docker, psutil, etc.) because we import the validators and scoring
helpers directly.
"""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

import scripts.baseline as baseline_mod

# Import only the validators — not the full harness — so these tests run
# without llama-server, Docker, or psutil being present.
from scripts.baseline import (
    _run_pytest,
    _run_ruff,
    _validate_iteration,
    _validate_session,
)


# ---------------------------------------------------------------------------
# _validate_iteration — accept cases
# ---------------------------------------------------------------------------


class TestValidateIterationAccepts:
    """Valid iteration labels must pass through unchanged."""

    def test_accepts_baseline(self) -> None:
        """The literal 'baseline' is accepted (Phase 1 backward-compat)."""
        assert _validate_iteration("baseline") == "baseline"

    def test_accepts_iter_1(self) -> None:
        """'iter-1' is the canonical label for the first iteration."""
        assert _validate_iteration("iter-1") == "iter-1"

    def test_accepts_iter_12(self) -> None:
        """Multi-digit iteration numbers are valid (e.g. 'iter-12')."""
        assert _validate_iteration("iter-12") == "iter-12"

    def test_accepts_iter_9(self) -> None:
        """Single-digit non-zero iteration numbers are valid."""
        assert _validate_iteration("iter-9") == "iter-9"

    # --- new: triage-* accept cases ---

    def test_accepts_triage_1(self) -> None:
        """'triage-1' is the simplest valid triage label."""
        assert _validate_iteration("triage-1") == "triage-1"

    def test_accepts_triage_t3_eaccess(self) -> None:
        """'triage-t3-eaccess' uses multi-segment suffix (letters + hyphens)."""
        assert _validate_iteration("triage-t3-eaccess") == "triage-t3-eaccess"

    def test_accepts_triage_iter1_quick(self) -> None:
        """'triage-iter1-quick' mixes letters, digits, and hyphens."""
        assert _validate_iteration("triage-iter1-quick") == "triage-iter1-quick"

    # --- new: diag-* accept cases ---

    def test_accepts_diag_foo(self) -> None:
        """'diag-foo' is the simplest valid general diagnostic label."""
        assert _validate_iteration("diag-foo") == "diag-foo"

    def test_accepts_diag_cold_start(self) -> None:
        """'diag-cold-start' uses a hyphenated multi-word suffix."""
        assert _validate_iteration("diag-cold-start") == "diag-cold-start"

    def test_accepts_diag_date_suffix(self) -> None:
        """'diag-2024-04-26' uses digit-heavy suffix (date-style)."""
        assert _validate_iteration("diag-2024-04-26") == "diag-2024-04-26"


# ---------------------------------------------------------------------------
# _validate_iteration — reject cases
# ---------------------------------------------------------------------------


class TestValidateIterationRejects:
    """Invalid labels must raise argparse.ArgumentTypeError."""

    def test_rejects_foo(self) -> None:
        """Arbitrary strings are rejected."""
        with pytest.raises(argparse.ArgumentTypeError):
            _validate_iteration("foo")

    def test_rejects_iter_0(self) -> None:
        """'iter-0' is rejected; iteration numbering starts at 1."""
        with pytest.raises(argparse.ArgumentTypeError):
            _validate_iteration("iter-0")

    def test_rejects_iter_1a(self) -> None:
        """Alphanumeric suffixes are rejected (e.g. 'iter-1a')."""
        with pytest.raises(argparse.ArgumentTypeError):
            _validate_iteration("iter-1a")

    def test_rejects_baseline_2(self) -> None:
        """'baseline-2' is rejected; only plain 'baseline' is valid."""
        with pytest.raises(argparse.ArgumentTypeError):
            _validate_iteration("baseline-2")

    # --- new: triage-* reject cases ---

    def test_rejects_triage_empty_suffix(self) -> None:
        """'triage-' with no suffix is rejected (empty suffix)."""
        with pytest.raises(argparse.ArgumentTypeError):
            _validate_iteration("triage-")

    def test_rejects_triage_double_hyphen(self) -> None:
        """'triage--double' has consecutive hyphens and is rejected."""
        with pytest.raises(argparse.ArgumentTypeError):
            _validate_iteration("triage--double")

    def test_rejects_triage_uppercase(self) -> None:
        """'triage-Foo' uses uppercase and is rejected."""
        with pytest.raises(argparse.ArgumentTypeError):
            _validate_iteration("triage-Foo")

    def test_rejects_triage_underscore(self) -> None:
        """'triage-foo_bar' contains an underscore and is rejected."""
        with pytest.raises(argparse.ArgumentTypeError):
            _validate_iteration("triage-foo_bar")

    # --- new: diag-* reject cases ---

    def test_rejects_diag_empty_suffix(self) -> None:
        """'diag-' with no suffix is rejected (empty suffix)."""
        with pytest.raises(argparse.ArgumentTypeError):
            _validate_iteration("diag-")

    def test_rejects_diag_trailing_hyphen(self) -> None:
        """'diag-foo-' has a trailing hyphen and is rejected."""
        with pytest.raises(argparse.ArgumentTypeError):
            _validate_iteration("diag-foo-")

    def test_rejects_diag_uppercase(self) -> None:
        """'diag-FOO' uses uppercase and is rejected."""
        with pytest.raises(argparse.ArgumentTypeError):
            _validate_iteration("diag-FOO")

    # --- cross-prefix reject case ---

    def test_rejects_triage_underscore_prefix(self) -> None:
        """'triage_1' uses underscore instead of hyphen as separator."""
        with pytest.raises(argparse.ArgumentTypeError):
            _validate_iteration("triage_1")


# ---------------------------------------------------------------------------
# _validate_session — accept cases
# ---------------------------------------------------------------------------


class TestValidateSessionAccepts:
    """Positive integer strings must be cast to int and returned."""

    def test_accepts_session_1(self) -> None:
        """Session 1 is the canonical first baseline session."""
        assert _validate_session("1") == 1

    def test_accepts_session_2(self) -> None:
        """Session 2 is the canonical second baseline session."""
        assert _validate_session("2") == 2

    def test_accepts_session_3(self) -> None:
        """Session 3 is valid (convention: triage / diagnostic runs)."""
        assert _validate_session("3") == 3

    def test_accepts_session_100(self) -> None:
        """Large session numbers are valid; no upper-bound constraint."""
        assert _validate_session("100") == 100


# ---------------------------------------------------------------------------
# _validate_session — reject cases
# ---------------------------------------------------------------------------


class TestValidateSessionRejects:
    """Non-positive or non-integer strings must raise ArgumentTypeError."""

    def test_rejects_zero(self) -> None:
        """Session 0 is not a positive integer and is rejected."""
        with pytest.raises(argparse.ArgumentTypeError):
            _validate_session("0")

    def test_rejects_negative(self) -> None:
        """Negative session numbers are rejected."""
        with pytest.raises(argparse.ArgumentTypeError):
            _validate_session("-1")

    def test_rejects_alpha(self) -> None:
        """Non-numeric strings are rejected."""
        with pytest.raises(argparse.ArgumentTypeError):
            _validate_session("abc")

    def test_rejects_empty(self) -> None:
        """Empty string is rejected."""
        with pytest.raises(argparse.ArgumentTypeError):
            _validate_session("")

    def test_rejects_float_string(self) -> None:
        """Float-looking strings (e.g. '1.5') are rejected."""
        with pytest.raises(argparse.ArgumentTypeError):
            _validate_session("1.5")


# ---------------------------------------------------------------------------
# _run_pytest — subprocess timeout path (per #10)
# ---------------------------------------------------------------------------


class TestRunPytestTimeout:
    """_run_pytest must return (0, 0) cleanly when pytest times out.

    The monkeypatch lowers PYTEST_TIMEOUT_S to 5 s so the test itself
    does not block for the full 120 s production value.  A real
    infinite-loop submission (``while True: pass``) is written to a
    temp directory and passed as the submission_dir so we exercise the
    real subprocess.run call path — not a mock — and confirm the
    TimeoutExpired handler fires and returns the sentinel.
    """

    def test_returns_zero_zero_on_timeout(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Infinite-loop submission causes pytest timeout; returns (0, 0).

        Verifies:
        - Return value is exactly (0, 0) — no exception propagates.
        - An ERROR-level log message containing "timed out" is emitted.
        - The whole call completes within PYTEST_TIMEOUT_S + 5 seconds
          (enforced by the monkeypatched 5 s value, so the wall-clock
          budget for this test is ≤ 10 s).
        """
        # Lower the timeout so the test is fast.
        monkeypatch.setattr(baseline_mod, "PYTEST_TIMEOUT_S", 5)

        # Write an infinite-loop submission file so pytest hangs on import.
        submission_dir = tmp_path / "submission"
        submission_dir.mkdir()
        (submission_dir / "solution.py").write_text(
            "def solve():\n    while True:\n        pass\n"
        )

        # Write a minimal test file that imports the submission to trigger
        # the hang at collection / import time.
        test_file = tmp_path / "test_t_timeout.py"
        test_file.write_text(
            "import sys\n"
            f"sys.path.insert(0, {str(submission_dir)!r})\n"
            "from solution import solve\n"
            "def test_dummy():\n"
            "    solve()\n"
        )

        # Monkeypatch REPO_ROOT so _run_pytest resolves to our temp test file.
        # _run_pytest builds: REPO_ROOT / "tests" / f"test_{task_id}.py"
        # We need that to resolve to test_file above.
        # task_id = "t_timeout" → REPO_ROOT / "tests" / "test_t_timeout.py"
        fake_root = tmp_path
        monkeypatch.setattr(baseline_mod, "REPO_ROOT", fake_root)
        (tmp_path / "tests").mkdir()
        (tmp_path / "tests" / "test_t_timeout.py").write_text(
            test_file.read_text()
        )

        import logging

        with caplog.at_level(logging.ERROR, logger="scripts.baseline"):
            result = _run_pytest("t_timeout", submission_dir)

        assert result == (0, 0), (
            f"Expected (0, 0) on timeout but got {result}"
        )
        assert any(
            "timed out" in record.message.lower()
            for record in caplog.records
        ), "Expected an ERROR-level 'timed out' log message"


# ---------------------------------------------------------------------------
# _run_ruff — subprocess timeout path (per #10)
# ---------------------------------------------------------------------------


class TestRunRuffTimeout:
    """_run_ruff must return 0 cleanly when ruff times out.

    Ruff on a single file never naturally hangs, so we use
    unittest.mock.patch to replace subprocess.run with a callable that
    raises subprocess.TimeoutExpired immediately.  This is the cleanest
    approach: we're testing harness behavior, not ruff itself.
    """

    def test_returns_zero_on_timeout(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Simulated ruff timeout; harness returns 0 and logs ERROR.

        Verifies:
        - Return value is 0 (not a fake violation count, per #10 — we
          log loudly instead of polluting the JSONL with a sentinel).
        - An ERROR-level log message containing "timed out" is emitted.
        - No exception propagates out of _run_ruff.
        """
        monkeypatch.setattr(baseline_mod, "RUFF_TIMEOUT_S", 5)

        def _fake_run(*args: object, **kwargs: object) -> None:
            """Immediately raise TimeoutExpired to simulate a ruff hang."""
            raise subprocess.TimeoutExpired(cmd=args[0], timeout=5)

        submission_dir = tmp_path / "submission"
        submission_dir.mkdir()

        import logging

        with patch("scripts.baseline.subprocess.run", side_effect=_fake_run):
            with caplog.at_level(logging.ERROR, logger="scripts.baseline"):
                result = _run_ruff(submission_dir)

        assert result == 0, (
            f"Expected 0 on ruff timeout but got {result}"
        )
        assert any(
            "timed out" in record.message.lower()
            for record in caplog.records
        ), "Expected an ERROR-level 'timed out' log message"


# ---------------------------------------------------------------------------
# LLAMA_KV_CACHE_TYPE -- env var resolution (per #4 / D-028 Iter-2)
# ---------------------------------------------------------------------------


class TestLlamaKvCacheType:
    """LLAMA_KV_CACHE_TYPE must resolve from the environment at import time.

    Tests use importlib.reload to re-evaluate module-level constants with a
    patched environment, then restore the original module state.  This mirrors
    the pattern for other env-var constants in scripts/baseline.py.
    """

    def test_unset_resolves_to_none(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """When LLAMA_KV_CACHE_TYPE is absent from the environment, the
        constant must be None (preserving Phase 1 + Iter-1 f16 KV behavior).
        """
        import importlib

        monkeypatch.delenv("LLAMA_KV_CACHE_TYPE", raising=False)
        importlib.reload(baseline_mod)
        assert baseline_mod.LLAMA_KV_CACHE_TYPE is None

    def test_set_to_q4_0_resolves_to_string(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """When LLAMA_KV_CACHE_TYPE is set to 'q4_0', the constant must equal
        that string so llama-server receives the correct --cache-type-k/v args.
        """
        import importlib

        monkeypatch.setenv("LLAMA_KV_CACHE_TYPE", "q4_0")
        importlib.reload(baseline_mod)
        assert baseline_mod.LLAMA_KV_CACHE_TYPE == "q4_0"

    def test_set_to_q8_0_resolves_to_string(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """When LLAMA_KV_CACHE_TYPE is set to 'q8_0', the constant must equal
        that string (validates any non-None value is passed through verbatim).
        """
        import importlib

        monkeypatch.setenv("LLAMA_KV_CACHE_TYPE", "q8_0")
        importlib.reload(baseline_mod)
        assert baseline_mod.LLAMA_KV_CACHE_TYPE == "q8_0"

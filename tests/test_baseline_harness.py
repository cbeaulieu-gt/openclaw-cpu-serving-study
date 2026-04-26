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

Neither import triggers the harness's runtime prerequisites (llama-server,
Docker, psutil, etc.) because we import the validators directly.
"""

from __future__ import annotations

import argparse

import pytest

# Import only the validators — not the full harness — so these tests run
# without llama-server, Docker, or psutil being present.
from scripts.baseline import _validate_iteration, _validate_session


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

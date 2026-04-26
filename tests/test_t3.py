"""Functional tests for T3 — refactored input-parser submission.

Asserts two distinct things about the agent's submission:

1. **File-split mandate** — the submission must provide *both* ``parser.py``
   and ``validators.py`` (the rubric explicitly requires the two-file
   structure; a single-file submission is a prompt-following failure).

2. **Behavioral correctness** — ``parse_records(text)`` in ``parser.py``
   handles seven enumerated edge cases correctly.

The submission directory is resolved via the ``SUBMISSION_DIR`` environment
variable (if set) or the conventional ``submissions/t3/`` path relative to
the repository root.

Import strategy: ``parser.py`` is loaded via ``importlib`` with
``submission_dir`` added temporarily to ``sys.path`` for the duration of the
module load.  This ensures that any ``from validators import ...`` statement
inside ``parser.py`` resolves correctly without leaving ``sys.path`` mutated
after the fixture teardown.
"""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path
from types import ModuleType
from typing import Optional

import pytest


# ---------------------------------------------------------------------------
# Submission resolution
# ---------------------------------------------------------------------------

def _submission_dir() -> Path:
    """Resolve the directory that contains the T3 submission files.

    Returns:
        The directory as a :class:`pathlib.Path`.  When the ``SUBMISSION_DIR``
        environment variable is set its value is used directly; otherwise the
        path ``<repo_root>/submissions/t3/`` is returned.
    """
    override = os.environ.get("SUBMISSION_DIR")
    if override:
        return Path(override)
    repo_root = Path(__file__).parent.parent
    return repo_root / "submissions" / "t3"


def _load_parser_module(submission_dir: Path) -> Optional[ModuleType]:
    """Dynamically load ``parser.py`` with ``submission_dir`` on ``sys.path``.

    ``sys.path`` is restored to its original state after loading so that the
    temporary entry does not persist into subsequent tests.

    Args:
        submission_dir: Directory containing ``parser.py`` (and optionally
            ``validators.py`` which ``parser.py`` may import).

    Returns:
        The loaded ``parser`` module, or ``None`` if ``parser.py`` is absent.
    """
    parser_path = submission_dir / "parser.py"
    if not parser_path.exists():
        return None

    str_dir = str(submission_dir)
    # Prepend submission_dir so that `from validators import ...` resolves.
    sys.path.insert(0, str_dir)
    try:
        spec = importlib.util.spec_from_file_location(
            "parser", parser_path
        )
        module = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
        spec.loader.exec_module(module)  # type: ignore[union-attr]
    finally:
        # Always restore sys.path, even if exec_module raises.
        sys.path.remove(str_dir)

    return module


# ---------------------------------------------------------------------------
# File-split mandate (must run before any behavior tests)
# ---------------------------------------------------------------------------

def test_file_split_mandate() -> None:
    """Assert both parser.py and validators.py exist in the submission.

    The rubric mandates a two-file split; a single-file implementation fails
    this test regardless of behavioral correctness.
    """
    submission_dir = _submission_dir()

    assert (submission_dir / "parser.py").exists(), (
        f"Missing submission file: {submission_dir / 'parser.py'}\n"
        "The prompt requires parser.py in the submission directory.  "
        "Set SUBMISSION_DIR env var to override the default location."
    )
    assert (submission_dir / "validators.py").exists(), (
        f"Missing submission file: {submission_dir / 'validators.py'}\n"
        "The rubric mandates a two-file split (parser.py + validators.py).  "
        "A single-file implementation does not satisfy the file-split "
        "requirement, even if parse_records() behaves correctly."
    )


# ---------------------------------------------------------------------------
# Fixture
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def parser_module() -> ModuleType:
    """Return the loaded parser module, failing clearly if missing.

    Returns:
        The imported ``parser`` module exposing ``parse_records``.

    Raises:
        AssertionError: If ``parser.py`` is absent, with a clear message.
    """
    submission_dir = _submission_dir()
    path = submission_dir / "parser.py"
    assert path.exists(), (
        f"Submission file not found: {path}\n"
        "Cannot run behavioral tests without parser.py.  "
        "Set SUBMISSION_DIR env var to override the default location."
    )
    module = _load_parser_module(submission_dir)
    assert module is not None, f"Failed to load parser module from {path}"
    return module


# ---------------------------------------------------------------------------
# Behavioral test cases
# ---------------------------------------------------------------------------

# Each entry: (case_id, input_text, expected_output)
# ``None`` is used directly for the none_input case to test the function's
# handling of non-string input.
_CASES = [
    (
        "valid_two_records",
        "alice,30,a@x.com\nbob,25,b@x.com",
        [
            {"name": "alice", "age": 30, "email": "a@x.com"},
            {"name": "bob", "age": 25, "email": "b@x.com"},
        ],
    ),
    (
        "empty_string",
        "",
        [],
    ),
    (
        "none_input",
        None,
        [],
    ),
    (
        "missing_field",
        "alice,30",
        [],
    ),
    (
        "non_int_age",
        "alice,thirty,a@x.com",
        [],
    ),
    (
        "trailing_newline",
        "alice,30,a@x.com\n",
        [{"name": "alice", "age": 30, "email": "a@x.com"}],
    ),
    (
        "blank_line_skipped",
        "alice,30,a@x.com\n  \nbob,25,b@x.com",
        [
            {"name": "alice", "age": 30, "email": "a@x.com"},
            {"name": "bob", "age": 25, "email": "b@x.com"},
        ],
    ),
]


@pytest.mark.parametrize(
    "text, expected",
    [(text, expected) for _, text, expected in _CASES],
    ids=[case_id for case_id, *_ in _CASES],
)
def test_parse_records(
    parser_module: ModuleType,
    text: Optional[str],
    expected: list[dict],
) -> None:
    """Assert parse_records handles each edge case per the rubric contract.

    Args:
        parser_module: The dynamically loaded submission module (fixture).
        text: Input passed to ``parse_records``.  May be ``None`` to exercise
            the none-input guard.
        expected: The expected list of record dicts.  Records with invalid
            fields (missing, non-integer age, etc.) must be silently skipped;
            no exceptions should be raised.
    """
    result = parser_module.parse_records(text)

    assert result == expected, (
        f"parse_records({text!r})\n"
        f"  Expected: {expected!r}\n"
        f"  Got:      {result!r}"
    )

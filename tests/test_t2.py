"""Functional tests for T2 — two-sum submission.

Dynamically imports ``two_sum.py`` from the agent's submission directory and
exercises ``two_sum(nums, target)`` across five deterministic input cases.
The submission directory is resolved via the ``SUBMISSION_DIR`` environment
variable (if set) or the conventional ``submissions/t2/`` path relative to
the repository root.

Correctness is order-insensitive: ``sorted(result) == sorted(expected)``
rather than tuple equality, matching the rubric contract that the function
may return the pair in either order.
"""

from __future__ import annotations

import importlib.util
import os
from pathlib import Path
from types import ModuleType
from typing import Optional

import pytest


# ---------------------------------------------------------------------------
# Submission resolution
# ---------------------------------------------------------------------------

def _submission_dir() -> Path:
    """Resolve the directory that contains the T2 submission file.

    Returns:
        The directory as a :class:`pathlib.Path`.  When the ``SUBMISSION_DIR``
        environment variable is set its value is used directly; otherwise the
        path ``<repo_root>/submissions/t2/`` is returned.
    """
    override = os.environ.get("SUBMISSION_DIR")
    if override:
        return Path(override)
    repo_root = Path(__file__).parent.parent
    return repo_root / "submissions" / "t2"


def _load_two_sum_module() -> Optional[ModuleType]:
    """Dynamically load ``two_sum.py`` without mutating ``sys.path``.

    Returns:
        The loaded module, or ``None`` if the file does not exist.
    """
    path = _submission_dir() / "two_sum.py"
    if not path.exists():
        return None
    spec = importlib.util.spec_from_file_location("two_sum", path)
    module = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    return module


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def two_sum_module() -> ModuleType:
    """Return the loaded two_sum module, skipping the suite if missing.

    Returns:
        The imported ``two_sum`` module.

    Raises:
        pytest.fail: If the submission file is absent, with a clear message
            pointing to the expected path rather than an opaque ImportError.
    """
    submission_dir = _submission_dir()
    path = submission_dir / "two_sum.py"
    assert path.exists(), (
        f"Submission file not found: {path}\n"
        "Expected the agent to place two_sum.py under the submission "
        "directory.  Set SUBMISSION_DIR env var to override the default "
        "location."
    )
    module = _load_two_sum_module()
    assert module is not None, f"Failed to load module from {path}"
    return module


# ---------------------------------------------------------------------------
# Parametrized test cases
# ---------------------------------------------------------------------------

# Each entry: (case_id, nums, target, expected_pair)
# Order-insensitive: test uses sorted() comparison.
_CASES = [
    (
        "small",
        [2, 7, 11, 15],
        9,
        (2, 7),
    ),
    (
        "larger",
        [3, 2, 4, 1, 5, 8],
        13,
        (5, 8),
    ),
    (
        "negatives",
        [-3, 4, 1, -7, 2],
        -1,
        (-3, 2),
    ),
    (
        "duplicates",
        [3, 3, 4, 5],
        6,
        (3, 3),
    ),
    (
        "target_zero",
        [-5, 5, 1, 2],
        0,
        (-5, 5),
    ),
]


@pytest.mark.parametrize(
    "nums, target, expected",
    [(nums, target, expected) for _, nums, target, expected in _CASES],
    ids=[case_id for case_id, *_ in _CASES],
)
def test_two_sum(
    two_sum_module: ModuleType,
    nums: list[int],
    target: int,
    expected: tuple[int, int],
) -> None:
    """Assert two_sum returns the correct pair (order-insensitive).

    Args:
        two_sum_module: The dynamically loaded submission module (fixture).
        nums: Input list of integers.
        target: Target sum.
        expected: The expected pair of integers that sum to ``target``.
    """
    result = two_sum_module.two_sum(nums, target)

    assert sorted(result) == sorted(expected), (
        f"two_sum({nums!r}, {target!r})\n"
        f"  Expected (any order): {sorted(expected)}\n"
        f"  Got:                  {sorted(result)}"
    )

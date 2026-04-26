"""Functional test for T1 — Hello World submission.

Runs the agent-produced ``hello.py`` as a subprocess and asserts exact
stdout, clean exit, and empty stderr.  The submission is located via the
``SUBMISSION_DIR`` environment variable (if set) or falls back to the
conventional ``submissions/t1/`` directory relative to the repository root.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def _submission_dir() -> Path:
    """Resolve the directory that contains the T1 submission file.

    Returns:
        The directory as a :class:`pathlib.Path`.  When the ``SUBMISSION_DIR``
        environment variable is set its value is used directly; otherwise the
        path ``<repo_root>/submissions/t1/`` is returned.
    """
    override = os.environ.get("SUBMISSION_DIR")
    if override:
        return Path(override)
    # Walk up from this file's location to the repo root, then descend.
    repo_root = Path(__file__).parent.parent
    return repo_root / "submissions" / "t1"


def test_hello_world_stdout() -> None:
    """Assert that hello.py prints exactly 'Hello World\\n' and exits cleanly.

    Locates ``hello.py`` under the resolved submission directory, runs it with
    the current Python interpreter as a subprocess, and asserts three
    invariants:

    1. The file exists (clear failure message when the submission is missing).
    2. The process exits with code 0.
    3. Stdout is the string ``"Hello World\\n"`` — nothing more, nothing less.
    4. Stderr is empty.
    """
    submission_dir = _submission_dir()
    hello_path = submission_dir / "hello.py"

    assert hello_path.exists(), (
        f"Submission file not found: {hello_path}\n"
        "Expected the agent to place hello.py under the submission "
        "directory.  Set SUBMISSION_DIR env var to override the default "
        "location."
    )

    result = subprocess.run(
        [sys.executable, str(hello_path)],
        capture_output=True,
        text=True,
        timeout=10,
    )

    assert result.returncode == 0, (
        f"hello.py exited with code {result.returncode}.\n"
        f"stderr: {result.stderr!r}"
    )
    assert result.stdout == "Hello World\n", (
        f"Unexpected stdout.\n"
        f"Expected: {b'Hello World\\n'!r}\n"
        f"Got:      {result.stdout!r}"
    )
    assert result.stderr == "", (
        f"Expected empty stderr, got: {result.stderr!r}"
    )

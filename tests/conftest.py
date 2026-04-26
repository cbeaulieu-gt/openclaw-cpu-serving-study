"""Pytest configuration for the open-claw-agent test suite.

Adds the worktree root to ``sys.path`` so that ``scripts.*`` modules
are importable in unit tests without packaging the project.
"""

from __future__ import annotations

import sys
from pathlib import Path

# <worktree>/tests/../  => worktree root
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

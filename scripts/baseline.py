"""Phase 1 baseline measurement harness for the open-claw-agent project.

Starts llama-server, runs openclaw against the three task prompts (t1, t2,
t3) for N measurement runs per task (default N=3), collects telemetry, scores
each run against docs/references/methodology.md § 1, and appends JSON rows to
artifacts/perf-logs/baseline-runs.jsonl.

Usage::

    python scripts/baseline.py --session SESSION [--n N] [--task t1,t2,t3]
                                [--skip-warmup] [--iteration LABEL]

    --session    Required. Positive integer. Labels the session in the
                 perf log.  Sessions 1 and 2 are the canonical Phase 1
                 baseline sessions (run --session 1 first, inspect, then
                 run --session 2).  Sessions ≥ 3 are conventionally used
                 for triage / diagnostic runs whose rows are kept
                 separate from the canonical baseline rollup.
                 The harness does NOT auto-run both sessions.
    --iteration  Iteration label written to each row's ``iteration``
                 field. Must be one of:
                   - ``baseline`` (Phase 1 canonical)
                   - ``iter-N`` where N ≥ 1 (Phase 2+ iterations)
                   - ``triage-<suffix>`` (triage / one-off diagnostics)
                   - ``diag-<suffix>`` (general diagnostic runs)
                 where <suffix> is lowercase letters, digits, and hyphens
                 (no consecutive hyphens, no trailing hyphen).
                 Defaults to ``baseline`` for Phase 1 reproducibility.
    --n        Measurement runs per task (default: 3).
    --task     Comma-separated subset of tasks (default: t1,t2,t3).
    --skip-warmup  Skip the 1-run warm-up (debugging only).

Environment variables
---------------------
LLAMA_SERVER_BINARY
    Path to the llama-server executable.
    Default: ``C:/tools/llama.cpp/b8922/llama-server.exe``

LLAMA_THREADS
    Number of threads for token decode (-t flag).
    Default: ``8``

LLAMA_THREADS_BATCH
    Number of threads for prompt eval / batch processing (-tb flag).
    Default: ``8``

LLAMA_MODEL_PATH
    Path to the GGUF model file llama-server loads.
    Default: ``I:\\ai\\open-claw-agent-models\\qwen3.5-0.8b-q8_0.gguf``
    (the relocated D-029 path — lives outside the repo so artifact
    lifecycle decouples from git branch lifecycle).
    Phase 2 iters override to point at a smaller quant
    (e.g. Q4_K_M, Q3_K_M) without modifying the script.

LLAMA_REASONING_BUDGET
    Optional positive integer. When set, passes
    ``--reasoning-budget <N>`` to llama-server at startup, capping
    per-request thinking tokens. Default: unset (llama-server
    defaults to INT_MAX, i.e. unlimited reasoning). Phase 1 baseline
    runs with this unset to preserve original behavior; diagnostic /
    Phase 2 runs may set it to bound runaway thinking (default
    INT_MAX observed in Phase 1 baseline re-run logs).

LLAMA_KV_CACHE_TYPE
    Optional KV cache quantization type (per #4 / D-028 Iter-2).
    When set (e.g. ``"q4_0"``, ``"q8_0"``), passes
    ``--cache-type-k <type> --cache-type-v <type>`` to llama-server
    at startup, applying the same quantization to both K and V
    tensors. Default: unset (llama-server uses f16 KV cache).
    Phase 1 baseline and Iter-1 run with this unset. Iter-2 sets it
    to ``"q4_0"`` to isolate KV-cache bandwidth as a bottleneck
    (knob B isolation per D-028).

Dependencies (install before running)::

    pip install psutil pytest pytest-json-report ruff

Python 3.9+ required (uses pathlib, subprocess list args, f-strings).
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

LLAMA_SERVER_BINARY_DEFAULT = "C:/tools/llama.cpp/b8922/llama-server.exe"

# Default GGUF model path. Phase 1 baseline uses Q8_0 weights; Phase 2 iters
# override via LLAMA_MODEL_PATH env var to point at Q4_K_M / Q3_K_M / etc.
# Lives outside the repo (D-029) so the artifact lifecycle decouples from
# the git branch lifecycle.
LLAMA_MODEL_PATH = os.environ.get(
    "LLAMA_MODEL_PATH",
    r"I:\ai\open-claw-agent-models\qwen3.5-0.8b-q8_0.gguf",
)

# D-023: Cap llama-server threads for consumer-hardware representativeness.
# Default 8 reflects a typical consumer laptop / mid-range desktop. Override
# via env var for Phase 2 hardware-tuning iterations or platform differences.
# -t and -tb are kept as separate values so iterations can test e.g. "more
# threads for prefill, fewer for decode" independently.
LLAMA_THREADS_DEFAULT = 8
LLAMA_THREADS = int(os.getenv("LLAMA_THREADS", str(LLAMA_THREADS_DEFAULT)))
LLAMA_THREADS_BATCH = int(os.getenv(
    "LLAMA_THREADS_BATCH", str(LLAMA_THREADS_DEFAULT)
))

# Optional hard cap on llama-server's reasoning budget (per-request thinking
# tokens). When unset, llama-server defaults to INT_MAX (effectively
# unlimited) — observed in Phase 1 baseline re-run as the cause of T3 hard
# timeouts. Set to a positive integer to add `--reasoning-budget <N>` to
# llama-server's startup args. Phase 1 baseline runs with this UNSET to
# preserve original behavior; diagnostic / Phase 2 runs that need a hard
# cap should set this explicitly.
_raw_reasoning_budget = os.environ.get("LLAMA_REASONING_BUDGET")
LLAMA_REASONING_BUDGET: Optional[int] = (
    int(_raw_reasoning_budget) if _raw_reasoning_budget else None
)

# Optional KV cache quantization type (per #4 / D-028 Iter-2). When set
# (e.g. "q4_0", "q8_0"), passes `--cache-type-k <type> --cache-type-v <type>`
# to llama-server at startup, applying the same quantization level to both
# K and V tensors. Leave unset (None) for the f16 default -- Phase 1 baseline
# and Iter-1 ran with this unset. Iter-2 sets it to "q4_0".
LLAMA_KV_CACHE_TYPE: Optional[str] = os.environ.get("LLAMA_KV_CACHE_TYPE")

LLAMA_SERVER_PORT = 8080
LLAMA_SERVER_HOST = "0.0.0.0"
LLAMA_SERVER_HEALTH_URL = f"http://127.0.0.1:{LLAMA_SERVER_PORT}/health"
LLAMA_SERVER_STARTUP_TIMEOUT_S = 60
LLAMA_SERVER_CONTEXT = 32768

# D-024: Workspace template file set. These files are pre-populated into every
# per-run workspace from configs/workspace-template/. AGENTS.md, TOOLS.md,
# HEARTBEAT.md are openclaw's canonical templates extracted from the image at
# /app/docs/reference/templates/ (D-009 image digest). IDENTITY.md, USER.md,
# SOUL.md are our generalist benchmark-aware identity files (D-016 / D-022).
# BOOTSTRAP.md is intentionally absent — its absence is the canonical
# "already bootstrapped" signal.
WORKSPACE_TEMPLATE_FILES = (
    "AGENTS.md",
    "HEARTBEAT.md",
    "IDENTITY.md",
    "SOUL.md",
    "TOOLS.md",
    "USER.md",
)

OPENCLAW_IMAGE = "ghcr.io/openclaw/openclaw:2026.4.23"
OPENCLAW_MODEL_ID = "local/qwen3.5-0.8b-q8_0"
OPENCLAW_TIMEOUT_S = 600  # 10 min per task run

# Timeout for the post-run pytest scoring subprocess (per #10). Agent
# submissions are tiny; >2 min indicates an infinite loop or deadlock
# in the submitted code. On timeout, pytest is killed and the run is
# scored as 0 tests passed.
PYTEST_TIMEOUT_S = 120

# Timeout for the post-run ruff lint subprocess (per #10). Should
# never be approached in practice — ruff on a single submission file
# completes in < 1s. Set high enough to absorb cold-start; not high
# enough to mask a hang.
RUFF_TIMEOUT_S = 30

RSS_SAMPLE_INTERVAL_S = 0.2  # 200 ms

TASKS_ALL = ["t1", "t2", "t3"]

# Perf log schema version — bump if the row schema changes.
LOG_SCHEMA_VERSION = 1

# ---------------------------------------------------------------------------
# Repo-root resolution (works regardless of invocation cwd)
# ---------------------------------------------------------------------------

# This script lives at <repo>/scripts/baseline.py, so the repo root is one
# level up from the directory containing this file.
REPO_ROOT = Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------------------
# Logging setup
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("baseline")

# ---------------------------------------------------------------------------
# Dependency check
# ---------------------------------------------------------------------------

# Regex to parse pytest terminal summary line, e.g.:
#   "3 passed" | "2 passed, 1 failed" | "1 failed"
_PYTEST_SUMMARY_RE = re.compile(
    r"(?:(\d+) passed)?(?:,\s*)?(?:(\d+) failed)?",
)

# Regex to parse llama-server per-request timing lines (stdout).
# Example lines:
#   prompt eval time =    456.78 ms /    67 tokens (...)
#          eval time =   6234.56 ms /   420 tokens (...)
_PREFILL_RE = re.compile(
    r"prompt eval time\s*=\s*([\d.]+)\s*ms\s*/\s*(\d+)\s*tokens"
)
_DECODE_RE = re.compile(
    r"^\s*eval time\s*=\s*([\d.]+)\s*ms\s*/\s*(\d+)\s*tokens",
    re.MULTILINE,
)

# Valid iteration labels. Four accepted forms:
#   baseline          — Phase 1 canonical label.
#   iter-N            — Phase 2+ label; N is a positive integer, no
#                       leading zero (e.g. "iter-1", "iter-12").
#   triage-<suffix>   — Triage / one-off diagnostic run.
#   diag-<suffix>     — General diagnostic run.
# For the triage-/diag- forms the suffix must be one or more lowercase
# letters, digits, or hyphens, with no consecutive hyphens and no
# trailing hyphen.  The negative-lookahead ``(?!.*--)`` enforces the
# no-consecutive-hyphen rule; the anchor ``[a-z0-9]$`` enforces the
# no-trailing-hyphen rule and requires a non-empty suffix.
_ITERATION_RE = re.compile(
    r"^("
    r"baseline"
    r"|iter-[1-9]\d*"
    r"|triage-(?!.*--)[a-z0-9][a-z0-9-]*[a-z0-9]|triage-[a-z0-9]"
    r"|diag-(?!.*--)[a-z0-9][a-z0-9-]*[a-z0-9]|diag-[a-z0-9]"
    r")$"
)


def _validate_iteration(value: str) -> str:
    """Validate the --iteration argument value.

    Enforces the label contract so perf-log rows are always tagged with
    a parseable iteration string.  Used as the ``type=`` callable for
    ``argparse.add_argument("--iteration")``.

    Valid forms:

    - ``"baseline"`` — Phase 1 label (default; backward-compatible).
    - ``"iter-N"`` — Phase 2+ label where *N* is a positive integer
      (no leading zero; e.g. ``"iter-1"``, ``"iter-12"``).
    - ``"triage-<suffix>"`` — triage / one-off diagnostic run
      (e.g. ``"triage-1"``, ``"triage-t3-eaccess"``).
    - ``"diag-<suffix>"`` — general diagnostic run
      (e.g. ``"diag-foo"``, ``"diag-cold-start"``).

    For the ``triage-`` and ``diag-`` forms the suffix must consist of
    lowercase letters, digits, and hyphens, with no consecutive hyphens
    and no trailing hyphen.

    Args:
        value: Raw string supplied by the user on the command line.

    Returns:
        The validated string, unchanged.

    Raises:
        argparse.ArgumentTypeError: If *value* does not satisfy any of
            the four accepted patterns.
    """
    if not _ITERATION_RE.match(value):
        raise argparse.ArgumentTypeError(
            f"Invalid --iteration value: {value!r}. Must be one of:\n"
            "  - 'baseline' for canonical Phase 1 measurement\n"
            "  - 'iter-N' where N is a positive integer"
            " (e.g. 'iter-1', 'iter-12')\n"
            "  - 'triage-<suffix>' for triage / one-off diagnostic runs"
            " (e.g. 'triage-1', 'triage-t3-eaccess')\n"
            "  - 'diag-<suffix>' for general diagnostic runs"
            " (e.g. 'diag-foo', 'diag-cold-start')\n"
            "where <suffix> is lowercase letters, digits, and hyphens"
            " (no consecutive hyphens, no trailing hyphen)."
        )
    return value


def _validate_session(value: str) -> int:
    """Validate the --session argument value.

    Casts *value* to ``int`` and rejects anything less than 1.  Used as
    the ``type=`` callable for ``argparse.add_argument("--session")``.

    Sessions 1 and 2 are the canonical Phase 1 baseline sessions.
    Sessions ≥ 3 are conventionally used for triage / diagnostic runs
    (rows tagged ``--iteration triage-*`` or ``--iteration diag-*``).
    Aggregation in ``aggregate_baseline.py`` excludes diagnostic rows
    from the canonical summary regardless of session number.

    Args:
        value: Raw string supplied by the user on the command line.

    Returns:
        The session number as a positive ``int``.

    Raises:
        argparse.ArgumentTypeError: If *value* cannot be cast to ``int``
            or is less than 1.
    """
    try:
        session = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(
            "--session must be a positive integer"
        )
    if session < 1:
        raise argparse.ArgumentTypeError(
            "--session must be a positive integer"
        )
    return session


def _check_dependencies() -> None:
    """Verify required tools are importable/runnable; exit with instructions.

    Checks for ``psutil``, ``pytest``, and ``ruff``.  If any are missing,
    prints a single install command and exits with code 1 so the user knows
    exactly what to do before their first run.

    Returns:
        None

    Raises:
        SystemExit: If any required dependency is missing.
    """
    missing: list[str] = []

    try:
        import psutil  # noqa: F401  (checked at import time only)
    except ImportError:
        missing.append("psutil")

    pytest_result = subprocess.run(
        [sys.executable, "-m", "pytest", "--version"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if pytest_result.returncode != 0:
        missing.append("pytest")

    ruff_result = subprocess.run(
        ["ruff", "--version"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if ruff_result.returncode != 0:
        missing.append("ruff")

    if missing:
        print(
            "ERROR: Missing required dependencies: "
            + ", ".join(missing)
            + "\n"
            "Install with:\n"
            "  pip install psutil pytest pytest-json-report ruff",
            file=sys.stderr,
        )
        sys.exit(1)


# ---------------------------------------------------------------------------
# llama-server lifecycle
# ---------------------------------------------------------------------------


def _find_llama_server_binary() -> Path:
    """Resolve the llama-server binary path from env or default.

    Returns:
        Path to the llama-server binary.

    Raises:
        FileNotFoundError: If the resolved binary does not exist on disk.
    """
    raw = os.environ.get("LLAMA_SERVER_BINARY", LLAMA_SERVER_BINARY_DEFAULT)
    path = Path(raw)
    if not path.exists():
        raise FileNotFoundError(
            f"llama-server binary not found: {path}\n"
            "Set LLAMA_SERVER_BINARY env var to the correct path."
        )
    return path


def _next_session_log_path() -> Path:
    """Return a new, non-colliding llama-server session log path.

    Logs are written to artifacts/perf-logs/_runtime/ (gitignored).  The
    function scans existing ``llama-server-session*.log`` files and
    picks the next integer suffix.

    Returns:
        Absolute path for the new session log file.
    """
    runtime_dir = REPO_ROOT / "artifacts" / "perf-logs" / "_runtime"
    runtime_dir.mkdir(parents=True, exist_ok=True)
    existing = list(runtime_dir.glob("llama-server-session*.log"))
    n = len(existing) + 1
    return runtime_dir / f"llama-server-session{n}.log"


def _start_llama_server(
    session_log_path: Path,
) -> tuple["subprocess.Popen[bytes]", Path]:
    """Launch llama-server and wait until its /health endpoint responds 200.

    Args:
        session_log_path: Path where llama-server stdout+stderr are written.

    Returns:
        A tuple of ``(proc, session_log_path)`` where ``proc`` is the
        running :class:`subprocess.Popen` object and ``session_log_path``
        is the log path (passed through for caller convenience).

    Raises:
        FileNotFoundError: If the binary or model file cannot be found.
        RuntimeError: If the server does not become healthy within
            ``LLAMA_SERVER_STARTUP_TIMEOUT_S`` seconds.
    """
    binary = _find_llama_server_binary()
    model_path = Path(LLAMA_MODEL_PATH)
    if not model_path.exists():
        raise FileNotFoundError(
            f"Model file not found: {model_path}\n"
            "Set LLAMA_MODEL_PATH to an existing GGUF file, or rebuild the "
            "ladder via scripts/build-gguf-ladder.ps1 (default OutputDir: "
            r"I:\ai\open-claw-agent-models\)."
        )

    cmd = [
        str(binary),
        "-m", str(model_path),
        "-c", str(LLAMA_SERVER_CONTEXT),
        # -fit off / --cache-ram 0: disable auto-tuning + prompt cache for reproducibility (D-021)
        "-fit", "off",
        "--cache-ram", "0",
        # -t / -tb: cap threads for consumer-hardware representativeness (D-023)
        "-t", str(LLAMA_THREADS),
        "-tb", str(LLAMA_THREADS_BATCH),
        "--port", str(LLAMA_SERVER_PORT),
        "--host", LLAMA_SERVER_HOST,
    ]
    if LLAMA_REASONING_BUDGET is not None:
        cmd.extend(["--reasoning-budget", str(LLAMA_REASONING_BUDGET)])
    if LLAMA_KV_CACHE_TYPE is not None:
        cmd.extend([
            "--cache-type-k", LLAMA_KV_CACHE_TYPE,
            "--cache-type-v", LLAMA_KV_CACHE_TYPE,
        ])
    log.info(
        "LLAMA_THREADS=%d LLAMA_THREADS_BATCH=%d "
        "LLAMA_MODEL_PATH=%s LLAMA_REASONING_BUDGET=%s "
        "LLAMA_KV_CACHE_TYPE=%s",
        LLAMA_THREADS,
        LLAMA_THREADS_BATCH,
        LLAMA_MODEL_PATH,
        LLAMA_REASONING_BUDGET,
        LLAMA_KV_CACHE_TYPE,
    )
    log.info("Starting llama-server: %s", " ".join(cmd))
    log_fh = open(session_log_path, "wb")  # noqa: WPS515 (context managed below)
    proc = subprocess.Popen(
        cmd,
        stdout=log_fh,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
    )

    deadline = time.monotonic() + LLAMA_SERVER_STARTUP_TIMEOUT_S
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(
                LLAMA_SERVER_HEALTH_URL, timeout=2
            ) as resp:
                if resp.status == 200:
                    log.info(
                        "llama-server ready (pid=%d, log=%s)",
                        proc.pid,
                        session_log_path,
                    )
                    return proc, session_log_path
        except (urllib.error.URLError, OSError):
            pass

        if proc.poll() is not None:
            log_fh.close()
            raise RuntimeError(
                f"llama-server exited early (code={proc.returncode}). "
                f"See {session_log_path} for details."
            )
        time.sleep(1)

    proc.terminate()
    log_fh.close()
    raise RuntimeError(
        f"llama-server did not become healthy within "
        f"{LLAMA_SERVER_STARTUP_TIMEOUT_S}s. "
        f"See {session_log_path} for details."
    )


def _stop_llama_server(proc: "subprocess.Popen[bytes]") -> None:
    """Terminate llama-server cleanly, escalating to SIGKILL if needed.

    Args:
        proc: The running llama-server Popen object.

    Returns:
        None
    """
    log.info("Stopping llama-server (pid=%d)...", proc.pid)
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        log.warning("llama-server did not stop; sending kill.")
        proc.kill()
        proc.wait()
    log.info("llama-server stopped.")


# ---------------------------------------------------------------------------
# RSS sampler thread
# ---------------------------------------------------------------------------


class RssSampler:
    """Background thread that polls llama-server's resident set size.

    Samples ``psutil.Process(pid).memory_info().rss`` every
    ``RSS_SAMPLE_INTERVAL_S`` seconds.  Call :meth:`start` when the
    openclaw subprocess begins, :meth:`stop` when it finishes.  Read
    :attr:`peak_rss_mib` afterwards.

    Attributes:
        pid: PID of the llama-server process to monitor.
        peak_rss_mib: Peak RSS observed in MiB (0 until :meth:`stop` is
            called).
    """

    def __init__(self, pid: int) -> None:
        """Initialise the sampler for a given process PID.

        Args:
            pid: PID of the process whose RSS should be tracked.
        """
        self.pid = pid
        self.peak_rss_mib: float = 0.0
        self._stop_event = threading.Event()
        self._thread = threading.Thread(
            target=self._run, daemon=True, name="rss-sampler"
        )

    def start(self) -> None:
        """Start the background sampling thread.

        Returns:
            None
        """
        self._thread.start()

    def stop(self) -> None:
        """Signal the sampling thread to stop and wait for it to finish.

        Returns:
            None
        """
        self._stop_event.set()
        self._thread.join()

    def _run(self) -> None:
        """Thread body: poll RSS until the stop event is set.

        Returns:
            None
        """
        try:
            import psutil

            proc = psutil.Process(self.pid)
            while not self._stop_event.is_set():
                try:
                    rss_bytes = proc.memory_info().rss
                    rss_mib = rss_bytes / (1024 * 1024)
                    if rss_mib > self.peak_rss_mib:
                        self.peak_rss_mib = rss_mib
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    break
                time.sleep(RSS_SAMPLE_INTERVAL_S)
        except Exception as exc:  # noqa: BLE001 (broad catch in thread)
            log.warning("RSS sampler error: %s", exc)


# ---------------------------------------------------------------------------
# Workspace helpers
# ---------------------------------------------------------------------------


def _make_temp_workspace(parent: Path) -> Path:
    """Create the openclaw workspace inside ``parent`` and populate it.

    Creates a ``workspace/`` subdirectory inside ``parent`` and copies all
    three bootstrap files (``IDENTITY.md``, ``SOUL.md``, ``USER.md``) from
    ``configs/workspace-template/`` into it.  The workspace lives inside the
    openclaw state dir that is mounted at ``/home/node/.openclaw``, so
    openclaw sees the bootstrap files at its default path
    ``/home/node/.openclaw/workspace`` without any extra volume mount.

    Args:
        parent: The openclaw state directory that will be mounted at
            ``/home/node/.openclaw`` inside the container.

    Returns:
        Path to the populated workspace directory (``parent / "workspace"``).

    Raises:
        FileNotFoundError: If any bootstrap file is missing from
            ``configs/workspace-template/``.
    """
    template_dir = REPO_ROOT / "configs" / "workspace-template"
    workspace = parent / "workspace"
    workspace.mkdir()
    for fname in WORKSPACE_TEMPLATE_FILES:
        src = template_dir / fname
        if not src.exists():
            raise FileNotFoundError(
                f"Required workspace-template file missing: {src}"
            )
        shutil.copy2(src, workspace / fname)
    return workspace


def _extract_submission(
    workspace: Path,
    task_id: str,
    session: int,
    run_n: int,
) -> Path:
    """Copy agent-produced files from the workspace to the submissions dir.

    Files named ``IDENTITY.md`` and ``BOOTSTRAP.md`` are excluded (they
    were placed by the harness, not produced by the agent).  All other
    files in ``workspace`` are the agent's output.

    Submission files are written to:
    ``<repo>/submissions/<task_id>/s<session>-r<run_n>/``

    Args:
        workspace: The temp workspace directory used for this run.
        task_id: Task identifier (e.g. ``"t1"``).
        session: Session number (1 or 2).
        run_n: Run index within the session (1-based).

    Returns:
        Path to the submission directory that was created.
    """
    dest = REPO_ROOT / "submissions" / task_id / f"s{session}-r{run_n}"
    dest.mkdir(parents=True, exist_ok=True)
    # Skip the six harness-supplied workspace-template files (D-024 / D-016 / D-022).
    skip = set(WORKSPACE_TEMPLATE_FILES)
    for src_file in workspace.iterdir():
        if src_file.name not in skip and src_file.is_file():
            shutil.copy2(src_file, dest / src_file.name)
    return dest


# ---------------------------------------------------------------------------
# llama-server log telemetry parsing
# ---------------------------------------------------------------------------


def _read_log_tail(log_path: Path, offset: int) -> str:
    """Read the portion of the llama-server log written since ``offset``.

    Args:
        log_path: Path to the llama-server session log file.
        offset: Byte offset at which to start reading (captured before
            the run started).

    Returns:
        The new log content as a string (decoded as UTF-8, errors ignored).
    """
    try:
        with open(log_path, "rb") as fh:
            fh.seek(offset)
            return fh.read().decode("utf-8", errors="ignore")
    except OSError:
        return ""


def _current_log_offset(log_path: Path) -> int:
    """Return the current byte size of the llama-server log file.

    Used to snapshot the log offset immediately before a run starts so
    that only the current run's output is parsed afterwards.

    Args:
        log_path: Path to the llama-server session log file.

    Returns:
        File size in bytes, or 0 if the file does not yet exist.
    """
    try:
        return log_path.stat().st_size
    except OSError:
        return 0


def _parse_llama_timings(log_chunk: str) -> dict[str, Optional[float]]:
    """Parse prompt-eval and decode timings from a llama-server log chunk.

    Looks for lines matching::

        prompt eval time =  <ms> ms / <n> tokens
               eval time =  <ms> ms / <n> runs

    If multiple blocks are present (unexpected for single-request runs),
    uses the last one found, which corresponds to the most recent request.

    Args:
        log_chunk: The slice of the llama-server log produced during one
            run (from offset-before to offset-after).

    Returns:
        A dict with keys:
        ``prefill_ms``, ``prefill_tokens``, ``decode_ms``,
        ``decode_tokens``.  Values are ``float`` or ``None`` if the
        pattern was not found.
    """
    result: dict[str, Optional[float]] = {
        "prefill_ms": None,
        "prefill_tokens": None,
        "decode_ms": None,
        "decode_tokens": None,
    }

    prefill_matches = list(_PREFILL_RE.finditer(log_chunk))
    if prefill_matches:
        m = prefill_matches[-1]
        result["prefill_ms"] = float(m.group(1))
        result["prefill_tokens"] = float(m.group(2))

    decode_matches = list(_DECODE_RE.finditer(log_chunk))
    if decode_matches:
        m = decode_matches[-1]
        result["decode_ms"] = float(m.group(1))
        result["decode_tokens"] = float(m.group(2))

    return result


# ---------------------------------------------------------------------------
# openclaw invocation
# ---------------------------------------------------------------------------


def _run_openclaw(
    task_id: str,
    session: int,
    run_n: int,
) -> tuple[dict, int, str, Path, Path]:
    """Invoke openclaw via docker run for one task.

    Creates a temporary openclaw state directory, populates it with
    ``openclaw.json`` and a ``workspace/`` subdirectory containing the
    bootstrap files, then mounts it at ``/home/node/.openclaw`` inside the
    container.  openclaw finds the workspace at its default path
    ``/home/node/.openclaw/workspace`` without any extra volume mount.

    Args:
        task_id: Task identifier (``"t1"``, ``"t2"``, or ``"t3"``).
        session: Session number (for naming the debug response file).
        run_n: Run index (for naming the debug response file).

    Returns:
        A tuple of:
        - ``response_data``: Parsed JSON response dict (or empty dict on
          parse failure).
        - ``exit_code``: The docker run exit code.
        - ``stderr_excerpt``: First 500 characters of openclaw's stderr.
        - ``raw_response_path``: Path where the raw JSON was saved.
        - ``openclaw_state_dir``: The temp state directory containing the
          populated workspace.  The **caller** is responsible for deleting
          it after extracting agent output (so ``_extract_submission`` can
          still read the workspace files).
    """
    prompt_text = (REPO_ROOT / "tasks" / f"{task_id}.txt").read_text(
        encoding="utf-8"
    )
    config_src = (REPO_ROOT / "configs" / "openclaw.json").resolve()

    runtime_dir = REPO_ROOT / "artifacts" / "perf-logs" / "_runtime"
    runtime_dir.mkdir(parents=True, exist_ok=True)
    raw_response_path = (
        runtime_dir
        / f"openclaw-response-{task_id}-s{session}-r{run_n}.json"
    )

    # Create a per-run openclaw state directory and copy openclaw.json into
    # it.  Mounting the *directory* (rather than the single file) means Docker
    # creates it owned by the host user, so the openclaw process (which runs
    # as the non-root "node" user inside the container) can write siblings
    # such as its internal "workspace" subdirectory without hitting EACCES.
    # The workspace lives at openclaw_state_dir/workspace, which maps to
    # /home/node/.openclaw/workspace inside the container — the path openclaw
    # expects by default.  No separate /workspace mount is needed.
    openclaw_state_dir = Path(
        tempfile.mkdtemp(prefix="openclaw-state-")
    )
    shutil.copy2(config_src, openclaw_state_dir / "openclaw.json")
    _make_temp_workspace(openclaw_state_dir)

    cmd = [
        "docker", "run", "--rm",
        "-v", f"{openclaw_state_dir}:/home/node/.openclaw",
        "-w", "/home/node/.openclaw/workspace",
        OPENCLAW_IMAGE,
        "openclaw", "infer", "model", "run",
        "--prompt", prompt_text,
        "--json", "--local",
        "--model", OPENCLAW_MODEL_ID,
    ]

    log.info(
        "[%s] s%d r%d — invoking openclaw (timeout=%ds)...",
        task_id, session, run_n, OPENCLAW_TIMEOUT_S,
    )

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=OPENCLAW_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired:
        shutil.rmtree(openclaw_state_dir, ignore_errors=True)
        raise

    # Persist raw stdout to the debug file regardless of parse outcome.
    raw_response_path.write_text(
        result.stdout or "", encoding="utf-8"
    )

    stderr_excerpt = (result.stderr or "")[:500]
    response_data: dict = {}

    if result.stdout:
        try:
            response_data = json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            log.warning(
                "[%s] s%d r%d — could not parse openclaw JSON: %s",
                task_id, session, run_n, exc,
            )

    return (
        response_data,
        result.returncode,
        stderr_excerpt,
        raw_response_path,
        openclaw_state_dir,
    )


# ---------------------------------------------------------------------------
# Think-token extraction (best-effort)
# ---------------------------------------------------------------------------


def _extract_think_tokens(response_data: dict) -> int:
    """Count thinking tokens from the openclaw response, best-effort.

    Searches the top-level response dict for keys whose names match
    ``/reason|thinking|think/i``.  If found, counts whitespace-split
    tokens in the value (an approximation — word count, not BPE).

    Falls back to counting ``<think>…</think>`` blocks in any string
    field value if the dedicated key is absent.

    Args:
        response_data: The parsed JSON response from openclaw.

    Returns:
        Estimated number of thinking tokens (0 if none found).
    """
    if not response_data:
        return 0

    _THINK_KEY_RE = re.compile(r"reason|thinking|think", re.IGNORECASE)

    for key, value in response_data.items():
        if _THINK_KEY_RE.search(key) and isinstance(value, str):
            return len(value.split())

    # Fallback: scan string values for <think>…</think> blocks.
    _THINK_TAG_RE = re.compile(
        r"<think>(.*?)</think>", re.DOTALL | re.IGNORECASE
    )
    for value in response_data.values():
        if isinstance(value, str):
            blocks = _THINK_TAG_RE.findall(value)
            if blocks:
                combined = " ".join(blocks)
                return len(combined.split())

    return 0


# ---------------------------------------------------------------------------
# Test + lint scoring
# ---------------------------------------------------------------------------


def _run_pytest(task_id: str, submission_dir: Path) -> tuple[int, int]:
    """Run pytest for the given task and return (passed, total) counts.

    Args:
        task_id: Task identifier (e.g. ``"t1"``).
        submission_dir: Directory containing the agent's submission files.

    Returns:
        A tuple ``(tests_passed, tests_total)``.  Both are 0 on
        any failure to parse pytest output.
    """
    test_file = REPO_ROOT / "tests" / f"test_{task_id}.py"
    env = {**os.environ, "SUBMISSION_DIR": str(submission_dir)}

    try:
        result = subprocess.run(
            [
                sys.executable, "-m", "pytest",
                str(test_file),
                "-q", "--tb=no",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=PYTEST_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired:
        log.error(
            "[%s] pytest timed out after %ds"
            " (likely infinite-loop or deadlock in submission)",
            task_id,
            PYTEST_TIMEOUT_S,
        )
        return 0, 0

    stdout = result.stdout + result.stderr
    # Try to parse "X passed" / "Y failed" from terminal summary.
    passed = 0
    failed = 0
    for line in stdout.splitlines():
        m_pass = re.search(r"(\d+) passed", line)
        m_fail = re.search(r"(\d+) failed", line)
        if m_pass:
            passed = int(m_pass.group(1))
        if m_fail:
            failed = int(m_fail.group(1))

    total = passed + failed
    log.info(
        "[%s] pytest: %d/%d passed (exit=%d)",
        task_id, passed, total, result.returncode,
    )
    return passed, total


def _run_ruff(submission_dir: Path) -> int:
    """Run ruff check on the submission directory.

    Args:
        submission_dir: Directory containing the agent's submission files.

    Returns:
        Number of lint violations (0 = clean).
    """
    try:
        result = subprocess.run(
            [sys.executable, "-m", "ruff", "check", str(submission_dir)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=RUFF_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired:
        # Return 0 violations (not a sentinel count) so the JSONL is not
        # polluted with a fake violation count that looks like real output.
        # The ERROR log is the failure signal; the caller can detect the
        # hang from logs rather than from the violation count field.
        log.error(
            "[%s] ruff timed out after %ds"
            " (unexpected — ruff on a single file should complete in <1s)",
            submission_dir.name,
            RUFF_TIMEOUT_S,
        )
        return 0
    if result.returncode == 0:
        return 0

    # Count violation lines from stdout (each violation is one line).
    violation_lines = [
        ln for ln in result.stdout.splitlines() if ln.strip()
    ]
    count = max(len(violation_lines), 1)  # at least 1 if non-zero exit
    log.info(
        "[%s] ruff: %d violation(s)", submission_dir.name, count
    )
    return count


# ---------------------------------------------------------------------------
# Scoring (methodology.md § 1)
# ---------------------------------------------------------------------------


def _compute_correctness_scores(
    compile_ok: bool,
    tests_passed: int,
    tests_total: int,
    lint_violations: int,
) -> tuple[int, float, int]:
    """Compute the three correctness pillars from methodology.md § 1.

    Args:
        compile_ok: Whether the submission compiled/ran without error.
        tests_passed: Number of passing tests.
        tests_total: Total number of tests attempted.
        lint_violations: Count of ruff violations.

    Returns:
        A tuple ``(compiles_score, functional_score, lint_score)``:
        - ``compiles_score``: 10 or 0.
        - ``functional_score``: 0.0–30.0 (fractional).
        - ``lint_score``: 10 or 0.
    """
    compiles_score = 10 if compile_ok else 0
    functional_score = (
        30.0 * (tests_passed / tests_total)
        if tests_total > 0
        else 0.0
    )
    lint_score = 10 if lint_violations == 0 else 0
    return compiles_score, functional_score, lint_score


# ---------------------------------------------------------------------------
# Perf log
# ---------------------------------------------------------------------------


def _perf_log_path() -> Path:
    """Return the path to the append-only JSONL perf log.

    Returns:
        Absolute path to ``artifacts/perf-logs/baseline-runs.jsonl``.
    """
    log_dir = REPO_ROOT / "artifacts" / "perf-logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    return log_dir / "baseline-runs.jsonl"


def _append_perf_row(row: dict) -> None:
    """Append one JSON row to the perf log file.

    Each call writes a single line of JSON followed by a newline.  The
    file is opened in append mode so concurrent writes from re-runs are
    safe (assuming only one baseline.py runs at a time).

    Args:
        row: The perf data dict to serialise.

    Returns:
        None
    """
    path = _perf_log_path()
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row) + "\n")
    log.info("Appended row to %s", path)


# ---------------------------------------------------------------------------
# Per-run orchestration
# ---------------------------------------------------------------------------


def _run_once(
    task_id: str,
    session: int,
    run_n: int,
    is_warmup: bool,
    llama_proc: "subprocess.Popen[bytes]",
    session_log_path: Path,
    iteration: str = "baseline",
) -> dict:
    """Execute a single measurement run for one task.

    Covers the full lifecycle: workspace setup, openclaw invocation with
    concurrent RSS sampling, log parsing, submission extraction, pytest,
    ruff, scoring, and perf-row assembly.

    Args:
        task_id: Task identifier (``"t1"``, ``"t2"``, or ``"t3"``).
        session: Session number (1 or 2).
        run_n: Run index within the session (1-based; warmup = 0).
        is_warmup: Whether this is the throwaway warm-up run.
        llama_proc: Running llama-server Popen object (used for PID
            and to check it is still alive).
        iteration: Label written to the ``iteration`` field of the
            perf-log row. Must satisfy ``_ITERATION_RE``. Defaults to
            ``"baseline"`` so call sites that don't pass the argument
            retain Phase 1 behaviour.
        session_log_path: Path to the llama-server session log file.

    Returns:
        A dict conforming to the per-run perf log schema from
        ``docs/references/methodology.md`` § 4.  Warmup rows are marked
        ``is_warmup: true`` and not scored.
    """
    label = f"[{task_id}] s{session} {'warmup' if is_warmup else f'r{run_n}'}"
    log.info("%s — starting run", label)

    log_offset_before = _current_log_offset(session_log_path)

    # --- RSS sampler ---
    sampler = RssSampler(llama_proc.pid)
    sampler.start()

    t_start = time.monotonic()
    timestamp_iso = datetime.now(tz=timezone.utc).isoformat()

    openclaw_state_dir: Optional[Path] = None
    try:
        (
            response_data,
            exit_code,
            stderr_excerpt,
            raw_response_path,
            openclaw_state_dir,
        ) = _run_openclaw(task_id, session, run_n)
    except subprocess.TimeoutExpired:
        log.error("%s — openclaw timed out after %ds", label, OPENCLAW_TIMEOUT_S)
        response_data = {}
        exit_code = -1
        stderr_excerpt = "TIMEOUT"
        runtime_dir = REPO_ROOT / "artifacts" / "perf-logs" / "_runtime"
        raw_response_path = (
            runtime_dir
            / f"openclaw-response-{task_id}-s{session}-r{run_n}.json"
        )

    t_end = time.monotonic()
    sampler.stop()

    runtime_ms = (t_end - t_start) * 1000.0
    log_offset_after = _current_log_offset(session_log_path)

    # --- Log telemetry ---
    log_chunk = _read_log_tail(
        session_log_path, log_offset_before
    )
    # Note: log_offset_after is captured but not sliced further;
    # _read_log_tail already reads from offset_before to EOF at that moment.
    timings = _parse_llama_timings(log_chunk)

    prefill_ms: Optional[float] = timings["prefill_ms"]
    prefill_tokens: Optional[float] = timings["prefill_tokens"]
    decode_ms: Optional[float] = timings["decode_ms"]
    decode_tokens: Optional[float] = timings["decode_tokens"]

    prompt_tps: Optional[float] = (
        prefill_tokens * 1000.0 / prefill_ms
        if prefill_tokens and prefill_ms
        else None
    )
    decode_tps: Optional[float] = (
        decode_tokens * 1000.0 / decode_ms
        if decode_tokens and decode_ms
        else None
    )

    total_output_tokens: Optional[int] = (
        int(decode_tokens) if decode_tokens is not None else None
    )
    prompt_tokens: Optional[int] = (
        int(prefill_tokens) if prefill_tokens is not None else None
    )

    # --- Think-token split ---
    think_tokens = _extract_think_tokens(response_data)
    if think_tokens == 0 and response_data:
        log.warning(
            "%s — no reasoning/thinking field found in response; "
            "think_tokens=0 (will need manual review)",
            label,
        )
    answer_tokens: Optional[int] = (
        (total_output_tokens - think_tokens)
        if total_output_tokens is not None
        else None
    )

    # --- Submission extraction + scoring ---
    compile_ok = exit_code == 0
    compile_failed = not compile_ok

    workspace = openclaw_state_dir / "workspace" if openclaw_state_dir else None
    if workspace is not None:
        submission_dir = _extract_submission(workspace, task_id, session, run_n)
        tests_passed, tests_total = _run_pytest(task_id, submission_dir)
        lint_violations = _run_ruff(submission_dir)
    else:
        # No agent output (e.g. timeout) — skip extraction and score as all-zero.
        submission_dir = REPO_ROOT / "submissions" / task_id / f"s{session}-r{run_n}"
        submission_dir.mkdir(parents=True, exist_ok=True)
        _, tests_total = _run_pytest(task_id, submission_dir)  # count only, no files to test
        tests_passed = 0
        lint_violations = 0

    compiles_score, functional_score, lint_score = _compute_correctness_scores(
        compile_ok, tests_passed, tests_total, lint_violations
    )

    # --- Cleanup openclaw state dir (includes workspace) ---
    if openclaw_state_dir is not None:
        shutil.rmtree(openclaw_state_dir, ignore_errors=True)

    # --- Assemble row ---
    row: dict = {
        "schema_version": LOG_SCHEMA_VERSION,
        "iteration": iteration,
        "task": task_id,
        "session": session,
        "run_n": run_n,
        "is_warmup": is_warmup,
        "timestamp_iso": timestamp_iso,
        "runtime_ms": round(runtime_ms, 1),
        "peak_rss_mib": round(sampler.peak_rss_mib, 1),
        "prompt_tokens": prompt_tokens,
        "think_tokens": think_tokens,
        "answer_tokens": answer_tokens,
        "total_output_tokens": total_output_tokens,
        "prefill_ms": (
            round(prefill_ms, 2) if prefill_ms is not None else None
        ),
        "decode_ms": (
            round(decode_ms, 2) if decode_ms is not None else None
        ),
        "prompt_tps": (
            round(prompt_tps, 1) if prompt_tps is not None else None
        ),
        "decode_tps": (
            round(decode_tps, 1) if decode_tps is not None else None
        ),
        "compile_ok": compile_ok,
        "compile_failed": compile_failed,
        "tests_passed": tests_passed,
        "tests_total": tests_total,
        "lint_violations": lint_violations,
        "compiles_score": compiles_score,
        "functional_score": round(functional_score, 2),
        "lint_score": lint_score,
        "raw_response_path": str(raw_response_path),
        "openclaw_exit_code": exit_code,
        "openclaw_stderr_excerpt": stderr_excerpt,
        "log_offset_before": log_offset_before,
        "log_offset_after": log_offset_after,
    }

    log.info(
        "%s — done. runtime=%.0fms compile=%s tests=%d/%d lint=%d",
        label,
        runtime_ms,
        compile_ok,
        tests_passed,
        tests_total,
        lint_violations,
    )
    return row


# ---------------------------------------------------------------------------
# Main orchestration
# ---------------------------------------------------------------------------


def _parse_args() -> argparse.Namespace:
    """Parse and validate CLI arguments.

    Returns:
        Parsed argument namespace.
    """
    parser = argparse.ArgumentParser(
        description=(
            "Phase 1 baseline measurement harness. "
            "Runs openclaw against t1/t2/t3 and appends perf data to "
            "artifacts/perf-logs/baseline-runs.jsonl."
        )
    )
    parser.add_argument(
        "--session",
        type=_validate_session,
        required=True,
        help=(
            "Session number (positive integer). Sessions 1 and 2 are "
            "canonical Phase 1 baseline sessions — run --session 1 "
            "first, inspect results, then run --session 2 for the "
            "determinism check. Sessions >= 3 are conventionally used "
            "for triage / diagnostic runs (kept separate from the "
            "canonical baseline rollup)."
        ),
    )
    parser.add_argument(
        "--n",
        type=int,
        default=3,
        metavar="N",
        help="Measurement runs per task (default: 3).",
    )
    parser.add_argument(
        "--task",
        type=str,
        default=",".join(TASKS_ALL),
        metavar="TASKS",
        help=(
            "Comma-separated list of tasks to run "
            "(default: t1,t2,t3). "
            "Example: --task t1 to run only task 1."
        ),
    )
    parser.add_argument(
        "--skip-warmup",
        action="store_true",
        help=(
            "Skip the 1-run warm-up (debugging only). "
            "Production baseline runs must include the warm-up."
        ),
    )
    parser.add_argument(
        "--iteration",
        type=_validate_iteration,
        default="baseline",
        metavar="LABEL",
        help=(
            "Iteration label written to each row's 'iteration' field. "
            "Accepted forms: 'baseline', 'iter-N' (N>=1), "
            "'triage-<suffix>', 'diag-<suffix>' where <suffix> is "
            "lowercase letters, digits, hyphens (no consecutive or "
            "trailing hyphens). "
            "Defaults to 'baseline' for Phase 1 reproducibility. "
            "Rows tagged triage-* or diag-* are excluded from the "
            "canonical baseline rollup."
        ),
    )

    args = parser.parse_args()

    # Validate and normalise task list.
    raw_tasks = [t.strip() for t in args.task.split(",") if t.strip()]
    invalid = [t for t in raw_tasks if t not in TASKS_ALL]
    if invalid:
        parser.error(
            f"Unknown task(s): {', '.join(invalid)}. "
            f"Valid tasks: {', '.join(TASKS_ALL)}"
        )
    args.tasks = raw_tasks

    if args.n < 1:
        parser.error("--n must be >= 1")

    return args


def main() -> None:
    """Entry point: parse args, start server, run measurement loop, stop.

    The measurement loop:
    1. For each task (in order): optionally run 1 warm-up, then N
       measurement runs.
    2. Each run appends one row to the JSONL perf log.
    3. Warm-up rows are written to the log (marked ``is_warmup: true``)
       so they can be inspected but excluded from median computation.

    Returns:
        None
    """
    args = _parse_args()
    log.info(
        "Baseline harness starting: session=%d, tasks=%s, n=%d, "
        "skip_warmup=%s, iteration=%s",
        args.session, args.tasks, args.n, args.skip_warmup, args.iteration,
    )

    _check_dependencies()

    session_log_path = _next_session_log_path()
    llama_proc, session_log_path = _start_llama_server(session_log_path)

    try:
        for task_id in args.tasks:
            log.info("=== Task: %s ===", task_id)

            # Warm-up run (discarded from analysis, still logged).
            if not args.skip_warmup:
                row = _run_once(
                    task_id=task_id,
                    session=args.session,
                    run_n=0,
                    is_warmup=True,
                    llama_proc=llama_proc,
                    session_log_path=session_log_path,
                    iteration=args.iteration,
                )
                _append_perf_row(row)

            # Measurement runs.
            for run_n in range(1, args.n + 1):
                row = _run_once(
                    task_id=task_id,
                    session=args.session,
                    run_n=run_n,
                    is_warmup=False,
                    llama_proc=llama_proc,
                    session_log_path=session_log_path,
                    iteration=args.iteration,
                )
                _append_perf_row(row)

    finally:
        _stop_llama_server(llama_proc)

    log.info(
        "Session %d complete. Perf log: %s",
        args.session, _perf_log_path(),
    )


if __name__ == "__main__":
    main()

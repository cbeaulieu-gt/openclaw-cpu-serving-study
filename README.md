# open-claw-agent — Intel take-home assignment

A reproducibility-first take-home for the Senior AI Software Engineer role at Intel. The task: get the [`openclaw`](https://github.com/openclaw/openclaw) coding agent running locally with [`Qwen3.5-0.8B`](https://huggingface.co/Qwen/Qwen3.5-0.8B) on consumer-class CPU hardware, establish a baseline measurement, then iteratively improve serving speed across at least three Phase 2 optimization iterations. The deliverable's value is in the **decision-making**, not the speedup number — see `docs/decisions.md` for the full rationale trace and `docs/writeup-notes.md` for narrative context.

## Prerequisites

| Component | Requirement |
|---|---|
| Hardware | Consumer-class CPU (no GPU required); 16 GB RAM is the design ceiling (D-012, D-015) |
| OS | Windows 10/11 primary; Linux/macOS supported with `LLAMA_SERVER_BINARY` env var override (see § Cross-platform) |
| Disk | ~2.5 GB free (~1.4 GB Qwen weights + ~1 GB workspace + GGUFs) |
| Docker | Docker Desktop (or equivalent), running |
| Python | 3.9+ (uses pathlib, subprocess list args, f-strings) |
| llama.cpp | Release `b8922` (D-010), CPU-only Windows asset by default |
| openclaw image | `ghcr.io/openclaw/openclaw:2026.4.23` (D-009) — public on GHCR, anonymous pull works |

## First-time setup

### 1. Pull the openclaw container image

```powershell
docker pull ghcr.io/openclaw/openclaw:2026.4.23
```

Pinned by tag and digest in D-009 — `sha256:1e6e1b562bbaa4816005f7a379fe2f5bc894289a08c0631f64263d705b81d809`. Reviewer pulling today should see the same image; verify with `docker images --digests ghcr.io/openclaw/openclaw`.

### 2. Install llama.cpp release b8922

Download `llama-b8922-bin-win-cpu-x64.zip` (SHA256 `d8c6e87f9dcb445f7e2333650f811a84738c958472e1333f45072e7d037b4509`) from the [llama.cpp b8922 release page](https://github.com/ggerganov/llama.cpp/releases/tag/b8922) and unpack to `C:\tools\llama.cpp\b8922\`. The harness expects `C:\tools\llama.cpp\b8922\llama-server.exe`; override the location via `LLAMA_SERVER_BINARY` env var if installed elsewhere.

Linux/macOS reviewers: pull the equivalent `linux-x64.tar.gz` or `macos-*.zip` asset from the same `b8922` tag and override `LLAMA_SERVER_BINARY` accordingly. The release is cross-platform; only the asset variant differs.

### 3. Build the Qwen3.5-0.8B GGUF ladder

```powershell
cd I:\ai\open-claw-agent\.worktrees\phase-1-baseline
.\scripts\build-gguf-ladder.ps1
```

This downloads `Qwen/Qwen3.5-0.8B` from HuggingFace (revision `2fc06364715b967f1860aea9cf38778875588b17`, R-015), converts BF16 → F16 → Q8_0/Q6_K/Q5_K_M/Q4_K_M GGUFs using the pinned llama.cpp b8922 conversion tools, and writes outputs + a SHA256 manifest to `.models/qwen3.5-0.8b-gguf/`. Takes ~3–5 min on a recent CPU. Sizes: F16 1.52 GB, Q8_0 812 MB, Q6_K 630 MB, Q5_K_M 585 MB, Q4_K_M 528 MB.

**Why rebuild rather than download:** D-014 self-converts the ladder using a pinned llama.cpp version so the conversion math is reproducible from one tagged source. The script's outputs match `bartowski/Qwen_Qwen3.5-0.8B-GGUF` byte-for-byte at matching quants (writeup-notes 2026-04-25 § Build outcome) — that match is itself a side-quest validation that the conversion is deterministic.

### 4. Install Python runtime dependencies

```powershell
uv pip install psutil pytest pytest-json-report ruff
```

`uv pip` is preferred; standard `pip` works too. The harness errors at startup with a clear install hint if any are missing.

## Running the Phase 1 baseline

The harness (`scripts/baseline.py`) is a single Python script that manages llama-server's lifecycle, invokes openclaw per task via `docker run`, captures telemetry, runs hidden tests + lint, scores per `docs/methodology.md`, and appends to `docs/perf-logs/baseline-runs.jsonl`. See the script's module docstring for full CLI details.

The baseline is intentionally a **two-session manual sequence** — the determinism check (per D-018 / methodology § 3) requires inspecting session 1 results before committing to session 2.

### Step 1 — Smoke test (~1–2 min)

Run T1 only, no warm-up. Cheapest way to surface wiring issues:

```powershell
python scripts\baseline.py --task t1 --session 1 --skip-warmup --n 1
```

Inspect:
- `docs\perf-logs\baseline-runs.jsonl` — one JSON row, populated with telemetry
- `docs\perf-logs\_runtime\openclaw-response-t1-s1-r1.json` — raw openclaw response (validates the D-016 wire-mapping for thinking traces)
- `submissions\t1\s1-r1\` — the agent's output

### Step 2 — Full session 1 (~25 min)

```powershell
python scripts\baseline.py --session 1
```

Runs 1 warm-up + 3 measurement runs × 3 tasks = 12 runs. Inspect medians per task in the JSONL log before proceeding.

### Step 3 — Full session 2 (~25 min)

```powershell
python scripts\baseline.py --session 2
```

Same shape. After both sessions: median-of-session-1 vs median-of-session-2 should be within ±5% per task; the observed gap is the noise floor that Phase 2 deltas must exceed to be claimable (methodology § 3).

### Step 4 — Aggregation + summary

After both sessions complete, the JSONL log has all 24 measurement rows + 6 warm-ups. The aggregation script (computing medians, runtime/resource scores, noise floor, summary table) is built against the actual data — see `docs/perf-logs/baseline-summary.md` once it lands.

## Output structure

| Path | Status | Purpose |
|---|---|---|
| `docs/perf-logs/baseline-runs.jsonl` | Committed | Per-run JSON rows (one per task per run); canonical perf data |
| `docs/perf-logs/baseline-summary.md` | Committed (after aggregation) | Human-readable summary table + noise-floor doc |
| `submissions/<task>/s<S>-r<R>/` | Gitignored | Per-run agent outputs (`hello.py`, `two_sum.py`, `parser.py` + `validators.py`) |
| `docs/perf-logs/_runtime/llama-server-session<N>.log` | Gitignored | Raw llama-server stdout/stderr per session; local diagnostic only |
| `docs/perf-logs/_runtime/openclaw-response-<task>-s<S>-r<R>.json` | Gitignored | Raw openclaw JSON per run; for post-mortem inspection |

Submissions and runtime logs are deliberately not committed — they're large, regenerable, and not the deliverable. The perf log JSONL captures everything the methodology cares about.

## Cross-platform and hardware-tuning env vars

The harness reads three optional env vars at startup:

| Env var | Default | Purpose |
|---|---|---|
| `LLAMA_SERVER_BINARY` | `C:/tools/llama.cpp/b8922/llama-server.exe` | Path to the llama-server executable. Override on Linux/macOS or non-default Windows installs. |
| `LLAMA_THREADS` | `8` | `-t` threads for token decode. Capped at 8 for consumer-hardware representativeness per **D-023**. Override for Phase 2 hardware-tuning iterations or platform differences. |
| `LLAMA_THREADS_BATCH` | `8` | `-tb` threads for prompt eval / batch processing. Kept independent of `LLAMA_THREADS` so Phase 2 can test "more prefill threads, fewer decode threads" variants. |

Example for Linux/macOS or for a hardware-tuning iteration:

```bash
export LLAMA_SERVER_BINARY=/path/to/llama-server
export LLAMA_THREADS=16            # e.g. exploring upper-bound consumer hardware
export LLAMA_THREADS_BATCH=16
python scripts/baseline.py --session 1
```

Docker volume mount paths in the harness use forward-slash absolute paths and work cross-platform. The openclaw image is multi-arch (linux/amd64 and linux/arm64).

Any non-default env var values used during a measurement run **must be documented** in the iteration's decision entry (per the methodology contract — every measurement variant is its own logged decision).

## Project documentation

| File | Purpose |
|---|---|
| `CLAUDE.md` | Project rules: decision-logging mandate, references mandate, anti-over-engineering guardrails, explanation-style rule |
| `docs/decisions.md` | Full append-only decision log (D-001 onward); parser-friendly schema, drives the Phase 3 write-up |
| `docs/methodology.md` | Canonical rubric + measurement methodology spec (the contract D-018 references) |
| `docs/references.md` | External-source citations (R-001 onward); URLs + verbatim quotes for load-bearing claims |
| `docs/writeup-notes.md` | User-voiced narrative scratch for Phase 3 — observations, lessons learned, AI-tool disclosure |
| `docs/Take_home_assignment_Intel.pdf` | Original brief (the authoritative spec) |
| `docs/Take_home_assignment_Intel.txt` | Plain-text extraction of the brief (note: drops PDF hyperlink annotations) |

## Status

**Phase 1 setup arc complete** — D-001 through D-018 logged and shipped. Toolchain pinned (D-006 through D-014), task battery frozen (D-017), thinking mode + identity + max_tokens locked (D-016), rubric + methodology canonical (D-018, with spec in `docs/methodology.md`). Measurement harness committed (`scripts/baseline.py`).

**Phase 1 baseline run pending** — the harness runs locally; the JSONL perf log + summary close Issue #1 once committed.

**Phase 2 (optimization iterations) not started** — branching strategy deferred per D-007 until optimization paths are chosen.

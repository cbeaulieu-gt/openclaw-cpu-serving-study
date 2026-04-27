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

Run from the repo root (or any worktree):

```powershell
.\scripts\build-gguf-ladder.ps1
```

This downloads `Qwen/Qwen3.5-0.8B` from HuggingFace (revision `2fc06364715b967f1860aea9cf38778875588b17`, R-015), converts BF16 to F16 to Q8_0/Q6_K/Q5_K_M/Q4_K_M GGUFs using the pinned llama.cpp b8922 conversion tools, and writes the final quantized GGUFs + a SHA256 manifest to `I:\ai\open-claw-agent-models\` (the default `OutputDir`). Ephemeral build artifacts (source clone, venv, F16 intermediate) go to `.models/` inside the worktree and are gitignored. Takes ~3-5 min on a recent CPU. Sizes: F16 1.52 GB, Q8_0 812 MB, Q6_K 630 MB, Q5_K_M 585 MB, Q4_K_M 528 MB.

**Why rebuild rather than download:** D-014 self-converts the ladder using a pinned llama.cpp version so the conversion math is reproducible from one tagged source. The script's outputs match `bartowski/Qwen_Qwen3.5-0.8B-GGUF` byte-for-byte at matching quants (writeup-notes 2026-04-25 § Build outcome) — that match is itself a side-quest validation that the conversion is deterministic.

### 4. Install Python runtime dependencies

```powershell
uv pip install -r requirements.txt
```

`requirements.txt` pins direct deps to specific versions (D-032) — most importantly `ruff`, whose rule changes between minor versions can shift the rubric's lint-pillar score. `uv pip` is preferred; standard `pip` works too. The harness errors at startup with a clear install hint if any are missing.

**Cross-platform note:** the direct-deps pins are platform-agnostic but transitive resolution differs between OSes (e.g. `colorama` is pulled on Windows only). After install, `uv pip freeze` should show the four pinned packages plus a small transitive set. If any of the four direct versions differ from `requirements.txt`, the install picked up something newer than the rubric was calibrated against — investigate before running measurements.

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

After both sessions complete, the JSONL log has all 24 measurement rows + 6 warm-ups. Run the aggregation script:

```powershell
uv run python scripts\aggregate_baseline.py
```

This regenerates `docs/perf-logs/baseline-summary.md` from the JSONL. See the file for medians, runtime/resource scores, noise floor, and per-task correctness rollups.

### Step 5 — Verify artifact persistence (MANDATORY — see CLAUDE.md "Artifact Persistence")

Per `CLAUDE.md` § Artifact Persistence (D-031), before claiming Phase 1 is complete, run:

```powershell
git ls-tree HEAD -- docs/perf-logs/baseline-runs.jsonl
git ls-tree HEAD -- docs/perf-logs/baseline-summary.md
```

Both commands must return a blob entry (a line containing the filename + a SHA hash). If either returns empty, the file is in the working tree but **not committed** — `git add` and re-commit before claiming Phase 1 is done. This step exists because PR #2 originally shipped without `baseline-runs.jsonl`, and the loss of that data triggered a full re-run plus a session of methodology hardening (D-031). Do not skip this verification.

## Shortcut: `scripts/make-baseline.ps1`

`scripts/make-baseline.ps1` automates Steps 1-5 above (session 1, session 2, aggregation, commit, and the mandatory git ls-tree artifact-persistence verification). Run it from any directory:

```powershell
.\scripts\make-baseline.ps1
```

The script pauses between sessions with a `Read-Host` prompt so you can inspect session 1 medians before committing to session 2 — this pause is intentional and methodology-mandated (see D-018). The script is **not fully unattended**; you press Enter to continue.

The manual sequence above remains canonical for cases where you want to run only one session, debug between steps, use a different commit message, or reproduce a single step in isolation. The wrapper is for the common case: a clean re-run from scratch.

## Phase 2 Iter-1: `scripts/make-iter-1.ps1`

Wrapper for Phase 2 Iter-1 measurement (Q4_K_M weights × f16 KV, knob A isolation per D-028). Inherits `LLAMA_REASONING_BUDGET=4096` from baseline (D-033) and overrides `LLAMA_MODEL_PATH` to the Q4_K_M GGUF.

Run from the worktree root:

```powershell
.\scripts\make-iter-1.ps1
```

Single-session run (~25-30 min); no inspection pause (D-028 specifies single sessions for Phase 2 iters except Iter-3, which gets two sessions for the Phase 2 determinism check).

After completion, `docs/perf-logs/iter-1-summary.md` is generated by `scripts/aggregate_baseline.py --iteration iter-1`. The aggregator re-aggregates baseline rows from the same JSONL (not from the pre-written `baseline-summary.md`) and computes per-task per-metric percent change vs baseline, plus per-task correctness pp deltas.

## Phase 2 Iter-2: `scripts/make-iter-2.ps1`

Wrapper for Phase 2 Iter-2 measurement (Q8_0 weights × q4_0 KV cache, knob B isolation per D-028). Inherits `LLAMA_REASONING_BUDGET=4096` from baseline (D-033), keeps `LLAMA_MODEL_PATH` at Q8_0 GGUF, and sets `LLAMA_KV_CACHE_TYPE=q4_0` so llama-server starts with `--cache-type-k q4_0 --cache-type-v q4_0`.

Run from the worktree root:

```powershell
.\scripts\make-iter-2.ps1
```

The wrapper performs pre-run cleanup (`submissions/`, `_runtime/openclaw-response-*.json`, `_runtime/llama-server-session*.log`) before invoking the harness — addresses a gap surfaced during Iter-1 setup where stale state from previous attempts could persist.

After completion, `docs/perf-logs/iter-2-summary.md` is generated with delta computations vs baseline rows from the same JSONL.

## Phase 2 Iter-3: `scripts/make-iter-3.ps1`

Wrapper for Phase 2 Iter-3 measurement (Q4_K_M weights x q4_0 KV cache, combined; interaction term test per D-028). Inherits `LLAMA_REASONING_BUDGET=4096` from baseline (D-033), overrides `LLAMA_MODEL_PATH` to the Q4_K_M GGUF (same as Iter-1), and sets `LLAMA_KV_CACHE_TYPE=q4_0` (same as Iter-2). Combining both knobs simultaneously measures whether their combined effect is super-additive (>1.26x), additive (~1.26x), or sub-additive (<1.26x) on decode_tps.

Run from the worktree root:

```powershell
.\scripts\make-iter-3.ps1
```

**Two-session run with mandatory inspection pause.** Unlike Iter-1 and Iter-2 (single sessions), Iter-3 runs two sessions per D-028's Phase 2 determinism check. The script pauses between sessions with a `Read-Host` prompt so you can inspect session 1 rows in `docs\perf-logs\baseline-runs.jsonl` before committing to session 2. This pause is methodology-mandated and mirrors the same determinism-check pattern in `make-baseline.ps1`. The script is **not unattended**; you press Enter to continue.

The wrapper performs pre-run cleanup (`submissions/`, `_runtime/openclaw-response-*.json`, `_runtime/llama-server-session*.log`) once before session 1 only — this addresses the same stale-state gap fixed during Iter-1 setup. `baseline-runs.jsonl` is never removed.

Aggregation runs **once after both sessions complete** (not after each session). The `--iteration iter-3` aggregator mode reads all iter-3 rows across both sessions from the same JSONL and writes a single `docs/perf-logs/iter-3-summary.md` with per-task delta vs baseline.

Expected duration: ~55-65 min total (session 1 ~25 min + inspection pause + session 2 ~25 min + aggregation + commit/verify).

## Phase 2 Iter-4: `scripts/make-iter-4.ps1`

Wrapper for Phase 2 Iter-4 measurement (Q3_K_M weights x f16 KV cache, quality-floor probe; final Phase 2 iteration per D-029). Inherits `LLAMA_REASONING_BUDGET=4096` from baseline (D-033), overrides `LLAMA_MODEL_PATH` to the Q3_K_M GGUF (deepest quant in the ladder), and **explicitly unsets `LLAMA_KV_CACHE_TYPE`** so llama-server starts with its default f16 KV cache — no KV-cache quantization at all. This isolates the weight-precision axis without any KV-cache confound.

Run from the worktree root:

```powershell
.\scripts\make-iter-4.ps1
```

**Single-session run.** Unlike Iter-3's two-session determinism check, Iter-4 is a quality-floor probe per D-028 — one session is sufficient to answer whether Q3_K_M weights cross the quality floor. No inspection pause; the script runs unattended.

**Why the explicit `LLAMA_KV_CACHE_TYPE` unset matters:** `make-iter-2.ps1` and `make-iter-3.ps1` set `LLAMA_KV_CACHE_TYPE=q4_0` in the current shell process. PowerShell env vars persist for the lifetime of the process, so running `make-iter-4.ps1` in the same shell session after either of those wrappers would silently inherit `q4_0` KV and contaminate the Iter-4 experiment. The wrapper calls `Remove-Item Env:\LLAMA_KV_CACHE_TYPE -ErrorAction SilentlyContinue` at the top (before any other env-var setup) to guarantee a clean slate regardless of shell state.

The wrapper performs pre-run cleanup (`submissions/`, `_runtime/openclaw-response-*.json`, `_runtime/llama-server-session*.log`) before invoking the harness — same pattern used by Iter-2 and Iter-3. `baseline-runs.jsonl` is never removed.

After completion, `docs/perf-logs/iter-4-summary.md` is generated by `scripts/aggregate_baseline.py --iteration iter-4` with delta computations vs baseline rows from the same JSONL. Expected duration: ~25-30 min.

Per D-037 predictions for Iter-4:
- **decode_tps**: expected *lower* than Iter-1's 1.05x gain (Q3_K_M dequant CPU overhead exceeds bandwidth savings at this hardware config).
- **T1 quality**: predicted worse than Iter-1's 66.7% pass rate (noisier Q3 logits drive more retry loops).
- **T2 quality**: predicted unchanged at 0% (already at floor under Q4).
- **T3 quality**: genuinely uncertain — the key experimental question. If T3 reverts to ~0%, the Iter-2/3 T3 breakthrough was KV-quant-driven (regularization hypothesis). If T3 holds or improves, the benefit was weight-precision-driven.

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

The harness reads four optional env vars at startup:

| Env var | Default | Purpose |
|---|---|---|
| `LLAMA_SERVER_BINARY` | `C:/tools/llama.cpp/b8922/llama-server.exe` | Path to the llama-server executable. Override on Linux/macOS or non-default Windows installs. |
| `LLAMA_THREADS` | `8` | `-t` threads for token decode. Capped at 8 for consumer-hardware representativeness per **D-023**. Override for Phase 2 hardware-tuning iterations or platform differences. |
| `LLAMA_THREADS_BATCH` | `8` | `-tb` threads for prompt eval / batch processing. Kept independent of `LLAMA_THREADS` so Phase 2 can test "more prefill threads, fewer decode threads" variants. |
| `LLAMA_MODEL_PATH` | `I:\ai\open-claw-agent-models\qwen3.5-0.8b-q8_0.gguf` | Path to the GGUF model file llama-server loads. Default points at the Phase 1 baseline (Q8_0 weights at the relocated D-029 path). Phase 2 iters override per their config: Iter-1 → Q4_K_M GGUF, Iter-4 → Q3_K_M GGUF, etc. |
| `LLAMA_REASONING_BUDGET` | _unset_ (effectively unlimited) | Optional cap on per-request reasoning tokens. Adds `--reasoning-budget <N>` to llama-server startup. Phase 1 baseline runs with this unset to preserve original behavior. Diagnostic / Phase 2 runs may set it to bound runaway thinking (observed default `INT_MAX` in Phase 1 re-run logs). |

Example for Linux/macOS or for a hardware-tuning iteration:

```bash
export LLAMA_SERVER_BINARY=/path/to/llama-server
export LLAMA_THREADS=16            # e.g. exploring upper-bound consumer hardware
export LLAMA_THREADS_BATCH=16
export LLAMA_MODEL_PATH=/path/to/qwen3.5-0.8b-q8_0.gguf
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

## GGUF artifact location

Quantized GGUF **binaries** live **outside the repo** at `I:\ai\open-claw-agent-models\` (Windows) by convention. The build script defaults to this path via the `-OutputDir` parameter. The accompanying **SHA-256 manifest** is the exception: it is written *inside* the repo at `docs/sha256-manifest.txt` so the binaries' identity is anchored in git history even though the binaries themselves are too large to commit.

**Why outside the repo:** During Phase 1, the ladder was built inside `.worktrees/phase-1-baseline/` (via the old `OutputRoot` default). When that worktree was removed after the Phase 1 PR merged, the GGUFs were lost with it. Decoupling the final GGUF location from the git branch lifecycle prevents this from recurring (D-029 process learning).

**Rebuild:** run `.\scripts\build-gguf-ladder.ps1` from any worktree. The script is idempotent — it skips steps whose outputs already exist in `OutputDir`. The F16 intermediate and other ephemeral artifacts stay in `.models/` inside the worktree (gitignored); only the deliverable GGUFs go to `OutputDir`.

**Reproducers on other systems:** pass `-OutputDir <some-absolute-path>` to `scripts/build-gguf-ladder.ps1`. The llama-server launch command (managed by `scripts/baseline.py` via the `LLAMA_SERVER_BINARY` env var) takes the GGUF path as a CLI argument at server-start time — update the env var or the harness config for your path.

```powershell
# Example: non-default GGUF location on another machine
.\scripts\build-gguf-ladder.ps1 -OutputDir D:\models\open-claw-agent
$env:LLAMA_SERVER_BINARY = "C:\tools\llama.cpp\b8922\llama-server.exe"
# Then run baseline.py via the per-iter wrapper for the iteration you want
# to reproduce: scripts/make-iter-{1,2,3,4}.ps1. Each wrapper sets
# LLAMA_MODEL_PATH (and, for iters 2/3, LLAMA_KV_CACHE_TYPE) before invoking
# baseline.py, which then reads configs/openclaw.json.
```

For deeper context on the D-014 self-build rationale and Phase 1 ladder outcome, see `docs/writeup-notes.md` § "D-014 ladder over-build — process learning".

## Status

**Phase 1 setup arc complete** — D-001 through D-018 logged and shipped. Toolchain pinned (D-006 through D-014), task battery frozen (D-017), thinking mode + identity + max_tokens locked (D-016), rubric + methodology canonical (D-018, with spec in `docs/methodology.md`). Measurement harness committed (`scripts/baseline.py`).

**Phase 1 baseline run pending** — the harness runs locally; the JSONL perf log + summary close Issue #1 once committed.

**Phase 2 (optimization iterations) not started** — branching strategy deferred per D-007 until optimization paths are chosen.

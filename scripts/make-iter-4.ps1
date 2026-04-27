<#
.SYNOPSIS
    Automates the Phase 2 Iter-4 single-session measurement + commit +
    artifact-persistence verification sequence.

.DESCRIPTION
    Iter-4 is the final Phase 2 iteration.  It probes the quality floor by
    pushing to the deepest weight quantization in the ladder (Q3_K_M) while
    removing KV-cache quantization (reverting to f16 KV).  This isolates the
    weight-precision axis without any KV-cache confound, answering: how far can
    weight quant go before quality degrades beyond the gains seen in Iter-1?
    This script:

      1. EXPLICITLY UNSETS LLAMA_KV_CACHE_TYPE so llama-server starts with
         its default f16 KV cache -- no KV-cache quant at all.  This is the
         most critical configuration step: without this explicit unset, any
         LLAMA_KV_CACHE_TYPE=q4_0 carried over from a prior make-iter-2.ps1
         or make-iter-3.ps1 run in the same shell session would silently
         contaminate Iter-4 with q4_0 KV, making it indistinguishable from
         Iter-3 at the KV-cache axis.  Clean isolation of the weight axis
         requires f16 KV.
      2. Sets LLAMA_MODEL_PATH to the Q3_K_M GGUF (quality-floor probe per
         D-029/D-037 -- deeper quant than Iter-1's Q4_K_M).
      3. Inherits LLAMA_REASONING_BUDGET=4096 from the baseline cap (D-033).
      4. Performs pre-run cleanup of stale state:
           - submissions/ directory
           - artifacts/perf-logs/_runtime/openclaw-response-*.json
           - artifacts/perf-logs/_runtime/llama-server-session*.log
         Same pattern introduced during Iter-1 setup and used by Iter-2/3 to
         address the gap where stale state from previous attempts could persist
         and affect results.
         NOTE: baseline-runs.jsonl is NOT removed -- it is the canonical
         data store the harness appends to.
      5. Runs a SINGLE measurement session with --iteration iter-4 --session 1.
         Per D-028, Iter-4 is a quality-floor probe and does not require two
         sessions -- the two-session pattern in D-028 was specific to Iter-3's
         interaction-term determinism check.
      6. Aggregates with aggregate_baseline.py --iteration iter-4, writing
         artifacts/perf-logs/iter-4-summary.md.
      7. Commits both baseline-runs.jsonl (updated) and iter-4-summary.md.
      8. Verifies both artifacts are in git ls-tree HEAD (CLAUDE.md
         Artifact Persistence rule).

    Decision traceability:
      D-028 -- Phase 2 experiment design; two-session pattern mandated only
               for Iter-3's determinism check.  Iter-4 is a single-session
               quality-floor probe.
      D-029 -- Added Iter-4 as a quality-floor probe (Q3_K_M weights x f16
               KV).  Q3_K_M is the deepest-quantized GGUF in the ladder;
               this iter answers where the quality floor is and whether T3's
               performance from Iter-2/3 was KV-quant-driven or
               weight-quant-driven.
      D-030 -- Added Q3_K_M to the build script ladder.  The Q3_K_M GGUF
               is at I:\ai\open-claw-agent-models\qwen3.5-0.8b-q3_k_m.gguf.
      D-033 -- Reasoning-budget cap LLAMA_REASONING_BUDGET=4096 inherited
               from the baseline cap to prevent INT_MAX reasoning-token hangs.
      D-037 -- Iter-3 results (Q4_K_M x q4_0 combined: +26-35% decode_tps,
               T3 50% Full-pass breakthrough, small positive interaction term).
               D-037 also documents Iter-4 predictions: decode_tps likely
               worse than Iter-1's 1.05x (Q3 dequant overhead); T1 likely
               worse than Iter-1's 66.7%; T2 predicted 0% (already at floor
               under Q4); T3 genuinely uncertain (distinguishes KV-quant-
               driven vs weight-quant-driven hypothesis for the Iter-2/3 T3
               benefit).

    Iter-4 is the FINAL Phase 2 iteration.  After this, move to Phase 3
    (write-up, configurations/scripts, perf logs, README).

    Exit conditions:
      - Exits 0 only if all steps complete and both artifacts are verified in
        git ls-tree HEAD.
      - Exits non-zero (via throw) if any python/uv/git call returns a
        non-zero exit code, or if the git ls-tree verification finds a
        missing blob.

    Expected duration: ~25-30 min (single session).
#>

[CmdletBinding()]
param(
    # Absolute path to the worktree root.  Defaults to the directory
    # containing this script's parent (i.e. the worktree root), which
    # is correct when the script is invoked from the worktree root or
    # via its path.
    [string]$WorktreePath = (Split-Path -Parent $PSScriptRoot)
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

# ---------------------------------------------------------------------------
# CRITICAL: D-029 -- Unset KV cache type BEFORE setting other env vars
# ---------------------------------------------------------------------------
# LLAMA_KV_CACHE_TYPE must be unset so llama-server uses its default f16 KV
# cache for Iter-4.  Iter-4 tests the weight-precision axis ONLY (Q3_K_M
# weights) -- no KV-cache quant.  Without this explicit unset, any prior
# make-iter-2.ps1 or make-iter-3.ps1 run in the SAME shell session that set
# LLAMA_KV_CACHE_TYPE=q4_0 would silently contaminate this run.  PowerShell
# env vars persist for the lifetime of the process; Remove-Item is the only
# reliable way to guarantee the var is absent when llama-server is launched.
# -ErrorAction SilentlyContinue is correct here: if the var was never set,
# the remove is a no-op, which is exactly what we want.
Remove-Item Env:\LLAMA_KV_CACHE_TYPE -ErrorAction SilentlyContinue

# ---------------------------------------------------------------------------
# D-029 / D-030: Iter-4 model path (Q3_K_M weights, quality-floor probe)
# ---------------------------------------------------------------------------
# Q3_K_M is the deepest quantization level in the ladder built by
# scripts/build-gguf-ladder.ps1 (D-030).  Each quant step further from FP16
# reduces per-token memory bandwidth at the cost of quantization noise in the
# weight matrices.  Q3_K_M uses ~3 bits per weight vs Q4_K_M's ~4 bits --
# nominally ~25% further size reduction but with more dequant overhead on
# CPU (more complex bit-unpacking SIMD path per token than Q4).  The
# prediction (D-037) is that decode_tps gain will be LESS than Iter-1's 1.05x
# (possibly worse than baseline) because the dequant CPU cost for Q3 exceeds
# the bandwidth savings on this hardware config.
$env:LLAMA_MODEL_PATH = "I:\ai\open-claw-agent-models\qwen3.5-0.8b-q3_k_m.gguf"

# ---------------------------------------------------------------------------
# D-033: cap llama-server reasoning budget (inherited from baseline)
# ---------------------------------------------------------------------------
# Same cap as make-baseline.ps1, make-iter-1.ps1, make-iter-2.ps1, and
# make-iter-3.ps1.  openclaw's thinkingDefault:medium does not propagate to
# llama-server's --reasoning-budget CLI flag; without this cap llama-server
# defaults to INT_MAX reasoning tokens (T3 hard timeout risk).
$env:LLAMA_REASONING_BUDGET = "4096"

# ---------------------------------------------------------------------------
# Startup banner
# ---------------------------------------------------------------------------

Write-Host ""
Write-Host "=== Phase 2 Iter-4: Q3_K_M weights x f16 KV (quality-floor probe) ==="
Write-Host "LLAMA_MODEL_PATH=$env:LLAMA_MODEL_PATH"
Write-Host "LLAMA_KV_CACHE_TYPE=<unset, f16 default>"
Write-Host "LLAMA_REASONING_BUDGET=4096 (D-033 inherited)"
Write-Host "Iteration: iter-4"
Write-Host "Sessions: 1 (single, per D-028 -- Iter-4 is quality-floor probe, not determinism check)"
Write-Host "Pre-run cleanup: submissions/ + _runtime/ artifacts"
Write-Host ""

# ---------------------------------------------------------------------------
# Worktree validation
# ---------------------------------------------------------------------------

$WorktreePath = (Resolve-Path $WorktreePath).Path

$baselineScript = Join-Path $WorktreePath 'scripts\baseline.py'
if (-not (Test-Path $baselineScript)) {
    throw "Worktree validation failed: expected scripts\baseline.py at " +
          "'$baselineScript'. Check that -WorktreePath points to the repo " +
          "root (not the scripts\ subdirectory)."
}

$modelPath = $env:LLAMA_MODEL_PATH
if (-not (Test-Path $modelPath)) {
    throw "Model file not found: '$modelPath'. " +
          "The Q3_K_M GGUF has not been built yet.  Run " +
          "scripts\build-gguf-ladder.ps1 to build the full ladder, then " +
          "re-run this script.  If the build is in progress in a parallel " +
          "shell, wait for it to complete first."
}

Write-Host "Worktree : $WorktreePath"
Write-Host "Script   : $baselineScript"
Write-Host "Model    : $modelPath"
Write-Host ""

# ---------------------------------------------------------------------------
# Step 0 -- Pre-run cleanup (addresses gap surfaced during Iter-1 setup)
# ---------------------------------------------------------------------------
# Stale state from a previous partial run (interrupted session, failed
# docker invocation, etc.) can persist in submissions/ and _runtime/ and
# affect subsequent runs.  Cleaning these before each iter wrapper run
# ensures a clean slate.  baseline-runs.jsonl is explicitly NOT removed --
# it is the append-only canonical data store.

Write-Host "--- Step 0: Pre-run cleanup ---"

$submissionsDir = Join-Path $WorktreePath 'submissions'
Remove-Item -Recurse -Force $submissionsDir -ErrorAction SilentlyContinue
Write-Host "  Removed: submissions/ (if present)"

$runtimeDir = Join-Path $WorktreePath 'artifacts\perf-logs\_runtime'
$openclawResponses = Join-Path $runtimeDir 'openclaw-response-*.json'
Remove-Item -Force $openclawResponses -ErrorAction SilentlyContinue
Write-Host "  Removed: artifacts/perf-logs/_runtime/openclaw-response-*.json (if present)"

$serverLogs = Join-Path $runtimeDir 'llama-server-session*.log'
Remove-Item -Force $serverLogs -ErrorAction SilentlyContinue
Write-Host "  Removed: artifacts/perf-logs/_runtime/llama-server-session*.log (if present)"

Write-Host "  Preserved: artifacts/perf-logs/baseline-runs.jsonl (canonical data store)"
Write-Host "Pre-run cleanup complete."
Write-Host ""

# ---------------------------------------------------------------------------
# Step 1 -- Single measurement session (iter-4, session 1)
# ---------------------------------------------------------------------------

Write-Host "--- Step 1: Iter-4 session 1 (~25-30 min) ---"
Write-Host "Running: python scripts\baseline.py --iteration iter-4 --session 1"
Write-Host ""

python "$WorktreePath\scripts\baseline.py" --iteration iter-4 --session 1
if ($LASTEXITCODE -ne 0) {
    throw "Iter-4 session 1 failed with exit code $LASTEXITCODE. " +
          "Inspect the error above, fix the issue, and re-run."
}

Write-Host ""
Write-Host "Iter-4 session 1 complete."
Write-Host ""

# ---------------------------------------------------------------------------
# Step 2 -- Aggregation (iter-4 mode)
# ---------------------------------------------------------------------------

Write-Host "--- Step 2: Aggregation (iter-4 mode) ---"
Write-Host "Running: uv run python scripts\aggregate_baseline.py --iteration iter-4"
Write-Host ""

uv run python "$WorktreePath\scripts\aggregate_baseline.py" --iteration iter-4
if ($LASTEXITCODE -ne 0) {
    throw "Aggregation (iter-4 mode) failed with exit code $LASTEXITCODE. " +
          "The JSONL is intact -- fix the aggregator issue and re-run from " +
          "this step manually: " +
          "uv run python scripts\aggregate_baseline.py --iteration iter-4"
}

Write-Host ""
Write-Host "Aggregation complete. docs\perf-logs\iter-4-summary.md written."
Write-Host ""

# ---------------------------------------------------------------------------
# Step 3 -- Commit
# ---------------------------------------------------------------------------

Write-Host "--- Step 3: Commit ---"

git -C "$WorktreePath" add artifacts/perf-logs/baseline-runs.jsonl artifacts/perf-logs/iter-4-summary.md
if ($LASTEXITCODE -ne 0) {
    throw "git add failed with exit code $LASTEXITCODE."
}

git -C "$WorktreePath" commit -m "feat(phase-2): Iter-4 measurement complete (refs #6)"
if ($LASTEXITCODE -ne 0) {
    throw "git commit failed with exit code $LASTEXITCODE. " +
          "Check for nothing-to-commit (both files may already be staged), " +
          "or a pre-commit hook failure.  Resolve and commit manually if needed."
}

Write-Host ""
Write-Host "Commit complete."
Write-Host ""

# ---------------------------------------------------------------------------
# Step 4 -- Mandatory artifact-persistence verification (CLAUDE.md)
# ---------------------------------------------------------------------------
#
# git ls-tree returns a non-empty line only when the file is actually in
# the commit object -- not merely staged or present in the working tree.
# An empty result means the add/commit above silently missed the file.
# This check exists because D-031 documented that baseline-runs.jsonl
# was never committed during Phase 1, causing data loss.
#

Write-Host "--- Step 4: Artifact-persistence verification ---"

$jsonlEntry = git -C "$WorktreePath" ls-tree HEAD -- artifacts/perf-logs/baseline-runs.jsonl
if ($LASTEXITCODE -ne 0) {
    throw "git ls-tree (baseline-runs.jsonl) failed with exit code $LASTEXITCODE."
}

$summaryEntry = git -C "$WorktreePath" ls-tree HEAD -- artifacts/perf-logs/iter-4-summary.md
if ($LASTEXITCODE -ne 0) {
    throw "git ls-tree (iter-4-summary.md) failed with exit code $LASTEXITCODE."
}

$missingFiles = @()
if ([string]::IsNullOrWhiteSpace($jsonlEntry)) {
    $missingFiles += 'artifacts/perf-logs/baseline-runs.jsonl'
}
if ([string]::IsNullOrWhiteSpace($summaryEntry)) {
    $missingFiles += 'artifacts/perf-logs/iter-4-summary.md'
}

if ($missingFiles.Count -gt 0) {
    $fileList = $missingFiles -join ', '
    throw "ARTIFACT PERSISTENCE VIOLATION: the following file(s) are missing " +
          "from git ls-tree HEAD output: $fileList. " +
          "The commit succeeded but these blobs are not in the tree -- this " +
          "should not happen and indicates a git anomaly. " +
          "See CLAUDE.md 'Artifact Persistence' and D-031 for the rule's history. " +
          "Do NOT open a PR or claim Iter-4 complete until this is resolved."
}

Write-Host "Verified:"
Write-Host "  $jsonlEntry"
Write-Host "  $summaryEntry"
Write-Host ""
Write-Host "Both artifacts confirmed in git ls-tree HEAD. Artifact persistence satisfied."
Write-Host ""

# ---------------------------------------------------------------------------
# Closing message
# ---------------------------------------------------------------------------

Write-Host "=== Phase 2 Iter-4 measurement sequence complete ==="
Write-Host "Iter-4 is the FINAL Phase 2 iteration."
Write-Host "Next: review docs\perf-logs\iter-4-summary.md for the quality-floor result."
Write-Host "Key comparisons (per D-037 predictions):"
Write-Host "  decode_tps vs Iter-1 (1.05x): expected LOWER (Q3 dequant overhead > bandwidth savings)"
Write-Host "  T1 quality vs Iter-1 (66.7%): expected LOWER (Q3 logits noisier, more retry loops)"
Write-Host "  T2 quality vs baseline (0%): expected unchanged at 0% (already at floor under Q4)"
Write-Host "  T3 quality (genuinely uncertain): distinguishes --"
Write-Host "    regularization hypothesis: T3 benefit was KV-quant-driven, should REVERSE to ~0%"
Write-Host "    Q4-weight hypothesis: T3 benefit was weight-precision-driven, should CONTINUE or amplify"
Write-Host "Log a D-038 decision entry with the observed results and the hypothesis verdict."
Write-Host ""

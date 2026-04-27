<#
.SYNOPSIS
    Automates the Phase 2 Iter-2 single-session measurement + commit +
    artifact-persistence verification sequence.

.DESCRIPTION
    Iter-2 tests the effect of q4_0 KV cache quantization while keeping
    weights at the Q8_0 baseline ("knob B isolation" per D-028).  This
    script:

      1. Sets LLAMA_MODEL_PATH back to the Q8_0 GGUF (baseline weights).
      2. Sets LLAMA_KV_CACHE_TYPE=q4_0 (the new env var added for #4).
      3. Inherits LLAMA_REASONING_BUDGET=4096 from the baseline cap (D-033).
      4. Performs pre-run cleanup of stale state:
           - submissions/ directory
           - artifacts/perf-logs/_runtime/openclaw-response-*.json
           - artifacts/perf-logs/_runtime/llama-server-session*.log
         This addresses a gap surfaced during Iter-1 setup where stale
         state from previous attempts could persist and affect results.
         NOTE: baseline-runs.jsonl is NOT removed -- it is the canonical
         data store the harness appends to.
      5. Runs a SINGLE measurement session with --iteration iter-2 --session 1.
         (No Read-Host pause -- D-028 specifies single sessions for Phase 2
         iters except Iter-3, which gets two sessions for the Phase 2
         determinism check.)
      6. Aggregates with aggregate_baseline.py --iteration iter-2, writing
         artifacts/perf-logs/iter-2-summary.md.
      7. Commits both baseline-runs.jsonl (updated) and iter-2-summary.md.
      8. Verifies both artifacts are in git ls-tree HEAD (CLAUDE.md
         Artifact Persistence rule).

    Decision traceability:
      D-028 -- Phase 2 experiment design; Iter-2 = knob B isolation
               (Q8_0 weights x q4_0 KV cache)
      D-033 -- Reasoning-budget cap LLAMA_REASONING_BUDGET=4096 inherited
      D-035 -- Iter-1 result; Iter-2 is the load-bearing test of the
               refined bandwidth-bound mechanism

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
# D-028: Iter-2 model path (Q8_0 weights, knob B isolation)
# ---------------------------------------------------------------------------
# Iter-2 isolates the effect of q4_0 KV cache quantization while holding
# weights at Q8_0 (the Phase 1 baseline).  The model path returns to the
# baseline GGUF -- the only change vs the baseline recipe is the KV cache
# type set below.
$env:LLAMA_MODEL_PATH = "I:\ai\open-claw-agent-models\qwen3.5-0.8b-q8_0.gguf"

# ---------------------------------------------------------------------------
# #4 / D-028: Iter-2 KV cache quantization (knob B)
# ---------------------------------------------------------------------------
# LLAMA_KV_CACHE_TYPE drives --cache-type-k and --cache-type-v flags on
# llama-server startup (added to scripts/baseline.py for this iter).
# q4_0 reduces KV cache memory footprint, testing whether KV-read bandwidth
# is a bottleneck at this model/hardware configuration.  Iter-1 tested
# weight quant (knob A) and showed only 1.05x decode gain vs the predicted
# 1.5-1.8x; Iter-2 tests KV cache quant (knob B) to determine whether the
# bandwidth-bound theory has residual validity at the KV-cache layer
# (D-035 context).
$env:LLAMA_KV_CACHE_TYPE = "q4_0"

# ---------------------------------------------------------------------------
# D-033: cap llama-server reasoning budget (inherited from baseline)
# ---------------------------------------------------------------------------
# Same cap as make-baseline.ps1 and make-iter-1.ps1.  openclaw's
# thinkingDefault:medium does not propagate to llama-server's
# --reasoning-budget CLI flag; without this cap llama-server defaults to
# INT_MAX reasoning tokens (T3 hard timeout risk).
$env:LLAMA_REASONING_BUDGET = "4096"

# ---------------------------------------------------------------------------
# Startup banner
# ---------------------------------------------------------------------------

Write-Host ""
Write-Host "=== Phase 2 Iter-2: Q8_0 weights x q4_0 KV cache (knob B isolation) ==="
Write-Host "LLAMA_MODEL_PATH=$env:LLAMA_MODEL_PATH"
Write-Host "LLAMA_KV_CACHE_TYPE=q4_0"
Write-Host "LLAMA_REASONING_BUDGET=4096 (D-033 inherited)"
Write-Host "Iteration: iter-2"
Write-Host "Sessions: 1 (single, per D-028)"
Write-Host "Pre-run cleanup: submissions/ + _runtime/ openclaw responses + llama-server logs"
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
          "Run scripts\build-gguf-ladder.ps1 first to build the Q8_0 GGUF, " +
          "then re-run this script."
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
# Step 1 -- Single measurement session (iter-2, session 1)
# ---------------------------------------------------------------------------

Write-Host "--- Step 1: Iter-2 session 1 (~25-30 min) ---"
Write-Host "Running: python scripts\baseline.py --iteration iter-2 --session 1"
Write-Host ""

python "$WorktreePath\scripts\baseline.py" --iteration iter-2 --session 1
if ($LASTEXITCODE -ne 0) {
    throw "Iter-2 session 1 failed with exit code $LASTEXITCODE. " +
          "Inspect the error above, fix the issue, and re-run."
}

Write-Host ""
Write-Host "Iter-2 session 1 complete."
Write-Host ""

# ---------------------------------------------------------------------------
# Step 2 -- Aggregation (iter mode)
# ---------------------------------------------------------------------------

Write-Host "--- Step 2: Aggregation (iter-2 mode) ---"
Write-Host "Running: uv run python scripts\aggregate_baseline.py --iteration iter-2"
Write-Host ""

uv run python "$WorktreePath\scripts\aggregate_baseline.py" --iteration iter-2
if ($LASTEXITCODE -ne 0) {
    throw "Aggregation (iter-2 mode) failed with exit code $LASTEXITCODE. " +
          "The JSONL is intact -- fix the aggregator issue and re-run from " +
          "this step manually: " +
          "uv run python scripts\aggregate_baseline.py --iteration iter-2"
}

Write-Host ""
Write-Host "Aggregation complete. docs\perf-logs\iter-2-summary.md written."
Write-Host ""

# ---------------------------------------------------------------------------
# Step 3 -- Commit
# ---------------------------------------------------------------------------

Write-Host "--- Step 3: Commit ---"

git -C "$WorktreePath" add artifacts/perf-logs/baseline-runs.jsonl artifacts/perf-logs/iter-2-summary.md
if ($LASTEXITCODE -ne 0) {
    throw "git add failed with exit code $LASTEXITCODE."
}

git -C "$WorktreePath" commit -m "feat(phase-2): Iter-2 measurement complete (refs #4)"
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

$summaryEntry = git -C "$WorktreePath" ls-tree HEAD -- artifacts/perf-logs/iter-2-summary.md
if ($LASTEXITCODE -ne 0) {
    throw "git ls-tree (iter-2-summary.md) failed with exit code $LASTEXITCODE."
}

$missingFiles = @()
if ([string]::IsNullOrWhiteSpace($jsonlEntry)) {
    $missingFiles += 'artifacts/perf-logs/baseline-runs.jsonl'
}
if ([string]::IsNullOrWhiteSpace($summaryEntry)) {
    $missingFiles += 'artifacts/perf-logs/iter-2-summary.md'
}

if ($missingFiles.Count -gt 0) {
    $fileList = $missingFiles -join ', '
    throw "ARTIFACT PERSISTENCE VIOLATION: the following file(s) are missing " +
          "from git ls-tree HEAD output: $fileList. " +
          "The commit succeeded but these blobs are not in the tree -- this " +
          "should not happen and indicates a git anomaly. " +
          "See CLAUDE.md 'Artifact Persistence' and D-031 for the rule's history. " +
          "Do NOT open a PR or claim Iter-2 complete until this is resolved."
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

Write-Host "=== Phase 2 Iter-2 measurement sequence complete ==="
Write-Host "Next: review docs\perf-logs\iter-2-summary.md for percent-change"
Write-Host "results vs baseline.  Compare decode_tps delta against Iter-1's"
Write-Host "1.05x gain (D-035) to evaluate the KV-cache bandwidth hypothesis."
Write-Host "Log a D-036 decision entry with the results and any caveats."
Write-Host ""

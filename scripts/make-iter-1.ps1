<#
.SYNOPSIS
    Automates the Phase 2 Iter-1 single-session measurement + commit +
    artifact-persistence verification sequence.

.DESCRIPTION
    Iter-1 tests the effect of Q4_K_M quantized weights with the baseline
    f16 KV cache ("knob A isolation" per D-028).  This script:

      1. Sets LLAMA_MODEL_PATH to the Q4_K_M GGUF.
      2. Inherits LLAMA_REASONING_BUDGET=4096 from the baseline cap (D-033).
      3. Runs a SINGLE measurement session with --iteration iter-1 --session 1.
         (No Read-Host pause -- D-028 specifies single sessions for Phase 2
         iters except Iter-3, which gets two sessions for the Phase 2
         determinism check.)
      4. Aggregates with aggregate_baseline.py --iteration iter-1, writing
         artifacts/perf-logs/iter-1-summary.md.
      5. Commits both baseline-runs.jsonl (updated) and iter-1-summary.md.
      6. Verifies both artifacts are in git ls-tree HEAD (CLAUDE.md
         Artifact Persistence rule).

    Decision traceability:
      D-028 -- Iter-1 design: Q4_K_M x f16 KV, single session, knob A only
      D-033 -- Reasoning-budget cap LLAMA_REASONING_BUDGET=4096 inherited
      D-034 -- Noise-floor recalibration; iter deltas must clear the floor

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
# D-028: Iter-1 model path (Q4_K_M weights, knob A isolation)
# ---------------------------------------------------------------------------
# Iter-1 isolates the effect of switching from Q8_0 (baseline) to Q4_K_M
# weights while holding the KV cache at f16 (baseline default).  The GGUF
# path is the only change vs the baseline recipe; all other parameters
# (thread counts, reasoning budget, task battery) are inherited unchanged.
$env:LLAMA_MODEL_PATH = "I:\ai\open-claw-agent-models\qwen3.5-0.8b-q4_k_m.gguf"

# ---------------------------------------------------------------------------
# D-033: cap llama-server reasoning budget (inherited from baseline)
# ---------------------------------------------------------------------------
# Same cap as make-baseline.ps1.  openclaw's thinkingDefault:medium does not
# propagate to llama-server's --reasoning-budget CLI flag; without this cap
# llama-server defaults to INT_MAX reasoning tokens (T3 hard timeout risk).
$env:LLAMA_REASONING_BUDGET = "4096"

# ---------------------------------------------------------------------------
# Startup banner
# ---------------------------------------------------------------------------

Write-Host ""
Write-Host "=== Phase 2 Iter-1: Q4_K_M weights x f16 KV (knob A isolation) ==="
Write-Host "LLAMA_MODEL_PATH=$env:LLAMA_MODEL_PATH"
Write-Host "LLAMA_REASONING_BUDGET=$env:LLAMA_REASONING_BUDGET (D-033 inherited)"
Write-Host "Iteration: iter-1"
Write-Host "Sessions: 1 (single, per D-028)"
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
          "Run scripts\build-gguf-ladder.ps1 first to build the Q4_K_M GGUF, " +
          "then re-run this script."
}

Write-Host "Worktree : $WorktreePath"
Write-Host "Script   : $baselineScript"
Write-Host "Model    : $modelPath"
Write-Host ""

# ---------------------------------------------------------------------------
# Step 1 -- Single measurement session (iter-1, session 1)
# ---------------------------------------------------------------------------

Write-Host "--- Step 1: Iter-1 session 1 (~25-30 min) ---"
Write-Host "Running: python scripts\baseline.py --iteration iter-1 --session 1"
Write-Host ""

python "$WorktreePath\scripts\baseline.py" --iteration iter-1 --session 1
if ($LASTEXITCODE -ne 0) {
    throw "Iter-1 session 1 failed with exit code $LASTEXITCODE. " +
          "Inspect the error above, fix the issue, and re-run."
}

Write-Host ""
Write-Host "Iter-1 session 1 complete."
Write-Host ""

# ---------------------------------------------------------------------------
# Step 2 -- Aggregation (iter mode)
# ---------------------------------------------------------------------------

Write-Host "--- Step 2: Aggregation (iter-1 mode) ---"
Write-Host "Running: uv run python scripts\aggregate_baseline.py --iteration iter-1"
Write-Host ""

uv run python "$WorktreePath\scripts\aggregate_baseline.py" --iteration iter-1
if ($LASTEXITCODE -ne 0) {
    throw "Aggregation (iter-1 mode) failed with exit code $LASTEXITCODE. " +
          "The JSONL is intact -- fix the aggregator issue and re-run from " +
          "this step manually: " +
          "uv run python scripts\aggregate_baseline.py --iteration iter-1"
}

Write-Host ""
Write-Host "Aggregation complete. docs\perf-logs\iter-1-summary.md written."
Write-Host ""

# ---------------------------------------------------------------------------
# Step 3 -- Commit
# ---------------------------------------------------------------------------

Write-Host "--- Step 3: Commit ---"

git -C "$WorktreePath" add artifacts/perf-logs/baseline-runs.jsonl artifacts/perf-logs/iter-1-summary.md
if ($LASTEXITCODE -ne 0) {
    throw "git add failed with exit code $LASTEXITCODE."
}

git -C "$WorktreePath" commit -m "feat(phase-2): Iter-1 measurement complete (refs #3)"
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

$summaryEntry = git -C "$WorktreePath" ls-tree HEAD -- artifacts/perf-logs/iter-1-summary.md
if ($LASTEXITCODE -ne 0) {
    throw "git ls-tree (iter-1-summary.md) failed with exit code $LASTEXITCODE."
}

$missingFiles = @()
if ([string]::IsNullOrWhiteSpace($jsonlEntry)) {
    $missingFiles += 'artifacts/perf-logs/baseline-runs.jsonl'
}
if ([string]::IsNullOrWhiteSpace($summaryEntry)) {
    $missingFiles += 'artifacts/perf-logs/iter-1-summary.md'
}

if ($missingFiles.Count -gt 0) {
    $fileList = $missingFiles -join ', '
    throw "ARTIFACT PERSISTENCE VIOLATION: the following file(s) are missing " +
          "from git ls-tree HEAD output: $fileList. " +
          "The commit succeeded but these blobs are not in the tree -- this " +
          "should not happen and indicates a git anomaly. " +
          "See CLAUDE.md 'Artifact Persistence' and D-031 for the rule's history. " +
          "Do NOT open a PR or claim Iter-1 complete until this is resolved."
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

Write-Host "=== Phase 2 Iter-1 measurement sequence complete ==="
Write-Host "Next: review docs\perf-logs\iter-1-summary.md for percent-change"
Write-Host "results vs baseline.  Check T3 values against the D-034 noise"
Write-Host "floor (~76% runtime, ~54% decode_tps) before claiming real gains."
Write-Host "Log a D-035 decision entry with the results and any caveats."
Write-Host ""

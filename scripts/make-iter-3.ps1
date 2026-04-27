<#
.SYNOPSIS
    Automates the Phase 2 Iter-3 two-session measurement + commit +
    artifact-persistence verification sequence.

.DESCRIPTION
    Iter-3 combines BOTH quantization axes simultaneously (Q4_K_M weights +
    q4_0 KV cache) to measure the interaction term between the two knobs
    tested in isolation by Iter-1 and Iter-2.  This script:

      1. Sets LLAMA_MODEL_PATH to the Q4_K_M GGUF (knob A, as in Iter-1).
      2. Sets LLAMA_KV_CACHE_TYPE=q4_0 (knob B, as in Iter-2).
      3. Inherits LLAMA_REASONING_BUDGET=4096 from the baseline cap (D-033).
      4. Performs pre-run cleanup of stale state:
           - submissions/ directory
           - artifacts/perf-logs/_runtime/openclaw-response-*.json
           - artifacts/perf-logs/_runtime/llama-server-session*.log
         Same pattern introduced during Iter-1 setup to address the gap
         where stale state from previous attempts could persist and affect
         results.
         NOTE: baseline-runs.jsonl is NOT removed -- it is the canonical
         data store the harness appends to.
      5. Runs session 1 with --iteration iter-3 --session 1.
      6. Pauses with a Read-Host prompt so the operator can inspect session 1
         rows in artifacts/perf-logs/baseline-runs.jsonl before proceeding.
         This pause is MANDATORY (methodology-mandated per D-028; mirrors
         make-baseline.ps1's two-session determinism-check pattern).
         Do NOT remove or bypass this pause.
      7. Runs session 2 with --iteration iter-3 --session 2.
      8. Aggregates ONCE after both sessions complete via
         aggregate_baseline.py --iteration iter-3, writing
         artifacts/perf-logs/iter-3-summary.md.  (Aggregation is intentionally
         deferred until both sessions are done so the summary reflects the
         full iter-3 population.)
      9. Commits both baseline-runs.jsonl (updated) and iter-3-summary.md.
     10. Verifies both artifacts are in git ls-tree HEAD (CLAUDE.md
         Artifact Persistence rule).

    Decision traceability:
      D-028 -- Phase 2 experiment design; Iter-3 = Q4_K_M x q4_0 combined,
               interaction term test.  Iter-3 is the only Phase 2 iter with
               TWO sessions (Phase 2 determinism check mirrors Phase 1).
      D-033 -- Reasoning-budget cap LLAMA_REASONING_BUDGET=4096 inherited.
      D-035 -- Iter-1 result: Q4_K_M weights x f16 KV = 1.05x decode_tps.
               Weight quant alone was compute-bound at this hardware config
               (bandwidth savings eaten by dequant overhead on CPU SIMD).
      D-036 -- Iter-2 result: Q8_0 weights x q4_0 KV = 1.21x decode_tps +
               asymmetric prefill/decode finding (KV quant hurts prefill
               bandwidth but helps decode via smaller KV reads per token).
               Iter-3's interaction term tests whether combining both axes
               produces super-additive (>1.26x), additive (~1.26x), or
               sub-additive (<1.26x) gain on decode_tps.  T1 quality may
               regress to Iter-1's retry-loop pattern; T2/T3 quality is
               genuinely uncertain (see D-036 for the asymmetric finding).

    Exit conditions:
      - Exits 0 only if all steps complete and both artifacts are verified in
        git ls-tree HEAD.
      - Exits non-zero (via throw) if any python/uv/git call returns a
        non-zero exit code, or if the git ls-tree verification finds a
        missing blob.

    Expected duration: ~55-65 min total.  Session 1 (~25 min) + inspection
    pause (variable) + session 2 (~25 min) + aggregation (~1 min) +
    commit/verify (<1 min).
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
# D-028 / D-035: Iter-3 model path (Q4_K_M weights, same as Iter-1)
# ---------------------------------------------------------------------------
# Iter-3 combines knob A (weight quant) AND knob B (KV cache quant) to
# measure the interaction term.  The model path uses Q4_K_M -- the same
# GGUF as Iter-1 -- so the weight-side of the test is identical to the
# isolated knob-A measurement from Iter-1 (1.05x decode_tps, D-035).
$env:LLAMA_MODEL_PATH = "I:\ai\open-claw-agent-models\qwen3.5-0.8b-q4_k_m.gguf"

# ---------------------------------------------------------------------------
# D-028 / D-036: Iter-3 KV cache quantization (q4_0, same as Iter-2 knob B)
# ---------------------------------------------------------------------------
# LLAMA_KV_CACHE_TYPE drives --cache-type-k and --cache-type-v flags on
# llama-server startup.  q4_0 reduces KV cache memory footprint; Iter-2
# showed this yields 1.21x decode_tps with Q8_0 weights (D-036).  Iter-3
# applies q4_0 KV alongside Q4_K_M weights to test whether the two axes are
# independent (additive ~1.26x), positively coupled (super-additive >1.26x),
# or negatively coupled (sub-additive <1.26x) under this hardware config.
$env:LLAMA_KV_CACHE_TYPE = "q4_0"

# ---------------------------------------------------------------------------
# D-033: cap llama-server reasoning budget (inherited from baseline)
# ---------------------------------------------------------------------------
# Same cap as make-baseline.ps1, make-iter-1.ps1, and make-iter-2.ps1.
# openclaw's thinkingDefault:medium does not propagate to llama-server's
# --reasoning-budget CLI flag; without this cap llama-server defaults to
# INT_MAX reasoning tokens (T3 hard timeout risk).
$env:LLAMA_REASONING_BUDGET = "4096"

# ---------------------------------------------------------------------------
# Startup banner
# ---------------------------------------------------------------------------

Write-Host ""
Write-Host "=== Phase 2 Iter-3: Q4_K_M weights x q4_0 KV cache (combined; interaction term test) ==="
Write-Host "LLAMA_MODEL_PATH=$env:LLAMA_MODEL_PATH"
Write-Host "LLAMA_KV_CACHE_TYPE=q4_0"
Write-Host "LLAMA_REASONING_BUDGET=4096 (D-033 inherited)"
Write-Host "Iteration: iter-3"
Write-Host "Sessions: 2 (per D-028 Phase 2 determinism check)"
Write-Host "Pre-run cleanup: submissions/ + _runtime/ artifacts (one-time before session 1)"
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
# Step 0 -- Pre-run cleanup (one-time, before session 1 only)
# ---------------------------------------------------------------------------
# Stale state from a previous partial run (interrupted session, failed
# docker invocation, etc.) can persist in submissions/ and _runtime/ and
# affect subsequent runs.  Cleaning once before the first session ensures a
# clean slate without disrupting session 2's collection of session 1 state.
# baseline-runs.jsonl is explicitly NOT removed -- it is the append-only
# canonical data store.

Write-Host "--- Step 0: Pre-run cleanup (one-time before session 1) ---"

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
# Step 1 -- Session 1 (iter-3, session 1)
# ---------------------------------------------------------------------------

Write-Host "--- Step 1: Iter-3 session 1 (~25-30 min) ---"
Write-Host "Running: python scripts\baseline.py --iteration iter-3 --session 1"
Write-Host ""

python "$WorktreePath\scripts\baseline.py" --iteration iter-3 --session 1
if ($LASTEXITCODE -ne 0) {
    throw "Iter-3 session 1 failed with exit code $LASTEXITCODE. " +
          "Inspect the error above, fix the issue, and re-run from session 1."
}

Write-Host ""
Write-Host "Iter-3 session 1 complete."
Write-Host ""

# ---------------------------------------------------------------------------
# Step 2 -- Mandatory inspection pause (methodology-mandated per D-028)
# ---------------------------------------------------------------------------
#
# This pause is intentional and must not be removed or bypassed.
# D-028 mandates two sessions for Iter-3 specifically because the interaction
# term result is the most ambiguous of the three iters -- super-additive,
# additive, and sub-additive outcomes are all plausible, and a single session
# could be noise-contaminated in either direction.  The operator must confirm
# session 1 medians look reasonable (not obviously noise-corrupted, not
# hitting hard timeouts) before committing to session 2.  This mirrors the
# same determinism-check pause in make-baseline.ps1 (methodology ss 3).
# Automating past this check would undermine the noise-floor verification
# that is load-bearing for the Phase 3 write-up's credibility.
#
Write-Host "=== INSPECTION PAUSE ==="
Write-Host "Review docs\perf-logs\baseline-runs.jsonl for iter-3 session 1 rows."
Write-Host "Confirm decode_tps medians per task look plausible and no hard timeouts."
Write-Host "Session 1 rows are tagged: iteration='iter-3', session=1."
Write-Host ""
Read-Host "Press Enter when ready to start iter-3 session 2"
Write-Host ""

# ---------------------------------------------------------------------------
# Step 3 -- Session 2 (iter-3, session 2)
# ---------------------------------------------------------------------------

Write-Host "--- Step 3: Iter-3 session 2 (~25-30 min) ---"
Write-Host "Running: python scripts\baseline.py --iteration iter-3 --session 2"
Write-Host ""

python "$WorktreePath\scripts\baseline.py" --iteration iter-3 --session 2
if ($LASTEXITCODE -ne 0) {
    throw "Iter-3 session 2 failed with exit code $LASTEXITCODE. " +
          "Inspect the error above, fix the issue, and re-run from session 2 " +
          "(or re-run from session 1 if session 1 data is suspect)."
}

Write-Host ""
Write-Host "Iter-3 session 2 complete."
Write-Host ""

# ---------------------------------------------------------------------------
# Step 4 -- Aggregation (iter-3 mode, runs ONCE after both sessions)
# ---------------------------------------------------------------------------
# Aggregation is deferred until both sessions are complete so the summary
# reflects the full iter-3 population (both sessions' rows) rather than
# a partial view.  The --iteration iter-3 mode reads ALL rows tagged
# iteration='iter-3' from baseline-runs.jsonl and writes a single
# artifacts/perf-logs/iter-3-summary.md with per-task delta vs baseline.

Write-Host "--- Step 4: Aggregation (iter-3 mode, post-both-sessions) ---"
Write-Host "Running: uv run python scripts\aggregate_baseline.py --iteration iter-3"
Write-Host ""

uv run python "$WorktreePath\scripts\aggregate_baseline.py" --iteration iter-3
if ($LASTEXITCODE -ne 0) {
    throw "Aggregation (iter-3 mode) failed with exit code $LASTEXITCODE. " +
          "The JSONL is intact -- fix the aggregator issue and re-run from " +
          "this step manually: " +
          "uv run python scripts\aggregate_baseline.py --iteration iter-3"
}

Write-Host ""
Write-Host "Aggregation complete. docs\perf-logs\iter-3-summary.md written."
Write-Host ""

# ---------------------------------------------------------------------------
# Step 5 -- Commit
# ---------------------------------------------------------------------------

Write-Host "--- Step 5: Commit ---"

git -C "$WorktreePath" add artifacts/perf-logs/baseline-runs.jsonl artifacts/perf-logs/iter-3-summary.md
if ($LASTEXITCODE -ne 0) {
    throw "git add failed with exit code $LASTEXITCODE."
}

git -C "$WorktreePath" commit -m "feat(phase-2): Iter-3 measurement complete (refs #5)"
if ($LASTEXITCODE -ne 0) {
    throw "git commit failed with exit code $LASTEXITCODE. " +
          "Check for nothing-to-commit (both files may already be staged), " +
          "or a pre-commit hook failure.  Resolve and commit manually if needed."
}

Write-Host ""
Write-Host "Commit complete."
Write-Host ""

# ---------------------------------------------------------------------------
# Step 6 -- Mandatory artifact-persistence verification (CLAUDE.md)
# ---------------------------------------------------------------------------
#
# git ls-tree returns a non-empty line only when the file is actually in
# the commit object -- not merely staged or present in the working tree.
# An empty result means the add/commit above silently missed the file.
# This check exists because D-031 documented that baseline-runs.jsonl
# was never committed during Phase 1, causing data loss.
#

Write-Host "--- Step 6: Artifact-persistence verification ---"

$jsonlEntry = git -C "$WorktreePath" ls-tree HEAD -- artifacts/perf-logs/baseline-runs.jsonl
if ($LASTEXITCODE -ne 0) {
    throw "git ls-tree (baseline-runs.jsonl) failed with exit code $LASTEXITCODE."
}

$summaryEntry = git -C "$WorktreePath" ls-tree HEAD -- artifacts/perf-logs/iter-3-summary.md
if ($LASTEXITCODE -ne 0) {
    throw "git ls-tree (iter-3-summary.md) failed with exit code $LASTEXITCODE."
}

$missingFiles = @()
if ([string]::IsNullOrWhiteSpace($jsonlEntry)) {
    $missingFiles += 'artifacts/perf-logs/baseline-runs.jsonl'
}
if ([string]::IsNullOrWhiteSpace($summaryEntry)) {
    $missingFiles += 'artifacts/perf-logs/iter-3-summary.md'
}

if ($missingFiles.Count -gt 0) {
    $fileList = $missingFiles -join ', '
    throw "ARTIFACT PERSISTENCE VIOLATION: the following file(s) are missing " +
          "from git ls-tree HEAD output: $fileList. " +
          "The commit succeeded but these blobs are not in the tree -- this " +
          "should not happen and indicates a git anomaly. " +
          "See CLAUDE.md 'Artifact Persistence' and D-031 for the rule's history. " +
          "Do NOT open a PR or claim Iter-3 complete until this is resolved."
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

Write-Host "=== Phase 2 Iter-3 measurement sequence complete ==="
Write-Host "Next: review docs\perf-logs\iter-3-summary.md for the interaction term result."
Write-Host "Compare decode_tps delta against the additive prediction (~1.26x, D-028):"
Write-Host "  >1.26x = super-additive (positive coupling between weight + KV quant)"
Write-Host "  ~1.26x = additive (the two knobs are independent at this config)"
Write-Host "  <1.26x = sub-additive (negative coupling; dequant + KV overhead compound)"
Write-Host "Log a D-037 decision entry with the observed result and any quality caveats."
Write-Host ""

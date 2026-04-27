<#
.SYNOPSIS
    Automates the Phase 1 baseline re-run + commit + artifact-persistence verification sequence.

.DESCRIPTION
    Runs the two-session Phase 1 baseline measurement sequence documented in README.md
    "Running the Phase 1 baseline", then commits the resulting artifacts and verifies
    their presence in git history per CLAUDE.md "Artifact Persistence".

    This script exists because D-031 documented that baseline-runs.jsonl was never
    committed, causing the original Phase 1 data to be lost when its worktree was
    removed. The manual re-run sequence (README steps 1-5) is automated here so
    the same mistake cannot happen silently again.

    Pointers:
      - README.md "Running the Phase 1 baseline" -- the canonical manual sequence
      - CLAUDE.md "Artifact Persistence" -- the rule this script enforces at step 6

    Exit conditions:
      - Exits 0 only if all six steps complete and both artifacts are verified in
        git ls-tree HEAD.
      - Exits non-zero (via throw) if any python/uv/git call returns a non-zero
        exit code, or if the git ls-tree verification finds a missing blob.

    Expected duration: ~70 minutes total. Session 1 (~25 min) + interactive
    inspection pause + session 2 (~25 min) + aggregation (~1 min) + commit/verify
    (<1 min). The smoke-test step in README step 1 is not included here -- run
    that manually first if wiring is uncertain.
#>

[CmdletBinding()]
param(
    # Absolute path to the worktree root. Defaults to the directory containing
    # this script (i.e. the scripts/ folder's parent), which is the correct
    # value when the script is invoked from the worktree root or via its path.
    [string]$WorktreePath = (Split-Path -Parent $PSScriptRoot)
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

# ---------------------------------------------------------------------------
# D-033: cap llama-server reasoning budget
# ---------------------------------------------------------------------------
# openclaw 2026.4.23's `thinkingDefault: medium` in openclaw.json does NOT
# propagate to llama-server's `--reasoning-budget` CLI flag (structural gap
# between the openclaw config layer and the inference runtime). Without this
# cap, llama-server defaults to INT_MAX reasoning tokens, which produced
# reproducible T3 hard timeouts during the post-PR-#2 baseline re-run.
# The cap is applied here at the wrapper level (not hardcoded in baseline.py)
# because budget control is part of the baseline methodology recipe;
# baseline.py stays a generic measurement engine. Phase 2 iterations inherit
# this cap unless their own wrapper or invocation overrides it explicitly and
# logs the deviation as a decision entry.
$env:LLAMA_REASONING_BUDGET = "4096"
Write-Host "Phase 1 baseline cap: LLAMA_REASONING_BUDGET=$env:LLAMA_REASONING_BUDGET (D-033)"

# ---------------------------------------------------------------------------
# Worktree validation
# ---------------------------------------------------------------------------

$WorktreePath = (Resolve-Path $WorktreePath).Path

$baselineScript = Join-Path $WorktreePath 'scripts\baseline.py'
if (-not (Test-Path $baselineScript)) {
    throw "Worktree validation failed: expected scripts\baseline.py at '$baselineScript'. " +
          "Check that -WorktreePath points to the repo root (not the scripts\ subdirectory)."
}

Write-Host ""
Write-Host "=== make-baseline.ps1 ==="
Write-Host "Worktree : $WorktreePath"
Write-Host "Script   : $baselineScript"
Write-Host ""

# ---------------------------------------------------------------------------
# Step 1 -- Session 1
# ---------------------------------------------------------------------------

Write-Host "--- Step 1: Session 1 (~25 min) ---"
Write-Host "Running: python scripts\baseline.py --iteration baseline --session 1"
Write-Host ""

python "$WorktreePath\scripts\baseline.py" --iteration baseline --session 1
if ($LASTEXITCODE -ne 0) {
    throw "Session 1 failed with exit code $LASTEXITCODE. " +
          "Inspect the error above, fix the issue, and re-run from session 1."
}

Write-Host ""
Write-Host "Session 1 complete."
Write-Host ""

# ---------------------------------------------------------------------------
# Step 2 -- Mandatory inspection pause
# ---------------------------------------------------------------------------
#
# This pause is intentional and must not be removed or bypassed with a flag.
# The two-session design exists because the determinism check (methodology
# ss 3) requires the operator to confirm session 1 medians look reasonable
# before committing to session 2. Automating past this check would undermine
# the methodology's noise-floor verification -- which is load-bearing for the
# Phase 3 write-up's credibility. The dumb default (pause) is the right default.
#
Write-Host "=== INSPECTION PAUSE ==="
Write-Host "Review docs\perf-logs\baseline-runs.jsonl for session 1 rows."
Write-Host "Confirm medians per task look plausible before session 2."
Write-Host ""
Read-Host "Press Enter when ready to start session 2"
Write-Host ""

# ---------------------------------------------------------------------------
# Step 3 -- Session 2
# ---------------------------------------------------------------------------

Write-Host "--- Step 3: Session 2 (~25 min) ---"
Write-Host "Running: python scripts\baseline.py --iteration baseline --session 2"
Write-Host ""

python "$WorktreePath\scripts\baseline.py" --iteration baseline --session 2
if ($LASTEXITCODE -ne 0) {
    throw "Session 2 failed with exit code $LASTEXITCODE. " +
          "Inspect the error above, fix the issue, and re-run from session 2 " +
          "(or re-run the entire sequence from session 1 if session 1 data is suspect)."
}

Write-Host ""
Write-Host "Session 2 complete."
Write-Host ""

# ---------------------------------------------------------------------------
# Step 4 -- Aggregation
# ---------------------------------------------------------------------------

Write-Host "--- Step 4: Aggregation ---"
Write-Host "Running: uv run python scripts\aggregate_baseline.py"
Write-Host ""

uv run python "$WorktreePath\scripts\aggregate_baseline.py"
if ($LASTEXITCODE -ne 0) {
    throw "Aggregation failed with exit code $LASTEXITCODE. " +
          "Inspect the error above. The JSONL is intact -- fix the aggregator issue " +
          "and re-run from this step manually."
}

Write-Host ""
Write-Host "Aggregation complete. baseline-summary.md regenerated."
Write-Host ""

# ---------------------------------------------------------------------------
# Step 5 -- Commit
# ---------------------------------------------------------------------------

Write-Host "--- Step 5: Commit ---"

git -C "$WorktreePath" add artifacts/perf-logs/baseline-runs.jsonl artifacts/perf-logs/baseline-summary.md
if ($LASTEXITCODE -ne 0) {
    throw "git add failed with exit code $LASTEXITCODE."
}

git -C "$WorktreePath" commit -m "fix(phase-1): re-run baseline measurement; restore lost JSONL data (closes #7)"
if ($LASTEXITCODE -ne 0) {
    throw "git commit failed with exit code $LASTEXITCODE. " +
          "Check for nothing-to-commit (both files may already be staged), " +
          "or a pre-commit hook failure. Resolve and commit manually if needed."
}

Write-Host ""
Write-Host "Commit complete."
Write-Host ""

# ---------------------------------------------------------------------------
# Step 6 -- Mandatory artifact-persistence verification (CLAUDE.md)
# ---------------------------------------------------------------------------
#
# This is the load-bearing check that D-031 mandates. git ls-tree returns a
# non-empty line (blob SHA + path) only when the file is actually in the
# commit object -- not merely staged or present in the working tree.
# An empty result means the add/commit above silently missed the file.
#

Write-Host "--- Step 6: Artifact-persistence verification ---"

$jsonlEntry = git -C "$WorktreePath" ls-tree HEAD -- artifacts/perf-logs/baseline-runs.jsonl
if ($LASTEXITCODE -ne 0) {
    throw "git ls-tree failed with exit code $LASTEXITCODE."
}

$summaryEntry = git -C "$WorktreePath" ls-tree HEAD -- artifacts/perf-logs/baseline-summary.md
if ($LASTEXITCODE -ne 0) {
    throw "git ls-tree failed with exit code $LASTEXITCODE."
}

$missingFiles = @()
if ([string]::IsNullOrWhiteSpace($jsonlEntry)) {
    $missingFiles += 'artifacts/perf-logs/baseline-runs.jsonl'
}
if ([string]::IsNullOrWhiteSpace($summaryEntry)) {
    $missingFiles += 'artifacts/perf-logs/baseline-summary.md'
}

if ($missingFiles.Count -gt 0) {
    $fileList = $missingFiles -join ', '
    throw "ARTIFACT PERSISTENCE VIOLATION: the following file(s) are missing from " +
          "git ls-tree HEAD output: $fileList. " +
          "The commit succeeded but these blobs are not in the tree -- this should " +
          "not happen and indicates a git anomaly. " +
          "See CLAUDE.md 'Artifact Persistence' for the rule and its history (D-031). " +
          "Do NOT push or claim Phase 1 complete until this is resolved."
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

Write-Host "=== Phase 1 baseline sequence complete ==="
Write-Host "Next: tell Claude you are ready to inspect divergence vs published baseline numbers."
Write-Host "Claude will compare your session medians against the expected ranges from D-028"
Write-Host "and confirm the noise floor is within the +-5% methodology bound (methodology ss 3)."
Write-Host ""

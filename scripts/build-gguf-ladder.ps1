#requires -Version 7

<#
.SYNOPSIS
    Build the GGUF quant ladder for Qwen3.5-0.8B from BF16 source.

.DESCRIPTION
    Implements decision D-014: self-converted ladder using llama.cpp b8922,
    all quants in one script run. Idempotent: re-running skips any step
    whose output already exists. Produces an F16 intermediate plus the
    {Q8_0, Q6_K, Q5_K_M, Q4_K_M, Q3_K_M} ladder and a SHA256 manifest.

    Reproducible by anyone with Python 3.10+, git, PowerShell 7, and the
    pre-installed llama.cpp b8922 binaries (per D-010).

    Artifact layout:
      OutputRoot  - ephemeral build artifacts (llama.cpp source clone,
                    Python venv, downloaded safetensors, F16 intermediate).
                    Lives inside the worktree by default (.models/); gitignored.
      OutputDir   - final deliverable GGUF binaries. Lives OUTSIDE the repo
                    by default so the (large, regenerable) binary lifecycle is
                    decoupled from git branch lifecycle (D-029 process learning).
      Manifest    - the SHA256 manifest covering OutputDir's GGUFs is written
                    INTO the repo at artifacts/sha256-manifest.txt. This anchors the
                    binaries' identity in git history without committing the
                    binaries themselves; reproducers verify their rebuild matches.

.PARAMETER OutputRoot
    Root directory for ephemeral build artifacts: cloned llama.cpp source,
    Python venv, downloaded weights, and the F16 intermediate GGUF.
    Will be created if it does not exist.
    Default: <repo-root>/.models (resolved relative to this script;
    expected to be in .gitignore).

.PARAMETER OutputDir
    Destination directory for the final quantized GGUF binaries. Written
    outside the repo by default so that removing a git worktree does not
    destroy the built artifacts (D-029 process learning from Phase 1, where
    the ladder was lost when the worktree was removed). The SHA256 manifest
    is NOT written here - it goes into the repo at artifacts/sha256-manifest.txt.
    Will be created if it does not exist.
    Default: I:\ai\open-claw-agent-models

.PARAMETER LlamaCppBinDir
    Directory containing the pre-installed llama.cpp b8922 binaries
    (specifically llama-quantize.exe). Consumed, not produced. Install
    per decision D-010.
    Default: C:\tools\llama.cpp\b8922

.NOTES
    First-run prereqs (one-time, not scripted):
      - Python 3.10+ on PATH as `python`
      - git on PATH
      - PowerShell 7 (pwsh)
      - If venv activation fails: Set-ExecutionPolicy -Scope Process Bypass

    Python isolation: this script ALWAYS runs inside a venv created under
    $OutputRoot. The user's global Python install is never modified.

    Determinism: re-running on a clean machine should produce bit-identical
    SHA256s for every output, modulo Python tokenizer-library minor versions
    pinned in llama.cpp's requirements file at tag b8922.
#>

param(
    [string]$OutputRoot = (Join-Path $PSScriptRoot '..\.models'),
    [string]$OutputDir  = 'I:\ai\open-claw-agent-models',
    [string]$LlamaCppBinDir = 'C:\tools\llama.cpp\b8922'
)

$ErrorActionPreference = 'Stop'
# In PS7+, native-command non-zero exits do NOT honor ErrorActionPreference=Stop
# unless this preference is also set. Without it the script marches past pip
# failures, hf download failures, etc., producing cascade errors in later steps.
$PSNativeCommandUseErrorActionPreference = $true

# Pins (constants, decision-scoped, not parameterized)
$LlamaCppTag = 'b8922'
$HfModelRepo = 'Qwen/Qwen3.5-0.8B'
$Quants      = @('Q8_0', 'Q6_K', 'Q5_K_M', 'Q4_K_M', 'Q3_K_M')

# llama.cpp@b8922 pins torch~=2.6.0 in requirements-convert_hf_to_gguf.txt,
# but torch 2.6 has no wheels for Python 3.14 (earliest 3.14-compatible torch
# is 2.9.0). The convert script uses torch only for safetensors loading and
# numeric casts (bfloat16 -> float16), both API-stable across torch 2.6/2.9/2.10,
# so unpinning is forced (3.14 wheel availability) and safe (no semantic change).
# We pin our own torch version explicitly to keep reproducibility:
$TorchPin = 'torch==2.9.0'

# Sanity: required commands on PATH
foreach ($cmd in 'git', 'python') {
    if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) {
        throw "$cmd not found on PATH. Install $cmd or fix PATH and retry."
    }
}

# Resolve and create OutputRoot (ephemeral build artifacts)
New-Item -ItemType Directory -Path $OutputRoot -Force | Out-Null
$OutputRoot = [System.IO.Path]::GetFullPath($OutputRoot)

# Resolve and create OutputDir (final deliverable GGUFs + manifest)
New-Item -ItemType Directory -Path $OutputDir -Force | Out-Null
$OutputDir = [System.IO.Path]::GetFullPath($OutputDir)

# Derived paths under OutputRoot (ephemeral - safe to discard with worktree)
$LlamaCppSourceDir = Join-Path $OutputRoot "llama.cpp-$LlamaCppTag-source"
$VenvDir           = Join-Path $OutputRoot "llama.cpp-$LlamaCppTag-venv"
$SourceWeightsDir  = Join-Path $OutputRoot 'qwen3.5-0.8b-source'
# F16 intermediate lives in OutputRoot (build artifact, not a deliverable)
$F16File           = Join-Path $OutputRoot 'qwen3.5-0.8b-f16.gguf'

# Derived paths under OutputDir (deliverables - survive worktree removal)
# Manifest is the EXCEPTION: small text file, anchors binary identity in git
# history. Written into the repo at artifacts/sha256-manifest.txt so that
# `git ls-tree main -- artifacts/sha256-manifest.txt` returns a blob.
$RepoRoot          = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$Manifest          = Join-Path $RepoRoot 'artifacts\sha256-manifest.txt'

Write-Host "OutputRoot (build artifacts): $OutputRoot"
Write-Host "OutputDir  (final GGUFs):     $OutputDir"
Write-Host "LlamaCppBinDir:               $LlamaCppBinDir"
Write-Host ""

# Sanity: llama-quantize.exe must exist (D-010 install)
$QuantizeExe = Join-Path $LlamaCppBinDir 'llama-quantize.exe'
if (-not (Test-Path $QuantizeExe)) {
    throw "llama-quantize.exe not found at $QuantizeExe. Install llama.cpp $LlamaCppTag per D-010, or pass -LlamaCppBinDir <path>."
}

# 1. Clone llama.cpp source at tag (provides convert_hf_to_gguf.py + gguf-py)
if (-not (Test-Path $LlamaCppSourceDir)) {
    Write-Host "[1/6] Cloning llama.cpp@$LlamaCppTag..."
    git clone --depth 1 --branch $LlamaCppTag `
        https://github.com/ggml-org/llama.cpp.git $LlamaCppSourceDir
} else {
    Write-Host "[1/6] llama.cpp source present (skip)"
}

# 2. Python venv + pinned requirements (ALWAYS isolated from global Python)
if (-not (Test-Path "$VenvDir\Scripts\Activate.ps1")) {
    Write-Host "[2/6] Creating Python venv at $VenvDir..."
    python -m venv $VenvDir
}
. "$VenvDir\Scripts\Activate.ps1"
$ReqFile = Join-Path $LlamaCppSourceDir 'requirements\requirements-convert_hf_to_gguf.txt'
if (-not (Test-Path $ReqFile)) {
    throw "Expected requirements file not found at $ReqFile (llama.cpp@$LlamaCppTag layout may differ)."
}
Write-Host "[2/6] Installing pinned convert-script requirements (venv only)..."
python -m pip install --upgrade pip --quiet
# Strip the torch line from b8922's requirements (see header comment for why)
# and install our pinned torch separately. The rest of the requirements file
# is honored verbatim so reproducibility is preserved everywhere except torch.
#
# IMPORTANT: pip resolves `-r ./...` includes relative to the requirements
# file's directory, so the modified file MUST live alongside the originals
# (next to requirements-convert_legacy_llama.txt) for the include to resolve.
$ReqDir = Split-Path $ReqFile
$ModifiedReq = Join-Path $ReqDir 'requirements-modified-no-torch.txt'
Get-Content $ReqFile | Where-Object { $_ -notmatch '^\s*torch\b' } | Set-Content $ModifiedReq
python -m pip install --quiet $TorchPin
python -m pip install -r $ModifiedReq --quiet
python -m pip install huggingface_hub --quiet

# 3. Download source safetensors
# Note: huggingface-cli was deprecated by huggingface_hub. The replacement CLI
# is `hf` (installed alongside huggingface_hub). Same flags, new entry point.
if (-not (Test-Path (Join-Path $SourceWeightsDir 'config.json'))) {
    Write-Host "[3/6] Downloading $HfModelRepo..."
    hf download $HfModelRepo --local-dir $SourceWeightsDir
} else {
    Write-Host "[3/6] Source weights present (skip)"
}

# 4. Convert safetensors to F16 GGUF intermediate
if (-not (Test-Path $F16File)) {
    Write-Host "[4/6] Converting source -> F16 GGUF..."
    python (Join-Path $LlamaCppSourceDir 'convert_hf_to_gguf.py') $SourceWeightsDir `
        --outfile $F16File `
        --outtype f16
} else {
    Write-Host "[4/6] F16 intermediate present (skip)"
}

# 5. Quantize F16 to the ladder (outputs written to OutputDir)
foreach ($Q in $Quants) {
    $OutFile = Join-Path $OutputDir "qwen3.5-0.8b-$($Q.ToLower()).gguf"
    if (-not (Test-Path $OutFile)) {
        Write-Host "[5/6] Quantizing -> $Q..."
        & $QuantizeExe $F16File $OutFile $Q
    } else {
        Write-Host "[5/6] $Q present (skip)"
    }
}

# 6. SHA256 manifest (covers deliverable GGUFs in OutputDir only;
#    the F16 intermediate in OutputRoot is an ephemeral build artifact)
Write-Host "[6/6] Hashing outputs..."
$DeliverableFiles = $Quants | ForEach-Object {
    Join-Path $OutputDir "qwen3.5-0.8b-$($_.ToLower()).gguf"
}
$ManifestLines = $DeliverableFiles | ForEach-Object {
    $h = (Get-FileHash -Algorithm SHA256 $_).Hash.ToLower()
    $name = Split-Path -Leaf $_
    "$h  $name"
}
$ManifestLines | Set-Content -Path $Manifest -Encoding utf8
Write-Host ""
Write-Host "=== SHA256 manifest ($Manifest) ==="
$ManifestLines | ForEach-Object { Write-Host $_ }
Write-Host "`nDone. Ladder ready at $OutputDir."

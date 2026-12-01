$ErrorActionPreference = "Stop"

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$python = Join-Path $repoRoot ".venv\Scripts\python.exe"

# Accept both Git clones and source ZIPs downloaded from GitHub.
$requiredProjectPaths = @(
    @{ Path = "pyproject.toml"; Type = "Leaf" },
    @{ Path = "src/ai_company/api.py"; Type = "Leaf" },
    @{ Path = "tests"; Type = "Container" }
)
foreach ($entry in $requiredProjectPaths) {
    $candidate = Join-Path $repoRoot $entry.Path
    if (-not (Test-Path -LiteralPath $candidate -PathType $entry.Type)) {
        throw "Project root check failed: expected $($entry.Path) under $repoRoot. Open the ai-business-ecosystem project root in VS Code."
    }
}
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw "Project virtual environment was not found at .venv\Scripts\python.exe."
}

$sourceCommit = "947c4be9da529b3819017114dceb0f8d54eb525d"
$rawBase = "https://raw.githubusercontent.com/ldc902/ai-business-ecosystem/$sourceCommit"
$files = @(
    "src/ai_company/api.py",
    "src/ai_company/config.py",
    "src/ai_company/provider_canary.py",
    "src/ai_company/provider_canary_execution.py",
    "src/ai_company/provider_readiness.py",
    "src/ai_company/providers.py",
    "src/ai_company/llm/contracts.py",
    "src/ai_company/llm/data_sharing.py",
    "src/ai_company/llm/spend.py",
    "src/ai_company/llm/spend_ledger.py",
    "tests/test_provider_canary_api.py",
    "tests/test_provider_canary_execution.py",
    "tests/test_provider_canary_preflight.py",
    "tests/test_provider_spend_guard.py",
    "tests/test_provider_spend_ledger.py",
    "tests/test_provider_data_sharing.py",
    "tests/test_provider_readiness.py"
)
$testFiles = @(
    "tests/test_provider_canary_api.py",
    "tests/test_provider_canary_execution.py",
    "tests/test_provider_canary_preflight.py",
    "tests/test_provider_spend_guard.py",
    "tests/test_provider_spend_ledger.py",
    "tests/test_provider_data_sharing.py",
    "tests/test_provider_readiness.py"
)

$runId = [guid]::NewGuid().ToString("N")
$downloadRoot = Join-Path $env:TEMP ("ai-ecosystem-mvp03d22-download-" + $runId)
$backupRoot = Join-Path $env:TEMP ("ai-ecosystem-mvp03d22-backup-" + (Get-Date -Format "yyyyMMdd-HHmmss") + "-" + $runId.Substring(0, 8))
$backupCreated = $false

try {
    New-Item -ItemType Directory -Path $downloadRoot -Force | Out-Null

    Write-Host "Downloading seventeen pinned MVP-03D.2.2 source/test files from commit $sourceCommit ..."
    foreach ($relativePath in $files) {
        $downloadPath = Join-Path $downloadRoot $relativePath
        New-Item -ItemType Directory -Path (Split-Path -Parent $downloadPath) -Force | Out-Null
        Invoke-WebRequest -Uri "$rawBase/$relativePath" -OutFile $downloadPath -ErrorAction Stop
        if (-not (Test-Path -LiteralPath $downloadPath -PathType Leaf) -or
            (Get-Item -LiteralPath $downloadPath).Length -eq 0) {
            throw "Download failed or produced an empty file: $relativePath"
        }
    }

    Write-Host "All downloads succeeded. Preserving existing target files before replacement."
    foreach ($relativePath in $files) {
        $targetPath = Join-Path $repoRoot $relativePath
        $downloadPath = Join-Path $downloadRoot $relativePath
        New-Item -ItemType Directory -Path (Split-Path -Parent $targetPath) -Force | Out-Null

        if (Test-Path -LiteralPath $targetPath -PathType Leaf) {
            $backupPath = Join-Path $backupRoot $relativePath
            New-Item -ItemType Directory -Path (Split-Path -Parent $backupPath) -Force | Out-Null
            Copy-Item -LiteralPath $targetPath -Destination $backupPath -Force
            $backupCreated = $true
        }
        Copy-Item -LiteralPath $downloadPath -Destination $targetPath -Force
    }

    if ($backupCreated) {
        Write-Host "Previous versions of replaced files are preserved at: $backupRoot"
    }

    Write-Host ""
    Write-Host "Running MVP-03D.2.2 owner API, fake-provider, spend and data-sharing regression tests..."
    Push-Location $repoRoot
    try {
        & $python -m pytest -q @testFiles
        $testExitCode = $LASTEXITCODE
    }
    finally {
        Pop-Location
    }

    if ($testExitCode -ne 0) {
        Write-Error "MVP-03D.2.2 validation failed with pytest exit code $testExitCode. Review the output above."
        exit $testExitCode
    }

    Write-Host ""
    Write-Host "MVP-03D.2.2 focused validation passed. Tests use fake provider transports; no live provider call is part of this selection."
}
finally {
    if (Test-Path -LiteralPath $downloadRoot) {
        Remove-Item -LiteralPath $downloadRoot -Recurse -Force
    }
}

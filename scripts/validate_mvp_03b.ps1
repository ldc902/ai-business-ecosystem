$ErrorActionPreference = "Stop"

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$python = Join-Path $repoRoot ".venv\Scripts\python.exe"

# Accept both a Git clone and a source ZIP extracted from GitHub.
# The project-root checks prevent accidentally running from an unrelated folder.
$requiredProjectPaths = @(
    @{ Path = "pyproject.toml"; Kind = "Leaf" },
    @{ Path = "src/ai_company/api.py"; Kind = "Leaf" },
    @{ Path = "tests"; Kind = "Container" }
)
foreach ($entry in $requiredProjectPaths) {
    $candidate = Join-Path $repoRoot $entry.Path
    $expectedType = if ($entry.Kind -eq "Container") { "Container" } else { "Leaf" }
    if (-not (Test-Path -LiteralPath $candidate -PathType $expectedType)) {
        throw "Project root check failed: expected $($entry.Path) under $repoRoot. Open the ai-business-ecosystem project root in VS Code."
    }
}
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw "Project virtual environment was not found at .venv\Scripts\python.exe. Create/activate the repository environment before running this task."
}

$sourceCommit = "87210ccbb4e1407c8ae742ad5351a85a33075704"
$rawBase = "https://raw.githubusercontent.com/ldc902/ai-business-ecosystem/$sourceCommit"
$files = @(
    "src/ai_company/agent_message_ledger.py",
    "src/ai_company/api.py",
    "src/ai_company/static/console.js",
    "tests/test_agent_message_ledger.py",
    "tests/test_agent_message_api.py",
    "tests/test_console.py"
)
$testFiles = @(
    "tests/test_agent_message_ledger.py",
    "tests/test_agent_message_api.py",
    "tests/test_console.py",
    "tests/test_owner_goal_ledger.py",
    "tests/test_owner_goal_api.py",
    "tests/test_provider_readiness.py"
)

$downloadRoot = Join-Path $env:TEMP ("ai-ecosystem-mvp03b-download-" + [guid]::NewGuid().ToString("N"))
$backupRoot = Join-Path $env:TEMP ("ai-ecosystem-mvp03b-backup-" + (Get-Date -Format "yyyyMMdd-HHmmss"))
$backupCreated = $false

try {
    New-Item -ItemType Directory -Path $downloadRoot -Force | Out-Null

    Write-Host "Downloading six pinned MVP-03B files from commit $sourceCommit ..."
    foreach ($relativePath in $files) {
        $downloadPath = Join-Path $downloadRoot $relativePath
        $downloadDirectory = Split-Path -Parent $downloadPath
        New-Item -ItemType Directory -Path $downloadDirectory -Force | Out-Null
        $uri = "$rawBase/$relativePath"
        Invoke-WebRequest -Uri $uri -OutFile $downloadPath -ErrorAction Stop
        if (-not (Test-Path -LiteralPath $downloadPath -PathType Leaf) -or
            (Get-Item -LiteralPath $downloadPath).Length -eq 0) {
            throw "Download failed or produced an empty file: $relativePath"
        }
    }

    Write-Host "All downloads succeeded. Backing up existing target files before replacing them."
    foreach ($relativePath in $files) {
        $targetPath = Join-Path $repoRoot $relativePath
        $downloadPath = Join-Path $downloadRoot $relativePath
        $targetDirectory = Split-Path -Parent $targetPath
        New-Item -ItemType Directory -Path $targetDirectory -Force | Out-Null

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
    Write-Host "Running the MVP-03B focused regression selection with the project virtual environment..."
    Push-Location $repoRoot
    try {
        & $python -m pytest -q @testFiles
        $testExitCode = $LASTEXITCODE
    }
    finally {
        Pop-Location
    }

    if ($testExitCode -ne 0) {
        Write-Error "MVP-03B validation failed with pytest exit code $testExitCode. Review the output above."
        exit $testExitCode
    }

    Write-Host ""
    Write-Host "MVP-03B focused validation passed. Review the pytest summary above (53 cases are expected on the pinned source tree)."
}
finally {
    if (Test-Path -LiteralPath $downloadRoot) {
        Remove-Item -LiteralPath $downloadRoot -Recurse -Force
    }
}

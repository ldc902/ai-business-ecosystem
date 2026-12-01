[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateNotNullOrEmpty()]
    [string]$Model,

    [Parameter()]
    [ValidateRange(1024, 65535)]
    [int]$Port = 8000
)

$ErrorActionPreference = "Stop"

# The model ID is an explicit owner choice. The provider credential is collected
# as hidden input and is never written to disk.
if ($Model -cnotmatch '^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$') {
    throw "Model must be a non-empty provider model ID containing only safe ASCII characters."
}

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$python = Join-Path $repoRoot ".venv\Scripts\python.exe"
foreach ($requiredPath in @("pyproject.toml", "src\ai_company\api.py")) {
    if (-not (Test-Path -LiteralPath (Join-Path $repoRoot $requiredPath) -PathType Leaf)) {
        throw "Project root check failed: expected $requiredPath under $repoRoot."
    }
}
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw "Project virtual environment was not found at .venv\Scripts\python.exe."
}

$environmentNames = @(
    "PYTHONPATH",
    "OPENAI_API_KEY",
    "OPENAI_MODEL",
    "DEMO_MODE",
    "EMBEDDED_WORKER_ENABLED",
    "PROVIDER_CONNECTIVITY_CANARY_ENABLED",
    "HOST",
    "PORT"
)
$previousEnvironment = @{}
foreach ($name in $environmentNames) {
    $previousEnvironment[$name] = [Environment]::GetEnvironmentVariable(
        $name,
        [EnvironmentVariableTarget]::Process
    )
}

$secureApiKey = $null
$apiKeyPointer = [IntPtr]::Zero
$plainApiKey = $null
$serverExitCode = $null

try {
    $secureApiKey = Read-Host -Prompt "OpenAI API key (hidden; process-scoped only, not saved to .env)" -AsSecureString
    if ($null -eq $secureApiKey -or $secureApiKey.Length -eq 0) {
        throw "An OpenAI API key is required to start the configured canary review server."
    }

    $apiKeyPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureApiKey)
    $plainApiKey = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($apiKeyPointer)
    if ([string]::IsNullOrWhiteSpace($plainApiKey)) {
        throw "The supplied OpenAI API key was empty."
    }

    [Environment]::SetEnvironmentVariable("PYTHONPATH", (Join-Path $repoRoot "src"), [EnvironmentVariableTarget]::Process)
    [Environment]::SetEnvironmentVariable("OPENAI_API_KEY", $plainApiKey, [EnvironmentVariableTarget]::Process)
    [Environment]::SetEnvironmentVariable("OPENAI_MODEL", $Model, [EnvironmentVariableTarget]::Process)
    [Environment]::SetEnvironmentVariable("DEMO_MODE", "true", [EnvironmentVariableTarget]::Process)
    [Environment]::SetEnvironmentVariable("EMBEDDED_WORKER_ENABLED", "false", [EnvironmentVariableTarget]::Process)
    [Environment]::SetEnvironmentVariable("PROVIDER_CONNECTIVITY_CANARY_ENABLED", "false", [EnvironmentVariableTarget]::Process)
    [Environment]::SetEnvironmentVariable("HOST", "127.0.0.1", [EnvironmentVariableTarget]::Process)
    [Environment]::SetEnvironmentVariable("PORT", [string]$Port, [EnvironmentVariableTarget]::Process)

    Write-Host ""
    Write-Host "Starting the local owner-review API at http://127.0.0.1:$Port"
    Write-Host "Model ID: $Model"
    Write-Host "Safety overrides: DEMO_MODE=true; EMBEDDED_WORKER_ENABLED=false; PROVIDER_CONNECTIVITY_CANARY_ENABLED=false"
    Write-Host "The OpenAI key is process-scoped, hidden during entry, and is not written to .env or printed."
    Write-Host "Stop the server with Ctrl+C. The prior PowerShell process environment will then be restored."
    Write-Host ""

    Push-Location $repoRoot
    try {
        & $python -m uvicorn ai_company.api:app --host 127.0.0.1 --port $Port
        $serverExitCode = $LASTEXITCODE
    }
    finally {
        Pop-Location
    }

    if ($null -ne $serverExitCode -and $serverExitCode -ne 0) {
        Write-Warning "The local API process exited with code $serverExitCode."
    }
}
finally {
    foreach ($name in $environmentNames) {
        [Environment]::SetEnvironmentVariable(
            $name,
            $previousEnvironment[$name],
            [EnvironmentVariableTarget]::Process
        )
    }

    if ($apiKeyPointer -ne [IntPtr]::Zero) {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($apiKeyPointer)
    }
    if ($null -ne $secureApiKey) {
        $secureApiKey.Dispose()
    }
    $plainApiKey = $null
    $secureApiKey = $null
}

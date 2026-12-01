$ErrorActionPreference = "Stop"

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$targetPath = Join-Path $repoRoot "scripts\start_mvp_03d_4_local_review.ps1"
$sourceCommit = "e5e0e6171d6d47d6e5e18ad71e428b3da616ac2b"
$sourceUrl = "https://raw.githubusercontent.com/ldc902/ai-business-ecosystem/$sourceCommit/scripts/start_mvp_03d_4_local_review.ps1"

foreach ($required in @("pyproject.toml", "src\ai_company\api.py", ".venv\Scripts\python.exe")) {
    if (-not (Test-Path -LiteralPath (Join-Path $repoRoot $required) -PathType Leaf)) {
        throw "Project preflight failed: expected $required under $repoRoot."
    }
}

$runId = [guid]::NewGuid().ToString("N")
$downloadPath = Join-Path $env:TEMP ("mvp03d4a-launcher-" + $runId + ".ps1")
$backupRoot = Join-Path $env:TEMP ("mvp03d4a-backup-" + (Get-Date -Format "yyyyMMdd-HHmmss") + "-" + $runId.Substring(0, 8))

try {
    Write-Host "Downloading pinned MVP-03D.4A launcher source from commit $sourceCommit ..."
    Invoke-WebRequest -Uri $sourceUrl -OutFile $downloadPath -ErrorAction Stop
    if (-not (Test-Path -LiteralPath $downloadPath -PathType Leaf) -or
        (Get-Item -LiteralPath $downloadPath).Length -eq 0) {
        throw "Pinned launcher download failed or produced an empty file."
    }

    $tokens = $null
    $parseErrors = $null
    [System.Management.Automation.Language.Parser]::ParseFile(
        $downloadPath,
        [ref]$tokens,
        [ref]$parseErrors
    ) | Out-Null

    if ($parseErrors.Count -gt 0) {
        $messages = ($parseErrors | ForEach-Object {
            "Line $($_.Extent.StartLineNumber): $($_.Message)"
        }) -join [Environment]::NewLine
        throw ("PowerShell parser rejected the pinned launcher:" + [Environment]::NewLine + $messages)
    }
    Write-Host "PowerShell syntax parse: passed."

    $source = Get-Content -LiteralPath $downloadPath -Raw
    $checks = [ordered]@{
        "model argument is mandatory" = $source -match '(?s)\[Parameter\(Mandatory\s*=\s*\$true\)\].*?\[string\]\$Model'
        "model identifier is validated" = $source -match '\$Model\s+-cnotmatch'
        "API key is read as SecureString" = $source -match '(?s)Read-Host\b.*?-AsSecureString'
        "key is never passed as a process argument" = $source -match '(?s)&\s*\$python\s+-m\s+uvicorn' -and $source -notmatch '(?im)^\s*&\s*\$python[^\r\n]*\$plainApiKey'
        "API binds to IPv4 loopback" = $source -match '--host\s+127\.0\.0\.1' -and $source -match '"HOST",\s*"127\.0\.0\.1"'
        "demo mode is forced on" = $source -match '"DEMO_MODE",\s*"true"'
        "embedded worker is forced off" = $source -match '"EMBEDDED_WORKER_ENABLED",\s*"false"'
        "canary feature flag is forced off" = $source -match '"PROVIDER_CONNECTIVITY_CANARY_ENABLED",\s*"false"'
        "previous environment is restored in finally" = $source -match '(?s)finally\s*\{.*?SetEnvironmentVariable\(' -and $source -match '\$previousEnvironment\[\$name\]'
        "temporary unmanaged key buffer is freed" = $source -match 'ZeroFreeBSTR\(\$apiKeyPointer\)'
        "SecureString is disposed" = $source -match '\$secureApiKey\.Dispose\(\)'
        "no common file-export commands are used" = $source -notmatch '(?im)^\s*(Set-Content|Add-Content|Out-File|Export-Clixml)\b'
    }

    $failed = @($checks.GetEnumerator() | Where-Object { -not $_.Value })
    foreach ($entry in $checks.GetEnumerator()) {
        if ($entry.Value) {
            Write-Host ("PASS  " + $entry.Key)
        }
        else {
            Write-Host ("FAIL  " + $entry.Key)
        }
    }
    if ($failed.Count -gt 0) {
        throw "$($failed.Count) launcher safety contract check(s) failed. The local launcher was not replaced."
    }

    Write-Host ""
    Write-Host "All MVP-03D.4A static launcher checks passed. No API key was requested, no server was started, and no provider request was made."

    if (Test-Path -LiteralPath $targetPath -PathType Leaf) {
        New-Item -ItemType Directory -Path $backupRoot -Force | Out-Null
        Copy-Item -LiteralPath $targetPath -Destination (Join-Path $backupRoot "start_mvp_03d_4_local_review.ps1") -Force
        Write-Host "Previous local launcher preserved at: $backupRoot"
    }
    Copy-Item -LiteralPath $downloadPath -Destination $targetPath -Force
    Write-Host "Pinned launcher installed at: $targetPath"
}
finally {
    if (Test-Path -LiteralPath $downloadPath -PathType Leaf) {
        Remove-Item -LiteralPath $downloadPath -Force
    }
}

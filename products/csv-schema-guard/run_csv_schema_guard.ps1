# Run one local CSV schema check and preserve the CLI's exit code.
# Exit codes: 0 = no material drift, 1 = drift found, 2 = input/configuration error.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$InputCsv,

    [Parameter(Mandatory = $true)]
    [string]$BaselineJson,

    [Parameter(Mandatory = $true)]
    [string]$ReportDirectory
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$command = Get-Command "csv-schema-guard" -CommandType Application -ErrorAction SilentlyContinue
if ($null -eq $command) {
    Write-Error "csv-schema-guard is not installed or is not available on PATH."
    exit 2
}

try {
    $timestamp = [DateTime]::UtcNow.ToString("yyyyMMddTHHmmssfffZ")
    $reportPath = Join-Path -Path $ReportDirectory -ChildPath "schema-drift-$timestamp-$PID.json"
    & $command.Source compare $InputCsv --baseline $BaselineJson --report $reportPath
    $result = $LASTEXITCODE
    exit $result
}
catch {
    Write-Error "Scheduled schema check could not be started."
    exit 2
}

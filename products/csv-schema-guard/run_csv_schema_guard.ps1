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

$command = Get-Command "csv-schema-guard" -CommandType Application -ErrorAction SilentlyContinue
if ($null -eq $command) {
    [Console]::Error.WriteLine("csv-schema-guard is not installed or is not available on PATH.")
    exit 2
}

try {
    $timestamp = [DateTime]::UtcNow.ToString("yyyyMMddTHHmmssfffZ")
    $reportPath = Join-Path -Path $ReportDirectory -ChildPath "schema-drift-$timestamp-$PID.json"
}
catch {
    [Console]::Error.WriteLine("Scheduled schema check could not be prepared.")
    exit 2
}

# Keep native stderr from being promoted to a PowerShell terminating error so
# the CLI's documented return code (especially 1 for a drift finding) survives.
$ErrorActionPreference = "Continue"
& $command.Path compare $InputCsv --baseline $BaselineJson --report $reportPath
$exitCode = $LASTEXITCODE
exit $exitCode

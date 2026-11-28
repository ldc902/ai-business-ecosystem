# Run one local CSV schema check and preserve the CLI's exit code.
# Exit codes: 0 = no material drift, 1 = drift found, 2 = input/configuration error.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$InputCsv,

    [Parameter(Mandatory = $true)]
    [string]$BaselineJson,

    [Parameter(Mandatory = $true)]
    [string]$ReportDirectory,

    # Set this to the executable inside the project's virtual environment when
    # Task Scheduler starts a clean PowerShell process that does not inherit an
    # interactive venv activation. If omitted, resolve the CLI from PATH.
    [string]$CliPath
)

Set-StrictMode -Version Latest

$commandPath = $null

if (-not [string]::IsNullOrWhiteSpace($CliPath)) {
    if (-not (Test-Path -LiteralPath $CliPath -PathType Leaf)) {
        [Console]::Error.WriteLine("The configured csv-schema-guard executable path does not exist.")
        exit 2
    }

    try {
        $commandPath = (Resolve-Path -LiteralPath $CliPath -ErrorAction Stop).Path
    }
    catch {
        [Console]::Error.WriteLine("The configured csv-schema-guard executable path is invalid.")
        exit 2
    }
}
else {
    $command = Get-Command "csv-schema-guard" -CommandType Application -ErrorAction SilentlyContinue
    if ($null -eq $command) {
        [Console]::Error.WriteLine("csv-schema-guard is not installed or is not available on PATH.")
        exit 2
    }
    $commandPath = $command.Path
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
& $commandPath compare $InputCsv --baseline $BaselineJson --report $reportPath
$exitCode = $LASTEXITCODE
exit $exitCode

[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$wheel = Get-ChildItem -LiteralPath (Join-Path $root 'wheel') -Filter 'csv_schema_guard-0.1.0-*.whl' | Select-Object -First 1
if ($null -eq $wheel) {
    [Console]::Error.WriteLine('Bundled CSV Schema Guard wheel was not found.')
    exit 2
}

$launcher = Get-Command 'py' -ErrorAction SilentlyContinue
if ($null -ne $launcher) {
    $pythonExe = $launcher.Source
    $pythonArgs = @('-3')
} else {
    $python = Get-Command 'python' -ErrorAction SilentlyContinue
    if ($null -eq $python) {
        [Console]::Error.WriteLine('Python 3.11+ was not found. Install Python and retry.')
        exit 2
    }
    $pythonExe = $python.Source
    $pythonArgs = @()
}

& $pythonExe @pythonArgs -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 2)"
if ($LASTEXITCODE -ne 0) {
    [Console]::Error.WriteLine('Python 3.11 or newer is required.')
    exit 2
}

$manifest = Join-Path $root 'BUILD_MANIFEST.txt'
$verifier = Join-Path $PSScriptRoot 'verify_wheel.py'
& $pythonExe @pythonArgs $verifier $manifest $wheel.FullName
if ($LASTEXITCODE -ne 0) {
    [Console]::Error.WriteLine('Bundled wheel integrity verification failed. Installation stopped.')
    exit 2
}

$venv = Join-Path $root '.venv'
& $pythonExe @pythonArgs -m venv $venv
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$venvPython = Join-Path $venv 'Scripts\python.exe'
& $venvPython -m pip install --no-index $wheel.FullName
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Output 'Installed CSV Schema Guard into the local .venv.'

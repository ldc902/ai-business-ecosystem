from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
PRODUCT = REPOSITORY_ROOT / "products" / "csv-schema-guard"


@pytest.mark.parametrize("exit_code", [0, 1, 2])
def test_shell_runner_preserves_cli_exit_code_and_passes_paths(
    tmp_path: Path, exit_code: int
) -> None:
    bash = shutil.which("bash")
    if bash is None:
        pytest.skip("bash is not available on this platform")

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    argument_log = tmp_path / "arguments.json"
    fake_cli = bin_dir / "csv-schema-guard"
    fake_cli.write_text(
        "#!/usr/bin/env python3\n"
        "import json, os, sys\n"
        "with open(os.environ['ARGUMENT_LOG'], 'w', encoding='utf-8') as handle:\n"
        "    json.dump(sys.argv[1:], handle)\n"
        "raise SystemExit(int(os.environ['FAKE_EXIT_CODE']))\n",
        encoding="utf-8",
    )
    fake_cli.chmod(0o755)

    input_csv = tmp_path / "latest.csv"
    baseline = tmp_path / "baseline.json"
    report_dir = tmp_path / "private-reports"
    input_csv.write_text("id,value\n1,2\n", encoding="utf-8")
    baseline.write_text("{}", encoding="utf-8")

    environment = os.environ.copy()
    environment["PATH"] = str(bin_dir) + os.pathsep + environment.get("PATH", "")
    environment["ARGUMENT_LOG"] = str(argument_log)
    environment["FAKE_EXIT_CODE"] = str(exit_code)

    completed = subprocess.run(
        [
            bash,
            str(PRODUCT / "run_csv_schema_guard.sh"),
            str(input_csv),
            str(baseline),
            str(report_dir),
        ],
        check=False,
        capture_output=True,
        text=True,
        env=environment,
    )

    assert completed.returncode == exit_code
    arguments = json.loads(argument_log.read_text(encoding="utf-8"))
    assert arguments[:4] == [
        "compare",
        str(input_csv),
        "--baseline",
        str(baseline),
    ]
    assert arguments[4] == "--report"
    report_path = Path(arguments[5])
    assert report_path.parent == report_dir
    assert report_path.name.startswith("schema-drift-")
    assert report_path.suffix == ".json"


def test_powershell_runner_keeps_exit_code_and_uses_unique_report_name() -> None:
    script = (PRODUCT / "run_csv_schema_guard.ps1").read_text(encoding="utf-8")
    assert "$LASTEXITCODE" in script
    assert "schema-drift-$timestamp-$PID.json" in script
    assert "--baseline" in script
    assert "--report" in script
    assert "[string]$CliPath" in script
    assert "Test-Path -LiteralPath $CliPath -PathType Leaf" in script
    assert "& $commandPath compare" in script


@pytest.mark.parametrize("exit_code", [0, 1, 2])
def test_powershell_runner_uses_explicit_virtualenv_cli_and_preserves_exit_code(
    tmp_path: Path, exit_code: int
) -> None:
    if os.name != "nt":
        pytest.skip("The Windows PowerShell runner can only be exercised on Windows.")
    powershell = shutil.which("pwsh") or shutil.which("powershell")
    if powershell is None:
        pytest.skip("PowerShell is not available on this Windows runner.")

    argument_log = tmp_path / "arguments.log"
    fake_cli = tmp_path / "fake csv-schema-guard.cmd"
    fake_cli.write_text(
        "@echo off\\r\\n"
        'echo %* > "%ARGUMENT_LOG%"\\r\\n'
        "exit /b %FAKE_EXIT_CODE%\\r\\n",
        encoding="utf-8",
    )

    input_csv = tmp_path / "latest.csv"
    baseline = tmp_path / "baseline.json"
    report_dir = tmp_path / "private-reports"
    input_csv.write_text("id,value\\n1,2\\n", encoding="utf-8")
    baseline.write_text("{}", encoding="utf-8")

    environment = os.environ.copy()
    environment["ARGUMENT_LOG"] = str(argument_log)
    environment["FAKE_EXIT_CODE"] = str(exit_code)

    completed = subprocess.run(
        [
            powershell,
            "-NoProfile",
            "-File",
            str(PRODUCT / "run_csv_schema_guard.ps1"),
            "-InputCsv",
            str(input_csv),
            "-BaselineJson",
            str(baseline),
            "-ReportDirectory",
            str(report_dir),
            "-CliPath",
            str(fake_cli),
        ],
        check=False,
        capture_output=True,
        text=True,
        env=environment,
    )

    assert completed.returncode == exit_code
    arguments = argument_log.read_text(encoding="utf-8")
    assert "compare" in arguments
    assert str(input_csv) in arguments
    assert "--baseline" in arguments
    assert str(baseline) in arguments
    assert "--report" in arguments
    assert str(report_dir) in arguments
    assert "schema-drift-" in arguments
    assert arguments.rstrip().endswith(".json")

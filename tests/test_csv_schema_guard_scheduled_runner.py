from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
PRODUCT = REPOSITORY_ROOT / "products" / "csv-schema-guard"


def _require_runnable_bash() -> str:
    bash = shutil.which("bash")
    if bash is None:
        pytest.skip("bash is not available on this platform")

    # Windows app-execution aliases can make shutil.which("bash") return
    # Microsoft\\WindowsApps\\bash.EXE even when no Bash/WSL runtime exists.
    # Probe actual command execution before treating that alias as Bash.
    try:
        probe = subprocess.run(
            [bash, "-c", "exit 0"],
            check=False,
            capture_output=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        pytest.skip("bash was found but could not execute a shell command")

    if probe.returncode != 0:
        pytest.skip("bash was found but no runnable Bash runtime is available")
    return bash


@pytest.mark.parametrize("exit_code", [0, 1, 2])
def test_shell_runner_preserves_cli_exit_code_and_passes_paths(
    tmp_path: Path, exit_code: int
) -> None:
    bash = _require_runnable_bash()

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

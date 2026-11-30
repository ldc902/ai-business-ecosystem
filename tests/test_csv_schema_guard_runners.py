from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "products" / "csv-schema-guard" / "run_csv_schema_guard.sh"


@pytest.mark.skipif(shutil.which("bash") is None, reason="Bash is required for POSIX runner tests")
def test_posix_runner_uses_explicit_virtualenv_executable_and_preserves_exit_code(tmp_path):
    executable = tmp_path / "csv-schema-guard"
    args_file = tmp_path / "captured-args.txt"
    executable.write_text(
        "#!/bin/sh\n"
        'printf "%s\\n" "$@" > "$MOCK_ARGS_FILE"\n'
        'exit "\${MOCK_EXIT_CODE:-0}"\n',
        encoding="utf-8",
    )
    executable.chmod(0o755)

    env = os.environ.copy()
    env["CSV_SCHEMA_GUARD_BIN"] = str(executable)
    env["MOCK_ARGS_FILE"] = str(args_file)
    env["MOCK_EXIT_CODE"] = "1"

    result = subprocess.run(
        [
            shutil.which("bash"),
            str(RUNNER),
            "input.csv",
            "baseline.json",
            str(tmp_path / "reports"),
        ],
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=15,
    )

    assert result.returncode == 1
    args = args_file.read_text(encoding="utf-8").splitlines()
    assert args[:4] == ["compare", "input.csv", "--baseline", "baseline.json"]
    assert args[4] == "--report"
    assert args[5].startswith(str(tmp_path / "reports"))


@pytest.mark.skipif(shutil.which("bash") is None, reason="Bash is required for POSIX runner tests")
def test_posix_runner_returns_two_for_non_executable_override(tmp_path):
    candidate = tmp_path / "not-executable"
    candidate.write_text("not an executable", encoding="utf-8")

    env = os.environ.copy()
    env["CSV_SCHEMA_GUARD_BIN"] = str(candidate)

    result = subprocess.run(
        [
            shutil.which("bash"),
            str(RUNNER),
            "input.csv",
            "baseline.json",
            str(tmp_path / "reports"),
        ],
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=15,
    )

    assert result.returncode == 2
    assert "not an executable file" in result.stderr


@pytest.mark.skipif(shutil.which("bash") is None, reason="Bash is required for POSIX runner tests")
def test_posix_runner_returns_two_for_wrong_argument_count():
    result = subprocess.run(
        [shutil.which("bash"), str(RUNNER), "only-one-argument"],
        capture_output=True,
        text=True,
        check=False,
        timeout=15,
    )
    assert result.returncode == 2
    assert "Usage:" in result.stderr

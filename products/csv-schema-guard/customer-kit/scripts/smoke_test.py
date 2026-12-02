from __future__ import annotations

import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "samples"
if sys.platform == "win32":
    CLI = ROOT / ".venv" / "Scripts" / "csv-schema-guard.exe"
else:
    CLI = ROOT / ".venv" / "bin" / "csv-schema-guard"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run(args: list[str], expected: int) -> None:
    result = subprocess.run([str(CLI), *args], capture_output=True, text=True, check=False)
    if result.returncode != expected:
        raise SystemExit(
            f"Expected exit {expected}, got {result.returncode}.\n"
            f"stdout: {result.stdout}\nstderr: {result.stderr}"
        )


def main() -> int:
    if not CLI.exists():
        print("Install the wheel first using scripts/install_windows.ps1 or scripts/install_posix.sh.", file=sys.stderr)
        return 2

    sample_inputs = (
        SAMPLES / "sample_baseline.csv",
        SAMPLES / "sample_changed.csv",
        SAMPLES / "sample_baseline.schema.json",
    )
    sample_digests = {path: sha256(path) for path in sample_inputs}

    with tempfile.TemporaryDirectory(prefix="csv-schema-guard-smoke-") as temp:
        out = Path(temp)
        clean_report = out / "clean.json"
        drift_report = out / "drift.json"
        invalid_report = out / "invalid.json"
        existing_report = out / "existing.json"
        existing_report.write_text("do-not-overwrite\n", encoding="utf-8")

        run([
            "compare", str(SAMPLES / "sample_baseline.csv"),
            "--baseline", str(SAMPLES / "sample_baseline.schema.json"),
            "--report", str(clean_report),
        ], 0)
        run([
            "compare", str(SAMPLES / "sample_changed.csv"),
            "--baseline", str(SAMPLES / "sample_baseline.schema.json"),
            "--report", str(drift_report),
        ], 1)
        run([
            "compare", str(out / "missing.csv"),
            "--baseline", str(SAMPLES / "sample_baseline.schema.json"),
            "--report", str(invalid_report),
        ], 2)
        run([
            "compare", str(SAMPLES / "sample_baseline.csv"),
            "--baseline", str(SAMPLES / "sample_baseline.schema.json"),
            "--report", str(existing_report),
        ], 2)

        if not clean_report.is_file() or not drift_report.is_file():
            raise SystemExit("Expected comparison reports were not created.")
        if invalid_report.exists():
            raise SystemExit("Invalid input unexpectedly created an output report.")
        if existing_report.read_text(encoding="utf-8") != "do-not-overwrite\n":
            raise SystemExit("An existing report file was overwritten.")
        changed_samples = [
            path.name for path, expected_digest in sample_digests.items()
            if sha256(path) != expected_digest
        ]
        if changed_samples:
            raise SystemExit(
                "Smoke test modified sample inputs or the baseline manifest: "
                + ", ".join(changed_samples)
            )

    print(
        "PASS: no-drift=0, drift=1, invalid-input=2, existing-report=2; "
        "reports are non-overwriting and sample inputs/baseline are unchanged."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

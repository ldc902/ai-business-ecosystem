from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile


PRODUCT = (
    Path(__file__).resolve().parents[1]
    / "products"
    / "csv-schema-guard"
)


def test_customer_starter_kit_includes_intake_and_delivery_documents(tmp_path):
    wheel = tmp_path / "csv_schema_guard-0.1.0-py3-none-any.whl"
    wheel.write_bytes(b"synthetic package-builder fixture")
    output = tmp_path / "csv-schema-guard-customer-kit.zip"

    completed = subprocess.run(
        [
            sys.executable,
            str(PRODUCT / "package_customer_kit.py"),
            "--product-dir",
            str(PRODUCT),
            "--wheel",
            str(wheel),
            "--output",
            str(output),
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    assert output.is_file()

    repeated_output = tmp_path / "csv-schema-guard-customer-kit-repeat.zip"
    repeated = subprocess.run(
        [
            sys.executable,
            str(PRODUCT / "package_customer_kit.py"),
            "--product-dir",
            str(PRODUCT),
            "--wheel",
            str(wheel),
            "--output",
            str(repeated_output),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert repeated.returncode == 0, repeated.stderr
    assert output.read_bytes() == repeated_output.read_bytes()

    expected = {
        "README.md",
        "PRIVACY_AND_LIMITS.md",
        "ACCEPTANCE_CHECKLIST.md",
        "BUYER_INTAKE_TEMPLATE.md",
        "DELIVERY_HANDOFF_TEMPLATE.md",
        "scripts/install_windows.ps1",
        "scripts/install_posix.sh",
        "scripts/run_csv_schema_guard.sh",
        "scripts/smoke_test.py",
        "BUILD_MANIFEST.txt",
    }
    with ZipFile(output) as archive:
        assert archive.testzip() is None
        assert expected.issubset(set(archive.namelist()))
        assert all(
            item.date_time == (2020, 1, 1, 0, 0, 0)
            and item.create_system == 3
            and item.external_attr == (0o100644 << 16)
            for item in archive.infolist()
        )
        readme = archive.read("README.md").decode("utf-8")
        intake = archive.read("BUYER_INTAKE_TEMPLATE.md").decode("utf-8")
        handoff = archive.read("DELIVERY_HANDOFF_TEMPLATE.md").decode("utf-8")
        manifest = archive.read("BUILD_MANIFEST.txt").decode("utf-8")

    assert "15 7 * * 1-5 /bin/bash" in readme
    assert "15 7 * * 1-5 /usr/bin/bash" not in readme
    product_readme = (PRODUCT / "README.md").read_text(encoding="utf-8")
    assert "15 7 * * 1-5 /bin/bash" in product_readme
    assert "15 7 * * 1-5 /usr/bin/bash" not in product_readme
    assert "Do not attach the buyer's real CSV" in intake
    assert "source file will stay on the buyer's device" in intake
    assert "the real file and generated baseline remain under the buyer's control" in intake.lower()
    assert "The buyer selects a known-good export" in handoff
    assert "Windows Task Scheduler automation is not included" in handoff
    assert "Network/API use: none" in manifest
    assert "Windows Task Scheduler: not supported by this kit; manual CLI use only" in manifest

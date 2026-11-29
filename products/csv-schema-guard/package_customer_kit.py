from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


_ARCHIVE_TIMESTAMP = (2020, 1, 1, 0, 0, 0)


def _write_archive_entry(bundle: ZipFile, arcname: str, data: bytes) -> None:
    """Write one entry with stable ZIP metadata so identical inputs reproduce bytes."""
    info = ZipInfo(arcname, date_time=_ARCHIVE_TIMESTAMP)
    info.compress_type = ZIP_DEFLATED
    info.create_system = 3
    info.external_attr = 0o100644 << 16
    info.flag_bits = 0
    bundle.writestr(
        info,
        data,
        compress_type=ZIP_DEFLATED,
        compresslevel=9,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Assemble the CSV Schema Guard customer starter kit.")
    parser.add_argument("--product-dir", type=Path, required=True)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    product = args.product_dir.resolve()
    customer = product / "customer-kit"
    wheel = args.wheel.resolve()
    output = args.output.resolve()
    if not wheel.is_file() or wheel.suffix != ".whl" or "csv_schema_guard-0.1.0-" not in wheel.name:
        raise SystemExit("Expected the built csv_schema_guard 0.1.0 wheel.")

    required = [
        customer / "README.md",
        customer / "PRIVACY_AND_LIMITS.md",
        customer / "ACCEPTANCE_CHECKLIST.md",
        customer / "BUYER_INTAKE_TEMPLATE.md",
        customer / "DELIVERY_HANDOFF_TEMPLATE.md",
        customer / "scripts" / "install_windows.ps1",
        customer / "scripts" / "install_posix.sh",
        customer / "scripts" / "run_csv_schema_guard.sh",
        customer / "scripts" / "smoke_test.py",
        product / "sample_baseline.csv",
        product / "sample_baseline.schema.json",
        product / "sample_changed.csv",
        product / "sample_drift_report.json",
    ]
    missing = [str(path.relative_to(product)) for path in required if not path.is_file()]
    if missing:
        raise SystemExit("Customer kit files are missing: " + ", ".join(missing))

    output.parent.mkdir(parents=True, exist_ok=True)
    manifest_rows = [
        "Product: CSV Schema Guard Customer Starter Kit",
        "Version: 0.1.0",
        "Python requirement: >=3.11",
        f"Source commit: {os.environ.get('GITHUB_SHA', 'local-build')}",
        f"Wheel: {wheel.name}",
        f"Wheel SHA-256: {sha256(wheel)}",
        "Network/API use: none",
        "Sample data: synthetic fixtures only",
        "Windows Task Scheduler: not supported by this kit; manual CLI use only",
        "",
    ]
    files = [
        (customer / "README.md", "README.md"),
        (customer / "PRIVACY_AND_LIMITS.md", "PRIVACY_AND_LIMITS.md"),
        (customer / "ACCEPTANCE_CHECKLIST.md", "ACCEPTANCE_CHECKLIST.md"),
        (customer / "BUYER_INTAKE_TEMPLATE.md", "BUYER_INTAKE_TEMPLATE.md"),
        (customer / "DELIVERY_HANDOFF_TEMPLATE.md", "DELIVERY_HANDOFF_TEMPLATE.md"),
        (customer / "scripts" / "install_windows.ps1", "scripts/install_windows.ps1"),
        (customer / "scripts" / "install_posix.sh", "scripts/install_posix.sh"),
        (customer / "scripts" / "run_csv_schema_guard.sh", "scripts/run_csv_schema_guard.sh"),
        (customer / "scripts" / "smoke_test.py", "scripts/smoke_test.py"),
        (product / "sample_baseline.csv", "samples/sample_baseline.csv"),
        (product / "sample_baseline.schema.json", "samples/sample_baseline.schema.json"),
        (product / "sample_changed.csv", "samples/sample_changed.csv"),
        (product / "sample_drift_report.json", "samples/sample_drift_report.json"),
        (wheel, "wheel/" + wheel.name),
    ]
    output.unlink(missing_ok=True)
    with ZipFile(output, "w", compression=ZIP_DEFLATED, compresslevel=9) as bundle:
        for source, arcname in files:
            _write_archive_entry(bundle, arcname, source.read_bytes())
        _write_archive_entry(
            bundle,
            "BUILD_MANIFEST.txt",
            "\n".join(manifest_rows).encode("utf-8"),
        )
    print(f"Created {output} ({output.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

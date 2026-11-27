#!/usr/bin/env python3
"""Build and package the static screening site using only the Python standard library."""

from pathlib import Path
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
OUTPUT = ROOT / "dist" / "tiktok-shop-screening-static-site.zip"
REQUIRED = ("index.html", "_headers", "robots.txt")


def main() -> int:
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "build_screening_site.py")],
        cwd=ROOT,
        check=True,
    )
    missing = [name for name in REQUIRED if not (SITE / name).is_file()]
    if missing:
        raise FileNotFoundError(f"Static site is missing required files: {', '.join(missing)}")

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(OUTPUT, "w", compression=ZIP_DEFLATED) as archive:
        for name in REQUIRED:
            archive.write(SITE / name, arcname=name)

    print(f"Created: {OUTPUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

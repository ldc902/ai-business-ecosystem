#!/usr/bin/env python3
"""Build and package the static screening site using only the Python standard library."""

import argparse
from pathlib import Path
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
DEFAULT_OUTPUT = ROOT / "dist" / "tiktok-shop-screening-static-site.zip"
REQUIRED = ("index.html", "_headers", "robots.txt")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="ZIP output path (default: dist/tiktok-shop-screening-static-site.zip)",
    )
    args = parser.parse_args()
    output = args.output if args.output.is_absolute() else ROOT / args.output

    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "build_screening_site.py")],
        cwd=ROOT,
        check=True,
    )
    missing = [name for name in REQUIRED if not (SITE / name).is_file()]
    if missing:
        raise FileNotFoundError(f"Static site is missing required files: {', '.join(missing)}")

    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
        for name in REQUIRED:
            archive.write(SITE / name, arcname=name)

    print(f"Created: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

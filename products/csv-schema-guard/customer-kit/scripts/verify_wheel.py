from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def one_manifest_value(lines: list[str], prefix: str) -> str | None:
    values = [line[len(prefix):].strip() for line in lines if line.startswith(prefix)]
    if len(values) != 1 or not values[0]:
        return None
    return values[0]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify a bundled CSV Schema Guard wheel against its build manifest."
    )
    parser.add_argument("manifest", type=Path)
    parser.add_argument("wheel", type=Path)
    args = parser.parse_args()

    try:
        lines = args.manifest.read_text(encoding="utf-8").splitlines()
        wheel = args.wheel
        if not wheel.is_file():
            raise ValueError(f"Wheel file does not exist: {wheel}")

        declared_name = one_manifest_value(lines, "Wheel:")
        if declared_name != wheel.name:
            raise ValueError("Manifest wheel filename does not match the supplied wheel.")

        expected_digest = one_manifest_value(lines, "Wheel SHA-256:")
        if expected_digest is None or re.fullmatch(r"[0-9a-f]{64}", expected_digest) is None:
            raise ValueError("Manifest must contain exactly one valid Wheel SHA-256 value.")

        actual_digest = sha256(wheel)
        if actual_digest != expected_digest:
            raise ValueError("Bundled wheel SHA-256 does not match BUILD_MANIFEST.txt.")

    except (OSError, UnicodeError, ValueError) as exc:
        print(f"Wheel integrity verification failed: {exc}", file=sys.stderr)
        return 2

    print(f"Verified bundled wheel SHA-256: {actual_digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

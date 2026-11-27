#!/usr/bin/env python3
"""Copy the reviewed screening form into the static hosting directory."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "tools" / "seller_screening_form_vi.html"
TARGET = ROOT / "site" / "index.html"


def main() -> int:
    if not SOURCE.is_file():
        raise FileNotFoundError(f"Canonical screening form not found: {SOURCE}")
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_bytes(SOURCE.read_bytes())
    print(f"Prepared static site: {TARGET.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

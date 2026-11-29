from __future__ import annotations

import argparse
import hashlib
import os
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from archive_utils import write_archive_entry


EXCLUDED_DIRECTORY_NAMES = {
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".venv",
    ".git",
    "__pycache__",
    "build",
    "dist",
    "venv",
}
EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".pem", ".key", ".p12", ".pfx"}
EXCLUDED_FILENAMES = {
    ".ds_store",
    "thumbs.db",
    "credentials.json",
    "secrets.json",
    "service-account.json",
    "id_rsa",
    "id_ed25519",
    "id_ecdsa",
    "id_dsa",
}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def source_files(product: Path) -> list[tuple[str, bytes]]:
    """Snapshot a sorted recursive source tree, excluding generated/cache content."""
    files: list[tuple[str, bytes]] = []
    for path in sorted(product.rglob("*")):
        relative = path.relative_to(product)
        if path.is_symlink() or not path.is_file():
            continue
        if any(
            part.lower() in EXCLUDED_DIRECTORY_NAMES
            or part.lower().endswith(".egg-info")
            or part.lower() == ".env"
            or part.lower().startswith(".env.")
            for part in relative.parts
        ):
            continue
        if path.suffix.lower() in EXCLUDED_SUFFIXES or path.name.lower() in EXCLUDED_FILENAMES:
            continue
        files.append((relative.as_posix(), path.read_bytes()))
    return files


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Create a deterministic recursive CSV Schema Guard source archive."
    )
    parser.add_argument("--product-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    product = args.product_dir.resolve()
    output = args.output.resolve()
    if not product.is_dir():
        raise SystemExit(f"Product directory does not exist: {product}")
    if output.is_relative_to(product):
        raise SystemExit("Output archive must be outside the product source directory.")

    files = source_files(product)
    if not files:
        raise SystemExit("No source files were found to include in the archive.")

    rows = [
        "Product: CSV Schema Guard source bundle",
        f"Source commit: {os.environ.get('GITHUB_SHA', 'local-build')}",
        "Files:",
    ]
    for arcname, data in files:
        rows.append(f"{sha256(data)}  {arcname}")
    manifest = ("\n".join(rows) + "\n").encode("utf-8")

    output.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        file_descriptor, temporary_name = tempfile.mkstemp(
            prefix=f".{output.name}.",
            suffix=".tmp",
            dir=output.parent,
        )
        os.close(file_descriptor)
        temporary_path = Path(temporary_name)

        with ZipFile(
            temporary_path,
            "w",
            compression=ZIP_DEFLATED,
            compresslevel=9,
        ) as bundle:
            for arcname, data in files:
                write_archive_entry(bundle, arcname, data)
            write_archive_entry(bundle, "SOURCE_MANIFEST.txt", manifest)

        os.replace(temporary_path, output)
        temporary_path = None
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)

    print(f"Created {output} ({len(files)} source files, {output.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

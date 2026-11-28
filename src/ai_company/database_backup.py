from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from .console_io import configure_utf8_stdio


_BACKUP_FORMAT = "ai-business-ecosystem-sqlite-backup"
_BACKUP_VERSION = 1
_DATABASE_MEMBER = "database.sqlite3"
_MANIFEST_MEMBER = "manifest.json"
_MAX_DATABASE_BYTES = 2 * 1024 * 1024 * 1024
_MAX_MANIFEST_BYTES = 32 * 1024
_SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")


class DatabaseBackupError(ValueError):
    """A backup archive or source database failed validation."""


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _require_sqlite_header(path: Path) -> None:
    try:
        with path.open("rb") as handle:
            header = handle.read(16)
    except OSError:
        raise DatabaseBackupError("The source or snapshot database cannot be read.") from None
    if header != b"SQLite format 3\x00":
        raise DatabaseBackupError("The file is not a valid SQLite database.")


def _integrity_check(path: Path) -> None:
    try:
        uri = path.as_uri() + "?mode=ro"
        connection = sqlite3.connect(uri, uri=True, timeout=30.0)
        try:
            rows = connection.execute("PRAGMA integrity_check").fetchall()
        finally:
            connection.close()
    except sqlite3.Error:
        raise DatabaseBackupError("SQLite integrity verification could not be completed.") from None
    if rows != [("ok",)]:
        raise DatabaseBackupError("SQLite integrity verification failed.")


def _validate_source(source: Path) -> Path:
    if source.is_symlink():
        raise DatabaseBackupError("Symbolic-link database sources are not supported.")
    try:
        resolved = source.resolve(strict=True)
    except OSError:
        raise DatabaseBackupError("The source database does not exist or cannot be accessed.") from None
    if not resolved.is_file():
        raise DatabaseBackupError("The source database must be a regular file.")
    try:
        size = resolved.stat().st_size
    except OSError:
        raise DatabaseBackupError("The source database cannot be inspected.") from None
    if size <= 0 or size > _MAX_DATABASE_BYTES:
        raise DatabaseBackupError("The source database size is outside the supported range.")
    _require_sqlite_header(resolved)
    return resolved


def create_backup(
    source_path: str | Path,
    output_path: str | Path,
    *,
    overwrite: bool = False,
) -> dict[str, Any]:
    """Create one consistent SQLite online-backup snapshot in a verified ZIP archive."""
    if not isinstance(overwrite, bool):
        raise TypeError("overwrite must be a boolean.")
    source_arg = Path(source_path).expanduser()
    output_arg = Path(output_path).expanduser()
    if output_arg.is_symlink():
        raise DatabaseBackupError("Symbolic-link backup destinations are not supported.")

    source = _validate_source(source_arg)
    try:
        output_arg.parent.mkdir(parents=True, exist_ok=True)
        output = output_arg.resolve(strict=False)
    except OSError:
        raise DatabaseBackupError("The backup destination directory cannot be created.") from None
    if source == output:
        raise DatabaseBackupError("The backup archive destination must differ from the source database.")
    if output.exists() and not overwrite:
        raise DatabaseBackupError("The backup destination already exists; use --force to replace it.")
    if output.exists() and not output.is_file():
        raise DatabaseBackupError("The backup destination must be a regular file.")

    with tempfile.TemporaryDirectory(
        prefix=".ai-ecosystem-backup-",
        dir=str(output.parent),
    ) as temporary_directory:
        temporary = Path(temporary_directory)
        snapshot_path = temporary / _DATABASE_MEMBER
        archive_path = temporary / "backup.tmp"

        try:
            source_uri = source.as_uri() + "?mode=ro"
            source_connection = sqlite3.connect(source_uri, uri=True, timeout=30.0)
            destination_connection = sqlite3.connect(snapshot_path, timeout=30.0)
            try:
                source_connection.backup(
                    destination_connection,
                    pages=128,
                    sleep=0.05,
                )
                destination_connection.execute("PRAGMA journal_mode=DELETE")
                integrity_rows = destination_connection.execute(
                    "PRAGMA integrity_check"
                ).fetchall()
            finally:
                destination_connection.close()
                source_connection.close()
        except sqlite3.Error:
            raise DatabaseBackupError(
                "The source database could not be snapshotted safely."
            ) from None

        if integrity_rows != [("ok",)]:
            raise DatabaseBackupError("The generated SQLite snapshot failed integrity_check.")
        _require_sqlite_header(snapshot_path)

        database_size = snapshot_path.stat().st_size
        if database_size <= 0 or database_size > _MAX_DATABASE_BYTES:
            raise DatabaseBackupError("The generated database snapshot exceeds the supported size.")

        manifest = {
            "format": _BACKUP_FORMAT,
            "format_version": _BACKUP_VERSION,
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "database_member": _DATABASE_MEMBER,
            "database_size_bytes": database_size,
            "database_sha256": _sha256_file(snapshot_path),
            "sqlite_integrity_check": "ok",
        }

        try:
            with zipfile.ZipFile(
                archive_path,
                mode="w",
                compression=zipfile.ZIP_DEFLATED,
                compresslevel=6,
            ) as archive:
                archive.write(snapshot_path, arcname=_DATABASE_MEMBER)
                archive.writestr(
                    _MANIFEST_MEMBER,
                    json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
                )
            with zipfile.ZipFile(archive_path, mode="r") as archive:
                if archive.testzip() is not None:
                    raise DatabaseBackupError("The generated backup archive failed ZIP verification.")

            if overwrite:
                os.replace(archive_path, output)
            else:
                # A hard link provides an atomic no-overwrite commit on the same filesystem.
                try:
                    os.link(archive_path, output)
                except FileExistsError:
                    raise DatabaseBackupError(
                        "The backup destination already exists; use --force to replace it."
                    ) from None
        except (OSError, zipfile.BadZipFile):
            raise DatabaseBackupError("The backup archive could not be written or verified.") from None

    return {
        "status": "created",
        "archive": str(output),
        "created_at": manifest["created_at"],
        "database_size_bytes": manifest["database_size_bytes"],
        "database_sha256": manifest["database_sha256"],
        "sqlite_integrity_check": manifest["sqlite_integrity_check"],
    }


def _validate_manifest(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise DatabaseBackupError("The backup manifest is invalid.")
    if value.get("format") != _BACKUP_FORMAT or value.get("format_version") != _BACKUP_VERSION:
        raise DatabaseBackupError("The backup format or version is not supported.")
    if value.get("database_member") != _DATABASE_MEMBER:
        raise DatabaseBackupError("The backup manifest references an unexpected database member.")
    size = value.get("database_size_bytes")
    if isinstance(size, bool) or not isinstance(size, int) or not 1 <= size <= _MAX_DATABASE_BYTES:
        raise DatabaseBackupError("The backup manifest contains an invalid database size.")
    digest = value.get("database_sha256")
    if not isinstance(digest, str) or not _SHA256_PATTERN.fullmatch(digest):
        raise DatabaseBackupError("The backup manifest contains an invalid SHA-256 digest.")
    if value.get("sqlite_integrity_check") != "ok":
        raise DatabaseBackupError("The backup manifest does not record a successful integrity check.")
    timestamp = value.get("created_at")
    if not isinstance(timestamp, str):
        raise DatabaseBackupError("The backup manifest timestamp is invalid.")
    try:
        parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except ValueError:
        raise DatabaseBackupError("The backup manifest timestamp is invalid.") from None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise DatabaseBackupError("The backup manifest timestamp must include a timezone.")
    return value


def _extract_verified_snapshot(
    archive_path: str | Path,
    snapshot_path: Path,
) -> tuple[Path, dict[str, Any]]:
    """Validate one opened archive and materialize its SQLite member to a new temp path."""
    path_arg = Path(archive_path).expanduser()
    if path_arg.is_symlink():
        raise DatabaseBackupError("Symbolic-link backup archives are not supported.")
    try:
        path = path_arg.resolve(strict=True)
        archive_size = path.stat().st_size
    except OSError:
        raise DatabaseBackupError("The backup archive does not exist or cannot be accessed.") from None
    if not path.is_file():
        raise DatabaseBackupError("The backup archive must be a regular file.")
    if archive_size <= 0 or archive_size > _MAX_DATABASE_BYTES + 64 * 1024 * 1024:
        raise DatabaseBackupError("The backup archive size is outside the supported range.")
    if snapshot_path.exists() or snapshot_path.is_symlink():
        raise DatabaseBackupError("The temporary restore destination must not already exist.")

    try:
        with zipfile.ZipFile(path, mode="r") as archive:
            entries = archive.infolist()
            names = [entry.filename for entry in entries]
            if len(entries) != 2 or set(names) != {_DATABASE_MEMBER, _MANIFEST_MEMBER}:
                raise DatabaseBackupError("The backup archive must contain exactly the database and manifest.")
            by_name = {entry.filename: entry for entry in entries}
            if (
                by_name[_DATABASE_MEMBER].file_size <= 0
                or by_name[_DATABASE_MEMBER].file_size > _MAX_DATABASE_BYTES
                or by_name[_MANIFEST_MEMBER].file_size > _MAX_MANIFEST_BYTES
            ):
                raise DatabaseBackupError("The backup archive contains an unsupported member size.")
            if archive.testzip() is not None:
                raise DatabaseBackupError("The backup archive failed ZIP CRC verification.")
            manifest_bytes = archive.read(_MANIFEST_MEMBER)
            manifest = _validate_manifest(json.loads(manifest_bytes.decode("utf-8")))

            digest = hashlib.sha256()
            copied = 0
            with archive.open(_DATABASE_MEMBER, mode="r") as source, snapshot_path.open("xb") as target:
                while True:
                    chunk = source.read(1024 * 1024)
                    if not chunk:
                        break
                    copied += len(chunk)
                    if copied > _MAX_DATABASE_BYTES:
                        raise DatabaseBackupError("The backup database exceeds the supported size.")
                    digest.update(chunk)
                    target.write(chunk)

            if copied != manifest["database_size_bytes"]:
                raise DatabaseBackupError("The backup database size does not match its manifest.")
            if digest.hexdigest() != manifest["database_sha256"]:
                raise DatabaseBackupError("The backup database SHA-256 does not match its manifest.")
            _require_sqlite_header(snapshot_path)
            _integrity_check(snapshot_path)
    except DatabaseBackupError:
        raise
    except (OSError, zipfile.BadZipFile, UnicodeDecodeError, json.JSONDecodeError, RuntimeError):
        raise DatabaseBackupError("The backup archive is malformed or cannot be read.") from None

    return path, manifest


def verify_backup(archive_path: str | Path) -> dict[str, Any]:
    """Verify archive structure, database digest, and SQLite integrity without restoring it."""
    with tempfile.TemporaryDirectory(prefix="ai-ecosystem-backup-verify-") as temp_dir:
        snapshot_path = Path(temp_dir) / _DATABASE_MEMBER
        path, manifest = _extract_verified_snapshot(archive_path, snapshot_path)

    return {
        "status": "verified",
        "archive": str(path),
        "created_at": manifest["created_at"],
        "database_size_bytes": manifest["database_size_bytes"],
        "database_sha256": manifest["database_sha256"],
        "sqlite_integrity_check": "ok",
    }


def restore_backup(
    archive_path: str | Path,
    output_path: str | Path,
) -> dict[str, Any]:
    """Restore a verified snapshot to a new database path without overwriting existing files."""
    archive_arg = Path(archive_path).expanduser()
    output_arg = Path(output_path).expanduser()
    if output_arg.is_symlink():
        raise DatabaseBackupError("Symbolic-link restore destinations are not supported.")

    try:
        output_arg.parent.mkdir(parents=True, exist_ok=True)
        output = output_arg.resolve(strict=False)
    except OSError:
        raise DatabaseBackupError("The restore destination directory cannot be created.") from None

    try:
        archive = archive_arg.resolve(strict=True)
    except OSError:
        raise DatabaseBackupError("The backup archive does not exist or cannot be accessed.") from None
    if output == archive:
        raise DatabaseBackupError("The restore destination must differ from the backup archive.")
    if output.exists():
        raise DatabaseBackupError("The restore destination already exists; choose a new path.")

    # Stage on the destination filesystem so the final no-overwrite hard-link commit is atomic.
    with tempfile.TemporaryDirectory(
        prefix=".ai-ecosystem-restore-",
        dir=str(output.parent),
    ) as temporary_directory:
        snapshot_path = Path(temporary_directory) / _DATABASE_MEMBER
        verified_archive, manifest = _extract_verified_snapshot(archive_arg, snapshot_path)
        try:
            os.link(snapshot_path, output)
        except FileExistsError:
            raise DatabaseBackupError("The restore destination already exists; choose a new path.") from None
        except OSError:
            raise DatabaseBackupError("The restored database could not be committed to the destination.") from None

    return {
        "status": "restored_to_new_path",
        "archive": str(verified_archive),
        "database": str(output),
        "created_at": manifest["created_at"],
        "database_size_bytes": manifest["database_size_bytes"],
        "database_sha256": manifest["database_sha256"],
        "sqlite_integrity_check": "ok",
        "live_database_overwritten": False,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Create, verify, and safely restore local SQLite snapshots for the AI Business Ecosystem."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    create_parser = subparsers.add_parser(
        "create",
        help="Create a consistent, integrity-checked SQLite backup archive.",
    )
    create_parser.add_argument(
        "--source",
        default=os.getenv("DATABASE_PATH", "./data/ai_company.sqlite3"),
        help="SQLite database path (defaults to DATABASE_PATH).",
    )
    create_parser.add_argument("--output", required=True, help="Destination ZIP archive path.")
    create_parser.add_argument(
        "--force",
        action="store_true",
        help="Replace an existing backup archive (never changes the source database).",
    )

    verify_parser = subparsers.add_parser(
        "verify",
        help="Verify archive contents, SHA-256 digest, and SQLite integrity.",
    )
    verify_parser.add_argument("archive", help="Backup ZIP archive path.")

    restore_parser = subparsers.add_parser(
        "restore",
        help="Restore a verified backup to a new database path without overwriting files.",
    )
    restore_parser.add_argument("--archive", required=True, help="Verified backup ZIP archive path.")
    restore_parser.add_argument("--output", required=True, help="New database path; must not already exist.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    configure_utf8_stdio()
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "create":
            result = create_backup(args.source, args.output, overwrite=args.force)
        elif args.command == "verify":
            result = verify_backup(args.archive)
        elif args.command == "restore":
            result = restore_backup(args.archive, args.output)
        else:  # pragma: no cover - argparse rejects unknown commands
            parser.error("Unsupported command.")
            return 2
    except DatabaseBackupError as exc:
        print(json.dumps({"status": "error", "message": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":  # pragma: no cover - exercised through the installed entry point
    raise SystemExit(main())

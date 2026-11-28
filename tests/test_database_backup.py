import hashlib
import json
import sqlite3
import zipfile

import pytest

from ai_company.database_backup import (
    DatabaseBackupError,
    create_backup,
    main,
    restore_backup,
    verify_backup,
)


def _create_source_database(path, *, value="initial"):
    connection = sqlite3.connect(path)
    try:
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA wal_autocheckpoint=0")
        connection.execute("CREATE TABLE IF NOT EXISTS sample (id INTEGER PRIMARY KEY, value TEXT NOT NULL)")
        connection.execute("INSERT INTO sample(value) VALUES (?)", (value,))
        connection.commit()
        return connection
    except Exception:
        connection.close()
        raise


def test_create_and_verify_backup_captures_committed_wal_data(tmp_path):
    source = tmp_path / "application.sqlite3"
    archive = tmp_path / "portable-backup.zip"
    connection = _create_source_database(source)
    original_digest = hashlib.sha256(source.read_bytes()).hexdigest()

    try:
        assert (tmp_path / "application.sqlite3-wal").exists()
        created = create_backup(source, archive)
        assert created["status"] == "created"
        assert created["sqlite_integrity_check"] == "ok"

        verified = verify_backup(archive)
        assert verified["status"] == "verified"
        assert verified["database_sha256"] == created["database_sha256"]

        with zipfile.ZipFile(archive) as backup:
            extracted = tmp_path / "extracted.sqlite3"
            extracted.write_bytes(backup.read("database.sqlite3"))

        snapshot = sqlite3.connect(extracted)
        try:
            rows = snapshot.execute("SELECT value FROM sample ORDER BY id").fetchall()
        finally:
            snapshot.close()
        assert rows == [("initial",)]
        assert hashlib.sha256(source.read_bytes()).hexdigest() == original_digest
    finally:
        connection.close()


def test_backup_refuses_to_replace_existing_archive_without_force(tmp_path):
    source = tmp_path / "application.sqlite3"
    archive = tmp_path / "backup.zip"
    connection = _create_source_database(source)
    try:
        create_backup(source, archive)
        old_archive_digest = hashlib.sha256(archive.read_bytes()).hexdigest()

        with pytest.raises(DatabaseBackupError, match="already exists"):
            create_backup(source, archive)

        assert hashlib.sha256(archive.read_bytes()).hexdigest() == old_archive_digest
    finally:
        connection.close()


def test_force_replaces_only_the_backup_archive(tmp_path):
    source = tmp_path / "application.sqlite3"
    archive = tmp_path / "backup.zip"
    connection = _create_source_database(source)
    try:
        create_backup(source, archive)
        connection.execute("INSERT INTO sample(value) VALUES ('second')")
        connection.commit()
        replacement = create_backup(source, archive, overwrite=True)
        assert replacement["status"] == "created"
        assert verify_backup(archive)["database_sha256"] == replacement["database_sha256"]
    finally:
        connection.close()


def test_verification_detects_database_digest_mismatch(tmp_path):
    source = tmp_path / "application.sqlite3"
    archive = tmp_path / "backup.zip"
    corrupted = tmp_path / "corrupted.zip"
    connection = _create_source_database(source)
    try:
        create_backup(source, archive)
        with zipfile.ZipFile(archive, "r") as original:
            database_bytes = bytearray(original.read("database.sqlite3"))
            manifest_bytes = original.read("manifest.json")
        database_bytes[-1] ^= 0x01
        with zipfile.ZipFile(corrupted, "w", compression=zipfile.ZIP_DEFLATED) as damaged:
            damaged.writestr("database.sqlite3", database_bytes)
            damaged.writestr("manifest.json", manifest_bytes)

        with pytest.raises(DatabaseBackupError, match="SHA-256"):
            verify_backup(corrupted)
    finally:
        connection.close()


def test_verify_rejects_an_archive_with_unexpected_members(tmp_path):
    archive = tmp_path / "unexpected.zip"
    with zipfile.ZipFile(archive, "w") as created:
        created.writestr("database.sqlite3", b"not a database")
        created.writestr("manifest.json", json.dumps({"format": "wrong"}))
        created.writestr("extra.txt", "not allowed")

    with pytest.raises(DatabaseBackupError, match="exactly"):
        verify_backup(archive)


def test_backup_rejects_missing_and_non_sqlite_sources(tmp_path):
    with pytest.raises(DatabaseBackupError, match="does not exist"):
        create_backup(tmp_path / "missing.sqlite3", tmp_path / "backup.zip")

    invalid = tmp_path / "not-sqlite.db"
    invalid.write_text("not a sqlite database", encoding="utf-8")
    with pytest.raises(DatabaseBackupError, match="not a valid SQLite"):
        create_backup(invalid, tmp_path / "invalid-backup.zip")


def test_backup_destination_must_differ_from_source(tmp_path):
    source = tmp_path / "application.sqlite3"
    connection = _create_source_database(source)
    try:
        with pytest.raises(DatabaseBackupError, match="must differ"):
            create_backup(source, source)
    finally:
        connection.close()


def test_cli_creates_and_verifies_an_archive(tmp_path, capsys):
    source = tmp_path / "application.sqlite3"
    archive = tmp_path / "portable-backup.zip"
    connection = _create_source_database(source)
    try:
        assert main(["create", "--source", str(source), "--output", str(archive)]) == 0
        created = json.loads(capsys.readouterr().out)
        assert created["status"] == "created"

        assert main(["verify", str(archive)]) == 0
        verified = json.loads(capsys.readouterr().out)
        assert verified["status"] == "verified"
    finally:
        connection.close()


def test_restore_writes_verified_database_to_a_new_path(tmp_path):
    source = tmp_path / "application.sqlite3"
    archive = tmp_path / "backup.zip"
    restored = tmp_path / "recovery" / "restored.sqlite3"
    connection = _create_source_database(source)
    try:
        create_backup(source, archive)
        result = restore_backup(archive, restored)

        assert result["status"] == "restored_to_new_path"
        assert result["live_database_overwritten"] is False
        assert result["sqlite_integrity_check"] == "ok"
        assert verify_backup(archive)["database_sha256"] == result["database_sha256"]

        recovered = sqlite3.connect(restored)
        try:
            assert recovered.execute(
                "SELECT value FROM sample ORDER BY id"
            ).fetchall() == [("initial",)]
            assert recovered.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        finally:
            recovered.close()
    finally:
        connection.close()


def test_restore_refuses_to_overwrite_an_existing_database(tmp_path):
    source = tmp_path / "application.sqlite3"
    archive = tmp_path / "backup.zip"
    restored = tmp_path / "existing.sqlite3"
    connection = _create_source_database(source)
    restored.write_bytes(b"keep this file unchanged")
    try:
        create_backup(source, archive)
        with pytest.raises(DatabaseBackupError, match="already exists"):
            restore_backup(archive, restored)
        assert restored.read_bytes() == b"keep this file unchanged"
    finally:
        connection.close()


def test_restore_refuses_destination_that_is_the_archive(tmp_path):
    source = tmp_path / "application.sqlite3"
    archive = tmp_path / "backup.zip"
    connection = _create_source_database(source)
    try:
        create_backup(source, archive)
        with pytest.raises(DatabaseBackupError, match="differ from"):
            restore_backup(archive, archive)
    finally:
        connection.close()


def test_restore_rejects_corrupt_archive_without_creating_destination(tmp_path):
    source = tmp_path / "application.sqlite3"
    archive = tmp_path / "backup.zip"
    corrupt = tmp_path / "corrupt.zip"
    restored = tmp_path / "restored.sqlite3"
    connection = _create_source_database(source)
    try:
        create_backup(source, archive)
        with zipfile.ZipFile(archive, "r") as original:
            database_bytes = bytearray(original.read("database.sqlite3"))
            manifest_bytes = original.read("manifest.json")
        database_bytes[-1] ^= 0x01
        with zipfile.ZipFile(corrupt, "w", compression=zipfile.ZIP_DEFLATED) as damaged:
            damaged.writestr("database.sqlite3", database_bytes)
            damaged.writestr("manifest.json", manifest_bytes)

        with pytest.raises(DatabaseBackupError, match="SHA-256"):
            restore_backup(corrupt, restored)
        assert not restored.exists()
    finally:
        connection.close()


def test_cli_restores_only_to_an_explicit_new_database_path(tmp_path, capsys):
    source = tmp_path / "application.sqlite3"
    archive = tmp_path / "backup.zip"
    restored = tmp_path / "restored.sqlite3"
    connection = _create_source_database(source)
    try:
        create_backup(source, archive)
        assert main([
            "restore",
            "--archive", str(archive),
            "--output", str(restored),
        ]) == 0
        result = json.loads(capsys.readouterr().out)
        assert result["status"] == "restored_to_new_path"
        assert result["database"] == str(restored)
        assert result["live_database_overwritten"] is False
    finally:
        connection.close()

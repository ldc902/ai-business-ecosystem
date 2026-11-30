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
from datetime import datetime, timezone
from pathlib import Path

from ai_company.portfolio_registry import PortfolioRegistry
from ai_company.work_queue import LeaseOwnershipError, WorkQueue


def test_application_database_backup_restores_portfolio_queue_and_audit_state(tmp_path):
    database = tmp_path / "application.sqlite3"
    archive = tmp_path / "application-backup.zip"
    restored = tmp_path / "recovery" / "application-restored.sqlite3"
    registry = PortfolioRegistry(str(database))
    queue = WorkQueue(str(database))
    # Keep a WAL connection open across the backup so committed app-store rows are
    # snapshotted from the WAL, not merely from a fully checkpointed main DB file.
    wal_keeper = sqlite3.connect(database)
    wal_keeper.execute("PRAGMA journal_mode=WAL")
    wal_keeper.execute("PRAGMA wal_autocheckpoint=0")

    product = registry.register_product(
        product_id="recovery_product",
        name="Recovery Test Product",
        description="Synthetic product used to verify application database recovery.",
        repository_url="https://github.com/example/recovery-product",
        branch="main",
        lifecycle_status="development",
        base_sha="a" * 40,
        head_sha="b" * 40,
        actor="test_operator",
    )
    work = registry.create_work_item(
        product_id=product["product_id"],
        objective="Verify durable portfolio state survives a complete database restore.",
        acceptance_criteria=["Product, work item, audit records and queue lease are restored."],
        path_allowlist=["docs/recovery-test.md"],
        idempotency_key="recovery:portfolio-work-item",
        actor="test_operator",
    )
    work = registry.transition_work_item(
        work["work_item_id"],
        new_status="queued",
        actor="test_operator",
        reason="Queue the synthetic recovery validation task.",
    )
    queued = queue.enqueue(
        "portfolio_preflight",
        {"work_item_id": work["work_item_id"], "source_head_sha": "b" * 40},
        idempotency_key="recovery:queue-item",
        max_attempts=3,
        available_at=datetime(2026, 11, 28, tzinfo=timezone.utc),
    )
    claimed = queue.claim_next(
        "worker-before-backup",
        lease_seconds=30,
        now=datetime(2026, 11, 28, tzinfo=timezone.utc),
    )
    assert claimed is not None and claimed.id == queued.id

    # Record schema objects before backup, including the indexes owned by both stores.
    def schema_objects(path):
        connection = sqlite3.connect(path)
        try:
            return connection.execute(
                "SELECT type, name, tbl_name, sql FROM sqlite_master "
                "WHERE name NOT LIKE 'sqlite_%' ORDER BY type, name"
            ).fetchall()
        finally:
            connection.close()

    schema_before = schema_objects(database)
    assert Path(str(database) + "-wal").exists()
    created = create_backup(database, archive)
    assert created["sqlite_integrity_check"] == "ok"
    assert verify_backup(archive)["database_sha256"] == created["database_sha256"]
    restored_result = restore_backup(archive, restored)
    assert restored_result["status"] == "restored_to_new_path"
    assert restored_result["live_database_overwritten"] is False

    # Re-running both store initializers must not change schema or erase records.
    restored_registry = PortfolioRegistry(str(restored))
    restored_queue = WorkQueue(str(restored))
    PortfolioRegistry(str(restored))
    WorkQueue(str(restored))
    assert schema_objects(restored) == schema_before

    assert restored_registry.get_product(product["product_id"]) == product
    restored_work = restored_registry.get_work_item(work["work_item_id"])
    assert restored_work is not None
    assert restored_work["status"] == "queued"
    events = restored_registry.list_events(
        entity_type="work_item",
        entity_id=work["work_item_id"],
    )
    chronological = list(reversed(events))
    assert [event["event_type"] for event in chronological] == ["created", "status_changed"]
    assert chronological[1]["details"] == {
        "from": "backlog",
        "to": "queued",
        "reason": "Queue the synthetic recovery validation task.",
    }
    assert len({event["event_id"] for event in events}) == len(events)

    restored_claim = restored_queue.get(queued.id)
    assert restored_claim is not None
    assert restored_claim.status == "running"
    assert restored_claim.lease_owner == "worker-before-backup"
    assert restored_claim.lease_expires_at == claimed.lease_expires_at

    recovered = restored_queue.claim_next(
        "worker-after-restore",
        lease_seconds=30,
        now=datetime(2026, 11, 28, 0, 0, 31, tzinfo=timezone.utc),
    )
    assert recovered is not None
    assert recovered.id == queued.id
    assert recovered.attempts == 2
    assert recovered.lease_owner == "worker-after-restore"

    with pytest.raises(LeaseOwnershipError):
        restored_queue.complete(
            queued.id,
            "worker-before-backup",
            {"status": "stale"},
            now=datetime(2026, 11, 28, 0, 0, 32, tzinfo=timezone.utc),
        )

    wal_keeper.close()

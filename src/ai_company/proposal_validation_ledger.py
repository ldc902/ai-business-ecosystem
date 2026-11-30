from __future__ import annotations

import json
import re
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timezone
from typing import Any


_PROPOSAL_ID = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)
_GIT_SHA = re.compile(r"^[a-f0-9]{40}$")
_SHA256 = re.compile(r"^[a-f0-9]{64}$")
_IMAGE_REF = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/:+-]*@sha256:([a-f0-9]{64})$")
_VALIDATOR_VERSION = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$")
_RUN_STATUS = {"succeeded", "failed", "blocked", "cleanup_failed"}
_EVENT_TYPES = {
    "attempt_started",
    "attempt_blocked",
    "snapshot_materialized",
    "validator_completed",
    "validation_failed",
    "snapshot_cleanup_verified",
    "snapshot_cleanup_failed",
    "attempt_finished",
}
_MAX_EVENT_BYTES = 32_768


class ProposalValidationLedgerError(RuntimeError):
    """The append-only validation journal could not safely record or read evidence."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _canonical_json(value: Any) -> str:
    try:
        return json.dumps(
            value,
            ensure_ascii=True,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
    except (TypeError, ValueError):
        raise ProposalValidationLedgerError(
            "Validation event payload is not canonical JSON."
        ) from None


class ProposalValidationLedger:
    """Append-only durable journal for proposal validation attempts and their evidence.

    Run identity rows and event rows are immutable. State is derived from the ordered event
    stream; no update/delete API exists. Step output is represented by digests and bounded
    metadata, never by raw validator output or workspace paths.
    """

    def __init__(self, database_path: str) -> None:
        if not isinstance(database_path, str) or not database_path.strip():
            raise ValueError("database_path must be a non-empty string.")
        from .config import ensure_database_directory

        self.database_path = database_path
        ensure_database_directory(database_path)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self.database_path,
            timeout=15.0,
            isolation_level=None,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=15000")
        return connection

    def _initialize(self) -> None:
        try:
            with closing(self._connect()) as connection:
                connection.execute("PRAGMA journal_mode=WAL")
                connection.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS proposal_validation_runs (
                        run_id TEXT PRIMARY KEY,
                        proposal_id TEXT NOT NULL,
                        artifact_sha256 TEXT NOT NULL CHECK (length(artifact_sha256)=64),
                        source_sha TEXT NOT NULL CHECK (length(source_sha)=40),
                        manifest_sha256 TEXT NOT NULL CHECK (length(manifest_sha256)=64),
                        image_ref TEXT NOT NULL,
                        image_digest TEXT NOT NULL CHECK (length(image_digest)=64),
                        validator_version TEXT NOT NULL,
                        validator_profile_sha256 TEXT NOT NULL
                            CHECK (length(validator_profile_sha256)=64),
                        started_at TEXT NOT NULL
                    );

                    CREATE INDEX IF NOT EXISTS proposal_validation_runs_proposal_idx
                        ON proposal_validation_runs(proposal_id, started_at DESC, run_id);

                    CREATE TABLE IF NOT EXISTS proposal_validation_events (
                        event_id TEXT PRIMARY KEY,
                        run_id TEXT NOT NULL REFERENCES proposal_validation_runs(run_id),
                        sequence INTEGER NOT NULL CHECK (sequence > 0),
                        event_type TEXT NOT NULL CHECK (
                            event_type IN (
                                'attempt_started',
                                'attempt_blocked',
                                'snapshot_materialized',
                                'validator_completed',
                                'validation_failed',
                                'snapshot_cleanup_verified',
                                'snapshot_cleanup_failed',
                                'attempt_finished'
                            )
                        ),
                        occurred_at TEXT NOT NULL,
                        payload_json TEXT NOT NULL,
                        UNIQUE(run_id, sequence)
                    );

                    CREATE INDEX IF NOT EXISTS proposal_validation_events_run_idx
                        ON proposal_validation_events(run_id, sequence);

                    CREATE TRIGGER IF NOT EXISTS proposal_validation_runs_no_update
                    BEFORE UPDATE ON proposal_validation_runs
                    BEGIN
                        SELECT RAISE(ABORT, 'validation run identities are immutable');
                    END;

                    CREATE TRIGGER IF NOT EXISTS proposal_validation_runs_no_delete
                    BEFORE DELETE ON proposal_validation_runs
                    BEGIN
                        SELECT RAISE(ABORT, 'validation run identities are immutable');
                    END;

                    CREATE TRIGGER IF NOT EXISTS proposal_validation_events_no_update
                    BEFORE UPDATE ON proposal_validation_events
                    BEGIN
                        SELECT RAISE(ABORT, 'validation events are append-only');
                    END;

                    CREATE TRIGGER IF NOT EXISTS proposal_validation_events_no_delete
                    BEFORE DELETE ON proposal_validation_events
                    BEGIN
                        SELECT RAISE(ABORT, 'validation events are append-only');
                    END;
                    """
                )
        except sqlite3.Error:
            raise ProposalValidationLedgerError(
                "Validation journal initialization failed."
            ) from None

    @staticmethod
    def _validate_identity(
        *,
        proposal_id: str,
        artifact_sha256: str,
        source_sha: str,
        manifest_sha256: str,
        image_ref: str,
        validator_version: str,
        validator_profile_sha256: str,
    ) -> str:
        if not isinstance(proposal_id, str) or not _PROPOSAL_ID.fullmatch(proposal_id):
            raise ProposalValidationLedgerError("proposal_id is invalid for validation journaling.")
        if not isinstance(artifact_sha256, str) or not _SHA256.fullmatch(artifact_sha256):
            raise ProposalValidationLedgerError(
                "artifact_sha256 is invalid for validation journaling."
            )
        if not isinstance(source_sha, str) or not _GIT_SHA.fullmatch(source_sha):
            raise ProposalValidationLedgerError("source_sha is invalid for validation journaling.")
        if not isinstance(manifest_sha256, str) or not _SHA256.fullmatch(manifest_sha256):
            raise ProposalValidationLedgerError(
                "manifest_sha256 is invalid for validation journaling."
            )
        match = _IMAGE_REF.fullmatch(image_ref) if isinstance(image_ref, str) else None
        if match is None:
            raise ProposalValidationLedgerError(
                "validator image must be pinned to a sha256 digest."
            )
        if (
            not isinstance(validator_version, str)
            or not _VALIDATOR_VERSION.fullmatch(validator_version)
        ):
            raise ProposalValidationLedgerError(
                "validator_version is invalid for validation journaling."
            )
        if (
            not isinstance(validator_profile_sha256, str)
            or not _SHA256.fullmatch(validator_profile_sha256)
        ):
            raise ProposalValidationLedgerError("validator profile digest is invalid.")
        return match.group(1)

    def start_attempt(
        self,
        *,
        proposal_id: str,
        artifact_sha256: str,
        source_sha: str,
        manifest_sha256: str,
        image_ref: str,
        validator_version: str,
        validator_profile_sha256: str,
    ) -> str:
        image_digest = self._validate_identity(
            proposal_id=proposal_id,
            artifact_sha256=artifact_sha256,
            source_sha=source_sha,
            manifest_sha256=manifest_sha256,
            image_ref=image_ref,
            validator_version=validator_version,
            validator_profile_sha256=validator_profile_sha256,
        )
        run_id = str(uuid.uuid4())
        started_at = _utc_now()
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """INSERT INTO proposal_validation_runs (
                    run_id, proposal_id, artifact_sha256, source_sha, manifest_sha256,
                    image_ref, image_digest, validator_version, validator_profile_sha256,
                    started_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    run_id,
                    proposal_id,
                    artifact_sha256,
                    source_sha,
                    manifest_sha256,
                    image_ref,
                    image_digest,
                    validator_version,
                    validator_profile_sha256,
                    started_at,
                ),
            )
            connection.execute(
                """INSERT INTO proposal_validation_events (
                    event_id, run_id, sequence, event_type, occurred_at, payload_json
                ) VALUES (?, ?, 1, 'attempt_started', ?, ?)""",
                (str(uuid.uuid4()), run_id, started_at, "{}"),
            )
            connection.commit()
        except sqlite3.Error:
            connection.rollback()
            raise ProposalValidationLedgerError(
                "Validation attempt could not be journaled."
            ) from None
        finally:
            connection.close()
        return run_id

    def append_event(
        self,
        run_id: str,
        event_type: str,
        payload: dict[str, Any] | None = None,
    ) -> None:
        if not isinstance(run_id, str) or not _PROPOSAL_ID.fullmatch(run_id):
            raise ProposalValidationLedgerError("run_id is invalid.")
        if event_type not in _EVENT_TYPES or event_type == "attempt_started":
            raise ProposalValidationLedgerError("Validation event type is not appendable.")
        if payload is None:
            payload = {}
        if not isinstance(payload, dict):
            raise ProposalValidationLedgerError("Validation event payload must be an object.")
        if event_type == "attempt_finished":
            if set(payload) != {"status", "failure_code"}:
                raise ProposalValidationLedgerError("Final validation event payload is invalid.")
            if payload["status"] not in _RUN_STATUS:
                raise ProposalValidationLedgerError("Final validation event status is invalid.")
            failure_code = payload["failure_code"]
            if failure_code is not None and (
                not isinstance(failure_code, str)
                or not re.fullmatch(r"[a-z0-9_:-]{1,96}", failure_code)
            ):
                raise ProposalValidationLedgerError(
                    "Final validation event failure code is invalid."
                )
        payload_json = _canonical_json(payload)
        if len(payload_json.encode("utf-8")) > _MAX_EVENT_BYTES:
            raise ProposalValidationLedgerError("Validation event payload exceeds its size limit.")
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            exists = connection.execute(
                "SELECT 1 FROM proposal_validation_runs WHERE run_id=?",
                (run_id,),
            ).fetchone()
            if exists is None:
                raise ProposalValidationLedgerError("Validation run was not found.")
            last_event = connection.execute(
                """SELECT sequence, event_type FROM proposal_validation_events
                   WHERE run_id=? ORDER BY sequence DESC LIMIT 1""",
                (run_id,),
            ).fetchone()
            if last_event is not None and last_event["event_type"] == "attempt_finished":
                raise ProposalValidationLedgerError("Validation run is already finalized.")
            next_sequence = 1 if last_event is None else int(last_event["sequence"]) + 1
            connection.execute(
                """INSERT INTO proposal_validation_events (
                    event_id, run_id, sequence, event_type, occurred_at, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    str(uuid.uuid4()),
                    run_id,
                    next_sequence,
                    event_type,
                    _utc_now(),
                    payload_json,
                ),
            )
            connection.commit()
        except ProposalValidationLedgerError:
            connection.rollback()
            raise
        except sqlite3.Error:
            connection.rollback()
            raise ProposalValidationLedgerError(
                "Validation event could not be journaled."
            ) from None
        finally:
            connection.close()

    def finish(self, run_id: str, status: str, failure_code: str | None = None) -> None:
        if status not in _RUN_STATUS:
            raise ProposalValidationLedgerError("Validation run status is invalid.")
        if failure_code is not None and (
            not isinstance(failure_code, str)
            or not re.fullmatch(r"[a-z0-9_:-]{1,96}", failure_code)
        ):
            raise ProposalValidationLedgerError("Validation failure code is invalid.")
        self.append_event(
            run_id,
            "attempt_finished",
            {"status": status, "failure_code": failure_code},
        )

    @staticmethod
    def _read_run(connection: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
        events = connection.execute(
            """SELECT sequence, event_type, occurred_at, payload_json
               FROM proposal_validation_events WHERE run_id=? ORDER BY sequence ASC""",
            (row["run_id"],),
        ).fetchall()
        parsed_events = [
            {
                "sequence": event["sequence"],
                "event_type": event["event_type"],
                "occurred_at": event["occurred_at"],
                "payload": json.loads(event["payload_json"]),
            }
            for event in events
        ]
        status = "started"
        failure_code = None
        for event in parsed_events:
            if event["event_type"] == "attempt_finished":
                status = event["payload"]["status"]
                failure_code = event["payload"].get("failure_code")
        return {
            "run_id": row["run_id"],
            "proposal_id": row["proposal_id"],
            "artifact_sha256": row["artifact_sha256"],
            "source_sha": row["source_sha"],
            "manifest_sha256": row["manifest_sha256"],
            "image_ref": row["image_ref"],
            "image_digest": row["image_digest"],
            "validator_version": row["validator_version"],
            "validator_profile_sha256": row["validator_profile_sha256"],
            "started_at": row["started_at"],
            "status": status,
            "failure_code": failure_code,
            "events": parsed_events,
        }

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        if not isinstance(run_id, str) or not _PROPOSAL_ID.fullmatch(run_id):
            raise ProposalValidationLedgerError("run_id is invalid.")
        try:
            with closing(self._connect()) as connection:
                row = connection.execute(
                    "SELECT * FROM proposal_validation_runs WHERE run_id=?",
                    (run_id,),
                ).fetchone()
                return None if row is None else self._read_run(connection, row)
        except (sqlite3.Error, ValueError, TypeError, KeyError):
            raise ProposalValidationLedgerError("Validation journal read failed.") from None

    def list_for_proposal(self, proposal_id: str, *, limit: int = 50) -> list[dict[str, Any]]:
        if not isinstance(proposal_id, str) or not _PROPOSAL_ID.fullmatch(proposal_id):
            raise ProposalValidationLedgerError("proposal_id is invalid.")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise ProposalValidationLedgerError("limit must be between 1 and 100.")
        try:
            with closing(self._connect()) as connection:
                rows = connection.execute(
                    """SELECT * FROM proposal_validation_runs
                       WHERE proposal_id=? ORDER BY started_at DESC, run_id DESC LIMIT ?""",
                    (proposal_id, limit),
                ).fetchall()
                return [self._read_run(connection, row) for row in rows]
        except (sqlite3.Error, ValueError, TypeError):
            raise ProposalValidationLedgerError("Validation journal read failed.") from None

    def list_recent(self, *, limit: int = 50) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise ProposalValidationLedgerError("limit must be between 1 and 100.")
        try:
            with closing(self._connect()) as connection:
                rows = connection.execute(
                    """SELECT * FROM proposal_validation_runs
                       ORDER BY started_at DESC, run_id DESC LIMIT ?""",
                    (limit,),
                ).fetchall()
                return [self._read_run(connection, row) for row in rows]
        except (sqlite3.Error, ValueError, TypeError):
            raise ProposalValidationLedgerError("Validation journal read failed.") from None

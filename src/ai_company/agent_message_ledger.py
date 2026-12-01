from __future__ import annotations

import json
import re
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timezone
from typing import Any


AGENT_IDS = frozenset(
    {
        "research",
        "strategy",
        "critic",
        "executive",
        "secondary_researcher",
        "architect",
        "implementer",
        "test_engineer",
        "reviewer",
    }
)
MESSAGE_TYPES = frozenset(
    {
        "task_context",
        "task_result",
        "review_request",
        "review_result",
        "status_update",
        "artifact_reference",
        "coordination_note",
    }
)
MESSAGE_STATUSES = frozenset({"recorded", "acknowledged", "rejected"})
_UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)
_TASK_ID_RE = re.compile(r"^[a-z][a-z0-9_-]{1,63}$")
_IDEMPOTENCY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_ACTOR_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_REFERENCE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/#-]{0,255}$")
_MAX_PAYLOAD_BYTES = 12_000


class AgentMessageError(ValueError):
    """A message envelope or lifecycle operation failed validation."""


class AgentMessageConflict(AgentMessageError):
    """An idempotency key was reused for a different message."""


class AgentMessageNotFound(AgentMessageError):
    """A message identifier does not exist."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _clean_text(value: Any, field: str, *, minimum: int, maximum: int) -> str:
    if not isinstance(value, str):
        raise AgentMessageError(f"{field} must be text.")
    cleaned = value.strip()
    if not minimum <= len(cleaned) <= maximum:
        raise AgentMessageError(f"{field} must contain {minimum}-{maximum} characters.")
    if any(ord(char) < 32 or ord(char) == 127 for char in cleaned):
        raise AgentMessageError(f"{field} cannot contain control characters.")
    return cleaned


def _clean_list(
    value: Any, field: str, *, minimum_items: int, maximum_items: int,
    minimum_text: int = 1, maximum_text: int = 300,
) -> list[str]:
    if not isinstance(value, list) or not minimum_items <= len(value) <= maximum_items:
        raise AgentMessageError(
            f"{field} must be a list containing {minimum_items}-{maximum_items} entries."
        )
    result = [
        _clean_text(item, field, minimum=minimum_text, maximum=maximum_text)
        for item in value
    ]
    if len(set(result)) != len(result):
        raise AgentMessageError(f"{field} cannot contain duplicates.")
    return result


def _clean_references(value: Any, field: str, *, minimum_items: int) -> list[str]:
    items = _clean_list(
        value, field, minimum_items=minimum_items, maximum_items=20,
        minimum_text=1, maximum_text=256,
    )
    if any(not _REFERENCE_RE.fullmatch(item) for item in items):
        raise AgentMessageError(f"{field} contains an invalid reference identifier.")
    return items


def _validate_payload(message_type: str, payload: Any) -> dict[str, Any]:
    if not isinstance(message_type, str) or message_type not in MESSAGE_TYPES:
        raise AgentMessageError("message_type is not supported.")
    if not isinstance(payload, dict) or not all(isinstance(key, str) for key in payload):
        raise AgentMessageError("payload must be a JSON object.")
    schemas: dict[str, set[str]] = {
        "task_context": {"objective", "acceptance_criteria"},
        "task_result": {"summary", "artifact_refs"},
        "review_request": {"artifact_refs", "review_scope"},
        "review_result": {"verdict", "findings"},
        "status_update": {"status", "summary"},
        "artifact_reference": {"artifact_id", "artifact_kind"},
        "coordination_note": {"note"},
    }
    if set(payload) != schemas[message_type]:
        raise AgentMessageError(
            f"payload for {message_type} must contain exactly its documented fields."
        )

    if message_type == "task_context":
        clean = {
            "objective": _clean_text(payload["objective"], "objective", minimum=10, maximum=2000),
            "acceptance_criteria": _clean_list(
                payload["acceptance_criteria"], "acceptance_criteria",
                minimum_items=1, maximum_items=10, minimum_text=3, maximum_text=300,
            ),
        }
    elif message_type == "task_result":
        clean = {
            "summary": _clean_text(payload["summary"], "summary", minimum=1, maximum=2000),
            "artifact_refs": _clean_references(
                payload["artifact_refs"], "artifact_refs", minimum_items=0
            ),
        }
    elif message_type == "review_request":
        clean = {
            "artifact_refs": _clean_references(
                payload["artifact_refs"], "artifact_refs", minimum_items=1
            ),
            "review_scope": _clean_text(
                payload["review_scope"], "review_scope", minimum=10, maximum=1000
            ),
        }
    elif message_type == "review_result":
        verdict = payload["verdict"]
        if not isinstance(verdict, str) or verdict not in {
            "approved", "changes_requested", "blocked"
        }:
            raise AgentMessageError("review_result verdict is not supported.")
        clean = {
            "verdict": verdict,
            "findings": _clean_list(
                payload["findings"], "findings",
                minimum_items=0, maximum_items=20, minimum_text=1, maximum_text=1000,
            ),
        }
    elif message_type == "status_update":
        status = payload["status"]
        if not isinstance(status, str) or status not in {
            "planning", "in_progress", "blocked", "done"
        }:
            raise AgentMessageError("status_update status is not supported.")
        clean = {
            "status": status,
            "summary": _clean_text(payload["summary"], "summary", minimum=5, maximum=500),
        }
    elif message_type == "artifact_reference":
        artifact_id = _clean_text(payload["artifact_id"], "artifact_id", minimum=1, maximum=256)
        artifact_kind = payload["artifact_kind"]
        if not _REFERENCE_RE.fullmatch(artifact_id):
            raise AgentMessageError("artifact_id is not a valid reference identifier.")
        if not isinstance(artifact_kind, str) or artifact_kind not in {
            "proposal", "diff", "test_report", "document", "other"
        }:
            raise AgentMessageError("artifact_kind is not supported.")
        clean = {"artifact_id": artifact_id, "artifact_kind": artifact_kind}
    else:
        clean = {
            "note": _clean_text(payload["note"], "note", minimum=1, maximum=2000),
        }

    encoded = json.dumps(
        clean, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    if len(encoded.encode("utf-8")) > _MAX_PAYLOAD_BYTES:
        raise AgentMessageError(f"payload exceeds the {_MAX_PAYLOAD_BYTES}-byte limit.")
    return clean


def _clean_uuid(value: str, field: str) -> str:
    if not isinstance(value, str) or not _UUID_RE.fullmatch(value):
        raise AgentMessageError(f"{field} must be a canonical UUID.")
    try:
        parsed = uuid.UUID(value)
    except (TypeError, ValueError, AttributeError):
        raise AgentMessageError(f"{field} must be a canonical UUID.") from None
    canonical = str(parsed)
    if canonical != value:
        raise AgentMessageError(f"{field} must be a lowercase canonical UUID.")
    return canonical


def _message_from_row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {
        "message_id": row["message_id"],
        "schema_version": row["schema_version"],
        "correlation_id": row["correlation_id"],
        "task_id": row["task_id"],
        "sender_agent_id": row["sender_agent_id"],
        "recipient_agent_id": row["recipient_agent_id"],
        "message_type": row["message_type"],
        "payload": json.loads(row["payload_json"]),
        "idempotency_key": row["idempotency_key"],
        "status": row["status"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


class AgentMessageLedger:
    """Durable, local-only typed message envelopes with append-only lifecycle audit.

    This ledger does not authenticate agent processes, deliver messages, start workers,
    call providers, or execute tasks. Sender identity is declared by the owner-controlled
    write API until a separate agent-to-agent authentication boundary is implemented.
    """

    def __init__(self, database_path: str) -> None:
        if not isinstance(database_path, str) or not database_path.strip():
            raise ValueError("database_path must be a non-empty string.")
        self.database_path = database_path
        from .config import ensure_database_directory

        ensure_database_directory(database_path)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.database_path, timeout=10.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def _initialize(self) -> None:
        with closing(self._connect()) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS agent_messages (
                    message_id TEXT PRIMARY KEY,
                    schema_version INTEGER NOT NULL CHECK (schema_version = 1),
                    correlation_id TEXT NOT NULL,
                    task_id TEXT,
                    sender_agent_id TEXT NOT NULL,
                    recipient_agent_id TEXT NOT NULL,
                    message_type TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL UNIQUE,
                    status TEXT NOT NULL CHECK (
                        status IN ('recorded', 'acknowledged', 'rejected')
                    ),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    CHECK (sender_agent_id <> recipient_agent_id)
                );

                CREATE INDEX IF NOT EXISTS agent_messages_inbox_idx
                    ON agent_messages(recipient_agent_id, created_at DESC);
                CREATE INDEX IF NOT EXISTS agent_messages_correlation_idx
                    ON agent_messages(correlation_id, created_at DESC);
                CREATE INDEX IF NOT EXISTS agent_messages_status_idx
                    ON agent_messages(status, created_at DESC);

                CREATE TABLE IF NOT EXISTS agent_message_events (
                    event_id TEXT PRIMARY KEY,
                    message_id TEXT NOT NULL REFERENCES agent_messages(message_id)
                        ON DELETE RESTRICT,
                    sequence INTEGER NOT NULL CHECK (sequence >= 1),
                    event_type TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(message_id, sequence)
                );

                CREATE INDEX IF NOT EXISTS agent_message_events_entity_idx
                    ON agent_message_events(message_id, sequence);

                CREATE TRIGGER IF NOT EXISTS agent_message_events_no_update
                BEFORE UPDATE ON agent_message_events
                BEGIN
                    SELECT RAISE(ABORT, 'agent message events are append-only');
                END;

                CREATE TRIGGER IF NOT EXISTS agent_message_events_no_delete
                BEFORE DELETE ON agent_message_events
                BEGIN
                    SELECT RAISE(ABORT, 'agent message events are append-only');
                END;

                CREATE TRIGGER IF NOT EXISTS agent_messages_envelope_immutable
                BEFORE UPDATE OF
                    message_id, schema_version, correlation_id, task_id,
                    sender_agent_id, recipient_agent_id, message_type,
                    payload_json, idempotency_key, created_at
                ON agent_messages
                BEGIN
                    SELECT RAISE(ABORT, 'agent message envelope is immutable');
                END;
                """
            )

    @staticmethod
    def _record_event(
        conn: sqlite3.Connection,
        *,
        message_id: str,
        event_type: str,
        actor: str,
        details: dict[str, Any],
        created_at: str,
    ) -> None:
        encoded = json.dumps(
            details, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
        )
        sequence = conn.execute(
            "SELECT COALESCE(MAX(sequence), 0) + 1 AS next_sequence "
            "FROM agent_message_events WHERE message_id=?",
            (message_id,),
        ).fetchone()["next_sequence"]
        conn.execute(
            """
            INSERT INTO agent_message_events(
                event_id, message_id, sequence, event_type, actor, details_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (str(uuid.uuid4()), message_id, sequence, event_type, actor, encoded, created_at),
        )

    def record_message(
        self,
        *,
        sender_agent_id: str,
        recipient_agent_id: str,
        message_type: str,
        correlation_id: str,
        task_id: str | None,
        payload: dict[str, Any],
        idempotency_key: str,
        actor: str,
        require_enabled_agents: bool = False,
    ) -> tuple[dict[str, Any], bool]:
        if not isinstance(sender_agent_id, str) or sender_agent_id not in AGENT_IDS:
            raise AgentMessageError("sender_agent_id is not a registered agent identifier.")
        if not isinstance(recipient_agent_id, str) or recipient_agent_id not in AGENT_IDS:
            raise AgentMessageError("recipient_agent_id is not a registered agent identifier.")
        if sender_agent_id == recipient_agent_id:
            raise AgentMessageError("sender and recipient must be different agents.")
        if not isinstance(message_type, str) or message_type not in MESSAGE_TYPES:
            raise AgentMessageError("message_type is not supported.")
        clean_correlation = _clean_uuid(correlation_id, "correlation_id")
        clean_task_id = None
        if task_id is not None:
            if not isinstance(task_id, str) or not _TASK_ID_RE.fullmatch(task_id):
                raise AgentMessageError("task_id must be a lowercase task identifier.")
            clean_task_id = task_id
        if not isinstance(idempotency_key, str) or not _IDEMPOTENCY_RE.fullmatch(idempotency_key):
            raise AgentMessageError("idempotency_key must be 1-128 safe ASCII characters.")
        if not isinstance(actor, str) or not _ACTOR_RE.fullmatch(actor):
            raise AgentMessageError("actor must be a validated audit identifier.")
        if not isinstance(require_enabled_agents, bool):
            raise AgentMessageError("require_enabled_agents must be a boolean.")
        clean_payload = _validate_payload(message_type, payload)
        payload_json = json.dumps(
            clean_payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        now = _now()
        message_id = str(uuid.uuid4())
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            if require_enabled_agents:
                for required_agent_id in (sender_agent_id, recipient_agent_id):
                    registry_row = conn.execute(
                        "SELECT status FROM agent_registry WHERE agent_id=?",
                        (required_agent_id,),
                    ).fetchone()
                    if registry_row is None or registry_row["status"] != "enabled":
                        raise AgentMessageError(
                            "sender and recipient must both be enabled agent identities."
                        )
            existing = conn.execute(
                "SELECT * FROM agent_messages WHERE idempotency_key=?",
                (idempotency_key,),
            ).fetchone()
            if existing is not None:
                same_request = (
                    existing["correlation_id"] == clean_correlation
                    and existing["task_id"] == clean_task_id
                    and existing["sender_agent_id"] == sender_agent_id
                    and existing["recipient_agent_id"] == recipient_agent_id
                    and existing["message_type"] == message_type
                    and existing["payload_json"] == payload_json
                )
                if not same_request:
                    raise AgentMessageConflict(
                        "The idempotency key already belongs to a different message envelope."
                    )
                conn.commit()
                record = _message_from_row(existing)
                assert record is not None
                return record, False

            conn.execute(
                """
                INSERT INTO agent_messages(
                    message_id, schema_version, correlation_id, task_id,
                    sender_agent_id, recipient_agent_id, message_type, payload_json,
                    idempotency_key, status, created_at, updated_at
                ) VALUES (?, 1, ?, ?, ?, ?, ?, ?, ?, 'recorded', ?, ?)
                """,
                (
                    message_id, clean_correlation, clean_task_id,
                    sender_agent_id, recipient_agent_id, message_type, payload_json,
                    idempotency_key, now, now,
                ),
            )
            self._record_event(
                conn,
                message_id=message_id,
                event_type="message_recorded",
                actor=actor,
                details={
                    "sender_agent_id": sender_agent_id,
                    "recipient_agent_id": recipient_agent_id,
                    "message_type": message_type,
                    "correlation_id": clean_correlation,
                    "task_id": clean_task_id,
                    "delivery_enabled": False,
                    "execution_enabled": False,
                },
                created_at=now,
            )
            row = conn.execute(
                "SELECT * FROM agent_messages WHERE message_id=?", (message_id,)
            ).fetchone()
            conn.commit()
            record = _message_from_row(row)
            assert record is not None
            return record, True
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            conn.close()

    def receive_inbox(
        self,
        *,
        recipient_agent_id: str,
        limit: int = 50,
        require_enabled_agent: bool = False,
        correlation_id: str | None = None,
        message_types: tuple[str, ...] | list[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Return pending messages for one agent and append delivery-attempt events.

        Selection and event creation share one SQLite write transaction. Messages
        remain in the 'recorded' state until the recipient acknowledgement stage
        is implemented, so repeated receives deliberately redeliver them.
        """
        if not isinstance(recipient_agent_id, str) or recipient_agent_id not in AGENT_IDS:
            raise AgentMessageError("recipient_agent_id is not a registered agent identifier.")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise AgentMessageError("limit must be between 1 and 100.")
        if not isinstance(require_enabled_agent, bool):
            raise AgentMessageError("require_enabled_agent must be a boolean.")
        clean_correlation = (
            _clean_uuid(correlation_id, "correlation_id")
            if correlation_id is not None
            else None
        )
        clean_types: tuple[str, ...] | None = None
        if message_types is not None:
            if isinstance(message_types, (str, bytes)):
                raise AgentMessageError("message_types must be a sequence of supported identifiers.")
            requested_types = tuple(message_types)
            if (
                not requested_types
                or len(requested_types) > len(MESSAGE_TYPES)
                or any(not isinstance(value, str) or value not in MESSAGE_TYPES for value in requested_types)
            ):
                raise AgentMessageError("message_types contains an unsupported or empty filter.")
            clean_types = tuple(dict.fromkeys(requested_types))

        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            if require_enabled_agent:
                registry_row = conn.execute(
                    "SELECT status FROM agent_registry WHERE agent_id=?",
                    (recipient_agent_id,),
                ).fetchone()
                if registry_row is None or registry_row["status"] != "enabled":
                    raise AgentMessageError("recipient agent identity is not enabled.")
            clauses = ["recipient_agent_id=?", "status='recorded'"]
            parameters: list[Any] = [recipient_agent_id]
            if clean_correlation is not None:
                clauses.append("correlation_id=?")
                parameters.append(clean_correlation)
            if clean_types is not None:
                placeholders = ",".join("?" for _ in clean_types)
                clauses.append(f"message_type IN ({placeholders})")
                parameters.extend(clean_types)
            parameters.append(limit)
            rows = conn.execute(
                "SELECT * FROM agent_messages WHERE " + " AND ".join(clauses)
                + " ORDER BY created_at ASC, message_id ASC LIMIT ?",
                tuple(parameters),
            ).fetchall()

            delivered: list[dict[str, Any]] = []
            for row in rows:
                message_id = row["message_id"]
                previous_attempts = conn.execute(
                    """
                    SELECT COUNT(*) AS attempt_count
                    FROM agent_message_events
                    WHERE message_id=? AND event_type='message_delivery_attempted'
                    """,
                    (message_id,),
                ).fetchone()["attempt_count"]
                attempt_number = previous_attempts + 1
                now = _now()
                self._record_event(
                    conn,
                    message_id=message_id,
                    event_type="message_delivery_attempted",
                    actor=recipient_agent_id,
                    details={
                        "recipient_agent_id": recipient_agent_id,
                        "delivery_attempt": attempt_number,
                        "redelivered": previous_attempts > 0,
                    },
                    created_at=now,
                )
                message = _message_from_row(row)
                assert message is not None
                delivered.append(
                    {
                        **message,
                        "delivery_attempt": attempt_number,
                        "redelivered": previous_attempts > 0,
                    }
                )

            conn.commit()
            return delivered
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            conn.close()

    def acknowledge_message(
        self, message_id: str, *, recipient_agent_id: str
    ) -> tuple[dict[str, Any], bool]:
        """Atomically acknowledge a delivered message as its intended recipient.

        Repeated acknowledgements by the same recipient are idempotent and do not
        append duplicate events. A recipient cannot acknowledge another agent's
        message or a message that has not yet been delivered to its inbox.
        """
        clean_id = _clean_uuid(message_id, "message_id")
        if not isinstance(recipient_agent_id, str) or recipient_agent_id not in AGENT_IDS:
            raise AgentMessageError("recipient_agent_id is not a registered agent identifier.")

        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT * FROM agent_messages WHERE message_id=?", (clean_id,)
            ).fetchone()
            if row is None or row["recipient_agent_id"] != recipient_agent_id:
                # Use the same result for unknown and foreign messages to avoid
                # revealing whether a different agent owns the message.
                raise AgentMessageNotFound("Agent message was not found.")

            if row["status"] == "acknowledged":
                conn.commit()
                record = _message_from_row(row)
                assert record is not None
                return record, False
            if row["status"] != "recorded":
                raise AgentMessageError("A rejected message cannot be acknowledged.")

            delivery = conn.execute(
                """
                SELECT COUNT(*) AS delivery_count
                FROM agent_message_events
                WHERE message_id=? AND event_type='message_delivery_attempted'
                """,
                (clean_id,),
            ).fetchone()
            if delivery["delivery_count"] < 1:
                raise AgentMessageError("A message must be delivered before it can be acknowledged.")

            now = _now()
            conn.execute(
                """
                UPDATE agent_messages
                SET status='acknowledged', updated_at=?
                WHERE message_id=? AND status='recorded'
                """,
                (now, clean_id),
            )
            self._record_event(
                conn,
                message_id=clean_id,
                event_type="message_acknowledged",
                actor=recipient_agent_id,
                details={
                    "recipient_agent_id": recipient_agent_id,
                    "status": "acknowledged",
                    "acknowledgement": "recipient",
                },
                created_at=now,
            )
            updated = conn.execute(
                "SELECT * FROM agent_messages WHERE message_id=?", (clean_id,)
            ).fetchone()
            conn.commit()
            record = _message_from_row(updated)
            assert record is not None
            return record, True
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            conn.close()

    def list_messages(
        self,
        *,
        recipient_agent_id: str | None = None,
        correlation_id: str | None = None,
        status: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        if recipient_agent_id is not None and (
            not isinstance(recipient_agent_id, str) or recipient_agent_id not in AGENT_IDS
        ):
            raise AgentMessageError("recipient_agent_id is not a registered agent identifier.")
        if correlation_id is not None:
            correlation_id = _clean_uuid(correlation_id, "correlation_id")
        if status is not None and (
            not isinstance(status, str) or status not in MESSAGE_STATUSES
        ):
            raise AgentMessageError("status is not supported.")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise AgentMessageError("limit must be between 1 and 500.")
        clauses: list[str] = []
        parameters: list[Any] = []
        if recipient_agent_id is not None:
            clauses.append("recipient_agent_id=?")
            parameters.append(recipient_agent_id)
        if correlation_id is not None:
            clauses.append("correlation_id=?")
            parameters.append(correlation_id)
        if status is not None:
            clauses.append("status=?")
            parameters.append(status)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        parameters.append(limit)
        with closing(self._connect()) as conn:
            rows = conn.execute(
                f"SELECT * FROM agent_messages {where} "
                "ORDER BY created_at DESC, message_id DESC LIMIT ?",
                parameters,
            ).fetchall()
        return [_message_from_row(row) for row in rows if row is not None]

    def get_message(self, message_id: str) -> dict[str, Any] | None:
        clean_id = _clean_uuid(message_id, "message_id")
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM agent_messages WHERE message_id=?", (clean_id,)
            ).fetchone()
        return _message_from_row(row)

    def list_events(self, message_id: str, *, limit: int = 100) -> list[dict[str, Any]]:
        clean_id = _clean_uuid(message_id, "message_id")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise AgentMessageError("limit must be between 1 and 500.")
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT event_id, message_id, sequence, event_type, actor, details_json, created_at
                FROM agent_message_events
                WHERE message_id=?
                ORDER BY sequence ASC
                LIMIT ?
                """,
                (clean_id, limit),
            ).fetchall()
        return [
            {
                "event_id": row["event_id"],
                "message_id": row["message_id"],
                "sequence": row["sequence"],
                "event_type": row["event_type"],
                "actor": row["actor"],
                "details": json.loads(row["details_json"]),
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    def transition_message(
        self, message_id: str, *, new_status: str, actor: str, reason: str
    ) -> dict[str, Any]:
        clean_id = _clean_uuid(message_id, "message_id")
        if not isinstance(new_status, str) or new_status not in {"acknowledged", "rejected"}:
            raise AgentMessageError("new_status must be acknowledged or rejected.")
        if not isinstance(actor, str) or not _ACTOR_RE.fullmatch(actor):
            raise AgentMessageError("actor must be a validated audit identifier.")
        clean_reason = _clean_text(reason, "reason", minimum=5, maximum=500)
        now = _now()
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT * FROM agent_messages WHERE message_id=?", (clean_id,)
            ).fetchone()
            if row is None:
                raise AgentMessageNotFound("Agent message was not found.")
            if row["status"] != "recorded":
                raise AgentMessageError("Only recorded messages can be acknowledged or rejected.")
            conn.execute(
                "UPDATE agent_messages SET status=?, updated_at=? WHERE message_id=?",
                (new_status, now, clean_id),
            )
            self._record_event(
                conn,
                message_id=clean_id,
                event_type=f"message_{new_status}",
                actor=actor,
                details={"reason": clean_reason, "status": new_status},
                created_at=now,
            )
            updated = conn.execute(
                "SELECT * FROM agent_messages WHERE message_id=?", (clean_id,)
            ).fetchone()
            conn.commit()
            record = _message_from_row(updated)
            assert record is not None
            return record
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            conn.close()

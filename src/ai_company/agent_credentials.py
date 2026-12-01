from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timezone
from typing import Any

from .agent_message_ledger import AGENT_IDS


_ACTOR_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_TOKEN_RE = re.compile(
    r"^aic_([0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12})_([A-Za-z0-9_-]{43})$"
)
_CREDENTIAL_ID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)


class AgentCredentialError(ValueError):
    """An agent credential operation failed validation or a lifecycle rule."""


class AgentCredentialNotFound(AgentCredentialError):
    """An agent credential does not exist."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _clean_actor(value: Any) -> str:
    if not isinstance(value, str) or not _ACTOR_RE.fullmatch(value):
        raise AgentCredentialError("actor must be a validated audit identifier.")
    return value


def _clean_agent_id(value: Any) -> str:
    if not isinstance(value, str) or value not in AGENT_IDS:
        raise AgentCredentialError("agent_id is not a registered agent identifier.")
    return value


def _clean_credential_id(value: Any) -> str:
    if not isinstance(value, str) or not _CREDENTIAL_ID_RE.fullmatch(value):
        raise AgentCredentialError("credential_id must be a canonical version-4 UUID.")
    return value


def _clean_reason(value: Any) -> str:
    if not isinstance(value, str):
        raise AgentCredentialError("reason must be text.")
    cleaned = value.strip()
    if not 5 <= len(cleaned) <= 500:
        raise AgentCredentialError("reason must contain 5-500 characters.")
    if any(ord(char) < 32 or ord(char) == 127 for char in cleaned):
        raise AgentCredentialError("reason cannot contain control characters.")
    return cleaned


def _credential_from_row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {
        "credential_id": row["credential_id"],
        "agent_id": row["agent_id"],
        "created_at": row["created_at"],
        "created_by": row["created_by"],
        "revoked_at": row["revoked_at"],
        "revoked_by": row["revoked_by"],
        "revoke_reason": row["revoke_reason"],
        "revoked": row["revoked_at"] is not None,
    }


class AgentCredentialLedger:
    """Owner-provisioned local agent credentials with digest-only persistence.

    Plaintext bearer tokens are returned only by issue_credential and are never
    written to SQLite or included in audit events. This ledger does not create
    agents, grant new roles, call providers, or deliver messages.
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
                CREATE TABLE IF NOT EXISTS agent_credentials (
                    credential_id TEXT PRIMARY KEY,
                    agent_id TEXT NOT NULL,
                    token_digest TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    created_by TEXT NOT NULL,
                    revoked_at TEXT,
                    revoked_by TEXT,
                    revoke_reason TEXT,
                    CHECK (
                        (revoked_at IS NULL AND revoked_by IS NULL AND revoke_reason IS NULL)
                        OR
                        (revoked_at IS NOT NULL AND revoked_by IS NOT NULL AND revoke_reason IS NOT NULL)
                    )
                );

                CREATE INDEX IF NOT EXISTS agent_credentials_agent_idx
                    ON agent_credentials(agent_id, created_at DESC);

                CREATE INDEX IF NOT EXISTS agent_credentials_active_idx
                    ON agent_credentials(agent_id, revoked_at);

                CREATE TABLE IF NOT EXISTS agent_credential_events (
                    event_id TEXT PRIMARY KEY,
                    credential_id TEXT NOT NULL
                        REFERENCES agent_credentials(credential_id) ON DELETE RESTRICT,
                    sequence INTEGER NOT NULL CHECK (sequence >= 1),
                    event_type TEXT NOT NULL CHECK (
                        event_type IN ('credential_issued', 'credential_revoked')
                    ),
                    actor TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(credential_id, sequence)
                );

                CREATE INDEX IF NOT EXISTS agent_credential_events_entity_idx
                    ON agent_credential_events(credential_id, sequence);

                CREATE TRIGGER IF NOT EXISTS agent_credential_events_no_update
                BEFORE UPDATE ON agent_credential_events
                BEGIN
                    SELECT RAISE(ABORT, 'agent credential events are append-only');
                END;

                CREATE TRIGGER IF NOT EXISTS agent_credential_events_no_delete
                BEFORE DELETE ON agent_credential_events
                BEGIN
                    SELECT RAISE(ABORT, 'agent credential events are append-only');
                END;

                CREATE TRIGGER IF NOT EXISTS agent_credentials_identity_immutable
                BEFORE UPDATE OF credential_id, agent_id, token_digest, created_at, created_by
                ON agent_credentials
                BEGIN
                    SELECT RAISE(ABORT, 'agent credential identity is immutable');
                END;

                CREATE TRIGGER IF NOT EXISTS agent_credentials_revoke_once
                BEFORE UPDATE OF revoked_at, revoked_by, revoke_reason ON agent_credentials
                WHEN OLD.revoked_at IS NOT NULL
                    OR NEW.revoked_at IS NULL
                    OR NEW.revoked_by IS NULL
                    OR NEW.revoke_reason IS NULL
                BEGIN
                    SELECT RAISE(ABORT, 'agent credential revocation is final');
                END;
                """
            )

    @staticmethod
    def _record_event(
        conn: sqlite3.Connection,
        *,
        credential_id: str,
        event_type: str,
        actor: str,
        details: dict[str, Any],
        created_at: str,
    ) -> None:
        details_json = json.dumps(
            details, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
        )
        sequence = conn.execute(
            "SELECT COALESCE(MAX(sequence), 0) + 1 AS next_sequence "
            "FROM agent_credential_events WHERE credential_id=?",
            (credential_id,),
        ).fetchone()["next_sequence"]
        conn.execute(
            """
            INSERT INTO agent_credential_events(
                event_id, credential_id, sequence, event_type, actor, details_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid.uuid4()), credential_id, sequence, event_type, actor,
                details_json, created_at,
            ),
        )

    def issue_credential(
        self,
        *,
        agent_id: str,
        actor: str,
        require_enabled_agent: bool = False,
    ) -> dict[str, Any]:
        clean_agent_id = _clean_agent_id(agent_id)
        clean_actor = _clean_actor(actor)
        if not isinstance(require_enabled_agent, bool):
            raise AgentCredentialError("require_enabled_agent must be a boolean.")
        credential_id = str(uuid.uuid4())
        token = f"aic_{credential_id}_{secrets.token_urlsafe(32)}"
        token_digest = hashlib.sha256(token.encode("ascii")).hexdigest()
        now = _now()

        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            if require_enabled_agent:
                registry_row = conn.execute(
                    "SELECT status FROM agent_registry WHERE agent_id=?",
                    (clean_agent_id,),
                ).fetchone()
                if registry_row is None or registry_row["status"] != "enabled":
                    raise AgentCredentialError(
                        "agent identity must be enabled before issuing a credential."
                    )
            conn.execute(
                """
                INSERT INTO agent_credentials(
                    credential_id, agent_id, token_digest, created_at, created_by,
                    revoked_at, revoked_by, revoke_reason
                ) VALUES (?, ?, ?, ?, ?, NULL, NULL, NULL)
                """,
                (credential_id, clean_agent_id, token_digest, now, clean_actor),
            )
            self._record_event(
                conn,
                credential_id=credential_id,
                event_type="credential_issued",
                actor=clean_actor,
                details={"agent_id": clean_agent_id},
                created_at=now,
            )
            row = conn.execute(
                "SELECT * FROM agent_credentials WHERE credential_id=?", (credential_id,)
            ).fetchone()
            conn.commit()
            metadata = _credential_from_row(row)
            assert metadata is not None
            return {"credential": token, "metadata": metadata}
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            conn.close()

    def authenticate(
        self,
        token: str,
        *,
        require_enabled_agent: bool = False,
    ) -> dict[str, Any] | None:
        """Return safe identity metadata for an active token; never return its digest."""
        if not isinstance(require_enabled_agent, bool):
            raise AgentCredentialError("require_enabled_agent must be a boolean.")
        if not isinstance(token, str) or len(token) > 128:
            return None
        match = _TOKEN_RE.fullmatch(token)
        if match is None:
            return None
        credential_id = match.group(1)
        supplied_digest = hashlib.sha256(token.encode("ascii")).hexdigest()
        with closing(self._connect()) as conn:
            row = conn.execute(
                """
                SELECT * FROM agent_credentials
                WHERE credential_id=? AND revoked_at IS NULL
                """,
                (credential_id,),
            ).fetchone()
            if row is None or not hmac.compare_digest(row["token_digest"], supplied_digest):
                return None
            if require_enabled_agent:
                registry_row = conn.execute(
                    "SELECT status FROM agent_registry WHERE agent_id=?",
                    (row["agent_id"],),
                ).fetchone()
                if registry_row is None or registry_row["status"] != "enabled":
                    return None
        return _credential_from_row(row)

    def revoke_active_for_agent(
        self,
        agent_id: str,
        *,
        actor: str,
        reason: str,
    ) -> int:
        """Revoke every currently active credential for one agent; history stays append-only."""
        clean_agent_id = _clean_agent_id(agent_id)
        clean_actor = _clean_actor(actor)
        clean_reason = _clean_reason(reason)
        active = self.list_credentials(
            agent_id=clean_agent_id,
            include_revoked=False,
            limit=500,
        )
        revoked_count = 0
        for item in active:
            _, changed = self.revoke_credential(
                item["credential_id"],
                actor=clean_actor,
                reason=clean_reason,
            )
            revoked_count += int(changed)
        return revoked_count

    def revoke_active_for_agent(
        self,
        agent_id: str,
        *,
        actor: str,
        reason: str,
    ) -> int:
        """Revoke every active credential for an agent while preserving event history."""
        clean_agent_id = _clean_agent_id(agent_id)
        clean_actor = _clean_actor(actor)
        clean_reason = _clean_reason(reason)
        active = self.list_credentials(
            agent_id=clean_agent_id,
            include_revoked=False,
            limit=500,
        )
        revoked_count = 0
        for item in active:
            _, changed = self.revoke_credential(
                item["credential_id"],
                actor=clean_actor,
                reason=clean_reason,
            )
            revoked_count += int(changed)
        return revoked_count

    def list_credentials(
        self, *, agent_id: str | None = None, include_revoked: bool = True, limit: int = 100
    ) -> list[dict[str, Any]]:
        if agent_id is not None:
            agent_id = _clean_agent_id(agent_id)
        if not isinstance(include_revoked, bool):
            raise AgentCredentialError("include_revoked must be a boolean.")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise AgentCredentialError("limit must be between 1 and 500.")
        clauses: list[str] = []
        parameters: list[Any] = []
        if agent_id is not None:
            clauses.append("agent_id=?")
            parameters.append(agent_id)
        if not include_revoked:
            clauses.append("revoked_at IS NULL")
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        parameters.append(limit)
        with closing(self._connect()) as conn:
            rows = conn.execute(
                f"SELECT * FROM agent_credentials {where} "
                "ORDER BY created_at DESC, credential_id DESC LIMIT ?",
                parameters,
            ).fetchall()
        return [_credential_from_row(row) for row in rows if row is not None]

    def revoke_credential(
        self, credential_id: str, *, actor: str, reason: str
    ) -> tuple[dict[str, Any], bool]:
        clean_id = _clean_credential_id(credential_id)
        clean_actor = _clean_actor(actor)
        clean_reason = _clean_reason(reason)
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT * FROM agent_credentials WHERE credential_id=?", (clean_id,)
            ).fetchone()
            if row is None:
                raise AgentCredentialNotFound("Agent credential was not found.")
            if row["revoked_at"] is not None:
                metadata = _credential_from_row(row)
                assert metadata is not None
                conn.commit()
                return metadata, False

            now = _now()
            conn.execute(
                """
                UPDATE agent_credentials
                SET revoked_at=?, revoked_by=?, revoke_reason=?
                WHERE credential_id=? AND revoked_at IS NULL
                """,
                (now, clean_actor, clean_reason, clean_id),
            )
            self._record_event(
                conn,
                credential_id=clean_id,
                event_type="credential_revoked",
                actor=clean_actor,
                details={"agent_id": row["agent_id"], "reason": clean_reason},
                created_at=now,
            )
            updated = conn.execute(
                "SELECT * FROM agent_credentials WHERE credential_id=?", (clean_id,)
            ).fetchone()
            conn.commit()
            metadata = _credential_from_row(updated)
            assert metadata is not None
            return metadata, True
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            conn.close()

    def list_events(self, credential_id: str, *, limit: int = 100) -> list[dict[str, Any]]:
        clean_id = _clean_credential_id(credential_id)
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise AgentCredentialError("limit must be between 1 and 500.")
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT event_id, credential_id, sequence, event_type, actor, details_json, created_at
                FROM agent_credential_events
                WHERE credential_id=?
                ORDER BY sequence
                LIMIT ?
                """,
                (clean_id, limit),
            ).fetchall()
        return [
            {
                "event_id": row["event_id"],
                "credential_id": row["credential_id"],
                "sequence": row["sequence"],
                "event_type": row["event_type"],
                "actor": row["actor"],
                "details": json.loads(row["details_json"]),
                "created_at": row["created_at"],
            }
            for row in rows
        ]

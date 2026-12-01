from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timezone
from typing import Any

from .agent_message_ledger import AGENT_IDS


_PROVIDER_IDS = frozenset({
    "openai",
    "deepseek",
    "groq",
    "ollama_local",
    "anthropic",
    "google_gemini",
    "meta",
})
_MODALITIES = frozenset({"text", "image", "audio", "video", "code"})
_STATUSES = frozenset({"registered", "enabled", "paused", "retired"})
_TRANSITIONS = {
    "registered": frozenset({"enabled", "paused", "retired"}),
    "enabled": frozenset({"paused", "retired"}),
    "paused": frozenset({"enabled", "retired"}),
    "retired": frozenset(),
}
_AGENT_ID = re.compile(r"^[a-z][a-z0-9_]{1,63}$")
_ACTOR = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_SLUG = re.compile(r"^[a-z][a-z0-9_:-]{0,63}$")
_MODEL_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$")
_ADAPTER_VERSION = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_MAX_EVENT_JSON_BYTES = 16_000


class AgentRegistryError(ValueError):
    """An agent profile or lifecycle operation failed validation."""


class AgentRegistryNotFound(AgentRegistryError):
    """A requested agent identity is not registered."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _text(value: Any, field: str, *, minimum: int, maximum: int) -> str:
    if not isinstance(value, str):
        raise AgentRegistryError(f"{field} must be text.")
    cleaned = value.strip()
    if not minimum <= len(cleaned) <= maximum:
        raise AgentRegistryError(f"{field} must contain {minimum}-{maximum} characters.")
    if any(ord(char) < 32 or ord(char) == 127 for char in cleaned):
        raise AgentRegistryError(f"{field} cannot contain control characters.")
    return cleaned


def _actor(value: Any) -> str:
    if not isinstance(value, str) or not _ACTOR.fullmatch(value):
        raise AgentRegistryError("actor must be a validated audit identifier.")
    return value


def _agent_id(value: Any) -> str:
    if not isinstance(value, str) or not _AGENT_ID.fullmatch(value) or value not in AGENT_IDS:
        raise AgentRegistryError("agent_id is not in the built-in agent identity catalog.")
    return value


def _enum_list(
    value: Any,
    field: str,
    allowed: frozenset[str],
    *,
    minimum: int,
    maximum: int,
) -> list[str]:
    if not isinstance(value, list) or not minimum <= len(value) <= maximum:
        raise AgentRegistryError(f"{field} must contain {minimum}-{maximum} entries.")
    if any(not isinstance(item, str) or item not in allowed for item in value):
        raise AgentRegistryError(f"{field} contains an unsupported value.")
    if len(value) != len(set(value)):
        raise AgentRegistryError(f"{field} cannot contain duplicates.")
    return sorted(value)


def _slug_list(value: Any, field: str, *, maximum: int) -> list[str]:
    if not isinstance(value, list) or len(value) > maximum:
        raise AgentRegistryError(f"{field} must contain at most {maximum} entries.")
    cleaned: list[str] = []
    for item in value:
        name = _text(item, field, minimum=1, maximum=64)
        if not _SLUG.fullmatch(name):
            raise AgentRegistryError(f"{field} contains an invalid identifier.")
        cleaned.append(name)
    if len(cleaned) != len(set(cleaned)):
        raise AgentRegistryError(f"{field} cannot contain duplicates.")
    return sorted(cleaned)


def _profile_from_row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {
        "agent_id": row["agent_id"],
        "display_name": row["display_name"],
        "role": row["role"],
        "provider": row["provider"],
        "model": row["model"],
        "adapter_version": row["adapter_version"],
        "modalities": json.loads(row["modalities_json"]),
        "capabilities": json.loads(row["capabilities_json"]),
        "declared_scopes": json.loads(row["declared_scopes_json"]),
        "status": row["status"],
        "version": row["version"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        # This registry is metadata only. It does not route tasks or grant permissions.
        "runtime_routing_enabled": False,
        "effective_permissions_managed_elsewhere": True,
    }


class AgentRegistry:
    """Owner-managed identity and capability metadata; never dispatches or grants access.

    The nine built-in IDs are seeded in a registered, non-dispatchable state. Provider,
    model, adapter, capabilities and requested scopes are descriptive metadata. Actual
    provider dispatch remains controlled by the provider factory, spend ledger, exact
    data-sharing grants, operational controls and independent feature flags.
    """

    def __init__(self, database_path: str) -> None:
        if not isinstance(database_path, str) or not database_path.strip():
            raise ValueError("database_path must be a non-empty string.")
        self.database_path = database_path
        from .config import ensure_database_directory

        ensure_database_directory(database_path)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self.database_path,
            timeout=10.0,
            isolation_level=None,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    def _initialize(self) -> None:
        with closing(self._connect()) as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS agent_registry (
                    agent_id TEXT PRIMARY KEY,
                    display_name TEXT NOT NULL,
                    role TEXT NOT NULL,
                    provider TEXT,
                    model TEXT,
                    adapter_version TEXT,
                    modalities_json TEXT NOT NULL,
                    capabilities_json TEXT NOT NULL,
                    declared_scopes_json TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (
                        status IN ('registered', 'enabled', 'paused', 'retired')
                    ),
                    version INTEGER NOT NULL CHECK (version >= 1),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    CHECK (
                        (provider IS NULL AND model IS NULL AND adapter_version IS NULL)
                        OR
                        (provider IS NOT NULL AND model IS NOT NULL AND adapter_version IS NOT NULL)
                    )
                );

                CREATE INDEX IF NOT EXISTS idx_agent_registry_status
                    ON agent_registry(status, updated_at DESC);

                CREATE TABLE IF NOT EXISTS agent_registry_events (
                    event_id TEXT PRIMARY KEY,
                    agent_id TEXT NOT NULL REFERENCES agent_registry(agent_id) ON DELETE RESTRICT,
                    sequence INTEGER NOT NULL CHECK (sequence >= 1),
                    event_type TEXT NOT NULL CHECK (
                        event_type IN (
                            'agent_registered',
                            'agent_configured',
                            'agent_enabled',
                            'agent_paused',
                            'agent_retired'
                        )
                    ),
                    actor TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    payload_sha256 TEXT NOT NULL CHECK (length(payload_sha256) = 64),
                    created_at TEXT NOT NULL,
                    UNIQUE(agent_id, sequence)
                );

                CREATE INDEX IF NOT EXISTS idx_agent_registry_events_agent
                    ON agent_registry_events(agent_id, sequence);

                CREATE TRIGGER IF NOT EXISTS agent_registry_events_no_update
                BEFORE UPDATE ON agent_registry_events
                BEGIN
                    SELECT RAISE(ABORT, 'agent registry events are append-only');
                END;

                CREATE TRIGGER IF NOT EXISTS agent_registry_events_no_delete
                BEFORE DELETE ON agent_registry_events
                BEGIN
                    SELECT RAISE(ABORT, 'agent registry events are append-only');
                END;

                CREATE TRIGGER IF NOT EXISTS agent_registry_identity_immutable
                BEFORE UPDATE OF agent_id, created_at ON agent_registry
                BEGIN
                    SELECT RAISE(ABORT, 'agent identity and creation time are immutable');
                END;
 
                CREATE TRIGGER IF NOT EXISTS agent_registry_no_delete
                BEFORE DELETE ON agent_registry
                BEGIN
                    SELECT RAISE(ABORT, 'agent registry identities cannot be deleted');
                END;
                """
            )
            connection.execute("BEGIN IMMEDIATE")
            try:
                now = _now()
                for agent_id in sorted(AGENT_IDS):
                    existing = connection.execute(
                        "SELECT 1 FROM agent_registry WHERE agent_id=?",
                        (agent_id,),
                    ).fetchone()
                    if existing is not None:
                        continue
                    display_name = agent_id.replace("_", " ").title()
                    connection.execute(
                        """
                        INSERT INTO agent_registry(
                            agent_id, display_name, role, provider, model, adapter_version,
                            modalities_json, capabilities_json, declared_scopes_json,
                            status, version, created_at, updated_at
                        ) VALUES (?, ?, ?, NULL, NULL, NULL, ?, '[]', '[]',
                                  'registered', 1, ?, ?)
                        """,
                        (
                            agent_id,
                            display_name,
                            agent_id,
                            json.dumps(["text"], separators=(",", ":")),
                            now,
                            now,
                        ),
                    )
                    self._record_event(
                        connection,
                        agent_id=agent_id,
                        event_type="agent_registered",
                        actor="system-bootstrap",
                        reason="Seeded from the built-in agent identity catalog.",
                        details={"version": 1, "provider_configured": False},
                        created_at=now,
                    )
                connection.commit()
            except Exception:
                connection.rollback()
                raise

    @staticmethod
    def _record_event(
        connection: sqlite3.Connection,
        *,
        agent_id: str,
        event_type: str,
        actor: str,
        reason: str,
        details: dict[str, Any],
        created_at: str,
    ) -> None:
        canonical = json.dumps(
            details,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        if len(canonical.encode("utf-8")) > _MAX_EVENT_JSON_BYTES:
            raise AgentRegistryError("Agent registry event exceeds its size limit.")
        sequence = connection.execute(
            "SELECT COALESCE(MAX(sequence), 0) + 1 AS next_sequence "
            "FROM agent_registry_events WHERE agent_id=?",
            (agent_id,),
        ).fetchone()["next_sequence"]
        connection.execute(
            """
            INSERT INTO agent_registry_events(
                event_id, agent_id, sequence, event_type, actor, reason,
                details_json, payload_sha256, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid.uuid4()),
                agent_id,
                sequence,
                event_type,
                actor,
                reason,
                canonical,
                hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
                created_at,
            ),
        )

    def get_agent(self, agent_id: str) -> dict[str, Any] | None:
        clean_id = _agent_id(agent_id)
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT * FROM agent_registry WHERE agent_id=?",
                (clean_id,),
            ).fetchone()
        return _profile_from_row(row)

    def list_agents(
        self,
        *,
        status: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise AgentRegistryError("limit must be an integer between 1 and 100.")
        if status is not None and (
            not isinstance(status, str) or status not in _STATUSES
        ):
            raise AgentRegistryError("status is not a supported agent state.")
        query = "SELECT * FROM agent_registry"
        parameters: tuple[Any, ...] = ()
        if status is not None:
            query += " WHERE status=?"
            parameters = (status,)
        query += " ORDER BY agent_id LIMIT ?"
        parameters += (limit,)
        with closing(self._connect()) as connection:
            rows = connection.execute(query, parameters).fetchall()
        return [_profile_from_row(row) for row in rows]

    def configure_agent(
        self,
        agent_id: str,
        *,
        display_name: str,
        role: str,
        provider: str | None,
        model: str | None,
        adapter_version: str | None,
        modalities: list[str],
        capabilities: list[str],
        declared_scopes: list[str],
        actor: str,
        reason: str,
    ) -> dict[str, Any]:
        clean_id = _agent_id(agent_id)
        clean_actor = _actor(actor)
        clean_reason = _text(reason, "reason", minimum=5, maximum=500)
        clean_name = _text(display_name, "display_name", minimum=2, maximum=100)
        clean_role = _text(role, "role", minimum=2, maximum=64)
        if not _SLUG.fullmatch(clean_role):
            raise AgentRegistryError("role must be a lowercase role identifier.")
        if provider is None and model is None and adapter_version is None:
            clean_provider = clean_model = clean_adapter = None
        elif (
            isinstance(provider, str)
            and provider in _PROVIDER_IDS
            and isinstance(model, str)
            and isinstance(adapter_version, str)
        ):
            clean_provider = provider
            clean_model = _text(model, "model", minimum=1, maximum=128)
            if not _MODEL_ID.fullmatch(clean_model):
                raise AgentRegistryError("model must be a bounded provider model identifier.")
            clean_adapter = _text(adapter_version, "adapter_version", minimum=1, maximum=64)
            if not _ADAPTER_VERSION.fullmatch(clean_adapter):
                raise AgentRegistryError("adapter_version must be a bounded version identifier.")
        else:
            raise AgentRegistryError(
                "provider, model and adapter_version must be supplied together from the supported registry."
            )
        clean_modalities = _enum_list(
            modalities, "modalities", _MODALITIES, minimum=1, maximum=5
        )
        clean_capabilities = _slug_list(capabilities, "capabilities", maximum=20)
        clean_scopes = _slug_list(declared_scopes, "declared_scopes", maximum=30)
        details = {
            "display_name": clean_name,
            "role": clean_role,
            "provider": clean_provider,
            "model": clean_model,
            "adapter_version": clean_adapter,
            "modalities": clean_modalities,
            "capabilities": clean_capabilities,
            "declared_scopes": clean_scopes,
        }
        canonical = json.dumps(
            details,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        if len(canonical.encode("utf-8")) > _MAX_EVENT_JSON_BYTES:
            raise AgentRegistryError("Agent profile exceeds its size limit.")
        now = _now()
        with closing(self._connect()) as connection:
            try:
                connection.execute("BEGIN IMMEDIATE")
                row = connection.execute(
                    "SELECT status, version FROM agent_registry WHERE agent_id=?",
                    (clean_id,),
                ).fetchone()
                if row is None:
                    raise AgentRegistryNotFound("Agent was not found.")
                if row["status"] == "retired":
                    raise AgentRegistryError("A retired agent cannot be reconfigured.")
                if row["status"] == "enabled":
                    raise AgentRegistryError(
                        "Pause the agent before changing its identity or capability metadata."
                    )
                connection.execute(
                    """
                    UPDATE agent_registry
                    SET display_name=?, role=?, provider=?, model=?, adapter_version=?,
                        modalities_json=?, capabilities_json=?, declared_scopes_json=?,
                        version=version+1, updated_at=?
                    WHERE agent_id=?
                    """,
                    (
                        clean_name,
                        clean_role,
                        clean_provider,
                        clean_model,
                        clean_adapter,
                        json.dumps(clean_modalities, separators=(",", ":")),
                        json.dumps(clean_capabilities, separators=(",", ":")),
                        json.dumps(clean_scopes, separators=(",", ":")),
                        now,
                        clean_id,
                    ),
                )
                self._record_event(
                    connection,
                    agent_id=clean_id,
                    event_type="agent_configured",
                    actor=clean_actor,
                    reason=clean_reason,
                    details={
                        "version": row["version"] + 1,
                        "profile_sha256": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
                    },
                    created_at=now,
                )
                connection.commit()
            except Exception:
                connection.rollback()
                raise
        profile = self.get_agent(clean_id)
        assert profile is not None
        return profile

    def transition_agent(
        self,
        agent_id: str,
        *,
        new_status: str,
        actor: str,
        reason: str,
    ) -> tuple[dict[str, Any], bool]:
        clean_id = _agent_id(agent_id)
        clean_actor = _actor(actor)
        clean_reason = _text(reason, "reason", minimum=5, maximum=500)
        if not isinstance(new_status, str) or new_status not in _STATUSES - {"registered"}:
            raise AgentRegistryError("new_status is not a supported target state.")
        now = _now()
        with closing(self._connect()) as connection:
            try:
                connection.execute("BEGIN IMMEDIATE")
                row = connection.execute(
                    "SELECT * FROM agent_registry WHERE agent_id=?",
                    (clean_id,),
                ).fetchone()
                if row is None:
                    raise AgentRegistryNotFound("Agent was not found.")
                current = row["status"]
                if new_status == current:
                    connection.commit()
                    profile = _profile_from_row(row)
                    assert profile is not None
                    return profile, False
                if new_status not in _TRANSITIONS[current]:
                    raise AgentRegistryError(
                        f"Transition from {current} to {new_status} is not allowed."
                    )
                if new_status == "enabled" and not all(
                    row[field] for field in ("provider", "model", "adapter_version")
                ):
                    raise AgentRegistryError(
                        "Configure provider, model and adapter_version before enabling an agent."
                    )
                connection.execute(
                    """
                    UPDATE agent_registry
                    SET status=?, version=version+1, updated_at=?
                    WHERE agent_id=?
                    """,
                    (new_status, now, clean_id),
                )
                self._record_event(
                    connection,
                    agent_id=clean_id,
                    event_type=f"agent_{new_status}",
                    actor=clean_actor,
                    reason=clean_reason,
                    details={
                        "previous_status": current,
                        "new_status": new_status,
                        "version": row["version"] + 1,
                        "runtime_routing_enabled": False,
                    },
                    created_at=now,
                )
                connection.commit()
            except Exception:
                connection.rollback()
                raise
        profile = self.get_agent(clean_id)
        assert profile is not None
        return profile, True

    def list_events(self, agent_id: str, *, limit: int = 100) -> list[dict[str, Any]]:
        clean_id = _agent_id(agent_id)
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise AgentRegistryError("limit must be an integer between 1 and 500.")
        with closing(self._connect()) as connection:
            exists = connection.execute(
                "SELECT 1 FROM agent_registry WHERE agent_id=?",
                (clean_id,),
            ).fetchone()
            if exists is None:
                raise AgentRegistryNotFound("Agent was not found.")
            rows = connection.execute(
                """
                SELECT event_id, agent_id, sequence, event_type, actor, reason,
                       details_json, payload_sha256, created_at
                FROM agent_registry_events
                WHERE agent_id=?
                ORDER BY sequence
                LIMIT ?
                """,
                (clean_id, limit),
            ).fetchall()
        events = []
        for row in rows:
            event = dict(row)
            event["details"] = json.loads(event.pop("details_json"))
            events.append(event)
        return events

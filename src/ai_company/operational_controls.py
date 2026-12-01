from __future__ import annotations

import json
import re
import sqlite3
import threading
import uuid
from contextlib import closing
from datetime import datetime, timezone
from typing import Any

from .config import ensure_database_directory

_ACTOR = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_REASON_CODES = frozenset(
    {
        "owner_requested",
        "safety_review",
        "maintenance",
        "security_incident",
        "budget_limit",
        "provider_incident",
        "operational_recovery",
    }
)
_STATE_FIELDS = (
    "worker_paused",
    "spend_paused",
    "publishing_paused",
    "emergency_stopped",
    "autonomy_paused",
)

# SQLite schema setup can race when several threads instantiate ledgers at once.
# Serialize idempotent PRAGMA/DDL setup within this process; normal writes remain
# concurrency-controlled by SQLite's BEGIN IMMEDIATE transactions.
_SCHEMA_INITIALIZATION_LOCK = threading.RLock()


class OperationalControlError(ValueError):
    """Raised when an operator-control transition is invalid or unsafe."""


def _timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _actor(value: str) -> str:
    if not isinstance(value, str) or not _ACTOR.fullmatch(value):
        raise OperationalControlError("actor must be a validated audit identifier.")
    return value


def _reason(value: str) -> str:
    if not isinstance(value, str) or value not in _REASON_CODES:
        raise OperationalControlError("reason_code is not an approved operational reason.")
    return value


def _state_json(state: dict[str, Any]) -> str:
    return json.dumps(
        state,
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def execution_control_allows(
    connection: sqlite3.Connection,
    *,
    include_autonomy: bool = False,
) -> bool:
    """Read worker/scheduler gates inside the caller's existing SQLite transaction.

    Callers use BEGIN IMMEDIATE before invoking this helper. The operational-control
    transition uses the same SQLite write lock, so a committed pause is ordered against
    a queue claim or schedule materialization rather than relying on a stale process-local
    snapshot. Missing or malformed control state fails closed.
    """
    try:
        row = connection.execute(
            """SELECT worker_paused, emergency_stopped, autonomy_paused
               FROM operational_control_state WHERE singleton_id=1"""
        ).fetchone()
    except sqlite3.Error:
        raise RuntimeError(
            "Operational control state is unavailable; execution must fail closed."
        ) from None
    if row is None:
        raise RuntimeError(
            "Operational control state is missing; execution must fail closed."
        )
    values: dict[str, bool] = {}
    fields = ("worker_paused", "emergency_stopped", "autonomy_paused")
    for index, field in enumerate(fields):
        raw = row[field] if isinstance(row, sqlite3.Row) else row[index]
        if isinstance(raw, bool) or not isinstance(raw, int) or raw not in (0, 1):
            raise RuntimeError(
                "Operational control state is corrupt; execution must fail closed."
            )
        values[field] = bool(raw)
    if values["worker_paused"] or values["emergency_stopped"]:
        return False
    if include_autonomy and values["autonomy_paused"]:
        return False
    return True


def emergency_stop_is_latched(connection: sqlite3.Connection) -> bool:
    """Fail closed when the emergency-stop latch cannot be read safely."""
    try:
        row = connection.execute(
            "SELECT emergency_stopped FROM operational_control_state WHERE singleton_id=1"
        ).fetchone()
    except sqlite3.Error:
        return True
    if row is None:
        return True
    raw = row["emergency_stopped"] if isinstance(row, sqlite3.Row) else row[0]
    if isinstance(raw, bool) or not isinstance(raw, int) or raw not in (0, 1):
        return True
    return bool(raw)


def spend_execution_allows(connection: sqlite3.Connection) -> bool:
    """Return whether a new spend reservation or provider dispatch may proceed.

    The caller must hold BEGIN IMMEDIATE on this same SQLite database. Settlement,
    cancellation of provably-unsent work, and owner reconciliation intentionally do not
    call this helper so that already-dispatched requests can still be accounted for.
    """
    try:
        row = connection.execute(
            """SELECT spend_paused, emergency_stopped
               FROM operational_control_state WHERE singleton_id=1"""
        ).fetchone()
    except sqlite3.Error:
        raise RuntimeError(
            "Operational spend control is unavailable; provider execution must fail closed."
        ) from None
    if row is None:
        raise RuntimeError(
            "Operational spend control is missing; provider execution must fail closed."
        )
    values = (row["spend_paused"], row["emergency_stopped"])
    if any(
        isinstance(value, bool) or not isinstance(value, int) or value not in (0, 1)
        for value in values
    ):
        raise RuntimeError(
            "Operational spend control is corrupt; provider execution must fail closed."
        )
    return not any(values)


class OperationalControlLedger:
    """Durable owner controls with atomic audit and execution-boundary enforcement.

    Managed worker queues, schedule materialization, spend reservations, and provider
    dispatch consult this shared state inside their SQLite write transactions. Public
    publishing remains blocked and unavailable until a separate publishing adapter exists.
    """

    def __init__(self, database_path: str) -> None:
        if not isinstance(database_path, str) or not database_path.strip():
            raise ValueError("database_path must be a non-empty string.")
        self.database_path = database_path
        ensure_database_directory(database_path)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self.database_path,
            timeout=10.0,
            isolation_level=None,
        )
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with _SCHEMA_INITIALIZATION_LOCK:
            self._initialize_locked()

    def _initialize_locked(self) -> None:
        with closing(self._connect()) as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS operational_control_state (
                    singleton_id INTEGER PRIMARY KEY CHECK (singleton_id = 1),
                    worker_paused INTEGER NOT NULL CHECK (worker_paused IN (0, 1)),
                    spend_paused INTEGER NOT NULL CHECK (spend_paused IN (0, 1)),
                    publishing_paused INTEGER NOT NULL CHECK (publishing_paused IN (0, 1)),
                    emergency_stopped INTEGER NOT NULL CHECK (emergency_stopped IN (0, 1)),
                    autonomy_paused INTEGER NOT NULL CHECK (autonomy_paused IN (0, 1)),
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS operational_control_events (
                    event_id TEXT PRIMARY KEY,
                    event_type TEXT NOT NULL CHECK (
                        event_type IN (
                            'worker_paused', 'worker_resumed',
                            'spend_paused', 'spend_resumed',
                            'publishing_paused', 'publishing_resumed',
                            'autonomy_paused', 'autonomy_resumed',
                            'emergency_stopped', 'emergency_stop_cleared'
                        )
                    ),
                    actor TEXT NOT NULL,
                    reason_code TEXT NOT NULL CHECK (
                        reason_code IN (
                            'owner_requested', 'safety_review', 'maintenance',
                            'security_incident', 'budget_limit', 'provider_incident',
                            'operational_recovery'
                        )
                    ),
                    before_state_json TEXT NOT NULL,
                    after_state_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS operational_control_events_recent_idx
                    ON operational_control_events(created_at DESC, event_id DESC);

                CREATE TRIGGER IF NOT EXISTS operational_control_events_no_update
                BEFORE UPDATE ON operational_control_events
                BEGIN
                    SELECT RAISE(ABORT, 'operational control audit events are append-only');
                END;

                CREATE TRIGGER IF NOT EXISTS operational_control_events_no_delete
                BEFORE DELETE ON operational_control_events
                BEGIN
                    SELECT RAISE(ABORT, 'operational control audit events are append-only');
                END;
                """
            )
            connection.execute(
                """
                INSERT OR IGNORE INTO operational_control_state (
                    singleton_id, worker_paused, spend_paused, publishing_paused,
                    emergency_stopped, autonomy_paused, updated_at
                ) VALUES (1, 0, 0, 1, 0, 0, ?)
                """,
                (_timestamp(),),
            )

    @staticmethod
    def _state_from_row(row: sqlite3.Row | None) -> dict[str, Any]:
        if row is None:
            raise RuntimeError("Operational control state is missing; execution must fail closed.")
        state: dict[str, Any] = {}
        for field in _STATE_FIELDS:
            raw = row[field]
            if isinstance(raw, bool) or not isinstance(raw, int) or raw not in (0, 1):
                raise RuntimeError("Operational control state is corrupt; execution must fail closed.")
            state[field] = bool(raw)
        updated_at = row["updated_at"]
        if not isinstance(updated_at, str) or not updated_at:
            raise RuntimeError("Operational control timestamp is corrupt; execution must fail closed.")
        state["updated_at"] = updated_at
        return state

    def get_state(self) -> dict[str, Any]:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT * FROM operational_control_state WHERE singleton_id=1"
            ).fetchone()
        return self._state_from_row(row)

    def list_events(self, *, limit: int = 50) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
            raise OperationalControlError("limit must be between 1 and 200.")
        with closing(self._connect()) as connection:
            rows = connection.execute(
                """
                SELECT event_id, event_type, actor, reason_code,
                       before_state_json, after_state_json, created_at
                FROM operational_control_events
                ORDER BY created_at DESC, event_id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        events: list[dict[str, Any]] = []
        for row in rows:
            try:
                before_state = json.loads(row["before_state_json"])
                after_state = json.loads(row["after_state_json"])
            except (TypeError, ValueError) as exc:
                raise RuntimeError("Operational control audit event is corrupt.") from exc
            if not isinstance(before_state, dict) or not isinstance(after_state, dict):
                raise RuntimeError("Operational control audit event is corrupt.")
            events.append(
                {
                    "event_id": row["event_id"],
                    "event_type": row["event_type"],
                    "actor": row["actor"],
                    "reason_code": row["reason_code"],
                    "before_state": before_state,
                    "after_state": after_state,
                    "created_at": row["created_at"],
                }
            )
        return events

    def _transition(
        self,
        *,
        event_type: str,
        actor: str,
        reason_code: str,
        updates: dict[str, bool],
        allow_while_emergency_stopped: bool = False,
    ) -> dict[str, Any]:
        approved_actor = _actor(actor)
        approved_reason = _reason(reason_code)
        if not updates or any(field not in _STATE_FIELDS for field in updates):
            raise OperationalControlError("Operational control transition contains an unknown field.")
        if any(not isinstance(value, bool) for value in updates.values()):
            raise OperationalControlError("Operational control flags must be boolean.")

        now = _timestamp()
        with closing(self._connect()) as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                row = connection.execute(
                    "SELECT * FROM operational_control_state WHERE singleton_id=1"
                ).fetchone()
                before = self._state_from_row(row)
                if before["emergency_stopped"] and not allow_while_emergency_stopped:
                    raise OperationalControlError(
                        "Emergency stop is latched; clear the latch before resuming any subsystem."
                    )
                after = {**before, **updates, "updated_at": now}
                connection.execute(
                    """
                    UPDATE operational_control_state
                    SET worker_paused=?, spend_paused=?, publishing_paused=?,
                        emergency_stopped=?, autonomy_paused=?, updated_at=?
                    WHERE singleton_id=1
                    """,
                    tuple(int(after[field]) for field in _STATE_FIELDS) + (now,),
                )
                connection.execute(
                    """
                    INSERT INTO operational_control_events (
                        event_id, event_type, actor, reason_code,
                        before_state_json, after_state_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        event_type,
                        approved_actor,
                        approved_reason,
                        _state_json(before),
                        _state_json(after),
                        now,
                    ),
                )
                connection.commit()
            except Exception:
                connection.rollback()
                raise
        return after

    def pause_worker(self, *, actor: str, reason_code: str = "owner_requested") -> dict[str, Any]:
        return self._transition(
            event_type="worker_paused", actor=actor, reason_code=reason_code,
            updates={"worker_paused": True},
        )

    def resume_worker(self, *, actor: str, reason_code: str = "owner_requested") -> dict[str, Any]:
        return self._transition(
            event_type="worker_resumed", actor=actor, reason_code=reason_code,
            updates={"worker_paused": False},
        )

    def pause_spend(self, *, actor: str, reason_code: str = "owner_requested") -> dict[str, Any]:
        return self._transition(
            event_type="spend_paused", actor=actor, reason_code=reason_code,
            updates={"spend_paused": True},
        )

    def resume_spend(self, *, actor: str, reason_code: str = "owner_requested") -> dict[str, Any]:
        return self._transition(
            event_type="spend_resumed", actor=actor, reason_code=reason_code,
            updates={"spend_paused": False},
        )

    def pause_publishing(self, *, actor: str, reason_code: str = "owner_requested") -> dict[str, Any]:
        return self._transition(
            event_type="publishing_paused", actor=actor, reason_code=reason_code,
            updates={"publishing_paused": True},
        )

    def resume_publishing(self, *, actor: str, reason_code: str = "owner_requested") -> dict[str, Any]:
        return self._transition(
            event_type="publishing_resumed", actor=actor, reason_code=reason_code,
            updates={"publishing_paused": False},
        )

    def pause_autonomy(self, *, actor: str, reason_code: str = "owner_requested") -> dict[str, Any]:
        return self._transition(
            event_type="autonomy_paused", actor=actor, reason_code=reason_code,
            updates={"autonomy_paused": True},
        )

    def resume_autonomy(self, *, actor: str, reason_code: str = "owner_requested") -> dict[str, Any]:
        return self._transition(
            event_type="autonomy_resumed", actor=actor, reason_code=reason_code,
            updates={"autonomy_paused": False},
        )

    def emergency_stop(
        self,
        *,
        actor: str,
        reason_code: str = "security_incident",
    ) -> dict[str, Any]:
        return self._transition(
            event_type="emergency_stopped",
            actor=actor,
            reason_code=reason_code,
            updates={
                "worker_paused": True,
                "spend_paused": True,
                "publishing_paused": True,
                "emergency_stopped": True,
                "autonomy_paused": True,
            },
            allow_while_emergency_stopped=True,
        )

    def clear_emergency_stop(
        self,
        *,
        actor: str,
        reason_code: str = "operational_recovery",
    ) -> dict[str, Any]:
        """Clear only the emergency latch; all subsystem pauses remain in place."""
        return self._transition(
            event_type="emergency_stop_cleared",
            actor=actor,
            reason_code=reason_code,
            updates={"emergency_stopped": False},
            allow_while_emergency_stopped=True,
        )

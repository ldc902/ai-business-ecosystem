from __future__ import annotations

import json
import re
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timezone
from typing import Any


_GOAL_ID = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)
_IDEMPOTENCY_KEY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_ACTOR = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_GOAL_STATES = frozenset(
    {
        "received",
        "planning",
        "planned",
        "queued",
        "in_progress",
        "owner_review",
        "accepted",
        "rejected",
        "blocked",
        "done",
        "cancelled",
    }
)
_TRANSITIONS = {
    "received": frozenset({"planning", "blocked", "cancelled"}),
    "planning": frozenset({"planned", "blocked", "cancelled"}),
    "planned": frozenset({"queued", "blocked", "cancelled"}),
    "queued": frozenset({"in_progress", "blocked", "cancelled"}),
    "in_progress": frozenset({"owner_review", "blocked", "cancelled"}),
    "owner_review": frozenset({"accepted", "rejected", "blocked"}),
    "accepted": frozenset({"done"}),
    "rejected": frozenset({"planning", "cancelled"}),
    "blocked": frozenset({"received", "planning", "cancelled"}),
    "done": frozenset(),
    "cancelled": frozenset(),
}
_MAX_JSON_BYTES = 24_000


class OwnerGoalError(ValueError):
    """An owner goal failed validation or a lifecycle rule."""


class OwnerGoalConflict(OwnerGoalError):
    """An idempotency key was reused for a different owner goal."""


class OwnerGoalNotFound(OwnerGoalError):
    """The owner goal does not exist."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _clean_text(value: Any, field: str, *, minimum: int, maximum: int) -> str:
    if not isinstance(value, str):
        raise OwnerGoalError(f"{field} must be text.")
    cleaned = value.strip()
    if not minimum <= len(cleaned) <= maximum:
        raise OwnerGoalError(f"{field} must contain {minimum}-{maximum} characters.")
    if any(ord(char) < 32 or ord(char) == 127 for char in cleaned):
        raise OwnerGoalError(f"{field} cannot contain control characters.")
    return cleaned


def _clean_constraints(values: Any) -> tuple[str, ...]:
    if isinstance(values, (str, bytes)) or not isinstance(values, (list, tuple)):
        raise OwnerGoalError("constraints must be a list of strings.")
    if len(values) > 20:
        raise OwnerGoalError("constraints cannot contain more than 20 entries.")
    cleaned = tuple(
        _clean_text(value, "constraint", minimum=1, maximum=500) for value in values
    )
    if len(set(cleaned)) != len(cleaned):
        raise OwnerGoalError("constraints cannot contain duplicates.")
    return cleaned


def _json_value(value: Any, field: str) -> str:
    try:
        encoded = json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise OwnerGoalError(f"{field} must contain JSON-compatible values.") from exc
    if len(encoded.encode("utf-8")) > _MAX_JSON_BYTES:
        raise OwnerGoalError(f"{field} exceeds the {_MAX_JSON_BYTES}-byte storage limit.")
    return encoded


def _clean_actor(value: str) -> str:
    if not isinstance(value, str) or not _ACTOR.fullmatch(value):
        raise OwnerGoalError("actor must be a validated audit identifier.")
    return value


def _goal_from_row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {
        "goal_id": row["goal_id"],
        "objective": row["objective"],
        "constraints": json.loads(row["constraints_json"]),
        "priority": row["priority"],
        "status": row["status"],
        "idempotency_key": row["idempotency_key"],
        "created_by": row["created_by"],
        "assigned_role": row["assigned_role"],
        "dependency_plan": json.loads(row["dependency_plan_json"]),
        "artifact_refs": json.loads(row["artifact_refs_json"]),
        "review_result": (
            json.loads(row["review_result_json"]) if row["review_result_json"] else None
        ),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


class OwnerGoalLedger:
    """Durable owner-command intake and append-only lifecycle audit.

    This first increment records an owner goal and its constraints. It does not
    invoke an AI provider, create a model-generated plan, execute code, write to
    GitHub, or perform any external or financial action.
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
                CREATE TABLE IF NOT EXISTS owner_goals (
                    goal_id TEXT PRIMARY KEY,
                    objective TEXT NOT NULL,
                    constraints_json TEXT NOT NULL,
                    priority INTEGER NOT NULL CHECK (priority BETWEEN 1 AND 100),
                    status TEXT NOT NULL CHECK (
                        status IN (
                            'received', 'planning', 'planned', 'queued', 'in_progress',
                            'owner_review', 'accepted', 'rejected', 'blocked', 'done',
                            'cancelled'
                        )
                    ),
                    idempotency_key TEXT NOT NULL UNIQUE,
                    created_by TEXT NOT NULL,
                    assigned_role TEXT,
                    dependency_plan_json TEXT NOT NULL,
                    artifact_refs_json TEXT NOT NULL,
                    review_result_json TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS owner_goals_status_idx
                    ON owner_goals(status, updated_at DESC);

                CREATE TABLE IF NOT EXISTS owner_goal_events (
                    event_id TEXT PRIMARY KEY,
                    goal_id TEXT NOT NULL REFERENCES owner_goals(goal_id) ON DELETE RESTRICT,
                    sequence INTEGER NOT NULL CHECK (sequence >= 1),
                    event_type TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(goal_id, sequence)
                );

                CREATE INDEX IF NOT EXISTS owner_goal_events_entity_idx
                    ON owner_goal_events(goal_id, sequence);

                CREATE TRIGGER IF NOT EXISTS owner_goal_events_no_update
                BEFORE UPDATE ON owner_goal_events
                BEGIN
                    SELECT RAISE(ABORT, 'owner goal events are append-only');
                END;

                CREATE TRIGGER IF NOT EXISTS owner_goal_events_no_delete
                BEFORE DELETE ON owner_goal_events
                BEGIN
                    SELECT RAISE(ABORT, 'owner goal events are append-only');
                END;

                CREATE TRIGGER IF NOT EXISTS owner_goals_identity_immutable
                BEFORE UPDATE OF
                    goal_id, objective, constraints_json, priority, idempotency_key,
                    created_by, created_at
                ON owner_goals
                BEGIN
                    SELECT RAISE(ABORT, 'owner goal identity is immutable');
                END;
                """
            )

    @staticmethod
    def _record_event(
        conn: sqlite3.Connection,
        *,
        goal_id: str,
        event_type: str,
        actor: str,
        details: dict[str, Any],
        created_at: str,
    ) -> None:
        encoded = _json_value(details, "event details")
        sequence = conn.execute(
            "SELECT COALESCE(MAX(sequence), 0) + 1 AS next_sequence "
            "FROM owner_goal_events WHERE goal_id=?",
            (goal_id,),
        ).fetchone()["next_sequence"]
        conn.execute(
            """
            INSERT INTO owner_goal_events(
                event_id, goal_id, sequence, event_type, actor, details_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid.uuid4()),
                goal_id,
                sequence,
                event_type,
                actor,
                encoded,
                created_at,
            ),
        )

    def create_goal(
        self,
        *,
        objective: str,
        constraints: list[str] | tuple[str, ...] = (),
        priority: int = 50,
        idempotency_key: str,
        actor: str,
    ) -> tuple[dict[str, Any], bool]:
        clean_objective = _clean_text(
            objective, "objective", minimum=10, maximum=5000
        )
        clean_constraints = _clean_constraints(constraints)
        if isinstance(priority, bool) or not isinstance(priority, int):
            raise OwnerGoalError("priority must be an integer.")
        if not 1 <= priority <= 100:
            raise OwnerGoalError("priority must be between 1 and 100.")
        if not isinstance(idempotency_key, str) or not _IDEMPOTENCY_KEY.fullmatch(
            idempotency_key
        ):
            raise OwnerGoalError("idempotency_key must be 1-128 safe ASCII characters.")
        clean_actor = _clean_actor(actor)
        constraints_json = _json_value(list(clean_constraints), "constraints")
        now = _now()
        goal_id = str(uuid.uuid4())

        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            existing = conn.execute(
                "SELECT * FROM owner_goals WHERE idempotency_key=?",
                (idempotency_key,),
            ).fetchone()
            if existing is not None:
                same_request = (
                    existing["objective"] == clean_objective
                    and existing["constraints_json"] == constraints_json
                    and existing["priority"] == priority
                    and existing["created_by"] == clean_actor
                )
                if not same_request:
                    raise OwnerGoalConflict(
                        "The idempotency key already belongs to a different owner goal."
                    )
                conn.commit()
                record = _goal_from_row(existing)
                assert record is not None
                return record, False

            conn.execute(
                """
                INSERT INTO owner_goals(
                    goal_id, objective, constraints_json, priority, status,
                    idempotency_key, created_by, assigned_role,
                    dependency_plan_json, artifact_refs_json, review_result_json,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, 'received', ?, ?, NULL, '[]', '[]', NULL, ?, ?)
                """,
                (
                    goal_id,
                    clean_objective,
                    constraints_json,
                    priority,
                    idempotency_key,
                    clean_actor,
                    now,
                    now,
                ),
            )
            self._record_event(
                conn,
                goal_id=goal_id,
                event_type="goal_received",
                actor=clean_actor,
                details={
                    "priority": priority,
                    "constraint_count": len(clean_constraints),
                },
                created_at=now,
            )
            row = conn.execute(
                "SELECT * FROM owner_goals WHERE goal_id=?", (goal_id,)
            ).fetchone()
            conn.commit()
            record = _goal_from_row(row)
            assert record is not None
            return record, True
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def get_goal(self, goal_id: str) -> dict[str, Any] | None:
        if not isinstance(goal_id, str) or not _GOAL_ID.fullmatch(goal_id):
            raise OwnerGoalError("goal_id must be a canonical UUID.")
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM owner_goals WHERE goal_id=?", (goal_id,)
            ).fetchone()
        return _goal_from_row(row)

    def list_goals(
        self,
        *,
        status: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise OwnerGoalError("limit must be between 1 and 500.")
        if status is not None and status not in _GOAL_STATES:
            raise OwnerGoalError("status is not a recognized owner-goal state.")
        query = "SELECT * FROM owner_goals"
        params: tuple[Any, ...] = ()
        if status is not None:
            query += " WHERE status=?"
            params = (status,)
        query += " ORDER BY updated_at DESC, goal_id LIMIT ?"
        params += (limit,)
        with closing(self._connect()) as conn:
            rows = conn.execute(query, params).fetchall()
        return [record for row in rows if (record := _goal_from_row(row)) is not None]

    def transition_goal(
        self,
        goal_id: str,
        *,
        new_status: str,
        actor: str,
        reason: str,
    ) -> dict[str, Any]:
        if not isinstance(goal_id, str) or not _GOAL_ID.fullmatch(goal_id):
            raise OwnerGoalError("goal_id must be a canonical UUID.")
        if new_status not in _GOAL_STATES:
            raise OwnerGoalError("new_status is not a recognized owner-goal state.")
        clean_actor = _clean_actor(actor)
        clean_reason = _clean_text(reason, "reason", minimum=5, maximum=500)
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            current = conn.execute(
                "SELECT * FROM owner_goals WHERE goal_id=?", (goal_id,)
            ).fetchone()
            if current is None:
                raise OwnerGoalNotFound("Owner goal was not found.")
            old_status = current["status"]
            if new_status not in _TRANSITIONS[old_status]:
                raise OwnerGoalError(
                    f"Owner-goal transition from {old_status} to {new_status} is not allowed."
                )
            now = _now()
            conn.execute(
                "UPDATE owner_goals SET status=?, updated_at=? WHERE goal_id=?",
                (new_status, now, goal_id),
            )
            self._record_event(
                conn,
                goal_id=goal_id,
                event_type="status_changed",
                actor=clean_actor,
                details={"from": old_status, "to": new_status, "reason": clean_reason},
                created_at=now,
            )
            row = conn.execute(
                "SELECT * FROM owner_goals WHERE goal_id=?", (goal_id,)
            ).fetchone()
            conn.commit()
            record = _goal_from_row(row)
            assert record is not None
            return record
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def list_events(self, goal_id: str, *, limit: int = 100) -> list[dict[str, Any]]:
        if not isinstance(goal_id, str) or not _GOAL_ID.fullmatch(goal_id):
            raise OwnerGoalError("goal_id must be a canonical UUID.")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise OwnerGoalError("limit must be between 1 and 500.")
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT event_id, goal_id, sequence, event_type, actor, details_json, created_at
                FROM owner_goal_events
                WHERE goal_id=?
                ORDER BY sequence
                LIMIT ?
                """,
                (goal_id, limit),
            ).fetchall()
        return [
            {
                "event_id": row["event_id"],
                "goal_id": row["goal_id"],
                "sequence": row["sequence"],
                "event_type": row["event_type"],
                "actor": row["actor"],
                "details": json.loads(row["details_json"]),
                "created_at": row["created_at"],
            }
            for row in rows
        ]

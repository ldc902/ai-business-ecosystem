from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import Column, Integer, MetaData, String, Table, insert, select, update

from .database import Database


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


_METADATA = MetaData()

_TASKS = Table(
    "tasks",
    _METADATA,
    Column("id", String, primary_key=True),
    Column("task_type", String, nullable=False),
    Column("status", String, nullable=False),
    Column("input_json", String, nullable=False),
    Column("result_json", String, nullable=True),
    Column("error_text", String, nullable=True),
    Column("created_at", String, nullable=False),
    Column("updated_at", String, nullable=False),
)

_AUDIT_EVENTS = Table(
    "audit_events",
    _METADATA,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("task_id", String, nullable=True),
    Column("event_type", String, nullable=False),
    Column("actor", String, nullable=False),
    Column("details_json", String, nullable=False),
    Column("created_at", String, nullable=False),
)


class Store:
    """Task history and audit store backed by the shared SQLAlchemy Core boundary.

    A path argument preserves the existing SQLite constructor. Passing a Database
    object allows a later application-level owner to inject one shared engine.
    Schema creation remains here temporarily and will move to Alembic in Stage 06C.
    """

    def __init__(self, database: str | Database) -> None:
        self._owns_database = not isinstance(database, Database)
        self.database = (
            Database.from_sqlite_path(database) if isinstance(database, str) else database
        )
        if not isinstance(self.database, Database):
            raise TypeError("database must be a SQLite path or Database instance.")
        self.database_path = database if isinstance(database, str) else None
        self.initialize()

    def initialize(self) -> None:
        """Create the pilot store's tables until versioned migrations are introduced."""
        _METADATA.create_all(self.database.engine)

    def create_task(self, task_type: str, payload: dict[str, Any]) -> str:
        task_id = str(uuid.uuid4())
        now = utc_now()
        with self.database.begin() as conn:
            conn.execute(
                insert(_TASKS).values(
                    id=task_id,
                    task_type=task_type,
                    status="running",
                    input_json=json.dumps(payload),
                    created_at=now,
                    updated_at=now,
                )
            )
        self.audit(task_id, "task_created", "orchestrator", {"task_type": task_type})
        return task_id

    def finish_task(self, task_id: str, result: dict[str, Any]) -> None:
        now = utc_now()
        with self.database.begin() as conn:
            conn.execute(
                update(_TASKS)
                .where(_TASKS.c.id == task_id)
                .values(
                    status="completed",
                    result_json=json.dumps(result, ensure_ascii=False),
                    updated_at=now,
                )
            )
        self.audit(task_id, "task_completed", "orchestrator", {"status": "completed"})

    def fail_task(self, task_id: str, error: str) -> None:
        now = utc_now()
        safe_error = error[:2000]
        with self.database.begin() as conn:
            conn.execute(
                update(_TASKS)
                .where(_TASKS.c.id == task_id)
                .values(status="failed", error_text=safe_error, updated_at=now)
            )
        self.audit(task_id, "task_failed", "orchestrator", {"error": error[:500]})

    def get_task(self, task_id: str) -> dict[str, Any] | None:
        with self.database.connect() as conn:
            row = (
                conn.execute(select(_TASKS).where(_TASKS.c.id == task_id))
                .mappings()
                .first()
            )
        if row is None:
            return None
        item = dict(row)
        item["input"] = json.loads(item.pop("input_json"))
        raw_result = item.pop("result_json")
        item["result"] = json.loads(raw_result) if raw_result else None
        return item

    def audit(
        self,
        task_id: str | None,
        event_type: str,
        actor: str,
        details: dict[str, Any],
    ) -> None:
        with self.database.begin() as conn:
            conn.execute(
                insert(_AUDIT_EVENTS).values(
                    task_id=task_id,
                    event_type=event_type,
                    actor=actor,
                    details_json=json.dumps(details, ensure_ascii=False),
                    created_at=utc_now(),
                )
            )

    def close(self) -> None:
        """Dispose an internally created engine without closing injected shared engines."""
        if self._owns_database:
            self.database.dispose()

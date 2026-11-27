from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import ensure_database_directory


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Store:
    def __init__(self, database_path: str) -> None:
        self.database_path = database_path
        ensure_database_directory(database_path)
        self.initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        return connection

    def initialize(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS tasks (
                    id TEXT PRIMARY KEY,
                    task_type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    input_json TEXT NOT NULL,
                    result_json TEXT,
                    error_text TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS audit_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id TEXT,
                    event_type TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    def create_task(self, task_type: str, payload: dict[str, Any]) -> str:
        task_id = str(uuid.uuid4())
        now = utc_now()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO tasks (id, task_type, status, input_json, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (task_id, task_type, "running", json.dumps(payload), now, now),
            )
        self.audit(task_id, "task_created", "orchestrator", {"task_type": task_type})
        return task_id

    def finish_task(self, task_id: str, result: dict[str, Any]) -> None:
        now = utc_now()
        with self._connect() as conn:
            conn.execute(
                "UPDATE tasks SET status='completed', result_json=?, updated_at=? WHERE id=?",
                (json.dumps(result, ensure_ascii=False), now, task_id),
            )
        self.audit(task_id, "task_completed", "orchestrator", {"status": "completed"})

    def fail_task(self, task_id: str, error: str) -> None:
        now = utc_now()
        with self._connect() as conn:
            conn.execute(
                "UPDATE tasks SET status='failed', error_text=?, updated_at=? WHERE id=?",
                (error[:2000], now, task_id),
            )
        self.audit(task_id, "task_failed", "orchestrator", {"error": error[:500]})

    def get_task(self, task_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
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
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO audit_events (task_id, event_type, actor, details_json, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (task_id, event_type, actor, json.dumps(details, ensure_ascii=False), utc_now()),
            )

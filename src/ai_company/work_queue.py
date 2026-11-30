from __future__ import annotations

import json
import re
import sqlite3
import uuid
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from .config import ensure_database_directory
from .operational_controls import emergency_stop_is_latched, execution_control_allows


_TASK_TYPE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_IDEMPOTENCY_KEY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_MAX_JSON_BYTES = 128_000
_MAX_ATTEMPTS = 5


class WorkQueueError(RuntimeError):
    """Base class for rejected or invalid queue operations."""


class IdempotencyConflict(WorkQueueError):
    """An idempotency key was reused for a different task."""


class QueueCapacityExceeded(WorkQueueError):
    """The queue already contains the maximum number of outstanding matching tasks."""


class LeaseOwnershipError(WorkQueueError):
    """A worker attempted to change work it does not currently own."""


@dataclass(frozen=True)
class WorkItem:
    id: str
    task_type: str
    idempotency_key: str
    payload: dict[str, Any]
    status: str
    attempts: int
    max_attempts: int
    available_at: str
    lease_owner: str | None
    lease_expires_at: str | None
    result: dict[str, Any] | None
    error_code: str | None
    created_at: str
    updated_at: str


def _timestamp(value: datetime | None = None) -> str:
    instant = value or datetime.now(timezone.utc)
    if instant.tzinfo is None or instant.utcoffset() is None:
        raise ValueError("Queue timestamps must be timezone-aware.")
    return instant.astimezone(timezone.utc).isoformat(timespec="microseconds")


def _json_object(value: dict[str, Any], field: str) -> str:
    if not isinstance(value, dict):
        raise ValueError(f"{field} must be a JSON object.")
    try:
        encoded = json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must contain finite JSON-compatible values.") from exc
    if len(encoded.encode("utf-8")) > _MAX_JSON_BYTES:
        raise ValueError(f"{field} exceeds the {_MAX_JSON_BYTES}-byte limit.")
    return encoded


class WorkQueue:
    """SQLite-backed queue with idempotent enqueue and atomic, expiring worker leases.

    This is a single-node durability primitive, not a distributed scheduler. Use PostgreSQL
    and a dedicated worker service before running multiple replicas or high-volume workloads.
    """

    def __init__(
        self,
        database_path: str,
        *,
        enforce_operational_controls: bool = False,
    ) -> None:
        if not isinstance(enforce_operational_controls, bool):
            raise ValueError("enforce_operational_controls must be a boolean.")
        self.database_path = database_path
        self.enforce_operational_controls = enforce_operational_controls
        ensure_database_directory(database_path)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.database_path, timeout=10.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        return conn

    def _initialize(self) -> None:
        with closing(self._connect()) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS work_items (
                    id TEXT PRIMARY KEY,
                    task_type TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL UNIQUE,
                    payload_json TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (
                        status IN ('pending', 'running', 'succeeded', 'failed', 'cancelled')
                    ),
                    attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
                    max_attempts INTEGER NOT NULL CHECK (max_attempts BETWEEN 1 AND 5),
                    available_at TEXT NOT NULL,
                    lease_owner TEXT,
                    lease_expires_at TEXT,
                    result_json TEXT,
                    error_code TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS work_items_ready_idx
                    ON work_items(status, available_at, created_at);
                CREATE INDEX IF NOT EXISTS work_items_lease_idx
                    ON work_items(status, lease_expires_at);
                """
            )

    @staticmethod
    def _from_row(row: sqlite3.Row | None) -> WorkItem | None:
        if row is None:
            return None
        item = dict(row)
        return WorkItem(
            id=item["id"],
            task_type=item["task_type"],
            idempotency_key=item["idempotency_key"],
            payload=json.loads(item["payload_json"]),
            status=item["status"],
            attempts=item["attempts"],
            max_attempts=item["max_attempts"],
            available_at=item["available_at"],
            lease_owner=item["lease_owner"],
            lease_expires_at=item["lease_expires_at"],
            result=json.loads(item["result_json"]) if item["result_json"] else None,
            error_code=item["error_code"],
            created_at=item["created_at"],
            updated_at=item["updated_at"],
        )

    def enqueue(
        self,
        task_type: str,
        payload: dict[str, Any],
        *,
        idempotency_key: str,
        max_attempts: int = 3,
        available_at: datetime | None = None,
        max_outstanding: int | None = None,
    ) -> WorkItem:
        if not isinstance(task_type, str) or not _TASK_TYPE.fullmatch(task_type):
            raise ValueError("task_type must be 1-64 lowercase letters, digits, or underscores.")
        if not isinstance(idempotency_key, str) or not _IDEMPOTENCY_KEY.fullmatch(idempotency_key):
            raise ValueError("idempotency_key must be 1-128 safe ASCII characters.")
        if isinstance(max_attempts, bool) or not isinstance(max_attempts, int):
            raise ValueError("max_attempts must be an integer.")
        if not 1 <= max_attempts <= _MAX_ATTEMPTS:
            raise ValueError(f"max_attempts must be between 1 and {_MAX_ATTEMPTS}.")
        if max_outstanding is not None and (
            isinstance(max_outstanding, bool)
            or not isinstance(max_outstanding, int)
            or not 1 <= max_outstanding <= 1000
        ):
            raise ValueError("max_outstanding must be an integer between 1 and 1000.")
        payload_json = _json_object(payload, "payload")
        now = _timestamp()
        ready_at = _timestamp(available_at) if available_at is not None else now

        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            existing = conn.execute(
                "SELECT * FROM work_items WHERE idempotency_key=?",
                (idempotency_key,),
            ).fetchone()
            if existing is not None:
                same_request = (
                    existing["task_type"] == task_type
                    and existing["payload_json"] == payload_json
                    and existing["max_attempts"] == max_attempts
                )
                if not same_request:
                    raise IdempotencyConflict(
                        "The idempotency key already belongs to a different work request."
                    )
                conn.commit()
                item = self._from_row(existing)
                assert item is not None
                return item

            if max_outstanding is not None:
                outstanding = conn.execute(
                    "SELECT COUNT(*) AS total FROM work_items "
                    "WHERE task_type=? AND status IN ('pending', 'running')",
                    (task_type,),
                ).fetchone()["total"]
                if outstanding >= max_outstanding:
                    raise QueueCapacityExceeded(
                        "The maximum number of outstanding tasks has been reached."
                    )

            work_id = str(uuid.uuid4())
            conn.execute(
                """
                INSERT INTO work_items (
                    id, task_type, idempotency_key, payload_json, status, attempts,
                    max_attempts, available_at, created_at, updated_at
                ) VALUES (?, ?, ?, ?, 'pending', 0, ?, ?, ?, ?)
                """,
                (work_id, task_type, idempotency_key, payload_json, max_attempts, ready_at, now, now),
            )
            row = conn.execute("SELECT * FROM work_items WHERE id=?", (work_id,)).fetchone()
            conn.commit()
            item = self._from_row(row)
            assert item is not None
            return item
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def emergency_stop_requested(self) -> bool:
        """Read the durable emergency latch; unreadable state is treated as stopped."""
        if not self.enforce_operational_controls:
            return False
        try:
            conn = self._connect()
        except sqlite3.Error:
            return True
        try:
            return emergency_stop_is_latched(conn)
        finally:
            conn.close()

    def claim_next(
        self,
        worker_id: str,
        *,
        lease_seconds: int = 60,
        task_types: tuple[str, ...] | list[str] | None = None,
        now: datetime | None = None,
    ) -> WorkItem | None:
        if not isinstance(worker_id, str) or not worker_id.strip() or len(worker_id) > 128:
            raise ValueError("worker_id must contain 1-128 characters.")
        if isinstance(lease_seconds, bool) or not isinstance(lease_seconds, int):
            raise ValueError("lease_seconds must be an integer.")
        if not 1 <= lease_seconds <= 3600:
            raise ValueError("lease_seconds must be between 1 and 3600.")
        allowed_types: tuple[str, ...] | None = None
        if task_types is not None:
            if isinstance(task_types, (str, bytes)):
                raise ValueError("task_types must be a sequence of task type identifiers.")
            requested_types = tuple(task_types)
            if len(requested_types) > 500:
                raise ValueError("At most 500 task types may be selected per claim.")
            if any(
                not isinstance(name, str) or not _TASK_TYPE.fullmatch(name)
                for name in requested_types
            ):
                raise ValueError("task_types contains an invalid task type.")
            allowed_types = tuple(dict.fromkeys(requested_types))
            if not allowed_types:
                return None
        instant = now or datetime.now(timezone.utc)
        current = _timestamp(instant)
        expires = _timestamp(instant + timedelta(seconds=lease_seconds))

        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            if self.enforce_operational_controls and not execution_control_allows(conn):
                conn.commit()
                return None
            expire_query = """
                UPDATE work_items
                SET status='failed', error_code='lease_expired_max_attempts',
                    lease_owner=NULL, lease_expires_at=NULL, updated_at=?
                WHERE status='running' AND lease_expires_at<=? AND attempts>=max_attempts
            """
            expire_params: tuple[Any, ...] = (current, current)
            if allowed_types is not None:
                placeholders = ",".join("?" for _ in allowed_types)
                expire_query += f" AND task_type IN ({placeholders})"
                expire_params += allowed_types
            conn.execute(expire_query, expire_params)
            query = """
                SELECT * FROM work_items
                WHERE attempts < max_attempts
                  AND (
                    (status='pending' AND available_at<=?)
                    OR (status='running' AND lease_expires_at<=?)
                  )
            """
            params: tuple[Any, ...] = (current, current)
            if allowed_types is not None:
                placeholders = ",".join("?" for _ in allowed_types)
                query += f" AND task_type IN ({placeholders})"
                params += allowed_types
            query += " ORDER BY available_at, created_at, id LIMIT 1"
            row = conn.execute(query, params).fetchone()
            if row is None:
                conn.commit()
                return None
            conn.execute(
                """
                UPDATE work_items
                SET status='running', attempts=attempts+1, lease_owner=?,
                    lease_expires_at=?, error_code=NULL, updated_at=?
                WHERE id=?
                """,
                (worker_id.strip(), expires, current, row["id"]),
            )
            claimed = conn.execute(
                "SELECT * FROM work_items WHERE id=?", (row["id"],)
            ).fetchone()
            conn.commit()
            return self._from_row(claimed)
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def renew_lease(
        self,
        work_id: str,
        worker_id: str,
        *,
        lease_seconds: int = 60,
        now: datetime | None = None,
    ) -> WorkItem:
        """Extend a current worker's lease; expired or superseded workers are fenced out."""
        if not isinstance(worker_id, str) or not worker_id.strip() or len(worker_id) > 128:
            raise ValueError("worker_id must contain 1-128 characters.")
        if isinstance(lease_seconds, bool) or not isinstance(lease_seconds, int):
            raise ValueError("lease_seconds must be an integer.")
        if not 1 <= lease_seconds <= 3600:
            raise ValueError("lease_seconds must be between 1 and 3600.")
        instant = now or datetime.now(timezone.utc)
        current = _timestamp(instant)
        expires = _timestamp(instant + timedelta(seconds=lease_seconds))

        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            cursor = conn.execute(
                """
                UPDATE work_items
                SET lease_expires_at=?, updated_at=?
                WHERE id=? AND status='running' AND lease_owner=? AND lease_expires_at>?
                """,
                (expires, current, work_id, worker_id.strip(), current),
            )
            if cursor.rowcount != 1:
                raise LeaseOwnershipError(
                    "Only the current worker may renew an unexpired lease."
                )
            row = conn.execute("SELECT * FROM work_items WHERE id=?", (work_id,)).fetchone()
            conn.commit()
            item = self._from_row(row)
            assert item is not None
            return item
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def complete(
        self,
        work_id: str,
        worker_id: str,
        result: dict[str, Any],
        *,
        now: datetime | None = None,
    ) -> WorkItem:
        result_json = _json_object(result, "result")
        current = _timestamp(now)
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            cursor = conn.execute(
                """
                UPDATE work_items
                SET status='succeeded', result_json=?, lease_owner=NULL,
                    lease_expires_at=NULL, updated_at=?
                WHERE id=? AND status='running' AND lease_owner=? AND lease_expires_at>?
                """,
                (result_json, current, work_id, worker_id, current),
            )
            if cursor.rowcount != 1:
                raise LeaseOwnershipError(
                    "Work can only be completed by its current worker before the lease expires."
                )
            row = conn.execute("SELECT * FROM work_items WHERE id=?", (work_id,)).fetchone()
            conn.commit()
            item = self._from_row(row)
            assert item is not None
            return item
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def fail(
        self,
        work_id: str,
        worker_id: str,
        error_code: str,
        *,
        retry_delay_seconds: int = 30,
        now: datetime | None = None,
    ) -> WorkItem:
        if not isinstance(error_code, str) or not re.fullmatch(r"[a-z0-9_]{1,64}", error_code):
            raise ValueError("error_code must be a short lowercase machine-readable code.")
        if isinstance(retry_delay_seconds, bool) or not isinstance(retry_delay_seconds, int):
            raise ValueError("retry_delay_seconds must be an integer.")
        if not 0 <= retry_delay_seconds <= 86_400:
            raise ValueError("retry_delay_seconds must be between 0 and 86400.")
        instant = now or datetime.now(timezone.utc)
        current = _timestamp(instant)
        retry_at = _timestamp(instant + timedelta(seconds=retry_delay_seconds))

        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                """
                SELECT attempts, max_attempts FROM work_items
                WHERE id=? AND status='running' AND lease_owner=? AND lease_expires_at>?
                """,
                (work_id, worker_id, current),
            ).fetchone()
            if row is None:
                raise LeaseOwnershipError(
                    "Work can only be failed by its current worker before the lease expires."
                )
            status = "failed" if row["attempts"] >= row["max_attempts"] else "pending"
            available = retry_at if status == "pending" else current
            conn.execute(
                """
                UPDATE work_items
                SET status=?, available_at=?, error_code=?, lease_owner=NULL,
                    lease_expires_at=NULL, updated_at=?
                WHERE id=?
                """,
                (status, available, error_code, current, work_id),
            )
            updated = conn.execute("SELECT * FROM work_items WHERE id=?", (work_id,)).fetchone()
            conn.commit()
            item = self._from_row(updated)
            assert item is not None
            return item
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def cancel(self, work_id: str) -> bool:
        """Cancel only work that has not been claimed; running side effects cannot be rolled back."""
        current = _timestamp()
        with closing(self._connect()) as conn:
            cursor = conn.execute(
                """
                UPDATE work_items
                SET status='cancelled', updated_at=?
                WHERE id=? AND status='pending'
                """,
                (current, work_id),
            )
            return cursor.rowcount == 1

    def status_counts(self) -> dict[str, int]:
        """Return an aggregate count for each queue state without loading task payloads."""
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT status, COUNT(*) AS total FROM work_items GROUP BY status"
            ).fetchall()
        counts = {
            "pending": 0,
            "running": 0,
            "succeeded": 0,
            "failed": 0,
            "cancelled": 0,
        }
        for row in rows:
            counts[row["status"]] = int(row["total"])
        return counts

    def last_updated_at(self, status: str | None = None) -> str | None:
        """Return the latest task state-change timestamp, without exposing payloads."""
        valid = {"pending", "running", "succeeded", "failed", "cancelled"}
        if status is not None and status not in valid:
            raise ValueError("status is not a recognized queue state.")
        with closing(self._connect()) as conn:
            if status is None:
                row = conn.execute("SELECT MAX(updated_at) AS timestamp FROM work_items").fetchone()
            else:
                row = conn.execute(
                    "SELECT MAX(updated_at) AS timestamp FROM work_items WHERE status=?",
                    (status,),
                ).fetchone()
        return row["timestamp"] if row is not None else None

    def get(self, work_id: str) -> WorkItem | None:
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT * FROM work_items WHERE id=?", (work_id,)).fetchone()
        return self._from_row(row)

    def list_items(self, *, limit: int = 100) -> list[WorkItem]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500.")
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT * FROM work_items ORDER BY created_at DESC, id LIMIT ?",
                (limit,),
            ).fetchall()
        return [item for row in rows if (item := self._from_row(row)) is not None]

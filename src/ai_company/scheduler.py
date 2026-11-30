from __future__ import annotations

import json
import re
import sqlite3
import uuid
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Sequence

from .config import ensure_database_directory
from .operational_controls import execution_control_allows
from .work_queue import WorkQueue


_SCHEDULE_ID = re.compile(r"^[a-z][a-z0-9_-]{0,47}$")
_TASK_TYPE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_MAX_JSON_BYTES = 128_000
_MIN_INTERVAL_SECONDS = 60
_MAX_INTERVAL_SECONDS = 31 * 24 * 60 * 60
_MAX_ATTEMPTS = 5


class SchedulerError(RuntimeError):
    """Base class for scheduler validation or persistence failures."""


class ScheduleConflict(SchedulerError):
    """A schedule identifier already exists with a different immutable definition."""


@dataclass(frozen=True)
class ScheduledJob:
    schedule_id: str
    task_type: str
    payload: dict[str, Any]
    interval_seconds: int
    max_attempts: int
    enabled: bool
    next_run_at: str
    last_enqueued_at: str | None
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class ScheduledOccurrence:
    schedule_id: str
    work_id: str
    idempotency_key: str
    scheduled_for: str
    skipped_occurrences: int
    created: bool


def _timestamp(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Scheduler timestamps must be timezone-aware.")
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds")


def _parse_timestamp(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("Stored scheduler timestamps must be timezone-aware.")
    return parsed.astimezone(timezone.utc)


def _encode_payload(payload: dict[str, Any]) -> str:
    if not isinstance(payload, dict):
        raise ValueError("payload must be a JSON object.")
    try:
        encoded = json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise ValueError("payload must contain finite JSON-compatible values.") from exc
    if len(encoded.encode("utf-8")) > _MAX_JSON_BYTES:
        raise ValueError(f"payload exceeds the {_MAX_JSON_BYTES}-byte limit.")
    return encoded


class DurableScheduler:
    """Persist recurring internal jobs and atomically materialize due queue occurrences.

    Schedules use fixed UTC intervals rather than cron expressions. When polling is late,
    older missed occurrences are coalesced into the latest due occurrence; the scheduler
    never emits a burst of historical work. Schedule definitions are immutable by ID.
    """

    def __init__(
        self,
        queue: WorkQueue,
        *,
        allowed_task_types: Sequence[str],
    ) -> None:
        if not isinstance(queue, WorkQueue):
            raise TypeError("queue must be a WorkQueue.")
        if isinstance(allowed_task_types, (str, bytes)):
            raise ValueError("allowed_task_types must be a sequence of task type identifiers.")
        allowed = tuple(allowed_task_types)
        if any(
            not isinstance(task_type, str) or not _TASK_TYPE.fullmatch(task_type)
            for task_type in allowed
        ):
            raise ValueError("allowed_task_types contains an invalid task type.")
        self.queue = queue
        self.database_path = queue.database_path
        self.allowed_task_types = frozenset(allowed)
        ensure_database_directory(self.database_path)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(
            self.database_path,
            timeout=10.0,
            isolation_level=None,
        )
        conn.row_factory = sqlite3.Row
        return conn

    def _initialize(self) -> None:
        with closing(self._connect()) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS scheduled_jobs (
                    schedule_id TEXT PRIMARY KEY,
                    task_type TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    interval_seconds INTEGER NOT NULL CHECK (
                        interval_seconds BETWEEN 60 AND 2678400
                    ),
                    max_attempts INTEGER NOT NULL CHECK (max_attempts BETWEEN 1 AND 5),
                    enabled INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0, 1)),
                    next_run_at TEXT NOT NULL,
                    last_enqueued_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS scheduled_jobs_due_idx
                ON scheduled_jobs(enabled, next_run_at, schedule_id)
                """
            )

    @staticmethod
    def _from_row(row: sqlite3.Row | None) -> ScheduledJob | None:
        if row is None:
            return None
        item = dict(row)
        return ScheduledJob(
            schedule_id=item["schedule_id"],
            task_type=item["task_type"],
            payload=json.loads(item["payload_json"]),
            interval_seconds=int(item["interval_seconds"]),
            max_attempts=int(item["max_attempts"]),
            enabled=bool(item["enabled"]),
            next_run_at=item["next_run_at"],
            last_enqueued_at=item["last_enqueued_at"],
            created_at=item["created_at"],
            updated_at=item["updated_at"],
        )

    def create_schedule(
        self,
        schedule_id: str,
        task_type: str,
        payload: dict[str, Any],
        *,
        interval_seconds: int,
        max_attempts: int = 1,
        start_at: datetime | None = None,
        now: datetime | None = None,
    ) -> ScheduledJob:
        """Create an immutable recurring schedule; repeating the same definition is safe."""
        if not isinstance(schedule_id, str) or not _SCHEDULE_ID.fullmatch(schedule_id):
            raise ValueError("schedule_id must be 1-48 lowercase letters, digits, '_' or '-'.")
        if not isinstance(task_type, str) or not _TASK_TYPE.fullmatch(task_type):
            raise ValueError("task_type must be a valid lowercase task identifier.")
        if task_type not in self.allowed_task_types:
            raise ValueError("task_type is not registered in the scheduler's allowlist.")
        if isinstance(interval_seconds, bool) or not isinstance(interval_seconds, int):
            raise ValueError("interval_seconds must be an integer.")
        if not _MIN_INTERVAL_SECONDS <= interval_seconds <= _MAX_INTERVAL_SECONDS:
            raise ValueError(
                f"interval_seconds must be between {_MIN_INTERVAL_SECONDS} and "
                f"{_MAX_INTERVAL_SECONDS}."
            )
        if isinstance(max_attempts, bool) or not isinstance(max_attempts, int):
            raise ValueError("max_attempts must be an integer.")
        if not 1 <= max_attempts <= _MAX_ATTEMPTS:
            raise ValueError(f"max_attempts must be between 1 and {_MAX_ATTEMPTS}.")
        payload_json = _encode_payload(payload)
        instant = now or datetime.now(timezone.utc)
        current = _timestamp(instant)
        first_run = _timestamp(
            start_at if start_at is not None else instant + timedelta(seconds=interval_seconds)
        )

        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            existing = conn.execute(
                "SELECT * FROM scheduled_jobs WHERE schedule_id=?",
                (schedule_id,),
            ).fetchone()
            if existing is not None:
                same_definition = (
                    existing["task_type"] == task_type
                    and existing["payload_json"] == payload_json
                    and existing["interval_seconds"] == interval_seconds
                    and existing["max_attempts"] == max_attempts
                )
                if not same_definition:
                    raise ScheduleConflict(
                        "The schedule ID already belongs to a different immutable definition."
                    )
                conn.commit()
                job = self._from_row(existing)
                assert job is not None
                return job

            conn.execute(
                """
                INSERT INTO scheduled_jobs (
                    schedule_id, task_type, payload_json, interval_seconds, max_attempts,
                    enabled, next_run_at, last_enqueued_at, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, 1, ?, NULL, ?, ?)
                """,
                (
                    schedule_id,
                    task_type,
                    payload_json,
                    interval_seconds,
                    max_attempts,
                    first_run,
                    current,
                    current,
                ),
            )
            row = conn.execute(
                "SELECT * FROM scheduled_jobs WHERE schedule_id=?",
                (schedule_id,),
            ).fetchone()
            conn.commit()
            job = self._from_row(row)
            assert job is not None
            return job
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def get_schedule(self, schedule_id: str) -> ScheduledJob | None:
        if not isinstance(schedule_id, str) or not _SCHEDULE_ID.fullmatch(schedule_id):
            raise ValueError("schedule_id is invalid.")
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM scheduled_jobs WHERE schedule_id=?",
                (schedule_id,),
            ).fetchone()
        return self._from_row(row)

    def list_schedules(self, *, limit: int = 100) -> list[ScheduledJob]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500.")
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT * FROM scheduled_jobs
                ORDER BY next_run_at, schedule_id
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [job for row in rows if (job := self._from_row(row)) is not None]

    def disable_schedule(self, schedule_id: str) -> bool:
        if not isinstance(schedule_id, str) or not _SCHEDULE_ID.fullmatch(schedule_id):
            raise ValueError("schedule_id is invalid.")
        current = _timestamp(datetime.now(timezone.utc))
        with closing(self._connect()) as conn:
            cursor = conn.execute(
                """
                UPDATE scheduled_jobs
                SET enabled=0, updated_at=?
                WHERE schedule_id=? AND enabled=1
                """,
                (current, schedule_id),
            )
            return cursor.rowcount == 1

    def enable_schedule(
        self,
        schedule_id: str,
        *,
        now: datetime | None = None,
    ) -> bool:
        """Resume from one full interval after now; do not replay disabled occurrences."""
        if not isinstance(schedule_id, str) or not _SCHEDULE_ID.fullmatch(schedule_id):
            raise ValueError("schedule_id is invalid.")
        instant = now or datetime.now(timezone.utc)
        current = _timestamp(instant)
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT interval_seconds, enabled FROM scheduled_jobs WHERE schedule_id=?",
                (schedule_id,),
            ).fetchone()
            if row is None or bool(row["enabled"]):
                conn.commit()
                return False
            next_run = _timestamp(
                instant + timedelta(seconds=int(row["interval_seconds"]))
            )
            conn.execute(
                """
                UPDATE scheduled_jobs
                SET enabled=1, next_run_at=?, updated_at=?
                WHERE schedule_id=? AND enabled=0
                """,
                (next_run, current, schedule_id),
            )
            conn.commit()
            return True
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def enqueue_due(
        self,
        *,
        now: datetime | None = None,
        limit: int = 25,
    ) -> list[ScheduledOccurrence]:
        """Atomically enqueue at most one coalesced occurrence per due schedule.

        The scheduled_jobs cursor and work_items insert share one BEGIN IMMEDIATE
        transaction. Concurrent scheduler processes therefore cannot duplicate or skip
        an occurrence. Idempotency keys are deterministic for each scheduled occurrence.
        """
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100.")
        instant = now or datetime.now(timezone.utc)
        current = _timestamp(instant)
        occurrences: list[ScheduledOccurrence] = []
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            if (
                self.queue.enforce_operational_controls
                and not execution_control_allows(conn, include_autonomy=True)
            ):
                conn.commit()
                return []
            due = conn.execute(
                """
                SELECT * FROM scheduled_jobs
                WHERE enabled=1 AND next_run_at<=?
                ORDER BY next_run_at, schedule_id
                LIMIT ?
                """,
                (current, limit),
            ).fetchall()

            for row in due:
                interval = int(row["interval_seconds"])
                first_due = _parse_timestamp(row["next_run_at"])
                elapsed_seconds = max(0.0, (instant.astimezone(timezone.utc) - first_due).total_seconds())
                skipped = int(elapsed_seconds // interval)
                scheduled_for = first_due + timedelta(seconds=skipped * interval)
                next_run = scheduled_for + timedelta(seconds=interval)
                scheduled_for_text = _timestamp(scheduled_for)
                next_run_text = _timestamp(next_run)
                key_timestamp = scheduled_for.strftime("%Y%m%dT%H%M%S%fZ")
                idempotency_key = f"schedule:{row['schedule_id']}:{key_timestamp}"

                existing = conn.execute(
                    "SELECT * FROM work_items WHERE idempotency_key=?",
                    (idempotency_key,),
                ).fetchone()
                created = existing is None
                if existing is not None:
                    same_work = (
                        existing["task_type"] == row["task_type"]
                        and existing["payload_json"] == row["payload_json"]
                        and existing["max_attempts"] == row["max_attempts"]
                    )
                    if not same_work:
                        raise ScheduleConflict(
                            "A scheduled occurrence idempotency key belongs to different work."
                        )
                    work_id = existing["id"]
                else:
                    work_id = str(uuid.uuid4())
                    conn.execute(
                        """
                        INSERT INTO work_items (
                            id, task_type, idempotency_key, payload_json, status,
                            attempts, max_attempts, available_at, lease_owner,
                            lease_expires_at, result_json, error_code, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, 'pending', 0, ?, ?, NULL, NULL, NULL, NULL, ?, ?)
                        """,
                        (
                            work_id,
                            row["task_type"],
                            idempotency_key,
                            row["payload_json"],
                            row["max_attempts"],
                            current,
                            current,
                            current,
                        ),
                    )

                conn.execute(
                    """
                    UPDATE scheduled_jobs
                    SET next_run_at=?, last_enqueued_at=?, updated_at=?
                    WHERE schedule_id=? AND enabled=1 AND next_run_at=?
                    """,
                    (
                        next_run_text,
                        scheduled_for_text,
                        current,
                        row["schedule_id"],
                        row["next_run_at"],
                    ),
                )
                occurrences.append(
                    ScheduledOccurrence(
                        schedule_id=row["schedule_id"],
                        work_id=work_id,
                        idempotency_key=idempotency_key,
                        scheduled_for=scheduled_for_text,
                        skipped_occurrences=skipped,
                        created=created,
                    )
                )

            conn.commit()
            return occurrences
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

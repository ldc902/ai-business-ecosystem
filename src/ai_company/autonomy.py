from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import uuid
from contextlib import closing
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any, Sequence

from .config import ensure_database_directory

_CYCLE_KEY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_ACTOR = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_MAX_RESULT_BYTES = 32_000
_FRESH_EVIDENCE_DAYS = 14


class AutonomyError(ValueError):
    """Raised when an autonomy control or cycle request is invalid."""


@dataclass(frozen=True)
class AutonomyCycle:
    cycle_id: str
    cycle_key: str
    status: str
    started_at: str
    completed_at: str
    recommendation: str
    reason_codes: tuple[str, ...]
    evidence_count: int
    fresh_evidence_count: int
    source_host_count: int
    claim_count: int
    disputed_claim_count: int
    stale_claim_count: int
    unsubstantiated_claim_count: int
    pending_queue_count: int
    enabled_schedule_count: int
    result: dict[str, Any]


def _timestamp(value: datetime | None = None) -> str:
    instant = value or datetime.now(timezone.utc)
    if instant.tzinfo is None or instant.utcoffset() is None:
        raise ValueError("Autonomy timestamps must be timezone-aware.")
    return instant.astimezone(timezone.utc).isoformat(timespec="microseconds")


def _actor(value: str) -> str:
    if not isinstance(value, str) or not _ACTOR.fullmatch(value):
        raise AutonomyError("actor must be a validated audit identifier.")
    return value


def _nonnegative_count(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise AutonomyError(f"{field} must be a non-negative integer.")
    return value


def _cycle_from_row(row: sqlite3.Row | None) -> AutonomyCycle | None:
    if row is None:
        return None
    encoded = row["result_json"].encode("utf-8")
    if hashlib.sha256(encoded).hexdigest() != row["result_sha256"]:
        raise RuntimeError("Stored autonomy cycle integrity check failed.")
    payload = json.loads(row["result_json"])
    if not isinstance(payload, dict):
        raise RuntimeError("Stored autonomy cycle result is invalid.")
    return AutonomyCycle(
        cycle_id=row["cycle_id"],
        cycle_key=row["cycle_key"],
        status=row["status"],
        started_at=row["started_at"],
        completed_at=row["completed_at"],
        recommendation=row["recommendation"],
        reason_codes=tuple(json.loads(row["reason_codes_json"])),
        evidence_count=int(row["evidence_count"]),
        fresh_evidence_count=int(row["fresh_evidence_count"]),
        source_host_count=int(row["source_host_count"]),
        claim_count=int(row["claim_count"]),
        disputed_claim_count=int(row["disputed_claim_count"]),
        stale_claim_count=int(row["stale_claim_count"]),
        unsubstantiated_claim_count=int(row["unsubstantiated_claim_count"]),
        pending_queue_count=int(row["pending_queue_count"]),
        enabled_schedule_count=int(row["enabled_schedule_count"]),
        result=payload,
    )


class AutonomyController:
    """Durable, fail-closed control plane for bounded internal autonomous cycles.

    A cycle may inspect aggregate queue, schedule, public-evidence and claim-ledger metadata.
    It does not call model providers, create claims, contact people, publish, or execute writes.
    Owner pause/resume operations are separate from the worker capability.
    """

    def __init__(self, database_path: str) -> None:
        if not isinstance(database_path, str) or not database_path.strip():
            raise ValueError("database_path must be a non-empty string.")
        self.database_path = database_path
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
                CREATE TABLE IF NOT EXISTS autonomy_control (
                    singleton_id INTEGER PRIMARY KEY CHECK (singleton_id = 1),
                    enabled INTEGER NOT NULL CHECK (enabled IN (0, 1)),
                    paused INTEGER NOT NULL CHECK (paused IN (0, 1)),
                    pause_reason TEXT,
                    paused_by TEXT,
                    paused_at TEXT,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS autonomy_cycles (
                    cycle_id TEXT PRIMARY KEY,
                    cycle_key TEXT NOT NULL UNIQUE,
                    status TEXT NOT NULL CHECK (status IN ('completed', 'skipped')),
                    started_at TEXT NOT NULL,
                    completed_at TEXT NOT NULL,
                    recommendation TEXT NOT NULL,
                    reason_codes_json TEXT NOT NULL,
                    evidence_count INTEGER NOT NULL CHECK (evidence_count >= 0),
                    fresh_evidence_count INTEGER NOT NULL CHECK (fresh_evidence_count >= 0),
                    source_host_count INTEGER NOT NULL CHECK (source_host_count >= 0),
                    claim_count INTEGER NOT NULL CHECK (claim_count >= 0),
                    disputed_claim_count INTEGER NOT NULL CHECK (disputed_claim_count >= 0),
                    stale_claim_count INTEGER NOT NULL CHECK (stale_claim_count >= 0),
                    unsubstantiated_claim_count INTEGER NOT NULL CHECK (unsubstantiated_claim_count >= 0),
                    pending_queue_count INTEGER NOT NULL CHECK (pending_queue_count >= 0),
                    enabled_schedule_count INTEGER NOT NULL CHECK (enabled_schedule_count >= 0),
                    result_json TEXT NOT NULL,
                    result_sha256 TEXT NOT NULL CHECK (length(result_sha256) = 64)
                );

                CREATE INDEX IF NOT EXISTS autonomy_cycles_recent_idx
                    ON autonomy_cycles(completed_at DESC, cycle_id);

                CREATE TABLE IF NOT EXISTS autonomy_control_events (
                    event_id TEXT PRIMARY KEY,
                    event_type TEXT NOT NULL CHECK (event_type IN ('paused', 'resumed')),
                    actor TEXT NOT NULL,
                    reason TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS autonomy_control_events_recent_idx
                    ON autonomy_control_events(created_at DESC, event_id);

                """
            )
            now = _timestamp()
            conn.execute(
                """
                INSERT OR IGNORE INTO autonomy_control (
                    singleton_id, enabled, paused, pause_reason, paused_by,
                    paused_at, updated_at
                ) VALUES (1, 1, 0, NULL, NULL, NULL, ?)
                """,
                (now,),
            )

    def _control_row(self, conn: sqlite3.Connection) -> sqlite3.Row:
        row = conn.execute(
            "SELECT * FROM autonomy_control WHERE singleton_id=1"
        ).fetchone()
        if row is None:
            raise RuntimeError("Autonomy control record is missing.")
        return row

    def pause(self, *, actor: str, reason: str = "owner_requested") -> dict[str, Any]:
        approved_actor = _actor(actor)
        if reason not in {"owner_requested", "safety_review", "maintenance"}:
            raise AutonomyError("reason must be owner_requested, safety_review, or maintenance.")
        now = _timestamp()
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """
                UPDATE autonomy_control
                SET paused=1, pause_reason=?, paused_by=?, paused_at=?, updated_at=?
                WHERE singleton_id=1
                """,
                (reason, approved_actor, now, now),
            )
            conn.execute(
                "INSERT INTO autonomy_control_events(event_id, event_type, actor, reason, created_at) VALUES (?, 'paused', ?, ?, ?)",
                (str(uuid.uuid4()), approved_actor, reason, now),
            )
            row = self._control_row(conn)
            conn.commit()
        return self._control_payload(row)

    def resume(self, *, actor: str) -> dict[str, Any]:
        approved_actor = _actor(actor)
        now = _timestamp()
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """
                UPDATE autonomy_control
                SET paused=0, pause_reason=NULL, paused_by=?, paused_at=NULL, updated_at=?
                WHERE singleton_id=1
                """,
                (approved_actor, now),
            )
            conn.execute(
                "INSERT INTO autonomy_control_events(event_id, event_type, actor, reason, created_at) VALUES (?, 'resumed', ?, NULL, ?)",
                (str(uuid.uuid4()), approved_actor, now),
            )
            row = self._control_row(conn)
            conn.commit()
        return self._control_payload(row)

    @staticmethod
    def _control_payload(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "enabled": bool(row["enabled"]),
            "paused": bool(row["paused"]),
            "state": "paused" if row["paused"] else ("enabled" if row["enabled"] else "disabled"),
            "pause_reason": row["pause_reason"],
            "last_control_actor": row["paused_by"],
            "paused_at": row["paused_at"],
            "updated_at": row["updated_at"],
        }

    def list_control_events(self, *, limit: int = 50) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise AutonomyError("limit must be between 1 and 100.")
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT event_id, event_type, actor, reason, created_at
                FROM autonomy_control_events
                ORDER BY created_at DESC, event_id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def is_active(self) -> bool:
        """Return whether a new cycle may inspect its read-only inputs."""
        with closing(self._connect()) as conn:
            row = self._control_row(conn)
        return bool(row["enabled"]) and not bool(row["paused"])

    def status(self) -> dict[str, Any]:
        with closing(self._connect()) as conn:
            control = self._control_row(conn)
            latest_row = conn.execute(
                "SELECT * FROM autonomy_cycles ORDER BY completed_at DESC, cycle_id DESC LIMIT 1"
            ).fetchone()
            cycle_count = int(
                conn.execute("SELECT COUNT(*) FROM autonomy_cycles").fetchone()[0]
            )
        latest = _cycle_from_row(latest_row)
        return {
            **self._control_payload(control),
            "cycle_count": cycle_count,
            "latest_cycle": self._cycle_payload(latest) if latest is not None else None,
            "provider_calls_performed_by_cycle": 0,
            "external_actions_performed_by_cycle": 0,
        }

    @staticmethod
    def _cycle_payload(cycle: AutonomyCycle) -> dict[str, Any]:
        return {
            "cycle_id": cycle.cycle_id,
            "cycle_key": cycle.cycle_key,
            "status": cycle.status,
            "started_at": cycle.started_at,
            "completed_at": cycle.completed_at,
            "recommendation": cycle.recommendation,
            "reason_codes": list(cycle.reason_codes),
            "evidence_count": cycle.evidence_count,
            "fresh_evidence_count": cycle.fresh_evidence_count,
            "source_host_count": cycle.source_host_count,
            "claim_count": cycle.claim_count,
            "disputed_claim_count": cycle.disputed_claim_count,
            "stale_claim_count": cycle.stale_claim_count,
            "unsubstantiated_claim_count": cycle.unsubstantiated_claim_count,
            "pending_queue_count": cycle.pending_queue_count,
            "enabled_schedule_count": cycle.enabled_schedule_count,
            "result": cycle.result,
        }

    def list_recent_cycles(self, *, limit: int = 20) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise AutonomyError("limit must be between 1 and 100.")
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT * FROM autonomy_cycles
                ORDER BY completed_at DESC, cycle_id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            payload
            for row in rows
            if (cycle := _cycle_from_row(row)) is not None
            for payload in [self._cycle_payload(cycle)]
        ]

    def run_cycle(
        self,
        *,
        cycle_key: str,
        evidence_records: Sequence[Any],
        claims: Sequence[Any],
        queue_status: dict[str, int],
        schedules: Sequence[Any],
        now: datetime | None = None,
    ) -> dict[str, Any]:
        """Persist one deterministic daily decision snapshot; duplicate keys are harmless."""
        if not isinstance(cycle_key, str) or not _CYCLE_KEY.fullmatch(cycle_key):
            raise AutonomyError("cycle_key must use YYYY-MM-DD.")
        try:
            if date.fromisoformat(cycle_key).isoformat() != cycle_key:
                raise ValueError
        except ValueError:
            raise AutonomyError("cycle_key must be a valid calendar date.") from None
        if isinstance(evidence_records, (str, bytes)) or not isinstance(evidence_records, Sequence):
            raise AutonomyError("evidence_records must be a sequence.")
        if isinstance(claims, (str, bytes)) or not isinstance(claims, Sequence):
            raise AutonomyError("claims must be a sequence.")
        if not isinstance(queue_status, dict):
            raise AutonomyError("queue_status must be an object.")
        if isinstance(schedules, (str, bytes)) or not isinstance(schedules, Sequence):
            raise AutonomyError("schedules must be a sequence.")
        instant = now or datetime.now(timezone.utc)
        started_at = _timestamp(instant)

        evidence_count = len(evidence_records)
        fresh_count = 0
        hosts: set[str] = set()
        latest_evidence_at: str | None = None
        for record in evidence_records:
            trust = getattr(record, "trust_label", None)
            status_code = getattr(record, "status_code", None)
            retrieved_at = getattr(record, "retrieved_at", None)
            host = getattr(record, "source_host", None)
            if trust != "untrusted_external_data" or status_code != 200:
                continue
            if isinstance(host, str) and host:
                hosts.add(host)
            if not isinstance(retrieved_at, str):
                continue
            try:
                retrieved = datetime.fromisoformat(retrieved_at)
                if retrieved.tzinfo is None or retrieved.utcoffset() is None:
                    continue
                age = (instant.astimezone(timezone.utc) - retrieved.astimezone(timezone.utc))
                if timedelta(0) <= age <= timedelta(days=_FRESH_EVIDENCE_DAYS):
                    fresh_count += 1
                if latest_evidence_at is None or retrieved_at > latest_evidence_at:
                    latest_evidence_at = retrieved_at
            except ValueError:
                continue

        claim_count = len(claims)
        disputed = sum(1 for claim in claims if getattr(claim, "status", None) == "disputed")
        stale = sum(1 for claim in claims if getattr(claim, "status", None) == "stale")
        unsubstantiated = sum(
            1 for claim in claims if getattr(claim, "status", None) == "unsubstantiated"
        )
        pending_count = sum(
            _nonnegative_count(queue_status.get(name, 0), f"queue_status.{name}")
            for name in ("pending", "running")
        )
        enabled_schedules = sum(1 for schedule in schedules if bool(getattr(schedule, "enabled", False)))

        if disputed:
            recommendation = "human_review_disputed_claims"
            reasons = ["fresh_or_recorded_contradictory_evidence_exists"]
        elif stale or unsubstantiated:
            recommendation = "review_stale_or_unsubstantiated_claims"
            reasons = ["claim_ledger_contains_unresolved_records"]
        elif evidence_count == 0:
            recommendation = "await_scheduled_public_source_refresh"
            reasons = ["no_public_source_snapshots_stored"]
        elif fresh_count:
            recommendation = "triage_recent_public_evidence"
            reasons = ["recent_public_evidence_is_available"]
        else:
            recommendation = "monitor_scheduled_sources"
            reasons = ["no_recent_public_evidence_in_snapshot_window"]

        result = {
            "operating_mode": "read_only_internal",
            "recommendation": recommendation,
            "reason_codes": reasons,
            "evidence": {
                "snapshot_count": evidence_count,
                "fresh_snapshot_count_14d": fresh_count,
                "source_host_count": len(hosts),
                "latest_retrieved_at": latest_evidence_at,
                "full_source_text_forwarded_to_provider": False,
            },
            "claims": {
                "assessed_count": claim_count,
                "disputed_count": disputed,
                "stale_count": stale,
                "unsubstantiated_count": unsubstantiated,
                "source_supported_is_not_truth_verified": True,
            },
            "operations": {
                "pending_and_running_queue_items": pending_count,
                "enabled_schedules": enabled_schedules,
            },
            "guardrails": {
                "provider_calls": 0,
                "external_writes": 0,
                "financial_actions": 0,
                "customer_contact": 0,
                "claims_created_or_modified": 0,
            },
            "human_only_gates": [
                "customer_interviews_and_buying_commitments",
                "provider_billing_and_data_sharing_approval",
                "publishing_contracts_identity_and_financial_actions",
            ],
            "note": (
                "This is a deterministic operational snapshot, not a market conclusion. "
                "Public source references do not prove customer demand or account-specific outcomes."
            ),
        }
        encoded = json.dumps(
            result,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        if len(encoded.encode("utf-8")) > _MAX_RESULT_BYTES:
            raise AutonomyError("cycle result exceeds the 32,000-byte limit.")
        digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
        completed_at = _timestamp(instant)
        cycle_id = str(uuid.uuid4())
        status = "completed"

        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            existing = conn.execute(
                "SELECT * FROM autonomy_cycles WHERE cycle_key=?",
                (cycle_key,),
            ).fetchone()
            if existing is not None:
                conn.commit()
                saved = _cycle_from_row(existing)
                assert saved is not None
                return self._cycle_payload(saved)

            control = self._control_row(conn)
            if not bool(control["enabled"]) or bool(control["paused"]):
                status = "skipped"
                result = {
                    "operating_mode": "paused_or_disabled",
                    "recommendation": "no_work_executed",
                    "guardrails": {
                        "provider_calls": 0,
                        "external_writes": 0,
                        "financial_actions": 0,
                        "customer_contact": 0,
                    },
                    "note": "The owner has disabled or paused autonomous cycles.",
                }
                recommendation = "no_work_executed"
                reasons = ["autonomy_paused_or_disabled"]
                encoded = json.dumps(result, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
                digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
                evidence_count = fresh_count = claim_count = disputed = stale = unsubstantiated = pending_count = enabled_schedules = 0
                hosts.clear()
            conn.execute(
                """
                INSERT INTO autonomy_cycles (
                    cycle_id, cycle_key, status, started_at, completed_at, recommendation,
                    reason_codes_json, evidence_count, fresh_evidence_count, source_host_count,
                    claim_count, disputed_claim_count, stale_claim_count,
                    unsubstantiated_claim_count, pending_queue_count, enabled_schedule_count,
                    result_json, result_sha256
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cycle_id,
                    cycle_key,
                    status,
                    started_at,
                    completed_at,
                    recommendation,
                    json.dumps(reasons, separators=(",", ":")),
                    evidence_count,
                    fresh_count,
                    len(hosts),
                    claim_count,
                    disputed,
                    stale,
                    unsubstantiated,
                    pending_count,
                    enabled_schedules,
                    encoded,
                    digest,
                ),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        saved = self.get_cycle(cycle_key)
        assert saved is not None
        return self._cycle_payload(saved)

    def get_cycle(self, cycle_key: str) -> AutonomyCycle | None:
        if not isinstance(cycle_key, str) or not _CYCLE_KEY.fullmatch(cycle_key):
            raise AutonomyError("cycle_key is invalid.")
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM autonomy_cycles WHERE cycle_key=?",
                (cycle_key,),
            ).fetchone()
        return _cycle_from_row(row)

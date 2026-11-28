from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any


_EVENT_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$")
_IDEMPOTENCY_KEY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_CODE = re.compile(r"^[a-z][a-z0-9_]{0,47}$")
_REVIEWER_CODE = re.compile(r"^[A-Z0-9][A-Z0-9_-]{1,31}$")
_REQUIRED_FIELDS = {"event_id", "idempotency_key", "category", "summary_code", "received_at"}
_CATEGORIES = {"sales", "support", "general"}
_MAX_ATTEMPTS = 5


class WorkflowStatus(str, Enum):
    QUEUED = "queued"
    RETRY_WAIT = "retry_wait"
    AWAITING_APPROVAL = "awaiting_approval"
    APPROVED = "approved"
    SIMULATED_COMPLETED = "simulated_completed"
    EXCEPTION = "exception"
    FAILED = "failed"
    HELD = "held"


class SimulationOutcome(str, Enum):
    SUCCESS = "success"
    TIMEOUT = "timeout"
    TRANSIENT_FAILURE = "transient_failure"
    PERMISSION_DENIED = "permission_denied"
    MALFORMED_RESPONSE = "malformed_response"


class WorkflowError(RuntimeError):
    """Base class for invalid workflow operations."""


class WorkflowTransitionError(WorkflowError):
    """The requested transition is not valid for the current item state."""


class WorkflowNotReadyError(WorkflowError):
    """A retry was requested before its deterministic due time."""


@dataclass(frozen=True)
class EnquiryEvent:
    event_id: str
    idempotency_key: str
    category: str
    summary_code: str
    received_at: datetime


@dataclass(frozen=True)
class AuditEntry:
    action: str
    status: WorkflowStatus
    at: datetime
    issue_code: str | None = None


@dataclass(frozen=True)
class WorkflowItem:
    task_id: str
    event: EnquiryEvent
    status: WorkflowStatus
    attempts: int
    max_attempts: int
    created_at: datetime
    updated_at: datetime
    next_attempt_at: datetime | None
    error_code: str | None
    approved_by_code: str | None
    simulated_side_effect: bool
    audit: tuple[AuditEntry, ...]


@dataclass(frozen=True)
class SubmissionResult:
    status: str
    item: WorkflowItem | None
    issue_codes: tuple[str, ...] = ()


@dataclass(frozen=True)
class WorkflowReport:
    accepted_count: int
    invalid_count: int
    duplicate_count: int
    idempotency_conflict_count: int
    event_id_conflict_count: int
    attempt_count: int
    simulated_completion_count: int
    exception_count: int
    status_counts: tuple[tuple[str, int], ...]

    def to_dict(self) -> dict[str, Any]:
        """Return an aggregate-only JSON-compatible summary."""
        return {
            "accepted_count": self.accepted_count,
            "invalid_count": self.invalid_count,
            "duplicate_count": self.duplicate_count,
            "idempotency_conflict_count": self.idempotency_conflict_count,
            "event_id_conflict_count": self.event_id_conflict_count,
            "attempt_count": self.attempt_count,
            "simulated_completion_count": self.simulated_completion_count,
            "exception_count": self.exception_count,
            "status_counts": dict(self.status_counts),
        }


def _utc_timestamp(value: datetime | None = None) -> datetime:
    instant = value if value is not None else datetime.now(timezone.utc)
    if instant.tzinfo is None or instant.utcoffset() is None:
        raise ValueError("Workflow timestamps must be timezone-aware.")
    return instant.astimezone(timezone.utc)


def _parse_event(payload: Mapping[str, Any]) -> tuple[EnquiryEvent | None, tuple[str, ...]]:
    if not isinstance(payload, Mapping):
        return None, ("payload_not_object",)

    missing = _REQUIRED_FIELDS.difference(payload.keys())
    unknown = set(payload.keys()).difference(_REQUIRED_FIELDS)
    issues: list[str] = []
    if missing:
        issues.append("missing_required_fields")
    if unknown:
        issues.append("unknown_fields")

    event_id = payload.get("event_id")
    key = payload.get("idempotency_key")
    category = payload.get("category")
    summary_code = payload.get("summary_code")
    received_raw = payload.get("received_at")

    if not isinstance(event_id, str) or not _EVENT_ID.fullmatch(event_id):
        issues.append("invalid_event_id")
    if not isinstance(key, str) or not _IDEMPOTENCY_KEY.fullmatch(key):
        issues.append("invalid_idempotency_key")
    if not isinstance(category, str) or category not in _CATEGORIES:
        issues.append("invalid_category")
    if not isinstance(summary_code, str) or not _CODE.fullmatch(summary_code):
        issues.append("invalid_summary_code")

    received_at: datetime | None = None
    if isinstance(received_raw, str):
        try:
            parsed = datetime.fromisoformat(received_raw.replace("Z", "+00:00"))
            if parsed.tzinfo is not None and parsed.utcoffset() is not None:
                received_at = parsed.astimezone(timezone.utc)
        except ValueError:
            pass
    if received_at is None:
        issues.append("invalid_received_at")

    if issues:
        return None, tuple(sorted(set(issues)))

    assert isinstance(event_id, str)
    assert isinstance(key, str)
    assert isinstance(category, str)
    assert isinstance(summary_code, str)
    assert received_at is not None
    return (
        EnquiryEvent(
            event_id=event_id,
            idempotency_key=key,
            category=category,
            summary_code=summary_code,
            received_at=received_at,
        ),
        (),
    )


def _event_fingerprint(event: EnquiryEvent) -> str:
    canonical = json.dumps(
        {
            "event_id": event.event_id,
            "idempotency_key": event.idempotency_key,
            "category": event.category,
            "summary_code": event.summary_code,
            "received_at": event.received_at.isoformat(),
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class EnquiryWorkflow:
    """In-memory workflow simulator that never calls external systems.

    All inputs are synthetic event records. Successful processing stops at an
    approval gate; the only completion operation is explicitly simulated.
    """

    def __init__(
        self,
        *,
        max_attempts: int = 3,
        retry_delay_seconds: int = 30,
    ) -> None:
        if isinstance(max_attempts, bool) or not isinstance(max_attempts, int):
            raise ValueError("max_attempts must be an integer.")
        if not 1 <= max_attempts <= _MAX_ATTEMPTS:
            raise ValueError(f"max_attempts must be between 1 and {_MAX_ATTEMPTS}.")
        if isinstance(retry_delay_seconds, bool) or not isinstance(
            retry_delay_seconds, int
        ):
            raise ValueError("retry_delay_seconds must be an integer.")
        if not 1 <= retry_delay_seconds <= 3600:
            raise ValueError("retry_delay_seconds must be between 1 and 3600.")

        self.max_attempts = max_attempts
        self.retry_delay_seconds = retry_delay_seconds
        self._items: dict[str, WorkflowItem] = {}
        self._idempotency: dict[str, tuple[str, str]] = {}
        self._invalid_count = 0
        self._duplicate_count = 0
        self._idempotency_conflict_count = 0
        self._event_id_conflict_count = 0

    def submit(
        self,
        payload: Mapping[str, Any],
        *,
        now: datetime | None = None,
    ) -> SubmissionResult:
        """Validate a synthetic event and enqueue it once by idempotency key."""
        instant = _utc_timestamp(now)
        event, issues = _parse_event(payload)
        if event is None:
            self._invalid_count += 1
            return SubmissionResult(status="invalid", item=None, issue_codes=issues)

        fingerprint = _event_fingerprint(event)
        existing = self._idempotency.get(event.idempotency_key)
        if existing is not None:
            existing_task_id, existing_fingerprint = existing
            existing_item = self._items[existing_task_id]
            if existing_fingerprint == fingerprint:
                self._duplicate_count += 1
                return SubmissionResult(status="duplicate", item=existing_item)
            self._idempotency_conflict_count += 1
            return SubmissionResult(
                status="idempotency_conflict",
                item=existing_item,
                issue_codes=("idempotency_key_reused_with_different_event",),
            )

        if event.event_id in self._items:
            self._event_id_conflict_count += 1
            return SubmissionResult(
                status="event_id_conflict",
                item=self._items[event.event_id],
                issue_codes=("event_id_already_exists",),
            )

        entry = AuditEntry(
            action="submitted",
            status=WorkflowStatus.QUEUED,
            at=instant,
        )
        item = WorkflowItem(
            task_id=event.event_id,
            event=event,
            status=WorkflowStatus.QUEUED,
            attempts=0,
            max_attempts=self.max_attempts,
            created_at=instant,
            updated_at=instant,
            next_attempt_at=None,
            error_code=None,
            approved_by_code=None,
            simulated_side_effect=False,
            audit=(entry,),
        )
        self._items[item.task_id] = item
        self._idempotency[event.idempotency_key] = (
            item.task_id,
            fingerprint,
        )
        return SubmissionResult(status="accepted", item=item)

    def get(self, task_id: str) -> WorkflowItem | None:
        """Return the immutable item snapshot for a synthetic task ID."""
        return self._items.get(task_id)

    def process(
        self,
        task_id: str,
        outcome: SimulationOutcome,
        *,
        now: datetime | None = None,
    ) -> WorkflowItem:
        """Apply one simulated processing result; never performs network I/O."""
        instant = _utc_timestamp(now)
        if not isinstance(outcome, SimulationOutcome):
            raise ValueError("outcome must be a SimulationOutcome value.")
        item = self._require_item(task_id)
        if item.status not in {WorkflowStatus.QUEUED, WorkflowStatus.RETRY_WAIT}:
            raise WorkflowTransitionError("Only queued or due retry items can be processed.")
        if item.next_attempt_at is not None and instant < item.next_attempt_at:
            raise WorkflowNotReadyError("The retry is not due yet.")

        attempts = item.attempts + 1
        if outcome is SimulationOutcome.SUCCESS:
            return self._save(
                item,
                status=WorkflowStatus.AWAITING_APPROVAL,
                attempts=attempts,
                next_attempt_at=None,
                error_code=None,
                action="processing_succeeded_waiting_for_approval",
                now=instant,
            )

        if outcome in {
            SimulationOutcome.TIMEOUT,
            SimulationOutcome.TRANSIENT_FAILURE,
        }:
            cause = (
                "simulated_timeout"
                if outcome is SimulationOutcome.TIMEOUT
                else "simulated_transient_failure"
            )
            if attempts >= item.max_attempts:
                return self._save(
                    item,
                    status=WorkflowStatus.FAILED,
                    attempts=attempts,
                    next_attempt_at=None,
                    error_code="retry_exhausted",
                    action="retry_exhausted",
                    issue_code=cause,
                    now=instant,
                )
            return self._save(
                item,
                status=WorkflowStatus.RETRY_WAIT,
                attempts=attempts,
                next_attempt_at=instant
                + timedelta(seconds=self.retry_delay_seconds),
                error_code=cause,
                action="retry_scheduled",
                issue_code=cause,
                now=instant,
            )

        issue_code = (
            "simulated_permission_denied"
            if outcome is SimulationOutcome.PERMISSION_DENIED
            else "simulated_malformed_response"
        )
        return self._save(
            item,
            status=WorkflowStatus.EXCEPTION,
            attempts=attempts,
            next_attempt_at=None,
            error_code=issue_code,
            action="exception_recorded",
            issue_code=issue_code,
            now=instant,
        )

    def approve(
        self,
        task_id: str,
        reviewer_code: str,
        *,
        now: datetime | None = None,
    ) -> WorkflowItem:
        """Record a pseudonymous local approval; it does not send a message."""
        instant = _utc_timestamp(now)
        if not isinstance(reviewer_code, str) or not _REVIEWER_CODE.fullmatch(
            reviewer_code
        ):
            raise ValueError("reviewer_code must be a non-identifying uppercase code.")
        item = self._require_item(task_id)
        if item.status is not WorkflowStatus.AWAITING_APPROVAL:
            raise WorkflowTransitionError("Only items awaiting approval can be approved.")
        return self._save(
            item,
            status=WorkflowStatus.APPROVED,
            approved_by_code=reviewer_code,
            action="human_approval_recorded",
            now=instant,
        )

    def reject(
        self,
        task_id: str,
        *,
        now: datetime | None = None,
    ) -> WorkflowItem:
        """Hold a draft after a simulated human rejection."""
        instant = _utc_timestamp(now)
        item = self._require_item(task_id)
        if item.status is not WorkflowStatus.AWAITING_APPROVAL:
            raise WorkflowTransitionError("Only items awaiting approval can be rejected.")
        return self._save(
            item,
            status=WorkflowStatus.HELD,
            error_code="human_rejected",
            action="human_rejection_recorded",
            issue_code="human_rejected",
            now=instant,
        )

    def simulate_send(
        self,
        task_id: str,
        *,
        now: datetime | None = None,
    ) -> WorkflowItem:
        """Mark a local simulation complete after approval; never contacts a recipient."""
        instant = _utc_timestamp(now)
        item = self._require_item(task_id)
        if item.status is not WorkflowStatus.APPROVED:
            raise WorkflowTransitionError("Simulated send requires explicit approval.")
        return self._save(
            item,
            status=WorkflowStatus.SIMULATED_COMPLETED,
            simulated_side_effect=True,
            action="simulated_send_completed",
            now=instant,
        )

    def report(self) -> WorkflowReport:
        """Build reproducible aggregate-only counts without returning event contents."""
        items = tuple(self._items.values())
        counts = tuple(
            (
                status.value,
                sum(1 for item in items if item.status is status),
            )
            for status in WorkflowStatus
        )
        return WorkflowReport(
            accepted_count=len(items),
            invalid_count=self._invalid_count,
            duplicate_count=self._duplicate_count,
            idempotency_conflict_count=self._idempotency_conflict_count,
            event_id_conflict_count=self._event_id_conflict_count,
            attempt_count=sum(item.attempts for item in items),
            simulated_completion_count=sum(
                1 for item in items if item.simulated_side_effect
            ),
            exception_count=sum(
                1 for item in items if item.status is WorkflowStatus.EXCEPTION
            ),
            status_counts=counts,
        )

    def _require_item(self, task_id: str) -> WorkflowItem:
        item = self._items.get(task_id)
        if item is None:
            raise KeyError("Unknown workflow task.")
        return item

    def _save(
        self,
        item: WorkflowItem,
        *,
        status: WorkflowStatus,
        action: str,
        now: datetime,
        attempts: int | None = None,
        next_attempt_at: datetime | None = None,
        error_code: str | None = None,
        approved_by_code: str | None = None,
        simulated_side_effect: bool | None = None,
        issue_code: str | None = None,
    ) -> WorkflowItem:
        entry = AuditEntry(
            action=action,
            status=status,
            at=now,
            issue_code=issue_code,
        )
        saved = replace(
            item,
            status=status,
            attempts=item.attempts if attempts is None else attempts,
            updated_at=now,
            next_attempt_at=next_attempt_at,
            error_code=error_code,
            approved_by_code=(
                item.approved_by_code
                if approved_by_code is None
                else approved_by_code
            ),
            simulated_side_effect=(
                item.simulated_side_effect
                if simulated_side_effect is None
                else simulated_side_effect
            ),
            audit=(*item.audit, entry),
        )
        self._items[item.task_id] = saved
        return saved

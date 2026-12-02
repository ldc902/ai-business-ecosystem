from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import unicodedata
import uuid
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from .config import ensure_database_directory
from .privacy import ProviderDataPolicyError, require_provider_safe_texts


_UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)
_IDEMPOTENCY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_MAX_JSON_BYTES = 24_000

# The workflow outcome is derived from the immutable owner verdict, never client-selected.
# "accepted" is not "done", and never authorizes release or publication.
_VERDICT_TARGET = {
    "supports_all_criteria": "accepted",
    "changes_requested": "rejected",
    "rejected": "rejected",
    "insufficient_evidence": "blocked",
    "requires_domain_expert": "blocked",
}


class OwnerReviewTransitionError(ValueError):
    """An owner-review lifecycle transition failed validation or state checks."""


class OwnerReviewTransitionConflict(OwnerReviewTransitionError):
    """A transition idempotency key or owner-review record was reused inconsistently."""


class OwnerReviewTransitionNotFound(OwnerReviewTransitionError):
    """A source-bound run or owner-review record was not found."""


@dataclass(frozen=True)
class OwnerReviewWorkItemTransition:
    transition_id: str
    run_id: str
    work_item_id: str
    owner_review_id: str
    task_contract_sha256: str
    owner_verdict: str
    from_status: str
    to_status: str
    actor: str
    reason: str
    idempotency_key: str
    created_at: str


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _uuid(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _UUID_RE.fullmatch(value):
        raise OwnerReviewTransitionError(f"{field} must be a canonical lowercase UUID.")
    try:
        if str(uuid.UUID(value)) != value:
            raise ValueError
    except (TypeError, ValueError, AttributeError):
        raise OwnerReviewTransitionError(f"{field} must be a canonical lowercase UUID.") from None
    return value


def _reason(value: Any) -> str:
    if not isinstance(value, str):
        raise OwnerReviewTransitionError("reason must be text.")
    normalized = unicodedata.normalize("NFKC", value).strip()
    if (
        not 20 <= len(normalized) <= 500
        or any(ord(char) < 32 and char not in "\n\t" for char in normalized)
        or any(ord(char) == 127 for char in normalized)
    ):
        raise OwnerReviewTransitionError("reason must contain 20-500 safe characters.")
    try:
        require_provider_safe_texts([normalized])
    except ProviderDataPolicyError as exc:
        raise OwnerReviewTransitionError(
            "Transition reason was blocked by the local privacy policy: "
            + ",".join(sorted(set(exc.categories)))
        ) from None
    return normalized


def _canonical_json(value: Any) -> str:
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    if len(encoded.encode("utf-8")) > _MAX_JSON_BYTES:
        raise OwnerReviewTransitionError("Transition audit details exceed the storage limit.")
    return encoded


def _from_row(row: sqlite3.Row) -> OwnerReviewWorkItemTransition:
    return OwnerReviewWorkItemTransition(
        transition_id=row["transition_id"],
        run_id=row["run_id"],
        work_item_id=row["work_item_id"],
        owner_review_id=row["owner_review_id"],
        task_contract_sha256=row["task_contract_sha256"],
        owner_verdict=row["owner_verdict"],
        from_status=row["from_status"],
        to_status=row["to_status"],
        actor=row["actor"],
        reason=row["reason"],
        idempotency_key=row["idempotency_key"],
        created_at=row["created_at"],
    )


class OwnerReviewWorkItemTransitionLedger:
    """Atomically consume an exact owner review to transition its portfolio work item.

    The agent run remains awaiting_review; this operation only updates the work-item
    workflow state. The work-item change, portfolio audit event, and idempotency record
    share one SQLite transaction.
    """

    def __init__(self, database_path: str) -> None:
        if not isinstance(database_path, str) or not database_path.strip():
            raise ValueError("database_path must be a non-empty string.")
        self.database_path = database_path
        ensure_database_directory(database_path)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(
            self.database_path,
            timeout=10.0,
            isolation_level=None,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def _initialize(self) -> None:
        with closing(self._connect()) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS owner_review_work_item_transitions (
                    transition_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL REFERENCES agent_runs(run_id) ON DELETE RESTRICT,
                    work_item_id TEXT NOT NULL REFERENCES portfolio_work_items(work_item_id)
                        ON DELETE RESTRICT,
                    owner_review_id TEXT NOT NULL REFERENCES agent_run_owner_reviews(review_id)
                        ON DELETE RESTRICT,
                    task_contract_sha256 TEXT NOT NULL CHECK (length(task_contract_sha256) = 64),
                    owner_verdict TEXT NOT NULL CHECK (
                        owner_verdict IN (
                            'supports_all_criteria', 'changes_requested', 'rejected',
                            'insufficient_evidence', 'requires_domain_expert'
                        )
                    ),
                    from_status TEXT NOT NULL CHECK (from_status = 'owner_review'),
                    to_status TEXT NOT NULL CHECK (
                        to_status IN ('accepted', 'rejected', 'blocked')
                    ),
                    actor TEXT NOT NULL CHECK (length(actor) BETWEEN 1 AND 128),
                    reason TEXT NOT NULL CHECK (length(reason) BETWEEN 20 AND 500),
                    idempotency_key TEXT NOT NULL UNIQUE,
                    request_hash TEXT NOT NULL CHECK (length(request_hash) = 64),
                    created_at TEXT NOT NULL,
                    UNIQUE(owner_review_id)
                );

                CREATE INDEX IF NOT EXISTS owner_review_work_item_transitions_run_idx
                    ON owner_review_work_item_transitions(run_id, created_at DESC);

                CREATE TRIGGER IF NOT EXISTS owner_review_work_item_transitions_no_update
                BEFORE UPDATE ON owner_review_work_item_transitions
                BEGIN
                    SELECT RAISE(ABORT, 'owner review transitions are append-only');
                END;

                CREATE TRIGGER IF NOT EXISTS owner_review_work_item_transitions_no_delete
                BEFORE DELETE ON owner_review_work_item_transitions
                BEGIN
                    SELECT RAISE(ABORT, 'owner review transitions are append-only');
                END;
                """
            )

    def apply(
        self,
        run_id: str,
        *,
        owner_review_id: str,
        actor: str,
        reason: str,
        idempotency_key: str,
    ) -> tuple[OwnerReviewWorkItemTransition, bool, str]:
        clean_run_id = _uuid(run_id, "run_id")
        clean_review_id = _uuid(owner_review_id, "owner_review_id")
        if (
            not isinstance(actor, str)
            or not actor.strip()
            or actor != actor.strip()
            or len(actor) > 128
            or any(ord(char) < 33 or ord(char) == 127 for char in actor)
        ):
            raise OwnerReviewTransitionError("actor must be a configured owner audit identity.")
        if not isinstance(idempotency_key, str) or not _IDEMPOTENCY_RE.fullmatch(idempotency_key):
            raise OwnerReviewTransitionError("idempotency_key is invalid.")
        clean_reason = _reason(reason)

        request_data = {
            "run_id": clean_run_id,
            "owner_review_id": clean_review_id,
            "actor": actor,
            "reason": clean_reason,
        }
        request_json = _canonical_json(request_data)
        request_hash = hashlib.sha256(request_json.encode("utf-8")).hexdigest()
        now = _now()
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")

            existing = conn.execute(
                "SELECT * FROM owner_review_work_item_transitions WHERE idempotency_key=?",
                (idempotency_key,),
            ).fetchone()
            if existing is not None:
                record = _from_row(existing)
                if (
                    record.run_id != clean_run_id
                    or record.owner_review_id != clean_review_id
                    or existing["request_hash"] != request_hash
                ):
                    raise OwnerReviewTransitionConflict(
                        "Idempotency key belongs to a different owner-review transition."
                    )
                current = conn.execute(
                    "SELECT status FROM portfolio_work_items WHERE work_item_id=?",
                    (record.work_item_id,),
                ).fetchone()
                if current is None:
                    raise OwnerReviewTransitionNotFound("Portfolio work item was not found.")
                conn.commit()
                return record, False, current["status"]

            run = conn.execute(
                """
                SELECT run_id, work_item_id, task_contract_sha256, status
                FROM agent_runs WHERE run_id=?
                """,
                (clean_run_id,),
            ).fetchone()
            if run is None:
                raise OwnerReviewTransitionNotFound("Source-bound agent run was not found.")
            if run["status"] != "awaiting_review":
                raise OwnerReviewTransitionError(
                    "The agent run must still be awaiting review before a lifecycle decision can be applied."
                )

            review = conn.execute(
                """
                SELECT review_id, run_id, task_contract_sha256, reviewer_id, verdict
                FROM agent_run_owner_reviews WHERE review_id=? AND run_id=?
                """,
                (clean_review_id, clean_run_id),
            ).fetchone()
            if review is None:
                raise OwnerReviewTransitionNotFound("The exact owner-review record was not found for this run.")
            if review["task_contract_sha256"] != run["task_contract_sha256"]:
                raise OwnerReviewTransitionError(
                    "Owner-review record does not match the immutable run task contract."
                )
            if review["reviewer_id"] != actor:
                raise OwnerReviewTransitionError(
                    "Only the configured owner identity that authored the review can apply this decision."
                )

            latest = conn.execute(
                """
                SELECT review_id
                FROM agent_run_owner_reviews
                WHERE run_id=?
                ORDER BY created_at DESC, rowid DESC
                LIMIT 1
                """,
                (clean_run_id,),
            ).fetchone()
            if latest is None or latest["review_id"] != clean_review_id:
                raise OwnerReviewTransitionConflict(
                    "Only the latest owner-review record can drive a work-item transition."
                )

            target_status = _VERDICT_TARGET.get(review["verdict"])
            if target_status is None:
                raise OwnerReviewTransitionError("Owner-review verdict has no permitted workflow mapping.")

            work = conn.execute(
                "SELECT work_item_id, status FROM portfolio_work_items WHERE work_item_id=?",
                (run["work_item_id"],),
            ).fetchone()
            if work is None:
                raise OwnerReviewTransitionNotFound("Portfolio work item was not found.")
            if work["status"] != "owner_review":
                raise OwnerReviewTransitionError(
                    "The linked portfolio work item must be in owner_review before applying adjudication."
                )

            transition_id = str(uuid.uuid4())
            details = {
                "from": "owner_review",
                "to": target_status,
                "reason": clean_reason,
                "owner_review_id": clean_review_id,
                "owner_verdict": review["verdict"],
                "task_contract_sha256": run["task_contract_sha256"],
                "agent_run_id": clean_run_id,
                "external_actions_enabled": False,
            }
            details_json = _canonical_json(details)
            conn.execute(
                """
                UPDATE portfolio_work_items
                SET status=?, updated_at=?
                WHERE work_item_id=? AND status='owner_review'
                """,
                (target_status, now, run["work_item_id"]),
            )
            if conn.execute("SELECT changes()").fetchone()[0] != 1:
                raise OwnerReviewTransitionError(
                    "Portfolio work item changed while the lifecycle decision was being applied."
                )
            conn.execute(
                """
                INSERT INTO portfolio_events(
                    event_id, entity_type, entity_id, event_type, actor, details_json, created_at
                ) VALUES (?, 'work_item', ?, 'owner_review_transition', ?, ?, ?)
                """,
                (str(uuid.uuid4()), run["work_item_id"], actor, details_json, now),
            )
            conn.execute(
                """
                INSERT INTO owner_review_work_item_transitions(
                    transition_id, run_id, work_item_id, owner_review_id,
                    task_contract_sha256, owner_verdict, from_status, to_status,
                    actor, reason, idempotency_key, request_hash, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    transition_id,
                    clean_run_id,
                    run["work_item_id"],
                    clean_review_id,
                    run["task_contract_sha256"],
                    review["verdict"],
                    "owner_review",
                    target_status,
                    actor,
                    clean_reason,
                    idempotency_key,
                    request_hash,
                    now,
                ),
            )
            row = conn.execute(
                "SELECT * FROM owner_review_work_item_transitions WHERE transition_id=?",
                (transition_id,),
            ).fetchone()
            conn.commit()
            assert row is not None
            return _from_row(row), True, target_status
        except (
            OwnerReviewTransitionConflict,
            OwnerReviewTransitionError,
            OwnerReviewTransitionNotFound,
        ):
            if conn.in_transaction:
                conn.rollback()
            raise
        except sqlite3.IntegrityError as exc:
            if conn.in_transaction:
                conn.rollback()
            raise OwnerReviewTransitionConflict(
                "Owner-review lifecycle transition conflicted with immutable ledger history."
            ) from exc
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            conn.close()

    def list_for_run(
        self,
        run_id: str,
        *,
        limit: int = 20,
    ) -> list[OwnerReviewWorkItemTransition]:
        clean_run_id = _uuid(run_id, "run_id")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise OwnerReviewTransitionError("limit must be between 1 and 100.")
        with closing(self._connect()) as conn:
            run = conn.execute(
                "SELECT 1 FROM agent_runs WHERE run_id=?",
                (clean_run_id,),
            ).fetchone()
            if run is None:
                raise OwnerReviewTransitionNotFound("Source-bound agent run was not found.")
            rows = conn.execute(
                """
                SELECT * FROM owner_review_work_item_transitions
                WHERE run_id=?
                ORDER BY created_at DESC, rowid DESC
                LIMIT ?
                """,
                (clean_run_id, limit),
            ).fetchall()
        return [_from_row(row) for row in rows]

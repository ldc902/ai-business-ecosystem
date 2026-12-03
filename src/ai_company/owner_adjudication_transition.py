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
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_ACTOR_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_IDEMPOTENCY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_VERDICT_TARGET = {
    "supports_all_criteria": "accepted",
    "changes_requested": "rejected",
    "rejected": "rejected",
    "insufficient_evidence": "blocked",
    "requires_domain_expert": "blocked",
}
_MAX_JSON_BYTES = 24_000


class OwnerAdjudicationTransitionError(ValueError):
    """A source-bound owner adjudication could not be applied to the work item."""


class OwnerAdjudicationTransitionConflict(OwnerAdjudicationTransitionError):
    """The idempotency key or immutable adjudication history conflicts."""


class OwnerAdjudicationTransitionNotFound(OwnerAdjudicationTransitionError):
    """The source-bound run, adjudication, or linked work item was not found."""


@dataclass(frozen=True, slots=True)
class OwnerAdjudicationWorkItemTransition:
    transition_id: str
    run_id: str
    work_item_id: str
    adjudication_id: str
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
        raise OwnerAdjudicationTransitionError(
            f"{field} must be a canonical lowercase UUID."
        )
    try:
        if str(uuid.UUID(value)) != value:
            raise ValueError
    except (TypeError, ValueError, AttributeError):
        raise OwnerAdjudicationTransitionError(
            f"{field} must be a canonical lowercase UUID."
        ) from None
    return value


def _safe_reason(value: Any) -> str:
    if not isinstance(value, str):
        raise OwnerAdjudicationTransitionError("reason must be text.")
    normalized = unicodedata.normalize("NFKC", value).strip()
    try:
        normalized.encode("utf-8", "strict")
    except UnicodeEncodeError:
        raise OwnerAdjudicationTransitionError("reason must be valid UTF-8 text.") from None
    if (
        not 20 <= len(normalized) <= 500
        or any(ord(char) < 32 and char not in "\n\t" for char in normalized)
        or any(ord(char) == 127 for char in normalized)
    ):
        raise OwnerAdjudicationTransitionError(
            "reason must contain 20-500 safe characters."
        )
    return normalized


def _canonical_json(value: Any) -> str:
    try:
        encoded = json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        byte_length = len(encoded.encode("utf-8", "strict"))
    except (TypeError, ValueError, UnicodeEncodeError):
        raise OwnerAdjudicationTransitionError(
            "Transition audit details must be canonical JSON."
        ) from None
    if byte_length > _MAX_JSON_BYTES:
        raise OwnerAdjudicationTransitionError(
            "Transition audit details exceed the storage limit."
        )
    return encoded


def _from_row(row: sqlite3.Row) -> OwnerAdjudicationWorkItemTransition:
    return OwnerAdjudicationWorkItemTransition(
        transition_id=row["transition_id"],
        run_id=row["run_id"],
        work_item_id=row["work_item_id"],
        adjudication_id=row["adjudication_id"],
        task_contract_sha256=row["task_contract_sha256"],
        owner_verdict=row["owner_verdict"],
        from_status=row["from_status"],
        to_status=row["to_status"],
        actor=row["actor"],
        reason=row["reason"],
        idempotency_key=row["idempotency_key"],
        created_at=row["created_at"],
    )


class OwnerAdjudicationTransitionLedger:
    """Atomically consume the latest exact owner adjudication for its linked work item.

    This workflow changes only the portfolio work-item state. It does not change the
    source-bound agent run, create a completion receipt, or authorize release/publication.
    The work-item update, portfolio event, and immutable transition receipt commit together.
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
                CREATE TABLE IF NOT EXISTS owner_adjudication_work_item_transitions (
                    transition_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL REFERENCES agent_runs(run_id) ON DELETE RESTRICT,
                    work_item_id TEXT NOT NULL
                        REFERENCES portfolio_work_items(work_item_id) ON DELETE RESTRICT,
                    adjudication_id TEXT NOT NULL
                        REFERENCES owner_run_adjudications(adjudication_id) ON DELETE RESTRICT,
                    task_contract_sha256 TEXT NOT NULL
                        CHECK (length(task_contract_sha256) = 64),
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
                    UNIQUE(adjudication_id)
                );

                CREATE INDEX IF NOT EXISTS owner_adjudication_transitions_run_idx
                    ON owner_adjudication_work_item_transitions(run_id, created_at DESC);

                CREATE TRIGGER IF NOT EXISTS owner_adjudication_transitions_no_update
                BEFORE UPDATE ON owner_adjudication_work_item_transitions
                BEGIN
                    SELECT RAISE(ABORT, 'owner adjudication transitions are append-only');
                END;

                CREATE TRIGGER IF NOT EXISTS owner_adjudication_transitions_no_delete
                BEFORE DELETE ON owner_adjudication_work_item_transitions
                BEGIN
                    SELECT RAISE(ABORT, 'owner adjudication transitions are append-only');
                END;
                """
            )

    @staticmethod
    def _validate_actor(value: Any) -> str:
        if not isinstance(value, str) or not _ACTOR_RE.fullmatch(value):
            raise OwnerAdjudicationTransitionError(
                "actor must be the configured owner audit identity."
            )
        try:
            value.encode("utf-8", "strict")
        except UnicodeEncodeError:
            raise OwnerAdjudicationTransitionError(
                "actor must be valid UTF-8 text."
            ) from None
        return value

    @staticmethod
    def _validate_idempotency_key(value: Any) -> str:
        if not isinstance(value, str) or not _IDEMPOTENCY_RE.fullmatch(value):
            raise OwnerAdjudicationTransitionError("idempotency_key is invalid.")
        return value

    def apply(
        self,
        run_id: str,
        *,
        adjudication_id: str,
        actor: str,
        reason: str,
        idempotency_key: str,
    ) -> tuple[OwnerAdjudicationWorkItemTransition, bool, str, str]:
        clean_run_id = _uuid(run_id, "run_id")
        clean_adjudication_id = _uuid(adjudication_id, "adjudication_id")
        clean_actor = self._validate_actor(actor)
        clean_reason = _safe_reason(reason)
        clean_key = self._validate_idempotency_key(idempotency_key)
        try:
            require_provider_safe_texts([clean_actor, clean_reason, clean_key])
        except ProviderDataPolicyError:
            raise OwnerAdjudicationTransitionError(
                "Persisted transition content was blocked by the local privacy policy."
            ) from None

        request_data = {
            "run_id": clean_run_id,
            "adjudication_id": clean_adjudication_id,
            "actor": clean_actor,
            "reason": clean_reason,
        }
        request_hash = hashlib.sha256(
            _canonical_json(request_data).encode("utf-8", "strict")
        ).hexdigest()
        now = _now()

        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")

            existing = conn.execute(
                """
                SELECT * FROM owner_adjudication_work_item_transitions
                WHERE idempotency_key=?
                """,
                (clean_key,),
            ).fetchone()
            if existing is not None:
                record = _from_row(existing)
                if (
                    record.run_id != clean_run_id
                    or record.adjudication_id != clean_adjudication_id
                    or record.actor != clean_actor
                    or existing["request_hash"] != request_hash
                ):
                    raise OwnerAdjudicationTransitionConflict(
                        "Idempotency key belongs to a different adjudication transition."
                    )
                current = conn.execute(
                    """
                    SELECT work.status AS work_status, run.status AS run_status
                    FROM portfolio_work_items AS work
                    JOIN agent_runs AS run ON run.work_item_id=work.work_item_id
                    WHERE run.run_id=? AND work.work_item_id=?
                    """,
                    (record.run_id, record.work_item_id),
                ).fetchone()
                if current is None:
                    raise OwnerAdjudicationTransitionNotFound(
                        "The linked source-bound work item was not found."
                    )
                conn.commit()
                return record, False, current["work_status"], current["run_status"]

            run = conn.execute(
                """
                SELECT run_id, work_item_id, task_contract_sha256, status
                FROM agent_runs WHERE run_id=?
                """,
                (clean_run_id,),
            ).fetchone()
            if run is None:
                raise OwnerAdjudicationTransitionNotFound(
                    "Source-bound agent run was not found."
                )
            if run["status"] != "awaiting_review":
                raise OwnerAdjudicationTransitionError(
                    "The agent run must remain awaiting_review when applying its adjudication."
                )

            adjudication = conn.execute(
                """
                SELECT adjudication_id, run_id, task_contract_sha256, owner_id, verdict,
                       artifact_bytes_verified, artifact_sha256
                FROM owner_run_adjudications
                WHERE adjudication_id=? AND run_id=?
                """,
                (clean_adjudication_id, clean_run_id),
            ).fetchone()
            if adjudication is None:
                raise OwnerAdjudicationTransitionNotFound(
                    "The exact owner adjudication was not found for this run."
                )
            if adjudication["owner_id"] != clean_actor:
                raise OwnerAdjudicationTransitionError(
                    "The adjudication must belong to the configured owner identity."
                )
            if adjudication["task_contract_sha256"] != run["task_contract_sha256"]:
                raise OwnerAdjudicationTransitionError(
                    "The adjudication does not match the immutable task-contract digest."
                )

            latest = conn.execute(
                """
                SELECT adjudication_id
                FROM owner_run_adjudications
                WHERE run_id=?
                ORDER BY rowid DESC
                LIMIT 1
                """,
                (clean_run_id,),
            ).fetchone()
            if latest is None or latest["adjudication_id"] != clean_adjudication_id:
                raise OwnerAdjudicationTransitionConflict(
                    "Only the latest owner adjudication can drive a work-item transition."
                )

            target_status = _VERDICT_TARGET.get(adjudication["verdict"])
            if target_status is None:
                raise OwnerAdjudicationTransitionError(
                    "Owner adjudication verdict has no permitted work-item mapping."
                )
            if target_status in {"accepted", "rejected"} and (
                adjudication["artifact_bytes_verified"] != 1
                or not isinstance(adjudication["artifact_sha256"], str)
                or not _SHA256_RE.fullmatch(adjudication["artifact_sha256"])
            ):
                raise OwnerAdjudicationTransitionError(
                    "Accept/reject transitions require a byte-verified artifact with a valid SHA-256 digest."
                )

            work = conn.execute(
                """
                SELECT work_item_id, status
                FROM portfolio_work_items
                WHERE work_item_id=?
                """,
                (run["work_item_id"],),
            ).fetchone()
            if work is None:
                raise OwnerAdjudicationTransitionNotFound(
                    "The linked portfolio work item was not found."
                )
            if work["status"] != "owner_review":
                raise OwnerAdjudicationTransitionError(
                    "The linked work item must be in owner_review before applying adjudication."
                )

            details = {
                "from": "owner_review",
                "to": target_status,
                "reason": clean_reason,
                "agent_run_id": clean_run_id,
                "adjudication_id": clean_adjudication_id,
                "owner_verdict": adjudication["verdict"],
                "task_contract_sha256": run["task_contract_sha256"],
                "agent_run_status_changed": False,
                "completion_enabled": False,
                "release_enabled": False,
                "publication_enabled": False,
                "financial_actions_enabled": False,
            }
            details_json = _canonical_json(details)
            transition_id = str(uuid.uuid4())
            updated_at = now

            conn.execute(
                """
                UPDATE portfolio_work_items
                SET status=?, updated_at=?
                WHERE work_item_id=? AND status='owner_review'
                """,
                (target_status, updated_at, run["work_item_id"]),
            )
            if conn.execute("SELECT changes()").fetchone()[0] != 1:
                raise OwnerAdjudicationTransitionConflict(
                    "The portfolio work item changed before its adjudication was applied."
                )

            conn.execute(
                """
                INSERT INTO portfolio_events(
                    event_id, entity_type, entity_id, event_type, actor, details_json, created_at
                ) VALUES (?, 'work_item', ?, 'owner_adjudication_applied', ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    run["work_item_id"],
                    clean_actor,
                    details_json,
                    now,
                ),
            )
            conn.execute(
                """
                INSERT INTO owner_adjudication_work_item_transitions(
                    transition_id, run_id, work_item_id, adjudication_id,
                    task_contract_sha256, owner_verdict, from_status, to_status,
                    actor, reason, idempotency_key, request_hash, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'owner_review', ?, ?, ?, ?, ?, ?)
                """,
                (
                    transition_id,
                    clean_run_id,
                    run["work_item_id"],
                    clean_adjudication_id,
                    run["task_contract_sha256"],
                    adjudication["verdict"],
                    target_status,
                    clean_actor,
                    clean_reason,
                    clean_key,
                    request_hash,
                    now,
                ),
            )
            row = conn.execute(
                """
                SELECT * FROM owner_adjudication_work_item_transitions
                WHERE transition_id=?
                """,
                (transition_id,),
            ).fetchone()
            if row is None:
                raise RuntimeError("Transition receipt was not created.")
            conn.commit()
            return _from_row(row), True, target_status, run["status"]
        except (
            OwnerAdjudicationTransitionConflict,
            OwnerAdjudicationTransitionError,
            OwnerAdjudicationTransitionNotFound,
        ):
            if conn.in_transaction:
                conn.rollback()
            raise
        except sqlite3.IntegrityError as exc:
            if conn.in_transaction:
                conn.rollback()
            raise OwnerAdjudicationTransitionConflict(
                "Adjudication transition conflicted with immutable ledger history."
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
    ) -> list[OwnerAdjudicationWorkItemTransition]:
        clean_run_id = _uuid(run_id, "run_id")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise OwnerAdjudicationTransitionError("limit must be between 1 and 100.")
        with closing(self._connect()) as conn:
            exists = conn.execute(
                "SELECT 1 FROM agent_runs WHERE run_id=?",
                (clean_run_id,),
            ).fetchone()
            if exists is None:
                raise OwnerAdjudicationTransitionNotFound(
                    "Source-bound agent run was not found."
                )
            rows = conn.execute(
                """
                SELECT * FROM owner_adjudication_work_item_transitions
                WHERE run_id=?
                ORDER BY rowid DESC
                LIMIT ?
                """,
                (clean_run_id, limit),
            ).fetchall()
        return [_from_row(row) for row in rows]

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timezone
from typing import Any

from .config import ensure_database_directory
from .agent_message_ledger import AGENT_IDS


_UUID = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)
_GIT_SHA = re.compile(r"^[0-9a-f]{40}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_ACTOR = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_IDEMPOTENCY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_STATES = frozenset(
    {"planned", "running", "awaiting_review", "succeeded", "rejected", "blocked", "failed", "cancelled"}
)
_TRANSITIONS = {
    "planned": frozenset({"running", "blocked", "cancelled"}),
    "running": frozenset({"awaiting_review", "blocked", "failed", "cancelled"}),
    "awaiting_review": frozenset({"succeeded", "rejected", "blocked", "cancelled"}),
    "succeeded": frozenset(),
    "rejected": frozenset(),
    "blocked": frozenset({"running", "cancelled"}),
    "failed": frozenset({"running", "cancelled"}),
    "cancelled": frozenset(),
}
_REVIEW_DECISIONS = frozenset({"approved", "rejected", "changes_requested"})
_MAX_DETAILS_BYTES = 24_000


class AgentRunError(ValueError):
    """A durable agent run failed validation or lifecycle policy."""


class AgentRunNotFound(AgentRunError):
    """A requested agent run does not exist."""


class AgentRunConflict(AgentRunError):
    """An idempotency key or immutable relationship conflicts with an existing run."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _canonical(value: Any) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def _actor(value: Any) -> str:
    if not isinstance(value, str) or not _ACTOR.fullmatch(value):
        raise AgentRunError("actor must be a validated audit identifier.")
    return value


def _uuid(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _UUID.fullmatch(value):
        raise AgentRunError(f"{field} must be a canonical lowercase UUID.")
    return value


def _reason(value: Any) -> str:
    if not isinstance(value, str):
        raise AgentRunError("reason must be text.")
    clean = value.strip()
    if not 5 <= len(clean) <= 500 or any(ord(c) < 32 or ord(c) == 127 for c in clean):
        raise AgentRunError("reason must contain 5-500 safe characters.")
    return clean


def _run_from_row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {
        "run_id": row["run_id"],
        "idempotency_key": row["idempotency_key"],
        "goal_id": row["goal_id"],
        "work_item_id": row["work_item_id"],
        "product_id": row["product_id"],
        "agent_id": row["agent_id"],
        "agent_role_snapshot": row["agent_role_snapshot"],
        "agent_registry_version": row["agent_registry_version"],
        "provider_snapshot": row["provider_snapshot"],
        "model_snapshot": row["model_snapshot"],
        "adapter_version_snapshot": row["adapter_version_snapshot"],
        "correlation_id": row["correlation_id"],
        "source_branch": row["source_branch"],
        "source_sha": row["source_sha"],
        "task_contract_sha256": row["task_contract_sha256"],
        "task_contract": json.loads(row["task_contract_json"]),
        "status": row["status"],
        "proposal_id": row["proposal_id"],
        "proposal_sha256": row["proposal_sha256"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


class AgentRunLedger:
    """Append-audited, source-bound run records; this ledger never dispatches work.

    A run binds an enabled agent identity to an existing owner goal (optional), product
    work item and exact repository source revision. It snapshots the task contract and
    agent profile. Authenticated messages and immutable proposal artifacts can only be
    linked when their correlation, participant, work-item and source identities match.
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
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def _initialize(self) -> None:
        with closing(self._connect()) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS agent_runs (
                    run_id TEXT PRIMARY KEY,
                    idempotency_key TEXT NOT NULL UNIQUE,
                    goal_id TEXT REFERENCES owner_goals(goal_id) ON DELETE RESTRICT,
                    work_item_id TEXT NOT NULL REFERENCES portfolio_work_items(work_item_id) ON DELETE RESTRICT,
                    product_id TEXT NOT NULL REFERENCES portfolio_products(product_id) ON DELETE RESTRICT,
                    agent_id TEXT NOT NULL REFERENCES agent_registry(agent_id) ON DELETE RESTRICT,
                    agent_role_snapshot TEXT NOT NULL,
                    agent_registry_version INTEGER NOT NULL CHECK (agent_registry_version >= 1),
                    provider_snapshot TEXT NOT NULL,
                    model_snapshot TEXT NOT NULL,
                    adapter_version_snapshot TEXT NOT NULL,
                    correlation_id TEXT NOT NULL UNIQUE,
                    source_branch TEXT NOT NULL,
                    source_sha TEXT NOT NULL CHECK (length(source_sha) = 40),
                    task_contract_sha256 TEXT NOT NULL CHECK (length(task_contract_sha256) = 64),
                    task_contract_json TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (
                        status IN (
                            'planned', 'running', 'awaiting_review', 'succeeded',
                            'rejected', 'blocked', 'failed', 'cancelled'
                        )
                    ),
                    proposal_id TEXT REFERENCES proposal_artifacts(proposal_id) ON DELETE RESTRICT,
                    proposal_sha256 TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    CHECK (
                        (proposal_id IS NULL AND proposal_sha256 IS NULL)
                        OR
                        (proposal_id IS NOT NULL AND proposal_sha256 IS NOT NULL
                         AND length(proposal_sha256) = 64)
                    )
                );

                CREATE INDEX IF NOT EXISTS idx_agent_runs_work_item
                    ON agent_runs(work_item_id, created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_agent_runs_goal
                    ON agent_runs(goal_id, created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_agent_runs_agent
                    ON agent_runs(agent_id, status, created_at DESC);

                CREATE TABLE IF NOT EXISTS agent_run_messages (
                    run_id TEXT NOT NULL REFERENCES agent_runs(run_id) ON DELETE RESTRICT,
                    message_id TEXT NOT NULL REFERENCES agent_messages(message_id) ON DELETE RESTRICT,
                    linked_by TEXT NOT NULL,
                    linked_at TEXT NOT NULL,
                    PRIMARY KEY(run_id, message_id)
                );

                CREATE TABLE IF NOT EXISTS agent_run_reviews (
                    review_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL REFERENCES agent_runs(run_id) ON DELETE RESTRICT,
                    sequence INTEGER NOT NULL CHECK (sequence >= 1),
                    reviewer_agent_id TEXT NOT NULL REFERENCES agent_registry(agent_id) ON DELETE RESTRICT,
                    reviewer_registry_version INTEGER NOT NULL CHECK (reviewer_registry_version >= 1),
                    reviewer_provider TEXT NOT NULL,
                    reviewer_model TEXT NOT NULL,
                    reviewer_adapter_version TEXT NOT NULL,
                    decision TEXT NOT NULL CHECK (
                        decision IN ('approved', 'rejected', 'changes_requested')
                    ),
                    evidence_sha256 TEXT NOT NULL CHECK (length(evidence_sha256) = 64),
                    reason TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(run_id, sequence)
                );

                CREATE TABLE IF NOT EXISTS agent_run_proposals (
                    run_id TEXT NOT NULL REFERENCES agent_runs(run_id) ON DELETE RESTRICT,
                    proposal_id TEXT NOT NULL REFERENCES proposal_artifacts(proposal_id) ON DELETE RESTRICT,
                    sequence INTEGER NOT NULL CHECK (sequence >= 1),
                    proposal_sha256 TEXT NOT NULL CHECK (length(proposal_sha256) = 64),
                    attached_by TEXT NOT NULL,
                    attached_at TEXT NOT NULL,
                    PRIMARY KEY(run_id, sequence),
                    UNIQUE(run_id, proposal_id)
                );

                CREATE TRIGGER IF NOT EXISTS agent_run_proposals_no_update
                BEFORE UPDATE ON agent_run_proposals
                BEGIN
                    SELECT RAISE(ABORT, 'agent run proposal history is immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS agent_run_proposals_no_delete
                BEFORE DELETE ON agent_run_proposals
                BEGIN
                    SELECT RAISE(ABORT, 'agent run proposal history is immutable');
                END;

                CREATE TABLE IF NOT EXISTS agent_run_handlings (
                    handling_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL REFERENCES agent_runs(run_id) ON DELETE RESTRICT,
                    message_id TEXT NOT NULL REFERENCES agent_messages(message_id) ON DELETE RESTRICT,
                    reply_message_id TEXT NOT NULL REFERENCES agent_messages(message_id) ON DELETE RESTRICT,
                    agent_id TEXT NOT NULL REFERENCES agent_registry(agent_id) ON DELETE RESTRICT,
                    input_sha256 TEXT NOT NULL CHECK (length(input_sha256) = 64),
                    outcome TEXT NOT NULL CHECK (
                        outcome IN ('context_validated', 'context_mismatch', 'coordination_note_acknowledged')
                    ),
                    summary TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(run_id, message_id),
                    UNIQUE(reply_message_id)
                );

                CREATE INDEX IF NOT EXISTS idx_agent_run_handlings_run
                    ON agent_run_handlings(run_id, created_at);

                CREATE TRIGGER IF NOT EXISTS agent_run_handlings_no_update
                BEFORE UPDATE ON agent_run_handlings
                BEGIN
                    SELECT RAISE(ABORT, 'agent run message handling records are immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS agent_run_handlings_no_delete
                BEFORE DELETE ON agent_run_handlings
                BEGIN
                    SELECT RAISE(ABORT, 'agent run message handling records are immutable');
                END;

                CREATE TABLE IF NOT EXISTS agent_run_events (
                    event_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL REFERENCES agent_runs(run_id) ON DELETE RESTRICT,
                    sequence INTEGER NOT NULL CHECK (sequence >= 1),
                    event_type TEXT NOT NULL CHECK (
                        event_type IN (
                            'run_created', 'run_started', 'run_status_changed',
                            'message_linked', 'proposal_attached', 'review_recorded'
                        )
                    ),
                    actor TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    payload_sha256 TEXT NOT NULL CHECK (length(payload_sha256) = 64),
                    created_at TEXT NOT NULL,
                    UNIQUE(run_id, sequence)
                );

                CREATE INDEX IF NOT EXISTS idx_agent_run_events_run
                    ON agent_run_events(run_id, sequence);

                CREATE TRIGGER IF NOT EXISTS agent_runs_identity_immutable
                BEFORE UPDATE OF run_id, idempotency_key, goal_id, work_item_id, product_id,
                    agent_id, agent_registry_version, provider_snapshot, model_snapshot,
                    adapter_version_snapshot, correlation_id, source_branch, source_sha,
                    task_contract_sha256, task_contract_json, created_at
                ON agent_runs
                BEGIN
                    SELECT RAISE(ABORT, 'agent run identity and source provenance are immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS agent_runs_no_delete
                BEFORE DELETE ON agent_runs
                BEGIN
                    SELECT RAISE(ABORT, 'agent run history cannot be deleted');
                END;
                CREATE TRIGGER IF NOT EXISTS agent_run_proposal_clear_guard
                BEFORE UPDATE OF proposal_id, proposal_sha256, status ON agent_runs
                WHEN OLD.proposal_id IS NOT NULL AND NEW.proposal_id IS NULL
                    AND NOT (
                        OLD.status = 'awaiting_review'
                        AND NEW.status = 'running'
                        AND (
                            SELECT decision FROM agent_run_reviews
                            WHERE run_id=OLD.run_id
                            ORDER BY sequence DESC LIMIT 1
                        ) = 'changes_requested'
                    )
                BEGIN
                    SELECT RAISE(ABORT, 'only a changes-requested review may clear the current proposal');
                END;
                CREATE TRIGGER IF NOT EXISTS agent_run_proposal_replace_guard
                BEFORE UPDATE OF proposal_id, proposal_sha256 ON agent_runs
                WHEN OLD.proposal_id IS NOT NULL
                    AND NEW.proposal_id IS NOT NULL
                    AND NEW.proposal_id IS NOT OLD.proposal_id
                BEGIN
                    SELECT RAISE(ABORT, 'proposal revision must be linked from an empty current proposal slot');
                END;
                CREATE TRIGGER IF NOT EXISTS agent_run_events_no_update
                BEFORE UPDATE ON agent_run_events
                BEGIN
                    SELECT RAISE(ABORT, 'agent run events are append-only');
                END;
                CREATE TRIGGER IF NOT EXISTS agent_run_events_no_delete
                BEFORE DELETE ON agent_run_events
                BEGIN
                    SELECT RAISE(ABORT, 'agent run events are append-only');
                END;
                CREATE TRIGGER IF NOT EXISTS agent_run_messages_no_update
                BEFORE UPDATE ON agent_run_messages
                BEGIN
                    SELECT RAISE(ABORT, 'agent run message links are immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS agent_run_messages_no_delete
                BEFORE DELETE ON agent_run_messages
                BEGIN
                    SELECT RAISE(ABORT, 'agent run message links are immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS agent_run_reviews_no_update
                BEFORE UPDATE ON agent_run_reviews
                BEGIN
                    SELECT RAISE(ABORT, 'agent run reviews are append-only');
                END;
                CREATE TRIGGER IF NOT EXISTS agent_run_reviews_no_delete
                BEFORE DELETE ON agent_run_reviews
                BEGIN
                    SELECT RAISE(ABORT, 'agent run reviews are append-only');
                END;
                """
            )

    @staticmethod
    def _event(
        conn: sqlite3.Connection,
        *,
        run_id: str,
        event_type: str,
        actor: str,
        details: dict[str, Any],
        created_at: str,
    ) -> None:
        encoded = _canonical(details)
        if len(encoded.encode("utf-8")) > _MAX_DETAILS_BYTES:
            raise AgentRunError("Agent run event exceeds the storage limit.")
        sequence = conn.execute(
            "SELECT COALESCE(MAX(sequence), 0) + 1 AS n FROM agent_run_events WHERE run_id=?",
            (run_id,),
        ).fetchone()["n"]
        conn.execute(
            """
            INSERT INTO agent_run_events(
                event_id, run_id, sequence, event_type, actor,
                details_json, payload_sha256, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid.uuid4()), run_id, sequence, event_type, actor,
                encoded, hashlib.sha256(encoded.encode("utf-8")).hexdigest(), created_at,
            ),
        )

    def create_run(
        self,
        *,
        work_item_id: str,
        agent_id: str,
        source_branch: str,
        source_sha: str,
        idempotency_key: str,
        actor: str,
        goal_id: str | None = None,
    ) -> tuple[dict[str, Any], bool]:
        clean_work_item = _uuid(work_item_id, "work_item_id")
        clean_goal = _uuid(goal_id, "goal_id") if goal_id is not None else None
        if not isinstance(agent_id, str) or agent_id not in AGENT_IDS:
            raise AgentRunError("agent_id is not a built-in registry identity.")
        clean_actor = _actor(actor)
        if not isinstance(source_branch, str) or not source_branch.strip() or len(source_branch) > 128:
            raise AgentRunError("source_branch is invalid.")
        clean_branch = source_branch.strip()
        if any(ord(c) < 32 or ord(c) == 127 for c in clean_branch):
            raise AgentRunError("source_branch contains control characters.")
        if not isinstance(source_sha, str) or not _GIT_SHA.fullmatch(source_sha):
            raise AgentRunError("source_sha must be a full lowercase Git SHA.")
        if not isinstance(idempotency_key, str) or not _IDEMPOTENCY.fullmatch(idempotency_key):
            raise AgentRunError("idempotency_key is invalid.")

        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            existing = conn.execute(
                "SELECT * FROM agent_runs WHERE idempotency_key=?",
                (idempotency_key,),
            ).fetchone()
            if existing is not None:
                requested = {
                    "work_item_id": clean_work_item,
                    "goal_id": clean_goal,
                    "agent_id": agent_id,
                    "source_branch": clean_branch,
                    "source_sha": source_sha,
                }
                current = {key: existing[key] for key in requested}
                if current != requested:
                    raise AgentRunConflict("idempotency_key is bound to a different run contract.")
                conn.commit()
                run = _run_from_row(existing)
                assert run is not None
                return run, False

            agent = conn.execute(
                """
                SELECT agent_id, status, version, role, provider, model, adapter_version
                FROM agent_registry WHERE agent_id=?
                """,
                (agent_id,),
            ).fetchone()
            if agent is None or agent["status"] != "enabled":
                raise AgentRunError("Only an enabled agent identity may be assigned a run.")
            if not all(agent[field] for field in ("provider", "model", "adapter_version")):
                raise AgentRunError("Enabled agent identity has incomplete provider metadata.")

            work = conn.execute(
                """
                SELECT w.*, p.product_id, p.branch AS product_branch, p.head_sha AS product_head_sha
                FROM portfolio_work_items w
                JOIN portfolio_products p ON p.product_id=w.product_id
                WHERE w.work_item_id=?
                """,
                (clean_work_item,),
            ).fetchone()
            if work is None:
                raise AgentRunError("work_item_id was not found.")
            if work["status"] not in {"queued", "planning", "proposal_ready"}:
                raise AgentRunError("Work item is not in an assignable state.")
            if work["product_branch"] != clean_branch:
                raise AgentRunError("source_branch does not match the registered product branch.")
            if work["product_head_sha"] is None:
                raise AgentRunError("Product registry must have a pinned full head_sha before an agent run is created.")
            if work["product_head_sha"] != source_sha:
                raise AgentRunConflict("source_sha does not match the registered product head.")

            goal = None
            if clean_goal is not None:
                goal = conn.execute(
                    "SELECT * FROM owner_goals WHERE goal_id=?",
                    (clean_goal,),
                ).fetchone()
                if goal is None:
                    raise AgentRunError("goal_id was not found.")

            task_contract = {
                "work_item_id": clean_work_item,
                "product_id": work["product_id"],
                "objective": work["objective"],
                "acceptance_criteria": json.loads(work["acceptance_criteria_json"]),
                "path_allowlist": json.loads(work["path_allowlist_json"]),
                "dependencies": json.loads(work["dependencies_json"]),
                "priority": work["priority"],
                "goal": None if goal is None else {
                    "goal_id": clean_goal,
                    "objective": goal["objective"],
                    "constraints": json.loads(goal["constraints_json"]),
                },
            }
            contract_json = _canonical(task_contract)
            contract_sha = hashlib.sha256(contract_json.encode("utf-8")).hexdigest()
            run_id = str(uuid.uuid4())
            correlation_id = str(uuid.uuid4())
            now = _now()
            conn.execute(
                """
                INSERT INTO agent_runs(
                    run_id, idempotency_key, goal_id, work_item_id, product_id, agent_id,
                    agent_role_snapshot, agent_registry_version, provider_snapshot, model_snapshot,
                    adapter_version_snapshot, correlation_id, source_branch, source_sha,
                    task_contract_sha256, task_contract_json, status, proposal_id,
                    proposal_sha256, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'planned',
                          NULL, NULL, ?, ?)
                """,
                (
                    run_id, idempotency_key, clean_goal, clean_work_item, work["product_id"],
                    agent_id, agent["role"], agent["version"], agent["provider"], agent["model"],
                    agent["adapter_version"], correlation_id, clean_branch, source_sha,
                    contract_sha, contract_json, now, now,
                ),
            )
            self._event(
                conn,
                run_id=run_id,
                event_type="run_created",
                actor=clean_actor,
                details={
                    "goal_id": clean_goal,
                    "work_item_id": clean_work_item,
                    "product_id": work["product_id"],
                    "agent_id": agent_id,
                    "agent_registry_version": agent["version"],
                    "provider": agent["provider"],
                    "model": agent["model"],
                    "source_branch": clean_branch,
                    "source_sha": source_sha,
                    "task_contract_sha256": contract_sha,
                    "provider_dispatch_enabled": False,
                    "execution_enabled": False,
                },
                created_at=now,
            )
            conn.commit()
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            conn.close()
        run = self.get_run(run_id)
        assert run is not None
        return run, True

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        clean_id = _uuid(run_id, "run_id")
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT * FROM agent_runs WHERE run_id=?", (clean_id,)).fetchone()
        return _run_from_row(row)

    def list_runs(
        self,
        *,
        work_item_id: str | None = None,
        goal_id: str | None = None,
        status: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise AgentRunError("limit must be between 1 and 500.")
        clauses: list[str] = []
        params: list[Any] = []
        if work_item_id is not None:
            clauses.append("work_item_id=?")
            params.append(_uuid(work_item_id, "work_item_id"))
        if goal_id is not None:
            clauses.append("goal_id=?")
            params.append(_uuid(goal_id, "goal_id"))
        if status is not None:
            if not isinstance(status, str) or status not in _STATES:
                raise AgentRunError("status is not a recognized agent-run state.")
            clauses.append("status=?")
            params.append(status)
        query = "SELECT * FROM agent_runs"
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY created_at DESC, run_id LIMIT ?"
        params.append(limit)
        with closing(self._connect()) as conn:
            rows = conn.execute(query, params).fetchall()
        return [item for row in rows if (item := _run_from_row(row)) is not None]

    def transition(
        self,
        run_id: str,
        *,
        new_status: str,
        actor: str,
        reason: str,
    ) -> dict[str, Any]:
        clean_id = _uuid(run_id, "run_id")
        clean_actor = _actor(actor)
        clean_reason = _reason(reason)
        if not isinstance(new_status, str) or new_status not in _STATES:
            raise AgentRunError("new_status is not a recognized agent-run state.")
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM agent_runs WHERE run_id=?", (clean_id,)).fetchone()
            if row is None:
                raise AgentRunNotFound("Agent run was not found.")
            current = row["status"]
            if current == new_status:
                conn.commit()
                result = _run_from_row(row)
                assert result is not None
                return result
            if new_status not in _TRANSITIONS[current]:
                raise AgentRunError(f"transition {current} -> {new_status} is not allowed.")
            if new_status == "awaiting_review" and row["proposal_id"] is None:
                raise AgentRunError("A source-bound proposal must be attached before review.")
            now = _now()
            conn.execute(
                "UPDATE agent_runs SET status=?, updated_at=? WHERE run_id=?",
                (new_status, now, clean_id),
            )
            self._event(
                conn,
                run_id=clean_id,
                event_type="run_started" if new_status == "running" else "run_status_changed",
                actor=clean_actor,
                details={"from": current, "to": new_status, "reason": clean_reason},
                created_at=now,
            )
            updated = conn.execute("SELECT * FROM agent_runs WHERE run_id=?", (clean_id,)).fetchone()
            conn.commit()
            result = _run_from_row(updated)
            assert result is not None
            return result
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            conn.close()

    def list_pending_inbox(self, run_id: str, *, limit: int = 100) -> list[dict[str, Any]]:
        """List only supported, unacknowledged messages correlated to one run."""
        clean_run = _uuid(run_id, "run_id")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise AgentRunError("limit must be between 1 and 100.")
        with closing(self._connect()) as conn:
            run = conn.execute(
                "SELECT agent_id, correlation_id FROM agent_runs WHERE run_id=?",
                (clean_run,),
            ).fetchone()
            if run is None:
                raise AgentRunNotFound("Agent run was not found.")
            rows = conn.execute(
                """
                SELECT message_id, message_type, sender_agent_id, recipient_agent_id,
                       correlation_id, task_id, created_at
                FROM agent_messages
                WHERE recipient_agent_id=? AND correlation_id=? AND status='recorded'
                  AND message_type IN ('task_context', 'coordination_note')
                ORDER BY created_at, message_id
                LIMIT ?
                """,
                (run["agent_id"], run["correlation_id"], limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def complete_inbox_message(
        self,
        run_id: str,
        message_id: str,
        reply_message_id: str,
        *,
        outcome: str,
        summary: str,
        actor: str,
    ) -> bool:
        """Atomically link handling/reply, record its result and acknowledge the input.

        The outbound status message is created through AgentMessageLedger first with an
        idempotency key derived from run/message identity. This transaction then fences the
        input message, links both envelopes, writes the immutable handling result and
        acknowledges the input. A retry after a crash can safely reuse the same reply.
        """
        clean_run = _uuid(run_id, "run_id")
        clean_message = _uuid(message_id, "message_id")
        clean_reply = _uuid(reply_message_id, "reply_message_id")
        clean_actor = _actor(actor)
        clean_summary = _reason(summary)
        allowed_outcomes = {
            "context_validated",
            "context_mismatch",
            "coordination_note_acknowledged",
        }
        if outcome not in allowed_outcomes:
            raise AgentRunError("outcome is not supported.")
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            run = conn.execute(
                "SELECT * FROM agent_runs WHERE run_id=?",
                (clean_run,),
            ).fetchone()
            if run is None:
                raise AgentRunNotFound("Agent run was not found.")
            if run["status"] != "running":
                raise AgentRunError("Only a running agent run may process inbox messages.")
            if run["agent_id"] != clean_actor:
                raise AgentRunConflict("Only the assigned agent may complete its inbox message.")
            agent = conn.execute(
                "SELECT status, version FROM agent_registry WHERE agent_id=?",
                (clean_actor,),
            ).fetchone()
            if (
                agent is None
                or agent["status"] != "enabled"
                or agent["version"] != run["agent_registry_version"]
            ):
                raise AgentRunConflict("Assigned agent identity is no longer enabled at the snapshotted version.")

            message = conn.execute(
                "SELECT * FROM agent_messages WHERE message_id=?",
                (clean_message,),
            ).fetchone()
            if (
                message is None
                or message["recipient_agent_id"] != clean_actor
                or message["correlation_id"] != run["correlation_id"]
            ):
                raise AgentRunConflict("Inbox message does not belong to the assigned run identity.")
            if message["status"] != "recorded":
                existing = conn.execute(
                    """
                    SELECT * FROM agent_run_handlings
                    WHERE run_id=? AND message_id=?
                    """,
                    (clean_run, clean_message),
                ).fetchone()
                if existing is not None and existing["reply_message_id"] == clean_reply:
                    conn.commit()
                    return False
                raise AgentRunConflict("Inbox message is not pending acknowledgement.")
            expected_type = {
                "context_validated": "task_context",
                "context_mismatch": "task_context",
                "coordination_note_acknowledged": "coordination_note",
            }[outcome]
            if message["message_type"] != expected_type:
                raise AgentRunConflict("Handling outcome does not match the inbound message type.")
            deliveries = conn.execute(
                """
                SELECT COUNT(*) AS n FROM agent_message_events
                WHERE message_id=? AND event_type='message_delivery_attempted'
                """,
                (clean_message,),
            ).fetchone()["n"]
            if deliveries < 1:
                raise AgentRunError("Inbox message must be delivered before processing.")

            reply = conn.execute(
                "SELECT * FROM agent_messages WHERE message_id=?",
                (clean_reply,),
            ).fetchone()
            if (
                reply is None
                or reply["sender_agent_id"] != clean_actor
                or reply["recipient_agent_id"] != message["sender_agent_id"]
                or reply["correlation_id"] != run["correlation_id"]
                or reply["message_type"] != "status_update"
            ):
                raise AgentRunConflict("Outbound status reply does not match the inbound run message.")
            existing = conn.execute(
                "SELECT * FROM agent_run_handlings WHERE run_id=? AND message_id=?",
                (clean_run, clean_message),
            ).fetchone()
            input_digest = hashlib.sha256(
                (
                    message["message_id"] + "\n" + message["message_type"] + "\n"
                    + message["correlation_id"] + "\n" + message["payload_json"]
                ).encode("utf-8")
            ).hexdigest()
            if existing is not None:
                if (
                    existing["reply_message_id"] == clean_reply
                    and existing["input_sha256"] == input_digest
                    and existing["outcome"] == outcome
                ):
                    conn.commit()
                    return False
                raise AgentRunConflict("Inbox message already has a different handling result.")

            now = _now()
            handling_id = str(uuid.uuid4())
            conn.execute(
                """
                INSERT INTO agent_run_handlings(
                    handling_id, run_id, message_id, reply_message_id, agent_id,
                    input_sha256, outcome, summary, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    handling_id, clean_run, clean_message, clean_reply, clean_actor,
                    input_digest, outcome, clean_summary, now,
                ),
            )
            for linked_id in (clean_message, clean_reply):
                linked = conn.execute(
                    "SELECT 1 FROM agent_run_messages WHERE run_id=? AND message_id=?",
                    (clean_run, linked_id),
                ).fetchone()
                if linked is None:
                    conn.execute(
                        """
                        INSERT INTO agent_run_messages(run_id, message_id, linked_by, linked_at)
                        VALUES (?, ?, ?, ?)
                        """,
                        (clean_run, linked_id, clean_actor, now),
                    )
                    self._event(
                        conn,
                        run_id=clean_run,
                        event_type="message_linked",
                        actor=clean_actor,
                        details={
                            "message_id": linked_id,
                            "handling_id": handling_id,
                            "inbound_message_id": clean_message,
                            "outbound_reply_message_id": clean_reply,
                        },
                        created_at=now,
                    )

            conn.execute(
                """
                UPDATE agent_messages SET status='acknowledged', updated_at=?
                WHERE message_id=? AND status='recorded'
                """,
                (now, clean_message),
            )
            sequence = conn.execute(
                """
                SELECT COALESCE(MAX(sequence), 0) + 1 AS n
                FROM agent_message_events WHERE message_id=?
                """,
                (clean_message,),
            ).fetchone()["n"]
            acknowledgement_details = json.dumps(
                {
                    "recipient_agent_id": clean_actor,
                    "status": "acknowledged",
                    "acknowledgement": "no_provider_agent_run_worker",
                    "handling_id": handling_id,
                },
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            )
            conn.execute(
                """
                INSERT INTO agent_message_events(
                    event_id, message_id, sequence, event_type, actor, details_json, created_at
                ) VALUES (?, ?, ?, 'message_acknowledged', ?, ?, ?)
                """,
                (str(uuid.uuid4()), clean_message, sequence, clean_actor, acknowledgement_details, now),
            )
            self._event(
                conn,
                run_id=clean_run,
                event_type="message_linked",
                actor=clean_actor,
                details={
                    "message_processed": clean_message,
                    "reply_message_id": clean_reply,
                    "handling_id": handling_id,
                    "outcome": outcome,
                    "input_sha256": input_digest,
                },
                created_at=now,
            )
            conn.commit()
            return True
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            conn.close()

    def link_message(self, run_id: str, message_id: str, *, actor: str) -> bool:
        clean_run = _uuid(run_id, "run_id")
        clean_message = _uuid(message_id, "message_id")
        clean_actor = _actor(actor)
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            run = conn.execute("SELECT * FROM agent_runs WHERE run_id=?", (clean_run,)).fetchone()
            if run is None:
                raise AgentRunNotFound("Agent run was not found.")
            msg = conn.execute("SELECT * FROM agent_messages WHERE message_id=?", (clean_message,)).fetchone()
            if msg is None:
                raise AgentRunError("message_id was not found.")
            if msg["correlation_id"] != run["correlation_id"]:
                raise AgentRunConflict("Message correlation_id does not match the agent run.")
            if run["agent_id"] not in {msg["sender_agent_id"], msg["recipient_agent_id"]}:
                raise AgentRunConflict("Message does not involve the assigned run agent.")
            existing = conn.execute(
                "SELECT 1 FROM agent_run_messages WHERE run_id=? AND message_id=?",
                (clean_run, clean_message),
            ).fetchone()
            if existing is not None:
                conn.commit()
                return False
            now = _now()
            conn.execute(
                "INSERT INTO agent_run_messages(run_id, message_id, linked_by, linked_at) VALUES (?, ?, ?, ?)",
                (clean_run, clean_message, clean_actor, now),
            )
            self._event(
                conn,
                run_id=clean_run,
                event_type="message_linked",
                actor=clean_actor,
                details={"message_id": clean_message, "sender_agent_id": msg["sender_agent_id"],
                         "recipient_agent_id": msg["recipient_agent_id"], "correlation_id": msg["correlation_id"]},
                created_at=now,
            )
            conn.commit()
            return True
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            conn.close()

    def attach_proposal(self, run_id: str, proposal_id: str, *, actor: str) -> dict[str, Any]:
        clean_run = _uuid(run_id, "run_id")
        clean_proposal = _uuid(proposal_id, "proposal_id")
        clean_actor = _actor(actor)
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            run = conn.execute("SELECT * FROM agent_runs WHERE run_id=?", (clean_run,)).fetchone()
            if run is None:
                raise AgentRunNotFound("Agent run was not found.")
            proposal = conn.execute(
                """
                SELECT proposal_id, work_item_id, source_sha, artifact_sha256,
                       role, provider, model, adapter_version
                FROM proposal_artifacts WHERE proposal_id=?
                """,
                (clean_proposal,),
            ).fetchone()
            if proposal is None:
                raise AgentRunError("proposal_id was not found.")
            if proposal["work_item_id"] != run["work_item_id"]:
                raise AgentRunConflict("Proposal belongs to a different portfolio work item.")
            if proposal["source_sha"] != run["source_sha"]:
                raise AgentRunConflict("Proposal source_sha does not match the agent run source revision.")
            if proposal["role"] != run["agent_role_snapshot"]:
                raise AgentRunConflict("Proposal role does not match the assigned agent role snapshot.")
            if (
                proposal["provider"] != run["provider_snapshot"]
                or proposal["model"] != run["model_snapshot"]
                or proposal["adapter_version"] != run["adapter_version_snapshot"]
            ):
                raise AgentRunConflict("Proposal provider/model/adapter provenance does not match the assigned agent.")
            if run["status"] not in {"running", "awaiting_review"}:
                raise AgentRunError("A proposal can only be attached to a running or reviewable run.")
            previous_proposal_id = run["proposal_id"]
            if previous_proposal_id == clean_proposal:
                conn.commit()
                result = self.get_run(clean_run)
                assert result is not None
                return result
            already_used = conn.execute(
                "SELECT 1 FROM agent_run_proposals WHERE run_id=? AND proposal_id=?",
                (clean_run, clean_proposal),
            ).fetchone()
            if already_used is not None:
                raise AgentRunConflict("A previously reviewed proposal cannot be reused as a new revision.")
            history_count = conn.execute(
                "SELECT COUNT(*) AS n FROM agent_run_proposals WHERE run_id=?",
                (clean_run,),
            ).fetchone()["n"]
            if history_count:
                latest_review = conn.execute(
                    "SELECT decision FROM agent_run_reviews WHERE run_id=? ORDER BY sequence DESC LIMIT 1",
                    (clean_run,),
                ).fetchone()
                if (
                    run["status"] != "running"
                    or latest_review is None
                    or latest_review["decision"] != "changes_requested"
                    or previous_proposal_id is not None
                ):
                    raise AgentRunConflict(
                        "A replacement proposal requires a preceding changes_requested review."
                    )
            now = _now()
            sequence = conn.execute(
                "SELECT COALESCE(MAX(sequence), 0) + 1 AS n FROM agent_run_proposals WHERE run_id=?",
                (clean_run,),
            ).fetchone()["n"]
            conn.execute(
                """
                INSERT INTO agent_run_proposals(
                    run_id, proposal_id, sequence, proposal_sha256, attached_by, attached_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (clean_run, clean_proposal, sequence, proposal["artifact_sha256"], clean_actor, now),
            )
            conn.execute(
                "UPDATE agent_runs SET proposal_id=?, proposal_sha256=?, updated_at=? WHERE run_id=?",
                (clean_proposal, proposal["artifact_sha256"], now, clean_run),
            )
            self._event(
                conn,
                run_id=clean_run,
                event_type="proposal_attached",
                actor=clean_actor,
                details={
                    "previous_proposal_id": previous_proposal_id,
                    "proposal_id": clean_proposal,
                    "proposal_sha256": proposal["artifact_sha256"],
                    "source_sha": proposal["source_sha"],
                    "work_item_id": proposal["work_item_id"],
                },
                created_at=now,
            )
            conn.commit()
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            conn.close()
        result = self.get_run(clean_run)
        assert result is not None
        return result

    def record_review(
        self,
        run_id: str,
        *,
        reviewer_agent_id: str,
        decision: str,
        evidence_sha256: str,
        reason: str,
        actor: str,
    ) -> dict[str, Any]:
        clean_run = _uuid(run_id, "run_id")
        clean_actor = _actor(actor)
        clean_reason = _reason(reason)
        if not isinstance(reviewer_agent_id, str) or reviewer_agent_id not in AGENT_IDS:
            raise AgentRunError("reviewer_agent_id is not a built-in agent identity.")
        if decision not in _REVIEW_DECISIONS:
            raise AgentRunError("decision is not a supported review decision.")
        if clean_actor != reviewer_agent_id:
            raise AgentRunError("Review actor must match the authenticated reviewer identity.")
        if not isinstance(evidence_sha256, str) or not _SHA256.fullmatch(evidence_sha256):
            raise AgentRunError("evidence_sha256 must be a lowercase SHA-256 digest.")
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            run = conn.execute("SELECT * FROM agent_runs WHERE run_id=?", (clean_run,)).fetchone()
            if run is None:
                raise AgentRunNotFound("Agent run was not found.")
            if run["status"] != "awaiting_review" or run["proposal_id"] is None:
                raise AgentRunError("Run must have a proposal and be awaiting review.")
            if reviewer_agent_id == run["agent_id"]:
                raise AgentRunError("The assigned agent cannot review its own run.")
            reviewer = conn.execute(
                """
                SELECT status, version, role, provider, model, adapter_version
                FROM agent_registry WHERE agent_id=?
                """,
                (reviewer_agent_id,),
            ).fetchone()
            if reviewer is None or reviewer["status"] != "enabled":
                raise AgentRunError("Reviewer identity must be enabled.")
            if reviewer["role"] != "reviewer":
                raise AgentRunError("Only the dedicated reviewer role may review an agent run.")
            if not all(reviewer[field] for field in ("provider", "model", "adapter_version")):
                raise AgentRunError("Reviewer identity has incomplete provider provenance.")
            sequence = conn.execute(
                "SELECT COALESCE(MAX(sequence), 0) + 1 AS n FROM agent_run_reviews WHERE run_id=?",
                (clean_run,),
            ).fetchone()["n"]
            now = _now()
            conn.execute(
                """
                INSERT INTO agent_run_reviews(
                    review_id, run_id, sequence, reviewer_agent_id, reviewer_registry_version,
                    reviewer_provider, reviewer_model, reviewer_adapter_version,
                    decision, evidence_sha256, reason, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (str(uuid.uuid4()), clean_run, sequence, reviewer_agent_id, reviewer["version"],
                 reviewer["provider"], reviewer["model"], reviewer["adapter_version"],
                 decision, evidence_sha256, clean_reason, now),
            )
            current = run["status"]
            target = {
                "approved": "succeeded",
                "rejected": "rejected",
                "changes_requested": "running",
            }[decision]
            if decision == "changes_requested":
                conn.execute(
                    """
                    UPDATE agent_runs
                    SET status=?, proposal_id=NULL, proposal_sha256=NULL, updated_at=?
                    WHERE run_id=?
                    """,
                    (target, now, clean_run),
                )
            else:
                conn.execute(
                    "UPDATE agent_runs SET status=?, updated_at=? WHERE run_id=?",
                    (target, now, clean_run),
                )
            self._event(
                conn,
                run_id=clean_run,
                event_type="review_recorded",
                actor=clean_actor,
                details={
                    "reviewer_agent_id": reviewer_agent_id,
                    "reviewer_registry_version": reviewer["version"],
                    "reviewer_provider": reviewer["provider"],
                    "reviewer_model": reviewer["model"],
                    "reviewer_adapter_version": reviewer["adapter_version"],
                    "reviewed_proposal_id": run["proposal_id"],
                    "reviewed_proposal_sha256": run["proposal_sha256"],
                    "decision": decision,
                    "evidence_sha256": evidence_sha256,
                    "from": current,
                    "to": target,
                    "reason": clean_reason,
                },
                created_at=now,
            )
            updated = conn.execute("SELECT * FROM agent_runs WHERE run_id=?", (clean_run,)).fetchone()
            conn.commit()
            result = _run_from_row(updated)
            assert result is not None
            return result
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            conn.close()

    def list_messages(self, run_id: str) -> list[dict[str, Any]]:
        clean_run = _uuid(run_id, "run_id")
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT m.message_id, m.correlation_id, m.task_id, m.sender_agent_id,
                       m.recipient_agent_id, m.message_type, m.status, m.created_at,
                       l.linked_by, l.linked_at
                FROM agent_run_messages l
                JOIN agent_messages m ON m.message_id=l.message_id
                WHERE l.run_id=?
                ORDER BY l.linked_at, l.message_id
                """,
                (clean_run,),
            ).fetchall()
        return [dict(row) for row in rows]

    def list_proposals(self, run_id: str) -> list[dict[str, Any]]:
        clean_run = _uuid(run_id, "run_id")
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT run_id, proposal_id, sequence, proposal_sha256, attached_by, attached_at
                FROM agent_run_proposals WHERE run_id=? ORDER BY sequence
                """,
                (clean_run,),
            ).fetchall()
        return [dict(row) for row in rows]

    def list_handlings(self, run_id: str) -> list[dict[str, Any]]:
        clean_run = _uuid(run_id, "run_id")
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT handling_id, run_id, message_id, reply_message_id, agent_id,
                       input_sha256, outcome, summary, created_at
                FROM agent_run_handlings WHERE run_id=? ORDER BY created_at, handling_id
                """,
                (clean_run,),
            ).fetchall()
        return [dict(row) for row in rows]

    def list_reviews(self, run_id: str) -> list[dict[str, Any]]:
        clean_run = _uuid(run_id, "run_id")
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT review_id, run_id, sequence, reviewer_agent_id,
                       reviewer_registry_version, reviewer_provider, reviewer_model,
                       reviewer_adapter_version, decision, evidence_sha256, reason, created_at
                FROM agent_run_reviews WHERE run_id=? ORDER BY sequence
                """,
                (clean_run,),
            ).fetchall()
        return [dict(row) for row in rows]

    def list_events(self, run_id: str, *, limit: int = 200) -> list[dict[str, Any]]:
        clean_run = _uuid(run_id, "run_id")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise AgentRunError("limit must be between 1 and 500.")
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT event_id, run_id, sequence, event_type, actor, details_json,
                       payload_sha256, created_at
                FROM agent_run_events WHERE run_id=? ORDER BY sequence LIMIT ?
                """,
                (clean_run, limit),
            ).fetchall()
        return [
            {
                "event_id": row["event_id"],
                "run_id": row["run_id"],
                "sequence": row["sequence"],
                "event_type": row["event_type"],
                "actor": row["actor"],
                "details": json.loads(row["details_json"]),
                "payload_sha256": row["payload_sha256"],
                "created_at": row["created_at"],
            }
            for row in rows
        ]

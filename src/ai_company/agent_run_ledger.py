from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timezone
from typing import Any

from .agent_catalog import AGENT_IDS
from .agent_message_ledger import AgentMessageError, AgentMessageLedger
from .agent_registry import AgentRegistry
from .config import ensure_database_directory
from .owner_goal_ledger import OwnerGoalLedger
from .portfolio_registry import PortfolioError, PortfolioRegistry


_RUN_STATES = frozenset({
    "planned", "running", "awaiting_review", "blocked", "failed", "cancelled",
})
_TRANSITIONS = {
    "planned": frozenset({"running", "blocked", "cancelled"}),
    "running": frozenset({"awaiting_review", "blocked", "failed", "cancelled"}),
    # Success/rejection is deliberately absent until an independent reviewer workflow exists.
    "awaiting_review": frozenset({"blocked", "cancelled"}),
    "blocked": frozenset({"planned", "cancelled"}),
    "failed": frozenset({"planned", "cancelled"}),
    "cancelled": frozenset(),
}
_UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)
_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_ACTOR_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_IDEMPOTENCY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_MAX_JSON_BYTES = 24_000


class AgentRunError(ValueError):
    """A source-bound agent run or lifecycle operation failed validation."""


class AgentRunNotFound(AgentRunError):
    """A requested agent run does not exist."""


class AgentRunConflict(AgentRunError):
    """An idempotency key or immutable run identity conflicts with existing data."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _canonical(value: Any) -> str:
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    if len(encoded.encode("utf-8")) > _MAX_JSON_BYTES:
        raise AgentRunError("Run metadata exceeds its storage size limit.")
    return encoded


def _actor(value: Any) -> str:
    if not isinstance(value, str) or not _ACTOR_RE.fullmatch(value):
        raise AgentRunError("actor must be a validated audit identifier.")
    return value


def _uuid(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _UUID_RE.fullmatch(value):
        raise AgentRunError(f"{field} must be a canonical lowercase UUID.")
    try:
        if str(uuid.UUID(value)) != value:
            raise ValueError
    except (TypeError, ValueError, AttributeError):
        raise AgentRunError(f"{field} must be a canonical lowercase UUID.") from None
    return value


def _run_from_row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {
        "run_id": row["run_id"],
        "work_item_id": row["work_item_id"],
        "goal_id": row["goal_id"],
        "agent_id": row["agent_id"],
        "agent_registry_version": row["agent_registry_version"],
        "agent_role_snapshot": row["agent_role_snapshot"],
        "provider_snapshot": row["provider_snapshot"],
        "model_snapshot": row["model_snapshot"],
        "adapter_version_snapshot": row["adapter_version_snapshot"],
        "source_branch": row["source_branch"],
        "source_sha": row["source_sha"],
        "correlation_id": row["correlation_id"],
        "task_contract": json.loads(row["task_contract_json"]),
        "task_contract_sha256": row["task_contract_sha256"],
        "idempotency_key": row["idempotency_key"],
        "status": row["status"],
        "created_by": row["created_by"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


class AgentRunLedger:
    """Durable agent-run identity bound to a goal, work item and pinned source revision.

    This first run ledger deliberately stores no proposal code or model output. It is a
    governed coordination record; provider dispatch and generated-code execution belong
    to separate, independently gated capabilities.
    """

    def __init__(
        self,
        database_path: str,
        *,
        portfolio: PortfolioRegistry,
        goals: OwnerGoalLedger,
        agents: AgentRegistry,
        messages: AgentMessageLedger,
    ) -> None:
        if not isinstance(database_path, str) or not database_path.strip():
            raise ValueError("database_path must be a non-empty string.")
        self.database_path = database_path
        self.portfolio = portfolio
        self.goals = goals
        self.agents = agents
        self.messages = messages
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
                    work_item_id TEXT NOT NULL REFERENCES portfolio_work_items(work_item_id)
                        ON DELETE RESTRICT,
                    goal_id TEXT REFERENCES owner_goals(goal_id) ON DELETE RESTRICT,
                    agent_id TEXT NOT NULL REFERENCES agent_registry(agent_id)
                        ON DELETE RESTRICT,
                    agent_registry_version INTEGER NOT NULL CHECK (agent_registry_version >= 1),
                    agent_role_snapshot TEXT NOT NULL,
                    provider_snapshot TEXT NOT NULL,
                    model_snapshot TEXT NOT NULL,
                    adapter_version_snapshot TEXT NOT NULL,
                    source_branch TEXT NOT NULL,
                    source_sha TEXT NOT NULL CHECK (length(source_sha)=40),
                    correlation_id TEXT NOT NULL UNIQUE,
                    task_contract_json TEXT NOT NULL,
                    task_contract_sha256 TEXT NOT NULL CHECK (length(task_contract_sha256)=64),
                    idempotency_key TEXT NOT NULL UNIQUE,
                    status TEXT NOT NULL CHECK (
                        status IN (
                            'planned', 'running', 'awaiting_review', 'blocked',
                            'failed', 'cancelled'
                        )
                    ),
                    created_by TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS agent_runs_goal_idx
                    ON agent_runs(goal_id, created_at DESC);
                CREATE INDEX IF NOT EXISTS agent_runs_agent_status_idx
                    ON agent_runs(agent_id, status, created_at DESC);
                CREATE INDEX IF NOT EXISTS agent_runs_work_item_idx
                    ON agent_runs(work_item_id, created_at DESC);

                CREATE TABLE IF NOT EXISTS agent_run_events (
                    event_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL REFERENCES agent_runs(run_id) ON DELETE RESTRICT,
                    sequence INTEGER NOT NULL CHECK (sequence >= 1),
                    event_type TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(run_id, sequence)
                );

                CREATE TABLE IF NOT EXISTS agent_run_messages (
                    run_id TEXT NOT NULL REFERENCES agent_runs(run_id) ON DELETE RESTRICT,
                    message_id TEXT NOT NULL REFERENCES agent_messages(message_id) ON DELETE RESTRICT,
                    linked_by TEXT NOT NULL,
                    linked_at TEXT NOT NULL,
                    PRIMARY KEY(run_id, message_id)
                );

                CREATE TRIGGER IF NOT EXISTS agent_run_identity_immutable
                BEFORE UPDATE OF
                    run_id, work_item_id, goal_id, agent_id, agent_registry_version,
                    agent_role_snapshot, provider_snapshot, model_snapshot,
                    adapter_version_snapshot, source_branch, source_sha, correlation_id,
                    task_contract_json, task_contract_sha256, idempotency_key,
                    created_by, created_at
                ON agent_runs
                BEGIN
                    SELECT RAISE(ABORT, 'agent run identity is immutable');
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

                CREATE TRIGGER IF NOT EXISTS agent_runs_no_delete
                BEFORE DELETE ON agent_runs
                BEGIN
                    SELECT RAISE(ABORT, 'agent runs cannot be deleted');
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
        row = conn.execute(
            "SELECT COALESCE(MAX(sequence), 0) AS n FROM agent_run_events WHERE run_id=?",
            (run_id,),
        ).fetchone()
        sequence = int(row["n"]) + 1
        conn.execute(
            """
            INSERT INTO agent_run_events(
                event_id, run_id, sequence, event_type, actor, details_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid.uuid4()),
                run_id,
                sequence,
                event_type,
                actor,
                _canonical(details),
                created_at,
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
        clean_work_id = _uuid(work_item_id, "work_item_id")
        clean_actor = _actor(actor)
        if goal_id is not None:
            clean_goal_id = _uuid(goal_id, "goal_id")
        else:
            clean_goal_id = None
        if not isinstance(agent_id, str) or agent_id not in AGENT_IDS:
            raise AgentRunError("agent_id is not a registered agent identity.")
        if not isinstance(source_branch, str) or not source_branch.strip() or len(source_branch) > 128:
            raise AgentRunError("source_branch must be a bounded branch name.")
        if not isinstance(source_sha, str) or not _SHA_RE.fullmatch(source_sha):
            raise AgentRunError("source_sha must be a full 40-character lowercase Git SHA.")
        if not isinstance(idempotency_key, str) or not _IDEMPOTENCY_RE.fullmatch(idempotency_key):
            raise AgentRunError("idempotency_key must be 1-128 safe ASCII characters.")

        work = self.portfolio.get_work_item(clean_work_id)
        if work is None:
            raise AgentRunNotFound("Portfolio work item was not found.")
        if work["status"] not in {"queued", "planning"}:
            raise AgentRunError("Work item must be queued or planning before a run can be assigned.")
        if not work["path_allowlist"]:
            raise AgentRunError("Work item must declare an explicit repository path scope.")

        product = self.portfolio.get_product(work["product_id"])
        if product is None:
            raise AgentRunError("The work item's product is not registered.")
        if product["lifecycle_status"] not in {"development", "validation"}:
            raise AgentRunError("Product must be in development or validation before a run can be assigned.")
        if product["release_blockers"]:
            raise AgentRunError("Product has unresolved release blockers.")
        if product["branch"] != source_branch or product["head_sha"] != source_sha:
            raise AgentRunConflict("Requested source branch/SHA does not match the registered product revision.")

        if clean_goal_id is not None:
            goal = self.goals.get_goal(clean_goal_id)
            if goal is None:
                raise AgentRunNotFound("Owner goal was not found.")
            if goal["status"] not in {"planned", "queued", "in_progress"}:
                raise AgentRunError("Owner goal must be planned or active before a run can be assigned.")

        agent = self.agents.get_agent(agent_id)
        if agent is None:
            raise AgentRunNotFound("Agent identity was not found.")
        if agent["status"] != "enabled":
            raise AgentRunError("Only an enabled agent identity can receive a run.")
        if not all(agent.get(key) for key in ("provider", "model", "adapter_version")):
            raise AgentRunError("Enabled agent provider/model/adapter metadata is incomplete.")

        task_contract = {
            "work_item_id": clean_work_id,
            "product_id": work["product_id"],
            "objective": work["objective"],
            "acceptance_criteria": work["acceptance_criteria"],
            "path_allowlist": work["path_allowlist"],
            "dependencies": work["dependencies"],
            "priority": work["priority"],
            "source_branch": source_branch,
            "source_sha": source_sha,
        }
        contract_json = _canonical(task_contract)
        contract_sha = hashlib.sha256(contract_json.encode("utf-8")).hexdigest()
        now = _now()
        run_id = str(uuid.uuid4())
        correlation_id = str(uuid.uuid4())

        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            existing = conn.execute(
                "SELECT * FROM agent_runs WHERE idempotency_key=?",
                (idempotency_key,),
            ).fetchone()
            if existing is not None:
                existing_record = _run_from_row(existing)
                assert existing_record is not None
                requested_identity = {
                    "work_item_id": clean_work_id,
                    "goal_id": clean_goal_id,
                    "agent_id": agent_id,
                    "source_branch": source_branch,
                    "source_sha": source_sha,
                    "task_contract_sha256": contract_sha,
                    "agent_registry_version": agent["version"],
                }
                same = all(existing_record[key] == value for key, value in requested_identity.items())
                if not same:
                    raise AgentRunConflict("Idempotency key belongs to a different source-bound run.")
                conn.commit()
                return existing_record, False

            conn.execute(
                """
                INSERT INTO agent_runs(
                    run_id, work_item_id, goal_id, agent_id, agent_registry_version,
                    agent_role_snapshot, provider_snapshot, model_snapshot,
                    adapter_version_snapshot, source_branch, source_sha, correlation_id,
                    task_contract_json, task_contract_sha256, idempotency_key, status,
                    created_by, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'planned', ?, ?, ?)
                """,
                (
                    run_id,
                    clean_work_id,
                    clean_goal_id,
                    agent_id,
                    agent["version"],
                    agent["role"],
                    agent["provider"],
                    agent["model"],
                    agent["adapter_version"],
                    source_branch,
                    source_sha,
                    correlation_id,
                    contract_json,
                    contract_sha,
                    idempotency_key,
                    clean_actor,
                    now,
                    now,
                ),
            )
            self._event(
                conn,
                run_id=run_id,
                event_type="run_created",
                actor=clean_actor,
                details={
                    "work_item_id": clean_work_id,
                    "goal_id": clean_goal_id,
                    "agent_id": agent_id,
                    "source_branch": source_branch,
                    "source_sha": source_sha,
                    "task_contract_sha256": contract_sha,
                    "provider_dispatch_enabled": False,
                    "code_execution_enabled": False,
                },
                created_at=now,
            )
            row = conn.execute("SELECT * FROM agent_runs WHERE run_id=?", (run_id,)).fetchone()
            conn.commit()
            record = _run_from_row(row)
            assert record is not None
            return record, True
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            conn.close()

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        clean_id = _uuid(run_id, "run_id")
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT * FROM agent_runs WHERE run_id=?", (clean_id,)).fetchone()
        return _run_from_row(row)

    def get_run_by_correlation(self, correlation_id: str) -> dict[str, Any] | None:
        clean_correlation = _uuid(correlation_id, "correlation_id")
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM agent_runs WHERE correlation_id=?",
                (clean_correlation,),
            ).fetchone()
        return _run_from_row(row)

    def list_runs(
        self,
        *,
        status: str | None = None,
        agent_id: str | None = None,
        goal_id: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        if status is not None and status not in _RUN_STATES:
            raise AgentRunError("status is not a recognized agent-run state.")
        if agent_id is not None and agent_id not in AGENT_IDS:
            raise AgentRunError("agent_id is not a registered identity.")
        if goal_id is not None:
            goal_id = _uuid(goal_id, "goal_id")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise AgentRunError("limit must be between 1 and 500.")
        clauses: list[str] = []
        parameters: list[Any] = []
        if status is not None:
            clauses.append("status=?")
            parameters.append(status)
        if agent_id is not None:
            clauses.append("agent_id=?")
            parameters.append(agent_id)
        if goal_id is not None:
            clauses.append("goal_id=?")
            parameters.append(goal_id)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        parameters.append(limit)
        with closing(self._connect()) as conn:
            rows = conn.execute(
                f"SELECT * FROM agent_runs {where} ORDER BY created_at DESC, run_id LIMIT ?",
                parameters,
            ).fetchall()
        return [record for row in rows if (record := _run_from_row(row)) is not None]

    def transition(
        self,
        run_id: str,
        *,
        new_status: str,
        actor: str,
        reason: str,
        expected_agent_id: str | None = None,
    ) -> dict[str, Any]:
        clean_id = _uuid(run_id, "run_id")
        clean_actor = _actor(actor)
        if new_status not in _RUN_STATES:
            raise AgentRunError("new_status is not a recognized agent-run state.")
        if not isinstance(reason, str) or not 5 <= len(reason.strip()) <= 500:
            raise AgentRunError("reason must contain 5-500 characters.")
        if expected_agent_id is not None and expected_agent_id not in AGENT_IDS:
            raise AgentRunError("expected_agent_id is not a registered identity.")

        now = _now()
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM agent_runs WHERE run_id=?", (clean_id,)).fetchone()
            if row is None:
                raise AgentRunNotFound("Agent run was not found.")
            if expected_agent_id is not None and row["agent_id"] != expected_agent_id:
                raise AgentRunNotFound("Agent run was not found.")
            current = row["status"]
            if current == new_status:
                conn.commit()
                record = _run_from_row(row)
                assert record is not None
                return record
            if new_status not in _TRANSITIONS[current]:
                raise AgentRunError(f"Agent-run transition {current} -> {new_status} is not allowed.")
            conn.execute(
                "UPDATE agent_runs SET status=?, updated_at=? WHERE run_id=?",
                (new_status, now, clean_id),
            )
            self._event(
                conn,
                run_id=clean_id,
                event_type="status_changed",
                actor=clean_actor,
                details={"from": current, "to": new_status, "reason": reason.strip()},
                created_at=now,
            )
            updated = conn.execute("SELECT * FROM agent_runs WHERE run_id=?", (clean_id,)).fetchone()
            conn.commit()
            record = _run_from_row(updated)
            assert record is not None
            return record
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            conn.close()

    def fail_assigned_run_with_work_item(
        self, run_id: str, *, agent_id: str
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Atomically fail an assigned run and cancel its linked work item."""
        clean_id = _uuid(run_id, "run_id")
        clean_actor = _actor(agent_id)
        if clean_actor not in AGENT_IDS:
            raise AgentRunNotFound("Assigned agent run was not found.")

        now = _now()
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            run_row = conn.execute(
                "SELECT * FROM agent_runs WHERE run_id=?", (clean_id,)
            ).fetchone()
            if run_row is None or run_row["agent_id"] != clean_actor:
                raise AgentRunNotFound("Assigned agent run was not found.")
            work_id = run_row["work_item_id"]
            work_row = conn.execute(
                "SELECT * FROM portfolio_work_items WHERE work_item_id=?", (work_id,)
            ).fetchone()
            if work_row is None:
                raise AgentRunNotFound("Assigned run work item was not found.")

            run_status = run_row["status"]
            work_status = work_row["status"]
            if run_status not in {"running", "failed"}:
                raise AgentRunError(
                    "Only a running or already failed run can use this failure transition."
                )
            if work_status not in {"queued", "planning", "cancelled"}:
                raise AgentRunError(
                    "The assigned work item is not eligible for failure closure."
                )

            if work_status != "cancelled":
                conn.execute(
                    "UPDATE portfolio_work_items SET status=?, updated_at=? WHERE work_item_id=?",
                    ("cancelled", now, work_id),
                )
                self.portfolio._record_event(
                    conn,
                    entity_type="work_item",
                    entity_id=work_id,
                    event_type="status_changed",
                    actor=clean_actor,
                    details={
                        "from": work_status,
                        "to": "cancelled",
                        "reason": "Assigned local agent stopped after a bounded inference failure.",
                    },
                )

            if run_status != "failed":
                if "failed" not in _TRANSITIONS[run_status]:
                    raise AgentRunError(
                        f"Agent-run transition {run_status} -> failed is not allowed."
                    )
                conn.execute(
                    "UPDATE agent_runs SET status=?, updated_at=? WHERE run_id=?",
                    ("failed", now, clean_id),
                )
                self._event(
                    conn,
                    run_id=clean_id,
                    event_type="status_changed",
                    actor=clean_actor,
                    details={
                        "from": run_status,
                        "to": "failed",
                        "reason": (
                            "Assigned agent stopped after local inference or result validation "
                            "failed."
                        ),
                    },
                    created_at=now,
                )

            updated_run_row = conn.execute(
                "SELECT * FROM agent_runs WHERE run_id=?", (clean_id,)
            ).fetchone()
            conn.commit()
            run_record = _run_from_row(updated_run_row)
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            conn.close()

        work_record = self.portfolio.get_work_item(work_id)
        if run_record is None or work_record is None:
            raise AgentRunError("The failed run closure could not be re-read after commit.")
        return run_record, work_record

    def start_assigned_run(self, run_id: str, *, agent_id: str) -> dict[str, Any]:
        clean_id = _uuid(run_id, "run_id")
        if agent_id not in AGENT_IDS:
            raise AgentRunNotFound("Assigned agent run was not found.")
        run = self.get_run(clean_id)
        if run is None or run["agent_id"] != agent_id:
            raise AgentRunNotFound("Assigned agent run was not found.")

        profile = self.agents.get_agent(agent_id)
        matches_snapshot = (
            profile is not None
            and profile["status"] == "enabled"
            and profile["version"] == run["agent_registry_version"]
            and profile["role"] == run["agent_role_snapshot"]
            and profile["provider"] == run["provider_snapshot"]
            and profile["model"] == run["model_snapshot"]
            and profile["adapter_version"] == run["adapter_version_snapshot"]
        )
        if not matches_snapshot:
            if run["status"] == "planned":
                self.transition(
                    clean_id,
                    new_status="blocked",
                    actor=agent_id,
                    reason="Assigned agent registry identity no longer matches the run snapshot.",
                    expected_agent_id=agent_id,
                )
            raise AgentRunError(
                "Assigned agent is disabled or its registry identity changed after run creation."
            )
        return self.transition(
            clean_id,
            new_status="running",
            actor=agent_id,
            reason="Assigned agent started its source-bound run.",
            expected_agent_id=agent_id,
        )

    def link_message(self, run_id: str, message_id: str, *, actor: str) -> bool:
        clean_run = _uuid(run_id, "run_id")
        clean_message = _uuid(message_id, "message_id")
        clean_actor = _actor(actor)
        run = self.get_run(clean_run)
        if run is None:
            raise AgentRunNotFound("Agent run was not found.")
        message = self.messages.get_message(clean_message)
        if message is None:
            raise AgentRunNotFound("Agent message was not found.")
        if message["correlation_id"] != run["correlation_id"]:
            raise AgentRunConflict("Message correlation does not match the source-bound run.")
        if run["agent_id"] not in {
            message["sender_agent_id"], message["recipient_agent_id"]
        }:
            raise AgentRunConflict("Assigned agent must participate in a linked run message.")
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            existing = conn.execute(
                "SELECT 1 FROM agent_run_messages WHERE run_id=? AND message_id=?",
                (clean_run, clean_message),
            ).fetchone()
            if existing is not None:
                conn.commit()
                return False
            conn.execute(
                """
                INSERT INTO agent_run_messages(run_id, message_id, linked_by, linked_at)
                VALUES (?, ?, ?, ?)
                """,
                (clean_run, clean_message, clean_actor, _now()),
            )
            self._event(
                conn,
                run_id=clean_run,
                event_type="message_linked",
                actor=clean_actor,
                details={"message_id": clean_message, "message_type": message["message_type"]},
                created_at=_now(),
            )
            conn.commit()
            return True
        except sqlite3.IntegrityError as exc:
            if conn.in_transaction:
                conn.rollback()
            raise AgentRunConflict("Run message link conflicted with immutable history.") from exc
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            conn.close()

    def list_messages(self, run_id: str, *, limit: int = 100) -> list[dict[str, Any]]:
        clean_run = _uuid(run_id, "run_id")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise AgentRunError("limit must be between 1 and 500.")
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT message_id, linked_by, linked_at
                FROM agent_run_messages
                WHERE run_id=?
                ORDER BY linked_at ASC, message_id
                LIMIT ?
                """,
                (clean_run, limit),
            ).fetchall()
        messages = []
        for row in rows:
            message = self.messages.get_message(row["message_id"])
            if message is not None:
                messages.append({**message, "linked_by": row["linked_by"], "linked_at": row["linked_at"]})
        return messages

    def list_events(self, run_id: str, *, limit: int = 200) -> list[dict[str, Any]]:
        clean_run = _uuid(run_id, "run_id")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise AgentRunError("limit must be between 1 and 500.")
        with closing(self._connect()) as conn:
            exists = conn.execute(
                "SELECT 1 FROM agent_runs WHERE run_id=?", (clean_run,)
            ).fetchone()
            if exists is None:
                raise AgentRunNotFound("Agent run was not found.")
            rows = conn.execute(
                """
                SELECT event_id, run_id, sequence, event_type, actor, details_json, created_at
                FROM agent_run_events
                WHERE run_id=?
                ORDER BY sequence
                LIMIT ?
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
                "created_at": row["created_at"],
            }
            for row in rows
        ]

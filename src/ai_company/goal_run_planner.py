from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timedelta, timezone
from typing import Any

from .agent_message_ledger import AgentMessageLedger
from .agent_registry import AgentRegistry
from .agent_run_ledger import AgentRunLedger
from .agent_run_worker import NoProviderAgentRunHandler
from .config import ensure_database_directory
from .owner_goal_ledger import OwnerGoalLedger
from .portfolio_registry import PortfolioRegistry
from .work_queue import WorkItem, WorkQueue


_GOAL_UUID = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)
_TASK_ID = re.compile(r"^[a-z][a-z0-9_-]{1,63}$")
_ACTOR = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_SLOT_TTL = timedelta(minutes=10)

# Capability labels are part of the owner-managed registry contract. A matching role
# alone is insufficient: enabled status, declared capabilities and least-privilege scopes
# must all agree before an agent can be selected.
_ROLE_REQUIREMENTS: dict[str, tuple[str, frozenset[str]]] = {
    "architect": ("architecture_planning", frozenset({"task:read", "message:receive", "message:send", "task:plan"})),
    "implementer": ("bounded_task_work", frozenset({"task:read", "message:receive", "message:send", "artifact:propose"})),
    "test_engineer": ("test_authoring", frozenset({"task:read", "message:receive", "message:send", "artifact:propose"})),
    "reviewer": ("independent_review", frozenset({"task:read", "message:receive", "message:send", "review:read", "review:submit"})),
}
_PLANNER_REQUIREMENTS = (
    "task_planning",
    frozenset({"task:assign", "message:send"}),
)
_ASSIGNMENT_TERMINAL_RUN_STATES = frozenset({"succeeded", "rejected", "cancelled"})


class GoalRunPlannerError(ValueError):
    """A goal-plan task could not be matched to a safe run assignment."""


class GoalRunAssignmentConflict(GoalRunPlannerError):
    """An immutable goal/task assignment or agent slot conflicts with another run."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _actor(value: Any) -> str:
    if not isinstance(value, str) or not _ACTOR.fullmatch(value):
        raise GoalRunPlannerError("actor must be a validated audit identifier.")
    return value


def _goal_id(value: Any) -> str:
    if not isinstance(value, str) or not _GOAL_UUID.fullmatch(value):
        raise GoalRunPlannerError("goal_id must be a canonical lowercase UUID.")
    return value


def _task_id(value: Any) -> str:
    if not isinstance(value, str) or not _TASK_ID.fullmatch(value):
        raise GoalRunPlannerError("plan_task_id must be a lowercase task identifier.")
    return value


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _read_iso(value: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed.astimezone(timezone.utc)


class GoalTaskAssignmentLedger:
    """Immutable mapping from an owner plan task to its run, with one active agent slot."""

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
                CREATE TABLE IF NOT EXISTS goal_task_agent_slots (
                    agent_id TEXT PRIMARY KEY REFERENCES agent_registry(agent_id) ON DELETE RESTRICT,
                    assignment_key TEXT NOT NULL UNIQUE,
                    goal_id TEXT NOT NULL REFERENCES owner_goals(goal_id) ON DELETE RESTRICT,
                    plan_task_id TEXT NOT NULL,
                    run_id TEXT UNIQUE REFERENCES agent_runs(run_id) ON DELETE RESTRICT,
                    reserved_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS goal_task_assignments (
                    assignment_id TEXT PRIMARY KEY,
                    goal_id TEXT NOT NULL REFERENCES owner_goals(goal_id) ON DELETE RESTRICT,
                    plan_task_id TEXT NOT NULL,
                    work_item_id TEXT NOT NULL REFERENCES portfolio_work_items(work_item_id) ON DELETE RESTRICT,
                    run_id TEXT NOT NULL UNIQUE REFERENCES agent_runs(run_id) ON DELETE RESTRICT,
                    planner_agent_id TEXT NOT NULL REFERENCES agent_registry(agent_id) ON DELETE RESTRICT,
                    assigned_agent_id TEXT NOT NULL REFERENCES agent_registry(agent_id) ON DELETE RESTRICT,
                    task_context_message_id TEXT NOT NULL UNIQUE REFERENCES agent_messages(message_id) ON DELETE RESTRICT,
                    queue_item_id TEXT NOT NULL,
                    source_branch TEXT NOT NULL,
                    source_sha TEXT NOT NULL CHECK (length(source_sha)=40),
                    created_by TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(goal_id, plan_task_id),
                    UNIQUE(work_item_id)
                );

                CREATE INDEX IF NOT EXISTS idx_goal_task_assignments_goal
                    ON goal_task_assignments(goal_id, created_at);
                CREATE INDEX IF NOT EXISTS idx_goal_task_assignments_agent
                    ON goal_task_assignments(assigned_agent_id, created_at DESC);

                CREATE TABLE IF NOT EXISTS goal_task_assignment_events (
                    event_id TEXT PRIMARY KEY,
                    assignment_id TEXT NOT NULL REFERENCES goal_task_assignments(assignment_id) ON DELETE RESTRICT,
                    sequence INTEGER NOT NULL CHECK (sequence >= 1),
                    event_type TEXT NOT NULL CHECK (event_type IN ('task_assigned')),
                    actor TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    payload_sha256 TEXT NOT NULL CHECK (length(payload_sha256)=64),
                    created_at TEXT NOT NULL,
                    UNIQUE(assignment_id, sequence)
                );

                CREATE TRIGGER IF NOT EXISTS goal_task_assignments_no_update
                BEFORE UPDATE ON goal_task_assignments
                BEGIN
                    SELECT RAISE(ABORT, 'goal task assignments are immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS goal_task_assignments_no_delete
                BEFORE DELETE ON goal_task_assignments
                BEGIN
                    SELECT RAISE(ABORT, 'goal task assignments are immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS goal_task_assignment_events_no_update
                BEFORE UPDATE ON goal_task_assignment_events
                BEGIN
                    SELECT RAISE(ABORT, 'goal task assignment events are append-only');
                END;
                CREATE TRIGGER IF NOT EXISTS goal_task_assignment_events_no_delete
                BEFORE DELETE ON goal_task_assignment_events
                BEGIN
                    SELECT RAISE(ABORT, 'goal task assignment events are append-only');
                END;
                """
            )

    def get_assignment(self, goal_id: str, plan_task_id: str) -> dict[str, Any] | None:
        clean_goal = _goal_id(goal_id)
        clean_task = _task_id(plan_task_id)
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM goal_task_assignments WHERE goal_id=? AND plan_task_id=?",
                (clean_goal, clean_task),
            ).fetchone()
        return dict(row) if row is not None else None

    def get_reservation(self, assignment_key: str) -> dict[str, Any] | None:
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM goal_task_agent_slots WHERE assignment_key=?",
                (assignment_key,),
            ).fetchone()
        return dict(row) if row is not None else None

    def reserve_agent(
        self,
        *,
        agent_id: str,
        assignment_key: str,
        goal_id: str,
        plan_task_id: str,
    ) -> dict[str, Any]:
        clean_goal = _goal_id(goal_id)
        clean_task = _task_id(plan_task_id)
        now_dt = datetime.now(timezone.utc)
        now = now_dt.isoformat(timespec="microseconds")
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            same = conn.execute(
                "SELECT * FROM goal_task_agent_slots WHERE assignment_key=?",
                (assignment_key,),
            ).fetchone()
            if same is not None:
                if same["agent_id"] != agent_id or same["goal_id"] != clean_goal or same["plan_task_id"] != clean_task:
                    raise GoalRunAssignmentConflict("assignment_key is already reserved for a different identity.")
                conn.commit()
                return dict(same)

            current = conn.execute(
                "SELECT * FROM goal_task_agent_slots WHERE agent_id=?",
                (agent_id,),
            ).fetchone()
            if current is not None:
                release_slot = False
                if current["run_id"] is not None:
                    run = conn.execute(
                        "SELECT status FROM agent_runs WHERE run_id=?",
                        (current["run_id"],),
                    ).fetchone()
                    release_slot = run is not None and run["status"] in _ASSIGNMENT_TERMINAL_RUN_STATES
                else:
                    reserved_at = _read_iso(current["reserved_at"])
                    release_slot = reserved_at is not None and now_dt - reserved_at > _SLOT_TTL
                if not release_slot:
                    raise GoalRunAssignmentConflict(
                        "The selected agent already has a reserved or active assignment."
                    )
                conn.execute(
                    "DELETE FROM goal_task_agent_slots WHERE agent_id=?",
                    (agent_id,),
                )

            conn.execute(
                """
                INSERT INTO goal_task_agent_slots(
                    agent_id, assignment_key, goal_id, plan_task_id, run_id, reserved_at
                ) VALUES (?, ?, ?, ?, NULL, ?)
                """,
                (agent_id, assignment_key, clean_goal, clean_task, now),
            )
            row = conn.execute(
                "SELECT * FROM goal_task_agent_slots WHERE assignment_key=?",
                (assignment_key,),
            ).fetchone()
            conn.commit()
            assert row is not None
            return dict(row)
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            conn.close()

    def bind_run(self, assignment_key: str, run_id: str) -> None:
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT run_id FROM goal_task_agent_slots WHERE assignment_key=?",
                (assignment_key,),
            ).fetchone()
            if row is None:
                raise GoalRunAssignmentConflict("Agent assignment slot was not reserved.")
            if row["run_id"] is not None and row["run_id"] != run_id:
                raise GoalRunAssignmentConflict("Agent assignment slot is bound to another run.")
            conn.execute(
                "UPDATE goal_task_agent_slots SET run_id=? WHERE assignment_key=?",
                (run_id, assignment_key),
            )
            conn.commit()
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            conn.close()

    def record_assignment(
        self,
        *,
        goal_id: str,
        plan_task_id: str,
        work_item_id: str,
        run_id: str,
        planner_agent_id: str,
        assigned_agent_id: str,
        task_context_message_id: str,
        queue_item_id: str,
        source_branch: str,
        source_sha: str,
        actor: str,
        reason: str,
    ) -> tuple[dict[str, Any], bool]:
        clean_goal = _goal_id(goal_id)
        clean_task = _task_id(plan_task_id)
        clean_actor = _actor(actor)
        if not isinstance(reason, str) or not 5 <= len(reason.strip()) <= 500:
            raise GoalRunPlannerError("reason must contain 5-500 characters.")
        clean_reason = reason.strip()
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            existing = conn.execute(
                "SELECT * FROM goal_task_assignments WHERE goal_id=? AND plan_task_id=?",
                (clean_goal, clean_task),
            ).fetchone()
            requested = {
                "work_item_id": work_item_id,
                "run_id": run_id,
                "planner_agent_id": planner_agent_id,
                "assigned_agent_id": assigned_agent_id,
                "task_context_message_id": task_context_message_id,
                "queue_item_id": queue_item_id,
                "source_branch": source_branch,
                "source_sha": source_sha,
            }
            if existing is not None:
                if any(existing[key] != value for key, value in requested.items()):
                    raise GoalRunAssignmentConflict("Plan task already has a different immutable assignment.")
                conn.commit()
                return dict(existing), False

            now = _now()
            assignment_id = str(uuid.uuid4())
            conn.execute(
                """
                INSERT INTO goal_task_assignments(
                    assignment_id, goal_id, plan_task_id, work_item_id, run_id,
                    planner_agent_id, assigned_agent_id, task_context_message_id,
                    queue_item_id, source_branch, source_sha, created_by, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    assignment_id, clean_goal, clean_task, work_item_id, run_id,
                    planner_agent_id, assigned_agent_id, task_context_message_id,
                    queue_item_id, source_branch, source_sha, clean_actor, now,
                ),
            )
            details = {
                **requested,
                "goal_id": clean_goal,
                "plan_task_id": clean_task,
                "assignment_id": assignment_id,
                "automatic_agent_selection": True,
                "reason": clean_reason,
                "provider_dispatch_enabled": False,
                "code_execution": False,
            }
            encoded = _canonical(details)
            conn.execute(
                """
                INSERT INTO goal_task_assignment_events(
                    event_id, assignment_id, sequence, event_type, actor,
                    details_json, payload_sha256, created_at
                ) VALUES (?, ?, 1, 'task_assigned', ?, ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()), assignment_id, clean_actor, encoded,
                    hashlib.sha256(encoded.encode("utf-8")).hexdigest(), now,
                ),
            )
            row = conn.execute(
                "SELECT * FROM goal_task_assignments WHERE assignment_id=?",
                (assignment_id,),
            ).fetchone()
            conn.commit()
            assert row is not None
            return dict(row), True
        except sqlite3.IntegrityError as exc:
            if conn.in_transaction:
                conn.rollback()
            raise GoalRunAssignmentConflict("Goal task or product work item already has an assignment.") from exc
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            conn.close()

    def get_assignment_for_work_item(self, work_item_id: str) -> dict[str, Any] | None:
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM goal_task_assignments WHERE work_item_id=?",
                (work_item_id,),
            ).fetchone()
        return dict(row) if row is not None else None

    def list_assignments(self, goal_id: str, *, limit: int = 100) -> list[dict[str, Any]]:
        clean_goal = _goal_id(goal_id)
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise GoalRunPlannerError("limit must be between 1 and 500.")
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT * FROM goal_task_assignments
                WHERE goal_id=?
                ORDER BY created_at, plan_task_id
                LIMIT ?
                """,
                (clean_goal, limit),
            ).fetchall()
        return [dict(row) for row in rows]


class GoalRunPlanner:
    """Map a persisted goal-plan task to one enabled, capability-compatible agent.

    The planner is deterministic and provider-free. It requires an exact matching queued
    portfolio work item and a pinned source SHA. Agent selection is automatic, but it will
    not infer a task scope or assign an agent with missing capability metadata.
    """

    def __init__(
        self,
        database_path: str,
        *,
        goals: OwnerGoalLedger,
        portfolio: PortfolioRegistry,
        agents: AgentRegistry,
        runs: AgentRunLedger,
        messages: AgentMessageLedger,
        no_provider_handler: NoProviderAgentRunHandler,
        assignment_ledger: GoalTaskAssignmentLedger | None = None,
    ) -> None:
        self.database_path = database_path
        self.goals = goals
        self.portfolio = portfolio
        self.agents = agents
        self.runs = runs
        self.messages = messages
        self.no_provider_handler = no_provider_handler
        self.assignments = assignment_ledger or GoalTaskAssignmentLedger(database_path)

    def _select_planner_agent(self) -> dict[str, Any]:
        candidates = [
            item for item in self.agents.list_agents(status="enabled", limit=100)
            if item["role"] == "executive"
            and _PLANNER_REQUIREMENTS[0] in item["capabilities"]
            and _PLANNER_REQUIREMENTS[1].issubset(set(item["declared_scopes"]))
        ]
        if not candidates:
            raise GoalRunPlannerError(
                "No enabled executive identity has task_planning capability and task:assign/message:send scopes."
            )
        return sorted(candidates, key=lambda item: item["agent_id"])[0]

    def _select_assignee(self, role: str) -> dict[str, Any]:
        requirements = _ROLE_REQUIREMENTS.get(role)
        if requirements is None:
            raise GoalRunPlannerError("This plan role has no registered no-provider assignment capability.")
        capability, scopes = requirements
        active_counts: dict[str, int] = {}
        for status in ("planned", "running", "awaiting_review", "blocked", "failed"):
            for run in self.runs.list_runs(status=status, limit=500):
                active_counts[run["agent_id"]] = active_counts.get(run["agent_id"], 0) + 1

        candidates = [
            item for item in self.agents.list_agents(status="enabled", limit=100)
            if item["role"] == role
            and capability in item["capabilities"]
            and scopes.issubset(set(item["declared_scopes"]))
            and active_counts.get(item["agent_id"], 0) == 0
        ]
        if not candidates:
            raise GoalRunPlannerError(
                f"No enabled, idle {role} identity has the required capability and declared scopes."
            )
        return sorted(candidates, key=lambda item: (active_counts.get(item["agent_id"], 0), item["agent_id"]))[0]

    def _find_work_item(self, plan_task: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
        matches: list[tuple[dict[str, Any], dict[str, Any]]] = []
        for status in ("queued", "planning"):
            for work in self.portfolio.list_work_items(status=status, limit=500):
                if (
                    work["objective"] == plan_task["objective"]
                    and work["acceptance_criteria"] == plan_task["acceptance_criteria"]
                ):
                    product = self.portfolio.get_product(work["product_id"])
                    if product is not None:
                        matches.append((work, product))
        if not matches:
            raise GoalRunPlannerError(
                "No queued/planning portfolio work item exactly matches the plan task objective and acceptance criteria."
            )
        if len(matches) != 1:
            raise GoalRunPlannerError(
                "Multiple portfolio work items match this plan task; automatic assignment is ambiguous."
            )
        work, product = matches[0]
        if self.assignments.get_assignment_for_work_item(work["work_item_id"]) is not None:
            raise GoalRunAssignmentConflict(
                "Matched portfolio work item already belongs to an immutable goal-task assignment."
            )
        if work["status"] not in {"queued", "planning"}:
            raise GoalRunPlannerError("Matched portfolio work item is not assignable.")
        if product["lifecycle_status"] not in {"development", "validation"}:
            raise GoalRunPlannerError("Product lifecycle must be development or validation before assignment.")
        if product["release_blockers"]:
            raise GoalRunPlannerError("Product has release blockers; clear them before agent assignment.")
        if not product["head_sha"]:
            raise GoalRunPlannerError("Product source head_sha must be pinned before agent assignment.")
        if not work["path_allowlist"]:
            raise GoalRunPlannerError("A plan task requires an explicit repository path allowlist.")
        return work, product

    def assign_ready_tasks(
        self,
        goal_id: str,
        *,
        actor: str,
        reason: str,
        max_assignments: int = 20,
    ) -> dict[str, Any]:
        """Assign every currently dependency-ready plan task within a bounded batch.

        Plan order is deterministic and no task is inferred. A dependency must already
        have an immutable assignment whose run reached `succeeded` via the separate
        reviewer gate. Tasks without an idle capability-compatible identity remain
        pending; ambiguous source/work-item matches are returned as blocked entries.
        """
        clean_goal = _goal_id(goal_id)
        clean_actor = _actor(actor)
        if not isinstance(reason, str) or not 5 <= len(reason.strip()) <= 500:
            raise GoalRunPlannerError("reason must contain 5-500 characters.")
        if isinstance(max_assignments, bool) or not isinstance(max_assignments, int):
            raise GoalRunPlannerError("max_assignments must be an integer.")
        if not 1 <= max_assignments <= 20:
            raise GoalRunPlannerError("max_assignments must be between 1 and 20.")

        goal = self.goals.get_goal(clean_goal)
        if goal is None:
            raise GoalRunPlannerError("Owner goal was not found.")
        if goal["status"] not in {"planned", "queued", "in_progress"}:
            raise GoalRunPlannerError("Goal must have a persisted plan before assignment.")
        plan = goal["dependency_plan"]
        if not plan:
            raise GoalRunPlannerError("Owner goal has no persisted dependency plan.")

        assigned: list[dict[str, Any]] = []
        pending: list[dict[str, str]] = []
        blocked: list[dict[str, str]] = []
        visited: set[str] = set()

        for task in plan:
            task_id = task["task_id"]
            visited.add(task_id)
            existing = self.assignments.get_assignment(clean_goal, task_id)
            if existing is not None:
                run = self.runs.get_run(existing["run_id"])
                if run is None:
                    blocked.append({"task_id": task_id, "reason": "assigned_run_missing"})
                continue

            dependencies_ready = True
            for dependency_id in task["depends_on"]:
                dependency = self.assignments.get_assignment(clean_goal, dependency_id)
                if dependency is None:
                    dependencies_ready = False
                    break
                dependency_run = self.runs.get_run(dependency["run_id"])
                if dependency_run is None or dependency_run["status"] != "succeeded":
                    dependencies_ready = False
                    break
            if not dependencies_ready:
                pending.append({"task_id": task_id, "reason": "dependencies_not_review_approved"})
                continue

            if len(assigned) >= max_assignments:
                pending.append({"task_id": task_id, "reason": "assignment_batch_limit_reached"})
                continue

            try:
                result = self.assign_task(
                    clean_goal,
                    task_id,
                    actor=clean_actor,
                    reason=reason,
                )
            except GoalRunAssignmentConflict:
                pending.append({"task_id": task_id, "reason": "agent_or_work_item_already_reserved"})
            except GoalRunPlannerError as exc:
                # Do not persist raw exception text into an audit payload. It may contain
                # future data from source metadata; use a bounded machine code instead.
                message = str(exc).lower()
                if "no enabled executive" in message:
                    code = "no_enabled_planner_identity"
                elif "no enabled, idle" in message or "reservation" in message:
                    code = "no_eligible_idle_agent"
                else:
                    code = "source_or_work_item_preflight_blocked"
                blocked.append({"task_id": task_id, "reason": code})
            else:
                if result["created"]:
                    assigned.append({
                        "task_id": task_id,
                        "assignment_id": result["assignment"]["assignment_id"],
                        "run_id": result["run"]["run_id"],
                        "agent_id": result["assignment"]["assigned_agent_id"],
                        "queue_item_id": result["queue_item"]["id"],
                    })

        return {
            "goal_id": clean_goal,
            "assigned_count": len(assigned),
            "assigned": assigned,
            "pending": pending,
            "blocked": blocked,
            "remaining_count": len(pending) + len(blocked),
            "provider_calls": 0,
            "code_execution": False,
            "automatic_agent_selection": True,
        }

    def assign_task(
        self,
        goal_id: str,
        plan_task_id: str,
        *,
        actor: str,
        reason: str,
    ) -> dict[str, Any]:
        clean_goal = _goal_id(goal_id)
        clean_task_id = _task_id(plan_task_id)
        clean_actor = _actor(actor)
        if not isinstance(reason, str) or not 5 <= len(reason.strip()) <= 500:
            raise GoalRunPlannerError("reason must contain 5-500 characters.")
        goal = self.goals.get_goal(clean_goal)
        if goal is None:
            raise GoalRunPlannerError("Owner goal was not found.")
        existing = self.assignments.get_assignment(clean_goal, clean_task_id)
        if existing is not None:
            if goal["status"] == "planned":
                self.goals.transition_goal(
                    clean_goal,
                    new_status="queued",
                    actor=clean_actor,
                    reason="An existing immutable plan-task assignment was recovered.",
                )
            queue_item = self.no_provider_handler.queue.get(existing["queue_item_id"])
            return {
                "assignment": existing,
                "run": self.runs.get_run(existing["run_id"]),
                "queue_item": (
                    {"id": queue_item.id, "status": queue_item.status, "task_type": queue_item.task_type}
                    if queue_item is not None
                    else None
                ),
                "created": False,
                "automatic_agent_selection": True,
                "provider_calls": 0,
                "code_execution": False,
            }

        if goal["status"] not in {"planned", "queued", "in_progress"}:
            raise GoalRunPlannerError("Goal must have a persisted dependency plan before task assignment.")
        plan_tasks = goal["dependency_plan"]
        plan_task = next((item for item in plan_tasks if item["task_id"] == clean_task_id), None)
        if plan_task is None:
            raise GoalRunPlannerError("plan_task_id is not part of the persisted owner goal plan.")
        for dependency_id in plan_task["depends_on"]:
            dependency = self.assignments.get_assignment(clean_goal, dependency_id)
            if dependency is None:
                raise GoalRunPlannerError(f"Dependency task {dependency_id} has not been assigned.")
            dependency_run = self.runs.get_run(dependency["run_id"])
            if dependency_run is None or dependency_run["status"] != "succeeded":
                raise GoalRunPlannerError(f"Dependency task {dependency_id} has not passed independent review.")

        work, product = self._find_work_item(plan_task)
        planner = self._select_planner_agent()
        assignment_key = f"goal-task:{clean_goal}:{clean_task_id}"
        reservation = self.assignments.get_reservation(assignment_key)
        if reservation is not None:
            if reservation["goal_id"] != clean_goal or reservation["plan_task_id"] != clean_task_id:
                raise GoalRunAssignmentConflict("Assignment reservation is bound to a different plan task.")
            assignee = self.agents.get_agent(reservation["agent_id"])
            requirements = _ROLE_REQUIREMENTS.get(plan_task["assigned_role"])
            if requirements is None:
                raise GoalRunPlannerError("This plan role has no registered no-provider assignment capability.")
            capability, scopes = requirements
            if (
                assignee is None
                or assignee["status"] != "enabled"
                or assignee["role"] != plan_task["assigned_role"]
                or capability not in assignee["capabilities"]
                or not scopes.issubset(set(assignee["declared_scopes"]))
            ):
                raise GoalRunPlannerError(
                    "Previously reserved agent no longer satisfies the role capability and scope contract."
                )
        else:
            assignee = self._select_assignee(plan_task["assigned_role"])
            self.assignments.reserve_agent(
                agent_id=assignee["agent_id"],
                assignment_key=assignment_key,
                goal_id=clean_goal,
                plan_task_id=clean_task_id,
            )
            reservation = self.assignments.get_reservation(assignment_key)
            assert reservation is not None

        run = self.runs.get_run(reservation["run_id"]) if reservation["run_id"] else None
        if run is None:
            run, _ = self.runs.create_run(
                work_item_id=work["work_item_id"],
                goal_id=clean_goal,
                agent_id=assignee["agent_id"],
                source_branch=product["branch"],
                source_sha=product["head_sha"],
                idempotency_key=f"goal-task-run:{clean_goal}:{clean_task_id}",
                actor=clean_actor,
            )
            self.assignments.bind_run(assignment_key, run["run_id"])

        context_message, _ = self.messages.record_message(
            sender_agent_id=planner["agent_id"],
            recipient_agent_id=assignee["agent_id"],
            message_type="task_context",
            correlation_id=run["correlation_id"],
            task_id=clean_task_id,
            payload={
                "objective": plan_task["objective"],
                "acceptance_criteria": plan_task["acceptance_criteria"],
            },
            idempotency_key=f"goal-task-context:{clean_goal}:{clean_task_id}",
            actor=planner["agent_id"],
            require_enabled_agents=True,
        )
        self.runs.link_message(run["run_id"], context_message["message_id"], actor=planner["agent_id"])
        queue_item = self.no_provider_handler.enqueue_run(run["run_id"])
        assignment, created = self.assignments.record_assignment(
            goal_id=clean_goal,
            plan_task_id=clean_task_id,
            work_item_id=work["work_item_id"],
            run_id=run["run_id"],
            planner_agent_id=planner["agent_id"],
            assigned_agent_id=assignee["agent_id"],
            task_context_message_id=context_message["message_id"],
            queue_item_id=queue_item.id,
            source_branch=product["branch"],
            source_sha=product["head_sha"],
            actor=clean_actor,
            reason=reason,
        )
        if goal["status"] == "planned":
            self.goals.transition_goal(
                clean_goal,
                new_status="queued",
                actor=clean_actor,
                reason="A persisted goal-plan task was assigned to an enabled specialist.",
            )
        return {
            "assignment": assignment,
            "run": run,
            "message": context_message,
            "queue_item": {
                "id": queue_item.id,
                "status": queue_item.status,
                "task_type": queue_item.task_type,
            },
            "created": created,
            "automatic_agent_selection": True,
            "provider_calls": 0,
            "code_execution": False,
        }


_GOAL_ASSIGNMENT_TASK_TYPE = "goal_task_assignment"
_TRIGGER_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$")


class GoalTaskAssignmentHandler:
    """Durable queue adapter for automatic goal-plan task assignment batches."""

    def __init__(self, queue: WorkQueue, planner: GoalRunPlanner) -> None:
        self.queue = queue
        self.planner = planner

    def enqueue_goal(
        self,
        goal_id: str,
        *,
        trigger_id: str,
        reason: str,
    ) -> WorkItem:
        clean_goal = _goal_id(goal_id)
        if not isinstance(trigger_id, str) or not _TRIGGER_ID.fullmatch(trigger_id):
            raise GoalRunPlannerError("trigger_id must be a safe 1-64 character identifier.")
        if not isinstance(reason, str) or not 5 <= len(reason.strip()) <= 500:
            raise GoalRunPlannerError("reason must contain 5-500 characters.")
        clean_reason = reason.strip()
        goal = self.planner.goals.get_goal(clean_goal)
        if goal is None:
            raise GoalRunPlannerError("Owner goal was not found.")
        if goal["status"] not in {"planned", "queued", "in_progress"}:
            raise GoalRunPlannerError("Goal must have a persisted plan before assignment can be queued.")
        if not goal["dependency_plan"]:
            raise GoalRunPlannerError("Owner goal has no persisted dependency plan.")
        plan_sha256 = hashlib.sha256(
            _canonical(goal["dependency_plan"]).encode("utf-8")
        ).hexdigest()
        idempotency_key = f"goal-task-assignment:{clean_goal}:{trigger_id}"
        return self.queue.enqueue(
            _GOAL_ASSIGNMENT_TASK_TYPE,
            {
                "goal_id": clean_goal,
                "trigger_id": trigger_id,
                "plan_sha256": plan_sha256,
                "reason": clean_reason,
            },
            idempotency_key=idempotency_key,
            max_attempts=3,
            max_outstanding=10,
        )

    async def handle(self, item: WorkItem) -> dict[str, Any]:
        if item.task_type != _GOAL_ASSIGNMENT_TASK_TYPE or set(item.payload) != {
            "goal_id", "trigger_id", "plan_sha256", "reason"
        }:
            raise GoalRunPlannerError("Queue payload does not match the goal assignment contract.")
        goal_id = _goal_id(item.payload["goal_id"])
        trigger_id = item.payload["trigger_id"]
        plan_sha256 = item.payload["plan_sha256"]
        reason = item.payload["reason"]
        if not isinstance(trigger_id, str) or not _TRIGGER_ID.fullmatch(trigger_id):
            raise GoalRunPlannerError("Queue trigger_id is invalid.")
        if not isinstance(reason, str) or not 5 <= len(reason.strip()) <= 500:
            raise GoalRunPlannerError("Queue reason is invalid.")
        if not isinstance(plan_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", plan_sha256):
            raise GoalRunPlannerError("Queue plan_sha256 is invalid.")
        goal = self.planner.goals.get_goal(goal_id)
        if goal is None:
            raise GoalRunPlannerError("Owner goal was not found.")
        actual_sha256 = hashlib.sha256(
            _canonical(goal["dependency_plan"]).encode("utf-8")
        ).hexdigest()
        if actual_sha256 != plan_sha256:
            raise GoalRunAssignmentConflict("Persisted goal plan changed after the assignment batch was queued.")
        return {
            **self.planner.assign_ready_tasks(
                goal_id,
                actor="goal-run-planner",
                reason=reason,
                max_assignments=20,
            ),
            "trigger_id": trigger_id,
            "queue_item_id": item.id,
        }

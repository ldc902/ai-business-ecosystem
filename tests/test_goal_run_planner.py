from __future__ import annotations

import asyncio
import sqlite3

import pytest

from ai_company.agent_message_ledger import AgentMessageLedger
from ai_company.agent_registry import AgentRegistry
from ai_company.agent_run_ledger import AgentRunLedger
from ai_company.agent_run_worker import NoProviderAgentRunHandler
from ai_company.goal_run_planner import (
    GoalRunAssignmentConflict,
    GoalRunPlanner,
    GoalRunPlannerError,
    GoalTaskAssignmentHandler,
    GoalTaskAssignmentLedger,
)
from ai_company.operational_controls import OperationalControlLedger
from ai_company.owner_goal_ledger import OwnerGoalLedger
from ai_company.portfolio_registry import PortfolioRegistry
from ai_company.proposal_artifacts import ProposalArtifactStore
from ai_company.work_queue import WorkQueue


ACTOR = "test-human-owner"
SOURCE_SHA = "a" * 40


def enable_agent(
    registry: AgentRegistry,
    agent_id: str,
    *,
    role: str,
    capabilities: list[str],
    scopes: list[str],
) -> None:
    registry.configure_agent(
        agent_id,
        display_name=f"{agent_id.title()} Specialist",
        role=role,
        provider="ollama_local",
        model="qwen3:1.7b",
        adapter_version="ollama-local-v1",
        modalities=["text"],
        capabilities=capabilities,
        declared_scopes=scopes,
        actor=ACTOR,
        reason="Configure the identity for goal-run planner tests.",
    )
    registry.transition_agent(
        agent_id,
        new_status="enabled",
        actor=ACTOR,
        reason="Enable the identity for goal-run planner tests.",
    )


def task(
    task_id: str,
    objective: str,
    role: str = "implementer",
    dependencies: list[str] | None = None,
) -> dict:
    return {
        "task_id": task_id,
        "title": f"Task {task_id}",
        "objective": objective,
        "assigned_role": role,
        "depends_on": dependencies or [],
        "acceptance_criteria": [
            f"Acceptance criterion for {task_id} is satisfied.",
        ],
    }


def setup_planner(tmp_path, *, agents=("implementer",), head_sha=SOURCE_SHA, blockers=None):
    database = str(tmp_path / "goal-run-planner.sqlite3")
    OperationalControlLedger(database)
    queue = WorkQueue(database, enforce_operational_controls=True)
    portfolio = PortfolioRegistry(database)
    goals = OwnerGoalLedger(database)
    registry = AgentRegistry(database)
    messages = AgentMessageLedger(database)
    ProposalArtifactStore(database)
    runs = AgentRunLedger(database)

    enable_agent(
        registry,
        "executive",
        role="executive",
        capabilities=["task_planning"],
        scopes=["task:assign", "message:send"],
    )
    for agent_id in agents:
        if agent_id == "implementer":
            enable_agent(
                registry,
                agent_id,
                role="implementer",
                capabilities=["bounded_task_work"],
                scopes=["task:read", "message:receive", "message:send", "artifact:propose"],
            )
        elif agent_id == "test_engineer":
            enable_agent(
                registry,
                agent_id,
                role="test_engineer",
                capabilities=["test_authoring"],
                scopes=["task:read", "message:receive", "message:send", "artifact:propose"],
            )
        elif agent_id == "architect":
            enable_agent(
                registry,
                agent_id,
                role="architect",
                capabilities=["architecture_planning"],
                scopes=["task:read", "message:receive", "message:send", "task:plan"],
            )
        elif agent_id == "reviewer":
            enable_agent(
                registry,
                agent_id,
                role="reviewer",
                capabilities=["independent_review"],
                scopes=["task:read", "message:receive", "message:send", "review:read", "review:submit"],
            )
        else:
            raise AssertionError(f"Unsupported test agent fixture: {agent_id}")

    product = portfolio.register_product(
        product_id="planner_test_product",
        name="Planner Test Product",
        description="A product fixture for deterministic goal-run assignment tests.",
        repository_url="https://github.com/example/planner-test-product",
        branch="feat/planner-test-product",
        lifecycle_status="development",
        release_blockers=blockers or [],
        platforms=["linux"],
        head_sha=head_sha,
        actor=ACTOR,
    )
    owner_goal, _ = goals.create_goal(
        objective="Complete a governed multi-step product work plan.",
        constraints=["Only use registered source revisions.", "Do not call model providers."],
        priority=80,
        idempotency_key="planner-owner-goal",
        actor=ACTOR,
    )
    goals.transition_goal(
        owner_goal["goal_id"],
        new_status="planning",
        actor=ACTOR,
        reason="Begin owner-authored dependency planning.",
    )

    no_provider = NoProviderAgentRunHandler(queue, runs, messages, registry)
    assignments = GoalTaskAssignmentLedger(database)
    planner = GoalRunPlanner(
        database,
        goals=goals,
        portfolio=portfolio,
        agents=registry,
        runs=runs,
        messages=messages,
        no_provider_handler=no_provider,
        assignment_ledger=assignments,
    )
    return {
        "database": database,
        "queue": queue,
        "portfolio": portfolio,
        "goals": goals,
        "registry": registry,
        "messages": messages,
        "runs": runs,
        "assignments": assignments,
        "no_provider": no_provider,
        "planner": planner,
        "product": product,
        "goal": owner_goal,
    }


def add_work_item(context, item: dict, *, key: str):
    work = context["portfolio"].create_work_item(
        product_id=context["product"]["product_id"],
        objective=item["objective"],
        acceptance_criteria=item["acceptance_criteria"],
        path_allowlist=["docs/README.md"],
        priority=70,
        idempotency_key=key,
        actor=ACTOR,
    )
    return context["portfolio"].transition_work_item(
        work["work_item_id"],
        new_status="queued",
        actor=ACTOR,
        reason="Queue the exact owner-plan work item for agent assignment.",
    )


def record_plan(context, tasks: list[dict]):
    return context["goals"].record_plan(
        context["goal"]["goal_id"],
        tasks=tasks,
        actor=ACTOR,
        rationale="Owner authored a dependency plan with explicit acceptance criteria.",
    )


def test_planner_assigns_exact_matching_work_to_enabled_capability_compatible_agent(tmp_path):
    context = setup_planner(tmp_path)
    planned_task = task(
        "implement_docs",
        "Implement the documented feature using the pinned product source.",
    )
    record_plan(context, [planned_task])
    work = add_work_item(context, planned_task, key="planner-work-1")

    result = context["planner"].assign_task(
        context["goal"]["goal_id"],
        "implement_docs",
        actor=ACTOR,
        reason="Automatically select an enabled implementer for this explicit owner task.",
    )

    assert result["created"] is True
    assert result["automatic_agent_selection"] is True
    assert result["provider_calls"] == 0
    assert result["code_execution"] is False
    assert result["assignment"]["work_item_id"] == work["work_item_id"]
    assert result["assignment"]["assigned_agent_id"] == "implementer"
    assert result["assignment"]["planner_agent_id"] == "executive"
    assert result["run"]["agent_id"] == "implementer"
    assert result["run"]["goal_id"] == context["goal"]["goal_id"]
    assert result["run"]["source_sha"] == SOURCE_SHA
    assert result["queue_item"]["task_type"] == "agent_run_no_provider"
    assert result["queue_item"]["status"] == "pending"
    assert context["goals"].get_goal(context["goal"]["goal_id"])["status"] == "queued"

    context_message = context["messages"].get_message(
        result["assignment"]["task_context_message_id"]
    )
    assert context_message["sender_agent_id"] == "executive"
    assert context_message["recipient_agent_id"] == "implementer"
    assert context_message["message_type"] == "task_context"
    assert context_message["payload"]["objective"] == planned_task["objective"]
    assert context_message["payload"]["acceptance_criteria"] == planned_task["acceptance_criteria"]
    assert context_message["correlation_id"] == result["run"]["correlation_id"]


def test_assignment_replay_returns_same_run_message_and_queue_item(tmp_path):
    context = setup_planner(tmp_path)
    planned_task = task("one_task", "Complete a single idempotent goal assignment.")
    record_plan(context, [planned_task])
    add_work_item(context, planned_task, key="planner-replay-work")

    first = context["planner"].assign_task(
        context["goal"]["goal_id"], "one_task", actor=ACTOR,
        reason="Assign the planned task exactly once.",
    )
    replay = context["planner"].assign_task(
        context["goal"]["goal_id"], "one_task", actor=ACTOR,
        reason="Retry after an interrupted owner request.",
    )

    assert first["created"] is True
    assert replay["created"] is False
    assert replay["assignment"]["assignment_id"] == first["assignment"]["assignment_id"]
    assert replay["run"]["run_id"] == first["run"]["run_id"]
    assert replay["queue_item"]["id"] == first["queue_item"]["id"]
    assert len(context["messages"].list_messages(
        recipient_agent_id="implementer",
        status="recorded",
    )) == 1


def test_assign_ready_tasks_assigns_independent_tasks_to_different_specialists(tmp_path):
    context = setup_planner(tmp_path, agents=("implementer", "test_engineer"))
    first_task = task("implement_task", "Implement the requested bounded feature.", "implementer")
    second_task = task("test_task", "Author regression tests for the requested feature.", "test_engineer")
    record_plan(context, [first_task, second_task])
    add_work_item(context, first_task, key="planner-independent-work-1")
    add_work_item(context, second_task, key="planner-independent-work-2")

    batch = context["planner"].assign_ready_tasks(
        context["goal"]["goal_id"],
        actor=ACTOR,
        reason="Assign all currently ready independent tasks.",
    )

    assert batch["assigned_count"] == 2
    assert {item["agent_id"] for item in batch["assigned"]} == {
        "implementer", "test_engineer"
    }
    assert batch["pending"] == []
    assert batch["blocked"] == []
    assert batch["provider_calls"] == 0
    assert batch["code_execution"] is False


def test_dependent_plan_task_waits_until_predecessor_run_is_independently_approved(tmp_path):
    context = setup_planner(tmp_path)
    first_task = task("first_task", "Complete the prerequisite bounded implementation.")
    second_task = task(
        "second_task",
        "Complete the dependent verification task after implementation approval.",
        "implementer",
        ["first_task"],
    )
    record_plan(context, [first_task, second_task])
    add_work_item(context, first_task, key="planner-dependent-work-1")
    add_work_item(context, second_task, key="planner-dependent-work-2")

    with pytest.raises(GoalRunPlannerError, match="has not been assigned"):
        context["planner"].assign_task(
            context["goal"]["goal_id"],
            "second_task",
            actor=ACTOR,
            reason="Attempt dependent assignment before prerequisite approval.",
        )

    first = context["planner"].assign_task(
        context["goal"]["goal_id"],
        "first_task",
        actor=ACTOR,
        reason="Assign the first prerequisite task.",
    )
    batch = context["planner"].assign_ready_tasks(
        context["goal"]["goal_id"],
        actor=ACTOR,
        reason="Re-evaluate dependency readiness.",
    )

    assert first["run"]["status"] == "planned"
    assert batch["assigned_count"] == 0
    assert batch["pending"] == [
        {"task_id": "second_task", "reason": "dependencies_not_review_approved"}
    ]


def test_no_idle_specialist_is_not_overassigned_across_parallel_plan_tasks(tmp_path):
    context = setup_planner(tmp_path, agents=("implementer",))
    first_task = task("implement_a", "Implement the first independent feature.")
    second_task = task("implement_b", "Implement the second independent feature.")
    record_plan(context, [first_task, second_task])
    add_work_item(context, first_task, key="planner-capacity-work-1")
    add_work_item(context, second_task, key="planner-capacity-work-2")

    batch = context["planner"].assign_ready_tasks(
        context["goal"]["goal_id"],
        actor=ACTOR,
        reason="Assign ready work only within specialist capacity.",
    )

    assert batch["assigned_count"] == 1
    assert len(batch["blocked"]) == 1
    assert batch["blocked"][0]["reason"] == "no_eligible_idle_agent"
    assert len(context["assignments"].list_assignments(context["goal"]["goal_id"])) == 1


def test_ambiguous_or_unpinned_work_items_are_never_assigned_automatically(tmp_path):
    context = setup_planner(tmp_path)
    planned_task = task("unique_task", "Implement one specific source-bound change.")
    record_plan(context, [planned_task])
    add_work_item(context, planned_task, key="planner-ambiguous-work-1")
    add_work_item(context, planned_task, key="planner-ambiguous-work-2")

    with pytest.raises(GoalRunPlannerError, match="Multiple portfolio work items"):
        context["planner"].assign_task(
            context["goal"]["goal_id"], "unique_task", actor=ACTOR,
            reason="Reject ambiguous product work matching.",
        )

    other = setup_planner(
        tmp_path / "unpinned",
        head_sha=None,
    )
    unpinned_task = task("unpinned_task", "Implement a task without a pinned repository revision.")
    record_plan(other, [unpinned_task])
    add_work_item(other, unpinned_task, key="planner-unpinned-work")
    with pytest.raises(GoalRunPlannerError, match="pinned"):
        other["planner"].assign_task(
            other["goal"]["goal_id"], "unpinned_task", actor=ACTOR,
            reason="Reject unpinned source assignment.",
        )


def test_assignment_requires_enabled_planner_identity_and_exact_declared_capability(tmp_path):
    context = setup_planner(tmp_path, agents=())
    planned_task = task("missing_agent", "Implement the work only a configured specialist can do.")
    record_plan(context, [planned_task])
    add_work_item(context, planned_task, key="planner-no-agent-work")

    with pytest.raises(GoalRunPlannerError, match="No enabled, idle implementer"):
        context["planner"].assign_task(
            context["goal"]["goal_id"], "missing_agent", actor=ACTOR,
            reason="Refuse assignment without an enabled specialist.",
        )

    context["registry"].transition_agent(
        "executive",
        new_status="paused",
        actor=ACTOR,
        reason="Pause the planner identity for fail-closed testing.",
    )
    paused_planner = context["planner"].assign_ready_tasks(
        context["goal"]["goal_id"], actor=ACTOR,
        reason="Refuse planning without the required coordinator identity.",
    )
    assert paused_planner["assigned_count"] == 0
    assert paused_planner["blocked"] == [
        {"task_id": "missing_agent", "reason": "no_enabled_planner_identity"}
    ]


def test_product_release_blockers_prevent_goal_task_assignment(tmp_path):
    context = setup_planner(tmp_path, blockers=["owner source-revision verification pending"])
    planned_task = task("blocked_product", "Implement work on a product with release blockers.")
    record_plan(context, [planned_task])
    add_work_item(context, planned_task, key="planner-blocked-product-work")

    with pytest.raises(GoalRunPlannerError, match="release blockers"):
        context["planner"].assign_task(
            context["goal"]["goal_id"], "blocked_product", actor=ACTOR,
            reason="Do not assign while product release blockers remain.",
        )


def test_assignment_history_is_immutable_and_binds_one_work_item_per_task(tmp_path):
    context = setup_planner(tmp_path)
    planned_task = task("immutable_task", "Create an immutable task assignment record.")
    record_plan(context, [planned_task])
    work = add_work_item(context, planned_task, key="planner-immutable-work")
    result = context["planner"].assign_task(
        context["goal"]["goal_id"], "immutable_task", actor=ACTOR,
        reason="Create a durable immutable goal task assignment.",
    )

    assert context["assignments"].get_assignment_for_work_item(work["work_item_id"])["assignment_id"] == result["assignment"]["assignment_id"]
    events = context["assignments"].list_assignments(context["goal"]["goal_id"])
    assert len(events) == 1
    with sqlite3.connect(context["database"]) as conn:
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            conn.execute(
                "UPDATE goal_task_assignments SET assigned_agent_id='reviewer' WHERE assignment_id=?",
                (result["assignment"]["assignment_id"],),
            )



def test_goal_assignment_queue_is_idempotent_and_worker_assigns_ready_tasks(tmp_path):
    context = setup_planner(tmp_path)
    planned_task = task("queued_task", "Automatically assign a ready goal plan task.")
    record_plan(context, [planned_task])
    work = add_work_item(context, planned_task, key="planner-queued-work")
    handler = GoalTaskAssignmentHandler(context["queue"], context["planner"])

    queued = handler.enqueue_goal(
        context["goal"]["goal_id"],
        trigger_id="owner-request",
        reason="Owner starts automatic assignment for the persisted goal plan.",
    )
    replay = handler.enqueue_goal(
        context["goal"]["goal_id"],
        trigger_id="owner-request",
        reason="Retry the same owner assignment request idempotently.",
    )

    assert queued.id == replay.id
    assert queued.task_type == "goal_task_assignment"
    assert queued.status == "pending"

    result = asyncio.run(handler.handle(queued))

    assert result["assigned_count"] == 1
    assert result["assigned"][0]["task_id"] == "queued_task"
    assert result["assigned"][0]["agent_id"] == "implementer"
    assert result["provider_calls"] == 0
    assert result["code_execution"] is False
    assert context["assignments"].get_assignment_for_work_item(work["work_item_id"]) is not None


def test_goal_assignment_queue_rejects_stale_plan_fingerprint(tmp_path):
    import json

    context = setup_planner(tmp_path)
    planned_task = task("stale_plan_task", "Keep the queued assignment tied to exact plan bytes.")
    record_plan(context, [planned_task])
    add_work_item(context, planned_task, key="planner-stale-plan-work")
    handler = GoalTaskAssignmentHandler(context["queue"], context["planner"])
    queued = handler.enqueue_goal(
        context["goal"]["goal_id"],
        trigger_id="owner-request-stale",
        reason="Queue assignment against a persisted dependency plan.",
    )

    with sqlite3.connect(context["database"]) as conn:
        conn.execute(
            "UPDATE owner_goals SET dependency_plan_json=? WHERE goal_id=?",
            (
                json.dumps(
                    [{
                        **planned_task,
                        "objective": "A different task contract that was never queued.",
                    }],
                    sort_keys=True,
                    separators=(",", ":"),
                ),
                context["goal"]["goal_id"],
            ),
        )

    with pytest.raises(GoalRunAssignmentConflict, match="plan changed"):
        asyncio.run(handler.handle(queued))



def test_goal_assignment_queue_is_idempotent_and_worker_assigns_ready_tasks(tmp_path):
    context = setup_planner(tmp_path)
    planned_task = task("queued_task", "Automatically assign a ready goal plan task.")
    record_plan(context, [planned_task])
    work = add_work_item(context, planned_task, key="planner-queued-work")
    handler = GoalTaskAssignmentHandler(context["queue"], context["planner"])

    queued = handler.enqueue_goal(
        context["goal"]["goal_id"],
        trigger_id="owner-request",
        reason="Owner starts automatic assignment for the persisted goal plan.",
    )
    replay = handler.enqueue_goal(
        context["goal"]["goal_id"],
        trigger_id="owner-request",
        reason="Retry the same owner assignment request idempotently.",
    )

    assert queued.id == replay.id
    assert queued.task_type == "goal_task_assignment"
    assert queued.status == "pending"

    result = asyncio.run(handler.handle(queued))

    assert result["assigned_count"] == 1
    assert result["assigned"][0]["task_id"] == "queued_task"
    assert result["assigned"][0]["agent_id"] == "implementer"
    assert result["provider_calls"] == 0
    assert result["code_execution"] is False
    assert context["assignments"].get_assignment_for_work_item(work["work_item_id"]) is not None


def test_goal_assignment_queue_rejects_stale_plan_fingerprint(tmp_path):
    import json

    context = setup_planner(tmp_path)
    planned_task = task("stale_plan_task", "Keep the queued assignment tied to exact plan bytes.")
    record_plan(context, [planned_task])
    add_work_item(context, planned_task, key="planner-stale-plan-work")
    handler = GoalTaskAssignmentHandler(context["queue"], context["planner"])
    queued = handler.enqueue_goal(
        context["goal"]["goal_id"],
        trigger_id="owner-request-stale",
        reason="Queue assignment against a persisted dependency plan.",
    )

    with sqlite3.connect(context["database"]) as conn:
        conn.execute(
            "UPDATE owner_goals SET dependency_plan_json=? WHERE goal_id=?",
            (
                json.dumps(
                    [{
                        **planned_task,
                        "objective": "A different task contract that was never queued.",
                    }],
                    sort_keys=True,
                    separators=(",", ":"),
                ),
                context["goal"]["goal_id"],
            ),
        )

    with pytest.raises(GoalRunAssignmentConflict, match="plan changed"):
        asyncio.run(handler.handle(queued))

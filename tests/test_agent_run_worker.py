from __future__ import annotations

import asyncio

import pytest

from ai_company.agent_message_ledger import AgentMessageLedger
from ai_company.agent_registry import AgentRegistry
from ai_company.agent_run_ledger import AgentRunLedger
from ai_company.agent_run_worker import NoProviderAgentRunError, NoProviderAgentRunHandler
from ai_company.goal_run_planner import GoalRunPlanner, GoalRunPlannerError
from ai_company.owner_goal_ledger import OwnerGoalLedger
from ai_company.portfolio_registry import PortfolioRegistry
from ai_company.work_queue import WorkQueue


ACTOR = "test-owner"
SHA = "a" * 40
BRANCH = "feature/agent-run-worker-test"


def _configure(registry: AgentRegistry, agent_id: str, role: str, capabilities: list[str], scopes: list[str]):
    registry.configure_agent(
        agent_id,
        display_name=f"{agent_id.title()} Test Agent",
        role=role,
        provider="ollama_local",
        model="offline-mock",
        adapter_version="mock-v1",
        modalities=["text"],
        capabilities=capabilities,
        declared_scopes=scopes,
        actor=ACTOR,
        reason="Configure a deterministic no-provider integration test identity.",
    )
    registry.transition_agent(
        agent_id,
        new_status="enabled",
        actor=ACTOR,
        reason="Enable the test agent for the source-bound run.",
    )


def _setup(tmp_path, *, create_plan: bool = False, with_dependency: bool = False):
    database = str(tmp_path / "agent-run-worker.sqlite3")
    portfolio = PortfolioRegistry(database)
    goals = OwnerGoalLedger(database)
    registry = AgentRegistry(database)
    messages = AgentMessageLedger(database)
    queue = WorkQueue(database)

    product = portfolio.register_product(
        product_id="agent_run_worker_product",
        name="Agent Run Worker Test Product",
        description="A fixture used to test deterministic source-bound task handoff.",
        repository_url="https://github.com/example/agent-run-worker-product",
        branch=BRANCH,
        lifecycle_status="development",
        platforms=["linux"],
        head_sha=SHA,
        actor=ACTOR,
    )
    work = portfolio.create_work_item(
        product_id=product["product_id"],
        objective="Validate a bounded source-bound task before local agent processing.",
        acceptance_criteria=[
            "The task context matches the immutable objective.",
            "The task remains tied to the registered source revision.",
        ],
        path_allowlist=["docs/README.md"],
        dependencies=[],
        priority=80,
        idempotency_key="agent-run-worker-work-v1",
        actor=ACTOR,
    )
    work = portfolio.transition_work_item(
        work["work_item_id"],
        new_status="queued",
        actor=ACTOR,
        reason="Queue the exact product work item for the worker test.",
    )

    dependent_work = None
    if with_dependency:
        dependent_work = portfolio.create_work_item(
            product_id=product["product_id"],
            objective="Build on the first task only after its owner-reviewed acceptance.",
            acceptance_criteria=[
                "The dependent task is pinned to the same registered source revision.",
                "The planner verifies the prerequisite owner-adjudication state.",
            ],
            path_allowlist=["src/ai_company/dependent.py"],
            dependencies=[work["work_item_id"]],
            priority=70,
            idempotency_key="agent-run-worker-dependent-work-v1",
            actor=ACTOR,
        )
        dependent_work = portfolio.transition_work_item(
            dependent_work["work_item_id"],
            new_status="queued",
            actor=ACTOR,
            reason="Queue the dependent product work item for the dependency test.",
        )
    goal, _ = goals.create_goal(
        objective="Exercise the goal-to-durable-agent-worker handoff.",
        constraints=["Keep the first execution stage provider-free."],
        priority=80,
        idempotency_key="agent-run-worker-goal-v1",
        actor=ACTOR,
    )

    _configure(
        registry, "executive", "executive",
        ["task_planning"], ["task:assign", "message:send"],
    )
    _configure(
        registry, "implementer", "implementer",
        ["bounded_task_work"],
        ["task:read", "message:receive", "message:send", "artifact:propose"],
    )

    runs = AgentRunLedger(
        database,
        portfolio=portfolio,
        goals=goals,
        agents=registry,
        messages=messages,
    )
    handler = NoProviderAgentRunHandler(queue, runs, messages, registry)

    if create_plan:
        goals.transition_goal(
            goal["goal_id"],
            new_status="planning",
            actor=ACTOR,
            reason="Begin the owner-authored task plan for this integration test.",
        )
        goals.record_plan(
            goal["goal_id"],
            tasks=[
                {
                    "task_id": "bounded_change",
                    "title": "Validate the task handoff",
                    "objective": work["objective"],
                    "assigned_role": "implementer",
                    "depends_on": [],
                    "acceptance_criteria": work["acceptance_criteria"],
                },
                *(
                    [{
                        "task_id": "dependent_change",
                        "title": "Execute the dependent work",
                        "objective": dependent_work["objective"],
                        "assigned_role": "implementer",
                        "depends_on": ["bounded_change"],
                        "acceptance_criteria": dependent_work["acceptance_criteria"],
                    }]
                    if dependent_work is not None
                    else []
                ),
            ],
            actor=ACTOR,
            rationale="Use the exact queued portfolio work contracts.",
        )
        planner = GoalRunPlanner(
            database,
            goals=goals,
            portfolio=portfolio,
            agents=registry,
            runs=runs,
            messages=messages,
            no_provider_handler=handler,
        )
        return {
            "database": database, "portfolio": portfolio, "goals": goals,
            "registry": registry, "messages": messages, "queue": queue,
            "runs": runs, "handler": handler, "planner": planner,
            "product": product, "work": work, "dependent_work": dependent_work, "goal": goal,
        }

    run, _ = runs.create_run(
        work_item_id=work["work_item_id"],
        agent_id="implementer",
        source_branch=BRANCH,
        source_sha=SHA,
        idempotency_key="agent-run-worker-run-v1",
        actor=ACTOR,
    )
    return {
        "database": database, "portfolio": portfolio, "goals": goals,
        "registry": registry, "messages": messages, "queue": queue,
        "runs": runs, "handler": handler, "product": product,
        "work": work, "goal": goal, "run": run,
    }


def _task_context(context, *, objective: str | None = None):
    payload = {
        "objective": objective or context["work"]["objective"],
        "acceptance_criteria": context["work"]["acceptance_criteria"],
    }
    message, _ = context["messages"].record_message(
        sender_agent_id="executive",
        recipient_agent_id="implementer",
        message_type="task_context",
        correlation_id=context["run"]["correlation_id"],
        task_id="bounded_change",
        payload=payload,
        idempotency_key="agent-run-worker-context-v1",
        actor="executive",
        require_enabled_agents=True,
    )
    context["runs"].link_message(context["run"]["run_id"], message["message_id"], actor="executive")
    return message


def test_goal_run_planner_assigns_exact_source_bound_task_and_enqueues_it(tmp_path):
    context = _setup(tmp_path, create_plan=True)
    result = context["planner"].assign_task(
        context["goal"]["goal_id"],
        "bounded_change",
        actor=ACTOR,
        reason="Owner authorized this bounded no-provider task handoff.",
    )

    assert result["created"] is True
    assert result["automatic_agent_selection"] is True
    assert result["provider_calls"] == 0
    assert result["code_execution"] is False
    assert result["run"]["status"] == "planned"
    assert result["run"]["source_sha"] == SHA
    assert result["assignment"]["assigned_agent_id"] == "implementer"
    assert result["queue_item"]["task_type"] == "agent_run_no_provider"
    assert result["queue_item"]["status"] == "pending"
    assert result["message"]["message_type"] == "task_context"

    replay = context["planner"].assign_task(
        context["goal"]["goal_id"],
        "bounded_change",
        actor=ACTOR,
        reason="Replay the same idempotent assignment request.",
    )
    assert replay["created"] is False
    assert replay["assignment"]["run_id"] == result["run"]["run_id"]


def test_worker_validates_context_acknowledges_and_records_one_status_receipt(tmp_path):
    context = _setup(tmp_path)
    message = _task_context(context)
    queued = context["handler"].enqueue_run(context["run"]["run_id"])

    outcome = asyncio.run(context["handler"].handle(queued))

    assert outcome["processed_count"] == 1
    assert outcome["status"] == "running"
    assert outcome["provider_calls"] == 0
    assert outcome["code_execution"] is False
    saved_input = context["messages"].get_message(message["message_id"])
    assert saved_input["status"] == "acknowledged"
    linked = context["runs"].list_messages(context["run"]["run_id"])
    replies = [m for m in linked if m["message_type"] == "status_update"]
    assert len(replies) == 1
    assert replies[0]["payload"]["status"] == "in_progress"

    replay = asyncio.run(context["handler"].handle(queued))
    assert replay["processed_count"] == 0
    assert replay["skipped_count"] == 1
    assert len([m for m in context["runs"].list_messages(context["run"]["run_id"]) if m["message_type"] == "status_update"]) == 1


def test_worker_blocks_mismatched_context_without_claiming_success(tmp_path):
    context = _setup(tmp_path)
    message = _task_context(context, objective="A different objective that must not be accepted.")
    queued = context["handler"].enqueue_run(context["run"]["run_id"])

    outcome = asyncio.run(context["handler"].handle(queued))

    assert outcome["status"] == "blocked"
    assert outcome["provider_calls"] == 0
    assert context["runs"].get_run(context["run"]["run_id"])["status"] == "blocked"
    assert context["messages"].get_message(message["message_id"])["status"] == "acknowledged"
    assert not any(
        item["status"] == "succeeded"
        for item in [context["runs"].get_run(context["run"]["run_id"])]
    )


def test_worker_blocks_when_agent_snapshot_changes_before_processing(tmp_path):
    context = _setup(tmp_path)
    _task_context(context)
    queued = context["handler"].enqueue_run(context["run"]["run_id"])
    context["registry"].transition_agent(
        "implementer",
        new_status="paused",
        actor=ACTOR,
        reason="Pause the test identity before queue processing.",
    )

    outcome = asyncio.run(context["handler"].handle(queued))

    assert outcome["status"] == "blocked"
    assert outcome["processed_count"] == 0
    assert outcome["provider_calls"] == 0


def test_worker_rejects_unlinked_message_ids_in_tampered_batch(tmp_path):
    context = _setup(tmp_path)
    _task_context(context)
    queued = context["handler"].enqueue_run(context["run"]["run_id"])
    tampered = type(queued)(
        id=queued.id,
        task_type=queued.task_type,
        idempotency_key=queued.idempotency_key,
        payload={**queued.payload, "message_ids": ["00000000-0000-4000-8000-000000000000"]},
        status=queued.status,
        attempts=queued.attempts,
        max_attempts=queued.max_attempts,
        available_at=queued.available_at,
        lease_owner=queued.lease_owner,
        lease_expires_at=queued.lease_expires_at,
        result=queued.result,
        error_code=queued.error_code,
        created_at=queued.created_at,
        updated_at=queued.updated_at,
    )

    with pytest.raises(NoProviderAgentRunError):
        asyncio.run(context["handler"].handle(tampered))


def test_goal_planner_rejects_a_task_outside_the_persisted_plan(tmp_path):
    context = _setup(tmp_path, create_plan=True)
    with pytest.raises(GoalRunPlannerError):
        context["planner"].assign_task(
            context["goal"]["goal_id"],
            "unknown_task",
            actor=ACTOR,
            reason="Attempt assignment for a task outside the saved plan.",
        )


def test_goal_dependencies_require_owner_adjudicated_acceptance_and_release_agent_slot(tmp_path):
    context = _setup(tmp_path, create_plan=True, with_dependency=True)
    first = context["planner"].assign_task(
        context["goal"]["goal_id"],
        "bounded_change",
        actor=ACTOR,
        reason="Assign the prerequisite task before its dependent work.",
    )
    with pytest.raises(GoalRunPlannerError, match="independent owner adjudication"):
        context["planner"].assign_task(
            context["goal"]["goal_id"],
            "dependent_change",
            actor=ACTOR,
            reason="Attempt dependent work before owner acceptance.",
        )

    # Simulate the committed result of the existing independent owner-adjudication
    # transaction. This fixture does not create an adjudication or bypass production
    # authentication; production state changes only through OwnerAdjudicationTransitionLedger.
    context["runs"].start_assigned_run(
        first["run"]["run_id"],
        agent_id="implementer",
    )
    context["runs"].transition(
        first["run"]["run_id"],
        new_status="awaiting_review",
        actor="implementer",
        reason="The prerequisite reached independent review in this test fixture.",
    )
    context["portfolio"].transition_work_item(
        context["work"]["work_item_id"],
        new_status="planning",
        actor=ACTOR,
        reason="Move the prerequisite through the existing portfolio lifecycle.",
    )
    context["portfolio"].transition_work_item(
        context["work"]["work_item_id"],
        new_status="proposal_ready",
        actor=ACTOR,
        reason="Record the prerequisite proposal as ready for validation.",
    )
    context["portfolio"].transition_work_item(
        context["work"]["work_item_id"],
        new_status="owner_review",
        actor=ACTOR,
        reason="Place the prerequisite into the independent owner-review stage.",
    )
    connection = context["portfolio"]._connect()
    try:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute(
            "UPDATE portfolio_work_items SET status='accepted', updated_at=? WHERE work_item_id=?",
            ("2026-12-03T00:00:00+00:00", context["work"]["work_item_id"]),
        )
        context["portfolio"]._record_event(
            connection,
            entity_type="work_item",
            entity_id=context["work"]["work_item_id"],
            event_type="owner_adjudication_applied",
            actor=ACTOR,
            details={
                "from": "owner_review",
                "to": "accepted",
                "test_fixture": True,
                "run_id": first["run"]["run_id"],
            },
        )
        connection.commit()
    finally:
        connection.close()

    second = context["planner"].assign_task(
        context["goal"]["goal_id"],
        "dependent_change",
        actor=ACTOR,
        reason="Assign dependent work after the prerequisite was owner-accepted.",
    )
    assert second["created"] is True
    assert second["assignment"]["assigned_agent_id"] == "implementer"
    assert second["run"]["status"] == "planned"
    assert first["run"]["status"] == "planned"
    assert context["portfolio"].get_work_item(context["work"]["work_item_id"])["status"] == "accepted"

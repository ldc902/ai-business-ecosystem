from __future__ import annotations

import sqlite3
import uuid

import pytest

from ai_company.agent_message_ledger import AgentMessageLedger, AgentMessageError
from ai_company.agent_registry import AgentRegistry
from ai_company.agent_run_ledger import (
    AgentRunConflict,
    AgentRunError,
    AgentRunLedger,
    AgentRunNotFound,
)
from ai_company.owner_goal_ledger import OwnerGoalLedger
from ai_company.portfolio_registry import PortfolioError, PortfolioRegistry


ACTOR = "test-human-owner"
SOURCE_SHA = "a" * 40
SOURCE_BRANCH = "feature/agent-run-test"


def enable_agent(registry: AgentRegistry, agent_id: str, role: str) -> dict:
    registry.configure_agent(
        agent_id,
        display_name=f"{agent_id.title()} Specialist",
        role=role,
        provider="ollama_local",
        model="qwen3:1.7b",
        adapter_version="ollama-local-v1",
        modalities=["text"],
        capabilities=["bounded_task_work"],
        declared_scopes=["task:read", "message:send", "message:receive"],
        actor=ACTOR,
        reason="Configure a source-bound agent-run test identity.",
    )
    profile, _ = registry.transition_agent(
        agent_id,
        new_status="enabled",
        actor=ACTOR,
        reason="Enable the configured test identity.",
    )
    return profile


def setup_ledgers(tmp_path, *, head_sha: str | None = SOURCE_SHA, blockers=None):
    database = str(tmp_path / "agent-runs.sqlite3")
    portfolio = PortfolioRegistry(database)
    goals = OwnerGoalLedger(database)
    agents = AgentRegistry(database)
    messages = AgentMessageLedger(database)

    product = portfolio.register_product(
        product_id="agent_run_product",
        name="Agent Run Test Product",
        description="A product used to validate source-bound agent runs.",
        repository_url="https://github.com/example/agent-run-test",
        branch=SOURCE_BRANCH,
        lifecycle_status="development",
        release_blockers=blockers or [],
        platforms=["linux"],
        head_sha=head_sha,
        actor=ACTOR,
    )
    work = portfolio.create_work_item(
        product_id=product["product_id"],
        objective="Implement a bounded source-bound documentation change.",
        acceptance_criteria=[
            "Use only the declared repository path scope.",
            "Preserve the registered source revision.",
        ],
        path_allowlist=["docs/README.md"],
        dependencies=[],
        priority=75,
        idempotency_key="agent-run-test-work",
        actor=ACTOR,
    )
    work = portfolio.transition_work_item(
        work["work_item_id"],
        new_status="queued",
        actor=ACTOR,
        reason="Queue the exact work item for source-bound assignment.",
    )
    goal, _ = goals.create_goal(
        objective="Complete a source-bound documentation task.",
        constraints=["Do not call a model provider.", "Do not execute generated code."],
        priority=75,
        idempotency_key="agent-run-test-goal",
        actor=ACTOR,
    )
    goals.transition_goal(
        goal["goal_id"],
        new_status="planning",
        actor=ACTOR,
        reason="Start the owner-authored task plan.",
    )
    goals.record_plan(
        goal["goal_id"],
        tasks=[{
            "task_id": "document_change",
            "title": "Document the bounded change",
            "objective": work["objective"],
            "assigned_role": "implementer",
            "depends_on": [],
            "acceptance_criteria": work["acceptance_criteria"],
        }],
        actor=ACTOR,
        rationale="Record the exact owner-authored task contract.",
    )
    implementer = enable_agent(agents, "implementer", "implementer")
    executive = enable_agent(agents, "executive", "executive")
    critic = enable_agent(agents, "critic", "critic")
    runs = AgentRunLedger(
        database,
        portfolio=portfolio,
        goals=goals,
        agents=agents,
        messages=messages,
    )
    return {
        "database": database,
        "portfolio": portfolio,
        "goals": goals,
        "agents": agents,
        "messages": messages,
        "runs": runs,
        "product": product,
        "work": work,
        "goal": goal,
        "implementer": implementer,
        "executive": executive,
        "critic": critic,
    }


def create_run(context, **overrides):
    values = {
        "work_item_id": context["work"]["work_item_id"],
        "goal_id": context["goal"]["goal_id"],
        "agent_id": "implementer",
        "source_branch": SOURCE_BRANCH,
        "source_sha": SOURCE_SHA,
        "idempotency_key": "source-bound-agent-run-1",
        "actor": ACTOR,
    }
    values.update(overrides)
    return context["runs"].create_run(**values)


def test_create_run_binds_goal_work_item_agent_and_exact_source(tmp_path):
    context = setup_ledgers(tmp_path)
    run, created = create_run(context)

    assert created is True
    assert run["status"] == "planned"
    assert run["work_item_id"] == context["work"]["work_item_id"]
    assert run["goal_id"] == context["goal"]["goal_id"]
    assert run["agent_id"] == "implementer"
    assert run["agent_registry_version"] == context["implementer"]["version"]
    assert run["agent_role_snapshot"] == "implementer"
    assert run["provider_snapshot"] == "ollama_local"
    assert run["model_snapshot"] == "qwen3:1.7b"
    assert run["adapter_version_snapshot"] == "ollama-local-v1"
    assert run["source_branch"] == SOURCE_BRANCH
    assert run["source_sha"] == SOURCE_SHA
    assert len(run["correlation_id"]) == 36
    assert len(run["task_contract_sha256"]) == 64
    assert run["task_contract"]["objective"] == context["work"]["objective"]
    assert run["task_contract"]["acceptance_criteria"] == context["work"]["acceptance_criteria"]
    assert run["task_contract"]["path_allowlist"] == ["docs/README.md"]
    assert context["runs"].list_events(run["run_id"])[0]["event_type"] == "run_created"


def test_run_creation_is_idempotent_and_conflicting_replay_is_rejected(tmp_path):
    context = setup_ledgers(tmp_path)
    first, created = create_run(context)
    replay, replay_created = create_run(context)

    assert created is True
    assert replay_created is False
    assert replay["run_id"] == first["run_id"]
    assert replay["correlation_id"] == first["correlation_id"]

    with pytest.raises(AgentRunConflict, match="Idempotency key"):
        create_run(context, agent_id="executive")


def test_run_rejects_wrong_or_unpinned_source_and_unresolved_product_blockers(tmp_path):
    context = setup_ledgers(tmp_path)
    with pytest.raises(AgentRunConflict, match="registered product revision"):
        create_run(context, source_sha="b" * 40)
    with pytest.raises(AgentRunError, match="full 40-character"):
        create_run(context, source_sha="a" * 39)

    unpinned = setup_ledgers(tmp_path / "unpinned", head_sha=None)
    with pytest.raises(AgentRunConflict, match="registered product revision"):
        create_run(unpinned)

    blocked = setup_ledgers(
        tmp_path / "blocked",
        blockers=["Owner review and release validation are incomplete."],
    )
    with pytest.raises(AgentRunError, match="unresolved release blockers"):
        create_run(blocked)


def test_run_requires_queued_work_and_enabled_agent(tmp_path):
    context = setup_ledgers(tmp_path)
    context["portfolio"].transition_work_item(
        context["work"]["work_item_id"],
        new_status="planning",
        actor=ACTOR,
        reason="Move the work item to the planning queue.",
    )
    # A planning item is explicitly assignable.
    run, _ = create_run(context)
    assert run["status"] == "planned"

    context["agents"].transition_agent(
        "critic",
        new_status="paused",
        actor=ACTOR,
        reason="Pause the critic before trying to assign a run.",
    )
    with pytest.raises(AgentRunError, match="enabled agent"):
        create_run(context, agent_id="critic", idempotency_key="paused-agent-run")

    context["portfolio"].transition_work_item(
        context["work"]["work_item_id"],
        new_status="cancelled",
        actor=ACTOR,
        reason="Cancel the test work item.",
    )
    with pytest.raises(AgentRunError, match="queued or planning"):
        create_run(context, idempotency_key="cancelled-work-item-run")


def test_run_rejects_goal_that_is_not_planned_or_active(tmp_path):
    context = setup_ledgers(tmp_path)
    received, _ = context["goals"].create_goal(
        objective="A separate goal that has not yet been planned.",
        constraints=[],
        priority=50,
        idempotency_key="received-goal-for-run-test",
        actor=ACTOR,
    )
    with pytest.raises(AgentRunError, match="planned or active"):
        create_run(context, goal_id=received["goal_id"], idempotency_key="unplanned-goal-run")


def test_run_status_transitions_and_assigned_agent_start_are_bound(tmp_path):
    context = setup_ledgers(tmp_path)
    run, _ = create_run(context)

    with pytest.raises(AgentRunNotFound):
        context["runs"].start_assigned_run(run["run_id"], agent_id="critic")

    running = context["runs"].start_assigned_run(run["run_id"], agent_id="implementer")
    assert running["status"] == "running"

    awaiting = context["runs"].transition(
        run["run_id"],
        new_status="awaiting_review",
        actor="implementer",
        reason="The bounded task result is ready for independent review.",
        expected_agent_id="implementer",
    )
    assert awaiting["status"] == "awaiting_review"
    with pytest.raises(AgentRunError, match="not allowed"):
        context["runs"].transition(
            run["run_id"],
            new_status="planned",
            actor=ACTOR,
            reason="A completed run cannot return to planning.",
        )


def test_run_message_link_requires_matching_correlation_and_agent_participation(tmp_path):
    context = setup_ledgers(tmp_path)
    run, _ = create_run(context)
    message, _ = context["messages"].record_message(
        sender_agent_id="executive",
        recipient_agent_id="implementer",
        message_type="task_context",
        correlation_id=run["correlation_id"],
        task_id="document_change",
        payload={
            "objective": run["task_contract"]["objective"],
            "acceptance_criteria": run["task_contract"]["acceptance_criteria"],
        },
        idempotency_key="run-message-task-context",
        actor="executive",
        require_enabled_agents=True,
    )
    assert context["runs"].link_message(run["run_id"], message["message_id"], actor="executive") is True
    assert context["runs"].link_message(run["run_id"], message["message_id"], actor="executive") is False
    linked = context["runs"].list_messages(run["run_id"])
    assert len(linked) == 1
    assert linked[0]["message_id"] == message["message_id"]

    foreign, _ = context["messages"].record_message(
        sender_agent_id="executive",
        recipient_agent_id="implementer",
        message_type="coordination_note",
        correlation_id=str(uuid.uuid4()),
        task_id="document_change",
        payload={"note": "This message belongs to another correlation."},
        idempotency_key="foreign-correlation-message",
        actor="executive",
        require_enabled_agents=True,
    )
    with pytest.raises(AgentRunConflict, match="correlation"):
        context["runs"].link_message(run["run_id"], foreign["message_id"], actor="executive")

    not_participating, _ = context["messages"].record_message(
        sender_agent_id="executive",
        recipient_agent_id="critic",
        message_type="coordination_note",
        correlation_id=run["correlation_id"],
        task_id="document_change",
        payload={"note": "The assigned implementer is not a participant."},
        idempotency_key="non-participant-message",
        actor="executive",
        require_enabled_agents=True,
    )
    with pytest.raises(AgentRunConflict, match="participate"):
        context["runs"].link_message(run["run_id"], not_participating["message_id"], actor="executive")


def test_run_identity_and_audit_history_are_immutable(tmp_path):
    context = setup_ledgers(tmp_path)
    run, _ = create_run(context)
    events = context["runs"].list_events(run["run_id"])
    with sqlite3.connect(context["database"]) as conn:
        with pytest.raises(sqlite3.IntegrityError, match="identity is immutable"):
            conn.execute(
                "UPDATE agent_runs SET agent_id='critic' WHERE run_id=?",
                (run["run_id"],),
            )
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute(
                "UPDATE agent_run_events SET actor='rewritten' WHERE run_id=?",
                (run["run_id"],),
            )
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute(
                "DELETE FROM agent_run_events WHERE run_id=?",
                (run["run_id"],),
            )
        with pytest.raises(sqlite3.IntegrityError, match="cannot be deleted"):
            conn.execute(
                "DELETE FROM agent_runs WHERE run_id=?",
                (run["run_id"],),
            )
    assert len(context["runs"].list_events(run["run_id"])) == len(events)


def test_run_reads_are_bounded_and_unknown_run_is_not_found(tmp_path):
    context = setup_ledgers(tmp_path)
    run, _ = create_run(context)

    assert context["runs"].get_run(run["run_id"])["run_id"] == run["run_id"]
    assert context["runs"].list_runs(goal_id=context["goal"]["goal_id"]) == [run]
    with pytest.raises(AgentRunNotFound):
        context["runs"].list_events(str(uuid.uuid4()))
    with pytest.raises(AgentRunError, match="limit"):
        context["runs"].list_runs(limit=501)

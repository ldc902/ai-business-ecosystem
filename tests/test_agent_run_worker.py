from __future__ import annotations

import asyncio
import pytest

from ai_company.agent_message_ledger import AgentMessageLedger
from ai_company.agent_registry import AgentRegistry
from ai_company.agent_run_ledger import AgentRunLedger
from ai_company.agent_run_worker import NoProviderAgentRunError, NoProviderAgentRunHandler
from ai_company.owner_goal_ledger import OwnerGoalLedger
from ai_company.operational_controls import OperationalControlLedger
from ai_company.portfolio_registry import PortfolioRegistry
from ai_company.proposal_artifacts import ProposalArtifactStore
from ai_company.worker import HandlerRegistry, QueueWorker
from ai_company.work_queue import WorkQueue


SOURCE_SHA = "a" * 40
ACTOR = "test-human-owner"


def enable_agent(registry: AgentRegistry, agent_id: str) -> None:
    registry.configure_agent(
        agent_id,
        display_name=f"{agent_id.title()} Specialist",
        role=agent_id,
        provider="ollama_local",
        model="qwen3:1.7b",
        adapter_version="ollama-local-v1",
        modalities=["text"],
        capabilities=["bounded_context_validation"],
        declared_scopes=["task:read", "message:receive", "message:send"],
        actor=ACTOR,
        reason="Configure agent identity for deterministic worker tests.",
    )
    registry.transition_agent(
        agent_id,
        new_status="enabled",
        actor=ACTOR,
        reason="Enable identity for deterministic worker tests.",
    )


def setup_worker(tmp_path):
    database = str(tmp_path / "agent-run-worker.sqlite3")
    OperationalControlLedger(database)
    queue = WorkQueue(database, enforce_operational_controls=True)
    portfolio = PortfolioRegistry(database)
    ProposalArtifactStore(database)
    goals = OwnerGoalLedger(database)
    registry = AgentRegistry(database)
    messages = AgentMessageLedger(database)
    runs = AgentRunLedger(database)

    product = portfolio.register_product(
        product_id="worker_test_product",
        name="Worker Test Product",
        description="A fixture product for deterministic no-provider worker tests.",
        repository_url="https://github.com/example/worker-test-product",
        branch="feat/worker-test-product",
        lifecycle_status="development",
        platforms=["linux"],
        head_sha=SOURCE_SHA,
        actor=ACTOR,
    )
    work = portfolio.create_work_item(
        product_id=product["product_id"],
        objective="Validate a source-bound task context without model execution.",
        acceptance_criteria=[
            "The inbound objective must match the stored work item.",
            "The acceptance criteria must match the persisted task contract.",
        ],
        path_allowlist=["docs/README.md"],
        priority=80,
        idempotency_key="agent-run-worker-work",
        actor=ACTOR,
    )
    work = portfolio.transition_work_item(
        work["work_item_id"],
        new_status="queued",
        actor=ACTOR,
        reason="Queue the worker test work item.",
    )
    work = portfolio.transition_work_item(
        work["work_item_id"],
        new_status="planning",
        actor=ACTOR,
        reason="Move the worker test work item to planning.",
    )
    goal, _ = goals.create_goal(
        objective="Validate deterministic message processing with auditable acknowledgement.",
        constraints=["Do not call model providers or execute repository code."],
        priority=80,
        idempotency_key="agent-run-worker-goal",
        actor=ACTOR,
    )
    for agent_id in ("implementer", "research", "reviewer"):
        enable_agent(registry, agent_id)

    run, _ = runs.create_run(
        work_item_id=work["work_item_id"],
        goal_id=goal["goal_id"],
        agent_id="implementer",
        source_branch=product["branch"],
        source_sha=SOURCE_SHA,
        idempotency_key="agent-run-worker-run",
        actor=ACTOR,
    )
    return {
        "database": database,
        "queue": queue,
        "portfolio": portfolio,
        "registry": registry,
        "messages": messages,
        "runs": runs,
        "product": product,
        "work": work,
        "goal": goal,
        "run": run,
    }


def add_message(context, *, matching: bool = True, message_type: str = "task_context"):
    run = context["run"]
    if message_type == "task_context":
        payload = {
            "objective": (
                context["work"]["objective"]
                if matching
                else "This objective is deliberately different from the immutable work item."
            ),
            "acceptance_criteria": context["work"]["acceptance_criteria"],
        }
    else:
        payload = {"note": "Please preserve this local coordination context."}
    return context["messages"].record_message(
        sender_agent_id="research",
        recipient_agent_id="implementer",
        message_type=message_type,
        correlation_id=run["correlation_id"],
        task_id="validate_context",
        payload=payload,
        idempotency_key=f"worker-inbound-{message_type}-{str(matching).lower()}",
        actor="research",
        require_enabled_agents=True,
    )[0]


def make_handler(context):
    return NoProviderAgentRunHandler(
        context["queue"],
        context["runs"],
        context["messages"],
        context["registry"],
    )


def make_queue_worker(context, handler):
    registry = HandlerRegistry()
    registry.register("agent_run_no_provider", handler.handle)
    return QueueWorker(
        context["queue"],
        registry,
        "agent-run-worker-test",
        lease_seconds=3,
        heartbeat_interval=0.2,
        poll_interval=0.05,
        task_timeout_seconds=3,
        retry_delay_seconds=0,
    )


def test_worker_validates_task_context_sends_status_and_acknowledges_atomically(tmp_path):
    context = setup_worker(tmp_path)
    inbound = add_message(context)
    handler = make_handler(context)

    queued = handler.enqueue_run(context["run"]["run_id"])
    replay = handler.enqueue_run(context["run"]["run_id"])
    assert replay.id == queued.id

    result = asyncio.run(make_queue_worker(context, handler).run_once())

    assert result is not None
    assert result.id == queued.id
    assert result.status == "succeeded"
    assert result.result["processed_count"] == 1
    assert result.result["provider_calls"] == 0
    assert result.result["code_execution"] is False

    saved_run = context["runs"].get_run(context["run"]["run_id"])
    assert saved_run["status"] == "running"
    messages = context["runs"].list_messages(saved_run["run_id"])
    assert {item["message_id"] for item in messages} >= {inbound["message_id"]}
    handling = context["runs"].list_handlings(saved_run["run_id"])
    assert len(handling) == 1
    assert handling[0]["message_id"] == inbound["message_id"]
    assert handling[0]["outcome"] == "context_validated"
    assert len(handling[0]["input_sha256"]) == 64
    inbox = context["messages"].receive_inbox(
        recipient_agent_id="implementer",
        require_enabled_agent=True,
        correlation_id=saved_run["correlation_id"],
    )
    assert inbox == []
    replies = [
        item for item in messages
        if item["message_type"] == "status_update"
    ]
    assert len(replies) == 1


def test_worker_blocks_mismatched_task_context_without_approving_or_executing(tmp_path):
    context = setup_worker(tmp_path)
    inbound = add_message(context, matching=False)
    handler = make_handler(context)
    handler.enqueue_run(context["run"]["run_id"])

    result = asyncio.run(make_queue_worker(context, handler).run_once())

    assert result is not None and result.status == "succeeded"
    assert result.result["status"] == "blocked"
    run = context["runs"].get_run(context["run"]["run_id"])
    assert run["status"] == "blocked"
    handling = context["runs"].list_handlings(run["run_id"])
    assert len(handling) == 1
    assert handling[0]["message_id"] == inbound["message_id"]
    assert handling[0]["outcome"] == "context_mismatch"
    replies = context["runs"].list_messages(run["run_id"])
    assert len(replies) == 2
    status_reply = next(item for item in replies if item["message_type"] == "status_update")
    assert status_reply["status"] == "recorded"


def test_worker_acknowledges_coordination_note_without_interpreting_or_executing(tmp_path):
    context = setup_worker(tmp_path)
    inbound = add_message(context, message_type="coordination_note")
    handler = make_handler(context)
    handler.enqueue_run(context["run"]["run_id"])

    result = asyncio.run(make_queue_worker(context, handler).run_once())

    assert result is not None and result.status == "succeeded"
    assert result.result["processed_count"] == 1
    handling = context["runs"].list_handlings(context["run"]["run_id"])
    assert len(handling) == 1
    assert handling[0]["message_id"] == inbound["message_id"]
    assert handling[0]["outcome"] == "coordination_note_acknowledged"


def test_retry_after_handling_before_queue_completion_does_not_duplicate_reply(tmp_path):
    context = setup_worker(tmp_path)
    inbound = add_message(context)
    handler = make_handler(context)
    queued = handler.enqueue_run(context["run"]["run_id"])
    claimed = context["queue"].claim_next(
        "crashed-worker",
        lease_seconds=3,
        task_types=("agent_run_no_provider",),
    )
    assert claimed is not None and claimed.id == queued.id

    first = asyncio.run(handler.handle(claimed))
    assert first["processed_count"] == 1

    # Simulate process death after the atomic message-handling transaction but before
    # QueueWorker acknowledges completion of the queue lease.
    retry = asyncio.run(handler.handle(claimed))
    assert retry["processed_count"] == 0
    assert retry["skipped_count"] == 1
    assert len(context["runs"].list_handlings(context["run"]["run_id"])) == 1
    messages = context["runs"].list_messages(context["run"]["run_id"])
    assert len([m for m in messages if m["message_type"] == "status_update"]) == 1


def test_new_message_creates_a_distinct_idempotent_batch_for_same_run(tmp_path):
    context = setup_worker(tmp_path)
    handler = make_handler(context)
    first_message = add_message(context)
    first = handler.enqueue_run(context["run"]["run_id"])
    first_replay = handler.enqueue_run(context["run"]["run_id"])
    assert first_replay.id == first.id
    asyncio.run(make_queue_worker(context, handler).run_once())

    second_message = context["messages"].record_message(
        sender_agent_id="research",
        recipient_agent_id="implementer",
        message_type="coordination_note",
        correlation_id=context["run"]["correlation_id"],
        task_id="followup",
        payload={"note": "This is a later coordination update."},
        idempotency_key="worker-inbound-later-note",
        actor="research",
        require_enabled_agents=True,
    )[0]
    second = handler.enqueue_run(context["run"]["run_id"])
    assert second.id != first.id
    result = asyncio.run(make_queue_worker(context, handler).run_once())
    assert result is not None and result.id == second.id
    handled = context["runs"].list_handlings(context["run"]["run_id"])
    assert {row["message_id"] for row in handled} == {
        first_message["message_id"],
        second_message["message_id"],
    }


def test_paused_or_changed_agent_identity_blocks_queued_run_before_message_ack(tmp_path):
    context = setup_worker(tmp_path)
    inbound = add_message(context)
    handler = make_handler(context)
    handler.enqueue_run(context["run"]["run_id"])
    context["registry"].transition_agent(
        "implementer",
        new_status="paused",
        actor=ACTOR,
        reason="Pause implementer before its queued run is claimed.",
    )

    result = asyncio.run(make_queue_worker(context, handler).run_once())

    assert result is not None and result.status == "succeeded"
    assert result.result["status"] == "blocked"
    assert context["runs"].get_run(context["run"]["run_id"])["status"] == "blocked"
    assert context["runs"].list_handlings(context["run"]["run_id"]) == []
    inbox = context["messages"].receive_inbox(
        recipient_agent_id="implementer",
        correlation_id=context["run"]["correlation_id"],
    )
    assert [item["message_id"] for item in inbox] == [inbound["message_id"]]


def test_worker_queue_pause_and_emergency_stop_prevent_new_claims(tmp_path):
    context = setup_worker(tmp_path)
    inbound = add_message(context)
    handler = make_handler(context)
    handler.enqueue_run(context["run"]["run_id"])
    controls = OperationalControlLedger(context["database"])

    controls.pause_worker(actor=ACTOR)
    assert context["queue"].claim_next(
        "paused-worker", task_types=("agent_run_no_provider",)
    ) is None

    controls.resume_worker(actor=ACTOR)
    controls.emergency_stop(actor=ACTOR)
    assert context["queue"].claim_next(
        "emergency-stopped-worker", task_types=("agent_run_no_provider",)
    ) is None
    assert context["queue"].status_counts()["pending"] == 1


def test_worker_rejects_queueing_without_supported_correlated_inbox_message(tmp_path):
    context = setup_worker(tmp_path)
    handler = make_handler(context)

    with pytest.raises(NoProviderAgentRunError, match="No supported"):
        handler.enqueue_run(context["run"]["run_id"])



def test_worker_inbox_filter_does_not_attempt_delivery_of_unsupported_message_types(
    tmp_path,
):
    context = setup_worker(tmp_path)
    run = context["run"]
    unsupported, _ = context["messages"].record_message(
        sender_agent_id="research",
        recipient_agent_id="implementer",
        message_type="status_update",
        correlation_id=run["correlation_id"],
        task_id="unrelated_status",
        payload={"status": "in_progress", "summary": "This message belongs to another handler."},
        idempotency_key="worker-unsupported-status",
        actor="research",
        require_enabled_agents=True,
    )
    supported = add_message(context)
    handler = make_handler(context)
    handler.enqueue_run(run["run_id"])

    result = asyncio.run(make_queue_worker(context, handler).run_once())

    assert result is not None and result.status == "succeeded"
    assert result.result["processed_count"] == 1
    unsupported_events = context["messages"].list_events(unsupported["message_id"])
    assert all(event["event_type"] != "message_delivery_attempted" for event in unsupported_events)
    assert context["messages"].get_message(unsupported["message_id"])["status"] == "recorded"
    assert context["messages"].get_message(supported["message_id"])["status"] == "acknowledged"

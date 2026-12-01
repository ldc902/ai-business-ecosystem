from __future__ import annotations

import hashlib
import sqlite3

import pytest

from ai_company.agent_message_ledger import AgentMessageLedger
from ai_company.agent_registry import AgentRegistry
from ai_company.agent_run_ledger import (
    AgentRunConflict,
    AgentRunError,
    AgentRunLedger,
)
from ai_company.development.contracts import DevelopmentTask
from ai_company.development.orchestrator import ProposedChange
from ai_company.owner_goal_ledger import OwnerGoalLedger
from ai_company.portfolio_registry import PortfolioRegistry
from ai_company.proposal_artifacts import ProposalArtifactStore


SOURCE_SHA = "a" * 40
ACTOR = "local-human-owner"


def enable_agent(registry: AgentRegistry, agent_id: str):
    registry.configure_agent(
        agent_id,
        display_name=f"{agent_id.replace('_', ' ').title()} Specialist",
        role=agent_id,
        provider="ollama_local",
        model="qwen3:1.7b",
        adapter_version="ollama-local-v1",
        modalities=["text"],
        capabilities=["bounded_task_work"],
        declared_scopes=["task:read", "artifact:propose"],
        actor=ACTOR,
        reason="Configure the identity for the agent-run test fixture.",
    )
    registry.transition_agent(
        agent_id,
        new_status="enabled",
        actor=ACTOR,
        reason="Enable the identity for the agent-run test fixture.",
    )


def setup_ledgers(tmp_path):
    database = str(tmp_path / "agent-runs.sqlite3")
    portfolio = PortfolioRegistry(database)
    goals = OwnerGoalLedger(database)
    registry = AgentRegistry(database)
    messages = AgentMessageLedger(database)
    proposals = ProposalArtifactStore(database)
    runs = AgentRunLedger(database)

    product = portfolio.register_product(
        product_id="test_product",
        name="Test Product",
        description="A fixture product for source-bound run ledger tests.",
        repository_url="https://github.com/example/test-product",
        branch="feat/test-product",
        lifecycle_status="development",
        platforms=["linux"],
        head_sha=SOURCE_SHA,
        actor=ACTOR,
    )
    work_item = portfolio.create_work_item(
        product_id=product["product_id"],
        objective="Add a source-bound run ledger test artifact.",
        acceptance_criteria=[
            "Persist the exact source revision.",
            "Require an independent enabled reviewer.",
        ],
        path_allowlist=["docs/README.md"],
        priority=70,
        idempotency_key="agent-run-work-item-1",
        actor=ACTOR,
    )
    work_item = portfolio.transition_work_item(
        work_item["work_item_id"],
        new_status="queued",
        actor=ACTOR,
        reason="Queue the test work item for an agent assignment.",
    )
    work_item = portfolio.transition_work_item(
        work_item["work_item_id"],
        new_status="planning",
        actor=ACTOR,
        reason="Move the test work item into planning.",
    )
    goal, _ = goals.create_goal(
        objective="Complete a durable source-bound product work record.",
        constraints=["Use only the exact pinned product revision."],
        priority=70,
        idempotency_key="agent-run-owner-goal-1",
        actor=ACTOR,
    )
    for agent_id in ("implementer", "reviewer", "critic"):
        enable_agent(registry, agent_id)

    return {
        "database": database,
        "portfolio": portfolio,
        "goals": goals,
        "registry": registry,
        "messages": messages,
        "proposals": proposals,
        "runs": runs,
        "product": product,
        "work_item": work_item,
        "goal": goal,
    }


def create_run(context, **overrides):
    values = {
        "work_item_id": context["work_item"]["work_item_id"],
        "goal_id": context["goal"]["goal_id"],
        "agent_id": "implementer",
        "source_branch": context["product"]["branch"],
        "source_sha": SOURCE_SHA,
        "idempotency_key": "agent-run-001",
        "actor": ACTOR,
    }
    values.update(overrides)
    return context["runs"].create_run(**values)


def store_proposal(context, *, idempotency_key="agent-run-proposal-1", prompt="First proposal"):
    work = context["work_item"]
    task = DevelopmentTask(
        task_id="update_readme",
        role="implementer",
        objective=work["objective"],
        acceptance_criteria=tuple(work["acceptance_criteria"]),
        allowed_paths=tuple(work["path_allowlist"]),
    )
    body = f"{prompt}\n"
    change = ProposedChange(
        path="docs/README.md",
        operation="create",
        content=body,
        content_sha256=hashlib.sha256(body.encode("utf-8")).hexdigest(),
    )
    return context["proposals"].store_proposal(
        work_item_id=work["work_item_id"],
        source_branch=context["product"]["branch"],
        source_sha=SOURCE_SHA,
        plan_id="agent-run-plan-1",
        task=task,
        provider="ollama_local",
        model="qwen3:1.7b",
        adapter_version="ollama-local-v1",
        prompt_sha256=hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
        prompt_bytes=len(prompt.encode("utf-8")),
        summary=prompt,
        changes=(change,),
        actor="implementer",
        idempotency_key=idempotency_key,
        live_provider_request=False,
    )


def test_create_run_binds_goal_work_item_enabled_agent_and_exact_source(tmp_path):
    context = setup_ledgers(tmp_path)

    run, created = create_run(context)

    assert created is True
    assert run["goal_id"] == context["goal"]["goal_id"]
    assert run["work_item_id"] == context["work_item"]["work_item_id"]
    assert run["product_id"] == "test_product"
    assert run["agent_id"] == "implementer"
    assert run["provider_snapshot"] == "ollama_local"
    assert run["model_snapshot"] == "qwen3:1.7b"
    assert run["adapter_version_snapshot"] == "ollama-local-v1"
    assert run["source_branch"] == "feat/test-product"
    assert run["source_sha"] == SOURCE_SHA
    assert len(run["task_contract_sha256"]) == 64
    assert run["task_contract"]["acceptance_criteria"] == context["work_item"]["acceptance_criteria"]
    assert run["status"] == "planned"
    assert run["proposal_id"] is None
    event = context["runs"].list_events(run["run_id"])[0]
    assert event["event_type"] == "run_created"
    assert event["details"]["provider_dispatch_enabled"] is False
    assert event["details"]["execution_enabled"] is False


def test_run_creation_is_idempotent_and_conflicting_replay_is_rejected(tmp_path):
    context = setup_ledgers(tmp_path)

    first, created = create_run(context)
    replay, replay_created = create_run(context)

    assert created is True
    assert replay_created is False
    assert replay["run_id"] == first["run_id"]
    assert replay["task_contract_sha256"] == first["task_contract_sha256"]

    with pytest.raises(AgentRunConflict, match="different run contract"):
        create_run(context, source_sha="b" * 40)


def test_run_requires_enabled_registry_identity_and_registered_source_snapshot(tmp_path):
    context = setup_ledgers(tmp_path)

    context["registry"].transition_agent(
        "implementer",
        new_status="paused",
        actor=ACTOR,
        reason="Pause implementer before creating a source-bound run.",
    )
    with pytest.raises(AgentRunError, match="enabled"):
        create_run(context, idempotency_key="disabled-agent-run")

    context["registry"].transition_agent(
        "implementer",
        new_status="enabled",
        actor=ACTOR,
        reason="Re-enable implementer for the source-bound run test.",
    )
    with pytest.raises(AgentRunConflict, match="registered product head"):
        create_run(context, source_sha="b" * 40, idempotency_key="stale-source-run")


def test_run_rejects_product_without_pinned_head_sha(tmp_path):
    context = setup_ledgers(tmp_path)
    context["portfolio"].register_product(
        product_id="unpinned_product",
        name="Unpinned Product",
        description="This product intentionally has no source revision.",
        repository_url="https://github.com/example/unpinned-product",
        branch="main",
        lifecycle_status="development",
        head_sha=None,
        actor=ACTOR,
    )
    item = context["portfolio"].create_work_item(
        product_id="unpinned_product",
        objective="Attempt to assign work without a pinned source revision.",
        acceptance_criteria=["The source must be immutable."],
        path_allowlist=["docs/README.md"],
        idempotency_key="unpinned-work-item",
        actor=ACTOR,
    )
    context["portfolio"].transition_work_item(
        item["work_item_id"],
        new_status="queued",
        actor=ACTOR,
        reason="Queue work with no pinned source revision.",
    )
    with pytest.raises(AgentRunError, match="pinned"):
        create_run(
            context,
            work_item_id=item["work_item_id"],
            goal_id=None,
            source_branch="main",
            idempotency_key="unpinned-agent-run",
        )


def test_run_rejects_non_assignable_work_item_and_wrong_product_branch(tmp_path):
    context = setup_ledgers(tmp_path)
    backlog = context["portfolio"].create_work_item(
        product_id="test_product",
        objective="Keep this work item in backlog for assignment validation.",
        acceptance_criteria=["It cannot be assigned before queuing."],
        path_allowlist=["docs/README.md"],
        idempotency_key="backlog-work-item",
        actor=ACTOR,
    )
    with pytest.raises(AgentRunError, match="assignable"):
        create_run(context, work_item_id=backlog["work_item_id"], idempotency_key="backlog-run")
    with pytest.raises(AgentRunError, match="source_branch"):
        create_run(context, source_branch="main", idempotency_key="wrong-branch-run")


def test_run_status_transitions_require_source_bound_proposal_before_review(tmp_path):
    context = setup_ledgers(tmp_path)
    run, _ = create_run(context)

    context["runs"].transition(
        run["run_id"],
        new_status="running",
        actor=ACTOR,
        reason="Start the recorded run before the proposal guard check.",
    )
    with pytest.raises(AgentRunError, match="proposal"):
        context["runs"].transition(
            run["run_id"],
            new_status="awaiting_review",
            actor=ACTOR,
            reason="Attempt review before attaching a proposal artifact.",
        )
    running = context["runs"].transition(
        run["run_id"],
        new_status="running",
        actor=ACTOR,
        reason="Begin the recorded local agent run.",
    )
    assert running["status"] == "running"

    with pytest.raises(AgentRunError, match="not allowed"):
        context["runs"].transition(
            run["run_id"],
            new_status="planned",
            actor=ACTOR,
            reason="Attempt an invalid transition back to planned.",
        )


def test_run_message_link_requires_matching_correlation_and_agent_participation(tmp_path):
    context = setup_ledgers(tmp_path)
    run, _ = create_run(context)
    context["runs"].transition(
        run["run_id"],
        new_status="running",
        actor=ACTOR,
        reason="Start the local no-provider collaboration record.",
    )
    msg, _ = context["messages"].record_message(
        sender_agent_id="implementer",
        recipient_agent_id="reviewer",
        message_type="review_request",
        correlation_id=run["correlation_id"],
        task_id="review_request",
        payload={"artifact_refs": ["pending-proposal"], "review_scope": "Check provenance and acceptance criteria."},
        idempotency_key="agent-run-message-1",
        actor="implementer",
        require_enabled_agents=True,
    )
    assert context["runs"].link_message(run["run_id"], msg["message_id"], actor=ACTOR) is True
    assert context["runs"].link_message(run["run_id"], msg["message_id"], actor=ACTOR) is False
    assert context["runs"].list_messages(run["run_id"])[0]["message_id"] == msg["message_id"]

    wrong_correlation, _ = context["messages"].record_message(
        sender_agent_id="implementer",
        recipient_agent_id="reviewer",
        message_type="review_request",
        correlation_id="00000000-0000-4000-8000-000000000001",
        task_id="review_request",
        payload={"artifact_refs": ["unlinked-proposal"], "review_scope": "Check source provenance."},
        idempotency_key="agent-run-message-2",
        actor="implementer",
        require_enabled_agents=True,
    )
    with pytest.raises(AgentRunConflict, match="correlation_id"):
        context["runs"].link_message(run["run_id"], wrong_correlation["message_id"], actor=ACTOR)


def test_proposal_attachment_checks_work_item_and_source_and_review_is_independent(tmp_path):
    context = setup_ledgers(tmp_path)
    run, _ = create_run(context)
    context["runs"].transition(
        run["run_id"],
        new_status="running",
        actor=ACTOR,
        reason="Start the run before proposal creation.",
    )
    proposal = store_proposal(context)
    attached = context["runs"].attach_proposal(
        run["run_id"], proposal["proposal_id"], actor=ACTOR
    )
    assert attached["proposal_id"] == proposal["proposal_id"]
    assert attached["proposal_sha256"] == proposal["artifact_sha256"]

    context["runs"].transition(
        run["run_id"],
        new_status="awaiting_review",
        actor=ACTOR,
        reason="Submit the source-bound proposal for independent review.",
    )
    with pytest.raises(AgentRunError, match="cannot review its own"):
        context["runs"].record_review(
            run["run_id"],
            reviewer_agent_id="implementer",
            decision="approved",
            evidence_sha256="c" * 64,
            reason="Attempt a self-review.",
            actor="implementer",
        )
    with pytest.raises(AgentRunError, match="authenticated reviewer"):
        context["runs"].record_review(
            run["run_id"],
            reviewer_agent_id="reviewer",
            decision="approved",
            evidence_sha256="c" * 64,
            reason="Actor identity does not match reviewer.",
            actor=ACTOR,
        )

    approved = context["runs"].record_review(
        run["run_id"],
        reviewer_agent_id="reviewer",
        decision="approved",
        evidence_sha256="d" * 64,
        reason="Independent reviewer approves the exact proposal evidence.",
        actor="reviewer",
    )
    assert approved["status"] == "succeeded"
    reviews = context["runs"].list_reviews(run["run_id"])
    assert len(reviews) == 1
    assert reviews[0]["reviewer_agent_id"] == "reviewer"
    assert reviews[0]["evidence_sha256"] == "d" * 64


def test_changes_requested_requires_new_source_bound_proposal_before_second_review(tmp_path):
    context = setup_ledgers(tmp_path)
    run, _ = create_run(context)
    context["runs"].transition(run["run_id"], new_status="running", actor=ACTOR,
                                reason="Start run before first proposal.")
    first = store_proposal(context)
    context["runs"].attach_proposal(run["run_id"], first["proposal_id"], actor=ACTOR)
    context["runs"].transition(run["run_id"], new_status="awaiting_review", actor=ACTOR,
                                reason="Submit first proposal for review.")
    changed = context["runs"].record_review(
        run["run_id"],
        reviewer_agent_id="reviewer",
        decision="changes_requested",
        evidence_sha256="e" * 64,
        reason="Request a revision before acceptance.",
        actor="reviewer",
    )
    assert changed["status"] == "running"
    assert changed["proposal_id"] is None
    review = context["runs"].list_reviews(run["run_id"])[0]
    review_event = next(
        event for event in context["runs"].list_events(run["run_id"])
        if event["event_type"] == "review_recorded"
    )
    assert review_event["details"]["reviewed_proposal_id"] == first["proposal_id"]
    assert review["reviewer_provider"] == "ollama_local"
    assert review["reviewer_model"] == "qwen3:1.7b"
    assert context["runs"].list_proposals(run["run_id"])[0]["proposal_id"] == first["proposal_id"]
    with pytest.raises(AgentRunConflict, match="previously reviewed"):
        context["runs"].attach_proposal(run["run_id"], first["proposal_id"], actor=ACTOR)

    second = store_proposal(
        context,
        idempotency_key="agent-run-proposal-2",
        prompt="Revised proposal with the requested correction",
    )
    updated = context["runs"].attach_proposal(run["run_id"], second["proposal_id"], actor=ACTOR)
    assert updated["proposal_id"] == second["proposal_id"]
    context["runs"].transition(run["run_id"], new_status="awaiting_review", actor=ACTOR,
                                reason="Submit revised proposal for independent review.")
    approved = context["runs"].record_review(
        run["run_id"],
        reviewer_agent_id="reviewer",
        decision="approved",
        evidence_sha256="f" * 64,
        reason="The revised proposal satisfies the recorded review criteria.",
        actor="reviewer",
    )
    assert approved["status"] == "succeeded"
    assert len(context["runs"].list_reviews(run["run_id"])) == 2
    proposal_history = context["runs"].list_proposals(run["run_id"])
    assert [item["proposal_id"] for item in proposal_history] == [
        first["proposal_id"],
        second["proposal_id"],
    ]
    assert [item["sequence"] for item in proposal_history] == [1, 2]


def test_run_audit_and_message_and_review_records_are_immutable(tmp_path):
    context = setup_ledgers(tmp_path)
    run, _ = create_run(context)

    with sqlite3.connect(context["database"]) as conn:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute(
                "UPDATE agent_run_events SET actor='rewritten' WHERE run_id=?",
                (run["run_id"],),
            )
        with pytest.raises(sqlite3.IntegrityError, match="cannot be deleted"):
            conn.execute("DELETE FROM agent_runs WHERE run_id=?", (run["run_id"],))
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            conn.execute(
                "UPDATE agent_runs SET source_sha=? WHERE run_id=?",
                ("b" * 40, run["run_id"]),
            )


def test_run_reads_are_bounded_and_unknown_run_is_not_found(tmp_path):
    context = setup_ledgers(tmp_path)
    run, _ = create_run(context)

    assert context["runs"].get_run(run["run_id"])["run_id"] == run["run_id"]
    assert len(context["runs"].list_runs(work_item_id=context["work_item"]["work_item_id"])) == 1
    assert context["runs"].list_events(run["run_id"])
    assert context["runs"].get_run("00000000-0000-4000-8000-000000000000") is None
    with pytest.raises(AgentRunError, match="limit"):
        context["runs"].list_events(run["run_id"], limit=501)

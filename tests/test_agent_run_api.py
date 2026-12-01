from __future__ import annotations

import hashlib
from dataclasses import replace

from fastapi.testclient import TestClient

from ai_company import api
from ai_company.agent_credentials import AgentCredentialLedger
from ai_company.agent_message_ledger import AgentMessageLedger
from ai_company.agent_registry import AgentRegistry
from ai_company.agent_run_ledger import AgentRunLedger
from ai_company.agent_run_worker import NoProviderAgentRunHandler
from ai_company.goal_run_planner import GoalRunPlanner, GoalTaskAssignmentHandler
from ai_company.development.orchestrator import ProposedChange
from ai_company.development.contracts import DevelopmentTask
from ai_company.owner_goal_ledger import OwnerGoalLedger
from ai_company.portfolio_registry import PortfolioRegistry
from ai_company.operational_controls import OperationalControlLedger
from ai_company.work_queue import WorkQueue
from ai_company.proposal_artifacts import ProposalArtifactStore


OWNER_KEY = "agent-run-api-owner-key-" + "x" * 32
SOURCE_SHA = "a" * 40
ACTOR = "test-human-owner"


def _enable_agent(registry: AgentRegistry, agent_id: str):
    registry.configure_agent(
        agent_id,
        display_name=f"{agent_id.title()} Specialist",
        role=agent_id,
        provider="ollama_local",
        model="qwen3:1.7b",
        adapter_version="ollama-local-v1",
        modalities=["text"],
        capabilities=["bounded_task_work"],
        declared_scopes=["task:read", "artifact:propose"],
        actor=ACTOR,
        reason="Configure the agent identity for API integration tests.",
    )
    registry.transition_agent(
        agent_id,
        new_status="enabled",
        actor=ACTOR,
        reason="Enable the agent identity for API integration tests.",
    )


def setup_api(monkeypatch, tmp_path):
    database = str(tmp_path / "agent-run-api.sqlite3")
    OperationalControlLedger(database)
    queue = WorkQueue(database, enforce_operational_controls=True)
    portfolio = PortfolioRegistry(database)
    goals = OwnerGoalLedger(database)
    registry = AgentRegistry(database)
    messages = AgentMessageLedger(database)
    credentials = AgentCredentialLedger(database)
    proposals = ProposalArtifactStore(database)
    runs = AgentRunLedger(database)

    product = portfolio.register_product(
        product_id="api_test_product",
        name="API Test Product",
        description="A product used for the source-bound agent-run API tests.",
        repository_url="https://github.com/example/api-test-product",
        branch="feat/api-test-product",
        lifecycle_status="development",
        platforms=["linux"],
        head_sha=SOURCE_SHA,
        actor=ACTOR,
    )
    work = portfolio.create_work_item(
        product_id=product["product_id"],
        objective="Add a source-bound agent-run API integration test.",
        acceptance_criteria=[
            "Bind every action to the exact source revision.",
            "Require a separate enabled reviewer identity.",
        ],
        path_allowlist=["docs/README.md"],
        priority=80,
        idempotency_key="agent-run-api-work",
        actor=ACTOR,
    )
    work = portfolio.transition_work_item(
        work["work_item_id"],
        new_status="queued",
        actor=ACTOR,
        reason="Queue the API test work item.",
    )
    work = portfolio.transition_work_item(
        work["work_item_id"],
        new_status="planning",
        actor=ACTOR,
        reason="Move the API test work item to planning.",
    )
    goal, _ = goals.create_goal(
        objective="Complete a source-bound run through the owner and agent APIs.",
        constraints=["Do not perform live provider calls or execute generated code."],
        priority=80,
        idempotency_key="agent-run-api-goal",
        actor=ACTOR,
    )

    for agent_id in ("implementer", "reviewer", "critic", "research", "executive"):
        _enable_agent(registry, agent_id)

    for name, value in (
        ("portfolio_registry", portfolio),
        ("owner_goal_ledger", goals),
        ("agent_registry", registry),
        ("agent_message_ledger", messages),
        ("agent_credential_ledger", credentials),
        ("proposal_artifact_store", proposals),
        ("agent_run_ledger", runs),
        ("agent_run_enqueue_queue", queue),
        (
            "agent_run_no_provider_handler",
            NoProviderAgentRunHandler(queue, runs, messages, registry),
        ),
        (
            "goal_run_planner",
            GoalRunPlanner(
                database,
                goals=goals,
                portfolio=portfolio,
                agents=registry,
                runs=runs,
                messages=messages,
                no_provider_handler=NoProviderAgentRunHandler(queue, runs, messages, registry),
            ),
        ),
    ):
        monkeypatch.setattr(api, name, value)

    monkeypatch.setattr(
        api,
        "settings",
        replace(
            api.settings,
            app_env="development",
            app_api_key="ordinary-api-test-key",
            owner_admin_api_key=OWNER_KEY,
            owner_approver_id=ACTOR,
            demo_mode=True,
            embedded_worker_enabled=False,
        ),
    )

    monkeypatch.setattr(
        api,
        "goal_task_assignment_handler",
        GoalTaskAssignmentHandler(queue, api.goal_run_planner),
    )

    issued = {
        agent_id: credentials.issue_credential(
            agent_id=agent_id,
            actor=ACTOR,
            require_enabled_agent=True,
        )["credential"]
        for agent_id in ("implementer", "reviewer", "critic", "research", "executive")
    }
    return {
        "database": database,
        "portfolio": portfolio,
        "goals": goals,
        "registry": registry,
        "messages": messages,
        "credentials": credentials,
        "proposals": proposals,
        "runs": runs,
        "product": product,
        "work": work,
        "goal": goal,
        "tokens": issued,
        "goal_assignment_handler": api.goal_task_assignment_handler,
    }


def owner_headers():
    return {"Authorization": f"Bearer {OWNER_KEY}"}


def agent_headers(token: str):
    return {"Authorization": f"Bearer {token}"}


def run_payload(context, **overrides):
    payload = {
        "work_item_id": context["work"]["work_item_id"],
        "goal_id": context["goal"]["goal_id"],
        "agent_id": "implementer",
        "source_branch": context["product"]["branch"],
        "source_sha": SOURCE_SHA,
        "idempotency_key": "api-source-bound-run-1",
    }
    payload.update(overrides)
    return payload


def make_proposal(context):
    work = context["work"]
    task = DevelopmentTask(
        task_id="api_update_docs",
        role="implementer",
        objective=work["objective"],
        acceptance_criteria=tuple(work["acceptance_criteria"]),
        allowed_paths=tuple(work["path_allowlist"]),
    )
    content = "Created by a deterministic test fixture; no model call occurred.\n"
    change = ProposedChange(
        path="docs/README.md",
        operation="create",
        content=content,
        content_sha256=hashlib.sha256(content.encode("utf-8")).hexdigest(),
    )
    return context["proposals"].store_proposal(
        work_item_id=work["work_item_id"],
        source_branch=context["product"]["branch"],
        source_sha=SOURCE_SHA,
        plan_id="api-agent-run-plan",
        task=task,
        provider="ollama_local",
        model="qwen3:1.7b",
        adapter_version="ollama-local-v1",
        prompt_sha256=hashlib.sha256(b"synthetic-public-test-prompt").hexdigest(),
        prompt_bytes=len(b"synthetic-public-test-prompt"),
        summary="Deterministic test proposal; not generated by a model.",
        changes=(change,),
        actor="implementer",
        idempotency_key="api-agent-run-proposal-1",
        live_provider_request=False,
    )


def test_owner_agent_run_routes_are_owner_only_and_source_bound(monkeypatch, tmp_path):
    context = setup_api(monkeypatch, tmp_path)

    with TestClient(api.app) as client:
        denied = client.get("/v1/owner/agent-runs")
        created = client.post(
            "/v1/owner/agent-runs",
            json=run_payload(context),
            headers=owner_headers(),
        )
        replay = client.post(
            "/v1/owner/agent-runs",
            json=run_payload(context),
            headers=owner_headers(),
        )
        listed = client.get("/v1/owner/agent-runs?status=planned", headers=owner_headers())
        detail = client.get(
            f"/v1/owner/agent-runs/{created.json()['run_id']}",
            headers=owner_headers(),
        )

    assert denied.status_code == 401
    assert created.status_code == 201
    assert created.json()["created"] is True
    assert created.json()["provider_dispatch_enabled"] is False
    assert created.json()["execution_enabled"] is False
    assert replay.status_code == 200
    assert replay.json()["created"] is False
    assert replay.json()["run_id"] == created.json()["run_id"]
    assert listed.status_code == 200
    assert listed.json()["count"] == 1
    assert detail.status_code == 200
    assert detail.json()["run"]["source_sha"] == SOURCE_SHA
    assert detail.json()["messages"] == []
    assert detail.json()["proposals"] == []
    assert detail.json()["reviews"] == []


def test_wrong_source_or_disabled_agent_cannot_be_assigned_through_owner_api(
    monkeypatch, tmp_path
):
    context = setup_api(monkeypatch, tmp_path)
    context["registry"].transition_agent(
        "critic",
        new_status="paused",
        actor=ACTOR,
        reason="Pause critic before the assignment test.",
    )

    with TestClient(api.app) as client:
        stale = client.post(
            "/v1/owner/agent-runs",
            json=run_payload(context, source_sha="b" * 40, idempotency_key="stale-api-run"),
            headers=owner_headers(),
        )
        disabled = client.post(
            "/v1/owner/agent-runs",
            json=run_payload(context, agent_id="critic", idempotency_key="paused-api-run"),
            headers=owner_headers(),
        )

    assert stale.status_code == 409
    assert disabled.status_code == 422


def test_assigned_agent_can_start_link_message_and_attach_its_own_proposal(
    monkeypatch, tmp_path
):
    context = setup_api(monkeypatch, tmp_path)

    with TestClient(api.app) as client:
        created = client.post(
            "/v1/owner/agent-runs",
            json=run_payload(context),
            headers=owner_headers(),
        )
        run_id = created.json()["run_id"]
        run = context["runs"].get_run(run_id)
        started = client.post(
            f"/v1/agent/runs/{run_id}/start",
            headers=agent_headers(context["tokens"]["implementer"]),
        )
        message = client.post(
            "/v1/agent/messages",
            json={
                "run_id": run_id,
                "recipient_agent_id": "reviewer",
                "message_type": "review_request",
                "correlation_id": run["correlation_id"],
                "task_id": "request_review",
                "payload": {
                    "artifact_refs": ["proposal-pending"],
                    "review_scope": "Verify source provenance and acceptance criteria.",
                },
                "idempotency_key": "api-run-review-request",
            },
            headers=agent_headers(context["tokens"]["implementer"]),
        )
        proposal = make_proposal(context)
        attached = client.post(
            f"/v1/agent/runs/{run_id}/proposal",
            json={"proposal_id": proposal["proposal_id"]},
            headers=agent_headers(context["tokens"]["implementer"]),
        )
        detail = client.get(f"/v1/owner/agent-runs/{run_id}", headers=owner_headers())

    assert created.status_code == 201
    assert started.status_code == 200
    assert started.json()["status"] == "running"
    assert message.status_code == 201
    assert message.json()["run_id"] == run_id
    assert attached.status_code == 200
    assert attached.json()["proposal_id"] == proposal["proposal_id"]
    assert detail.status_code == 200
    assert detail.json()["messages"][0]["message_id"] == message.json()["message_id"]
    assert detail.json()["proposals"][0]["proposal_id"] == proposal["proposal_id"]


def test_only_separate_enabled_reviewer_role_can_review_run_via_agent_api(
    monkeypatch, tmp_path
):
    context = setup_api(monkeypatch, tmp_path)
    proposal = make_proposal(context)

    with TestClient(api.app) as client:
        created = client.post(
            "/v1/owner/agent-runs",
            json=run_payload(context),
            headers=owner_headers(),
        )
        run_id = created.json()["run_id"]
        client.post(
            f"/v1/agent/runs/{run_id}/start",
            headers=agent_headers(context["tokens"]["implementer"]),
        )
        client.post(
            f"/v1/agent/runs/{run_id}/proposal",
            json={"proposal_id": proposal["proposal_id"]},
            headers=agent_headers(context["tokens"]["implementer"]),
        )
        moved = client.post(
            f"/v1/owner/agent-runs/{run_id}/transition",
            json={
                "new_status": "awaiting_review",
                "reason": "Submit the source-bound proposal for independent review.",
            },
            headers=owner_headers(),
        )
        wrong_role = client.post(
            f"/v1/agent/runs/{run_id}/review",
            json={
                "decision": "approved",
                "evidence_sha256": "c" * 64,
                "reason": "Attempt a review using a non-reviewer identity.",
            },
            headers=agent_headers(context["tokens"]["critic"]),
        )
        approved = client.post(
            f"/v1/agent/runs/{run_id}/review",
            json={
                "decision": "approved",
                "evidence_sha256": "d" * 64,
                "reason": "The independent reviewer approves the source-bound proposal.",
            },
            headers=agent_headers(context["tokens"]["reviewer"]),
        )

    assert created.status_code == 201
    assert moved.status_code == 200
    assert wrong_role.status_code == 409
    assert approved.status_code == 200
    assert approved.json()["status"] == "succeeded"


def test_wrong_agent_cannot_start_or_attach_to_another_agents_run(monkeypatch, tmp_path):
    context = setup_api(monkeypatch, tmp_path)
    proposal = make_proposal(context)

    with TestClient(api.app) as client:
        created = client.post(
            "/v1/owner/agent-runs",
            json=run_payload(context),
            headers=owner_headers(),
        )
        run_id = created.json()["run_id"]
        wrong_start = client.post(
            f"/v1/agent/runs/{run_id}/start",
            headers=agent_headers(context["tokens"]["critic"]),
        )
        client.post(
            f"/v1/agent/runs/{run_id}/start",
            headers=agent_headers(context["tokens"]["implementer"]),
        )
        wrong_attach = client.post(
            f"/v1/agent/runs/{run_id}/proposal",
            json={"proposal_id": proposal["proposal_id"]},
            headers=agent_headers(context["tokens"]["critic"]),
        )

    assert created.status_code == 201
    assert wrong_start.status_code == 403
    assert wrong_attach.status_code == 403



def test_owner_can_queue_only_a_supported_correlated_no_provider_message_batch(
    monkeypatch, tmp_path
):
    context = setup_api(monkeypatch, tmp_path)

    with TestClient(api.app) as client:
        created = client.post(
            "/v1/owner/agent-runs",
            json=run_payload(context),
            headers=owner_headers(),
        )
        run_id = created.json()["run_id"]
        before_message = client.post(
            f"/v1/owner/agent-runs/{run_id}/enqueue",
            headers=owner_headers(),
        )
        run = context["runs"].get_run(run_id)
        message = client.post(
            "/v1/owner/agent-messages",
            json={
                "sender_agent_id": "research",
                "recipient_agent_id": "implementer",
                "message_type": "task_context",
                "correlation_id": run["correlation_id"],
                "task_id": "api_task_context",
                "payload": {
                    "objective": context["work"]["objective"],
                    "acceptance_criteria": context["work"]["acceptance_criteria"],
                },
                "idempotency_key": "api-agent-run-task-context",
            },
            headers=owner_headers(),
        )
        queued = client.post(
            f"/v1/owner/agent-runs/{run_id}/enqueue",
            headers=owner_headers(),
        )
        replay = client.post(
            f"/v1/owner/agent-runs/{run_id}/enqueue",
            headers=owner_headers(),
        )

    assert created.status_code == 201
    assert before_message.status_code == 409
    assert message.status_code == 201
    assert queued.status_code == 202
    assert queued.json()["task_type"] == "agent_run_no_provider"
    assert queued.json()["queue_status"] == "pending"
    assert queued.json()["provider_calls"] == 0
    assert queued.json()["code_execution"] is False
    assert queued.json()["worker_service_enabled"] is False
    assert replay.status_code == 202
    assert replay.json()["queue_item_id"] == queued.json()["queue_item_id"]
    assert context["runs"].get_run(run_id)["status"] == "planned"



def _enable_assignment_coordinator(context):
    context["registry"].configure_agent(
        "executive",
        display_name="Executive Planner",
        role="executive",
        provider="ollama_local",
        model="qwen3:1.7b",
        adapter_version="ollama-local-v1",
        modalities=["text"],
        capabilities=["task_planning"],
        declared_scopes=["task:assign", "message:send"],
        actor=ACTOR,
        reason="Enable the deterministic planner coordinator for integration tests.",
    )


def _record_plan_for_next_work(context, *, objective: str, acceptance: list[str]):
    context["goals"].transition_goal(
        context["goal"]["goal_id"],
        new_status="planning",
        actor=ACTOR,
        reason="Begin explicit owner-authored dependency planning.",
    )
    context["goals"].record_plan(
        context["goal"]["goal_id"],
        tasks=[
            {
                "task_id": "next_specialist_task",
                "title": "Next specialist task",
                "objective": objective,
                "assigned_role": "implementer",
                "depends_on": [],
                "acceptance_criteria": acceptance,
            }
        ],
        actor=ACTOR,
        rationale="Owner authored the next product work item and its acceptance criteria.",
    )


def test_owner_can_enqueue_all_ready_goal_tasks_without_selecting_agent_ids(
    monkeypatch, tmp_path
):
    context = setup_api(monkeypatch, tmp_path)
    _enable_assignment_coordinator(context)
    context["registry"].configure_agent(
        "implementer",
        display_name="Implementer Specialist",
        role="implementer",
        provider="ollama_local",
        model="qwen3:1.7b",
        adapter_version="ollama-local-v1",
        modalities=["text"],
        capabilities=["bounded_task_work"],
        declared_scopes=["task:read", "message:receive", "message:send", "artifact:propose"],
        actor=ACTOR,
        reason="Grant the minimum declared scopes for deterministic task assignment.",
    )
    _record_plan_for_next_work(
        context,
        objective=context["work"]["objective"],
        acceptance=context["work"]["acceptance_criteria"],
    )

    with TestClient(api.app) as client:
        denied = client.post(
            f"/v1/owner/goals/{context['goal']['goal_id']}/assign-ready",
            json={"reason": "Queue ready tasks for automatic capability matching."},
        )
        queued = client.post(
            f"/v1/owner/goals/{context['goal']['goal_id']}/assign-ready",
            json={"reason": "Queue ready tasks for automatic capability matching."},
            headers=owner_headers(),
        )
        replay = client.post(
            f"/v1/owner/goals/{context['goal']['goal_id']}/assign-ready",
            json={"reason": "Retry the initial goal assignment request."},
            headers=owner_headers(),
        )

    assert denied.status_code == 401
    assert queued.status_code == 202
    assert queued.json()["task_type"] == "goal_task_assignment"
    assert queued.json()["queue_status"] == "pending"
    assert queued.json()["worker_service_enabled"] is False
    assert queued.json()["provider_calls"] == 0
    assert queued.json()["code_execution"] is False
    assert replay.status_code == 202
    assert replay.json()["queue_item_id"] == queued.json()["queue_item_id"]


def test_approved_run_review_queues_next_goal_dependency_assignment(
    monkeypatch, tmp_path
):
    context = setup_api(monkeypatch, tmp_path)
    _enable_assignment_coordinator(context)
    context["registry"].configure_agent(
        "implementer",
        display_name="Implementer Specialist",
        role="implementer",
        provider="ollama_local",
        model="qwen3:1.7b",
        adapter_version="ollama-local-v1",
        modalities=["text"],
        capabilities=["bounded_task_work"],
        declared_scopes=["task:read", "message:receive", "message:send", "artifact:propose"],
        actor=ACTOR,
        reason="Grant the minimum declared scopes for deterministic task assignment.",
    )
    next_objective = "Complete the next explicit specialist task after approval."
    next_acceptance = ["The next specialist task follows the approved prerequisite."]
    _record_plan_for_next_work(
        context,
        objective=next_objective,
        acceptance=next_acceptance,
    )
    context["portfolio"].create_work_item(
        product_id=context["product"]["product_id"],
        objective=next_objective,
        acceptance_criteria=next_acceptance,
        path_allowlist=["docs/NEXT.md"],
        priority=70,
        idempotency_key="api-next-specialist-work-item",
        actor=ACTOR,
    )

    proposal = make_proposal(context)
    with TestClient(api.app) as client:
        created = client.post(
            "/v1/owner/agent-runs",
            json=run_payload(context),
            headers=owner_headers(),
        )
        run_id = created.json()["run_id"]
        run = context["runs"].get_run(run_id)
        started = client.post(
            f"/v1/agent/runs/{run_id}/start",
            headers=agent_headers(context["tokens"]["implementer"]),
        )
        attached = client.post(
            f"/v1/agent/runs/{run_id}/proposal",
            json={"proposal_id": proposal["proposal_id"]},
            headers=agent_headers(context["tokens"]["implementer"]),
        )
        moved = client.post(
            f"/v1/owner/agent-runs/{run_id}/transition",
            json={
                "new_status": "awaiting_review",
                "reason": "Submit the prerequisite source-bound proposal for review.",
            },
            headers=owner_headers(),
        )
        approved = client.post(
            f"/v1/agent/runs/{run_id}/review",
            json={
                "decision": "approved",
                "evidence_sha256": "d" * 64,
                "reason": "Independent reviewer approves the prerequisite run.",
            },
            headers=agent_headers(context["tokens"]["reviewer"]),
        )

    assert created.status_code == 201
    assert started.status_code == 200
    assert attached.status_code == 200
    assert moved.status_code == 200
    assert approved.status_code == 200
    assert approved.json()["status"] == "succeeded"
    next_assignment = approved.json()["next_goal_assignment"]
    assert next_assignment["queued"] is True
    assert next_assignment["task_type"] == "goal_task_assignment"
    assert next_assignment["queue_status"] == "pending"
    assert context["runs"].get_run(run_id)["goal_id"] == context["goal"]["goal_id"]

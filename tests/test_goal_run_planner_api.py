from __future__ import annotations

from dataclasses import replace

from fastapi.testclient import TestClient

from ai_company import api
from ai_company.agent_message_ledger import AgentMessageLedger
from ai_company.agent_registry import AgentRegistry
from ai_company.agent_run_ledger import AgentRunLedger
from ai_company.agent_run_worker import NoProviderAgentRunHandler
from ai_company.goal_run_planner import GoalRunPlanner
from ai_company.owner_goal_ledger import OwnerGoalLedger
from ai_company.portfolio_registry import PortfolioRegistry
from ai_company.work_queue import WorkQueue


OWNER_KEY = "goal-task-assignment-owner-key-" + "x" * 32
ACTOR = "test-owner"
SHA = "b" * 40
BRANCH = "feature/goal-task-assignment-api"


def _enable(registry, agent_id, role, capabilities, scopes):
    registry.configure_agent(
        agent_id,
        display_name=f"{agent_id.title()} Assignment API Agent",
        role=role,
        provider="ollama_local",
        model="offline-mock",
        adapter_version="mock-v1",
        modalities=["text"],
        capabilities=capabilities,
        declared_scopes=scopes,
        actor=ACTOR,
        reason="Configure an owner goal task assignment API test agent.",
    )
    registry.transition_agent(
        agent_id, new_status="enabled", actor=ACTOR,
        reason="Enable an agent for the assignment API test.",
    )


def _setup(monkeypatch, tmp_path):
    database = str(tmp_path / "goal-task-assignment-api.sqlite3")
    portfolio = PortfolioRegistry(database)
    goals = OwnerGoalLedger(database)
    registry = AgentRegistry(database)
    messages = AgentMessageLedger(database)
    queue = WorkQueue(database)

    product = portfolio.register_product(
        product_id="goal_task_api_product",
        name="Goal Task API Product",
        description="A bounded product record for assignment route tests.",
        repository_url="https://github.com/example/goal-task-api-product",
        branch=BRANCH,
        lifecycle_status="development",
        platforms=["linux"],
        head_sha=SHA,
        actor=ACTOR,
    )
    work = portfolio.create_work_item(
        product_id=product["product_id"],
        objective="Assign this exact bounded task to a capability-compatible specialist.",
        acceptance_criteria=[
            "The assigned run pins the registered source revision.",
            "The handoff enters the durable local queue.",
        ],
        path_allowlist=["docs/README.md"],
        dependencies=[],
        priority=80,
        idempotency_key="goal-task-api-work-v1",
        actor=ACTOR,
    )
    portfolio.transition_work_item(
        work["work_item_id"], new_status="queued", actor=ACTOR,
        reason="Queue the exact work item for the API test.",
    )
    goal, _ = goals.create_goal(
        objective="Exercise an owner-authorized product task assignment route.",
        constraints=["Keep assignment provider-free until separately approved."],
        priority=80,
        idempotency_key="goal-task-api-goal-v1",
        actor=ACTOR,
    )
    goals.transition_goal(
        goal["goal_id"], new_status="planning", actor=ACTOR,
        reason="Begin the saved plan for the owner assignment API test.",
    )
    goals.record_plan(
        goal["goal_id"],
        tasks=[{
            "task_id": "implement_bounded",
            "title": "Implement bounded task",
            "objective": work["objective"],
            "assigned_role": "implementer",
            "depends_on": [],
            "acceptance_criteria": work["acceptance_criteria"],
        }],
        actor=ACTOR,
        rationale="Match the exact existing queued portfolio work item.",
    )
    _enable(
        registry, "executive", "executive",
        ["task_planning"], ["task:assign", "message:send"],
    )
    _enable(
        registry, "implementer", "implementer",
        ["bounded_task_work"],
        ["task:read", "message:receive", "message:send", "artifact:propose"],
    )
    runs = AgentRunLedger(
        database, portfolio=portfolio, goals=goals,
        agents=registry, messages=messages,
    )
    handler = NoProviderAgentRunHandler(queue, runs, messages, registry)
    planner = GoalRunPlanner(
        database, goals=goals, portfolio=portfolio, agents=registry,
        runs=runs, messages=messages, no_provider_handler=handler,
    )

    for name, value in (
        ("work_queue", queue),
        ("portfolio_registry", portfolio),
        ("owner_goal_ledger", goals),
        ("agent_registry", registry),
        ("agent_message_ledger", messages),
        ("agent_run_ledger", runs),
        ("no_provider_agent_run_handler", handler),
        ("goal_run_planner", planner),
    ):
        monkeypatch.setattr(api, name, value)
    monkeypatch.setattr(
        api, "settings",
        replace(
            api.settings,
            app_env="development",
            app_api_key="ordinary-application-api-key",
            owner_admin_api_key=OWNER_KEY,
            owner_approver_id=ACTOR,
            demo_mode=True,
            embedded_worker_enabled=False,
        ),
    )
    return {"goal": goal, "queue": queue, "runs": runs, "messages": messages}


def test_goal_task_assignment_requires_owner_authentication_and_is_idempotent(monkeypatch, tmp_path):
    context = _setup(monkeypatch, tmp_path)
    path = f"/v1/owner/goals/{context['goal']['goal_id']}/tasks/implement_bounded/assign"
    payload = {"reason": "Owner authorizes this bounded no-provider task assignment."}

    with TestClient(api.app) as client:
        denied = client.post(path, json=payload)
        created = client.post(path, json=payload, headers={"Authorization": f"Bearer {OWNER_KEY}"})
        replay = client.post(path, json=payload, headers={"Authorization": f"Bearer {OWNER_KEY}"})

    assert denied.status_code == 401
    assert created.status_code == 201
    assert created.json()["created"] is True
    assert created.json()["provider_calls"] == 0
    assert created.json()["provider_dispatch_enabled"] is False
    assert created.json()["code_execution"] is False
    assert created.json()["queue_item"]["task_type"] == "agent_run_no_provider"
    assert created.json()["run"]["source_sha"] == SHA
    assert replay.status_code == 200
    assert replay.json()["created"] is False
    assert replay.json()["run"]["run_id"] == created.json()["run"]["run_id"]
    assert context["queue"].get(created.json()["queue_item"]["id"]).status == "pending"


def test_assignment_route_rejects_unknown_plan_task_without_creating_runs(monkeypatch, tmp_path):
    context = _setup(monkeypatch, tmp_path)
    path = f"/v1/owner/goals/{context['goal']['goal_id']}/tasks/not_in_plan/assign"

    with TestClient(api.app) as client:
        response = client.post(
            path,
            json={"reason": "Owner asks to assign a task outside the saved plan."},
            headers={"Authorization": f"Bearer {OWNER_KEY}"},
        )

    assert response.status_code == 422
    assert context["runs"].list_runs() == []

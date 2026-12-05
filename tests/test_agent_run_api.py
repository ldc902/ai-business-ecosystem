from __future__ import annotations

from dataclasses import replace

from fastapi.testclient import TestClient

from ai_company import api
from ai_company.agent_credentials import AgentCredentialLedger
from ai_company.agent_message_ledger import AgentMessageLedger
from ai_company.agent_registry import AgentRegistry
from ai_company.agent_run_ledger import AgentRunError, AgentRunLedger
from ai_company.owner_goal_ledger import OwnerGoalLedger
from ai_company.portfolio_registry import PortfolioRegistry


OWNER_KEY = "source-bound-agent-run-owner-key-" + "x" * 32
APP_KEY = "ordinary-application-key"
ACTOR = "test-human-owner"
SOURCE_SHA = "a" * 40
SOURCE_BRANCH = "feature/source-bound-api-test"


def _enable_agent(registry: AgentRegistry, agent_id: str) -> None:
    registry.configure_agent(
        agent_id,
        display_name=f"{agent_id.title()} Specialist",
        role=agent_id,
        provider="ollama_local",
        model="qwen3:1.7b",
        adapter_version="ollama-local-v1",
        modalities=["text"],
        capabilities=["bounded_task_work"],
        declared_scopes=["task:read", "message:send", "message:receive"],
        actor=ACTOR,
        reason="Configure a source-bound run API test identity.",
    )
    registry.transition_agent(
        agent_id,
        new_status="enabled",
        actor=ACTOR,
        reason="Enable the configured source-bound run API test identity.",
    )


def setup_api(monkeypatch, tmp_path):
    database = str(tmp_path / "source-bound-run-api.sqlite3")
    portfolio = PortfolioRegistry(database)
    goals = OwnerGoalLedger(database)
    registry = AgentRegistry(database)
    messages = AgentMessageLedger(database)
    credentials = AgentCredentialLedger(database)

    product = portfolio.register_product(
        product_id="source_bound_api_product",
        name="Source Bound API Test Product",
        description="A deterministic product fixture for source-bound run API tests.",
        repository_url="https://github.com/example/source-bound-api-product",
        branch=SOURCE_BRANCH,
        lifecycle_status="development",
        platforms=["linux"],
        head_sha=SOURCE_SHA,
        actor=ACTOR,
    )
    work = portfolio.create_work_item(
        product_id=product["product_id"],
        objective="Implement one bounded change against the exact registered source revision.",
        acceptance_criteria=[
            "Use only the declared repository path scope.",
            "Keep the registered source revision unchanged.",
        ],
        path_allowlist=["docs/README.md"],
        dependencies=[],
        priority=80,
        idempotency_key="source-bound-api-work-item",
        actor=ACTOR,
    )
    work = portfolio.transition_work_item(
        work["work_item_id"],
        new_status="queued",
        actor=ACTOR,
        reason="Queue the exact work item for the source-bound API test.",
    )

    goal, _ = goals.create_goal(
        objective="Complete one source-bound implementation task safely.",
        constraints=[
            "Do not call a model provider.",
            "Do not execute generated code.",
        ],
        priority=80,
        idempotency_key="source-bound-api-goal",
        actor=ACTOR,
    )
    goals.transition_goal(
        goal["goal_id"],
        new_status="planning",
        actor=ACTOR,
        reason="Start the explicit owner-authored source-bound task plan.",
    )
    goals.record_plan(
        goal["goal_id"],
        tasks=[
            {
                "task_id": "bounded_change",
                "title": "Implement a bounded change",
                "objective": work["objective"],
                "assigned_role": "implementer",
                "depends_on": [],
                "acceptance_criteria": work["acceptance_criteria"],
            }
        ],
        actor=ACTOR,
        rationale="Use the exact queued portfolio work item as the plan task contract.",
    )

    for agent_id in ("implementer", "critic", "executive"):
        _enable_agent(registry, agent_id)

    runs = AgentRunLedger(
        database,
        portfolio=portfolio,
        goals=goals,
        agents=registry,
        messages=messages,
    )

    for name, value in (
        ("portfolio_registry", portfolio),
        ("owner_goal_ledger", goals),
        ("agent_registry", registry),
        ("agent_message_ledger", messages),
        ("agent_credential_ledger", credentials),
        ("agent_run_ledger", runs),
    ):
        monkeypatch.setattr(api, name, value)

    monkeypatch.setattr(
        api,
        "settings",
        replace(
            api.settings,
            app_env="development",
            app_api_key=APP_KEY,
            owner_admin_api_key=OWNER_KEY,
            owner_approver_id=ACTOR,
            demo_mode=True,
            embedded_worker_enabled=False,
        ),
    )

    tokens = {
        agent_id: credentials.issue_credential(
            agent_id=agent_id,
            actor=ACTOR,
            require_enabled_agent=True,
        )["credential"]
        for agent_id in ("implementer", "critic", "executive")
    }
    return {
        "database": database,
        "portfolio": portfolio,
        "goals": goals,
        "registry": registry,
        "messages": messages,
        "credentials": credentials,
        "runs": runs,
        "product": product,
        "work": work,
        "goal": goal,
        "tokens": tokens,
    }


def owner_headers():
    return {"Authorization": f"Bearer {OWNER_KEY}"}


def agent_headers(token: str):
    return {"Authorization": f"Bearer {token}"}


def run_payload(context, **overrides):
    values = {
        "work_item_id": context["work"]["work_item_id"],
        "goal_id": context["goal"]["goal_id"],
        "agent_id": "implementer",
        "source_branch": SOURCE_BRANCH,
        "source_sha": SOURCE_SHA,
        "idempotency_key": "source-bound-run-api-v1",
    }
    values.update(overrides)
    return values


def test_owner_run_routes_require_the_separate_owner_control_plane(monkeypatch, tmp_path):
    context = setup_api(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        missing = client.post(
            "/v1/owner/agent-runs",
            json=run_payload(context),
        )
        ordinary = client.post(
            "/v1/owner/agent-runs",
            json=run_payload(context),
            headers=agent_headers(APP_KEY),
        )
        unauthenticated_list = client.get("/v1/owner/agent-runs")

    assert missing.status_code == 401
    assert ordinary.status_code == 401
    assert unauthenticated_list.status_code == 401
    assert context["runs"].list_runs() == []


def test_owner_can_create_inspect_and_idempotently_replay_source_bound_run(monkeypatch, tmp_path):
    context = setup_api(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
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
        listed = client.get(
            "/v1/owner/agent-runs?status=planned",
            headers=owner_headers(),
        )
        detail = client.get(
            f"/v1/owner/agent-runs/{created.json()['run_id']}",
            headers=owner_headers(),
        )

    assert created.status_code == 201
    assert created.headers["cache-control"] == "no-store"
    assert created.json()["created"] is True
    assert created.json()["status"] == "planned"
    assert created.json()["source_sha"] == SOURCE_SHA
    assert created.json()["provider_dispatch_enabled"] is False
    assert created.json()["execution_enabled"] is False

    assert replay.status_code == 200
    assert replay.json()["created"] is False
    assert replay.json()["run_id"] == created.json()["run_id"]
    assert replay.json()["correlation_id"] == created.json()["correlation_id"]

    assert listed.status_code == 200
    assert listed.json()["count"] == 1
    assert listed.json()["provider_dispatch_enabled"] is False
    assert detail.status_code == 200
    assert detail.json()["run"]["task_contract"]["path_allowlist"] == ["docs/README.md"]
    assert detail.json()["messages"] == []
    assert detail.json()["events"][0]["event_type"] == "run_created"


def test_owner_api_rejects_a_source_revision_that_differs_from_registered_product(monkeypatch, tmp_path):
    context = setup_api(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        stale = client.post(
            "/v1/owner/agent-runs",
            json=run_payload(context, source_sha="b" * 40),
            headers=owner_headers(),
        )
        wrong_branch = client.post(
            "/v1/owner/agent-runs",
            json=run_payload(
                context,
                source_branch="feature/another-branch",
                idempotency_key="wrong-source-branch",
            ),
            headers=owner_headers(),
        )
    assert stale.status_code == 409
    assert wrong_branch.status_code == 409
    assert context["runs"].list_runs() == []


def test_only_the_assigned_credential_can_start_a_run(monkeypatch, tmp_path):
    context = setup_api(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        created = client.post(
            "/v1/owner/agent-runs",
            json=run_payload(context),
            headers=owner_headers(),
        )
        run_id = created.json()["run_id"]
        wrong_agent = client.post(
            f"/v1/agent/runs/{run_id}/start",
            headers=agent_headers(context["tokens"]["critic"]),
        )
        assigned_agent = client.post(
            f"/v1/agent/runs/{run_id}/start",
            headers=agent_headers(context["tokens"]["implementer"]),
        )

    assert created.status_code == 201
    assert wrong_agent.status_code == 404
    assert assigned_agent.status_code == 200
    assert assigned_agent.json()["status"] == "running"
    assert assigned_agent.json()["execution_enabled"] is False
    assert "no model or code was executed" in assigned_agent.json()["note"]


def test_only_assigned_agent_can_fail_its_run_and_cancel_linked_work(monkeypatch, tmp_path):
    context = setup_api(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        created = client.post(
            "/v1/owner/agent-runs",
            json=run_payload(context),
            headers=owner_headers(),
        )
        run_id = created.json()["run_id"]
        started = client.post(
            f"/v1/agent/runs/{run_id}/start",
            headers=agent_headers(context["tokens"]["implementer"]),
        )
        wrong_agent = client.post(
            f"/v1/agent/runs/{run_id}/fail",
            headers=agent_headers(context["tokens"]["critic"]),
        )
        failed = client.post(
            f"/v1/agent/runs/{run_id}/fail",
            headers=agent_headers(context["tokens"]["implementer"]),
        )
        repeated = client.post(
            f"/v1/agent/runs/{run_id}/fail",
            headers=agent_headers(context["tokens"]["implementer"]),
        )

    assert created.status_code == 201
    assert started.status_code == 200
    assert wrong_agent.status_code == 404
    assert failed.status_code == 200
    assert failed.headers["cache-control"] == "no-store, max-age=0"
    assert failed.json()["status"] == "failed"
    assert failed.json()["work_item_status"] == "cancelled"
    assert failed.json()["provider_dispatch_enabled"] is False
    assert failed.json()["execution_enabled"] is False
    assert repeated.status_code == 200
    assert repeated.json()["status"] == "failed"
    assert context["runs"].get_run(run_id)["status"] == "failed"
    assert (
        context["portfolio"].get_work_item(context["work"]["work_item_id"])["status"]
        == "cancelled"
    )


def test_failure_closure_rolls_back_both_ledgers_on_audit_failure(monkeypatch, tmp_path):
    context = setup_api(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        created = client.post(
            "/v1/owner/agent-runs",
            json=run_payload(context),
            headers=owner_headers(),
        )
        run_id = created.json()["run_id"]
        started = client.post(
            f"/v1/agent/runs/{run_id}/start",
            headers=agent_headers(context["tokens"]["implementer"]),
        )
        original_event = context["runs"]._event
        work_item_id = context["work"]["work_item_id"]
        work_events_before = len(
            context["portfolio"].list_events(
                entity_type="work_item", entity_id=work_item_id
            )
        )

        def fail_run_audit(*_args, **_kwargs):
            raise AgentRunError("synthetic run-audit failure")

        monkeypatch.setattr(context["runs"], "_event", fail_run_audit)
        failed = client.post(
            f"/v1/agent/runs/{run_id}/fail",
            headers=agent_headers(context["tokens"]["implementer"]),
        )
        assert failed.status_code == 409
        assert context["runs"].get_run(run_id)["status"] == "running"
        assert context["portfolio"].get_work_item(work_item_id)["status"] == "queued"
        assert len(
            context["portfolio"].list_events(
                entity_type="work_item", entity_id=work_item_id
            )
        ) == work_events_before

        monkeypatch.setattr(context["runs"], "_event", original_event)
        recovered = client.post(
            f"/v1/agent/runs/{run_id}/fail",
            headers=agent_headers(context["tokens"]["implementer"]),
        )

    assert created.status_code == 201
    assert started.status_code == 200
    assert recovered.status_code == 200
    assert recovered.json()["status"] == "failed"
    assert recovered.json()["work_item_status"] == "cancelled"
    assert len(
        context["portfolio"].list_events(
            entity_type="work_item", entity_id=context["work"]["work_item_id"]
        )
    ) == work_events_before + 1


def test_run_start_fails_closed_after_assigned_agent_identity_changes(monkeypatch, tmp_path):
    context = setup_api(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        created = client.post(
            "/v1/owner/agent-runs",
            json=run_payload(context),
            headers=owner_headers(),
        )
        run_id = created.json()["run_id"]
        context["registry"].transition_agent(
            "implementer",
            new_status="paused",
            actor=ACTOR,
            reason="Pause before changing the assigned agent model.",
        )
        context["registry"].configure_agent(
            "implementer",
            display_name="Implementer Specialist",
            role="implementer",
            provider="ollama_local",
            model="qwen3:4b",
            adapter_version="ollama-local-v1",
            modalities=["text"],
            capabilities=["bounded_task_work"],
            declared_scopes=["task:read", "message:send", "message:receive"],
            actor=ACTOR,
            reason="Change the agent profile after the run was created.",
        )
        context["registry"].transition_agent(
            "implementer",
            new_status="enabled",
            actor=ACTOR,
            reason="Re-enable the changed identity for a stale-run test.",
        )
        credentials = context["credentials"].issue_credential(
            agent_id="implementer",
            actor=ACTOR,
            require_enabled_agent=True,
        )["credential"]
        started = client.post(
            f"/v1/agent/runs/{run_id}/start",
            headers=agent_headers(credentials),
        )

    assert created.status_code == 201
    assert started.status_code == 409
    assert context["runs"].get_run(run_id)["status"] == "blocked"


def test_authenticated_run_message_is_linked_and_foreign_agent_is_rejected_before_persisting(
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
        correlation_id = created.json()["correlation_id"]

        sent = client.post(
            "/v1/agent/messages",
            json={
                "recipient_agent_id": "executive",
                "message_type": "coordination_note",
                "correlation_id": correlation_id,
                "task_id": "bounded_change",
                "payload": {"note": "The assigned implementer is reporting coordination status."},
                "idempotency_key": "run-associated-message-v1",
            },
            headers=agent_headers(context["tokens"]["implementer"]),
        )
        count_after_valid = len(context["messages"].list_messages())
        foreign = client.post(
            "/v1/agent/messages",
            json={
                "recipient_agent_id": "executive",
                "message_type": "coordination_note",
                "correlation_id": correlation_id,
                "task_id": "bounded_change",
                "payload": {"note": "An unrelated agent cannot attach work to this run."},
                "idempotency_key": "foreign-run-associated-message-v1",
            },
            headers=agent_headers(context["tokens"]["critic"]),
        )
        detail = client.get(
            f"/v1/owner/agent-runs/{run_id}",
            headers=owner_headers(),
        )

    assert created.status_code == 201
    assert sent.status_code == 201
    assert sent.json()["linked_run_id"] == run_id
    assert sent.json()["execution_enabled"] is False
    assert foreign.status_code == 409
    assert len(context["messages"].list_messages()) == count_after_valid
    assert detail.status_code == 200
    assert len(detail.json()["messages"]) == 1
    assert detail.json()["messages"][0]["sender_agent_id"] == "implementer"



def test_agent_run_inbox_is_scoped_to_the_authenticated_agent(monkeypatch, tmp_path):
    context = setup_api(monkeypatch, tmp_path)
    other_work = context["portfolio"].create_work_item(
        product_id=context["product"]["product_id"],
        objective="Prepare an independent review task for the critic agent.",
        acceptance_criteria=["Review only the declared document scope."],
        path_allowlist=["docs/review.md"],
        dependencies=[],
        priority=60,
        idempotency_key="critic-inbox-work-item",
        actor=ACTOR,
    )
    context["portfolio"].transition_work_item(
        other_work["work_item_id"],
        new_status="queued",
        actor=ACTOR,
        reason="Queue the critic's independent review task.",
    )
    critic_payload = run_payload(
        context,
        work_item_id=other_work["work_item_id"],
        goal_id=None,
        agent_id="critic",
        idempotency_key="critic-inbox-run-v1",
    )

    with TestClient(api.app) as client:
        implementer_created = client.post(
            "/v1/owner/agent-runs",
            json=run_payload(context),
            headers=owner_headers(),
        )
        critic_created = client.post(
            "/v1/owner/agent-runs",
            json=critic_payload,
            headers=owner_headers(),
        )
        implementer_inbox = client.get(
            "/v1/agent/runs/inbox?limit=10",
            headers=agent_headers(context["tokens"]["implementer"]),
        )
        critic_inbox = client.get(
            "/v1/agent/runs/inbox?limit=10&agent_id=implementer",
            headers=agent_headers(context["tokens"]["critic"]),
        )

    assert implementer_created.status_code == 201
    assert critic_created.status_code == 201
    assert implementer_inbox.status_code == 200
    assert critic_inbox.status_code == 200
    assert implementer_inbox.headers["cache-control"] == "no-store, max-age=0"
    assert implementer_inbox.headers["pragma"] == "no-cache"
    assert implementer_inbox.json()["agent_id"] == "implementer"
    assert critic_inbox.json()["agent_id"] == "critic"
    assert implementer_inbox.json()["count"] == 1
    assert critic_inbox.json()["count"] == 1
    assert implementer_inbox.json()["runs"][0]["run_id"] == implementer_created.json()["run_id"]
    assert critic_inbox.json()["runs"][0]["run_id"] == critic_created.json()["run_id"]
    assert implementer_inbox.json()["runs"][0]["agent_id"] == "implementer"
    assert critic_inbox.json()["runs"][0]["agent_id"] == "critic"
    assert implementer_inbox.json()["provider_dispatch_enabled"] is False
    assert implementer_inbox.json()["execution_enabled"] is False
    assert critic_inbox.json()["provider_dispatch_enabled"] is False
    assert critic_inbox.json()["execution_enabled"] is False


def test_agent_run_inbox_hides_started_runs_and_requires_agent_credentials(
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
        before_start = client.get(
            "/v1/agent/runs/inbox",
            headers=agent_headers(context["tokens"]["implementer"]),
        )
        started = client.post(
            f"/v1/agent/runs/{run_id}/start",
            headers=agent_headers(context["tokens"]["implementer"]),
        )
        after_start = client.get(
            "/v1/agent/runs/inbox",
            headers=agent_headers(context["tokens"]["implementer"]),
        )
        missing = client.get("/v1/agent/runs/inbox")
        ordinary_app_key = client.get(
            "/v1/agent/runs/inbox",
            headers=agent_headers(APP_KEY),
        )
        owner_key = client.get(
            "/v1/agent/runs/inbox",
            headers=owner_headers(),
        )

    assert created.status_code == 201
    assert before_start.status_code == 200
    assert before_start.json()["count"] == 1
    assert started.status_code == 200
    assert after_start.status_code == 200
    assert after_start.json()["count"] == 0
    assert missing.status_code == 401
    assert ordinary_app_key.status_code == 401
    assert owner_key.status_code == 401

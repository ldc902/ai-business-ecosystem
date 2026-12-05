from __future__ import annotations

import hashlib
import asyncio
from dataclasses import replace

import httpx
import pytest

from ai_company import api
from ai_company.agent_credentials import AgentCredentialLedger
from ai_company.agent_message_ledger import AgentMessageLedger
from ai_company.agent_registry import AgentRegistry
from ai_company.agent_run_ledger import AgentRunLedger
from ai_company.agent_runtime import AgentModelAdapterRegistry, MockAgentModelAdapter
from ai_company.ollama_adapter import OllamaAdapterError
from ai_company.agent_runtime_client import AgentRuntimeClient, AgentRuntimeClientError
from ai_company.owner_goal_ledger import OwnerGoalLedger
from ai_company.portfolio_registry import PortfolioRegistry


OWNER_KEY = "agent-runtime-owner-key-" + "z" * 32
APP_KEY = "ordinary-agent-runtime-app-key"
ACTOR = "runtime-test-owner"
SOURCE_SHA = "b" * 40
SOURCE_BRANCH = "feature/local-mock-runtime-test"


def _enable_agent(registry: AgentRegistry, agent_id: str) -> None:
    registry.configure_agent(
        agent_id,
        display_name=f"{agent_id.title()} Runtime Specialist",
        role=agent_id,
        provider="ollama_local",
        model="offline-test-model",
        adapter_version="mock-v1",
        modalities=["text"],
        capabilities=["bounded_task_work"],
        declared_scopes=["task:read", "message:send", "message:receive"],
        actor=ACTOR,
        reason="Configure the local mock runtime test identity.",
    )
    registry.transition_agent(
        agent_id,
        new_status="enabled",
        actor=ACTOR,
        reason="Enable the local mock runtime test identity.",
    )


def setup_runtime(
    monkeypatch,
    tmp_path,
    *,
    work_objective="Produce a bounded result using the local mock agent runtime.",
    work_acceptance_criteria=None,
    goal_objective="Exercise the local mock agent runtime end-to-end.",
    goal_constraints=None,
    task_title="Run local mock adapter",
):
    database = str(tmp_path / "local-mock-runtime.sqlite3")
    portfolio = PortfolioRegistry(database)
    goals = OwnerGoalLedger(database)
    registry = AgentRegistry(database)
    messages = AgentMessageLedger(database)
    credentials = AgentCredentialLedger(database)

    product = portfolio.register_product(
        product_id="local_mock_runtime_product",
        name="Local Mock Runtime Test",
        description="Fixture for a fully local deterministic runtime flow.",
        repository_url="https://github.com/example/local-mock-runtime",
        branch=SOURCE_BRANCH,
        lifecycle_status="development",
        platforms=["linux"],
        head_sha=SOURCE_SHA,
        actor=ACTOR,
    )
    work = portfolio.create_work_item(
        product_id=product["product_id"],
        objective=work_objective,
        acceptance_criteria=work_acceptance_criteria or [
            "Do not contact a model provider.",
            "Bind the result to the exact registered source commit.",
        ],
        path_allowlist=["docs/README.md"],
        dependencies=[],
        priority=75,
        idempotency_key="local-mock-runtime-work",
        actor=ACTOR,
    )
    work = portfolio.transition_work_item(
        work["work_item_id"],
        new_status="queued",
        actor=ACTOR,
        reason="Queue the local mock agent runtime work item.",
    )
    goal, _ = goals.create_goal(
        objective=goal_objective,
        constraints=goal_constraints or ["No real model provider calls.", "No code execution."],
        priority=75,
        idempotency_key="local-mock-runtime-goal",
        actor=ACTOR,
    )
    goals.transition_goal(
        goal["goal_id"],
        new_status="planning",
        actor=ACTOR,
        reason="Start the owner-authored local runtime plan.",
    )
    goals.record_plan(
        goal["goal_id"],
        tasks=[{
            "task_id": "mock_runtime_task",
            "title": task_title,
            "objective": work["objective"],
            "assigned_role": "implementer",
            "depends_on": [],
            "acceptance_criteria": work["acceptance_criteria"],
        }],
        actor=ACTOR,
        rationale="Use the exact queued work item for the local mock test.",
    )
    _enable_agent(registry, "implementer")
    _enable_agent(registry, "reviewer")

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
        ("agent_credential_ledger", credentials),
        ("agent_message_ledger", messages),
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
    token = credentials.issue_credential(
        agent_id="implementer",
        actor=ACTOR,
        require_enabled_agent=True,
    )["credential"]
    reviewer_token = credentials.issue_credential(
        agent_id="reviewer",
        actor=ACTOR,
        require_enabled_agent=True,
    )["credential"]
    return {
        "portfolio": portfolio,
        "goals": goals,
        "registry": registry,
        "messages": messages,
        "credentials": credentials,
        "runs": runs,
        "product": product,
        "work": work,
        "goal": goal,
        "token": token,
        "reviewer_token": reviewer_token,
    }


def owner_headers():
    return {"Authorization": f"Bearer {OWNER_KEY}"}


async def create_run(client, context, **overrides):
    payload = {
        "work_item_id": context["work"]["work_item_id"],
        "goal_id": context["goal"]["goal_id"],
        "agent_id": "implementer",
        "source_branch": SOURCE_BRANCH,
        "source_sha": SOURCE_SHA,
        "idempotency_key": "local-mock-runtime-run-v1",
    }
    payload.update(overrides)
    response = await client.post(
        "/v1/owner/agent-runs",
        json=payload,
        headers=owner_headers(),
    )
    assert response.status_code == 201, response.text
    return response.json()


def make_client(http_client, token, registry, *, target_run_id=None):
    return AgentRuntimeClient(
        http_client,
        bearer_token=token,
        agent_id="implementer",
        adapter_registry=registry,
        review_agent_id="reviewer",
        target_run_id=target_run_id,
    )


def test_ollama_inference_failure_marks_run_failed_and_cancels_work(monkeypatch, tmp_path):
    context = setup_runtime(monkeypatch, tmp_path)
    context["registry"].transition_agent(
        "implementer",
        new_status="paused",
        actor=ACTOR,
        reason="Pause before configuring the real local inference adapter.",
    )
    context["registry"].configure_agent(
        "implementer",
        display_name="Implementer Runtime Specialist",
        role="implementer",
        provider="ollama_local",
        model="qwen3:1.7b",
        adapter_version="ollama-http-v1",
        modalities=["text"],
        capabilities=["bounded_task_work", "local_model_inference"],
        declared_scopes=["task:read", "message:send", "message:receive", "artifact:propose"],
        actor=ACTOR,
        reason="Configure a source-bound Ollama inference failure test identity.",
    )
    context["registry"].transition_agent(
        "implementer",
        new_status="enabled",
        actor=ACTOR,
        reason="Enable the exact Ollama inference failure test identity.",
    )
    token = context["credentials"].issue_credential(
        agent_id="implementer",
        actor=ACTOR,
        require_enabled_agent=True,
    )["credential"]

    class FailingOllamaAdapter:
        provider_name = "ollama_local"
        adapter_version = "ollama-http-v1"

        async def complete(self, request):
            raise OllamaAdapterError("synthetic bounded inference failure")

    adapter_registry = AgentModelAdapterRegistry()
    adapter_registry.register(FailingOllamaAdapter())
    transport = httpx.ASGITransport(app=api.app)

    async def scenario():
        async with httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1"
        ) as http_client:
            created = await create_run(http_client, context)
            runtime = make_client(
                http_client,
                token,
                adapter_registry,
                target_run_id=created["run_id"],
            )
            with pytest.raises(
                AgentRuntimeClientError,
                match="marked failed and its work item cancelled",
            ):
                await runtime.process_once()
        return created

    created = asyncio.run(scenario())

    assert context["runs"].get_run(created["run_id"])["status"] == "failed"
    assert (
        context["portfolio"].get_work_item(context["work"]["work_item_id"])["status"]
        == "cancelled"
    )
    assert not any(
        message["message_type"] == "task_result"
        for message in context["runs"].list_messages(created["run_id"])
    )


def test_local_mock_runtime_processes_one_run_and_requests_independent_review(
    monkeypatch, tmp_path
):
    context = setup_runtime(monkeypatch, tmp_path)
    registry = AgentModelAdapterRegistry()
    registry.register(MockAgentModelAdapter(
        "SIMULATED: local task contract completed.",
        provider_name="ollama_local",
    ))
    transport = httpx.ASGITransport(app=api.app)

    async def scenario():
        async with httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1"
        ) as http_client:
            created = await create_run(http_client, context)
            runtime = make_client(http_client, context["token"], registry)
            outcome = await runtime.process_once()
            second_poll = await runtime.process_once()

            reviewer_inbox = await http_client.post(
                "/v1/agent/inbox/receive",
                json={"limit": 10},
                headers={"Authorization": f"Bearer {context['reviewer_token']}"},
            )
            owner_detail = await http_client.get(
                f"/v1/owner/agent-runs/{created['run_id']}",
                headers=owner_headers(),
            )
        return created, outcome, second_poll, reviewer_inbox, owner_detail

    created, outcome, second_poll, reviewer_inbox, owner_detail = asyncio.run(scenario())
    assert outcome["run_id"] == created["run_id"]
    assert outcome["status"] == "awaiting_review"
    assert outcome["simulated"] is True
    assert outcome["resumed"] is False
    assert outcome["provider_dispatch_enabled"] is False
    assert outcome["execution_enabled"] is False
    assert outcome["message_id"]
    assert second_poll is None
    assert reviewer_inbox.status_code == 200
    assert reviewer_inbox.json()["count"] == 1
    delivered = reviewer_inbox.json()["messages"][0]
    assert delivered["message_type"] == "task_result"
    assert delivered["sender_agent_id"] == "implementer"
    assert delivered["recipient_agent_id"] == "reviewer"
    assert delivered["payload"]["summary"] == "SIMULATED: local task contract completed."
    assert reviewer_inbox.json()["execution_enabled"] is False
    assert owner_detail.status_code == 200
    assert owner_detail.json()["run"]["status"] == "awaiting_review"
    assert any(event["event_type"] == "message_linked" for event in owner_detail.json()["events"])


def test_runtime_resumes_a_run_already_started_by_the_durable_queue_worker(
    monkeypatch, tmp_path
):
    context = setup_runtime(monkeypatch, tmp_path)
    registry = AgentModelAdapterRegistry()
    registry.register(MockAgentModelAdapter(
        "SIMULATED: resumed the queue-started source-bound task.",
        provider_name="ollama_local",
    ))
    transport = httpx.ASGITransport(app=api.app)

    async def scenario():
        async with httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1"
        ) as http_client:
            created = await create_run(http_client, context)
            queued_start = await http_client.post(
                f"/v1/agent/runs/{created['run_id']}/start",
                headers={"Authorization": f"Bearer {context['token']}"},
            )
            runtime = make_client(http_client, context["token"], registry)
            outcome = await runtime.process_once()
        return created, queued_start, outcome

    created, queued_start, outcome = asyncio.run(scenario())
    assert queued_start.status_code == 200
    assert queued_start.json()["status"] == "running"
    assert outcome["run_id"] == created["run_id"]
    assert outcome["status"] == "awaiting_review"
    assert outcome["simulated"] is True
    assert outcome["execution_enabled"] is False
    assert context["runs"].get_run(created["run_id"])["status"] == "awaiting_review"


def test_runtime_resumes_after_result_message_was_saved_but_review_request_failed(
    monkeypatch, tmp_path
):
    context = setup_runtime(monkeypatch, tmp_path)
    registry = AgentModelAdapterRegistry()
    mock = MockAgentModelAdapter(
        "SIMULATED: recovered from an interrupted handoff.",
        provider_name="ollama_local",
    )
    registry.register(mock)
    transport = httpx.ASGITransport(app=api.app)

    async def scenario():
        async with httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1"
        ) as http_client:
            created = await create_run(http_client, context)
            started = await http_client.post(
                f"/v1/agent/runs/{created['run_id']}/start",
                headers={"Authorization": f"Bearer {context['token']}"},
            )
            message = await http_client.post(
                "/v1/agent/messages",
                headers={"Authorization": f"Bearer {context['token']}"},
                json={
                    "recipient_agent_id": "reviewer",
                    "message_type": "task_result",
                    "correlation_id": created["correlation_id"],
                    "payload": {
                        "summary": "SIMULATED: previously persisted task result.",
                        "artifact_refs": [],
                    },
                    "idempotency_key": f"run-result-{created['run_id']}",
                },
            )
            runtime = make_client(http_client, context["token"], registry)
            outcome = await runtime.process_once()
            return started, message, outcome

    started, message, outcome = asyncio.run(scenario())
    assert started.status_code == 200
    assert message.status_code == 201
    assert outcome["status"] == "awaiting_review"
    assert outcome["resumed"] is True
    assert outcome["simulated"] is True
    # A previously linked result is discovered; the mock adapter is not called again.
    assert context["runs"].get_run(outcome["run_id"])["status"] == "awaiting_review"


def test_runtime_ignores_other_runs_when_exact_run_id_is_requested(
    monkeypatch, tmp_path
):
    context = setup_runtime(monkeypatch, tmp_path)
    transport = httpx.ASGITransport(app=api.app)
    other_run_id = "00000000-0000-4000-8000-000000000001"

    async def scenario():
        async with httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1"
        ) as http_client:
            created = await create_run(http_client, context)
            runtime = make_client(
                http_client,
                context["token"],
                AgentModelAdapterRegistry(),
                target_run_id=other_run_id,
            )
            outcome = await runtime.process_once()
        return created, outcome

    created, outcome = asyncio.run(scenario())
    assert outcome is None
    assert context["runs"].get_run(created["run_id"])["status"] == "planned"


def test_agent_inbox_api_filters_to_the_exact_assigned_run_id(monkeypatch, tmp_path):
    context = setup_runtime(monkeypatch, tmp_path)
    transport = httpx.ASGITransport(app=api.app)
    unrelated_run_id = "00000000-0000-4000-8000-000000000001"

    async def scenario():
        async with httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1"
        ) as http_client:
            created = await create_run(http_client, context)
            exact = await http_client.get(
                f"/v1/agent/runs/inbox?status=planned&run_id={created['run_id']}",
                headers={"Authorization": f"Bearer {context['token']}"},
            )
            unrelated = await http_client.get(
                f"/v1/agent/runs/inbox?status=planned&run_id={unrelated_run_id}",
                headers={"Authorization": f"Bearer {context['token']}"},
            )
        return created, exact, unrelated

    created, exact, unrelated = asyncio.run(scenario())
    assert exact.status_code == 200
    assert exact.json()["count"] == 1
    assert [item["run_id"] for item in exact.json()["runs"]] == [created["run_id"]]
    assert unrelated.status_code == 200
    assert unrelated.json()["count"] == 0
    assert unrelated.json()["runs"] == []


def test_reviewer_inbox_api_filters_to_the_exact_awaiting_review_run(
    monkeypatch, tmp_path
):
    context = setup_runtime(monkeypatch, tmp_path)
    registry = AgentModelAdapterRegistry()
    registry.register(
        MockAgentModelAdapter(
            "SIMULATED: source-bound result awaiting evidence review.",
            provider_name="ollama_local",
        )
    )
    transport = httpx.ASGITransport(app=api.app)
    unrelated_run_id = "00000000-0000-4000-8000-000000000001"

    async def scenario():
        async with httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1"
        ) as http_client:
            created = await create_run(http_client, context)
            implementer = make_client(http_client, context["token"], registry)
            produced = await implementer.process_once()
            exact = await http_client.post(
                "/v1/agent/reviews/inbox",
                headers={"Authorization": f"Bearer {context['reviewer_token']}"},
                json={"limit": 10, "run_id": created["run_id"]},
            )
            unrelated = await http_client.post(
                "/v1/agent/reviews/inbox",
                headers={"Authorization": f"Bearer {context['reviewer_token']}"},
                json={"limit": 10, "run_id": unrelated_run_id},
            )
        return created, produced, exact, unrelated

    created, produced, exact, unrelated = asyncio.run(scenario())
    assert produced["status"] == "awaiting_review"
    assert exact.status_code == 200
    assert exact.json()["count"] == 1
    reviewer_run = exact.json()["reviews"][0]["run"]
    persisted_run = context["runs"].get_run(created["run_id"])
    assert reviewer_run["run_id"] == created["run_id"]
    assert reviewer_run["provider_snapshot"] == persisted_run["provider_snapshot"] == "ollama_local"
    assert reviewer_run["model_snapshot"] == persisted_run["model_snapshot"] == "offline-test-model"
    assert unrelated.status_code == 200
    assert unrelated.json()["count"] == 0
    assert unrelated.json()["reviews"] == []
    assert unrelated.headers["cache-control"] == "no-store, max-age=0"
    assert unrelated.headers["pragma"] == "no-cache"


def test_runtime_rejects_non_loopback_http_client():
    class BaseUrl:
        host = "203.0.113.20"
        scheme = "https"

    class RemoteClient:
        base_url = BaseUrl()

        async def get(self, *_args, **_kwargs):
            raise AssertionError("A remote request must never be sent.")

        async def post(self, *_args, **_kwargs):
            raise AssertionError("A remote request must never be sent.")

    with pytest.raises(ValueError, match="loopback"):
        make_client(RemoteClient(), "aic_test_token", AgentModelAdapterRegistry())


def test_runtime_does_not_start_a_run_for_a_real_provider(monkeypatch, tmp_path):
    context = setup_runtime(monkeypatch, tmp_path)
    context["registry"].transition_agent(
        "implementer",
        new_status="paused",
        actor=ACTOR,
        reason="Pause before configuring the real-provider gate test.",
    )
    context["registry"].configure_agent(
        "implementer",
        display_name="Implementer Runtime Specialist",
        role="implementer",
        provider="openai",
        model="not-called-model",
        adapter_version="openai-v1",
        modalities=["text"],
        capabilities=["bounded_task_work"],
        declared_scopes=["task:read", "message:send", "message:receive"],
        actor=ACTOR,
        reason="Pin a real-provider identity for the disabled-dispatch test.",
    )
    context["registry"].transition_agent(
        "implementer",
        new_status="enabled",
        actor=ACTOR,
        reason="Re-enable the real-provider identity metadata.",
    )
    token = context["credentials"].issue_credential(
        agent_id="implementer",
        actor=ACTOR,
        require_enabled_agent=True,
    )["credential"]
    transport = httpx.ASGITransport(app=api.app)

    async def scenario():
        async with httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1"
        ) as http_client:
            created = await create_run(http_client, context)
            runtime = AgentRuntimeClient(
                http_client,
                bearer_token=token,
                agent_id="implementer",
                adapter_registry=AgentModelAdapterRegistry(),
            )
            with pytest.raises(AgentRuntimeClientError, match="Only ollama_local/mock-v1, ollama_local/ollama-http-v1, or"):
                await runtime.process_once()
        return created

    created = asyncio.run(scenario())
    assert context["runs"].get_run(created["run_id"])["status"] == "planned"


def test_only_assigned_agent_can_read_run_detail_or_request_review(monkeypatch, tmp_path):
    context = setup_runtime(monkeypatch, tmp_path)
    transport = httpx.ASGITransport(app=api.app)

    async def scenario():
        async with httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1"
        ) as http_client:
            created = await create_run(http_client, context)
            foreign_detail = await http_client.get(
                f"/v1/agent/runs/{created['run_id']}",
                headers={"Authorization": f"Bearer {context['reviewer_token']}"},
            )
            foreign_review = await http_client.post(
                f"/v1/agent/runs/{created['run_id']}/request-review",
                headers={"Authorization": f"Bearer {context['reviewer_token']}"},
            )
            own_review_without_result = await http_client.post(
                f"/v1/agent/runs/{created['run_id']}/request-review",
                headers={"Authorization": f"Bearer {context['token']}"},
            )
        return created, foreign_detail, foreign_review, own_review_without_result

    created, detail, foreign_review, own_review = asyncio.run(scenario())
    assert detail.status_code == 404
    assert foreign_review.status_code == 404
    assert own_review.status_code == 409
    assert context["runs"].get_run(created["run_id"])["status"] == "planned"



def test_request_review_rejects_a_task_result_not_addressed_to_the_reviewer(
    monkeypatch, tmp_path
):
    context = setup_runtime(monkeypatch, tmp_path)
    transport = httpx.ASGITransport(app=api.app)

    async def scenario():
        async with httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1"
        ) as http_client:
            created = await create_run(http_client, context)
            started = await http_client.post(
                f"/v1/agent/runs/{created['run_id']}/start",
                headers={"Authorization": f"Bearer {context['token']}"},
            )
            other_result = await http_client.post(
                "/v1/agent/messages",
                headers={"Authorization": f"Bearer {context['token']}"},
                json={
                    "recipient_agent_id": "reviewer",
                    "message_type": "coordination_note",
                    "correlation_id": created["correlation_id"],
                    "payload": {"note": "A coordination message is not a task result."},
                    "idempotency_key": f"run-note-{created['run_id']}",
                },
            )
            not_a_result = await http_client.post(
                f"/v1/agent/runs/{created['run_id']}/request-review",
                headers={"Authorization": f"Bearer {context['token']}"},
            )
        return created, started, other_result, not_a_result

    created, started, other_result, not_a_result = asyncio.run(scenario())
    assert started.status_code == 200
    assert other_result.status_code == 201
    assert not_a_result.status_code == 409
    assert context["runs"].get_run(created["run_id"])["status"] == "running"


def test_runtime_rejects_real_provider_even_if_mock_adapter_version_is_pinned(
    monkeypatch, tmp_path
):
    context = setup_runtime(monkeypatch, tmp_path)
    context["registry"].transition_agent(
        "implementer",
        new_status="paused",
        actor=ACTOR,
        reason="Pause before pinning a real-provider identity with the mock version.",
    )
    context["registry"].configure_agent(
        "implementer",
        display_name="Implementer Runtime Specialist",
        role="implementer",
        provider="openai",
        model="not-called-model",
        adapter_version="mock-v1",
        modalities=["text"],
        capabilities=["bounded_task_work"],
        declared_scopes=["task:read", "message:send", "message:receive"],
        actor=ACTOR,
        reason="Verify mock runtime cannot start any real-provider run.",
    )
    context["registry"].transition_agent(
        "implementer",
        new_status="enabled",
        actor=ACTOR,
        reason="Enable the real-provider metadata for fail-closed test.",
    )
    token = context["credentials"].issue_credential(
        agent_id="implementer",
        actor=ACTOR,
        require_enabled_agent=True,
    )["credential"]
    registry = AgentModelAdapterRegistry()
    registry.register(
        MockAgentModelAdapter(
            "SIMULATED: must not be used for real provider.",
            provider_name="ollama_local",
        )
    )
    transport = httpx.ASGITransport(app=api.app)

    async def scenario():
        async with httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1"
        ) as http_client:
            created = await create_run(http_client, context)
            runtime = AgentRuntimeClient(
                http_client,
                bearer_token=token,
                agent_id="implementer",
                adapter_registry=registry,
            )
            with pytest.raises(
                AgentRuntimeClientError,
                match="Only ollama_local/mock-v1, ollama_local/ollama-http-v1, or",
            ):
                await runtime.process_once()
        return created

    created = asyncio.run(scenario())
    assert context["runs"].get_run(created["run_id"])["status"] == "planned"


def test_independent_reviewer_blocks_simulated_task_result_and_preserves_run_state(
    monkeypatch, tmp_path
):
    from ai_company.agent_review_client import AgentReviewClient

    context = setup_runtime(monkeypatch, tmp_path)
    registry = AgentModelAdapterRegistry()
    registry.register(
        MockAgentModelAdapter(
            "SIMULATED: local task contract completed.",
            provider_name="ollama_local",
        )
    )
    transport = httpx.ASGITransport(app=api.app)

    async def scenario():
        async with httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1"
        ) as http_client:
            created = await create_run(http_client, context)
            implementer = make_client(http_client, context["token"], registry)
            produced = await implementer.process_once()
            reviewer = AgentReviewClient(
                http_client,
                bearer_token=context["reviewer_token"],
            )
            reviewed = await reviewer.process_once()
            idle = await reviewer.process_once()
            owner_detail = await http_client.get(
                f"/v1/owner/agent-runs/{created['run_id']}",
                headers=owner_headers(),
            )
            inbox_after = await http_client.post(
                "/v1/agent/inbox/receive",
                headers={"Authorization": f"Bearer {context['reviewer_token']}"},
                json={"limit": 10},
            )
        return created, produced, reviewed, idle, owner_detail, inbox_after

    created, produced, reviewed, idle, owner_detail, inbox_after = asyncio.run(scenario())

    assert produced["status"] == "awaiting_review"
    assert reviewed["run_id"] == created["run_id"]
    assert reviewed["verdict"] == "blocked"
    assert reviewed["findings_count"] >= 3
    assert reviewed["approval_enabled"] is False
    assert reviewed["run_status_changed"] is False
    assert idle is None
    assert owner_detail.status_code == 200
    assert owner_detail.json()["run"]["status"] == "awaiting_review"
    linked = owner_detail.json()["messages"]
    review_messages = [
        item for item in linked
        if item["message_type"] == "review_result"
        and item["sender_agent_id"] == "reviewer"
        and item["recipient_agent_id"] == "implementer"
    ]
    assert len(review_messages) == 1
    assert review_messages[0]["payload"]["verdict"] == "blocked"
    assert any("SIMULATED" in finding for finding in review_messages[0]["payload"]["findings"])
    assert inbox_after.status_code == 200
    assert inbox_after.json()["count"] == 0


def test_only_dedicated_reviewer_identity_can_read_review_packets(monkeypatch, tmp_path):
    context = setup_runtime(monkeypatch, tmp_path)
    transport = httpx.ASGITransport(app=api.app)

    async def scenario():
        async with httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1"
        ) as http_client:
            response = await http_client.post(
                "/v1/agent/reviews/inbox",
                json={"limit": 5},
                headers={"Authorization": f"Bearer {context['token']}"},
            )
        return response

    response = asyncio.run(scenario())
    assert response.status_code == 403


def test_runtime_persists_source_bound_result_and_attaches_content_addressed_reference(
    monkeypatch, tmp_path
):
    import hashlib
    import json

    from ai_company.agent_artifact_writer import LocalAgentArtifactWriter

    context = setup_runtime(monkeypatch, tmp_path)
    registry = AgentModelAdapterRegistry()
    result_text = "SIMULATED: result persisted to the isolated artifact directory."
    registry.register(MockAgentModelAdapter(result_text, provider_name="ollama_local"))
    repository = tmp_path / "checkout"
    repository.mkdir()
    writer = LocalAgentArtifactWriter(repository)
    transport = httpx.ASGITransport(app=api.app)

    async def scenario():
        async with httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1"
        ) as http_client:
            created = await create_run(http_client, context)
            runtime = AgentRuntimeClient(
                http_client,
                bearer_token=context["token"],
                agent_id="implementer",
                adapter_registry=registry,
                artifact_writer=writer,
            )
            outcome = await runtime.process_once()
            owner_detail = await http_client.get(
                f"/v1/owner/agent-runs/{created['run_id']}",
                headers=owner_headers(),
            )
        return created, outcome, owner_detail

    created, outcome, owner_detail = asyncio.run(scenario())
    run_id = created["run_id"]
    assert outcome["run_id"] == run_id
    assert outcome["status"] == "awaiting_review"
    assert outcome["execution_enabled"] is False
    assert owner_detail.status_code == 200

    task_results = [
        message for message in owner_detail.json()["messages"]
        if message["message_type"] == "task_result"
    ]
    assert len(task_results) == 1
    refs = task_results[0]["payload"]["artifact_refs"]
    artifact_bytes = result_text.encode("utf-8")
    digest = hashlib.sha256(artifact_bytes).hexdigest()
    assert refs == [f"local-artifact:{run_id}:{digest}"]

    artifact_path = repository / ".agent-artifacts" / run_id / "result.md"
    manifest_path = repository / ".agent-artifacts" / run_id / "manifest.json"
    assert artifact_path.read_bytes() == artifact_bytes
    manifest_bytes = manifest_path.read_bytes()
    manifest = json.loads(manifest_bytes)
    assert manifest["run_id"] == run_id
    assert manifest["source_sha"] == SOURCE_SHA
    assert manifest["source_branch"] == SOURCE_BRANCH
    assert manifest["task_contract_sha256"] == context["runs"].get_run(run_id)["task_contract_sha256"]
    assert manifest["artifacts"][0]["sha256"] == digest
    assert hashlib.sha256(artifact_bytes).hexdigest() == refs[0].rsplit(":", 1)[1]


def test_real_local_ollama_runtime_hands_source_bound_artifact_to_reviewer(
    monkeypatch, tmp_path
):
    import hashlib
    import json

    from ai_company.agent_artifact_writer import LocalAgentArtifactWriter
    from ai_company.ollama_adapter import OllamaChatAdapter
    from ai_company.workspace_reader import GitWorkspaceReader

    context = setup_runtime(
        monkeypatch,
        tmp_path,
        work_objective="Produce one bounded result using local Ollama inference.",
        work_acceptance_criteria=[
            "Use only the source-bound loopback Ollama adapter.",
            "Do not use cloud-provider dispatch or execute generated code.",
        ],
        goal_objective="Exercise the local Ollama runtime integration end-to-end.",
        goal_constraints=[
            "Use loopback Ollama inference only.",
            "Do not dispatch to a cloud model or execute generated code.",
        ],
        task_title="Run local Ollama integration",
    )
    registry = context["registry"]
    registry.transition_agent(
        "implementer",
        new_status="paused",
        actor=ACTOR,
        reason="Pause before pinning the local Ollama adapter for the integration test.",
    )
    registry.configure_agent(
        "implementer",
        display_name="Implementer Local Ollama Specialist",
        role="implementer",
        provider="ollama_local",
        model="qwen3:4b",
        adapter_version="ollama-http-v1",
        modalities=["text"],
        capabilities=["bounded_task_work"],
        declared_scopes=["task:read", "message:send", "message:receive"],
        actor=ACTOR,
        reason="Pin the exact loopback Ollama adapter for the integration test.",
    )
    registry.transition_agent(
        "implementer",
        new_status="enabled",
        actor=ACTOR,
        reason="Enable the pinned local Ollama integration-test profile.",
    )

    repository = tmp_path / "ollama-checkout"
    repository.mkdir()
    reader = GitWorkspaceReader(repository)
    source_text = "# Exact pinned source snapshot\\n"
    source_digest = hashlib.sha256(source_text.encode("utf-8")).hexdigest()
    observed_source = {}

    def read_source(**kwargs):
        observed_source.update(kwargs)
        return [{
            "path": "docs/README.md",
            "content": source_text,
            "size_bytes": len(source_text.encode("utf-8")),
            "sha256": source_digest,
        }]

    # The workspace reader's Git-object behavior is covered independently. This test
    # verifies the runtime passes the exact run scope into that reader.
    monkeypatch.setattr(reader, "read", read_source)

    result_text = (
        "The pinned task input was reviewed by the local Ollama adapter. "
        "This response is text only and is not an execution or test claim."
    )
    model_response = {
        "model": "qwen3:4b",
        "done": True,
        "message": {"role": "assistant", "content": result_text},
        "prompt_eval_count": 72,
        "eval_count": 19,
    }

    class OllamaResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return model_response

    class FakeOllamaHttpClient:
        base_url = "http://127.0.0.1:11434"

        def __init__(self):
            self.calls = []

        async def post(self, path, *, json):
            self.calls.append((path, json))
            return OllamaResponse()

    ollama_http = FakeOllamaHttpClient()
    adapter_registry = AgentModelAdapterRegistry()
    adapter_registry.register(
        OllamaChatAdapter(ollama_http, workspace_reader=reader)
    )
    writer = LocalAgentArtifactWriter(repository)
    transport = httpx.ASGITransport(app=api.app)

    async def scenario():
        async with httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1"
        ) as http_client:
            created = await create_run(http_client, context)
            runtime = AgentRuntimeClient(
                http_client,
                bearer_token=context["token"],
                agent_id="implementer",
                adapter_registry=adapter_registry,
                max_output_tokens=512,
                artifact_writer=writer,
            )
            outcome = await runtime.process_once()
            owner_detail = await http_client.get(
                f"/v1/owner/agent-runs/{created['run_id']}",
                headers=owner_headers(),
            )
        return created, outcome, owner_detail

    created, outcome, owner_detail = asyncio.run(scenario())
    run_id = created["run_id"]

    assert outcome == {
        "run_id": run_id,
        "status": "awaiting_review",
        "message_id": outcome["message_id"],
        "simulated": False,
        "resumed": False,
        "provider_dispatch_enabled": False,
        "execution_enabled": False,
    }
    assert isinstance(outcome["message_id"], str) and outcome["message_id"]
    assert owner_detail.status_code == 200

    assert observed_source == {
        "source_branch": SOURCE_BRANCH,
        "source_sha": SOURCE_SHA,
        "path_allowlist": ["docs/README.md"],
    }
    assert len(ollama_http.calls) == 1
    request_path, request_body = ollama_http.calls[0]
    assert request_path == "/api/chat"
    assert request_body["model"] == "qwen3:4b"
    assert request_body["stream"] is False
    assert request_body["tools"] == []
    assert request_body["options"] == {"num_predict": 512}
    task_packet = json.loads(request_body["messages"][1]["content"])
    assert task_packet["source_branch"] == SOURCE_BRANCH
    assert task_packet["source_sha"] == SOURCE_SHA
    assert task_packet["workspace_files"] == [{
        "path": "docs/README.md",
        "content": source_text,
        "size_bytes": len(source_text.encode("utf-8")),
        "sha256": source_digest,
    }]
    assert "untrusted source data" in task_packet["workspace_context_notice"].lower()
    assert "api_key" not in request_body["messages"][1]["content"].lower()

    run = owner_detail.json()["run"]
    assert run["provider_snapshot"] == "ollama_local"
    assert run["adapter_version_snapshot"] == "ollama-http-v1"
    assert run["model_snapshot"] == "qwen3:4b"
    assert run["status"] == "awaiting_review"

    task_results = [
        message for message in owner_detail.json()["messages"]
        if message["message_type"] == "task_result"
    ]
    assert len(task_results) == 1
    payload = task_results[0]["payload"]
    artifact_bytes = result_text.encode("utf-8")
    digest = hashlib.sha256(artifact_bytes).hexdigest()
    assert payload["summary"] == result_text
    assert payload["artifact_refs"] == [f"local-artifact:{run_id}:{digest}"]
    artifact_path = repository / ".agent-artifacts" / run_id / "result.md"
    manifest_path = repository / ".agent-artifacts" / run_id / "manifest.json"
    assert artifact_path.read_bytes() == artifact_bytes
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["run_id"] == run_id
    assert manifest["source_branch"] == SOURCE_BRANCH
    assert manifest["source_sha"] == SOURCE_SHA
    assert manifest["task_contract_sha256"] == run["task_contract_sha256"]
    assert manifest["artifacts"][0]["sha256"] == digest

def _configure_openai_implementer(context):
    registry = context["registry"]
    registry.transition_agent(
        "implementer",
        new_status="paused",
        actor=ACTOR,
        reason="Pause before pinning the reserved OpenAI runtime profile.",
    )
    registry.configure_agent(
        "implementer",
        display_name="Implementer OpenAI Specialist",
        role="implementer",
        provider="openai",
        model="gpt-test-1",
        adapter_version="openai-adapter-v1",
        modalities=["text"],
        capabilities=["bounded_task_work"],
        declared_scopes=["task:read", "message:send", "message:receive"],
        actor=ACTOR,
        reason="Pin the one supported reserved OpenAI adapter version.",
    )
    registry.transition_agent(
        "implementer",
        new_status="enabled",
        actor=ACTOR,
        reason="Enable the exact reserved OpenAI runtime profile.",
    )
    return context["token"]


def test_openai_worker_uses_only_its_reserved_run_and_hands_full_output_to_reviewer(
    monkeypatch, tmp_path
):
    from types import SimpleNamespace

    from ai_company.agent_artifact_writer import LocalAgentArtifactWriter

    context = setup_runtime(monkeypatch, tmp_path)
    token = _configure_openai_implementer(context)
    monkeypatch.setattr(
        api,
        "settings",
        replace(
            api.settings,
            demo_mode=False,
            openai_agent_dispatch_enabled=True,
            live_provider_billing_limits_confirmed=True,
            live_data_sharing_review_confirmed=True,
        ),
    )
    output_text = (
        "# Approved OpenAI result\\n\\n"
        + "The result is bound to this exact source revision. " * 90
    )
    run_id = None
    reservation_id = "00000000-0000-4000-8000-000000000091"
    reservation = {
        "reservation_id": reservation_id,
        "run_id": None,
        "agent_id": "implementer",
        "provider_name": "openai",
        "model_name": "gpt-test-1",
        "requested_input_tokens": 2_000,
        "requested_output_tokens": 500,
        "status": "reserved",
        "credential_issued": False,
        "provider_attempt_started": False,
    }

    class FakeDispatchLedger:
        def list_reservations(self, **kwargs):
            assert kwargs == {
                "provider_name": "openai",
                "run_id": run_id,
                "limit": 5,
            }
            return [reservation.copy()]

        def get_reservation(self, value):
            assert value == reservation_id
            return reservation.copy()

        def has_valid_pricing_binding(self, value):
            assert value == reservation_id
            return True

    class FakeExecutionService:
        async def execute_openai(self, value, *, authenticated_agent_id):
            assert value == reservation_id
            assert authenticated_agent_id == "implementer"
            return SimpleNamespace(
                reservation_id=value,
                provider_name="openai",
                model_name="gpt-test-1",
                response_id="resp_stage90_fake",
                output_text=output_text,
                input_tokens=250,
                output_tokens=390,
                cached_input_tokens=0,
                actual_cost_vnd_minor=75,
                budget_status="settled",
                metering_pending=False,
            )

    monkeypatch.setattr(api, "provider_dispatch_policy_ledger", FakeDispatchLedger())
    monkeypatch.setattr(api, "_build_openai_provider_execution_service", FakeExecutionService)
    writer_root = tmp_path / "openai-worker-checkout"
    writer_root.mkdir()
    writer = LocalAgentArtifactWriter(writer_root)
    transport = httpx.ASGITransport(app=api.app)

    async def scenario():
        nonlocal run_id
        async with httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1"
        ) as http_client:
            created = await create_run(http_client, context)
            run_id = created["run_id"]
            reservation["run_id"] = run_id

            # The reviewer identity cannot enumerate the implementer's reservation.
            foreign = await http_client.get(
                f"/v1/agent/provider-dispatch/reservations?run_id={run_id}",
                headers={"Authorization": f"Bearer {context['reviewer_token']}"},
            )
            runtime = AgentRuntimeClient(
                http_client,
                bearer_token=token,
                agent_id="implementer",
                adapter_registry=AgentModelAdapterRegistry(),
                max_output_tokens=1024,
                artifact_writer=writer,
            )
            outcome = await runtime.process_once()
            detail = await http_client.get(
                f"/v1/owner/agent-runs/{run_id}",
                headers=owner_headers(),
            )
        return created, foreign, outcome, detail

    created, foreign, outcome, detail = asyncio.run(scenario())
    assert foreign.status_code == 404
    assert outcome["run_id"] == run_id == created["run_id"]
    assert outcome["status"] == "awaiting_review"
    assert outcome["simulated"] is False
    assert outcome["provider_dispatch_enabled"] is True
    assert outcome["execution_enabled"] is False
    assert detail.status_code == 200

    result_messages = [
        item for item in detail.json()["messages"] if item["message_type"] == "task_result"
    ]
    assert len(result_messages) == 1
    payload = result_messages[0]["payload"]
    assert len(payload["summary"]) <= 2_000
    assert "Full result is stored" in payload["summary"]
    assert chr(10) not in payload["summary"] and chr(13) not in payload["summary"]
    assert payload["artifact_refs"] == [
        f"local-artifact:{run_id}:"
        + __import__("hashlib").sha256(output_text.encode("utf-8")).hexdigest()
    ]
    artifact_path = writer_root / ".agent-artifacts" / run_id / "result.md"
    assert artifact_path.read_text(encoding="utf-8") == output_text


def test_openai_worker_does_not_post_execution_when_feature_gate_is_off(
    monkeypatch, tmp_path
):
    context = setup_runtime(monkeypatch, tmp_path)
    token = _configure_openai_implementer(context)
    # This is the normal default: the global app remains in demo mode and paid dispatch is off.
    monkeypatch.setattr(
        api,
        "settings",
        replace(
            api.settings,
            demo_mode=True,
            openai_agent_dispatch_enabled=False,
            live_provider_billing_limits_confirmed=True,
            live_data_sharing_review_confirmed=True,
        ),
    )
    reservation_id = "00000000-0000-4000-8000-000000000092"

    class FakeDispatchLedger:
        def list_reservations(self, **kwargs):
            run = context["runs"].get_run(run_id)
            assert run["status"] == "running"
            return [{
                "reservation_id": reservation_id,
                "run_id": run_id,
                "agent_id": "implementer",
                "provider_name": "openai",
                "model_name": "gpt-test-1",
                "requested_input_tokens": 100,
                "requested_output_tokens": 100,
                "status": "reserved",
                "credential_issued": False,
                "provider_attempt_started": False,
            }]

        def has_valid_pricing_binding(self, value):
            return True

    def forbidden_builder():
        raise AssertionError("The feature-off path must not construct a keyring or service.")

    monkeypatch.setattr(api, "provider_dispatch_policy_ledger", FakeDispatchLedger())
    monkeypatch.setattr(api, "_build_openai_provider_execution_service", forbidden_builder)
    transport = httpx.ASGITransport(app=api.app)
    run_id = None

    async def scenario():
        nonlocal run_id
        async with httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1"
        ) as http_client:
            created = await create_run(http_client, context)
            run_id = created["run_id"]
            from ai_company.agent_artifact_writer import LocalAgentArtifactWriter
            repository = tmp_path / "feature-off-checkout"
            repository.mkdir()
            runtime = AgentRuntimeClient(
                http_client,
                bearer_token=token,
                agent_id="implementer",
                adapter_registry=AgentModelAdapterRegistry(),
                artifact_writer=LocalAgentArtifactWriter(repository),
                max_output_tokens=512,
            )
            with pytest.raises(
                AgentRuntimeClientError,
                match="execution gate is disabled",
            ):
                await runtime.process_once()
        return run_id

    processed_run = asyncio.run(scenario())
    assert context["runs"].get_run(processed_run)["status"] == "running"

def _configure_deepseek_implementer(context):
    registry = context["registry"]
    registry.transition_agent(
        "implementer",
        new_status="paused",
        actor=ACTOR,
        reason="Pause before pinning the reserved DeepSeek runtime profile.",
    )
    registry.configure_agent(
        "implementer",
        display_name="Implementer DeepSeek Specialist",
        role="implementer",
        provider="deepseek",
        model="deepseek-chat",
        adapter_version="deepseek-chat-v1",
        modalities=["text"],
        capabilities=["bounded_task_work"],
        declared_scopes=["task:read", "message:send", "message:receive"],
        actor=ACTOR,
        reason="Pin the reviewed reserved DeepSeek adapter version.",
    )
    registry.transition_agent(
        "implementer",
        new_status="enabled",
        actor=ACTOR,
        reason="Enable the exact reserved DeepSeek runtime profile.",
    )
    return context["token"]


def test_deepseek_worker_uses_reserved_provider_path_and_hands_result_to_reviewer(
    monkeypatch, tmp_path
):
    from types import SimpleNamespace

    from ai_company.agent_artifact_writer import LocalAgentArtifactWriter

    context = setup_runtime(monkeypatch, tmp_path)
    token = _configure_deepseek_implementer(context)
    monkeypatch.setattr(
        api,
        "settings",
        replace(
            api.settings,
            demo_mode=False,
            deepseek_agent_dispatch_enabled=True,
            groq_agent_dispatch_enabled=False,
            openai_agent_dispatch_enabled=False,
            live_provider_billing_limits_confirmed=True,
            live_data_sharing_review_confirmed=True,
        ),
    )
    output_text = (
        "# Approved DeepSeek result\\n\\n"
        + "The result is bound to this exact source revision. " * 90
    )
    reservation_id = "00000000-0000-4000-8000-000000000093"
    reservation = {
        "reservation_id": reservation_id,
        "run_id": None,
        "agent_id": "implementer",
        "provider_name": "deepseek",
        "model_name": "deepseek-chat",
        "requested_input_tokens": 2_000,
        "requested_output_tokens": 500,
        "status": "reserved",
        "pricing_binding_confirmed": True,
        "credential_issued": False,
        "provider_attempt_started": False,
    }

    class FakeDispatchLedger:
        def list_reservations(self, **kwargs):
            assert kwargs == {
                "provider_name": "deepseek",
                "run_id": run_id,
                "limit": 5,
            }
            return [reservation.copy()]

        def get_reservation(self, value):
            assert value == reservation_id
            return reservation.copy()

        def has_valid_pricing_binding(self, value):
            assert value == reservation_id
            return True

    calls = []

    class FakeExecutionService:
        async def execute_provider(self, value, *, authenticated_agent_id):
            calls.append((value, authenticated_agent_id))
            assert value == reservation_id
            assert authenticated_agent_id == "implementer"
            return SimpleNamespace(
                reservation_id=value,
                provider_name="deepseek",
                model_name="deepseek-chat",
                response_id="deepseek-response-12345678",
                output_text=output_text,
                input_tokens=240,
                output_tokens=390,
                cached_input_tokens=40,
                actual_cost_vnd_minor=85,
                budget_status="settled",
                metering_pending=False,
            )

    monkeypatch.setattr(api, "provider_dispatch_policy_ledger", FakeDispatchLedger())
    monkeypatch.setattr(api, "_build_openai_provider_execution_service", FakeExecutionService)
    writer_root = tmp_path / "deepseek-worker-checkout"
    writer_root.mkdir()
    writer = LocalAgentArtifactWriter(writer_root)
    transport = httpx.ASGITransport(app=api.app)
    run_id = None

    async def scenario():
        nonlocal run_id
        async with httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1"
        ) as http_client:
            created = await create_run(http_client, context)
            run_id = created["run_id"]
            reservation["run_id"] = run_id
            runtime = AgentRuntimeClient(
                http_client,
                bearer_token=token,
                agent_id="implementer",
                adapter_registry=AgentModelAdapterRegistry(),
                max_output_tokens=1024,
                artifact_writer=writer,
            )
            outcome = await runtime.process_once()
            detail = await http_client.get(
                f"/v1/owner/agent-runs/{run_id}",
                headers=owner_headers(),
            )
        return created, outcome, detail

    created, outcome, detail = asyncio.run(scenario())
    assert outcome["run_id"] == created["run_id"] == run_id
    assert outcome["status"] == "awaiting_review"
    assert outcome["simulated"] is False
    assert outcome["provider_dispatch_enabled"] is True
    assert outcome["execution_enabled"] is False
    assert calls == [(reservation_id, "implementer")]
    assert detail.status_code == 200

    result_messages = [
        item for item in detail.json()["messages"] if item["message_type"] == "task_result"
    ]
    assert len(result_messages) == 1
    payload = result_messages[0]["payload"]
    assert len(payload["summary"]) <= 2_000
    assert "Full result is stored" in payload["summary"]
    assert payload["artifact_refs"] == [
        f"local-artifact:{run_id}:"
        + hashlib.sha256(output_text.encode("utf-8")).hexdigest()
    ]
    artifact_path = writer_root / ".agent-artifacts" / run_id / "result.md"
    assert artifact_path.read_text(encoding="utf-8") == output_text


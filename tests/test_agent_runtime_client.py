from __future__ import annotations

import asyncio
import hashlib
import sqlite3
from dataclasses import replace

import httpx
import pytest

from ai_company import api
from ai_company.agent_credentials import AgentCredentialLedger
from ai_company.agent_message_ledger import AgentMessageLedger
from ai_company.agent_registry import AgentRegistry
from ai_company.agent_run_ledger import AgentRunLedger
from ai_company.agent_owner_review_ledger import AgentRunOwnerReviewLedger
from ai_company.owner_review_transition import OwnerReviewWorkItemTransitionLedger
from ai_company.owner_completion import OwnerAttestedWorkItemCompletionLedger
from ai_company.github_actions_provenance import VerifiedGitHubActionsRun, repository_full_name
from ai_company.agent_runtime import AgentModelAdapterRegistry, MockAgentModelAdapter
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





class _FixtureGitHubActionsVerifier:
    def verify(self, *, repository_url, workflow_run_id, expected_branch, expected_sha):
        return VerifiedGitHubActionsRun(
            repository_full_name=repository_full_name(repository_url),
            workflow_run_id=workflow_run_id,
            workflow_run_url=(
                f"https://github.com/{repository_full_name(repository_url)}"
                f"/actions/runs/{workflow_run_id}"
            ),
            workflow_id=432768155,
            workflow_name="CI",
            workflow_path=".github/workflows/ci.yml",
            event="pull_request",
            head_branch=expected_branch,
            head_sha=expected_sha,
            status="completed",
            conclusion="success",
            run_attempt=1,
            run_created_at="2026-12-02T10:00:00Z",
            run_updated_at="2026-12-02T10:05:00Z",
            job_names=("test (3.11)", "test (3.12)"),
            jobs_sha256="d" * 64,
            verification_sha256="e" * 64,
            verified_at="2026-12-02T10:06:00Z",
        )


def setup_runtime(monkeypatch, tmp_path):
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
        objective="Produce a bounded result using the local mock agent runtime.",
        acceptance_criteria=[
            "Do not contact a model provider.",
            "Bind the result to the exact registered source commit.",
        ],
        path_allowlist=[
            "docs/README.md",
            "docs/build-evidence.json",
            "docs/test-evidence.json",
            "dist/product-output.txt",
        ],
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
        objective="Exercise the local mock agent runtime end-to-end.",
        constraints=["No real model provider calls.", "No code execution."],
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
            "title": "Run local mock adapter",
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
    owner_reviews = AgentRunOwnerReviewLedger(database, runs=runs)
    review_transitions = OwnerReviewWorkItemTransitionLedger(database)
    completions = OwnerAttestedWorkItemCompletionLedger(database)
    for name, value in (
        ("portfolio_registry", portfolio),
        ("owner_goal_ledger", goals),
        ("agent_registry", registry),
        ("agent_credential_ledger", credentials),
        ("agent_message_ledger", messages),
        ("agent_run_ledger", runs),
        ("agent_run_owner_review_ledger", owner_reviews),
        ("owner_review_work_item_transition_ledger", review_transitions),
        ("owner_attested_work_item_completion_ledger", completions),
        ("github_actions_run_verifier", _FixtureGitHubActionsVerifier()),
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
        "owner_reviews": owner_reviews,
        "review_transitions": review_transitions,
        "completions": completions,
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


def make_client(http_client, token, registry):
    return AgentRuntimeClient(
        http_client,
        bearer_token=token,
        agent_id="implementer",
        adapter_registry=registry,
        review_agent_id="reviewer",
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
    # A previously linked result is discovered; the mock adapter is not called again.
    assert context["runs"].get_run(outcome["run_id"])["status"] == "awaiting_review"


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
            with pytest.raises(AgentRuntimeClientError, match="Only the local ollama_local/mock-v1 adapter"):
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
                match="Only the local ollama_local/mock-v1 adapter",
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
    assert reviewed["findings_count"] == 2
    assert reviewed["candidate_quote_count"] == 0
    assert reviewed["unresolved_criterion_count"] == 2
    assert reviewed["semantic_review_performed"] is False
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


def test_reviewer_reads_only_declared_allowlisted_artifact_and_still_blocks_approval(
    monkeypatch, tmp_path
):
    from ai_company.agent_review_client import AgentReviewClient
    from ai_company.artifact_evidence import ReadOnlyArtifactEvidenceReader

    context = setup_runtime(monkeypatch, tmp_path)
    workspace = tmp_path / "artifact-workspace"
    artifact_path = workspace / "docs" / "README.md"
    artifact_path.parent.mkdir(parents=True)
    artifact_content = (
        "# Implementation evidence\n"
        "Do not contact a model provider.\n"
        "Bind the result to the exact registered source commit.\n"
    )
    artifact_path.write_text(artifact_content, encoding="utf-8")
    reader = ReadOnlyArtifactEvidenceReader(str(workspace))
    monkeypatch.setattr(api, "artifact_evidence_reader", reader)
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
            task_result = await http_client.post(
                "/v1/agent/messages",
                headers={"Authorization": f"Bearer {context['token']}"},
                json={
                    "recipient_agent_id": "reviewer",
                    "message_type": "task_result",
                    "correlation_id": created["correlation_id"],
                    "payload": {
                        "summary": "A task result with one declared artifact reference.",
                        "artifact_refs": ["docs/README.md"],
                    },
                    "idempotency_key": f"artifact-result-{created['run_id']}",
                },
            )
            requested = await http_client.post(
                f"/v1/agent/runs/{created['run_id']}/request-review",
                headers={"Authorization": f"Bearer {context['token']}"},
            )
            reviewer = AgentReviewClient(
                http_client,
                bearer_token=context["reviewer_token"],
            )
            reviewed = await reviewer.process_once()
            owner_detail = await http_client.get(
                f"/v1/owner/agent-runs/{created['run_id']}",
                headers=owner_headers(),
            )
        return created, started, task_result, requested, reviewed, owner_detail

    created, started, task_result, requested, reviewed, owner_detail = asyncio.run(scenario())

    assert started.status_code == 200
    assert task_result.status_code == 201
    assert task_result.json()["linked_run_id"] == created["run_id"]
    assert requested.status_code == 200
    assert reviewed["run_id"] == created["run_id"]
    assert reviewed["artifact_reference_count"] == 1
    assert reviewed["verified_artifact_count"] == 1
    assert reviewed["artifact_bytes_read"] == len(artifact_content.encode("utf-8"))
    assert reviewed["candidate_quote_count"] == 2
    assert reviewed["unresolved_criterion_count"] == 2
    assert reviewed["semantic_review_performed"] is False
    assert reviewed["verdict"] == "blocked"
    assert reviewed["approval_enabled"] is False
    assert owner_detail.status_code == 200
    assert owner_detail.json()["run"]["status"] == "awaiting_review"
    review_messages = [
        item for item in owner_detail.json()["messages"]
        if item["message_type"] == "review_result"
    ]
    assert len(review_messages) == 1
    assert review_messages[0]["payload"]["verdict"] == "blocked"
    assert len(review_messages[0]["payload"]["findings"]) == 2
    assert all(
        "semantic review has not been performed" in finding
        for finding in review_messages[0]["payload"]["findings"]
    )
    assert any(
        "quote='not contact a model provider'" in finding
        for finding in review_messages[0]["payload"]["findings"]
    )
    assert all("sha256=" in finding and "quote_sha256=" in finding
               for finding in review_messages[0]["payload"]["findings"])


def test_reviewer_artifact_endpoint_denies_non_reviewer_or_undeclared_paths(
    monkeypatch, tmp_path
):
    from ai_company.artifact_evidence import ReadOnlyArtifactEvidenceReader

    context = setup_runtime(monkeypatch, tmp_path)
    workspace = tmp_path / "artifact-workspace-deny"
    workspace.mkdir()
    (workspace / "docs").mkdir()
    (workspace / "docs" / "README.md").write_text("safe evidence", encoding="utf-8")
    monkeypatch.setattr(
        api,
        "artifact_evidence_reader",
        ReadOnlyArtifactEvidenceReader(str(workspace)),
    )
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
            result = await http_client.post(
                "/v1/agent/messages",
                headers={"Authorization": f"Bearer {context['token']}"},
                json={
                    "recipient_agent_id": "reviewer",
                    "message_type": "task_result",
                    "correlation_id": created["correlation_id"],
                    "payload": {
                        "summary": "One declared artifact path.",
                        "artifact_refs": ["docs/README.md"],
                    },
                    "idempotency_key": f"artifact-deny-{created['run_id']}",
                },
            )
            requested = await http_client.post(
                f"/v1/agent/runs/{created['run_id']}/request-review",
                headers={"Authorization": f"Bearer {context['token']}"},
            )
            forbidden = await http_client.post(
                f"/v1/agent/reviews/{created['run_id']}/artifacts",
                headers={"Authorization": f"Bearer {context['token']}"},
                json={"artifact_refs": ["docs/README.md"]},
            )
            not_declared = await http_client.post(
                f"/v1/agent/reviews/{created['run_id']}/artifacts",
                headers={"Authorization": f"Bearer {context['reviewer_token']}"},
                json={"artifact_refs": ["docs/SECRET.md"]},
            )
        return started, result, requested, forbidden, not_declared

    started, result, requested, forbidden, not_declared = asyncio.run(scenario())
    assert started.status_code == 200
    assert result.status_code == 201
    assert requested.status_code == 200
    assert forbidden.status_code == 403
    assert not_declared.status_code == 403


def test_reviewer_artifact_endpoint_blocks_sensitive_file_content(
    monkeypatch, tmp_path
):
    from ai_company.artifact_evidence import ReadOnlyArtifactEvidenceReader

    context = setup_runtime(monkeypatch, tmp_path)
    workspace = tmp_path / "artifact-sensitive-workspace"
    artifact_path = workspace / "docs" / "README.md"
    artifact_path.parent.mkdir(parents=True)
    artifact_path.write_text(
        "OPENAI_API_KEY=sk-ABCDEFGHIJKLMNOPQRSTUVWX\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        api,
        "artifact_evidence_reader",
        ReadOnlyArtifactEvidenceReader(str(workspace)),
    )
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
            result = await http_client.post(
                "/v1/agent/messages",
                headers={"Authorization": f"Bearer {context['token']}"},
                json={
                    "recipient_agent_id": "reviewer",
                    "message_type": "task_result",
                    "correlation_id": created["correlation_id"],
                    "payload": {
                        "summary": "Result with a sensitive artifact.",
                        "artifact_refs": ["docs/README.md"],
                    },
                    "idempotency_key": f"artifact-sensitive-{created['run_id']}",
                },
            )
            requested = await http_client.post(
                f"/v1/agent/runs/{created['run_id']}/request-review",
                headers={"Authorization": f"Bearer {context['token']}"},
            )
            forbidden = await http_client.post(
                f"/v1/agent/reviews/{created['run_id']}/artifacts",
                headers={"Authorization": f"Bearer {context['reviewer_token']}"},
                json={"artifact_refs": ["docs/README.md"]},
            )
            owner_detail = await http_client.get(
                f"/v1/owner/agent-runs/{created['run_id']}",
                headers=owner_headers(),
            )
        return created, started, result, requested, forbidden, owner_detail

    created, started, result, requested, forbidden, owner_detail = asyncio.run(scenario())

    assert started.status_code == 200
    assert result.status_code == 201
    assert requested.status_code == 200
    assert forbidden.status_code == 403
    assert "finding_categories" in forbidden.json()["detail"]
    assert owner_detail.status_code == 200
    assert owner_detail.json()["run"]["status"] == "awaiting_review"
    assert not any(
        item["message_type"] == "review_result"
        for item in owner_detail.json()["messages"]
    )



def test_owner_adjudication_is_append_only_evidence_bound_and_does_not_complete_run(
    monkeypatch, tmp_path
):
    from ai_company.agent_review_client import AgentReviewClient
    from ai_company.artifact_evidence import ReadOnlyArtifactEvidenceReader

    context = setup_runtime(monkeypatch, tmp_path)
    workspace = tmp_path / "owner-review-workspace"
    artifact_path = workspace / "docs" / "README.md"
    artifact_path.parent.mkdir(parents=True)
    artifact_content = (
        "# Implementation evidence\n"
        "Do not contact a model provider.\n"
        "Bind the result to the exact registered source commit.\n"
    )
    artifact_path.write_text(artifact_content, encoding="utf-8")
    monkeypatch.setattr(
        api,
        "artifact_evidence_reader",
        ReadOnlyArtifactEvidenceReader(str(workspace)),
    )
    artifact_sha = hashlib.sha256(artifact_content.encode("utf-8")).hexdigest()
    quote_one = "not contact a model provider"
    quote_two = "Bind the result to the exact registered source"
    evidence_one = {
        "artifact_ref": "docs/README.md",
        "artifact_sha256": artifact_sha,
        "excerpt_sha256": hashlib.sha256(quote_one.encode("utf-8")).hexdigest(),
    }
    evidence_two = {
        "artifact_ref": "docs/README.md",
        "artifact_sha256": artifact_sha,
        "excerpt_sha256": hashlib.sha256(quote_two.encode("utf-8")).hexdigest(),
    }
    transport = httpx.ASGITransport(app=api.app)

    async def scenario():
        async with httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1"
        ) as http_client:
            created = await create_run(http_client, context)
            context["portfolio"].transition_work_item(
                context["work"]["work_item_id"],
                new_status="planning",
                actor=ACTOR,
                reason="Move the reviewed implementation into the owner-review workflow.",
            )
            context["portfolio"].transition_work_item(
                context["work"]["work_item_id"],
                new_status="proposal_ready",
                actor=ACTOR,
                reason="Record the implementation proposal before owner review.",
            )
            context["portfolio"].transition_work_item(
                context["work"]["work_item_id"],
                new_status="owner_review",
                actor=ACTOR,
                reason="Place the source-bound implementation in owner review.",
            )
            bypass_attempt = await http_client.post(
                f"/v1/owner/portfolio/work-items/{context['work']['work_item_id']}/transition",
                headers=owner_headers(),
                json={
                    "new_status": "accepted",
                    "reason": "Attempt to bypass the exact owner review record.",
                },
            )
            started = await http_client.post(
                f"/v1/agent/runs/{created['run_id']}/start",
                headers={"Authorization": f"Bearer {context['token']}"},
            )
            task_result = await http_client.post(
                "/v1/agent/messages",
                headers={"Authorization": f"Bearer {context['token']}"},
                json={
                    "recipient_agent_id": "reviewer",
                    "message_type": "task_result",
                    "correlation_id": created["correlation_id"],
                    "payload": {
                        "summary": "Completed the local implementation task.",
                        "artifact_refs": ["docs/README.md"],
                    },
                    "idempotency_key": f"owner-review-result-{created['run_id']}",
                },
            )
            requested = await http_client.post(
                f"/v1/agent/runs/{created['run_id']}/request-review",
                headers={"Authorization": f"Bearer {context['token']}"},
            )
            reviewer = AgentReviewClient(
                http_client,
                bearer_token=context["reviewer_token"],
            )
            reviewed = await reviewer.process_once()
            detail = await http_client.get(
                f"/v1/owner/agent-runs/{created['run_id']}",
                headers=owner_headers(),
            )
            review_messages = [
                item for item in detail.json()["messages"]
                if item["message_type"] == "review_result"
            ]
            assert len(review_messages) == 1
            review_message = review_messages[0]
            payload = {
                "task_contract_sha256": created["task_contract_sha256"],
                "review_message_id": review_message["message_id"],
                "verdict": "supports_all_criteria",
                "criterion_decisions": [
                    {
                        "criterion_index": 1,
                        "assessment": "supports",
                        "evidence_refs": [evidence_one],
                        "rationale": "The excerpt explicitly prohibits contact with providers.",
                    },
                    {
                        "criterion_index": 2,
                        "assessment": "supports",
                        "evidence_refs": [evidence_two],
                        "rationale": "The excerpt identifies the exact registered source commit.",
                    },
                ],
                "rationale": (
                    "I inspected the source-linked excerpts against the immutable task contract."
                ),
                "idempotency_key": f"owner-review-{created['run_id']}-v1",
            }
            recorded = await http_client.post(
                f"/v1/owner/agent-runs/{created['run_id']}/reviews",
                headers=owner_headers(),
                json=payload,
            )
            replayed = await http_client.post(
                f"/v1/owner/agent-runs/{created['run_id']}/reviews",
                headers=owner_headers(),
                json=payload,
            )
            conflicting_idempotency = {
                **payload,
                "rationale": "A different human rationale for the same idempotency key.",
            }
            conflict = await http_client.post(
                f"/v1/owner/agent-runs/{created['run_id']}/reviews",
                headers=owner_headers(),
                json=conflicting_idempotency,
            )
            history = await http_client.get(
                f"/v1/owner/agent-runs/{created['run_id']}/reviews",
                headers=owner_headers(),
            )
            apply_payload = {
                "owner_review_id": recorded.json()["review"]["review_id"],
                "reason": "Apply the exact latest human decision to the linked work item.",
                "idempotency_key": f"apply-owner-review-{created['run_id']}-v1",
            }
            applied = await http_client.post(
                f"/v1/owner/agent-runs/{created['run_id']}/apply-review",
                headers=owner_headers(),
                json=apply_payload,
            )
            replayed_apply = await http_client.post(
                f"/v1/owner/agent-runs/{created['run_id']}/apply-review",
                headers=owner_headers(),
                json=apply_payload,
            )
            conflicting_apply = await http_client.post(
                f"/v1/owner/agent-runs/{created['run_id']}/apply-review",
                headers=owner_headers(),
                json={
                    **apply_payload,
                    "reason": "Use the same key with a different transition rationale.",
                },
            )
            transition_history = await http_client.get(
                f"/v1/owner/agent-runs/{created['run_id']}/review-transitions",
                headers=owner_headers(),
            )
            done_bypass = await http_client.post(
                f"/v1/owner/portfolio/work-items/{context['work']['work_item_id']}/transition",
                headers=owner_headers(),
                json={
                    "new_status": "done",
                    "reason": "Attempt to mark work complete without a completion gate.",
                },
            )
            final_work_item = await http_client.get(
                f"/v1/owner/portfolio/work-items",
                headers=owner_headers(),
            )
            unauthorized = await http_client.get(
                f"/v1/owner/agent-runs/{created['run_id']}/reviews"
            )

            wrong_evidence = {
                **payload,
                "idempotency_key": f"owner-review-bad-evidence-{created['run_id']}",
                "criterion_decisions": [
                    {
                        **payload["criterion_decisions"][0],
                        "evidence_refs": [{**evidence_one, "excerpt_sha256": "0" * 64}],
                    },
                    payload["criterion_decisions"][1],
                ],
            }
            wrong_evidence_response = await http_client.post(
                f"/v1/owner/agent-runs/{created['run_id']}/reviews",
                headers=owner_headers(),
                json=wrong_evidence,
            )
            wrong_contract = {
                **payload,
                "task_contract_sha256": "0" * 64,
                "idempotency_key": f"owner-review-wrong-contract-{created['run_id']}",
            }
            wrong_contract_response = await http_client.post(
                f"/v1/owner/agent-runs/{created['run_id']}/reviews",
                headers=owner_headers(),
                json=wrong_contract,
            )
            final_detail = await http_client.get(
                f"/v1/owner/agent-runs/{created['run_id']}",
                headers=owner_headers(),
            )
        return (
            created, started, task_result, requested, reviewed, detail,
            recorded, replayed, conflict, history, applied, replayed_apply,
            conflicting_apply, transition_history, bypass_attempt, done_bypass,
            final_work_item, unauthorized, wrong_evidence_response,
            wrong_contract_response, final_detail,
        )

    (
        created, started, task_result, requested, reviewed, detail,
        recorded, replayed, conflict, history, applied, replayed_apply,
        conflicting_apply, transition_history, bypass_attempt, done_bypass,
        final_work_item, unauthorized, wrong_evidence_response,
        wrong_contract_response, final_detail,
    ) = asyncio.run(scenario())

    assert started.status_code == 200
    assert task_result.status_code == 201
    assert requested.status_code == 200
    assert reviewed["verdict"] == "blocked"
    assert detail.status_code == 200
    assert detail.json()["run"]["status"] == "awaiting_review"
    assert recorded.status_code == 201, recorded.text
    assert recorded.json()["created"] is True
    owner_record = recorded.json()["review"]
    assert owner_record["reviewer_id"] == ACTOR
    assert owner_record["verdict"] == "supports_all_criteria"
    assert len(owner_record["criterion_decisions"]) == 2
    assert owner_record["criterion_decisions"][0]["evidence_refs"] == [evidence_one]
    assert owner_record["criterion_decisions"][1]["evidence_refs"] == [evidence_two]
    assert recorded.json()["run_status_changed"] is False
    assert recorded.json()["approval_enabled"] is False
    assert replayed.status_code == 200
    assert replayed.json()["created"] is False
    assert replayed.json()["review"]["review_id"] == owner_record["review_id"]
    assert conflict.status_code == 409
    assert history.status_code == 200
    assert history.json()["count"] == 1
    assert unauthorized.status_code == 401
    assert wrong_evidence_response.status_code == 422
    assert wrong_contract_response.status_code == 422
    assert bypass_attempt.status_code == 409
    assert applied.status_code == 201, applied.text
    assert applied.json()["created"] is True
    assert applied.json()["transition"]["to_status"] == "accepted"
    assert applied.json()["work_item_status"] == "accepted"
    assert applied.json()["agent_run_status"] == "awaiting_review"
    assert applied.json()["agent_run_status_changed"] is False
    assert applied.json()["release_enabled"] is False
    assert applied.json()["publication_enabled"] is False
    assert replayed_apply.status_code == 200
    assert replayed_apply.json()["created"] is False
    assert replayed_apply.json()["transition"]["transition_id"] == applied.json()["transition"]["transition_id"]
    assert conflicting_apply.status_code == 409
    assert transition_history.status_code == 200
    assert transition_history.json()["count"] == 1
    assert done_bypass.status_code == 409
    assert any(
        item["work_item_id"] == context["work"]["work_item_id"]
        and item["status"] == "accepted"
        for item in final_work_item.json()["work_items"]
    )
    assert final_detail.json()["run"]["status"] == "awaiting_review"

    connection = sqlite3.connect(context["runs"].database_path)
    try:
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "UPDATE agent_run_owner_reviews SET rationale=? WHERE review_id=?",
                ("Attempt to rewrite the owner decision history.", owner_record["review_id"]),
            )
        connection.rollback()
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "DELETE FROM agent_run_owner_reviews WHERE review_id=?",
                (owner_record["review_id"],),
            )
        connection.rollback()
    finally:
        connection.close()



def test_owner_cannot_accept_simulated_mock_task_result(monkeypatch, tmp_path):
    from ai_company.agent_review_client import AgentReviewClient

    context = setup_runtime(monkeypatch, tmp_path)
    transport = httpx.ASGITransport(app=api.app)

    async def scenario():
        async with httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1"
        ) as http_client:
            created = await create_run(http_client, context)
            context["portfolio"].transition_work_item(
                context["work"]["work_item_id"],
                new_status="planning",
                actor=ACTOR,
                reason="Move the simulated task through the proposal workflow.",
            )
            context["portfolio"].transition_work_item(
                context["work"]["work_item_id"],
                new_status="proposal_ready",
                actor=ACTOR,
                reason="Record the simulated task proposal before review.",
            )
            context["portfolio"].transition_work_item(
                context["work"]["work_item_id"],
                new_status="owner_review",
                actor=ACTOR,
                reason="Place the simulated task in owner review.",
            )
            started = await http_client.post(
                f"/v1/agent/runs/{created['run_id']}/start",
                headers={"Authorization": f"Bearer {context['token']}"},
            )
            task_result = await http_client.post(
                "/v1/agent/messages",
                headers={"Authorization": f"Bearer {context['token']}"},
                json={
                    "recipient_agent_id": "reviewer",
                    "message_type": "task_result",
                    "correlation_id": created["correlation_id"],
                    "payload": {
                        "summary": "SIMULATED: the mock adapter generated a draft only.",
                        "artifact_refs": [],
                    },
                    "idempotency_key": f"simulated-owner-review-{created['run_id']}",
                },
            )
            requested = await http_client.post(
                f"/v1/agent/runs/{created['run_id']}/request-review",
                headers={"Authorization": f"Bearer {context['token']}"},
            )
            reviewer = AgentReviewClient(
                http_client,
                bearer_token=context["reviewer_token"],
            )
            reviewed = await reviewer.process_once()
            detail = await http_client.get(
                f"/v1/owner/agent-runs/{created['run_id']}",
                headers=owner_headers(),
            )
            review_message = next(
                item for item in detail.json()["messages"]
                if item["message_type"] == "review_result"
            )
            assert all(
                finding.startswith(
                    f"SIMULATED result; contract_sha256={created['task_contract_sha256']};"
                )
                for finding in review_message["payload"]["findings"]
            )
            common = {
                "task_contract_sha256": created["task_contract_sha256"],
                "review_message_id": review_message["message_id"],
                "criterion_decisions": [
                    {
                        "criterion_index": index,
                        "assessment": "insufficient_evidence",
                        "evidence_refs": [],
                        "rationale": "The mock result is not execution evidence.",
                    }
                    for index in (1, 2)
                ],
                "rationale": "The run is explicitly simulated and has no execution evidence.",
                "idempotency_key": f"owner-simulated-review-{created['run_id']}",
            }
            insufficient = await http_client.post(
                f"/v1/owner/agent-runs/{created['run_id']}/reviews",
                headers=owner_headers(),
                json={**common, "verdict": "insufficient_evidence"},
            )
            attempted_acceptance = await http_client.post(
                f"/v1/owner/agent-runs/{created['run_id']}/reviews",
                headers=owner_headers(),
                json={
                    **common,
                    "verdict": "supports_all_criteria",
                    "idempotency_key": f"owner-simulated-accept-{created['run_id']}",
                    "criterion_decisions": [
                        {
                            "criterion_index": index,
                            "assessment": "supports",
                            "evidence_refs": [],
                            "rationale": "The mock output appears to satisfy this criterion.",
                        }
                        for index in (1, 2)
                    ],
                },
            )
            history = await http_client.get(
                f"/v1/owner/agent-runs/{created['run_id']}/reviews",
                headers=owner_headers(),
            )
            applied_insufficient = await http_client.post(
                f"/v1/owner/agent-runs/{created['run_id']}/apply-review",
                headers=owner_headers(),
                json={
                    "owner_review_id": insufficient.json()["review"]["review_id"],
                    "reason": "Apply the insufficient-evidence decision to the linked work item.",
                    "idempotency_key": f"apply-simulated-insufficient-{created['run_id']}",
                },
            )
            transitions = await http_client.get(
                f"/v1/owner/agent-runs/{created['run_id']}/review-transitions",
                headers=owner_headers(),
            )
            work_items = await http_client.get(
                "/v1/owner/portfolio/work-items",
                headers=owner_headers(),
            )
            final_detail = await http_client.get(
                f"/v1/owner/agent-runs/{created['run_id']}",
                headers=owner_headers(),
            )
        return (
            created, started, task_result, requested, reviewed, insufficient,
            attempted_acceptance, history, applied_insufficient, transitions,
            work_items, final_detail,
        )

    (
        created, started, task_result, requested, reviewed, insufficient,
        attempted_acceptance, history, applied_insufficient, transitions,
        work_items, final_detail,
    ) = asyncio.run(scenario())

    assert started.status_code == 200
    assert task_result.status_code == 201
    assert requested.status_code == 200
    assert reviewed["verdict"] == "blocked"
    assert insufficient.status_code == 201, insufficient.text
    assert insufficient.json()["review"]["verdict"] == "insufficient_evidence"
    assert attempted_acceptance.status_code == 422
    assert history.status_code == 200
    assert history.json()["count"] == 1
    assert applied_insufficient.status_code == 201, applied_insufficient.text
    assert applied_insufficient.json()["transition"]["to_status"] == "blocked"
    assert applied_insufficient.json()["work_item_status"] == "blocked"
    assert transitions.status_code == 200
    assert transitions.json()["count"] == 1
    assert any(
        item["work_item_id"] == context["work"]["work_item_id"]
        and item["status"] == "blocked"
        for item in work_items.json()["work_items"]
    )
    assert final_detail.json()["run"]["status"] == "awaiting_review"


def test_owner_attested_completion_requires_exact_source_bound_build_and_test_evidence(
    monkeypatch, tmp_path
):
    import json

    from ai_company.agent_review_client import AgentReviewClient
    from ai_company.artifact_evidence import ReadOnlyArtifactEvidenceReader

    context = setup_runtime(monkeypatch, tmp_path)
    workspace = tmp_path / "completion-evidence-workspace"
    readme_path = workspace / "docs" / "README.md"
    build_path = workspace / "docs" / "build-evidence.json"
    test_path = workspace / "docs" / "test-evidence.json"
    output_path = workspace / "dist" / "product-output.txt"
    for path in (readme_path, build_path, test_path, output_path):
        path.parent.mkdir(parents=True, exist_ok=True)

    artifact_content = (
        "# Implementation evidence\n"
        "Do not contact a model provider.\n"
        "Bind the result to the exact registered source commit.\n"
    )
    output_content = f"Built text deliverable for source commit {SOURCE_SHA}.\n"
    readme_path.write_text(artifact_content, encoding="utf-8")
    output_path.write_text(output_content, encoding="utf-8")
    output_sha = hashlib.sha256(output_content.encode("utf-8")).hexdigest()

    build_document = {
        "schema": "ai-business-ecosystem.build-evidence.v1",
        "source_sha": SOURCE_SHA,
        "status": "passed",
        "command": "python -m build",
        "output_ref": "dist/product-output.txt",
        "output_sha256": output_sha,
    }
    test_document = {
        "schema": "ai-business-ecosystem.test-evidence.v1",
        "source_sha": SOURCE_SHA,
        "status": "passed",
        "command": "python -m pytest -q",
        "passed_tests": 42,
        "failed_tests": 0,
        "skipped_tests": 0,
    }
    build_content = json.dumps(build_document, sort_keys=True, separators=(",", ":"))
    test_content = json.dumps(test_document, sort_keys=True, separators=(",", ":"))
    build_path.write_text(build_content, encoding="utf-8")
    test_path.write_text(test_content, encoding="utf-8")
    build_sha = hashlib.sha256(build_content.encode("utf-8")).hexdigest()
    test_sha = hashlib.sha256(test_content.encode("utf-8")).hexdigest()

    monkeypatch.setattr(
        api,
        "artifact_evidence_reader",
        ReadOnlyArtifactEvidenceReader(str(workspace)),
    )
    transport = httpx.ASGITransport(app=api.app)

    async def scenario():
        async with httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1"
        ) as http_client:
            created = await create_run(http_client, context)
            for status, reason in (
                ("planning", "Move the work item into the implementation plan."),
                ("proposal_ready", "Record the proposed work before owner review."),
                ("owner_review", "Place the source-bound output into owner review."),
            ):
                context["portfolio"].transition_work_item(
                    context["work"]["work_item_id"],
                    new_status=status,
                    actor=ACTOR,
                    reason=reason,
                )

            started = await http_client.post(
                f"/v1/agent/runs/{created['run_id']}/start",
                headers={"Authorization": f"Bearer {context['token']}"},
            )
            task_result = await http_client.post(
                "/v1/agent/messages",
                headers={"Authorization": f"Bearer {context['token']}"},
                json={
                    "recipient_agent_id": "reviewer",
                    "message_type": "task_result",
                    "correlation_id": created["correlation_id"],
                    "payload": {
                        "summary": "Completed the local implementation task.",
                        "artifact_refs": ["docs/README.md"],
                    },
                    "idempotency_key": f"completion-task-result-{created['run_id']}",
                },
            )
            requested = await http_client.post(
                f"/v1/agent/runs/{created['run_id']}/request-review",
                headers={"Authorization": f"Bearer {context['token']}"},
            )
            reviewer = AgentReviewClient(
                http_client,
                bearer_token=context["reviewer_token"],
            )
            reviewed = await reviewer.process_once()
            detail = await http_client.get(
                f"/v1/owner/agent-runs/{created['run_id']}",
                headers=owner_headers(),
            )
            review_message = next(
                item for item in detail.json()["messages"]
                if item["message_type"] == "review_result"
            )
            readme_sha = hashlib.sha256(artifact_content.encode("utf-8")).hexdigest()
            excerpts = (
                "not contact a model provider",
                "Bind the result to the exact registered source",
            )
            criterion_decisions = [
                {
                    "criterion_index": index,
                    "assessment": "supports",
                    "evidence_refs": [{
                        "artifact_ref": "docs/README.md",
                        "artifact_sha256": readme_sha,
                        "excerpt_sha256": hashlib.sha256(excerpt.encode("utf-8")).hexdigest(),
                    }],
                    "rationale": "The exact source excerpt supports this criterion.",
                }
                for index, excerpt in enumerate(excerpts, start=1)
            ]
            owner_review = await http_client.post(
                f"/v1/owner/agent-runs/{created['run_id']}/reviews",
                headers=owner_headers(),
                json={
                    "task_contract_sha256": created["task_contract_sha256"],
                    "review_message_id": review_message["message_id"],
                    "verdict": "supports_all_criteria",
                    "criterion_decisions": criterion_decisions,
                    "rationale": "I inspected the source-bound findings and accept every criterion.",
                    "idempotency_key": f"completion-owner-review-{created['run_id']}",
                },
            )
            applied = await http_client.post(
                f"/v1/owner/agent-runs/{created['run_id']}/apply-review",
                headers=owner_headers(),
                json={
                    "owner_review_id": owner_review.json()["review"]["review_id"],
                    "reason": "Apply the exact accepted review to the linked work item.",
                    "idempotency_key": f"completion-apply-review-{created['run_id']}",
                },
            )

            # A test report that names a different commit is rejected, even if its own
            # byte digest is correct.
            mismatched_document = {**test_document, "source_sha": "c" * 40}
            mismatched_content = json.dumps(
                mismatched_document, sort_keys=True, separators=(",", ":")
            )
            test_path.write_text(mismatched_content, encoding="utf-8")
            mismatched = await http_client.post(
                f"/v1/owner/agent-runs/{created['run_id']}/complete-work-item",
                headers=owner_headers(),
                json={
                    "workflow_run_id": 123456789,
                    "owner_review_id": owner_review.json()["review"]["review_id"],
                    "build_evidence_ref": "docs/build-evidence.json",
                    "build_evidence_sha256": build_sha,
                    "test_evidence_ref": "docs/test-evidence.json",
                    "test_evidence_sha256": hashlib.sha256(mismatched_content.encode("utf-8")).hexdigest(),
                    "reason": "Reject the report because it names another source revision.",
                    "idempotency_key": f"completion-mismatched-source-{created['run_id']}",
                },
            )
            test_path.write_text(test_content, encoding="utf-8")

            generic_done = await http_client.post(
                f"/v1/owner/portfolio/work-items/{context['work']['work_item_id']}/transition",
                headers=owner_headers(),
                json={
                    "new_status": "done",
                    "reason": "Attempt to skip the source-bound completion gate.",
                },
            )
            connection = sqlite3.connect(context["runs"].database_path)
            try:
                with pytest.raises(sqlite3.IntegrityError):
                    connection.execute(
                        "UPDATE portfolio_work_items SET status='done' WHERE work_item_id=?",
                        (context["work"]["work_item_id"],),
                    )
                connection.rollback()
            finally:
                connection.close()
            valid_payload = {
                "workflow_run_id": 123456789,
                "owner_review_id": owner_review.json()["review"]["review_id"],
                "build_evidence_ref": "docs/build-evidence.json",
                "build_evidence_sha256": build_sha,
                "test_evidence_ref": "docs/test-evidence.json",
                "test_evidence_sha256": test_sha,
                "reason": "I inspected the build and test reports for the exact pinned source.",
                "idempotency_key": f"completion-valid-{created['run_id']}",
            }
            completed = await http_client.post(
                f"/v1/owner/agent-runs/{created['run_id']}/complete-work-item",
                headers=owner_headers(),
                json=valid_payload,
            )
            replayed = await http_client.post(
                f"/v1/owner/agent-runs/{created['run_id']}/complete-work-item",
                headers=owner_headers(),
                json=valid_payload,
            )
            conflict = await http_client.post(
                f"/v1/owner/agent-runs/{created['run_id']}/complete-work-item",
                headers=owner_headers(),
                json={
                    **valid_payload,
                    "reason": "Use the same key with a changed owner attestation rationale.",
                },
            )
            receipts = await http_client.get(
                f"/v1/owner/agent-runs/{created['run_id']}/completion-receipts",
                headers=owner_headers(),
            )
            final_detail = await http_client.get(
                f"/v1/owner/agent-runs/{created['run_id']}",
                headers=owner_headers(),
            )
        return (
            created, started, task_result, requested, reviewed, owner_review, applied,
            mismatched, generic_done, completed, replayed, conflict, receipts, final_detail,
        )

    (
        created, started, task_result, requested, reviewed, owner_review, applied,
        mismatched, generic_done, completed, replayed, conflict, receipts, final_detail,
    ) = asyncio.run(scenario())

    assert started.status_code == 200
    assert task_result.status_code == 201
    assert requested.status_code == 200
    assert reviewed["verdict"] == "blocked"
    assert owner_review.status_code == 201, owner_review.text
    assert applied.status_code == 201, applied.text
    assert applied.json()["work_item_status"] == "accepted"
    assert mismatched.status_code == 422
    assert generic_done.status_code == 409
    assert completed.status_code == 201, completed.text
    assert completed.json()["created"] is True
    assert completed.json()["work_item_status"] == "done"
    assert completed.json()["completion_semantics"] == "github_actions_api_verified"
    assert completed.json()["github_actions_run_verified"] is True
    assert completed.json()["cryptographic_build_artifact_attestation_verified"] is False
    assert completed.json()["release_enabled"] is False
    assert completed.json()["publication_enabled"] is False
    assert completed.json()["financial_actions_enabled"] is False
    receipt = completed.json()["completion"]
    assert receipt["source_sha"] == SOURCE_SHA
    assert receipt["workflow_run_id"] == 123456789
    assert receipt["workflow_head_sha"] == SOURCE_SHA
    assert receipt["workflow_path"] == ".github/workflows/ci.yml"
    assert receipt["workflow_job_names"] == ["test (3.11)", "test (3.12)"]
    assert receipt["workflow_verification_sha256"] == "e" * 64
    assert receipt["build_output_ref"] == "dist/product-output.txt"
    assert receipt["build_output_sha256"] == output_sha
    assert receipt["passed_tests"] == 42
    assert receipt["failed_tests"] == 0
    assert replayed.status_code == 200
    assert replayed.json()["created"] is False
    assert replayed.json()["completion"]["completion_id"] == receipt["completion_id"]
    assert conflict.status_code == 409
    assert receipts.status_code == 200
    assert receipts.json()["count"] == 1
    assert receipts.json()["completions"][0]["completion_id"] == receipt["completion_id"]
    assert receipts.json()["github_actions_run_verified"] is True
    assert final_detail.json()["run"]["status"] == "awaiting_review"

    connection = sqlite3.connect(context["runs"].database_path)
    try:
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "UPDATE owner_attested_work_item_completions SET reason=? WHERE completion_id=?",
                ("Attempt to rewrite the completion record.", receipt["completion_id"]),
            )
        connection.rollback()
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "DELETE FROM owner_attested_work_item_completions WHERE completion_id=?",
                (receipt["completion_id"],),
            )
        connection.rollback()
    finally:
        connection.close()


def test_stage73_completion_receipts_migrate_without_being_rewritten(
    monkeypatch, tmp_path
):
    context = setup_runtime(monkeypatch, tmp_path)
    database = context["runs"].database_path
    legacy_completion_id = "legacy-stage73-completion"
    legacy_reason = "The prior owner-attested receipt must remain unchanged."

    connection = sqlite3.connect(database)
    try:
        connection.executescript(
            """
            DROP TRIGGER IF EXISTS owner_attested_completions_no_update;
            DROP TRIGGER IF EXISTS owner_attested_completions_no_delete;
            DROP TRIGGER IF EXISTS portfolio_done_requires_completion_receipt;
            DROP TABLE owner_attested_work_item_completions;

            CREATE TABLE owner_attested_work_item_completions (
                completion_id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL UNIQUE REFERENCES agent_runs(run_id) ON DELETE RESTRICT,
                work_item_id TEXT NOT NULL UNIQUE REFERENCES portfolio_work_items(work_item_id)
                    ON DELETE RESTRICT,
                owner_review_id TEXT NOT NULL UNIQUE
                    REFERENCES agent_run_owner_reviews(review_id) ON DELETE RESTRICT,
                owner_review_transition_id TEXT NOT NULL UNIQUE
                    REFERENCES owner_review_work_item_transitions(transition_id)
                    ON DELETE RESTRICT,
                source_branch TEXT NOT NULL,
                source_sha TEXT NOT NULL CHECK (length(source_sha) = 40),
                task_contract_sha256 TEXT NOT NULL CHECK (length(task_contract_sha256) = 64),
                build_evidence_ref TEXT NOT NULL,
                build_evidence_sha256 TEXT NOT NULL CHECK (length(build_evidence_sha256) = 64),
                build_command TEXT NOT NULL,
                build_output_ref TEXT NOT NULL,
                build_output_sha256 TEXT NOT NULL CHECK (length(build_output_sha256) = 64),
                test_evidence_ref TEXT NOT NULL,
                test_evidence_sha256 TEXT NOT NULL CHECK (length(test_evidence_sha256) = 64),
                test_command TEXT NOT NULL,
                passed_tests INTEGER NOT NULL CHECK (passed_tests >= 1),
                failed_tests INTEGER NOT NULL CHECK (failed_tests = 0),
                skipped_tests INTEGER NOT NULL CHECK (skipped_tests >= 0),
                actor TEXT NOT NULL CHECK (length(actor) BETWEEN 1 AND 128),
                reason TEXT NOT NULL CHECK (length(reason) BETWEEN 20 AND 500),
                idempotency_key TEXT NOT NULL UNIQUE,
                request_hash TEXT NOT NULL CHECK (length(request_hash) = 64),
                created_at TEXT NOT NULL
            );
            """
        )
        connection.execute(
            """
            INSERT INTO owner_attested_work_item_completions(
                completion_id, run_id, work_item_id, owner_review_id,
                owner_review_transition_id, source_branch, source_sha,
                task_contract_sha256, build_evidence_ref, build_evidence_sha256,
                build_command, build_output_ref, build_output_sha256,
                test_evidence_ref, test_evidence_sha256, test_command,
                passed_tests, failed_tests, skipped_tests, actor, reason,
                idempotency_key, request_hash, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                legacy_completion_id,
                "00000000-0000-4000-8000-000000000001",
                "00000000-0000-4000-8000-000000000002",
                "00000000-0000-4000-8000-000000000003",
                "00000000-0000-4000-8000-000000000004",
                SOURCE_BRANCH,
                SOURCE_SHA,
                "b" * 64,
                "docs/build-evidence.json",
                "c" * 64,
                "python -m build",
                "dist/product-output.txt",
                "d" * 64,
                "docs/test-evidence.json",
                "e" * 64,
                "python -m pytest -q",
                42,
                0,
                0,
                ACTOR,
                legacy_reason,
                "legacy-stage73-idempotency",
                "f" * 64,
                "2026-12-02T10:00:00Z",
            ),
        )
        connection.commit()
    finally:
        connection.close()

    migrated = OwnerAttestedWorkItemCompletionLedger(database)
    assert migrated.database_path == database

    connection = sqlite3.connect(database)
    try:
        columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(owner_attested_work_item_completions)"
            ).fetchall()
        }
        assert {
            "workflow_run_id",
            "workflow_run_url",
            "workflow_path",
            "workflow_head_sha",
            "workflow_job_names_json",
            "workflow_verification_sha256",
            "workflow_verified_at",
        }.issubset(columns)
        legacy = connection.execute(
            """
            SELECT completion_id, reason, workflow_run_id, workflow_verification_sha256
            FROM owner_attested_work_item_completions WHERE completion_id=?
            """,
            (legacy_completion_id,),
        ).fetchone()
        assert legacy == (legacy_completion_id, legacy_reason, None, None)
        trigger_names = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='trigger'"
            ).fetchall()
        }
        assert "owner_attested_completions_no_update" in trigger_names
        assert "owner_attested_completions_no_delete" in trigger_names
        assert "portfolio_done_requires_completion_receipt" in trigger_names
    finally:
        connection.close()

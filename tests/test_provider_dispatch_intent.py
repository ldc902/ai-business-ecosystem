from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from ai_company import api
from ai_company.agent_credentials import AgentCredentialLedger
from ai_company.agent_message_ledger import AgentMessageLedger
from ai_company.agent_registry import AgentRegistry
from ai_company.agent_run_ledger import AgentRunLedger
from ai_company.approvals import ApprovalAdmin, ApprovalExecutor, ApprovalLedger
from ai_company.owner_goal_ledger import OwnerGoalLedger
from ai_company.portfolio_registry import PortfolioRegistry
from ai_company.provider_dispatch import ProviderDispatchPolicyLedger
from ai_company.provider_dispatch_intent import (
    ProviderDispatchCoordinator,
    ProviderDispatchIntentError,
)
from ai_company.governance import ActionClass
from ai_company.approvals import request_fingerprint


ACTOR = "source-bound-provider-owner"
PROVIDER = "openai"
MODEL = "gpt-test-1"
AGENT = "research"
SOURCE_BRANCH = "feature/provider-intent-test"
SOURCE_SHA = "c" * 40


def make_context(tmp_path, *, objective=None):
    database = str(tmp_path / "source-bound-provider.sqlite3")
    portfolio = PortfolioRegistry(database)
    goals = OwnerGoalLedger(database)
    agents = AgentRegistry(database)
    messages = AgentMessageLedger(database)
    credentials = AgentCredentialLedger(database)
    approvals = ApprovalLedger(database)
    admin = ApprovalAdmin(approvals)
    executor = ApprovalExecutor(approvals)
    policies = ProviderDispatchPolicyLedger(database)

    product = portfolio.register_product(
        product_id="source_bound_provider_product",
        name="Source-bound provider test",
        description="Fixture for source-bound provider dispatch preparation.",
        repository_url="https://github.com/example/source-bound-provider-test",
        branch=SOURCE_BRANCH,
        lifecycle_status="development",
        platforms=["linux"],
        head_sha=SOURCE_SHA,
        actor=ACTOR,
    )
    work = portfolio.create_work_item(
        product_id=product["product_id"],
        objective=objective or "Summarize public product documentation for a bounded task.",
        acceptance_criteria=[
            "Use the exact registered source commit.",
            "Do not include personal or secret material.",
        ],
        path_allowlist=["docs/README.md"],
        dependencies=[],
        priority=70,
        idempotency_key="source-bound-provider-work",
        actor=ACTOR,
    )
    portfolio.transition_work_item(
        work["work_item_id"],
        new_status="queued",
        actor=ACTOR,
        reason="Queue the source-bound provider test work item.",
    )
    agents.configure_agent(
        AGENT,
        display_name="Research Specialist",
        role="research",
        provider=PROVIDER,
        model=MODEL,
        adapter_version="openai-adapter-v1",
        modalities=["text"],
        capabilities=["bounded_task_work"],
        declared_scopes=["task:read"],
        actor=ACTOR,
        reason="Configure source-bound provider intent test identity.",
    )
    agents.transition_agent(
        AGENT,
        new_status="enabled",
        actor=ACTOR,
        reason="Enable source-bound provider intent test identity.",
    )
    runs = AgentRunLedger(
        database,
        portfolio=portfolio,
        goals=goals,
        agents=agents,
        messages=messages,
    )
    run, _ = runs.create_run(
        work_item_id=work["work_item_id"],
        agent_id=AGENT,
        source_branch=SOURCE_BRANCH,
        source_sha=SOURCE_SHA,
        idempotency_key="source-bound-provider-run",
        actor=ACTOR,
    )
    running = runs.start_assigned_run(run["run_id"], agent_id=AGENT)
    policies.configure_policy(
        PROVIDER,
        enabled=True,
        allowed_models=[MODEL],
        allowed_agent_ids=[AGENT],
        allowed_data_classes=["public_business_information"],
        max_input_tokens_per_call=10_000,
        max_output_tokens_per_call=2_000,
        billing_limits_confirmed=True,
        data_sharing_review_confirmed=True,
        actor=ACTOR,
        reason="Owner reviewed the exact provider, data and billing scope.",
    )
    admin.set_budget_limit(
        scope="provider_openai", period="daily", currency="VND",
        limit_minor=10_000, configured_by=ACTOR,
    )
    admin.set_budget_limit(
        scope="provider_openai", period="monthly", currency="VND",
        limit_minor=30_000, configured_by=ACTOR,
    )
    coordinator = ProviderDispatchCoordinator(runs=runs, policies=policies)
    return {
        "database": database,
        "portfolio": portfolio,
        "agents": agents,
        "runs": runs,
        "policies": policies,
        "approvals": approvals,
        "admin": admin,
        "executor": executor,
        "coordinator": coordinator,
        "product": product,
        "work": work,
        "run": running,
    }


def prepare(context, **overrides):
    values = {
        "run_id": context["run"]["run_id"],
        "authenticated_agent_id": AGENT,
        "data_classification": "public_business_information",
        "provider_sharing_consent": True,
        "requested_input_tokens": 1000,
        "requested_output_tokens": 500,
        "estimated_cost_vnd_minor": 300,
    }
    values.update(overrides)
    return context["coordinator"].prepare(**values)


def grant_intent(context, intent, *, max_uses=1):
    return context["admin"].grant(
        action="call_ai_provider",
        action_class=ActionClass.FINANCIAL,
        target=intent.approval_target,
        request_hash=intent.approval_request_hash,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        approved_by=ACTOR,
        approval_reference="owner-source-bound-provider-approval",
        max_uses=max_uses,
        max_amount_minor=intent.estimated_cost_vnd_minor,
        currency="VND",
    )


def test_prepare_binds_approval_to_running_agent_run_source_and_exact_input(tmp_path):
    context = make_context(tmp_path)
    intent = prepare(context)
    payload = intent.approval_request_payload

    assert intent.run_id == context["run"]["run_id"]
    assert intent.provider_name == PROVIDER
    assert intent.model_name == MODEL
    assert intent.agent_id == AGENT
    assert payload["source_branch"] == SOURCE_BRANCH
    assert payload["source_sha"] == SOURCE_SHA
    assert payload["task_contract_sha256"] == context["run"]["task_contract_sha256"]
    assert payload["model_input_sha256"] == intent.model_input_sha256
    assert payload["agent_registry_version"] == context["run"]["agent_registry_version"]
    assert payload["adapter_version"] == "openai-adapter-v1"
    assert payload["provider_sharing_consent"] is True
    assert len(intent.model_input_sha256) == 64


def test_reserve_requires_exact_owner_approval_for_current_source_bound_intent(tmp_path):
    context = make_context(tmp_path)
    intent = prepare(context)
    grant = grant_intent(context, intent)
    result = context["coordinator"].reserve(
        approval_executor=context["executor"],
        approval_id=grant.approval_id,
        run_id=context["run"]["run_id"],
        authenticated_agent_id=AGENT,
        data_classification="public_business_information",
        provider_sharing_consent=True,
        requested_input_tokens=1000,
        requested_output_tokens=500,
        estimated_cost_vnd_minor=300,
        idempotency_key="source-bound-provider-reservation",
        actor=ACTOR,
    )

    assert result["status"] == "reserved"
    assert result["task_contract_sha256"] == intent.task_contract_sha256
    assert result["model_input_sha256"] == intent.model_input_sha256
    assert result["source_sha"] == SOURCE_SHA
    assert result["provider_dispatch_enabled"] is False
    assert result["execution_enabled"] is False


def test_prepare_rejects_unstarted_or_foreign_agent_runs(tmp_path):
    context = make_context(tmp_path)
    planned, _ = context["runs"].create_run(
        work_item_id=context["work"]["work_item_id"],
        agent_id=AGENT,
        source_branch=SOURCE_BRANCH,
        source_sha=SOURCE_SHA,
        idempotency_key="second-planned-run",
        actor=ACTOR,
    )
    with pytest.raises(ProviderDispatchIntentError, match="already-started"):
        context["coordinator"].prepare(
            run_id=planned["run_id"],
            authenticated_agent_id=AGENT,
            data_classification="public_business_information",
            provider_sharing_consent=True,
            requested_input_tokens=1000,
            requested_output_tokens=500,
            estimated_cost_vnd_minor=300,
        )
    with pytest.raises(ProviderDispatchIntentError, match="not assigned"):
        prepare(context, authenticated_agent_id="critic")


def test_prepare_rejects_disabled_or_changed_agent_registry_snapshot(tmp_path):
    context = make_context(tmp_path)
    context["agents"].transition_agent(
        AGENT,
        new_status="paused",
        actor=ACTOR,
        reason="Pause the provider test agent.",
    )
    with pytest.raises(ProviderDispatchIntentError, match="registry snapshot"):
        prepare(context)


def test_prepare_rejects_sensitive_text_even_when_declared_public(tmp_path):
    context = make_context(
        tmp_path,
        objective="Research this public account and include user email test@example.com.",
    )
    with pytest.raises(ProviderDispatchIntentError, match="privacy screening"):
        prepare(context)


def test_prepare_requires_explicit_provider_sharing_consent(tmp_path):
    context = make_context(tmp_path)
    with pytest.raises(ProviderDispatchIntentError, match="consent"):
        prepare(context, provider_sharing_consent=False)


def test_prepare_rejects_policy_version_change_after_owner_intent_creation(tmp_path):
    context = make_context(tmp_path)
    intent = prepare(context)
    context["policies"].configure_policy(
        PROVIDER,
        enabled=True,
        allowed_models=[MODEL],
        allowed_agent_ids=[AGENT],
        allowed_data_classes=["public_business_information"],
        max_input_tokens_per_call=9000,
        max_output_tokens_per_call=2000,
        billing_limits_confirmed=True,
        data_sharing_review_confirmed=True,
        actor=ACTOR,
        reason="Owner changes model input budget before approval is used.",
    )
    grant = grant_intent(context, intent)
    with pytest.raises(ProviderDispatchIntentError, match="reservation failed"):
        context["coordinator"].reserve(
            approval_executor=context["executor"],
            approval_id=grant.approval_id,
            run_id=context["run"]["run_id"],
            authenticated_agent_id=AGENT,
            data_classification="public_business_information",
            provider_sharing_consent=True,
            requested_input_tokens=1000,
            requested_output_tokens=500,
            estimated_cost_vnd_minor=300,
            idempotency_key="policy-version-changed",
            actor=ACTOR,
        )


def test_agent_registry_model_change_blocks_prepare_before_dispatch(tmp_path):
    context = make_context(tmp_path)
    context["agents"].transition_agent(
        AGENT,
        new_status="paused",
        actor=ACTOR,
        reason="Pause before changing the configured provider model.",
    )
    context["agents"].configure_agent(
        AGENT,
        display_name="Research Specialist",
        role="research",
        provider=PROVIDER,
        model="gpt-different",
        adapter_version="openai-adapter-v1",
        modalities=["text"],
        capabilities=["bounded_task_work"],
        declared_scopes=["task:read"],
        actor=ACTOR,
        reason="Change model after run creation for snapshot validation.",
    )
    context["agents"].transition_agent(
        AGENT,
        new_status="enabled",
        actor=ACTOR,
        reason="Re-enable model-changed agent.",
    )
    with pytest.raises(ProviderDispatchIntentError, match="registry snapshot"):
        prepare(context)



def test_approval_for_one_run_cannot_be_reused_for_another_task_contract(tmp_path):
    original = make_context(tmp_path / "original")
    approved_intent = prepare(original)
    grant = grant_intent(original, approved_intent)

    changed = make_context(
        tmp_path / "changed",
        objective="Analyze a different public product workflow and document its trade-offs.",
    )
    with pytest.raises(ProviderDispatchIntentError, match="reservation failed"):
        changed["coordinator"].reserve(
            approval_executor=original["executor"],
            approval_id=grant.approval_id,
            run_id=changed["run"]["run_id"],
            authenticated_agent_id=AGENT,
            data_classification="public_business_information",
            provider_sharing_consent=True,
            requested_input_tokens=1000,
            requested_output_tokens=500,
            estimated_cost_vnd_minor=300,
            idempotency_key="approval-reuse-other-task",
            actor=ACTOR,
        )


def test_model_input_fingerprint_changes_when_the_task_contract_changes(tmp_path):
    first = make_context(tmp_path / "first")
    second = make_context(
        tmp_path / "second",
        objective="Analyze a different public product workflow and document its trade-offs.",
    )
    first_intent = prepare(first)
    second_intent = prepare(second)

    assert first_intent.task_contract_sha256 != second_intent.task_contract_sha256
    assert first_intent.model_input_sha256 != second_intent.model_input_sha256
    assert first_intent.approval_request_hash != second_intent.approval_request_hash



def test_owner_api_previews_exact_intent_without_reserving_or_dispatching(
    monkeypatch, tmp_path
):
    context = make_context(tmp_path)
    owner_key = "provider-intent-owner-key-" + "w" * 32
    monkeypatch.setattr(api, "provider_dispatch_coordinator", context["coordinator"])
    monkeypatch.setattr(
        api,
        "settings",
        replace(
            api.settings,
            app_env="development",
            app_api_key="ordinary-provider-intent-app",
            owner_admin_api_key=owner_key,
            owner_approver_id=ACTOR,
            demo_mode=True,
            embedded_worker_enabled=False,
        ),
    )
    payload = {
        "run_id": context["run"]["run_id"],
        "agent_id": AGENT,
        "data_classification": "public_business_information",
        "provider_sharing_consent": True,
        "requested_input_tokens": 1000,
        "requested_output_tokens": 500,
        "estimated_cost_vnd_minor": 300,
    }

    with TestClient(api.app) as client:
        denied = client.post(
            "/v1/owner/provider-dispatch/intents/preview",
            json=payload,
        )
        preview = client.post(
            "/v1/owner/provider-dispatch/intents/preview",
            json=payload,
            headers={"Authorization": f"Bearer {owner_key}"},
        )
        no_consent = client.post(
            "/v1/owner/provider-dispatch/intents/preview",
            json={**payload, "provider_sharing_consent": False},
            headers={"Authorization": f"Bearer {owner_key}"},
        )

    assert denied.status_code == 401
    assert preview.status_code == 200
    assert preview.headers["cache-control"] == "no-store, max-age=0"
    assert preview.headers["pragma"] == "no-cache"
    assert preview.json()["approval_action"] == "call_ai_provider"
    assert preview.json()["approval_action_class"] == "financial"
    assert preview.json()["approval_max_uses"] == 1
    assert preview.json()["approval_request_payload"]["run_id"] == context["run"]["run_id"]
    assert preview.json()["approval_request_payload"]["model_input_sha256"]
    assert preview.json()["one_shot_owner_approval_required"] is True
    assert preview.json()["vnd_budget_reservation_required"] is True
    assert preview.json()["provider_dispatch_enabled"] is False
    assert preview.json()["execution_enabled"] is False
    assert context["policies"].list_reservations() == []
    assert no_consent.status_code == 422

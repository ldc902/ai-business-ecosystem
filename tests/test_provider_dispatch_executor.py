from __future__ import annotations

import sqlite3
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from ai_company import api

from ai_company.approvals import ApprovalAdmin, ApprovalExecutor, ApprovalLedger
from ai_company.governance import ActionClass
from ai_company.provider_dispatch import ProviderDispatchPolicyLedger
from ai_company.provider_pricing import ProviderModelPricingLedger
from ai_company.provider_dispatch_executor import (
    ProviderCredentialBrokerError,
    ReservedProviderCredentialBroker,
)
from ai_company.provider_dispatch_intent import (
    ProviderDispatchCoordinator,
    ProviderDispatchIntentError,
)
from ai_company.credential_store import (
    CredentialStoreError,
    KEYRING_SERVICE,
    KeyringSecretStore,
)
from ai_company.agent_credentials import AgentCredentialLedger
from ai_company.agent_message_ledger import AgentMessageLedger
from ai_company.agent_registry import AgentRegistry
from ai_company.agent_run_ledger import AgentRunLedger
from ai_company.owner_goal_ledger import OwnerGoalLedger
from ai_company.portfolio_registry import PortfolioRegistry
from ai_company.approvals import request_fingerprint


ACTOR = "provider-credential-broker-owner"
PROVIDER = "openai"
MODEL = "gpt-test-1"
AGENT = "research"
BRANCH = "feature/credential-broker-test"
SOURCE_SHA = "d" * 40
RUN_ID = "a7ab6b19-7e40-4bca-8537-2c7b7745d9f8"
SECRET = "never-log-this-provider-key-0123456789"


class ApprovedFakeKeyringBackend:
    priority = 1


ApprovedFakeKeyringBackend.__module__ = "keyring.backends.Windows"
ApprovedFakeKeyringBackend.__name__ = "WinVaultKeyring"


class FakeKeyringAPI:
    def __init__(self, secret=SECRET, provider=PROVIDER):
        self.secret = secret
        self.provider = provider
        self.reads = 0

    def get_keyring(self):
        return ApprovedFakeKeyringBackend()

    def get_password(self, service, username):
        self.reads += 1
        if service != KEYRING_SERVICE or username != self.provider:
            return None
        return self.secret

    def set_password(self, service, username, password):
        if service == KEYRING_SERVICE and username == self.provider:
            self.secret = password

    def delete_password(self, service, username):
        if service == KEYRING_SERVICE and username == self.provider:
            self.secret = None


def make_store(secret=SECRET, *, provider=PROVIDER):
    return KeyringSecretStore(FakeKeyringAPI(secret, provider=provider))


def setup_context(
    tmp_path,
    *,
    bind_pricing=True,
    provider=PROVIDER,
    model=MODEL,
    adapter_version=None,
):
    if adapter_version is None:
        adapter_version = {
            "openai": "openai-adapter-v1",
            "deepseek": "deepseek-chat-v1",
            "groq": "groq-chat-v1",
        }.get(provider)
    if adapter_version is None:
        raise ValueError("setup_context requires an exact supported provider adapter version.")
    database = str(tmp_path / "provider-credential-broker.sqlite3")
    portfolio = PortfolioRegistry(database)
    goals = OwnerGoalLedger(database)
    agents = AgentRegistry(database)
    messages = AgentMessageLedger(database)
    credentials = AgentCredentialLedger(database)
    approvals = ApprovalLedger(database)
    admin = ApprovalAdmin(approvals)
    executor = ApprovalExecutor(approvals)
    policies = ProviderDispatchPolicyLedger(database)
    pricing = ProviderModelPricingLedger(database)

    product = portfolio.register_product(
        product_id="provider_credential_broker_product",
        name="Provider credential broker test",
        description="A local-only test fixture for reserved provider credentials.",
        repository_url="https://github.com/example/provider-credential-broker",
        branch=BRANCH,
        lifecycle_status="development",
        platforms=["linux"],
        head_sha=SOURCE_SHA,
        actor=ACTOR,
    )
    work = portfolio.create_work_item(
        product_id=product["product_id"],
        objective="Summarize public product documentation using an approved provider.",
        acceptance_criteria=[
            "Use the exact registered source commit.",
            "Do not include sensitive or personal information.",
        ],
        path_allowlist=["docs/README.md"],
        dependencies=[],
        priority=70,
        idempotency_key="credential-broker-work",
        actor=ACTOR,
    )
    portfolio.transition_work_item(
        work["work_item_id"], new_status="queued", actor=ACTOR, reason="Queue credential broker fixture."
    )
    agents.configure_agent(
        AGENT,
        display_name="Research Specialist",
        role="research",
        provider=provider,
        model=model,
        adapter_version=adapter_version,
        modalities=["text"],
        capabilities=["bounded_task_work"],
        declared_scopes=["task:read"],
        actor=ACTOR,
        reason="Configure credential broker test agent.",
    )
    agents.transition_agent(
        AGENT, new_status="enabled", actor=ACTOR, reason="Enable credential broker test agent."
    )
    runs = AgentRunLedger(
        database, portfolio=portfolio, goals=goals, agents=agents, messages=messages
    )
    run, _ = runs.create_run(
        work_item_id=work["work_item_id"],
        agent_id=AGENT,
        source_branch=BRANCH,
        source_sha=SOURCE_SHA,
        idempotency_key="credential-broker-run",
        actor=ACTOR,
    )
    run = runs.start_assigned_run(run["run_id"], agent_id=AGENT)
    policies.configure_policy(
        provider,
        enabled=True,
        allowed_models=[model],
        allowed_agent_ids=[AGENT],
        allowed_data_classes=["public_business_information"],
        max_input_tokens_per_call=10_000,
        max_output_tokens_per_call=2_000,
        billing_limits_confirmed=True,
        data_sharing_review_confirmed=True,
        actor=ACTOR,
        reason="Owner reviews provider data-sharing and billing scope.",
    )
    admin.set_budget_limit(
        scope=f"provider_{provider}", period="daily", currency="VND",
        limit_minor=5000, configured_by=ACTOR,
    )
    admin.set_budget_limit(
        scope=f"provider_{provider}", period="monthly", currency="VND",
        limit_minor=20_000, configured_by=ACTOR,
    )
    coordinator = ProviderDispatchCoordinator(runs=runs, policies=policies)
    intent = coordinator.prepare(
        run_id=run["run_id"],
        authenticated_agent_id=AGENT,
        data_classification="public_business_information",
        provider_sharing_consent=True,
        requested_input_tokens=1000,
        requested_output_tokens=500,
        estimated_cost_vnd_minor=300,
    )
    grant = admin.grant(
        action="call_ai_provider",
        action_class=ActionClass.FINANCIAL,
        target=intent.approval_target,
        request_hash=intent.approval_request_hash,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        approved_by=ACTOR,
        approval_reference="owner-reserved-provider-credential-test",
        max_uses=1,
        max_amount_minor=300,
        currency="VND",
    )
    reservation = coordinator.reserve(
        approval_executor=executor,
        approval_id=grant.approval_id,
        run_id=run["run_id"],
        authenticated_agent_id=AGENT,
        data_classification="public_business_information",
        provider_sharing_consent=True,
        requested_input_tokens=1000,
        requested_output_tokens=500,
        estimated_cost_vnd_minor=300,
        idempotency_key="credential-broker-reservation",
        actor=ACTOR,
    )
    price = pricing.create_schedule(
        provider_name=provider,
        model_name=model,
        input_usd_per_million="1",
        cached_input_usd_per_million="1",
        cache_write_30m_usd_per_million="1",
        cache_write_12h_usd_per_million="1",
        output_usd_per_million="1",
        usd_vnd_rate="200000",
        source_url={
            "openai": "https://developers.openai.com/api/docs/pricing",
            "deepseek": "https://api-docs.deepseek.com/quick_start/pricing",
            "groq": "https://console.groq.com/docs/pricing",
        }[provider],
        fx_source_url="https://www.examplebank.com/market-data/usd-vnd",
        owner_confirmed=True,
        actor=ACTOR,
        reason="Owner-reviewed test fixture price and exchange-rate snapshot.",
    )
    price_binding = (
        pricing.bind_schedule_to_reservation(
            reservation["reservation_id"],
            pricing_schedule_id=price["pricing_schedule_id"],
            dispatch_ledger=policies,
            actor=ACTOR,
        )
        if bind_pricing else None
    )
    return {
        "database": database,
        "agents": agents,
        "runs": runs,
        "approvals": approvals,
        "admin": admin,
        "executor": executor,
        "policies": policies,
        "pricing": pricing,
        "price": price,
        "price_binding": price_binding,
        "coordinator": coordinator,
        "grant": grant,
        "intent": intent,
        "run": run,
        "reservation": reservation,
    }


def make_broker(context, store):
    return ReservedProviderCredentialBroker(
        coordinator=context["coordinator"],
        approval_executor=context["executor"],
        credential_store=store,
    )


def test_broker_issues_secret_only_for_exact_active_reservation_and_redacts_repr(tmp_path):
    context = setup_context(tmp_path)
    store = make_store()
    lease = make_broker(context, store).acquire(
        context["reservation"]["reservation_id"],
        authenticated_agent_id=AGENT,
        actor=AGENT,
    )
    assert lease.api_key == SECRET
    assert lease.provider_name == PROVIDER
    assert lease.model_name == MODEL
    assert "api_key=<redacted>" in repr(lease)
    assert SECRET not in repr(lease)
    row = context["policies"].get_reservation(lease.reservation_id)
    assert row["status"] == "reserved"
    assert row["credential_issued"] is True
    assert row["credential_issued_at"]
    events = context["policies"].list_events(PROVIDER)
    marker = next(event for event in events if event["event_type"] == "dispatch_credential_issued")
    assert marker["details"]["provider_call_sent"] is False
    assert SECRET not in repr(row)
    assert SECRET not in repr(events)
    assert store._keyring.reads == 1


def test_broker_cannot_issue_same_reservation_credential_twice(tmp_path):
    context = setup_context(tmp_path)
    store = make_store()
    broker = make_broker(context, store)
    reservation_id = context["reservation"]["reservation_id"]

    broker.acquire(reservation_id, authenticated_agent_id=AGENT, actor=AGENT)
    with pytest.raises(ProviderCredentialBrokerError, match="one-time credential"):
        broker.acquire(reservation_id, authenticated_agent_id=AGENT, actor=AGENT)
    assert store._keyring.reads == 1


def test_broker_rejects_foreign_agent_before_reading_secret(tmp_path):
    context = setup_context(tmp_path)
    store = make_store()
    with pytest.raises(ProviderCredentialBrokerError, match="does not own"):
        make_broker(context, store).acquire(
            context["reservation"]["reservation_id"],
            authenticated_agent_id="critic",
            actor="critic",
        )
    assert store._keyring.reads == 0


def test_broker_rechecks_current_agent_registry_snapshot_before_secret_access(tmp_path):
    context = setup_context(tmp_path)
    store = make_store()
    context["agents"].transition_agent(
        AGENT, new_status="paused", actor=ACTOR, reason="Pause assigned agent before credential handoff."
    )
    with pytest.raises(ProviderCredentialBrokerError, match="no longer eligible"):
        make_broker(context, store).acquire(
            context["reservation"]["reservation_id"],
            authenticated_agent_id=AGENT,
            actor=AGENT,
        )
    assert store._keyring.reads == 0


def test_broker_rejects_revoked_owner_approval_before_secret_access(tmp_path):
    context = setup_context(tmp_path)
    store = make_store()
    context["admin"].revoke(context["grant"].approval_id, revoked_by=ACTOR)
    with pytest.raises(ProviderCredentialBrokerError, match="one-shot owner approval"):
        make_broker(context, store).acquire(
            context["reservation"]["reservation_id"],
            authenticated_agent_id=AGENT,
            actor=AGENT,
        )
    assert store._keyring.reads == 0


def test_broker_rejects_missing_os_credential_without_marking_it_issued(tmp_path):
    context = setup_context(tmp_path)
    store = make_store(secret=None)
    with pytest.raises(ProviderCredentialBrokerError, match="operating-system keyring"):
        make_broker(context, store).acquire(
            context["reservation"]["reservation_id"],
            authenticated_agent_id=AGENT,
            actor=AGENT,
        )
    row = context["policies"].get_reservation(context["reservation"]["reservation_id"])
    assert row["credential_issued"] is False


def test_broker_rejects_settled_or_released_vnd_reservation_before_secret_access(tmp_path):
    context = setup_context(tmp_path)
    store = make_store()
    context["executor"].release(
        context["reservation"]["budget_reservation_id"],
        reason_code="owner_cancelled",
        actor=ACTOR,
    )
    with pytest.raises(ProviderCredentialBrokerError, match="VND budget reservation"):
        make_broker(context, store).acquire(
            context["reservation"]["reservation_id"],
            authenticated_agent_id=AGENT,
            actor=AGENT,
        )
    assert store._keyring.reads == 0



def test_atomic_credential_claim_rejects_revoked_approval(tmp_path):
    context = setup_context(tmp_path)
    reservation_id = context["reservation"]["reservation_id"]
    context["admin"].revoke(context["grant"].approval_id, revoked_by=ACTOR)

    from ai_company.provider_dispatch import ProviderDispatchPolicyError

    with pytest.raises(ProviderDispatchPolicyError, match="one-shot financial owner approval"):
        context["policies"].claim_credential_for_dispatch(reservation_id, actor=AGENT)
    row = context["policies"].get_reservation(reservation_id)
    assert row["credential_issued"] is False


def test_atomic_credential_claim_rejects_paused_agent(tmp_path):
    context = setup_context(tmp_path)
    reservation_id = context["reservation"]["reservation_id"]
    context["agents"].transition_agent(
        AGENT,
        new_status="paused",
        actor=ACTOR,
        reason="Pause the assigned agent before credential claim.",
    )

    from ai_company.provider_dispatch import ProviderDispatchPolicyError

    with pytest.raises(ProviderDispatchPolicyError, match="profile changed or was disabled"):
        context["policies"].claim_credential_for_dispatch(reservation_id, actor=AGENT)
    row = context["policies"].get_reservation(reservation_id)
    assert row["credential_issued"] is False


def test_atomic_credential_claim_rejects_released_vnd_budget(tmp_path):
    context = setup_context(tmp_path)
    reservation_id = context["reservation"]["reservation_id"]
    context["executor"].release(
        context["reservation"]["budget_reservation_id"],
        reason_code="owner_cancelled_before_claim",
        actor=ACTOR,
    )

    from ai_company.provider_dispatch import ProviderDispatchPolicyError

    with pytest.raises(ProviderDispatchPolicyError, match="VND budget reservation"):
        context["policies"].claim_credential_for_dispatch(reservation_id, actor=AGENT)
    row = context["policies"].get_reservation(reservation_id)
    assert row["credential_issued"] is False


def test_atomic_credential_claim_rejects_a_different_audit_actor(tmp_path):
    context = setup_context(tmp_path)
    reservation_id = context["reservation"]["reservation_id"]

    from ai_company.provider_dispatch import ProviderDispatchPolicyError

    with pytest.raises(ProviderDispatchPolicyError, match="assigned agent identity"):
        context["policies"].claim_credential_for_dispatch(reservation_id, actor="critic")
    row = context["policies"].get_reservation(reservation_id)
    assert row["credential_issued"] is False


def test_provider_attempt_is_single_use_and_requires_credential_handoff(tmp_path):
    context = setup_context(tmp_path)
    reservation_id = context["reservation"]["reservation_id"]
    from ai_company.provider_dispatch import ProviderDispatchPolicyError

    with pytest.raises(ProviderDispatchPolicyError, match="credential handoff"):
        context["policies"].begin_provider_attempt(reservation_id, actor=AGENT)

    store = make_store()
    make_broker(context, store).acquire(
        reservation_id,
        authenticated_agent_id=AGENT,
        actor=AGENT,
    )
    attempted = context["policies"].begin_provider_attempt(reservation_id, actor=AGENT)
    assert attempted["provider_attempt_started"] is True
    assert attempted["provider_attempt_started_at"]
    assert attempted["provider_response_id"] is None

    with pytest.raises(ProviderDispatchPolicyError, match="single provider attempt"):
        context["policies"].begin_provider_attempt(reservation_id, actor=AGENT)


def test_provider_response_receipt_is_bounded_idempotent_and_immutable(tmp_path):
    context = setup_context(tmp_path)
    reservation_id = context["reservation"]["reservation_id"]
    make_broker(context, make_store()).acquire(
        reservation_id,
        authenticated_agent_id=AGENT,
        actor=AGENT,
    )
    context["policies"].begin_provider_attempt(reservation_id, actor=AGENT)

    recorded = context["policies"].record_provider_response(
        reservation_id,
        response_id="resp_testusage123",
        input_tokens=800,
        output_tokens=300,
        actor=AGENT,
    )
    replay = context["policies"].record_provider_response(
        reservation_id,
        response_id="resp_testusage123",
        input_tokens=800,
        output_tokens=300,
        actor=AGENT,
    )
    assert recorded["provider_response_id"] == "resp_testusage123"
    assert recorded["provider_usage_input_tokens"] == 800
    assert recorded["provider_usage_output_tokens"] == 300
    assert replay["reservation_id"] == recorded["reservation_id"]
    assert recorded["status"] == "reserved"

    from ai_company.provider_dispatch import ProviderDispatchPolicyError

    with pytest.raises(ProviderDispatchPolicyError, match="cannot be replaced"):
        context["policies"].record_provider_response(
            reservation_id,
            response_id="resp_different123",
            input_tokens=800,
            output_tokens=300,
            actor=AGENT,
        )
    with pytest.raises(ProviderDispatchPolicyError, match="token ceilings"):
        context["policies"].record_provider_response(
            reservation_id,
            response_id="resp_overuse123",
            input_tokens=20_001,
            output_tokens=300,
            actor=AGENT,
        )



def test_provider_dispatch_execution_service_stays_disabled_without_adapter_enablement(
    tmp_path,
):
    from ai_company.openai_responses_adapter import (
        OpenAIResponsesAdapter,
        ProviderAdapterError,
        ProviderDispatchExecutionService,
    )

    context = setup_context(tmp_path)
    store = make_store()
    broker = make_broker(context, store)
    service = ProviderDispatchExecutionService(
        policies=context["policies"],
        broker=broker,
        openai_adapter=OpenAIResponsesAdapter(network_enabled=False),
        pricing_ledger=context["pricing"],
        approval_executor=context["executor"],
    )

    with pytest.raises(ProviderAdapterError, match="No credential was fetched"):
        import asyncio
        asyncio.run(
            service.execute_openai(
                context["reservation"]["reservation_id"],
                authenticated_agent_id=AGENT,
            )
        )
    row = context["policies"].get_reservation(context["reservation"]["reservation_id"])
    assert row["credential_issued"] is False
    assert row["provider_attempt_started"] is False
    assert store._keyring.reads == 0



def test_settlement_requires_exact_provider_response_receipt_usage(tmp_path):
    from ai_company.provider_dispatch import ProviderDispatchPolicyError

    context = setup_context(tmp_path)
    reservation_id = context["reservation"]["reservation_id"]
    make_broker(context, make_store()).acquire(
        reservation_id,
        authenticated_agent_id=AGENT,
        actor=AGENT,
    )
    context["policies"].begin_provider_attempt(reservation_id, actor=AGENT)
    context["policies"].record_provider_response(
        reservation_id,
        response_id="resp_settlementreceipt123",
        input_tokens=800,
        output_tokens=300,
        actor=AGENT,
    )

    with pytest.raises(ProviderDispatchPolicyError, match="immutable provider response receipt"):
        context["policies"].settle_dispatch(
            reservation_id,
            approval_executor=context["executor"],
            actual_input_tokens=801,
            actual_output_tokens=300,
            actual_cost_vnd_minor=250,
            actor=ACTOR,
        )
    assert context["policies"].get_reservation(reservation_id)["status"] == "reserved"



def test_full_openai_execution_service_uses_one_permit_and_records_usage_without_settlement(
    tmp_path,
):
    from types import SimpleNamespace

    from ai_company.openai_responses_adapter import (
        OpenAIResponsesAdapter,
        ProviderDispatchExecutionService,
    )

    context = setup_context(tmp_path)
    store = make_store()
    broker = make_broker(context, store)
    factory_calls = []

    class FakeResponses:
        async def create(self, **kwargs):
            factory_calls.append({"request": kwargs})
            return SimpleNamespace(
                id="resp_fullpath123",
                status="completed",
                output_text="A fully validated mock provider response.",
                usage=SimpleNamespace(
                    input_tokens=800,
                    output_tokens=120,
                    total_tokens=920,
                    input_tokens_details=SimpleNamespace(
                        cached_tokens=100,
                        cache_write_tokens=20,
                        cache_write_tokens_details=SimpleNamespace(ttl_30m_tokens=20, ttl_12h_tokens=0),
                    ),
                ),
            )

    class FakeClient:
        responses = FakeResponses()

        async def close(self):
            factory_calls.append({"closed": True})

    def client_factory(*, api_key, timeout, max_retries):
        factory_calls.append(
            {"api_key": api_key, "timeout": timeout, "max_retries": max_retries}
        )
        return FakeClient()

    service = ProviderDispatchExecutionService(
        policies=context["policies"],
        broker=broker,
        openai_adapter=OpenAIResponsesAdapter(
            network_enabled=True,
            client_factory=client_factory,
        ),
        pricing_ledger=context["pricing"],
        approval_executor=context["executor"],
    )
    import asyncio
    receipt = asyncio.run(
        service.execute_openai(
            context["reservation"]["reservation_id"],
            authenticated_agent_id=AGENT,
        )
    )

    assert receipt.response_id == "resp_fullpath123"
    assert receipt.output_text == "A fully validated mock provider response."
    assert receipt.input_tokens == 800
    assert receipt.output_tokens == 120
    assert receipt.budget_status == "settled"
    assert receipt.metering_pending is False
    assert receipt.actual_cost_vnd_minor == 184
    assert len([call for call in factory_calls if "request" in call]) == 1
    request = next(call["request"] for call in factory_calls if "request" in call)
    assert request["store"] is False
    assert request["stream"] is False
    assert request["max_output_tokens"] == 500
    assert next(call for call in factory_calls if "max_retries" in call)["max_retries"] == 0

    reservation = context["policies"].get_reservation(
        context["reservation"]["reservation_id"]
    )
    assert reservation["credential_issued"] is True
    assert reservation["provider_attempt_started"] is True
    assert reservation["provider_response_id"] == "resp_fullpath123"
    assert reservation["provider_usage_input_tokens"] == 800
    assert reservation["provider_usage_output_tokens"] == 120
    assert reservation["status"] == "settled"
    assert reservation["actual_cost_vnd_minor"] == 184
    assert store._keyring.reads >= 1




@pytest.mark.parametrize(
    ("failure_point", "reason_code"),
    [
        ("provider_request", "provider_outcome_uncertain"),
        ("receipt_persistence", "provider_receipt_persistence_failed"),
        ("cost_settlement", "provider_cost_settlement_failed"),
    ],
)
def test_full_openai_execution_marks_all_failed_outcomes_uncertain_and_keeps_budget_held(
    tmp_path, failure_point, reason_code
):
    import asyncio
    from types import SimpleNamespace

    from ai_company.openai_responses_adapter import (
        OpenAIResponsesAdapter,
        ProviderAdapterError,
        ProviderDispatchExecutionService,
    )

    context = setup_context(tmp_path)
    reservation_id = context["reservation"]["reservation_id"]
    store = make_store()

    class FakeResponses:
        async def create(self, **kwargs):
            if failure_point == "provider_request":
                raise RuntimeError("simulated timeout with sensitive details")
            return SimpleNamespace(
                id="resp_uncertain123",
                status="completed",
                output_text="A fake response for reconciliation testing.",
                usage=SimpleNamespace(
                    input_tokens=800,
                    output_tokens=120,
                    total_tokens=920,
                    input_tokens_details=SimpleNamespace(
                        cached_tokens=0,
                        cache_write_tokens=0,
                        cache_write_tokens_details=SimpleNamespace(
                            ttl_30m_tokens=0, ttl_12h_tokens=0
                        ),
                    ),
                ),
            )

    class FakeClient:
        responses = FakeResponses()

        async def close(self):
            return None

    def client_factory(*, api_key, timeout, max_retries):
        assert api_key == SECRET
        assert max_retries == 0
        return FakeClient()

    if failure_point == "receipt_persistence":
        def fail_receipt(*args, **kwargs):
            raise RuntimeError("simulated receipt persistence failure")
        context["policies"].record_provider_response = fail_receipt
    elif failure_point == "cost_settlement":
        def fail_settlement(*args, **kwargs):
            raise RuntimeError("simulated VND settlement failure")
        context["pricing"].settle_provider_response = fail_settlement

    service = ProviderDispatchExecutionService(
        policies=context["policies"],
        broker=make_broker(context, store),
        openai_adapter=OpenAIResponsesAdapter(
            network_enabled=True,
            client_factory=client_factory,
        ),
        pricing_ledger=context["pricing"],
        approval_executor=context["executor"],
    )

    with pytest.raises(ProviderAdapterError):
        asyncio.run(
            service.execute_openai(
                reservation_id,
                authenticated_agent_id=AGENT,
            )
        )

    reservation = context["policies"].get_reservation(reservation_id)
    assert reservation["status"] == "uncertain"
    assert reservation["credential_issued"] is True
    assert reservation["provider_attempt_started"] is True

    budget = context["executor"].get_reservation_by_key(
        reservation["approval_budget_key"]
    )
    assert budget.status == "reserved"

    uncertainty_events = [
        event for event in context["policies"].list_events(PROVIDER)
        if event["event_type"] == "dispatch_outcome_uncertain"
    ]
    assert uncertainty_events
    assert uncertainty_events[-1]["details"]["reason_code"] == reason_code

def test_broker_refuses_to_retrieve_key_until_owner_price_snapshot_is_bound(tmp_path):
    context = setup_context(tmp_path, bind_pricing=False)
    store = make_store()

    with pytest.raises(ProviderCredentialBrokerError, match="pricing schedule"):
        make_broker(context, store).acquire(
            context["reservation"]["reservation_id"],
            authenticated_agent_id=AGENT,
            actor=AGENT,
        )

    assert store._keyring.reads == 0
    reservation = context["policies"].get_reservation(context["reservation"]["reservation_id"])
    assert reservation["credential_issued"] is False
    assert reservation["provider_attempt_started"] is False


def test_provider_usage_receipt_is_costed_from_bound_price_snapshot_and_vnd_settled(tmp_path):
    context = setup_context(tmp_path)
    reservation_id = context["reservation"]["reservation_id"]
    store = make_store()
    make_broker(context, store).acquire(
        reservation_id,
        authenticated_agent_id=AGENT,
        actor=AGENT,
    )
    context["policies"].begin_provider_attempt(reservation_id, actor=AGENT)
    receipt = context["policies"].record_provider_response(
        reservation_id,
        response_id="resp_pricing_settlement_123",
        input_tokens=800,
        output_tokens=120,
        cached_input_tokens=100,
        cache_write_30m_tokens=20,
        cache_write_12h_tokens=0,
        actor=AGENT,
    )

    # Change the model price after the reservation has captured version 1.
    revised = context["pricing"].create_schedule(
        provider_name=PROVIDER,
        model_name=MODEL,
        input_usd_per_million="9",
        cached_input_usd_per_million="9",
        cache_write_30m_usd_per_million="9",
        cache_write_12h_usd_per_million="9",
        output_usd_per_million="9",
        usd_vnd_rate="250000",
        source_url="https://developers.openai.com/api/docs/pricing",
        fx_source_url="https://www.examplebank.com/market-data/usd-vnd",
        owner_confirmed=True,
        actor=ACTOR,
        reason="Owner updates the price for future reservations only.",
    )
    assert revised["price_version"] == 2

    settled = context["pricing"].settle_provider_response(
        reservation_id,
        dispatch_ledger=context["policies"],
        approval_executor=context["executor"],
        actor=AGENT,
    )
    assert receipt["provider_response_id"] == "resp_pricing_settlement_123"
    assert settled["status"] == "settled"
    assert settled["pricing_schedule_id"] == context["price"]["pricing_schedule_id"]
    assert settled["price_version"] == 1
    assert settled["actual_cost_usd"] == "0.00092"
    assert settled["actual_cost_vnd_minor"] == 184
    assert settled["actual_input_tokens"] == 800
    assert settled["actual_output_tokens"] == 120
    budget = context["executor"].get_reservation_by_key(
        context["reservation"]["approval_budget_key"]
    )
    assert budget.status == "committed"
    assert budget.actual_amount_minor == 184


def test_price_settlement_rejects_missing_provider_usage_receipt(tmp_path):
    from ai_company.provider_pricing import ProviderPricingError

    context = setup_context(tmp_path)
    with pytest.raises(ProviderPricingError, match="usage receipt"):
        context["pricing"].settle_provider_response(
            context["reservation"]["reservation_id"],
            dispatch_ledger=context["policies"],
            approval_executor=context["executor"],
            actor=AGENT,
        )
    reservation = context["policies"].get_reservation(context["reservation"]["reservation_id"])
    assert reservation["status"] == "reserved"



def test_price_binding_rejects_a_reservation_with_insufficient_approved_ceiling(tmp_path):
    from ai_company.provider_pricing import ProviderPricingError

    context = setup_context(tmp_path, bind_pricing=False)
    expensive = context["pricing"].create_schedule(
        provider_name=PROVIDER,
        model_name=MODEL,
        input_usd_per_million="10",
        cached_input_usd_per_million="10",
        cache_write_30m_usd_per_million="10",
        cache_write_12h_usd_per_million="10",
        output_usd_per_million="10",
        usd_vnd_rate="200000",
        source_url="https://developers.openai.com/api/docs/pricing",
        fx_source_url="https://www.examplebank.com/market-data/usd-vnd",
        owner_confirmed=True,
        actor=ACTOR,
        reason="Owner test deliberately overprices the reserved model usage.",
    )

    with pytest.raises(ProviderPricingError, match="does not exactly match"):
        context["pricing"].bind_schedule_to_reservation(
            context["reservation"]["reservation_id"],
            pricing_schedule_id=expensive["pricing_schedule_id"],
            dispatch_ledger=context["policies"],
            actor=ACTOR,
        )
    reservation = context["policies"].get_reservation(context["reservation"]["reservation_id"])
    assert reservation["pricing_schedule_id"] is None
    assert context["pricing"].list_schedules(provider_name=PROVIDER)[0]["pricing_schedule_id"] == expensive["pricing_schedule_id"]


def test_bound_price_schedule_and_rate_snapshot_cannot_be_replaced(tmp_path):
    context = setup_context(tmp_path)
    reservation_id = context["reservation"]["reservation_id"]
    with sqlite3.connect(context["database"]) as conn:
        with pytest.raises(sqlite3.IntegrityError, match="pricing schedule binding is immutable"):
            conn.execute(
                "UPDATE provider_dispatch_reservations SET pricing_schedule_id=NULL WHERE reservation_id=?",
                (reservation_id,),
            )
        conn.rollback()
        with pytest.raises(sqlite3.IntegrityError, match="price snapshots are immutable"):
            conn.execute(
                "UPDATE provider_dispatch_pricing_bindings SET estimated_cost_vnd_minor=1 WHERE reservation_id=?",
                (reservation_id,),
            )


def _configure_owner_reconciliation_api(monkeypatch, context):
    owner_key = "provider-usage-reconciliation-owner-" + "r" * 32
    monkeypatch.setattr(api, "provider_dispatch_policy_ledger", context["policies"])
    monkeypatch.setattr(api, "provider_model_pricing_ledger", context["pricing"])
    monkeypatch.setattr(api, "approval_executor", context["executor"])
    monkeypatch.setattr(
        api,
        "settings",
        replace(
            api.settings,
            app_env="development",
            owner_admin_api_key=owner_key,
            owner_approver_id=ACTOR,
            demo_mode=True,
            embedded_worker_enabled=False,
            openai_agent_dispatch_enabled=False,
        ),
    )
    return owner_key


def _persist_fake_provider_receipt(context, *, mark_uncertain=False):
    reservation_id = context["reservation"]["reservation_id"]
    store = make_store()
    make_broker(context, store).acquire(
        reservation_id,
        authenticated_agent_id=AGENT,
        actor=AGENT,
    )
    context["policies"].begin_provider_attempt(reservation_id, actor=AGENT)
    context["policies"].record_provider_response(
        reservation_id,
        response_id="resp_owner_reconcile_123",
        input_tokens=800,
        output_tokens=120,
        cached_input_tokens=100,
        cache_write_30m_tokens=20,
        cache_write_12h_tokens=0,
        actor=AGENT,
    )
    if mark_uncertain:
        context["policies"].mark_dispatch_uncertain(
            reservation_id,
            approval_executor=context["executor"],
            actor=AGENT,
            reason_code="provider_settlement_interrupted",
        )
    return store


@pytest.mark.parametrize("mark_uncertain", [False, True])
def test_owner_reconciles_persisted_provider_usage_without_redispatch(
    monkeypatch, tmp_path, mark_uncertain
):
    context = setup_context(tmp_path)
    store = _persist_fake_provider_receipt(context, mark_uncertain=mark_uncertain)
    owner_key = _configure_owner_reconciliation_api(monkeypatch, context)
    reservation_id = context["reservation"]["reservation_id"]
    route = f"/v1/owner/provider-dispatch/reservations/{reservation_id}/reconcile"
    payload = {"confirm_recorded_usage_settlement": True}

    with TestClient(api.app) as client:
        no_auth = client.post(route, json=payload)
        ordinary = client.post(
            route,
            json=payload,
            headers={"Authorization": "Bearer ordinary-app-api-key"},
        )
        rejected_confirmation = client.post(
            route,
            json={"confirm_recorded_usage_settlement": False},
            headers={"Authorization": f"Bearer {owner_key}"},
        )
        settled = client.post(
            route,
            json=payload,
            headers={"Authorization": f"Bearer {owner_key}"},
        )
        replayed = client.post(
            route,
            json=payload,
            headers={"Authorization": f"Bearer {owner_key}"},
        )

    assert no_auth.status_code == 401
    assert ordinary.status_code == 401
    assert rejected_confirmation.status_code == 422
    assert settled.status_code == 200
    assert settled.headers["cache-control"] == "no-store, max-age=0"
    assert settled.headers["pragma"] == "no-cache"
    result = settled.json()
    assert result["settlement"]["status"] == "settled"
    assert result["settlement"]["provider_response_id"] == "resp_owner_reconcile_123"
    assert result["settlement"]["actual_input_tokens"] == 800
    assert result["settlement"]["actual_output_tokens"] == 120
    assert result["settlement"]["actual_cost_vnd_minor"] == 184
    assert result["idempotent_replay"] is False
    assert result["settlement_source"] == (
        "persisted_provider_response_receipt_and_immutable_price_snapshot"
    )
    assert result["new_provider_request_sent"] is False
    assert result["new_credential_retrieval"] is False
    assert result["provider_dispatch_enabled"] is False
    assert result["execution_enabled"] is False

    assert replayed.status_code == 200
    assert replayed.json()["settlement"]["status"] == "settled"
    assert replayed.json()["settlement"]["actual_cost_vnd_minor"] == 184
    assert replayed.json()["idempotent_replay"] is True

    budget = context["executor"].get_reservation_by_key(
        context["reservation"]["approval_budget_key"]
    )
    assert budget.status == "committed"
    assert budget.actual_amount_minor == 184
    settlement_events = [
        event for event in context["policies"].list_events(PROVIDER)
        if event["event_type"] == "dispatch_budget_settled"
    ]
    assert len(settlement_events) == 1
    assert settlement_events[0]["actor"] == ACTOR
    assert settlement_events[0]["details"]["actual_cost_vnd_minor"] == 184
    # One read happened while the test fixture simulated the original request.
    # Reconciliation and replay must not retrieve another key.
    assert store._keyring.reads == 1


def test_owner_reconciliation_rejects_a_reservation_without_a_persisted_receipt(
    monkeypatch, tmp_path
):
    context = setup_context(tmp_path)
    owner_key = _configure_owner_reconciliation_api(monkeypatch, context)
    reservation_id = context["reservation"]["reservation_id"]
    route = f"/v1/owner/provider-dispatch/reservations/{reservation_id}/reconcile"

    with TestClient(api.app) as client:
        response = client.post(
            route,
            json={"confirm_recorded_usage_settlement": True},
            headers={"Authorization": f"Bearer {owner_key}"},
        )

    assert response.status_code == 409
    assert "No immutable provider response receipt" in response.json()["detail"]
    unchanged = context["policies"].get_reservation(reservation_id)
    assert unchanged["status"] == "reserved"
    budget = context["executor"].get_reservation_by_key(
        context["reservation"]["approval_budget_key"]
    )
    assert budget.status == "reserved"


def test_owner_reconciliation_rejects_unknown_reservation_and_extra_fields(
    monkeypatch, tmp_path
):
    context = setup_context(tmp_path)
    owner_key = _configure_owner_reconciliation_api(monkeypatch, context)
    headers = {"Authorization": f"Bearer {owner_key}"}

    with TestClient(api.app) as client:
        missing = client.post(
            "/v1/owner/provider-dispatch/reservations/not-a-valid-id/reconcile",
            json={"confirm_recorded_usage_settlement": True},
            headers=headers,
        )
        extra = client.post(
            f"/v1/owner/provider-dispatch/reservations/{context['reservation']['reservation_id']}/reconcile",
            json={
                "confirm_recorded_usage_settlement": True,
                "provider_name": "attacker-controlled",
            },
            headers=headers,
        )

    assert missing.status_code == 404
    assert extra.status_code == 422

def test_provider_usage_receipt_can_be_reconciled_after_process_restart(tmp_path):
    context = setup_context(tmp_path)
    reservation_id = context["reservation"]["reservation_id"]
    make_broker(context, make_store()).acquire(
        reservation_id,
        authenticated_agent_id=AGENT,
        actor=AGENT,
    )
    context["policies"].begin_provider_attempt(reservation_id, actor=AGENT)
    receipt = context["policies"].record_provider_response(
        reservation_id,
        response_id="resp_restart_recovery_123",
        input_tokens=800,
        output_tokens=120,
        cached_input_tokens=100,
        cache_write_30m_tokens=20,
        cache_write_12h_tokens=0,
        actor=AGENT,
    )

    # A new set of ledger objects models a worker restart after the receipt commit.
    restarted_policies = ProviderDispatchPolicyLedger(context["database"])
    restarted_pricing = ProviderModelPricingLedger(context["database"])
    restarted_executor = ApprovalExecutor(ApprovalLedger(context["database"]))

    pending = restarted_policies.get_reservation(reservation_id)
    assert pending["status"] == "reserved"
    assert pending["provider_response_id"] == "resp_restart_recovery_123"
    assert pending["provider_usage_input_tokens"] == 800
    assert pending["provider_usage_output_tokens"] == 120
    assert receipt["reservation_id"] == reservation_id

    settled = restarted_pricing.settle_provider_response(
        reservation_id,
        dispatch_ledger=restarted_policies,
        approval_executor=restarted_executor,
        actor=AGENT,
    )
    assert settled["status"] == "settled"
    assert settled["actual_cost_vnd_minor"] == 184
    assert settled["actual_input_tokens"] == 800
    assert settled["actual_output_tokens"] == 120

    budget = restarted_executor.get_reservation_by_key(
        pending["approval_budget_key"]
    )
    assert budget.status == "committed"
    assert budget.actual_amount_minor == 184


def test_provider_settlement_recovers_after_budget_commit_acknowledgement_is_lost(
    tmp_path,
):
    context = setup_context(tmp_path)
    reservation_id = context["reservation"]["reservation_id"]
    make_broker(context, make_store()).acquire(
        reservation_id,
        authenticated_agent_id=AGENT,
        actor=AGENT,
    )
    context["policies"].begin_provider_attempt(reservation_id, actor=AGENT)
    context["policies"].record_provider_response(
        reservation_id,
        response_id="resp_budget_ack_loss_123",
        input_tokens=800,
        output_tokens=120,
        cached_input_tokens=100,
        cache_write_30m_tokens=20,
        cache_write_12h_tokens=0,
        actor=AGENT,
    )

    original_settle = context["executor"].settle

    def commit_budget_then_lose_acknowledgement(*args, **kwargs):
        original_settle(*args, **kwargs)
        raise RuntimeError("simulated process interruption after budget commit")

    # The budget transaction commits, but the caller never receives its acknowledgement.
    context["executor"].settle = commit_budget_then_lose_acknowledgement
    with pytest.raises(RuntimeError, match="after budget commit"):
        context["pricing"].settle_provider_response(
            reservation_id,
            dispatch_ledger=context["policies"],
            approval_executor=context["executor"],
            actor=AGENT,
        )

    budget_after_interruption = context["executor"].get_reservation_by_key(
        context["reservation"]["approval_budget_key"]
    )
    dispatch_after_interruption = context["policies"].get_reservation(
        reservation_id
    )
    assert budget_after_interruption.status == "committed"
    assert budget_after_interruption.actual_amount_minor == 184
    assert dispatch_after_interruption["status"] == "reserved"
    assert dispatch_after_interruption["provider_response_id"] == "resp_budget_ack_loss_123"

    # Reopen all durable ledgers and replay only local settlement; no provider call occurs.
    restarted_policies = ProviderDispatchPolicyLedger(context["database"])
    restarted_pricing = ProviderModelPricingLedger(context["database"])
    restarted_executor = ApprovalExecutor(ApprovalLedger(context["database"]))
    settled = restarted_pricing.settle_provider_response(
        reservation_id,
        dispatch_ledger=restarted_policies,
        approval_executor=restarted_executor,
        actor=AGENT,
    )

    assert settled["status"] == "settled"
    assert settled["actual_cost_vnd_minor"] == 184
    assert settled["provider_response_id"] == "resp_budget_ack_loss_123"
    budget_after_recovery = restarted_executor.get_reservation_by_key(
        context["reservation"]["approval_budget_key"]
    )
    assert budget_after_recovery.status == "committed"
    assert budget_after_recovery.actual_amount_minor == 184

    replayed = restarted_pricing.settle_provider_response(
        reservation_id,
        dispatch_ledger=restarted_policies,
        approval_executor=restarted_executor,
        actor=AGENT,
    )
    assert replayed["status"] == "settled"
    assert replayed["actual_cost_vnd_minor"] == 184

def test_full_deepseek_execution_uses_shared_reservation_receipt_and_vnd_settlement(tmp_path):
    import asyncio
    from types import SimpleNamespace

    from ai_company.openai_compatible_chat_adapter import OpenAICompatibleChatCompletionsAdapter
    from ai_company.openai_responses_adapter import (
        OpenAIResponsesAdapter,
        ProviderDispatchExecutionService,
    )

    context = setup_context(
        tmp_path,
        provider="deepseek",
        model="deepseek-chat",
        adapter_version="deepseek-chat-v1",
    )
    store = make_store(provider="deepseek")
    request_calls = []
    factory_calls = []

    class FakeCompletions:
        async def create(self, **kwargs):
            request_calls.append(kwargs)
            return SimpleNamespace(
                id="deepseek-response-12345678",
                model="deepseek-chat",
                choices=[
                    SimpleNamespace(
                        finish_reason="stop",
                        message=SimpleNamespace(
                            role="assistant",
                            content="A fully validated DeepSeek test response.",
                            tool_calls=None,
                            function_call=None,
                            refusal=None,
                        ),
                    )
                ],
                usage=SimpleNamespace(
                    prompt_tokens=800,
                    completion_tokens=120,
                    total_tokens=920,
                    prompt_cache_hit_tokens=100,
                    prompt_cache_miss_tokens=700,
                    prompt_tokens_details=SimpleNamespace(cached_tokens=100),
                    server_tool_use=SimpleNamespace(
                        tool_search=0,
                        tool_fetch=0,
                        tool_image_search=0,
                    ),
                ),
            )

    class FakeClient:
        chat = SimpleNamespace(completions=FakeCompletions())

        async def close(self):
            factory_calls.append({"closed": True})

    def client_factory(*, api_key, base_url, timeout, max_retries):
        factory_calls.append(
            {
                "api_key": api_key,
                "base_url": base_url,
                "timeout": timeout,
                "max_retries": max_retries,
            }
        )
        return FakeClient()

    service = ProviderDispatchExecutionService(
        policies=context["policies"],
        broker=make_broker(context, store),
        openai_adapter=OpenAIResponsesAdapter(network_enabled=False),
        pricing_ledger=context["pricing"],
        approval_executor=context["executor"],
        additional_adapters={
            "deepseek": OpenAICompatibleChatCompletionsAdapter(
                provider_name="deepseek",
                network_enabled=True,
                client_factory=client_factory,
            )
        },
    )

    receipt = asyncio.run(
        service.execute_provider(
            context["reservation"]["reservation_id"],
            authenticated_agent_id=AGENT,
        )
    )

    assert receipt.provider_name == "deepseek"
    assert receipt.model_name == "deepseek-chat"
    assert receipt.response_id == "deepseek-response-12345678"
    assert receipt.output_text == "A fully validated DeepSeek test response."
    assert receipt.input_tokens == 800
    assert receipt.output_tokens == 120
    assert receipt.cached_input_tokens == 100
    assert receipt.cache_write_30m_tokens == 0
    assert receipt.cache_write_12h_tokens == 0
    assert receipt.budget_status == "settled"
    assert receipt.metering_pending is False
    assert receipt.actual_cost_vnd_minor == 184
    assert len(request_calls) == 1
    assert request_calls[0]["model"] == "deepseek-chat"
    assert request_calls[0]["max_tokens"] == 500
    assert request_calls[0]["n"] == 1
    assert request_calls[0]["stream"] is False
    assert "tools" not in request_calls[0]
    assert factory_calls[0] == {
        "api_key": SECRET,
        "base_url": "https://api.deepseek.com",
        "timeout": 45.0,
        "max_retries": 0,
    }
    assert factory_calls[-1] == {"closed": True}

    reservation = context["policies"].get_reservation(
        context["reservation"]["reservation_id"]
    )
    assert reservation["provider_name"] == "deepseek"
    assert reservation["credential_issued"] is True
    assert reservation["provider_attempt_started"] is True
    assert reservation["provider_response_id"] == "deepseek-response-12345678"
    assert reservation["provider_usage_input_tokens"] == 800
    assert reservation["provider_usage_output_tokens"] == 120
    assert reservation["provider_usage_cached_input_tokens"] == 100
    assert reservation["status"] == "settled"
    assert reservation["actual_cost_vnd_minor"] == 184
    assert store._keyring.reads == 1


def test_deepseek_reservation_cannot_execute_without_registered_adapter_or_keyring_read(tmp_path):
    import asyncio

    from ai_company.openai_responses_adapter import (
        OpenAIResponsesAdapter,
        ProviderAdapterError,
        ProviderDispatchExecutionService,
    )

    context = setup_context(
        tmp_path,
        provider="deepseek",
        model="deepseek-chat",
        adapter_version="deepseek-chat-v1",
    )
    store = make_store(provider="deepseek")
    service = ProviderDispatchExecutionService(
        policies=context["policies"],
        broker=make_broker(context, store),
        openai_adapter=OpenAIResponsesAdapter(network_enabled=False),
        pricing_ledger=context["pricing"],
        approval_executor=context["executor"],
    )

    with pytest.raises(ProviderAdapterError, match="No credential was fetched"):
        asyncio.run(
            service.execute_provider(
                context["reservation"]["reservation_id"],
                authenticated_agent_id=AGENT,
            )
        )
    row = context["policies"].get_reservation(context["reservation"]["reservation_id"])
    assert row["credential_issued"] is False
    assert row["provider_attempt_started"] is False
    assert store._keyring.reads == 0

def test_full_groq_execution_uses_shared_reservation_receipt_and_vnd_settlement(tmp_path):
    import asyncio
    from types import SimpleNamespace

    from ai_company.openai_compatible_chat_adapter import OpenAICompatibleChatCompletionsAdapter
    from ai_company.openai_responses_adapter import (
        OpenAIResponsesAdapter,
        ProviderDispatchExecutionService,
    )

    context = setup_context(
        tmp_path,
        provider="groq",
        model="llama-3.1-8b-instant",
        adapter_version="groq-chat-v1",
    )
    store = make_store(provider="groq")
    request_calls = []
    factory_calls = []

    class FakeCompletions:
        async def create(self, **kwargs):
            request_calls.append(kwargs)
            return SimpleNamespace(
                id="chatcmpl-groq-response-12345678",
                model="llama-3.1-8b-instant",
                choices=[
                    SimpleNamespace(
                        finish_reason="stop",
                        message=SimpleNamespace(
                            role="assistant",
                            content="A fully validated Groq test response.",
                            tool_calls=None,
                            function_call=None,
                            refusal=None,
                        ),
                    )
                ],
                usage=SimpleNamespace(
                    prompt_tokens=800,
                    completion_tokens=120,
                    total_tokens=920,
                    prompt_tokens_details=SimpleNamespace(cached_tokens=100),
                    usage_breakdown=None,
                ),
            )

    class FakeClient:
        chat = SimpleNamespace(completions=FakeCompletions())

        async def close(self):
            factory_calls.append({"closed": True})

    def client_factory(*, api_key, base_url, timeout, max_retries):
        factory_calls.append(
            {
                "api_key": api_key,
                "base_url": base_url,
                "timeout": timeout,
                "max_retries": max_retries,
            }
        )
        return FakeClient()

    service = ProviderDispatchExecutionService(
        policies=context["policies"],
        broker=make_broker(context, store),
        openai_adapter=OpenAIResponsesAdapter(network_enabled=False),
        pricing_ledger=context["pricing"],
        approval_executor=context["executor"],
        additional_adapters={
            "groq": OpenAICompatibleChatCompletionsAdapter(
                provider_name="groq",
                network_enabled=True,
                client_factory=client_factory,
            )
        },
    )

    receipt = asyncio.run(
        service.execute_provider(
            context["reservation"]["reservation_id"],
            authenticated_agent_id=AGENT,
        )
    )

    assert receipt.provider_name == "groq"
    assert receipt.model_name == "llama-3.1-8b-instant"
    assert receipt.response_id == "chatcmpl-groq-response-12345678"
    assert receipt.output_text == "A fully validated Groq test response."
    assert receipt.input_tokens == 800
    assert receipt.output_tokens == 120
    assert receipt.cached_input_tokens == 100
    assert receipt.cache_write_30m_tokens == 0
    assert receipt.cache_write_12h_tokens == 0
    assert receipt.budget_status == "settled"
    assert receipt.metering_pending is False
    assert receipt.actual_cost_vnd_minor == 184
    assert len(request_calls) == 1
    assert request_calls[0]["model"] == "llama-3.1-8b-instant"
    assert request_calls[0]["max_completion_tokens"] == 500
    assert "max_tokens" not in request_calls[0]
    assert request_calls[0]["n"] == 1
    assert request_calls[0]["stream"] is False
    assert "tools" not in request_calls[0]
    assert factory_calls[0] == {
        "api_key": SECRET,
        "base_url": "https://api.groq.com/openai/v1",
        "timeout": 45.0,
        "max_retries": 0,
    }
    assert factory_calls[-1] == {"closed": True}

    reservation = context["policies"].get_reservation(
        context["reservation"]["reservation_id"]
    )
    assert reservation["provider_name"] == "groq"
    assert reservation["credential_issued"] is True
    assert reservation["provider_attempt_started"] is True
    assert reservation["provider_response_id"] == "chatcmpl-groq-response-12345678"
    assert reservation["provider_usage_input_tokens"] == 800
    assert reservation["provider_usage_output_tokens"] == 120
    assert reservation["provider_usage_cached_input_tokens"] == 100
    assert reservation["status"] == "settled"
    assert reservation["actual_cost_vnd_minor"] == 184
    assert store._keyring.reads == 1


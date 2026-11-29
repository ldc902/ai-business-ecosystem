from __future__ import annotations

import asyncio
import sys
from types import SimpleNamespace

import pytest

from ai_company.config import ProviderConfig
from ai_company.llm.contracts import ProviderError, TokenUsage, openai_client_request_id
from ai_company.llm.data_sharing import DataSharePermit, payload_fingerprint
from ai_company.llm.spend import SpendReservation
from ai_company.providers import LLMGateway

from ai_company.llm.review_sharing import (
    BusinessReviewSharingAdmin,
    BusinessReviewSharingExecutor,
    BusinessReviewSharingLedger,
)
from ai_company.llm.spend_ledger import (
    ProviderSpendAdmin,
    ProviderSpendExecutor,
    ProviderSpendLedger,
)

TASK = "123e4567-e89b-12d3-a456-426614174000"


class FakeSpendGate:
    def __init__(self):
        self.reservations = []
        self.requests = []
        self.settlements = []
        self.settlement_request_ids = []
        self.dispatch_claims = []
        self.cancellations = []

    def reserve(self, provider, model, request, task_id, idempotency_key):
        self.requests.append(request)
        reservation = SpendReservation(
            reservation_id=f"reservation-{len(self.reservations) + 1}",
            provider=provider,
            model=model,
            task_id=task_id,
            idempotency_key=idempotency_key,
            max_cost_micro_usd=100000,
        )
        self.reservations.append(reservation)
        return reservation

    def mark_dispatched(self, reservation):
        self.dispatch_claims.append(reservation)
        return True

    def settle(self, reservation, usage, *, provider_request_id=None):
        self.settlements.append((reservation, usage))
        self.settlement_request_ids.append(provider_request_id)

    def cancel_unsent(self, reservation, reason_code):
        self.cancellations.append((reservation, reason_code))
        return True


class FakeReviewGate:
    def __init__(self):
        self.roles = []

    def authorize(self, provider, model, request, task_id, *, role=None):
        digest, size = payload_fingerprint(request.system_prompt, request.user_prompt)
        self.roles.append((role, provider, model, task_id, digest))
        return DataSharePermit(
            grant_id="review-grant-1",
            task_id=task_id,
            provider=provider,
            model=model,
            payload_sha256=digest,
            payload_bytes=size,
            use_number=len(self.roles),
            authorized_at="2026-11-29T01:00:00+00:00",
        )


class FakeAsyncOpenAI:
    instances = []
    next_usage = {
        "prompt_tokens": 20,
        "completion_tokens": 10,
        "total_tokens": 30,
        "prompt_tokens_details": {"cached_tokens": 5},
        "completion_tokens_details": {"reasoning_tokens": 2},
    }
    next_content = "provider answer"
    next_model = "openai-test-model"
    next_service_tier = "default"

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.calls = []
        self.closed = False
        self.chat = SimpleNamespace(
            completions=SimpleNamespace(create=self.create_completion)
        )
        type(self).instances.append(self)

    async def create_completion(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(
            id="chatcmpl-test-1",
            model=type(self).next_model,
            service_tier=type(self).next_service_tier,
            choices=[
                SimpleNamespace(message=SimpleNamespace(content=type(self).next_content))
            ],
            usage=type(self).next_usage,
            x_groq=(
                {"id": "req_groq_test_001"}
                if type(self).next_model == "groq-test-model"
                else None
            ),
        )

    async def close(self):
        self.closed = True


def provider_config(name="openai"):
    approved_base_urls = {
        "openai": "https://api.openai.com/v1",
        "deepseek": "https://api.deepseek.com",
        "groq": "https://api.groq.com/openai/v1",
    }
    try:
        base_url = approved_base_urls[name]
    except KeyError:
        raise ValueError("Unsupported fake provider name") from None
    return ProviderConfig(
        name=name,
        base_url=base_url,
        api_key="unit-test-secret-not-real",
        model=f"{name}-test-model",
    )


def reset_provider_fake():
    FakeAsyncOpenAI.instances = []
    FakeAsyncOpenAI.next_usage = {
        "prompt_tokens": 20,
        "completion_tokens": 10,
        "total_tokens": 30,
        "prompt_tokens_details": {"cached_tokens": 5},
        "completion_tokens_details": {"reasoning_tokens": 2},
    }
    FakeAsyncOpenAI.next_content = "provider answer"
    FakeAsyncOpenAI.next_model = "openai-test-model"
    FakeAsyncOpenAI.next_service_tier = "default"


def install_fake_sdk(monkeypatch):
    monkeypatch.setitem(
        sys.modules,
        "openai",
        SimpleNamespace(AsyncOpenAI=FakeAsyncOpenAI),
    )


def test_live_gateway_reserves_and_authorizes_before_chat_then_settles_normalized_usage(monkeypatch):
    reset_provider_fake()
    install_fake_sdk(monkeypatch)
    spend = FakeSpendGate()
    sharing = FakeReviewGate()
    gateway = LLMGateway(
        {"openai": provider_config()},
        demo_mode=False,
        spend_gate=spend,
        data_sharing_gate=sharing,
        spend_project_id="project_alpha",
    )

    result = asyncio.run(
        gateway.complete(
            "openai", "research", "system instructions", "public task", 256,
            task_id=TASK,
        )
    )

    assert len(spend.reservations) == 1
    assert spend.requests[0].project_id == "project_alpha"
    assert sharing.roles[0][:4] == ("research", "openai", "openai-test-model", TASK)
    assert len(FakeAsyncOpenAI.instances) == 1
    call = FakeAsyncOpenAI.instances[0].calls[0]
    assert call["model"] == "openai-test-model"
    assert call["max_completion_tokens"] == 256
    assert call["service_tier"] == "default"
    assert call["extra_headers"] == {
        "X-Client-Request-Id": openai_client_request_id(
            spend.reservations[0].reservation_id
        )
    }
    assert spend.settlement_request_ids == ["chatcmpl-test-1"]
    assert spend.settlements[0][1] == TokenUsage(
        input_tokens=20,
        output_tokens=10,
        total_tokens=30,
        cached_input_tokens=5,
        reasoning_output_tokens=2,
    )
    assert result.text == "provider answer"
    assert result.prompt_tokens == 20
    assert result.completion_tokens == 10


def test_all_supported_gateway_routes_share_spend_and_review_sharing_gates(monkeypatch):
    reset_provider_fake()
    install_fake_sdk(monkeypatch)
    routes = (
        ("openai", "research"),
        ("deepseek", "strategy"),
        ("groq", "critic"),
    )
    spend = FakeSpendGate()
    # The DeepSeek route must freeze its peak/off-peak pricing snapshot at dispatch.
    # The fake confirms that boundary without consulting a clock or external service.
    spend.mark_dispatched = lambda reservation: True
    sharing = FakeReviewGate()
    gateway = LLMGateway(
        {name: provider_config(name) for name, _role in routes},
        demo_mode=False,
        spend_gate=spend,
        data_sharing_gate=sharing,
    )

    results = []
    for provider_name, role in routes:
        FakeAsyncOpenAI.next_model = f"{provider_name}-test-model"
        FakeAsyncOpenAI.next_usage = {
            "prompt_tokens": 20,
            "completion_tokens": 10,
            "total_tokens": 30,
            "prompt_tokens_details": {"cached_tokens": 5},
            "completion_tokens_details": {"reasoning_tokens": 2},
        }
        if provider_name == "deepseek":
            # DeepSeek requires explicit cache-hit and cache-miss usage counters.
            FakeAsyncOpenAI.next_usage.update(
                {
                    "prompt_cache_hit_tokens": 5,
                    "prompt_cache_miss_tokens": 15,
                }
            )
        results.append(
            asyncio.run(
                gateway.complete(
                    provider_name, role, "system instructions", "public task", 256,
                    task_id=TASK,
                )
            )
        )

    assert [item.provider for item in results] == ["openai", "deepseek", "groq"]
    assert [item.model for item in results] == [
        "openai-test-model", "deepseek-test-model", "groq-test-model"
    ]
    assert len(spend.reservations) == 3
    assert [item.provider for item in spend.reservations] == [
        "openai", "deepseek", "groq"
    ]
    assert len(sharing.roles) == 3
    assert [item[:4] for item in sharing.roles] == [
        ("research", "openai", "openai-test-model", TASK),
        ("strategy", "deepseek", "deepseek-test-model", TASK),
        ("critic", "groq", "groq-test-model", TASK),
    ]
    assert len(FakeAsyncOpenAI.instances) == 3
    for (provider_name, _role), client in zip(routes, FakeAsyncOpenAI.instances):
        call = client.calls[0]
        expected_token_limit = (
            "max_tokens" if provider_name == "deepseek" else "max_completion_tokens"
        )
        assert call["model"] == f"{provider_name}-test-model"
        assert call[expected_token_limit] == 256
        if provider_name == "openai":
            assert call["service_tier"] == "default"
            assert call["extra_headers"] == {
                "X-Client-Request-Id": openai_client_request_id(
                    next(
                        reservation.reservation_id
                        for reservation in spend.reservations
                        if reservation.provider == "openai"
                    )
                )
            }
        else:
            assert "service_tier" not in call
            assert "extra_headers" not in call

    expected_usage = TokenUsage(
        input_tokens=20,
        output_tokens=10,
        total_tokens=30,
        cached_input_tokens=5,
        reasoning_output_tokens=2,
    )
    assert len(spend.settlements) == 3
    assert spend.settlement_request_ids == ["chatcmpl-test-1"] * 3
    assert all(item[1] == expected_usage for item in spend.settlements)
    assert spend.settlement_request_ids == [
        "chatcmpl-test-1",
        "chatcmpl-test-1",
        "req_groq_test_001",
    ]
    asyncio.run(gateway.close())


def test_deepseek_gateway_requires_dispatch_pricing_capability_before_provider_call(monkeypatch):
    reset_provider_fake()
    install_fake_sdk(monkeypatch)
    FakeAsyncOpenAI.next_model = "deepseek-test-model"
    spend = FakeSpendGate()
    gateway = LLMGateway(
        {"deepseek": provider_config("deepseek")},
        demo_mode=False,
        spend_gate=spend,
        data_sharing_gate=FakeReviewGate(),
    )

    with pytest.raises(ProviderError) as captured:
        asyncio.run(
            gateway.complete(
                "deepseek", "research", "system instructions", "public task", 256,
                task_id=TASK,
            )
        )

    assert captured.value.code == "dynamic_pricing_dispatch_not_supported"
    assert len(spend.reservations) == 1
    assert len(spend.cancellations) == 1
    assert FakeAsyncOpenAI.instances == []


def test_deepseek_gateway_requires_dispatch_hook_to_confirm_snapshot(monkeypatch):
    reset_provider_fake()
    install_fake_sdk(monkeypatch)
    FakeAsyncOpenAI.next_model = "deepseek-test-model"
    spend = FakeSpendGate()
    spend.mark_dispatched = lambda reservation: None
    gateway = LLMGateway(
        {"deepseek": provider_config("deepseek")},
        demo_mode=False,
        spend_gate=spend,
        data_sharing_gate=FakeReviewGate(),
    )

    with pytest.raises(ProviderError) as captured:
        asyncio.run(
            gateway.complete(
                "deepseek", "research", "system instructions", "public task", 256,
                task_id=TASK,
            )
        )

    assert captured.value.code == "pricing_dispatch_unconfirmed"
    assert len(spend.reservations) == 1
    assert spend.cancellations[0][1] == "pricing_dispatch_unconfirmed"
    assert FakeAsyncOpenAI.instances == []


def test_live_gateway_rejects_calls_without_task_id_before_initializing_provider(monkeypatch):
    reset_provider_fake()
    install_fake_sdk(monkeypatch)
    gateway = LLMGateway({"openai": provider_config()}, demo_mode=False)

    with pytest.raises(ProviderError) as captured:
        asyncio.run(
            gateway.complete(
                "openai", "research", "system instructions", "public task", 256
            )
        )

    assert captured.value.code == "review_task_id_required"
    assert FakeAsyncOpenAI.instances == []


def test_default_live_gateway_spend_gate_denies_before_provider_client_creation(monkeypatch):
    reset_provider_fake()
    install_fake_sdk(monkeypatch)
    gateway = LLMGateway({"openai": provider_config()}, demo_mode=False)

    with pytest.raises(ProviderError) as captured:
        asyncio.run(
            gateway.complete(
                "openai", "research", "system instructions", "public task", 256,
                task_id=TASK,
            )
        )

    assert captured.value.code == "paid_usage_not_authorized"
    assert FakeAsyncOpenAI.instances == []


def test_missing_usage_after_provider_dispatch_retains_reservation_for_reconciliation(monkeypatch):
    reset_provider_fake()
    install_fake_sdk(monkeypatch)
    FakeAsyncOpenAI.next_usage = None
    spend = FakeSpendGate()
    sharing = FakeReviewGate()
    gateway = LLMGateway(
        {"openai": provider_config()},
        demo_mode=False,
        spend_gate=spend,
        data_sharing_gate=sharing,
    )

    with pytest.raises(ProviderError) as captured:
        asyncio.run(
            gateway.complete(
                "openai", "research", "system instructions", "public task", 256,
                task_id=TASK,
            )
        )

    assert captured.value.code == "request_failed" or captured.value.code == "usage_unrecognized"
    assert len(FakeAsyncOpenAI.instances) == 1
    assert len(spend.reservations) == 1
    assert spend.settlements == []
    assert spend.cancellations == []



def test_provider_model_identity_mismatch_retains_reservation_for_reconciliation(monkeypatch):
    reset_provider_fake()
    install_fake_sdk(monkeypatch)
    FakeAsyncOpenAI.next_model = "openai-unreviewed-alias"
    spend = FakeSpendGate()
    sharing = FakeReviewGate()
    gateway = LLMGateway(
        {"openai": provider_config()},
        demo_mode=False,
        spend_gate=spend,
        data_sharing_gate=sharing,
    )

    with pytest.raises(ProviderError) as captured:
        asyncio.run(
            gateway.complete(
                "openai", "research", "system instructions", "public task", 256,
                task_id=TASK,
            )
        )

    assert captured.value.code == "response_model_mismatch"
    assert len(spend.reservations) == 1
    assert spend.settlements == []
    assert spend.cancellations == []

def test_demo_gateway_never_constructs_live_provider_client(monkeypatch):
    reset_provider_fake()
    install_fake_sdk(monkeypatch)
    gateway = LLMGateway({"openai": provider_config()}, demo_mode=True)

    result = asyncio.run(
        gateway.complete("openai", "research", "system", "task", 256, task_id=TASK)
    )

    assert result.demo is True
    assert FakeAsyncOpenAI.instances == []


def test_live_gateway_settles_real_sqlite_spend_and_consumes_real_review_grant(
    tmp_path, monkeypatch
):
    from datetime import datetime, timedelta, timezone

    reset_provider_fake()
    install_fake_sdk(monkeypatch)
    database = str(tmp_path / "governed-gateway.sqlite3")
    now = datetime.now(timezone.utc)

    spend_ledger = ProviderSpendLedger(database)
    spend_admin = ProviderSpendAdmin(spend_ledger)
    spend_admin.add_rate_card(
        provider="openai",
        model="openai-test-model",
        version=1,
        input_micro_usd_per_million=1000000,
        cached_input_micro_usd_per_million=100000,
        cache_write_micro_usd_per_million=2500000,
        cache_write_30m_micro_usd_per_million=1250000,
        cache_write_12h_micro_usd_per_million=2500000,
        output_micro_usd_per_million=2000000,
        pricing_source_url="https://openai.com/api/pricing/",
        pricing_review_reference="gateway-integration-review-001",
        pricing_reviewed_by="test-owner",
        valid_from=now - timedelta(minutes=1),
        expires_at=now + timedelta(days=7),
        created_by="test-owner",
        now=now,
    )
    for period, amount in (
        ("per_call", 100000),
        ("daily", 1000000),
        ("monthly", 5000000),
    ):
        spend_admin.set_limit(
            scope_type="global", scope_key="global", period=period,
            limit_micro_usd=amount, configured_by="test-owner", now=now,
        )
    for period in ("daily", "monthly"):
        spend_admin.set_limit(
            scope_type="provider", scope_key="openai", period=period,
            limit_micro_usd=1000000, configured_by="test-owner", now=now,
        )
    for period in ("daily", "monthly"):
        spend_admin.set_limit(
            scope_type="model", scope_key="openai|openai-test-model", period=period,
            limit_micro_usd=1000000, configured_by="test-owner", now=now,
        )
    for period, amount in (("per_call", 100000), ("daily", 1000000), ("monthly", 5000000)):
        spend_admin.set_limit(
            scope_type="project", scope_key="ai-business-ecosystem", period=period,
            limit_micro_usd=amount, configured_by="test-owner", now=now,
        )
    spend_admin.set_limit(
        scope_type="task", scope_key=TASK, period="per_task",
        limit_micro_usd=100000, configured_by="test-owner", now=now,
    )

    share_ledger = BusinessReviewSharingLedger(database)
    share_admin = BusinessReviewSharingAdmin(share_ledger)
    share_admin.create_review_grant(
        task_id=TASK,
        routes={
            role: {"provider": "openai", "model": "openai-test-model"}
            for role in ("research", "strategy", "critic", "executive")
        },
        data_scope="public_business_information",
        max_payload_bytes=100000,
        expires_at=now + timedelta(minutes=30),
        approved_by="request-consent",
        approval_reference="review-consent-gateway-001",
        now=now,
    )

    gateway = LLMGateway(
        {"openai": provider_config()},
        demo_mode=False,
        spend_gate=ProviderSpendExecutor(spend_ledger),
        data_sharing_gate=BusinessReviewSharingExecutor(share_ledger),
        spend_project_id="ai-business-ecosystem",
    )
    result = asyncio.run(
        gateway.complete(
            "openai", "research", "system instructions", "public task", 256,
            task_id=TASK,
        )
    )

    summary = spend_admin.usage_summary()
    grant = share_admin.get_grant(TASK)
    assert result.text == "provider answer"
    assert summary["committed_count"] == 1
    assert summary["unresolved_count"] == 0
    assert summary["committed_micro_usd"] > 0
    with spend_ledger._connect() as connection:
        project_ids = connection.execute(
            "SELECT project_id FROM provider_spend_reservations"
        ).fetchall()
    assert len(project_ids) == 1 and project_ids[0]["project_id"] == "ai-business-ecosystem"
    assert grant["use_count"] == 1
    events = share_admin.list_events()
    assert any(event["event_type"] == "review_prompt_authorized" for event in events)


def test_openai_non_default_actual_service_tier_retains_spend_and_review_grants(
    monkeypatch,
):
    reset_provider_fake()
    install_fake_sdk(monkeypatch)
    FakeAsyncOpenAI.next_service_tier = "priority"
    spend = FakeSpendGate()
    sharing = FakeReviewGate()
    gateway = LLMGateway(
        {"openai": provider_config()},
        demo_mode=False,
        spend_gate=spend,
        data_sharing_gate=sharing,
    )

    with pytest.raises(ProviderError) as captured:
        asyncio.run(
            gateway.complete(
                "openai", "research", "system instructions", "public task", 256,
                task_id=TASK,
            )
        )

    assert captured.value.code == "service_tier_mismatch"
    assert len(FakeAsyncOpenAI.instances) == 1
    assert FakeAsyncOpenAI.instances[0].calls[0]["service_tier"] == "default"
    assert len(spend.reservations) == 1
    assert spend.settlements == []
    assert spend.cancellations == []
    assert len(sharing.roles) == 1

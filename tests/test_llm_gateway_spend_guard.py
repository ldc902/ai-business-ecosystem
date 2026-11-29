from __future__ import annotations

import asyncio
import sys
from types import SimpleNamespace

import pytest

from ai_company.config import ProviderConfig
from ai_company.llm.contracts import ProviderError, TokenUsage
from ai_company.llm.data_sharing import DataSharePermit, payload_fingerprint
from ai_company.llm.spend import SpendReservation
from ai_company.providers import LLMGateway


TASK = "123e4567-e89b-12d3-a456-426614174000"


class FakeSpendGate:
    def __init__(self):
        self.reservations = []
        self.settlements = []
        self.cancellations = []

    def reserve(self, provider, model, request, task_id, idempotency_key):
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

    def settle(self, reservation, usage):
        self.settlements.append((reservation, usage))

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
            choices=[
                SimpleNamespace(message=SimpleNamespace(content=type(self).next_content))
            ],
            usage=type(self).next_usage,
        )

    async def close(self):
        self.closed = True


def provider_config(name="openai"):
    return ProviderConfig(
        name=name,
        base_url=f"https://{name}.example/v1",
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
    )

    result = asyncio.run(
        gateway.complete(
            "openai", "research", "system instructions", "public task", 256,
            task_id=TASK,
        )
    )

    assert len(spend.reservations) == 1
    assert sharing.roles[0][:4] == ("research", "openai", "openai-test-model", TASK)
    assert len(FakeAsyncOpenAI.instances) == 1
    call = FakeAsyncOpenAI.instances[0].calls[0]
    assert call["model"] == "openai-test-model"
    assert call["max_completion_tokens"] == 256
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


def test_demo_gateway_never_constructs_live_provider_client(monkeypatch):
    reset_provider_fake()
    install_fake_sdk(monkeypatch)
    gateway = LLMGateway({"openai": provider_config()}, demo_mode=True)

    result = asyncio.run(
        gateway.complete("openai", "research", "system", "task", 256, task_id=TASK)
    )

    assert result.demo is True
    assert FakeAsyncOpenAI.instances == []

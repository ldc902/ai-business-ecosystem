from __future__ import annotations

import asyncio

import pytest

from ai_company.llm.contracts import (
    GenerationRequest,
    GenerationResponse,
    ProviderError,
    TokenUsage,
)
from ai_company.llm.spend import SpendGuardedProvider, SpendReservation


class FakeProvider:
    provider_name = "openai"
    configured_model = "test-model"

    def __init__(self, result=None, error=None):
        self.result = result or GenerationResponse(
            provider="openai",
            model="test-model",
            text="ok",
            usage=TokenUsage(input_tokens=40, output_tokens=12, total_tokens=52),
        )
        self.error = error
        self.calls = 0
        self.closed = False

    async def generate(self, request):
        self.calls += 1
        if self.error:
            raise self.error
        return self.result

    async def close(self):
        self.closed = True


class FakeSpendGate:
    def __init__(self, *, fail_settle=False):
        self.reservations = []
        self.settlements = []
        self.fail_settle = fail_settle

    def reserve(self, provider, model, request, task_id, idempotency_key):
        reservation = SpendReservation(
            reservation_id="reservation-1",
            provider=provider,
            model=model,
            task_id=task_id,
            idempotency_key=idempotency_key,
            max_cost_micro_usd=100,
        )
        self.reservations.append(reservation)
        return reservation

    def settle(self, reservation, usage):
        if self.fail_settle:
            raise RuntimeError("private cost ledger metadata")
        self.settlements.append((reservation, usage))


def request():
    return GenerationRequest("system", "task", 128)


def run(guarded, key):
    return asyncio.run(
        guarded.generate(request(), task_id="task_dev_review", idempotency_key=key)
    )


def test_default_gate_blocks_paid_call_before_provider_is_contacted():
    provider = FakeProvider()
    guarded = SpendGuardedProvider(provider)

    with pytest.raises(ProviderError) as exc:
        run(guarded, "dev-task-1")

    assert exc.value.code == "paid_usage_not_authorized"
    assert provider.calls == 0


def test_reserved_call_settles_actual_token_usage_and_binds_task_identity():
    provider = FakeProvider()
    gate = FakeSpendGate()
    guarded = SpendGuardedProvider(provider, gate)

    response = run(guarded, "dev-task-2")

    assert response.text == "ok"
    assert len(gate.reservations) == 1
    assert gate.reservations[0].task_id == "task_dev_review"
    assert len(gate.settlements) == 1
    assert gate.settlements[0][1] == response.usage


def test_uncertain_provider_failure_does_not_release_or_retry_reservation():
    provider = FakeProvider(error=ProviderError("openai", "request_failed", "TimeoutError"))
    gate = FakeSpendGate()
    guarded = SpendGuardedProvider(provider, gate)

    with pytest.raises(ProviderError):
        run(guarded, "dev-task-3")

    assert provider.calls == 1
    assert len(gate.reservations) == 1
    assert gate.settlements == []


def test_settlement_failure_is_sanitized_and_does_not_retry_provider_call():
    provider = FakeProvider()
    gate = FakeSpendGate(fail_settle=True)
    guarded = SpendGuardedProvider(provider, gate)

    with pytest.raises(ProviderError) as exc:
        run(guarded, "dev-task-4")

    assert exc.value.code == "usage_settlement_failed"
    assert "private cost ledger metadata" not in str(exc.value)
    assert provider.calls == 1


def test_actual_provider_model_must_match_the_reserved_rate_card_identity():
    mismatched = GenerationResponse(
        provider="openai",
        model="different-model",
        text="ok",
        usage=TokenUsage(input_tokens=1, output_tokens=1, total_tokens=2),
    )
    provider = FakeProvider(result=mismatched)
    gate = FakeSpendGate()
    guarded = SpendGuardedProvider(provider, gate)

    with pytest.raises(ProviderError) as exc:
        run(guarded, "dev-task-5")

    assert exc.value.code == "reservation_identity_mismatch"
    assert gate.settlements == []


def test_model_not_allowlisted_is_rejected_before_spending_reservation():
    provider = FakeProvider()
    gate = FakeSpendGate()
    guarded = SpendGuardedProvider(provider, gate)
    request_with_override = GenerationRequest("system", "task", 128, model="another-model")

    with pytest.raises(ProviderError) as exc:
        asyncio.run(
            guarded.generate(
                request_with_override,
                task_id="task_dev_review",
                idempotency_key="dev-task-6",
            )
        )

    assert exc.value.code == "model_not_allowlisted"
    assert provider.calls == 0
    assert gate.reservations == []


def test_invalid_reservation_identity_blocks_provider_call():
    class WrongReservationGate(FakeSpendGate):
        def reserve(self, provider, model, request, task_id, idempotency_key):
            return SpendReservation(
                reservation_id="wrong",
                provider="other-provider",
                model=model,
                task_id=task_id,
                idempotency_key=idempotency_key,
                max_cost_micro_usd=1,
            )

    provider = FakeProvider()
    guarded = SpendGuardedProvider(provider, WrongReservationGate())
    with pytest.raises(ProviderError) as exc:
        run(guarded, "dev-task-7")

    assert exc.value.code == "invalid_spend_reservation"
    assert provider.calls == 0


def test_task_id_is_required_and_validated_before_reservation():
    provider = FakeProvider()
    gate = FakeSpendGate()
    guarded = SpendGuardedProvider(provider, gate)

    with pytest.raises(TypeError):
        asyncio.run(guarded.generate(request(), idempotency_key="dev-task-8"))
    with pytest.raises(ValueError):
        asyncio.run(
            guarded.generate(
                request(), task_id="../outside", idempotency_key="dev-task-8"
            )
        )
    assert provider.calls == 0
    assert gate.reservations == []

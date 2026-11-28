from __future__ import annotations

import asyncio

import pytest

from ai_company.llm.contracts import (
    GenerationRequest,
    GenerationResponse,
    ProviderError,
    TokenUsage,
)
from ai_company.llm.data_sharing import DataSharePermit, payload_fingerprint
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
    def __init__(self, *, fail_settle=False, fail_cancel=False):
        self.reservations = []
        self.settlements = []
        self.cancelled = []
        self.fail_settle = fail_settle
        self.fail_cancel = fail_cancel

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

    def cancel_unsent(self, reservation, reason_code):
        if self.fail_cancel:
            raise RuntimeError("private cancellation ledger details")
        self.cancelled.append((reservation, reason_code))
        return True


class FakeDataSharingGate:
    def __init__(self, *, mismatched=False, fail=False):
        self.authorizations = []
        self.mismatched = mismatched
        self.fail = fail

    def authorize(self, provider, model, request, task_id):
        if self.fail:
            raise RuntimeError("private data-sharing ledger details")
        digest, size = payload_fingerprint(request.system_prompt, request.user_prompt)
        if self.mismatched:
            digest = "0" * 64
        permit = DataSharePermit(
            grant_id="grant-1",
            task_id=task_id,
            provider=provider,
            model=model,
            payload_sha256=digest,
            payload_bytes=size,
            use_number=1,
            authorized_at="2026-11-29T01:00:00+00:00",
        )
        self.authorizations.append(permit)
        return permit


def request():
    return GenerationRequest("system", "task", 128)


def run(guarded, key):
    return asyncio.run(
        guarded.generate(request(), task_id="task_dev_review", idempotency_key=key)
    )


def test_default_spend_gate_blocks_paid_call_before_provider_or_data_gate_is_contacted():
    provider = FakeProvider()
    data_gate = FakeDataSharingGate()
    guarded = SpendGuardedProvider(provider, data_sharing_gate=data_gate)

    with pytest.raises(ProviderError) as exc:
        run(guarded, "dev-task-1")

    assert exc.value.code == "paid_usage_not_authorized"
    assert provider.calls == 0
    assert data_gate.authorizations == []


def test_reserved_call_requires_data_grant_and_settles_actual_token_usage():
    provider = FakeProvider()
    spend_gate = FakeSpendGate()
    share_gate = FakeDataSharingGate()
    guarded = SpendGuardedProvider(provider, spend_gate, share_gate)

    response = run(guarded, "dev-task-2")

    assert response.text == "ok"
    assert len(spend_gate.reservations) == 1
    assert spend_gate.reservations[0].task_id == "task_dev_review"
    assert len(share_gate.authorizations) == 1
    assert len(spend_gate.settlements) == 1
    assert spend_gate.settlements[0][1] == response.usage


def test_missing_data_share_grant_cancels_spend_hold_before_provider_is_called():
    provider = FakeProvider()
    spend_gate = FakeSpendGate()
    guarded = SpendGuardedProvider(provider, spend_gate)

    with pytest.raises(ProviderError) as exc:
        run(guarded, "dev-task-3")

    assert exc.value.code == "data_sharing_not_authorized"
    assert provider.calls == 0
    assert len(spend_gate.reservations) == 1
    assert spend_gate.cancelled[0][1] == "data_sharing_not_authorized"
    assert spend_gate.settlements == []


def test_mismatched_data_share_permit_cancels_spend_hold_before_provider_call():
    provider = FakeProvider()
    spend_gate = FakeSpendGate()
    share_gate = FakeDataSharingGate(mismatched=True)
    guarded = SpendGuardedProvider(provider, spend_gate, share_gate)

    with pytest.raises(ProviderError) as exc:
        run(guarded, "dev-task-4")

    assert exc.value.code == "data_sharing_not_authorized"
    assert provider.calls == 0
    assert spend_gate.cancelled[0][1] == "data_sharing_not_authorized"


def test_data_share_ledger_error_is_sanitized_and_spend_hold_is_released():
    provider = FakeProvider()
    spend_gate = FakeSpendGate()
    share_gate = FakeDataSharingGate(fail=True)
    guarded = SpendGuardedProvider(provider, spend_gate, share_gate)

    with pytest.raises(ProviderError) as exc:
        run(guarded, "dev-task-5")

    assert exc.value.code == "data_sharing_authorization_failed"
    assert "private data-sharing ledger details" not in str(exc.value)
    assert provider.calls == 0
    assert spend_gate.cancelled[0][1] == "data_sharing_check_failed"


def test_pre_send_reservation_cancellation_failure_is_reported_as_reconciliation_required():
    provider = FakeProvider()
    spend_gate = FakeSpendGate(fail_cancel=True)
    guarded = SpendGuardedProvider(provider, spend_gate)

    with pytest.raises(ProviderError) as exc:
        run(guarded, "dev-task-6")

    assert exc.value.code == "pre_send_reservation_reconciliation_required"
    assert provider.calls == 0


def test_uncertain_provider_failure_does_not_release_or_retry_reservation():
    provider = FakeProvider(error=ProviderError("openai", "request_failed", "TimeoutError"))
    spend_gate = FakeSpendGate()
    guarded = SpendGuardedProvider(provider, spend_gate, FakeDataSharingGate())

    with pytest.raises(ProviderError):
        run(guarded, "dev-task-7")

    assert provider.calls == 1
    assert len(spend_gate.reservations) == 1
    assert spend_gate.cancelled == []
    assert spend_gate.settlements == []


def test_settlement_failure_is_sanitized_and_does_not_retry_provider_call():
    provider = FakeProvider()
    spend_gate = FakeSpendGate(fail_settle=True)
    guarded = SpendGuardedProvider(provider, spend_gate, FakeDataSharingGate())

    with pytest.raises(ProviderError) as exc:
        run(guarded, "dev-task-8")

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
    spend_gate = FakeSpendGate()
    guarded = SpendGuardedProvider(provider, spend_gate, FakeDataSharingGate())

    with pytest.raises(ProviderError) as exc:
        run(guarded, "dev-task-9")

    assert exc.value.code == "reservation_identity_mismatch"
    assert spend_gate.settlements == []


def test_model_not_allowlisted_is_rejected_before_spending_reservation():
    provider = FakeProvider()
    spend_gate = FakeSpendGate()
    guarded = SpendGuardedProvider(provider, spend_gate, FakeDataSharingGate())
    request_with_override = GenerationRequest("system", "task", 128, model="another-model")

    with pytest.raises(ProviderError) as exc:
        asyncio.run(
            guarded.generate(
                request_with_override,
                task_id="task_dev_review",
                idempotency_key="dev-task-10",
            )
        )

    assert exc.value.code == "model_not_allowlisted"
    assert provider.calls == 0
    assert spend_gate.reservations == []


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
    guarded = SpendGuardedProvider(
        provider,
        WrongReservationGate(),
        FakeDataSharingGate(),
    )
    with pytest.raises(ProviderError) as exc:
        run(guarded, "dev-task-11")

    assert exc.value.code == "invalid_spend_reservation"
    assert provider.calls == 0


def test_task_id_is_required_and_validated_before_reservation():
    provider = FakeProvider()
    spend_gate = FakeSpendGate()
    guarded = SpendGuardedProvider(provider, spend_gate, FakeDataSharingGate())

    with pytest.raises(TypeError):
        asyncio.run(guarded.generate(request(), idempotency_key="dev-task-12"))
    with pytest.raises(ValueError):
        asyncio.run(
            guarded.generate(
                request(), task_id="../outside", idempotency_key="dev-task-12"
            )
        )
    assert provider.calls == 0
    assert spend_gate.reservations == []

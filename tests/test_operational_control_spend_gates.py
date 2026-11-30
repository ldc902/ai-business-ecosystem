from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from ai_company.llm.contracts import GenerationRequest, GenerationResponse, ProviderError, TokenUsage
from ai_company.llm.data_sharing import DataSharePermit, payload_fingerprint
from ai_company.llm.spend import ProviderSpendPaused, SpendGuardedProvider
from ai_company.llm.spend_ledger import ProviderSpendAdmin, ProviderSpendExecutor, ProviderSpendLedger
from ai_company.operational_controls import OperationalControlLedger

NOW = datetime.now(timezone.utc)
MODEL = "unit-test-model"


def setup_ledger(tmp_path):
    path = str(tmp_path / "spend.sqlite3")
    controls = OperationalControlLedger(path)
    ledger = ProviderSpendLedger(path, enforce_operational_controls=True)
    admin = ProviderSpendAdmin(ledger)
    admin.add_rate_card(
        provider="openai", model=MODEL, version=1,
        input_micro_usd_per_million=1_000_000,
        cached_input_micro_usd_per_million=100_000,
        cache_write_micro_usd_per_million=2_500_000,
        cache_write_30m_micro_usd_per_million=1_250_000,
        cache_write_12h_micro_usd_per_million=2_500_000,
        output_micro_usd_per_million=2_000_000,
        pricing_source_url="https://openai.com/api/pricing/",
        pricing_review_reference="pricing-review-2026-001",
        pricing_reviewed_by="configured-owner",
        valid_from=NOW - timedelta(minutes=1), expires_at=NOW + timedelta(days=30),
        created_by="owner-control-plane", now=NOW,
    )
    limits = [
        ("global", "global", "per_call", 1_000_000),
        ("global", "global", "daily", 10_000_000),
        ("global", "global", "monthly", 100_000_000),
        ("provider", "openai", "daily", 10_000_000),
        ("provider", "openai", "monthly", 100_000_000),
        ("model", f"openai|{MODEL}", "daily", 10_000_000),
        ("model", f"openai|{MODEL}", "monthly", 100_000_000),
        ("task", "task_alpha", "per_task", 10_000_000),
        ("project", "ai-business-ecosystem", "per_call", 1_000_000),
        ("project", "ai-business-ecosystem", "daily", 10_000_000),
        ("project", "ai-business-ecosystem", "monthly", 100_000_000),
    ]
    for scope, key, period, amount in limits:
        admin.set_limit(scope_type=scope, scope_key=key, period=period,
                        limit_micro_usd=amount, configured_by="owner-control-plane", now=NOW)
    return controls, ledger, admin, ProviderSpendExecutor(ledger)


def request():
    return GenerationRequest("synthetic system prompt", "synthetic user task", 128)


def reserve(executor, key="spend:request"):
    return executor.reserve("openai", MODEL, request(), "task_alpha", key, now=NOW)


class FakeProvider:
    provider_name = "openai"
    configured_model = MODEL

    def __init__(self):
        self.calls = 0

    async def generate(self, _request):
        self.calls += 1
        return GenerationResponse(
            provider="openai", model=MODEL, text="synthetic response",
            usage=TokenUsage(input_tokens=100, output_tokens=20, total_tokens=120),
            request_id="req-never-called-001",
        )

    async def close(self):
        return None


class SharingGate:
    def __init__(self, controls=None):
        self.controls = controls
        self.calls = 0

    def authorize(self, provider, model, payload, task_id, *, role=None):
        self.calls += 1
        if self.controls:
            self.controls.pause_spend(actor="configured-owner", reason_code="provider_incident")
        digest, size = payload_fingerprint(payload.system_prompt, payload.user_prompt)
        return DataSharePermit("synthetic-grant", task_id, provider, model,
                               digest, size, 1, NOW.isoformat())


def test_paused_spend_blocks_reservation_and_guard_before_provider_or_sharing(tmp_path):
    controls, _ledger, admin, executor = setup_ledger(tmp_path)
    controls.pause_spend(actor="configured-owner", reason_code="budget_limit")
    with pytest.raises(ProviderSpendPaused):
        reserve(executor)
    provider, sharing = FakeProvider(), SharingGate()
    guarded = SpendGuardedProvider(provider, executor, sharing)
    with pytest.raises(ProviderError) as error:
        asyncio.run(guarded.generate(request(), task_id="task_alpha", idempotency_key="spend:blocked"))
    assert error.value.code == "provider_spend_paused"
    assert sharing.calls == 0 and provider.calls == 0
    assert admin.usage_summary()["unresolved_count"] == 0


def test_pause_between_reserve_and_dispatch_blocks_handoff_but_allows_unsent_cancel(tmp_path):
    controls, _ledger, admin, executor = setup_ledger(tmp_path)
    held = reserve(executor)
    controls.pause_spend(actor="configured-owner", reason_code="provider_incident")
    with pytest.raises(ProviderSpendPaused):
        executor.mark_dispatched(held, now=NOW)
    saved = admin.get_reservation(held.reservation_id)
    assert saved["dispatch_claimed_at"] is None and saved["status"] == "reserved"
    assert executor.cancel_unsent(held, "provider_spend_paused") is True
    assert admin.get_reservation(held.reservation_id)["status"] == "released"
    assert admin.usage_summary()["unresolved_count"] == 0


def test_pause_does_not_block_settlement_of_already_dispatched_work(tmp_path):
    controls, _ledger, admin, executor = setup_ledger(tmp_path)
    held = reserve(executor)
    assert executor.mark_dispatched(held, now=NOW) is True
    controls.pause_spend(actor="configured-owner", reason_code="provider_incident")
    executor.settle(held, TokenUsage(input_tokens=100, output_tokens=20, total_tokens=120),
                    provider_request_id="req-already-dispatched-001")
    assert admin.get_reservation(held.reservation_id)["status"] == "committed"
    assert admin.get_usage_receipt(held.reservation_id)["provider_request_id"] == "req-already-dispatched-001"
    assert admin.usage_summary()["unresolved_count"] == 0
    assert admin.usage_summary()["committed_micro_usd"] > 0


def test_emergency_stop_and_missing_control_state_block_new_dispatch(tmp_path):
    controls, ledger, admin, executor = setup_ledger(tmp_path)
    held = reserve(executor)
    controls.emergency_stop(actor="configured-owner", reason_code="security_incident")
    with pytest.raises(ProviderSpendPaused):
        executor.mark_dispatched(held, now=NOW)
    with ledger._connect() as connection:
        connection.execute("DROP TABLE operational_control_state")
    with pytest.raises(ProviderSpendPaused, match="unavailable"):
        reserve(executor, key="spend:missing-controls")
    saved = admin.get_reservation(held.reservation_id)
    assert saved["dispatch_claimed_at"] is None and saved["status"] == "reserved"


def test_guard_cancels_unsent_hold_if_pause_wins_final_dispatch_race(tmp_path):
    controls, _ledger, admin, executor = setup_ledger(tmp_path)
    provider, sharing = FakeProvider(), SharingGate()
    guarded = SpendGuardedProvider(provider, executor, SharingGate(controls))
    with pytest.raises(ProviderError) as error:
        asyncio.run(guarded.generate(request(), task_id="task_alpha", idempotency_key="spend:dispatch-race"))
    assert error.value.code == "provider_spend_paused"
    assert provider.calls == 0
    assert admin.list_unresolved() == []
    assert admin.usage_summary()["unresolved_count"] == 0

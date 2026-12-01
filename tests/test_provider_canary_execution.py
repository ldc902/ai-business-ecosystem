from __future__ import annotations

import asyncio
import json
import sqlite3
from types import SimpleNamespace

import pytest

from ai_company.config import ProviderConfig
from ai_company.llm.contracts import GenerationResponse, ProviderError, TokenUsage
from ai_company.llm.data_sharing import (
    DataShareNotAuthorized,
    DataSharePermit,
    payload_fingerprint,
)
from ai_company.llm.spend import SpendReservation
from ai_company.provider_canary import (
    CANARY_MAX_OUTPUT_TOKENS,
    CANARY_SYSTEM_PROMPT,
    CANARY_TASK_ID,
    CANARY_USER_PROMPT,
    OPENAI_OFFICIAL_BASE_URL,
)
from ai_company.provider_canary_execution import (
    CanaryExecutionBlocked,
    CanaryExecutionConflict,
    OpenAICanaryExecutionLedger,
    execute_openai_canary,
)


MODEL = "gpt-6-luna"
API_KEY = "private-canary-test-key"
ACTOR = "canary-test-owner"


class FakeProvider:
    provider_name = "openai"

    def __init__(self, *, error=None, text="OPENAI_CANARY_OK", model=MODEL):
        self.configured_model = model
        self.error = error
        self.text = text
        self.calls = 0
        self.requests = []
        self.closed = False

    async def generate(self, request):
        self.calls += 1
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        return GenerationResponse(
            provider="openai",
            model=self.configured_model,
            text=self.text,
            usage=TokenUsage(input_tokens=18, output_tokens=4, total_tokens=22),
            request_id="chatcmpl-canary-test-001",
        )

    async def close(self):
        self.closed = True


class FakeSpendGate:
    def __init__(self, *, fail_settle=False):
        self.fail_settle = fail_settle
        self.reservations = []
        self.dispatches = []
        self.settlements = []
        self.cancellations = []

    def reserve(self, provider, model, request, task_id, idempotency_key):
        reservation = SpendReservation(
            reservation_id="canary-reservation-001",
            provider=provider,
            model=model,
            task_id=task_id,
            idempotency_key=idempotency_key,
            max_cost_micro_usd=100,
        )
        self.reservations.append(reservation)
        return reservation

    def mark_dispatched(self, reservation):
        self.dispatches.append(reservation)
        return True

    def settle(self, reservation, usage, *, provider_request_id=None):
        if self.fail_settle:
            raise RuntimeError("private settlement metadata")
        self.settlements.append((reservation, usage, provider_request_id))

    def cancel_unsent(self, reservation, reason_code):
        self.cancellations.append((reservation, reason_code))
        return True


class FakeSpendAuditReader:
    def __init__(self, *, actual_cost=37, rate_card_id="canary-rate-card-001", reserved_cost=100):
        self.actual_cost = actual_cost
        self.rate_card_id = rate_card_id
        self.reserved_cost = reserved_cost

    def get_reservation(self, reservation_id):
        return {
            "reservation_id": reservation_id,
            "rate_card_id": self.rate_card_id,
            "reserved_cost_micro_usd": self.reserved_cost,
            "actual_cost_micro_usd": self.actual_cost,
        }


class FakeDataSharingGate:
    def __init__(self, *, fail=False):
        self.fail = fail
        self.authorizations = []

    def authorize(self, provider, model, request, task_id, *, role=None):
        if self.fail:
            raise DataShareNotAuthorized("private grant metadata")
        payload_hash, payload_bytes = payload_fingerprint(
            request.system_prompt, request.user_prompt
        )
        permit = DataSharePermit(
            grant_id="canary-grant-001",
            task_id=task_id,
            provider=provider,
            model=model,
            payload_sha256=payload_hash,
            payload_bytes=payload_bytes,
            use_number=1,
            authorized_at="2026-12-01T12:00:00+00:00",
        )
        self.authorizations.append(permit)
        return permit


def settings(*, enabled=True, demo_mode=True, model=MODEL):
    return SimpleNamespace(
        providers={
            "openai": ProviderConfig(
                name="openai",
                base_url=OPENAI_OFFICIAL_BASE_URL,
                api_key=API_KEY,
                model=model,
            )
        },
        provider_connectivity_canary_enabled=enabled,
        demo_mode=demo_mode,
        provider_spend_project_id="canary-project",
    )


def preflight(*, extra_blockers=None, model=MODEL):
    payload_hash, payload_bytes = payload_fingerprint(
        CANARY_SYSTEM_PROMPT, CANARY_USER_PROMPT
    )
    return {
        "provider": "openai",
        "model": model,
        "official_endpoint_matches": True,
        "credential_configured": True,
        "payload_sha256": payload_hash,
        "payload_bytes": payload_bytes,
        "ready_for_owner_review": True,
        "rate_card": {
            "rate_card_id": "canary-rate-card-001",
            "estimated_max_reservation_micro_usd": 100,
        },
        "blockers": [*(extra_blockers or [])],
    }


def run(
    tmp_path,
    *,
    provider,
    spend_gate=None,
    data_gate=None,
    key="canary-execution-key-001",
    configured_settings=None,
    preview=None,
    spend_audit_reader=None,
):
    ledger = OpenAICanaryExecutionLedger(str(tmp_path / "canary.sqlite3"))

    def provider_factory(config, *, timeout_seconds, client_factory):
        assert config.name == "openai"
        assert config.model == provider.configured_model
        assert timeout_seconds == 20
        assert client_factory is None
        return provider

    audit_reader = spend_audit_reader or FakeSpendAuditReader()
    result = asyncio.run(
        execute_openai_canary(
            configured_settings or settings(),
            preview or preflight(),
            spend_gate=spend_gate or FakeSpendGate(),
            data_sharing_gate=data_gate or FakeDataSharingGate(),
            ledger=ledger,
            idempotency_key=key,
            actor=ACTOR,
            provider_factory=provider_factory,
            spend_audit_reader=audit_reader,
        )
    )
    return result, ledger




def test_non_luna_canary_does_not_force_luna_reasoning_effort(tmp_path):
    alternate_model = "gpt-canary-alternate-model"
    provider = FakeProvider(model=alternate_model)

    result, ledger = run(
        tmp_path,
        provider=provider,
        configured_settings=settings(model=alternate_model),
        preview=preflight(model=alternate_model),
    )

    assert result["status"] == "completed"
    assert provider.requests[0].reasoning_effort is None


def test_success_uses_fixed_payload_and_records_append_only_execution_evidence(tmp_path):
    provider = FakeProvider()
    spend = FakeSpendGate()
    data = FakeDataSharingGate()

    result, ledger = run(
        tmp_path, provider=provider, spend_gate=spend, data_gate=data
    )

    assert result["status"] == "completed"
    assert result["acknowledgement_matches"] is True
    assert result["provider_request_id"] == "chatcmpl-canary-test-001"
    assert result["usage"] == {
        "input_tokens": 18,
        "output_tokens": 4,
        "total_tokens": 22,
    }
    assert provider.calls == 1
    assert provider.requests[0].reasoning_effort == "none"
    assert provider.closed is True
    assert len(spend.reservations) == 1
    assert len(spend.dispatches) == 1
    assert len(spend.settlements) == 1
    assert spend.cancellations == []
    assert len(data.authorizations) == 1
    sent = provider.requests[0]
    assert sent.system_prompt == CANARY_SYSTEM_PROMPT
    assert sent.user_prompt == CANARY_USER_PROMPT
    assert sent.max_output_tokens == CANARY_MAX_OUTPUT_TOKENS == 32
    assert sent.model == MODEL

    run_record = ledger.get_run(result["run_id"])
    assert run_record["status"] == "completed"
    assert run_record["reservation_id"] == "canary-reservation-001"
    assert run_record["grant_id"] == "canary-grant-001"
    assert run_record["input_tokens"] == 18
    assert run_record["output_tokens"] == 4
    assert run_record["total_tokens"] == 22

    events = ledger.list_events(result["run_id"])
    event_types = [item["event_type"] for item in events]
    assert event_types == [
        "canary_execution_claimed",
        "canary_spend_reserved",
        "canary_data_share_authorized",
        "canary_dispatch_claimed",
        "canary_spend_settled",
        "canary_execution_completed",
    ]
    serialized_events = json.dumps(events)
    assert API_KEY not in serialized_events
    assert CANARY_SYSTEM_PROMPT not in serialized_events
    assert CANARY_USER_PROMPT not in serialized_events

    connection = ledger._connect()
    try:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            connection.execute(
                "UPDATE openai_canary_events SET event_type='tampered' WHERE run_id=?",
                (result["run_id"],),
            )
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            connection.execute(
                "DELETE FROM openai_canary_events WHERE run_id=?",
                (result["run_id"],),
            )
    finally:
        connection.close()


def test_success_records_actual_settled_cost_from_spend_ledger(tmp_path):
    provider = FakeProvider()
    spend = FakeSpendGate()
    spend_reader = FakeSpendAuditReader(actual_cost=37)

    result, ledger = run(
        tmp_path,
        provider=provider,
        spend_gate=spend,
        spend_audit_reader=spend_reader,
    )

    assert result["settled_cost_micro_usd"] == 37
    run_record = ledger.get_run(result["run_id"])
    assert run_record["settled_cost_micro_usd"] == 37
    settlement_event = ledger.list_events(result["run_id"])[-2]
    assert settlement_event["details"]["settled_cost_micro_usd"] == 37


def test_changed_rate_card_is_cancelled_before_grant_or_provider_dispatch(tmp_path):
    provider = FakeProvider()
    spend = FakeSpendGate()
    data = FakeDataSharingGate()
    with pytest.raises(ProviderError) as error:
        run(
            tmp_path,
            provider=provider,
            spend_gate=spend,
            data_gate=data,
            spend_audit_reader=FakeSpendAuditReader(
                rate_card_id="different-rate-card-001"
            ),
        )

    assert error.value.code == "canary_reservation_confirmation_mismatch"
    assert provider.calls == 0
    assert data.authorizations == []
    assert spend.dispatches == []
    assert len(spend.cancellations) == 1


def test_changed_reservation_cap_is_cancelled_before_grant_or_dispatch(tmp_path):
    provider = FakeProvider()
    spend = FakeSpendGate()
    data = FakeDataSharingGate()
    with pytest.raises(ProviderError) as error:
        run(
            tmp_path,
            provider=provider,
            spend_gate=spend,
            data_gate=data,
            spend_audit_reader=FakeSpendAuditReader(reserved_cost=101),
        )

    assert error.value.code == "canary_reservation_confirmation_mismatch"
    assert provider.calls == 0
    assert data.authorizations == []
    assert spend.dispatches == []
    assert len(spend.cancellations) == 1


def test_replayed_idempotency_key_is_rejected_before_a_second_dispatch(tmp_path):
    provider = FakeProvider()
    spend = FakeSpendGate()
    data = FakeDataSharingGate()
    ledger = OpenAICanaryExecutionLedger(str(tmp_path / "canary.sqlite3"))

    def provider_factory(config, *, timeout_seconds, client_factory):
        return provider

    arguments = {
        "settings": settings(),
        "preflight": preflight(),
        "spend_gate": spend,
        "data_sharing_gate": data,
        "ledger": ledger,
        "spend_audit_reader": FakeSpendAuditReader(),
        "idempotency_key": "canary-execution-key-002",
        "actor": ACTOR,
        "provider_factory": provider_factory,
    }
    first = asyncio.run(execute_openai_canary(**arguments))
    with pytest.raises(CanaryExecutionConflict):
        asyncio.run(execute_openai_canary(**arguments))

    assert first["status"] == "completed"
    assert provider.calls == 1
    assert len(spend.reservations) == 1
    assert len(spend.dispatches) == 1


def test_only_one_active_or_unresolved_canary_run_can_be_claimed(tmp_path):
    ledger = OpenAICanaryExecutionLedger(str(tmp_path / "canary.sqlite3"))
    first = ledger.claim(
        idempotency_key="canary-active-key-0001",
        actor=ACTOR,
        model=MODEL,
        payload_sha256="d" * 64,
    )

    with pytest.raises(CanaryExecutionConflict, match="active or unresolved"):
        ledger.claim(
            idempotency_key="canary-active-key-0002",
            actor=ACTOR,
            model=MODEL,
            payload_sha256="d" * 64,
        )

    assert ledger.get_run(first)["status"] == "claimed"
    assert ledger.get_run_by_idempotency_key("canary-active-key-0002") is None


def test_disabled_flag_or_non_demo_business_mode_blocks_before_run_claim(tmp_path):
    provider = FakeProvider()
    ledger = OpenAICanaryExecutionLedger(str(tmp_path / "canary.sqlite3"))
    spend = FakeSpendGate()
    data = FakeDataSharingGate()

    with pytest.raises(CanaryExecutionBlocked, match="feature_flag_disabled"):
        asyncio.run(
            execute_openai_canary(
                settings(enabled=False),
                preflight(),
                spend_gate=spend,
                data_sharing_gate=data,
                ledger=ledger,
                spend_audit_reader=FakeSpendAuditReader(),
                idempotency_key="canary-execution-key-003",
                actor=ACTOR,
                provider_factory=lambda *args, **kwargs: provider,
            )
        )
    with pytest.raises(CanaryExecutionBlocked, match="demo_mode_must_remain_enabled"):
        asyncio.run(
            execute_openai_canary(
                settings(demo_mode=False),
                preflight(),
                spend_gate=spend,
                data_sharing_gate=data,
                ledger=ledger,
                spend_audit_reader=FakeSpendAuditReader(),
                idempotency_key="canary-execution-key-004",
                actor=ACTOR,
                provider_factory=lambda *args, **kwargs: provider,
            )
        )

    assert ledger.get_run_by_idempotency_key("canary-execution-key-003") is None
    assert ledger.get_run_by_idempotency_key("canary-execution-key-004") is None
    assert provider.calls == 0
    assert spend.reservations == []


def test_any_preflight_blocker_other_than_the_not_yet_implemented_marker_blocks(
    tmp_path,
):
    provider = FakeProvider()
    ledger = OpenAICanaryExecutionLedger(str(tmp_path / "canary.sqlite3"))
    with pytest.raises(CanaryExecutionBlocked, match="openai_official_endpoint_mismatch"):
        asyncio.run(
            execute_openai_canary(
                settings(),
                preflight(extra_blockers=["openai_official_endpoint_mismatch"]),
                spend_gate=FakeSpendGate(),
                data_sharing_gate=FakeDataSharingGate(),
                ledger=ledger,
                spend_audit_reader=FakeSpendAuditReader(),
                idempotency_key="canary-execution-key-005",
                actor=ACTOR,
                provider_factory=lambda *args, **kwargs: provider,
            )
        )
    assert provider.calls == 0


def test_data_share_denial_releases_unsent_reservation_and_never_calls_provider(
    tmp_path,
):
    provider = FakeProvider()
    spend = FakeSpendGate()
    ledger = OpenAICanaryExecutionLedger(str(tmp_path / "canary.sqlite3"))
    with pytest.raises(ProviderError) as error:
        asyncio.run(
            execute_openai_canary(
                settings(),
                preflight(),
                spend_gate=spend,
                data_sharing_gate=FakeDataSharingGate(fail=True),
                ledger=ledger,
                spend_audit_reader=FakeSpendAuditReader(),
                idempotency_key="canary-execution-key-006",
                actor=ACTOR,
                provider_factory=lambda *args, **kwargs: provider,
            )
        )

    assert error.value.code == "data_sharing_not_authorized"
    assert provider.calls == 0
    assert len(spend.cancellations) == 1
    assert spend.dispatches == []
    run_record = ledger.get_run_by_idempotency_key("canary-execution-key-006")
    events = ledger.list_events(run_record["run_id"])
    assert events[-1]["event_type"] == "canary_execution_failed"
    assert run_record["status"] == "blocked"


def test_failure_after_dispatch_is_recorded_for_reconciliation_and_never_retried(
    tmp_path,
):
    provider = FakeProvider(error=ProviderError("openai", "request_failed"))
    spend = FakeSpendGate()
    ledger = OpenAICanaryExecutionLedger(str(tmp_path / "canary.sqlite3"))

    with pytest.raises(ProviderError) as error:
        asyncio.run(
            execute_openai_canary(
                settings(),
                preflight(),
                spend_gate=spend,
                data_sharing_gate=FakeDataSharingGate(),
                ledger=ledger,
                spend_audit_reader=FakeSpendAuditReader(),
                idempotency_key="canary-execution-key-007",
                actor=ACTOR,
                provider_factory=lambda *args, **kwargs: provider,
            )
        )

    assert error.value.code == "request_failed"
    run_record = ledger.get_run_by_idempotency_key("canary-execution-key-007")
    assert run_record["status"] == "reconciliation_required"
    assert run_record["dispatch_claimed_at"] is not None
    assert provider.calls == 1
    assert spend.cancellations == []
    assert spend.settlements == []


def test_usage_settlement_failure_is_not_retried_and_stays_reconcilable(tmp_path):
    provider = FakeProvider()
    spend = FakeSpendGate(fail_settle=True)
    ledger = OpenAICanaryExecutionLedger(str(tmp_path / "canary.sqlite3"))

    with pytest.raises(ProviderError) as error:
        asyncio.run(
            execute_openai_canary(
                settings(),
                preflight(),
                spend_gate=spend,
                data_sharing_gate=FakeDataSharingGate(),
                ledger=ledger,
                spend_audit_reader=FakeSpendAuditReader(),
                idempotency_key="canary-execution-key-008",
                actor=ACTOR,
                provider_factory=lambda *args, **kwargs: provider,
            )
        )

    assert error.value.code == "usage_settlement_failed"
    run_record = ledger.get_run_by_idempotency_key("canary-execution-key-008")
    assert run_record["status"] == "reconciliation_required"
    assert provider.calls == 1
    assert spend.cancellations == []


def test_wrong_acknowledgement_still_records_actual_settlement(tmp_path):
    provider = FakeProvider(text="unexpected response")
    spend = FakeSpendGate()

    result, ledger = run(tmp_path, provider=provider, spend_gate=spend)

    assert result["status"] == "unexpected_response"
    assert result["acknowledgement_matches"] is False
    assert len(spend.settlements) == 1
    assert ledger.get_run(result["run_id"])["status"] == "unexpected_response"

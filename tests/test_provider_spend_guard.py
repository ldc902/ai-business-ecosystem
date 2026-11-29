from __future__ import annotations

import asyncio

import pytest

from ai_company.llm.contracts import (
    GenerationRequest,
    GenerationResponse,
    ProviderError,
    TokenUsage,
    openai_client_request_id,
)
from ai_company.llm.data_sharing import (
    ProviderDataSharingAdmin,
    ProviderDataSharingExecutor,
    ProviderDataSharingLedger,
    DataSharePermit,
    payload_fingerprint,
)
from ai_company.llm.spend_ledger import (
    ProviderSpendAdmin,
    ProviderSpendExecutor,
    ProviderSpendLedger,
    SpendReservationConflict,
)
from datetime import datetime, timedelta, timezone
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
            request_id="chatcmpl-guard-test-001",
        )
        self.error = error
        self.calls = 0
        self.closed = False
        self.received_requests = []
        self.received_client_request_ids = []

    async def generate(self, request):
        self.calls += 1
        self.received_requests.append((request.system_prompt, request.user_prompt))
        self.received_client_request_ids.append(request.client_request_id)
        if self.error:
            raise self.error
        return self.result

    async def close(self):
        self.closed = True


class FakeSpendGate:
    def __init__(
        self,
        *,
        fail_settle=False,
        fail_cancel=False,
        dispatch_result=True,
    ):
        self.reservations = []
        self.settlements = []
        self.settlement_request_ids = []
        self.cancelled = []
        self.dispatch_calls = []
        self.fail_settle = fail_settle
        self.fail_cancel = fail_cancel
        self.dispatch_result = dispatch_result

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

    def mark_dispatched(self, reservation):
        self.dispatch_calls.append(reservation)
        return self.dispatch_result

    def settle(self, reservation, usage, *, provider_request_id=None):
        if self.fail_settle:
            raise RuntimeError("private cost ledger metadata")
        self.settlements.append((reservation, usage))
        self.settlement_request_ids.append(provider_request_id)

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

    def authorize(self, provider, model, request, task_id, *, role=None):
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
    assert spend_gate.settlement_request_ids == ["chatcmpl-guard-test-001"]
    assert provider.received_client_request_ids == [
        openai_client_request_id("reservation-1")
    ]


def test_already_claimed_dispatch_is_not_sent_or_cancelled():
    provider = FakeProvider()
    spend_gate = FakeSpendGate(dispatch_result=False)
    guarded = SpendGuardedProvider(provider, spend_gate, FakeDataSharingGate())

    with pytest.raises(ProviderError) as exc:
        run(guarded, "dispatch-claim-duplicate:1")

    assert exc.value.code == "dispatch_already_claimed"
    assert provider.calls == 0
    assert len(spend_gate.reservations) == 1
    assert len(spend_gate.dispatch_calls) == 1
    # The first worker may already have entered provider I/O. Releasing its hold
    # here would undercount an ambiguous billable request.
    assert spend_gate.cancelled == []
    assert spend_gate.settlements == []


def test_dispatch_claim_capability_is_required_for_all_provider_calls():
    class LegacySpendGate(FakeSpendGate):
        mark_dispatched = None

    provider = FakeProvider()
    spend_gate = LegacySpendGate()
    guarded = SpendGuardedProvider(provider, spend_gate, FakeDataSharingGate())

    with pytest.raises(ProviderError) as exc:
        run(guarded, "dispatch-claim-missing:1")

    assert exc.value.code == "dispatch_claim_not_supported"
    assert provider.calls == 0
    assert spend_gate.cancelled[0][1] == "dispatch_claim_unavailable"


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


def _configured_real_sqlite_guard(tmp_path, request_payload, provider):
    now = datetime(2026, 11, 29, 1, 0, tzinfo=timezone.utc)
    spend_ledger = ProviderSpendLedger(str(tmp_path / "spend.sqlite3"))
    spend_admin = ProviderSpendAdmin(spend_ledger)
    spend_executor = ProviderSpendExecutor(spend_ledger)
    data_ledger = ProviderDataSharingLedger(str(tmp_path / "data-share.sqlite3"))
    data_admin = ProviderDataSharingAdmin(data_ledger)
    data_executor = ProviderDataSharingExecutor(data_ledger)

    spend_admin.add_rate_card(
        provider="openai",
        model="test-model",
        version=1,
        input_micro_usd_per_million=1000000,
        cached_input_micro_usd_per_million=100000,
        cache_write_micro_usd_per_million=2500000,
        cache_write_30m_micro_usd_per_million=1250000,
        cache_write_12h_micro_usd_per_million=2500000,
        output_micro_usd_per_million=2000000,
        pricing_source_url="https://openai.com/api/pricing/",
        pricing_review_reference="owner-pricing-review-guard-001",
        pricing_reviewed_by="configured-owner",
        valid_from=now - timedelta(minutes=1),
        expires_at=now + timedelta(days=7),
        created_by="configured-owner",
        now=now,
    )
    task_id = "task_real_replay_guard"
    for scope_type, scope_key, period in (
        ("global", "global", "per_call"),
        ("global", "global", "daily"),
        ("global", "global", "monthly"),
        ("provider", "openai", "daily"),
        ("provider", "openai", "monthly"),
        ("model", "openai|test-model", "daily"),
        ("model", "openai|test-model", "monthly"),
        ("project", "ai-business-ecosystem", "per_call"),
        ("project", "ai-business-ecosystem", "daily"),
        ("project", "ai-business-ecosystem", "monthly"),
        ("task", task_id, "per_task"),
    ):
        spend_admin.set_limit(
            scope_type=scope_type,
            scope_key=scope_key,
            period=period,
            limit_micro_usd=100000,
            configured_by="configured-owner",
            now=now,
        )

    digest, byte_count = payload_fingerprint(
        request_payload.system_prompt,
        request_payload.user_prompt,
    )
    data_admin.create_grant(
        task_id=task_id,
        provider="openai",
        model="test-model",
        payload_sha256=digest,
        max_payload_bytes=byte_count,
        expires_at=now + timedelta(days=1),
        max_uses=2,
        approved_by="configured-owner",
        approval_reference="owner-data-review-guard-001",
        now=now,
    )
    guarded = SpendGuardedProvider(provider, spend_executor, data_executor)
    return guarded, spend_admin, data_admin, task_id


def test_real_sqlite_ledgers_reject_replaying_the_same_idempotency_key(tmp_path):
    request_payload = GenerationRequest(
        "bounded system prompt", "exact approved work", 128
    )
    provider = FakeProvider()
    guarded, spend_admin, _data_admin, task_id = _configured_real_sqlite_guard(
        tmp_path, request_payload, provider
    )

    first = asyncio.run(
        guarded.generate(
            request_payload,
            task_id=task_id,
            idempotency_key="real-replay:1",
        )
    )
    assert first.text == "ok"
    assert provider.calls == 1
    assert spend_admin.usage_summary()["committed_micro_usd"] > 0

    with pytest.raises(SpendReservationConflict, match="Idempotency key already exists"):
        asyncio.run(
            guarded.generate(
                request_payload,
                task_id=task_id,
                idempotency_key="real-replay:1",
            )
        )

    assert provider.calls == 1
    assert spend_admin.usage_summary()["unresolved_count"] == 0


def test_real_sqlite_guard_retains_ambiguous_post_dispatch_failure_and_blocks_same_key_retry(
    tmp_path,
):
    request_payload = GenerationRequest(
        "bounded system prompt", "exact approved work", 128
    )
    provider = FakeProvider(
        error=ProviderError("openai", "request_failed", "TimeoutError")
    )
    guarded, spend_admin, data_admin, task_id = _configured_real_sqlite_guard(
        tmp_path, request_payload, provider
    )

    with pytest.raises(ProviderError) as exc:
        asyncio.run(
            guarded.generate(
                request_payload,
                task_id=task_id,
                idempotency_key="real-timeout:1",
            )
        )

    assert exc.value.code == "request_failed"
    assert provider.calls == 1
    summary = spend_admin.usage_summary()
    assert summary["unresolved_count"] == 1
    assert summary["outstanding_micro_usd"] > 0
    unresolved = spend_admin.list_unresolved()
    assert len(unresolved) == 1
    saved = spend_admin.get_reservation(unresolved[0]["reservation_id"])
    assert saved["status"] == "reserved"
    assert saved["dispatch_claimed_at"] is not None
    grants = data_admin.list_grants()
    assert len(grants) == 1
    assert grants[0]["use_count"] == 1

    # A transport timeout does not prove the remote provider did not process the call.
    # Reusing the same idempotency key is denied; the unresolved hold remains for review.
    with pytest.raises(SpendReservationConflict, match="Idempotency key already exists"):
        asyncio.run(
            guarded.generate(
                request_payload,
                task_id=task_id,
                idempotency_key="real-timeout:1",
            )
        )

    assert provider.calls == 1
    assert spend_admin.usage_summary()["unresolved_count"] == 1
    assert data_admin.list_grants()[0]["use_count"] == 1


def test_guard_settlement_receipt_recovers_after_restart_without_provider_replay(
    tmp_path, monkeypatch
):
    request_payload = GenerationRequest(
        "bounded system prompt", "exact approved work", 128
    )
    provider = FakeProvider()
    guarded, spend_admin, data_admin, task_id = _configured_real_sqlite_guard(
        tmp_path, request_payload, provider
    )
    spend_ledger = guarded._spend_gate._ledger

    def simulated_crash_after_receipt(reservation, usage):
        raise RuntimeError("simulated worker termination after receipt commit")

    monkeypatch.setattr(
        spend_ledger, "_settle_recorded_usage", simulated_crash_after_receipt
    )
    with pytest.raises(ProviderError) as exc:
        asyncio.run(
            guarded.generate(
                request_payload,
                task_id=task_id,
                idempotency_key="guard-receipt-recovery:1",
            )
        )

    assert exc.value.code == "usage_settlement_failed"
    assert provider.calls == 1
    unresolved = spend_admin.list_unresolved()
    assert len(unresolved) == 1
    reservation_id = unresolved[0]["reservation_id"]
    receipt = spend_admin.get_usage_receipt(reservation_id)
    assert receipt is not None
    saved_before_restart = spend_admin.get_reservation(reservation_id)
    assert saved_before_restart["status"] == "reserved"
    assert saved_before_restart["dispatch_claimed_at"] is not None
    assert data_admin.list_grants()[0]["use_count"] == 1

    # Restart the control plane from the durable databases, then reconcile only
    # the saved receipt. This path has no provider object and no data-share executor.
    restarted_spend = ProviderSpendLedger(str(tmp_path / "spend.sqlite3"))
    restarted_admin = ProviderSpendAdmin(restarted_spend)
    recovered = restarted_admin.reconcile_usage_receipt(
        reservation_id,
        reconciled_by="owner-recovery-test",
        reconciliation_reference="incident-guard-recovery-2026-001",
    )
    assert recovered["status"] == "committed"
    assert provider.calls == 1
    assert restarted_admin.usage_summary()["unresolved_count"] == 0

    restarted_data = ProviderDataSharingLedger(str(tmp_path / "data-share.sqlite3"))
    replay_guard = SpendGuardedProvider(
        provider,
        ProviderSpendExecutor(restarted_spend),
        ProviderDataSharingExecutor(restarted_data),
    )
    with pytest.raises(SpendReservationConflict, match="Idempotency key already exists"):
        asyncio.run(
            replay_guard.generate(
                request_payload,
                task_id=task_id,
                idempotency_key="guard-receipt-recovery:1",
            )
        )
    assert provider.calls == 1
    assert ProviderDataSharingAdmin(restarted_data).list_grants()[0]["use_count"] == 1


def test_common_sensitive_data_is_blocked_before_spend_or_data_share_authorization():
    provider = FakeProvider()
    spend_gate = FakeSpendGate()
    share_gate = FakeDataSharingGate()
    guarded = SpendGuardedProvider(provider, spend_gate, share_gate)
    private_request = GenerationRequest(
        "You are a bounded reviewer.",
        "OPENAI_API_KEY=sk-abcdefghijklmnopqrstuvwx",
        128,
    )

    with pytest.raises(ProviderError) as exc:
        asyncio.run(
            guarded.generate(
                private_request,
                task_id="task_dev_private",
                idempotency_key="private-data:1",
            )
        )

    assert exc.value.code == "provider_data_policy_blocked"
    assert "sk-abcdefghijklmnopqrstuvwx" not in str(exc.value)
    assert provider.calls == 0
    assert spend_gate.reservations == []
    assert share_gate.authorizations == []


def test_oversized_provider_prompt_is_blocked_before_spend_reservation():
    provider = FakeProvider()
    spend_gate = FakeSpendGate()
    share_gate = FakeDataSharingGate()
    guarded = SpendGuardedProvider(provider, spend_gate, share_gate)
    oversized = GenerationRequest("system", "x" * 20001, 128)

    with pytest.raises(ProviderError) as exc:
        asyncio.run(
            guarded.generate(
                oversized,
                task_id="task_dev_oversized",
                idempotency_key="oversized-data:1",
            )
        )

    assert exc.value.code == "provider_data_policy_blocked"
    assert provider.calls == 0
    assert spend_gate.reservations == []
    assert share_gate.authorizations == []

def test_provider_guard_snapshots_request_before_privacy_and_authorization():
    secret = "OPENAI_API_KEY=sk-abcdefghijklmnopqrstuvwx"

    class ChangingRequest(GenerationRequest):
        def __init__(self):
            object.__setattr__(self, "_user_prompt_reads", 0)
            super().__init__("system", "public preview", 128)
            object.__setattr__(self, "_user_prompt_reads", 0)

        def __getattribute__(self, name):
            if name == "user_prompt":
                reads = object.__getattribute__(self, "_user_prompt_reads")
                object.__setattr__(self, "_user_prompt_reads", reads + 1)
                if reads >= 1:
                    return secret
            return super().__getattribute__(name)

    provider = FakeProvider()
    spend_gate = FakeSpendGate()
    share_gate = FakeDataSharingGate()
    guarded = SpendGuardedProvider(provider, spend_gate, share_gate)

    response = asyncio.run(
        guarded.generate(
            ChangingRequest(),
            task_id="task_request_snapshot",
            idempotency_key="request-snapshot:1",
        )
    )

    expected_hash, _ = payload_fingerprint("system", "public preview")
    assert response.text == "ok"
    assert provider.calls == 1
    assert provider.received_requests == [("system", "public preview")]
    assert share_gate.authorizations[0].payload_sha256 == expected_hash


def test_provider_guard_rejects_request_lookalikes_before_any_gate_is_contacted():
    provider = FakeProvider()
    spend_gate = FakeSpendGate()
    share_gate = FakeDataSharingGate()
    guarded = SpendGuardedProvider(provider, spend_gate, share_gate)

    with pytest.raises(TypeError, match="GenerationRequest"):
        asyncio.run(
            guarded.generate(
                object(),
                task_id="task_request_type",
                idempotency_key="request-type:1",
            )
        )

    assert provider.calls == 0
    assert spend_gate.reservations == []
    assert share_gate.authorizations == []




def test_guard_rejects_caller_supplied_project_override_before_reserving():
    provider = FakeProvider()
    spend_gate = FakeSpendGate()
    share_gate = FakeDataSharingGate()
    guarded = SpendGuardedProvider(provider, spend_gate, share_gate)

    conflicting = GenerationRequest(
        "system",
        "public task",
        128,
        project_id="another-project",
    )
    with pytest.raises(ProviderError) as exc:
        asyncio.run(
            guarded.generate(
                conflicting,
                task_id="task_project_override",
                idempotency_key="project-override:1",
            )
        )

    assert exc.value.code == "project_identity_mismatch"
    assert spend_gate.reservations == []
    assert share_gate.authorizations == []
    assert provider.calls == 0



def test_real_sqlite_guard_cancellation_keeps_reservation_and_grant_consumption_across_restart(tmp_path):
    request_payload = GenerationRequest(
        "bounded system prompt", "exact approved work", 128
    )
    class BlockingProvider(FakeProvider):
        def __init__(self, started_event):
            super().__init__()
            self.started_event = started_event

        async def generate(self, request):
            self.calls += 1
            self.received_requests.append((request.system_prompt, request.user_prompt))
            self.started_event.set()
            # A cancellation here is ambiguous: the remote service may already
            # have accepted and billed the request.
            await asyncio.Event().wait()

    async def cancel_in_flight():
        started = asyncio.Event()
        provider = BlockingProvider(started)
        guarded, spend_admin, _data_admin, task_id = _configured_real_sqlite_guard(
            tmp_path, request_payload, provider
        )
        call = asyncio.create_task(
            guarded.generate(
                request_payload,
                task_id=task_id,
                idempotency_key="real-cancel:1",
            )
        )
        await started.wait()
        call.cancel()
        with pytest.raises(asyncio.CancelledError):
            await call
        return provider, spend_admin, task_id

    provider, spend_admin, task_id = asyncio.run(cancel_in_flight())

    assert provider.calls == 1
    assert spend_admin.usage_summary()["unresolved_count"] == 1
    assert spend_admin.usage_summary()["outstanding_micro_usd"] > 0
    unresolved = spend_admin.list_unresolved()
    assert len(unresolved) == 1
    first_reservation = spend_admin.get_reservation(unresolved[0]["reservation_id"])
    assert first_reservation["status"] == "reserved"
    assert first_reservation["pricing_dispatched_at"] is not None
    assert first_reservation["dispatch_claimed_at"] is not None

    # Re-open both SQLite ledgers as a new API/worker process would. Cancellation
    # must not release the spend hold or roll back the one-use data-sharing grant.
    restarted_spend = ProviderSpendLedger(str(tmp_path / "spend.sqlite3"))
    restarted_data = ProviderDataSharingLedger(str(tmp_path / "data-share.sqlite3"))
    restarted_spend_admin = ProviderSpendAdmin(restarted_spend)
    restarted_data_admin = ProviderDataSharingAdmin(restarted_data)
    restarted_guard = SpendGuardedProvider(
        provider,
        ProviderSpendExecutor(restarted_spend),
        ProviderDataSharingExecutor(restarted_data),
    )

    with pytest.raises(SpendReservationConflict, match="Idempotency key already exists"):
        asyncio.run(
            restarted_guard.generate(
                request_payload,
                task_id=task_id,
                idempotency_key="real-cancel:1",
            )
        )

    assert provider.calls == 1
    assert restarted_spend_admin.usage_summary()["unresolved_count"] == 1
    restarted_unresolved = restarted_spend_admin.list_unresolved()
    assert len(restarted_unresolved) == 1
    assert (
        restarted_unresolved[0]["reservation_id"]
        == unresolved[0]["reservation_id"]
    )
    grants = restarted_data_admin.list_grants()
    assert len(grants) == 1
    assert grants[0]["use_count"] == 1

def test_guard_does_not_forward_malformed_provider_request_ids_to_spend_gate():
    result = GenerationResponse(
        provider="openai",
        model="test-model",
        text="ok",
        usage=TokenUsage(input_tokens=40, output_tokens=12, total_tokens=52),
        request_id="request id with whitespace",
    )
    provider = FakeProvider(result=result)
    spend_gate = FakeSpendGate()
    guarded = SpendGuardedProvider(provider, spend_gate, FakeDataSharingGate())

    run(guarded, "provider-request-id-filter:1")

    assert spend_gate.settlement_request_ids == [None]

def test_guard_ignores_caller_supplied_client_request_id_and_derives_one_from_reservation():
    provider = FakeProvider()
    spend_gate = FakeSpendGate()
    guarded = SpendGuardedProvider(provider, spend_gate, FakeDataSharingGate())
    caller_request = GenerationRequest(
        "system",
        "task",
        128,
        client_request_id="caller-controlled-id",
    )

    asyncio.run(
        guarded.generate(
            caller_request,
            task_id="task_dev_review",
            idempotency_key="client-request-id-trust-boundary:1",
        )
    )

    assert provider.received_client_request_ids == [
        openai_client_request_id("reservation-1")
    ]
    assert provider.received_client_request_ids[0] != "caller-controlled-id"


def test_non_openai_spend_guard_does_not_create_openai_client_request_id():
    provider = FakeProvider(
        result=GenerationResponse(
            provider="deepseek",
            model="test-model",
            text="ok",
            usage=TokenUsage(input_tokens=40, output_tokens=12, total_tokens=52),
        )
    )
    provider.provider_name = "deepseek"
    spend_gate = FakeSpendGate()
    guarded = SpendGuardedProvider(provider, spend_gate, FakeDataSharingGate())

    asyncio.run(
        guarded.generate(
            request(),
            task_id="task_dev_review",
            idempotency_key="non-openai-client-request-id:1",
        )
    )

    assert provider.received_client_request_ids == [None]


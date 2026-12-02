from __future__ import annotations

import sqlite3
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from ai_company import api

from ai_company.approvals import (
    ApprovalAdmin,
    ApprovalExecutor,
    ApprovalLedger,
    BudgetExceeded,
    BudgetLimitMissing,
    request_fingerprint,
)
from ai_company.governance import ActionClass, classify_action
from ai_company.provider_dispatch import (
    ProviderDispatchPolicyError,
    ProviderDispatchPolicyLedger,
)


ACTOR = "provider-dispatch-test-owner"
PROVIDER = "openai"
MODEL = "gpt-test-1"
AGENT = "research"
RUN_ID = "26c07db7-8a15-4de4-910a-5a7f3da28dd3"


def create_approval_payload(*, policy_version: int = 2, cost: int = 300):
    return {
        "provider_name": PROVIDER,
        "model_name": MODEL,
        "agent_id": AGENT,
        "run_id": RUN_ID,
        "correlation_id": "2d1195a1-a5bc-4e70-a6a9-17c5c8b77211",
        "agent_registry_version": 1,
        "agent_role": AGENT,
        "adapter_version": "openai-adapter-v1",
        "source_branch": "feature/provider-approval-test",
        "source_sha": "b" * 40,
        "task_contract_sha256": "c" * 64,
        "model_input_sha256": "d" * 64,
        "data_classification": "public_business_information",
        "provider_sharing_consent": True,
        "requested_input_tokens": 1000,
        "requested_output_tokens": 500,
        "estimated_cost_vnd_minor": cost,
        "policy_version": policy_version,
    }


def setup_ledgers(tmp_path, *, configure_policy: bool = True, set_limits: bool = True):
    database = str(tmp_path / "dispatch-governance.sqlite3")
    policy = ProviderDispatchPolicyLedger(database)
    approval_ledger = ApprovalLedger(database)
    admin = ApprovalAdmin(approval_ledger)
    executor = ApprovalExecutor(approval_ledger)

    if configure_policy:
        policy.configure_policy(
            PROVIDER,
            enabled=True,
            allowed_models=[MODEL],
            allowed_agent_ids=[AGENT],
            allowed_data_classes=["public_business_information"],
            max_input_tokens_per_call=20_000,
            max_output_tokens_per_call=4_000,
            billing_limits_confirmed=True,
            data_sharing_review_confirmed=True,
            actor=ACTOR,
            reason="Owner approved exact model, agent, token and data-sharing scope.",
        )
    if set_limits:
        admin.set_budget_limit(
            scope="provider_openai",
            period="daily",
            currency="VND",
            limit_minor=10_000,
            configured_by=ACTOR,
        )
        admin.set_budget_limit(
            scope="provider_openai",
            period="monthly",
            currency="VND",
            limit_minor=30_000,
            configured_by=ACTOR,
        )
    return policy, approval_ledger, admin, executor


def grant_exact(
    admin: ApprovalAdmin,
    payload: dict,
    *,
    max_uses: int = 1,
    max_amount_minor: int = 500,
    expires_at: datetime | None = None,
):
    return admin.grant(
        action="call_ai_provider",
        action_class=ActionClass.FINANCIAL,
        target=f"{PROVIDER}:{MODEL}",
        request_hash=request_fingerprint(payload),
        expires_at=expires_at or datetime.now(timezone.utc) + timedelta(hours=1),
        approved_by=ACTOR,
        approval_reference="owner-provider-dispatch-test-approval",
        max_uses=max_uses,
        max_amount_minor=max_amount_minor,
        currency="VND",
    )


def reserve(
    policy,
    executor,
    grant,
    payload,
    *,
    approval_payload=None,
    idempotency_key="provider-run-one",
):
    return policy.reserve_dispatch(
        approval_executor=executor,
        approval_id=grant.approval_id,
        approval_request_payload=approval_payload if approval_payload is not None else payload,
        provider_name=PROVIDER,
        model_name=MODEL,
        agent_id=AGENT,
        run_id=RUN_ID,
        correlation_id=payload["correlation_id"],
        agent_registry_version=payload["agent_registry_version"],
        agent_role=payload["agent_role"],
        adapter_version=payload["adapter_version"],
        source_branch=payload["source_branch"],
        source_sha=payload["source_sha"],
        task_contract_sha256=payload["task_contract_sha256"],
        model_input_sha256=payload["model_input_sha256"],
        data_classification="public_business_information",
        requested_input_tokens=payload["requested_input_tokens"],
        requested_output_tokens=payload["requested_output_tokens"],
        estimated_cost_vnd_minor=payload["estimated_cost_vnd_minor"],
        idempotency_key=idempotency_key,
        actor=ACTOR,
    )


def test_existing_reservation_schema_migrates_fail_closed_and_protects_new_identity(tmp_path):
    database = str(tmp_path / "legacy-provider-dispatch.sqlite3")
    created_at = datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(database) as conn:
        conn.execute(
            """
            CREATE TABLE provider_dispatch_reservations (
                reservation_id TEXT PRIMARY KEY,
                idempotency_key TEXT NOT NULL UNIQUE,
                approval_budget_key TEXT NOT NULL UNIQUE,
                approval_id TEXT NOT NULL,
                budget_reservation_id TEXT,
                provider_name TEXT NOT NULL,
                model_name TEXT NOT NULL,
                agent_id TEXT NOT NULL,
                run_id TEXT NOT NULL,
                data_classification TEXT NOT NULL,
                requested_input_tokens INTEGER NOT NULL,
                requested_output_tokens INTEGER NOT NULL,
                estimated_cost_vnd_minor INTEGER NOT NULL,
                actual_input_tokens INTEGER,
                actual_output_tokens INTEGER,
                actual_cost_vnd_minor INTEGER,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            INSERT INTO provider_dispatch_reservations (
                reservation_id, idempotency_key, approval_budget_key, approval_id,
                budget_reservation_id, provider_name, model_name, agent_id, run_id,
                data_classification, requested_input_tokens, requested_output_tokens,
                estimated_cost_vnd_minor, actual_input_tokens, actual_output_tokens,
                actual_cost_vnd_minor, status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, NULL, ?, ?, ?)
            """,
            (
                "b7b6a2b3-fbaf-4ad4-b66a-779ebf9bcd56",
                "legacy-provider-request",
                "legacy-provider-budget-key",
                "legacy-provider-approval",
                "legacy-budget-reservation-id",
                PROVIDER,
                MODEL,
                AGENT,
                RUN_ID,
                payload["correlation_id"] if "payload" in locals() else approved_payload["correlation_id"],
                payload["agent_registry_version"] if "payload" in locals() else approved_payload["agent_registry_version"],
                payload["agent_role"] if "payload" in locals() else approved_payload["agent_role"],
                payload["adapter_version"] if "payload" in locals() else approved_payload["adapter_version"],
                payload["source_branch"] if "payload" in locals() else approved_payload["source_branch"],
                payload["source_sha"] if "payload" in locals() else approved_payload["source_sha"],
                payload["task_contract_sha256"] if "payload" in locals() else approved_payload["task_contract_sha256"],
                payload["model_input_sha256"] if "payload" in locals() else approved_payload["model_input_sha256"],
                "public_business_information",
                1000,
                500,
                300,
                "pending_approval",
                created_at,
                created_at,
            ),
        )

    policy = ProviderDispatchPolicyLedger(database)
    migrated = policy.get_reservation_by_key("legacy-provider-request")

    assert migrated is not None
    assert migrated["policy_version"] == 0
    assert migrated["request_sha256"] == ""
    assert policy._budget_matches_reservation(object(), migrated) is False

    # Reopening an already-migrated database must be idempotent.
    second_open = ProviderDispatchPolicyLedger(database)
    reopened = second_open.get_reservation_by_key("legacy-provider-request")
    assert reopened is not None
    assert reopened["policy_version"] == 0
    assert reopened["request_sha256"] == ""

    with sqlite3.connect(database) as conn:
        with pytest.raises(sqlite3.IntegrityError, match="identity is immutable"):
            conn.execute(
                "UPDATE provider_dispatch_reservations SET policy_version=1 "
                "WHERE idempotency_key='legacy-provider-request'"
            )
        conn.rollback()


def test_provider_call_action_is_financial_and_requires_exact_owner_approval():
    assert classify_action("call_ai_provider") == ActionClass.FINANCIAL


def test_dispatch_reservation_requires_one_shot_approval_and_vnd_budgets(tmp_path):
    policy, ledger, admin, executor = setup_ledgers(tmp_path)
    payload = create_approval_payload()
    grant = grant_exact(admin, payload)

    result = reserve(policy, executor, grant, payload)

    assert result["status"] == "reserved"
    assert result["provider_name"] == PROVIDER
    assert result["model_name"] == MODEL
    assert result["agent_id"] == AGENT
    assert result["run_id"] == RUN_ID
    assert result["requested_input_tokens"] == 1000
    assert result["requested_output_tokens"] == 500
    assert result["estimated_cost_vnd_minor"] == 300
    assert result["policy_version"] == 2
    assert result["request_sha256"] == grant.request_hash
    assert result["budget_reservation_id"]
    budget = executor.get_reservation_by_key(result["approval_budget_key"])
    assert budget is not None
    assert budget.status == "reserved"
    assert budget.action == "call_ai_provider"
    assert budget.scope == "provider_openai"
    assert budget.amount_minor == 300
    assert ledger.get_approval(grant.approval_id).use_count == 1
    assert result["status"] != "provider_dispatched"


def test_ambiguous_budget_reserve_response_stays_pending_and_can_reconcile(
    tmp_path, monkeypatch
):
    policy, _ledger, admin, executor = setup_ledgers(tmp_path)
    payload = create_approval_payload()
    grant = grant_exact(admin, payload)
    original_reserve = executor.reserve

    def reserve_then_lose_response(**request):
        original_reserve(**request)
        raise RuntimeError("simulated lost response after durable budget commit")

    monkeypatch.setattr(executor, "reserve", reserve_then_lose_response)

    with pytest.raises(ProviderDispatchPolicyError, match="remains pending for reconciliation"):
        reserve(policy, executor, grant, payload)

    pending = policy.get_reservation_by_key("provider-run-one")
    assert pending is not None
    assert pending["status"] == "pending_approval"
    budget = executor.get_reservation_by_key(pending["approval_budget_key"])
    assert budget is not None
    assert budget.status == "reserved"

    reconciled = policy.reconcile_pending_dispatch(
        "provider-run-one",
        approval_executor=executor,
        actor=ACTOR,
    )
    assert reconciled["status"] == "reserved"
    assert reconciled["budget_reservation_id"] == budget.reservation_id


def test_dispatch_rejects_missing_disabled_or_mismatched_provider_policy(tmp_path):
    policy, _ledger, admin, executor = setup_ledgers(
        tmp_path, configure_policy=False
    )
    payload = create_approval_payload(policy_version=1)
    grant = grant_exact(admin, payload)

    with pytest.raises(ProviderDispatchPolicyError, match="disabled"):
        reserve(policy, executor, grant, payload)
    assert executor.get_reservation_by_key("pdp-missing") is None


def test_dispatch_requires_exact_owner_payload_including_policy_version(tmp_path):
    policy, _ledger, admin, executor = setup_ledgers(tmp_path)
    approved = create_approval_payload()
    grant = grant_exact(admin, approved)
    altered = dict(approved, requested_output_tokens=499)

    with pytest.raises(ProviderDispatchPolicyError, match="exactly match"):
        reserve(policy, executor, grant, approved, approval_payload=altered)


def test_dispatch_rejects_reusable_approval_grants(tmp_path):
    policy, _ledger, admin, executor = setup_ledgers(tmp_path)
    payload = create_approval_payload()
    grant = grant_exact(admin, payload, max_uses=2)

    with pytest.raises(ProviderDispatchPolicyError, match="one-shot"):
        reserve(policy, executor, grant, payload)
    assert executor.get_reservation_by_key(
        "pdp-" + __import__("hashlib").sha256(
            f"{PROVIDER}\0provider-run-one".encode()
        ).hexdigest()
    ) is None


def test_dispatch_rejects_insufficient_or_missing_daily_monthly_budget(tmp_path):
    policy, _ledger, admin, executor = setup_ledgers(tmp_path, set_limits=False)
    payload = create_approval_payload(cost=300)
    grant = grant_exact(admin, payload)

    with pytest.raises(ProviderDispatchPolicyError, match="budget reservation was rejected"):
        reserve(policy, executor, grant, payload)
    assert policy.list_reservations(status="rejected")[0]["status"] == "rejected"

    policy2, _ledger2, admin2, executor2 = setup_ledgers(tmp_path / "over", set_limits=True)
    payload2 = create_approval_payload(cost=300)
    grant2 = grant_exact(admin2, payload2, max_amount_minor=250)
    with pytest.raises(ProviderDispatchPolicyError, match="adequate VND cap"):
        reserve(policy2, executor2, grant2, payload2)
    assert executor2.get_reservation_by_key(
        "pdp-" + __import__("hashlib").sha256(
            f"{PROVIDER}\0provider-run-one".encode()
        ).hexdigest()
    ) is None


def test_dispatch_reservation_is_idempotent_and_cannot_be_replayed(tmp_path):
    policy, _ledger, admin, executor = setup_ledgers(tmp_path)
    payload = create_approval_payload()
    grant = grant_exact(admin, payload)

    first = reserve(policy, executor, grant, payload)
    assert first["status"] == "reserved"
    with pytest.raises(ProviderDispatchPolicyError, match="already exists"):
        reserve(policy, executor, grant, payload)
    assert len(policy.list_reservations()) == 1


def test_dispatch_settlement_is_bounded_and_idempotent(tmp_path):
    policy, _ledger, admin, executor = setup_ledgers(tmp_path)
    payload = create_approval_payload()
    grant = grant_exact(admin, payload)
    reserved = reserve(policy, executor, grant, payload)

    settled = policy.settle_dispatch(
        reserved["reservation_id"],
        approval_executor=executor,
        actual_input_tokens=900,
        actual_output_tokens=400,
        actual_cost_vnd_minor=250,
        actor=ACTOR,
    )
    replay = policy.settle_dispatch(
        reserved["reservation_id"],
        approval_executor=executor,
        actual_input_tokens=900,
        actual_output_tokens=400,
        actual_cost_vnd_minor=250,
        actor=ACTOR,
    )
    assert settled["status"] == "settled"
    assert settled["actual_cost_vnd_minor"] == 250
    assert replay["reservation_id"] == settled["reservation_id"]
    assert executor.get_reservation_by_key(reserved["approval_budget_key"]).actual_amount_minor == 250


def test_dispatch_settlement_rejects_actual_usage_above_reserved_ceilings(tmp_path):
    policy, _ledger, admin, executor = setup_ledgers(tmp_path)
    payload = create_approval_payload()
    grant = grant_exact(admin, payload)
    reserved = reserve(policy, executor, grant, payload)

    with pytest.raises(ProviderDispatchPolicyError, match="input tokens"):
        policy.settle_dispatch(
            reserved["reservation_id"],
            approval_executor=executor,
            actual_input_tokens=1001,
            actual_output_tokens=400,
            actual_cost_vnd_minor=250,
            actor=ACTOR,
        )
    with pytest.raises(ProviderDispatchPolicyError, match="output tokens"):
        policy.settle_dispatch(
            reserved["reservation_id"],
            approval_executor=executor,
            actual_input_tokens=900,
            actual_output_tokens=501,
            actual_cost_vnd_minor=250,
            actor=ACTOR,
        )
    with pytest.raises(ProviderDispatchPolicyError, match="VND cost"):
        policy.settle_dispatch(
            reserved["reservation_id"],
            approval_executor=executor,
            actual_input_tokens=900,
            actual_output_tokens=400,
            actual_cost_vnd_minor=301,
            actor=ACTOR,
        )
    assert policy.get_reservation(reserved["reservation_id"])["status"] == "reserved"


def test_uncertain_provider_outcome_keeps_budget_held_until_reconciled(tmp_path):
    policy, _ledger, admin, executor = setup_ledgers(tmp_path)
    payload = create_approval_payload()
    grant = grant_exact(admin, payload)
    reserved = reserve(policy, executor, grant, payload)

    uncertain = policy.mark_dispatch_uncertain(
        reserved["reservation_id"],
        approval_executor=executor,
        actor=ACTOR,
        reason_code="provider_timeout",
    )
    assert uncertain["status"] == "uncertain"
    budget = executor.get_reservation_by_key(reserved["approval_budget_key"])
    assert budget.status == "reserved"
    with pytest.raises(ProviderDispatchPolicyError, match="confirmation"):
        policy.release_dispatch(
            reserved["reservation_id"],
            approval_executor=executor,
            confirmed_not_sent=False,
            reason_code="known_not_sent",
            actor=ACTOR,
        )
    assert policy.get_reservation(reserved["reservation_id"])["status"] == "uncertain"


def test_dispatch_can_release_only_when_confirmed_not_sent(tmp_path):
    policy, _ledger, admin, executor = setup_ledgers(tmp_path)
    payload = create_approval_payload()
    grant = grant_exact(admin, payload)
    reserved = reserve(policy, executor, grant, payload)

    released = policy.release_dispatch(
        reserved["reservation_id"],
        approval_executor=executor,
        confirmed_not_sent=True,
        reason_code="connection_failed_before_send",
        actor=ACTOR,
    )
    assert released["status"] == "released"
    assert executor.get_reservation_by_key(reserved["approval_budget_key"]).status == "released"


def test_reconciliation_links_a_budget_reserved_before_local_commit(tmp_path):
    policy, ledger, admin, executor = setup_ledgers(tmp_path)
    payload = create_approval_payload()
    grant = grant_exact(admin, payload)
    budget_key = "pdp-" + __import__("hashlib").sha256(
        f"{PROVIDER}\0provider-crash-recovery".encode()
    ).hexdigest()
    fingerprint = request_fingerprint(payload)
    target = f"{PROVIDER}:{MODEL}"
    budget = executor.reserve(
        approval_id=grant.approval_id,
        idempotency_key=budget_key,
        action="call_ai_provider",
        target=target,
        request_hash=fingerprint,
        amount_minor=300,
        currency="VND",
        scope="provider_openai",
        actor=ACTOR,
    )
    now = datetime.now(timezone.utc).isoformat()
    reservation_id = "5d8c1dd4-9202-4cf1-9b3d-a4bded96e93d"
    with policy._connect() as conn:
        conn.execute(
            """
            INSERT INTO provider_dispatch_reservations(
                reservation_id, idempotency_key, approval_budget_key, approval_id,
                budget_reservation_id, provider_name, model_name, agent_id, run_id,
                correlation_id, agent_registry_version, agent_role, adapter_version,
                source_branch, source_sha, task_contract_sha256, model_input_sha256,
                data_classification, requested_input_tokens, requested_output_tokens,
                estimated_cost_vnd_minor, policy_version, request_sha256,
                actual_input_tokens, actual_output_tokens, actual_cost_vnd_minor,
                status, created_at, updated_at
            ) VALUES (
                ?, ?, ?, ?, NULL,
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                NULL, NULL, NULL, 'pending_approval', ?, ?
            )
            """,
            (
                reservation_id,
                "provider-crash-recovery",
                budget_key,
                grant.approval_id,
                PROVIDER,
                MODEL,
                AGENT,
                RUN_ID,
                payload["correlation_id"] if "payload" in locals() else approved_payload["correlation_id"],
                payload["agent_registry_version"] if "payload" in locals() else approved_payload["agent_registry_version"],
                payload["agent_role"] if "payload" in locals() else approved_payload["agent_role"],
                payload["adapter_version"] if "payload" in locals() else approved_payload["adapter_version"],
                payload["source_branch"] if "payload" in locals() else approved_payload["source_branch"],
                payload["source_sha"] if "payload" in locals() else approved_payload["source_sha"],
                payload["task_contract_sha256"] if "payload" in locals() else approved_payload["task_contract_sha256"],
                payload["model_input_sha256"] if "payload" in locals() else approved_payload["model_input_sha256"],
                "public_business_information",
                1000,
                500,
                300,
                payload["policy_version"],
                fingerprint,
                now,
                now,
            ),
        )
    reconciled = policy.reconcile_pending_dispatch(
        "provider-crash-recovery",
        approval_executor=executor,
        actor=ACTOR,
    )
    assert reconciled["status"] == "reserved"
    assert reconciled["budget_reservation_id"] == budget.reservation_id


def test_reconciliation_rejects_a_budget_record_with_a_different_approved_identity(tmp_path):
    policy, _ledger, admin, executor = setup_ledgers(tmp_path)
    approved_payload = create_approval_payload(policy_version=2)
    approved_grant = grant_exact(admin, approved_payload)
    different_payload = create_approval_payload(policy_version=3)
    different_grant = grant_exact(admin, different_payload)

    idempotency_key = "provider-recovery-identity-mismatch"
    budget_key = "pdp-" + __import__("hashlib").sha256(
        f"{PROVIDER}\0{idempotency_key}".encode()
    ).hexdigest()
    different_fingerprint = request_fingerprint(different_payload)
    budget = executor.reserve(
        approval_id=different_grant.approval_id,
        idempotency_key=budget_key,
        action="call_ai_provider",
        target=f"{PROVIDER}:{MODEL}",
        request_hash=different_fingerprint,
        amount_minor=300,
        currency="VND",
        scope="provider_openai",
        actor=ACTOR,
    )
    fingerprint = request_fingerprint(approved_payload)
    now = datetime.now(timezone.utc).isoformat()
    with policy._connect() as conn:
        conn.execute(
            """
            INSERT INTO provider_dispatch_reservations(
                reservation_id, idempotency_key, approval_budget_key, approval_id,
                budget_reservation_id, provider_name, model_name, agent_id, run_id,
                correlation_id, agent_registry_version, agent_role, adapter_version,
                source_branch, source_sha, task_contract_sha256, model_input_sha256,
                data_classification, requested_input_tokens, requested_output_tokens,
                estimated_cost_vnd_minor, policy_version, request_sha256,
                actual_input_tokens, actual_output_tokens, actual_cost_vnd_minor,
                status, created_at, updated_at
            ) VALUES (
                ?, ?, ?, ?, NULL,
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                NULL, NULL, NULL, 'pending_approval', ?, ?
            )
            """,
            (
                "a1e8f3bb-cf20-4b43-9762-c1877e7cc28a",
                idempotency_key,
                budget_key,
                approved_grant.approval_id,
                PROVIDER,
                MODEL,
                AGENT,
                RUN_ID,
                payload["correlation_id"] if "payload" in locals() else approved_payload["correlation_id"],
                payload["agent_registry_version"] if "payload" in locals() else approved_payload["agent_registry_version"],
                payload["agent_role"] if "payload" in locals() else approved_payload["agent_role"],
                payload["adapter_version"] if "payload" in locals() else approved_payload["adapter_version"],
                payload["source_branch"] if "payload" in locals() else approved_payload["source_branch"],
                payload["source_sha"] if "payload" in locals() else approved_payload["source_sha"],
                payload["task_contract_sha256"] if "payload" in locals() else approved_payload["task_contract_sha256"],
                payload["model_input_sha256"] if "payload" in locals() else approved_payload["model_input_sha256"],
                "public_business_information",
                1000,
                500,
                300,
                approved_payload["policy_version"],
                fingerprint,
                now,
                now,
            ),
        )

    with pytest.raises(ProviderDispatchPolicyError, match="identity does not match"):
        policy.reconcile_pending_dispatch(
            idempotency_key,
            approval_executor=executor,
            actor=ACTOR,
        )

    local = policy.get_reservation_by_key(idempotency_key)
    assert local["status"] == "pending_approval"
    assert local["budget_reservation_id"] is None
    assert budget.status == "reserved"


def test_reconcile_pending_without_budget_does_not_guess_or_enable_dispatch(tmp_path):
    policy, _ledger, admin, executor = setup_ledgers(tmp_path)
    payload = create_approval_payload()
    grant = grant_exact(admin, payload)
    reservation_id = "5d8c1dd4-9202-4cf1-9b3d-a4bded96e93d"
    now = datetime.now(timezone.utc).isoformat()
    with policy._connect() as conn:
        conn.execute(
            """
            INSERT INTO provider_dispatch_reservations(
                reservation_id, idempotency_key, approval_budget_key, approval_id,
                budget_reservation_id, provider_name, model_name, agent_id, run_id,
                correlation_id, agent_registry_version, agent_role, adapter_version,
                source_branch, source_sha, task_contract_sha256, model_input_sha256,
                data_classification, requested_input_tokens, requested_output_tokens,
                estimated_cost_vnd_minor, policy_version, request_sha256,
                actual_input_tokens, actual_output_tokens, actual_cost_vnd_minor,
                status, created_at, updated_at
            ) VALUES (
                ?, ?, ?, ?, NULL,
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                NULL, NULL, NULL, 'pending_approval', ?, ?
            )
            """,
            (
                reservation_id,
                "provider-no-budget-recovery",
                "pdp-no-such-budget",
                grant.approval_id,
                PROVIDER,
                MODEL,
                AGENT,
                RUN_ID,
                payload["correlation_id"] if "payload" in locals() else approved_payload["correlation_id"],
                payload["agent_registry_version"] if "payload" in locals() else approved_payload["agent_registry_version"],
                payload["agent_role"] if "payload" in locals() else approved_payload["agent_role"],
                payload["adapter_version"] if "payload" in locals() else approved_payload["adapter_version"],
                payload["source_branch"] if "payload" in locals() else approved_payload["source_branch"],
                payload["source_sha"] if "payload" in locals() else approved_payload["source_sha"],
                payload["task_contract_sha256"] if "payload" in locals() else approved_payload["task_contract_sha256"],
                payload["model_input_sha256"] if "payload" in locals() else approved_payload["model_input_sha256"],
                "public_business_information",
                1000,
                500,
                300,
                payload["policy_version"],
                request_fingerprint(payload),
                now,
                now,
            ),
        )
    pending = policy.reconcile_pending_dispatch(
        "provider-no-budget-recovery",
        approval_executor=executor,
        actor=ACTOR,
    )
    assert pending["status"] == "pending_approval"
    assert pending["budget_reservation_id"] is None



def test_owner_provider_reservation_audit_routes_are_protected_and_no_store(
    monkeypatch, tmp_path
):
    policy, _ledger, _admin, _executor = setup_ledgers(tmp_path)
    owner_key = "provider-reservation-audit-owner-" + "y" * 32
    monkeypatch.setattr(api, "provider_dispatch_policy_ledger", policy)
    monkeypatch.setattr(
        api,
        "settings",
        replace(
            api.settings,
            app_env="development",
            app_api_key="ordinary-provider-reservation-key",
            owner_admin_api_key=owner_key,
            owner_approver_id=ACTOR,
            demo_mode=True,
            embedded_worker_enabled=False,
        ),
    )

    with TestClient(api.app) as client:
        no_auth = client.get("/v1/owner/provider-dispatch/reservations")
        ordinary = client.get(
            "/v1/owner/provider-dispatch/reservations",
            headers={"Authorization": "Bearer ordinary-provider-reservation-key"},
        )
        empty = client.get(
            "/v1/owner/provider-dispatch/reservations",
            headers={"Authorization": f"Bearer {owner_key}"},
        )
        bad_filter = client.get(
            "/v1/owner/provider-dispatch/reservations?status=running",
            headers={"Authorization": f"Bearer {owner_key}"},
        )
        missing = client.get(
            "/v1/owner/provider-dispatch/reservations/not-found",
            headers={"Authorization": f"Bearer {owner_key}"},
        )

    assert no_auth.status_code == 401
    assert ordinary.status_code == 401
    assert empty.status_code == 200
    assert empty.headers["cache-control"] == "no-store, max-age=0"
    assert empty.headers["pragma"] == "no-cache"
    assert empty.json()["count"] == 0
    assert empty.json()["provider_dispatch_enabled"] is False
    assert empty.json()["execution_enabled"] is False
    assert bad_filter.status_code == 422
    assert missing.status_code == 404

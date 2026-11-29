from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import threading

import pytest

from ai_company.llm.contracts import GenerationRequest
from ai_company.llm.data_sharing import (
    DataShareGrantConflict,
    DataShareGrantExhausted,
    DataShareNotAuthorized,
    DenyAllProviderDataSharingGate,
    ProviderDataSharingAdmin,
    ProviderDataSharingExecutor,
    ProviderDataSharingLedger,
    payload_fingerprint,
)

NOW = datetime(2026, 11, 29, 1, 0, tzinfo=timezone.utc)


def request(system="system prompt", user="private repository excerpt"):
    return GenerationRequest(system, user, 256)


def grant(admin, req=None, *, task_id="task_code_review", provider="openai",
          model="test-model", uses=1, expiry=NOW + timedelta(days=1)):
    exact = req or request()
    digest, size = payload_fingerprint(exact.system_prompt, exact.user_prompt)
    return admin.create_grant(
        task_id=task_id,
        provider=provider,
        model=model,
        payload_sha256=digest,
        max_payload_bytes=size,
        expires_at=expiry,
        max_uses=uses,
        approved_by="configured-owner",
        approval_reference="owner-data-review-2026-001",
        now=NOW,
    )


def setup(tmp_path):
    ledger = ProviderDataSharingLedger(str(tmp_path / "data-sharing.sqlite3"))
    return ledger, ProviderDataSharingAdmin(ledger), ProviderDataSharingExecutor(ledger)


def test_payload_fingerprint_is_deterministic_and_changes_for_any_prompt_change():
    first = payload_fingerprint("system", "payload")
    same = payload_fingerprint("system", "payload")
    different = payload_fingerprint("system edited", "payload")
    assert first == same
    assert first[0] != different[0]
    assert first[1] == len('{"system_prompt":"system","user_prompt":"payload"}'.encode())


def test_exact_owner_grant_authorizes_only_the_bound_task_provider_model_and_payload(tmp_path):
    ledger, admin, executor = setup(tmp_path)
    approved = request()
    grant(admin, approved)
    permit = executor.authorize("openai", "test-model", approved, "task_code_review", now=NOW)
    assert permit.provider == "openai"
    assert permit.model == "test-model"
    assert permit.task_id == "task_code_review"
    assert permit.use_number == 1

    for provider, model, task_id, changed in (
        ("anthropic", "test-model", "task_code_review", approved),
        ("openai", "different-model", "task_code_review", approved),
        ("openai", "test-model", "different_task", approved),
        ("openai", "test-model", "task_code_review", request(user="edited payload")),
    ):
        with pytest.raises(DataShareNotAuthorized):
            executor.authorize(provider, model, changed, task_id, now=NOW)


def test_uuid_review_ids_are_supported_by_exact_data_sharing_grants(tmp_path):
    _ledger, admin, executor = setup(tmp_path)
    approved = request()
    task_id = "123e4567-e89b-12d3-a456-426614174000"
    grant(admin, approved, task_id=task_id)
    permit = executor.authorize("openai", "test-model", approved, task_id, now=NOW)
    assert permit.task_id == task_id


def test_data_sharing_grant_is_consumed_once_and_cannot_be_replayed(tmp_path):
    _ledger, admin, executor = setup(tmp_path)
    approved = request()
    grant(admin, approved, uses=1)
    executor.authorize("openai", "test-model", approved, "task_code_review", now=NOW)
    with pytest.raises(DataShareGrantExhausted):
        executor.authorize("openai", "test-model", approved, "task_code_review", now=NOW)


def test_data_sharing_grant_rejects_payloads_above_approved_byte_limit(tmp_path):
    _ledger, admin, executor = setup(tmp_path)
    approved = request()
    digest, _ = payload_fingerprint(approved.system_prompt, approved.user_prompt)
    admin.create_grant(
        task_id="task_code_review",
        provider="openai",
        model="test-model",
        payload_sha256=digest,
        max_payload_bytes=5,
        expires_at=NOW + timedelta(days=1),
        max_uses=1,
        approved_by="configured-owner",
        approval_reference="owner-data-review-2026-001",
        now=NOW,
    )
    with pytest.raises(DataShareNotAuthorized, match="byte ceiling"):
        executor.authorize("openai", "test-model", approved, "task_code_review", now=NOW)


def test_expired_and_revoked_grants_cannot_authorize_data_sharing(tmp_path):
    ledger, admin, executor = setup(tmp_path)
    expired = grant(admin, request(system="old", user="expired"),
                    expiry=NOW - timedelta(seconds=1), now=NOW - timedelta(days=2))
    with pytest.raises(DataShareNotAuthorized):
        executor.authorize("openai", "test-model", request("old", "expired"), "task_code_review", now=NOW)

    active = grant(admin, request("new", "revoke"))
    assert admin.revoke(active.grant_id, revoked_by="configured-owner", now=NOW) is True
    assert admin.revoke(active.grant_id, revoked_by="configured-owner", now=NOW) is False
    with pytest.raises(DataShareNotAuthorized):
        executor.authorize("openai", "test-model", request("new", "revoke"), "task_code_review", now=NOW)


def test_duplicate_active_exact_scope_grants_are_rejected(tmp_path):
    _ledger, admin, _executor = setup(tmp_path)
    approved = request()
    grant(admin, approved)
    with pytest.raises(DataShareGrantConflict):
        grant(admin, approved, uses=2)


def test_deny_all_gate_blocks_all_provider_data_sharing_by_default():
    with pytest.raises(DataShareNotAuthorized):
        DenyAllProviderDataSharingGate().authorize(
            "openai", "test-model", request(), "task_code_review"
        )


def test_owner_admin_and_provider_executor_have_separate_capabilities(tmp_path):
    _ledger, admin, executor = setup(tmp_path)
    assert hasattr(admin, "create_grant")
    assert hasattr(admin, "revoke")
    assert not hasattr(executor, "create_grant")
    assert not hasattr(executor, "revoke")


def test_prompt_text_is_not_persisted_in_data_sharing_database(tmp_path):
    ledger, admin, executor = setup(tmp_path)
    approved = request("distinct-system-secret-fragment", "distinct-private-source-fragment")
    grant(admin, approved)
    executor.authorize("openai", "test-model", approved, "task_code_review", now=NOW)
    with ledger._connect() as connection:
        rows = connection.execute(
            "SELECT details_json FROM provider_data_share_events"
        ).fetchall()
        grants = connection.execute(
            "SELECT payload_sha256 FROM provider_data_share_grants"
        ).fetchall()
    persisted = " ".join(row["details_json"] for row in rows)
    persisted += " ".join(row["payload_sha256"] for row in grants)
    assert "distinct-system-secret-fragment" not in persisted
    assert "distinct-private-source-fragment" not in persisted


def test_concurrent_authorization_cannot_exceed_one_use(tmp_path):
    _ledger, admin, executor = setup(tmp_path)
    approved = request("concurrent", "single-use")
    grant(admin, approved, uses=1)
    barrier = threading.Barrier(4)

    def authorize(_):
        barrier.wait()
        try:
            return executor.authorize("openai", "test-model", approved, "task_code_review", now=NOW)
        except DataShareGrantExhausted:
            return None

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(authorize, range(4)))
    assert sum(item is not None for item in results) == 1

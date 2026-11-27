from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest

from ai_company.approvals import (
    ApprovalError,
    ApprovalExhausted,
    ApprovalExpired,
    ApprovalScopeMismatch,
    BudgetExceeded,
    BudgetLimitMissing,
    ApprovalAdmin,
    ApprovalExecutor,
    ApprovalLedger,
    ReservationConflict,
    request_fingerprint,
)
from ai_company.governance import ActionClass


NOW = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)


def make_grant(
    admin,
    *,
    action="publish_post",
    target="https://example.com/channel/123",
    payload=None,
    max_amount_minor=None,
    currency=None,
    action_class=None,
    max_uses=1,
    expiry=NOW + timedelta(hours=1),
):
    payload = payload or {"body": "Approved exact message"}
    if action_class is None:
        action_class = ActionClass.FINANCIAL if max_amount_minor is not None else ActionClass.EXTERNAL_WRITE
    return admin.grant(
        action=action,
        action_class=action_class,
        target=target,
        request_hash=request_fingerprint(payload),
        expires_at=expiry,
        approved_by="owner",
        approval_reference="manual-owner-approval-001",
        max_uses=max_uses,
        max_amount_minor=max_amount_minor,
        currency=currency,
        now=NOW,
    )


def reserve(executor, grant, *, key="action:001", action="publish_post",
            target="https://example.com/channel/123", payload=None,
            amount_minor=0, currency=None, scope="global"):
    payload = payload or {"body": "Approved exact message"}
    return executor.reserve(
        approval_id=grant.approval_id,
        idempotency_key=key,
        action=action,
        target=target,
        request_hash=request_fingerprint(payload),
        amount_minor=amount_minor,
        currency=currency,
        scope=scope,
        actor="worker",
        now=NOW,
    )


def test_request_fingerprint_is_canonical_and_rejects_non_json():
    assert request_fingerprint({"b": 2, "a": 1}) == request_fingerprint({"a": 1, "b": 2})
    assert request_fingerprint({"text": "approved"}) != request_fingerprint({"text": "edited"})
    with pytest.raises(ValueError):
        request_fingerprint({"amount": float("nan")})
    with pytest.raises(ValueError):
        request_fingerprint({1: "non-string object key"})


def test_approval_requires_exact_action_destination_and_payload(tmp_path):
    ledger = ApprovalLedger(str(tmp_path / "governance.sqlite3"))
    admin = ApprovalAdmin(ledger)
    executor = ApprovalExecutor(ledger)
    grant = make_grant(admin)

    with pytest.raises(ApprovalScopeMismatch):
        reserve(executor, grant, target="https://example.com/channel/other")
    with pytest.raises(ApprovalScopeMismatch):
        reserve(executor, grant, payload={"body": "Different message"})

    saved = ledger.get_approval(grant.approval_id)
    assert saved is not None
    assert saved.use_count == 0

    authorized = reserve(executor, grant)
    assert authorized.status == "reserved"
    assert authorized.action == "publish_post"
    assert authorized.target == "https://example.com/channel/123"


def test_expired_and_revoked_approvals_are_rejected(tmp_path):
    ledger = ApprovalLedger(str(tmp_path / "governance.sqlite3"))
    admin = ApprovalAdmin(ledger)
    executor = ApprovalExecutor(ledger)
    expired = make_grant(admin, expiry=NOW)
    with pytest.raises(ApprovalExpired):
        reserve(executor, expired, key="expired:1")

    active = make_grant(admin, payload={"body": "Revoke me"})
    assert admin.revoke(active.approval_id, revoked_by="owner", now=NOW)
    with pytest.raises(ApprovalExpired):
        reserve(executor,
            active,
            key="revoked:1",
            payload={"body": "Revoke me"},
        )


def test_approval_use_count_is_bounded(tmp_path):
    ledger = ApprovalLedger(str(tmp_path / "governance.sqlite3"))
    admin = ApprovalAdmin(ledger)
    executor = ApprovalExecutor(ledger)
    grant = make_grant(admin, max_uses=1)

    reserve(executor, grant, key="once:1")
    with pytest.raises(ApprovalExhausted):
        reserve(executor, grant, key="once:2")


def test_idempotency_blocks_replay_of_an_outstanding_side_effect(tmp_path):
    ledger = ApprovalLedger(str(tmp_path / "governance.sqlite3"))
    admin = ApprovalAdmin(ledger)
    executor = ApprovalExecutor(ledger)
    grant = make_grant(admin, max_uses=1)

    first = reserve(executor, grant, key="idempotent:1")
    with pytest.raises(ReservationConflict, match="outstanding reservation"):
        reserve(executor, grant, key="idempotent:1")
    restored = ledger.get_reservation(first.reservation_id)
    assert restored is not None
    assert restored.status == "reserved"
    assert executor.get_reservation_by_key("idempotent:1").reservation_id == first.reservation_id
    assert ledger.get_approval(grant.approval_id).use_count == 1

    with pytest.raises(ReservationConflict):
        reserve(executor, grant, key="idempotent:1", target="https://different.example/")


def test_spending_fails_closed_without_both_budget_limits(tmp_path):
    ledger = ApprovalLedger(str(tmp_path / "governance.sqlite3"))
    admin = ApprovalAdmin(ledger)
    executor = ApprovalExecutor(ledger)
    grant = make_grant(
        admin,
        action="purchase_service",
        target="vendor:service-plan",
        payload={"plan": "basic"},
        max_amount_minor=10_000,
        currency="VND",
    )

    with pytest.raises(BudgetLimitMissing):
        reserve(executor,
            grant,
            key="spend:no-limit",
            action="purchase_service",
            target="vendor:service-plan",
            payload={"plan": "basic"},
            amount_minor=5_000,
            currency="VND",
        )
    assert ledger.get_approval(grant.approval_id).use_count == 0


def test_daily_budget_cap_blocks_additional_reservation(tmp_path):
    ledger = ApprovalLedger(str(tmp_path / "governance.sqlite3"))
    admin = ApprovalAdmin(ledger)
    executor = ApprovalExecutor(ledger)
    admin.set_budget_limit(
        scope="global", period="daily", currency="VND",
        limit_minor=10_000, configured_by="owner", now=NOW,
    )
    admin.set_budget_limit(
        scope="global", period="monthly", currency="VND",
        limit_minor=30_000, configured_by="owner", now=NOW,
    )

    one = make_grant(
        admin, action="purchase_service", target="vendor:a",
        payload={"sku": "a"}, max_amount_minor=10_000, currency="VND",
    )
    two = make_grant(
        admin, action="purchase_service", target="vendor:b",
        payload={"sku": "b"}, max_amount_minor=10_000, currency="VND",
    )
    reserve(executor, one, key="daily:1", action="purchase_service", target="vendor:a",
        payload={"sku": "a"}, amount_minor=7_000, currency="VND",
    )
    with pytest.raises(BudgetExceeded):
        reserve(executor, two, key="daily:2", action="purchase_service", target="vendor:b",
            payload={"sku": "b"}, amount_minor=4_000, currency="VND",
        )


def test_monthly_budget_cap_is_enforced_independently(tmp_path):
    ledger = ApprovalLedger(str(tmp_path / "governance.sqlite3"))
    admin = ApprovalAdmin(ledger)
    executor = ApprovalExecutor(ledger)
    admin.set_budget_limit(
        scope="global", period="daily", currency="VND",
        limit_minor=30_000, configured_by="owner", now=NOW,
    )
    admin.set_budget_limit(
        scope="global", period="monthly", currency="VND",
        limit_minor=10_000, configured_by="owner", now=NOW,
    )

    one = make_grant(
        admin, action="purchase_service", target="vendor:a",
        payload={"sku": "a"}, max_amount_minor=10_000, currency="VND",
    )
    two = make_grant(
        admin, action="purchase_service", target="vendor:b",
        payload={"sku": "b"}, max_amount_minor=10_000, currency="VND",
    )
    reserve(executor, one, key="monthly:1", action="purchase_service", target="vendor:a",
        payload={"sku": "a"}, amount_minor=7_000, currency="VND",
    )
    with pytest.raises(BudgetExceeded):
        reserve(executor, two, key="monthly:2", action="purchase_service", target="vendor:b",
            payload={"sku": "b"}, amount_minor=4_000, currency="VND",
        )


def test_budget_reservation_is_settled_only_at_or_below_reserved_amount(tmp_path):
    ledger = ApprovalLedger(str(tmp_path / "governance.sqlite3"))
    admin = ApprovalAdmin(ledger)
    executor = ApprovalExecutor(ledger)
    admin.set_budget_limit(
        scope="global", period="daily", currency="VND",
        limit_minor=20_000, configured_by="owner", now=NOW,
    )
    admin.set_budget_limit(
        scope="global", period="monthly", currency="VND",
        limit_minor=30_000, configured_by="owner", now=NOW,
    )
    grant = make_grant(
        admin,
        action="purchase_service",
        target="vendor:basic-plan",
        payload={"plan": "basic"},
        max_amount_minor=10_000,
        currency="VND",
    )
    held = reserve(executor, grant, key="settle:1",
        action="purchase_service", target="vendor:basic-plan",
        payload={"plan": "basic"}, amount_minor=8_000, currency="VND",
    )

    with pytest.raises(BudgetExceeded):
        executor.settle(held.reservation_id, actual_amount_minor=8_001, actor="worker", now=NOW)

    settled = executor.settle(
        held.reservation_id,
        actual_amount_minor=6_500,
        actor="worker",
        now=NOW + timedelta(seconds=1),
    )
    assert settled.status == "committed"
    assert settled.amount_minor == 6_500
    repeated = executor.settle(
        held.reservation_id,
        actual_amount_minor=6_500,
        actor="worker",
        now=NOW + timedelta(seconds=2),
    )
    assert repeated.status == "committed"
    committed_by_key = executor.get_reservation_by_key("settle:1")
    assert committed_by_key is not None
    assert committed_by_key.status == "committed"
    with pytest.raises(ReservationConflict, match="already committed"):
        reserve(
            executor,
            grant,
            key="settle:1",
            action="purchase_service",
            target="vendor:basic-plan",
            payload={"plan": "basic"},
            amount_minor=8_000,
            currency="VND",
        )
    with pytest.raises(ReservationConflict):
        executor.settle(
            held.reservation_id,
            actual_amount_minor=6_000,
            actor="worker",
            now=NOW + timedelta(seconds=3),
        )


def test_release_is_explicit_and_does_not_refund_approval_use(tmp_path):
    ledger = ApprovalLedger(str(tmp_path / "governance.sqlite3"))
    admin = ApprovalAdmin(ledger)
    executor = ApprovalExecutor(ledger)
    grant = make_grant(admin, max_uses=2)
    held = reserve(executor, grant, key="release:1")

    released = executor.release(
        held.reservation_id,
        reason_code="action_not_sent",
        actor="operator",
        now=NOW + timedelta(seconds=1),
    )
    assert released.status == "released"
    with pytest.raises(ReservationConflict):
        reserve(executor, grant, key="release:1")
    assert ledger.get_approval(grant.approval_id).use_count == 1


def test_approval_creation_requires_future_expiry_and_bounded_uses(tmp_path):
    ledger = ApprovalLedger(str(tmp_path / "governance.sqlite3"))
    admin = ApprovalAdmin(ledger)
    executor = ApprovalExecutor(ledger)
    with pytest.raises(ValueError):
        make_grant(admin, expiry=NOW - timedelta(seconds=1))
    with pytest.raises(ValueError):
        make_grant(admin, max_uses=11)



def test_financial_approval_requires_positive_amount_and_matching_currency(tmp_path):
    ledger = ApprovalLedger(str(tmp_path / "governance.sqlite3"))
    admin = ApprovalAdmin(ledger)
    executor = ApprovalExecutor(ledger)
    admin.set_budget_limit(
        scope="global", period="daily", currency="VND",
        limit_minor=10_000, configured_by="owner", now=NOW,
    )
    admin.set_budget_limit(
        scope="global", period="monthly", currency="VND",
        limit_minor=20_000, configured_by="owner", now=NOW,
    )
    grant = make_grant(
        admin,
        action="purchase_service",
        action_class=ActionClass.FINANCIAL,
        target="vendor:plan",
        payload={"plan": "basic"},
        max_amount_minor=10_000,
        currency="VND",
    )
    with pytest.raises(BudgetExceeded):
        reserve(executor, grant, key="financial:zero",
            action="purchase_service", target="vendor:plan",
            payload={"plan": "basic"}, amount_minor=0,
        )
    with pytest.raises(BudgetExceeded):
        reserve(executor, grant, key="financial:wrong-currency",
            action="purchase_service", target="vendor:plan",
            payload={"plan": "basic"}, amount_minor=1, currency="USD",
        )


def test_nonfinancial_approval_cannot_reserve_spend(tmp_path):
    ledger = ApprovalLedger(str(tmp_path / "governance.sqlite3"))
    admin = ApprovalAdmin(ledger)
    executor = ApprovalExecutor(ledger)
    grant = make_grant(
        admin,
        action="publish_post",
        action_class=ActionClass.EXTERNAL_WRITE,
        max_amount_minor=None,
        currency=None,
    )
    with pytest.raises(BudgetExceeded):
        reserve(executor, grant, key="nonfinancial:spend", amount_minor=1, currency="VND")


def test_identity_and_security_actions_cannot_be_granted_to_worker(tmp_path):
    ledger = ApprovalLedger(str(tmp_path / "governance.sqlite3"))
    admin = ApprovalAdmin(ledger)
    executor = ApprovalExecutor(ledger)
    with pytest.raises(ApprovalError):
        make_grant(admin, action_class=ActionClass.IDENTITY_OR_LEGAL)
    with pytest.raises(ApprovalError):
        make_grant(admin, action_class=ActionClass.SECURITY_SENSITIVE)



def test_existing_unfinished_reservation_cannot_resume_after_revoke(tmp_path):
    ledger = ApprovalLedger(str(tmp_path / "governance.sqlite3"))
    admin = ApprovalAdmin(ledger)
    executor = ApprovalExecutor(ledger)
    grant = make_grant(
        admin,
        payload={"body": "Revoke before execution"},
        max_uses=2,
    )
    held = reserve(executor,
        grant,
        key="resume:after-revoke",
        payload={"body": "Revoke before execution"},
    )
    assert held.status == "reserved"
    assert admin.revoke(grant.approval_id, revoked_by="owner", now=NOW)

    with pytest.raises(ApprovalExpired):
        reserve(executor,
            grant,
            key="resume:after-revoke",
            payload={"body": "Revoke before execution"},
        )


def test_existing_unfinished_reservation_cannot_resume_after_expiry(tmp_path):
    ledger = ApprovalLedger(str(tmp_path / "governance.sqlite3"))
    admin = ApprovalAdmin(ledger)
    executor = ApprovalExecutor(ledger)
    grant = make_grant(
        admin,
        payload={"body": "Expires before execution"},
        expiry=NOW + timedelta(seconds=5),
    )
    held = reserve(executor,
        grant,
        key="resume:after-expiry",
        payload={"body": "Expires before execution"},
    )
    assert held.status == "reserved"

    with pytest.raises(ApprovalExpired):
        executor.reserve(
            approval_id=grant.approval_id,
            idempotency_key="resume:after-expiry",
            action="publish_post",
            target="https://example.com/channel/123",
            request_hash=request_fingerprint({"body": "Expires before execution"}),
            actor="worker",
            now=NOW + timedelta(seconds=6),
        )


def test_approval_target_rejects_embedded_credentials_and_http(tmp_path):
    ledger = ApprovalLedger(str(tmp_path / "governance.sqlite3"))
    admin = ApprovalAdmin(ledger)
    executor = ApprovalExecutor(ledger)
    with pytest.raises(ValueError):
        make_grant(admin, target="https://user:pass@example.com/private")
    with pytest.raises(ValueError):
        make_grant(admin, target="http://example.com/unsafe")



def test_concurrent_reservations_cannot_overspend_daily_budget(tmp_path):
    ledger = ApprovalLedger(str(tmp_path / "governance.sqlite3"))
    admin = ApprovalAdmin(ledger)
    executor = ApprovalExecutor(ledger)
    admin.set_budget_limit(
        scope="global", period="daily", currency="VND",
        limit_minor=10_000, configured_by="owner", now=NOW,
    )
    admin.set_budget_limit(
        scope="global", period="monthly", currency="VND",
        limit_minor=30_000, configured_by="owner", now=NOW,
    )
    grants = [
        make_grant(
            admin,
            action="purchase_service",
            target=f"vendor:concurrent-{index}",
            payload={"sku": str(index)},
            max_amount_minor=10_000,
            currency="VND",
        )
        for index in range(2)
    ]

    def try_reserve(index):
        try:
            reserve(executor,
                grants[index],
                key=f"concurrent:budget:{index}",
                action="purchase_service",
                target=f"vendor:concurrent-{index}",
                payload={"sku": str(index)},
                amount_minor=7_000,
                currency="VND",
            )
            return True
        except BudgetExceeded:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(try_reserve, range(2)))
    assert sum(results) == 1


def test_concurrent_reservations_cannot_exceed_approval_use_count(tmp_path):
    ledger = ApprovalLedger(str(tmp_path / "governance.sqlite3"))
    admin = ApprovalAdmin(ledger)
    executor = ApprovalExecutor(ledger)
    payload = {"body": "One allowed publication"}
    grant = make_grant(admin, payload=payload, max_uses=1)

    def try_reserve(key):
        try:
            reserve(executor, grant, key=key, payload=payload)
            return True
        except ApprovalExhausted:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(try_reserve, ("concurrent:one", "concurrent:two")))
    assert sum(results) == 1
    assert ledger.get_approval(grant.approval_id).use_count == 1



def test_concurrent_reservations_cannot_overspend_daily_budget(tmp_path):
    ledger = ApprovalLedger(str(tmp_path / "governance.sqlite3"))
    admin = ApprovalAdmin(ledger)
    executor = ApprovalExecutor(ledger)
    admin.set_budget_limit(
        scope="global", period="daily", currency="VND",
        limit_minor=10_000, configured_by="owner", now=NOW,
    )
    admin.set_budget_limit(
        scope="global", period="monthly", currency="VND",
        limit_minor=30_000, configured_by="owner", now=NOW,
    )
    grants = [
        make_grant(
            admin,
            action="purchase_service",
            target=f"vendor:concurrent-{index}",
            payload={"sku": str(index)},
            max_amount_minor=10_000,
            currency="VND",
        )
        for index in range(2)
    ]

    def try_reserve(index):
        try:
            reserve(executor,
                grants[index],
                key=f"concurrent:budget:{index}",
                action="purchase_service",
                target=f"vendor:concurrent-{index}",
                payload={"sku": str(index)},
                amount_minor=7_000,
                currency="VND",
            )
            return True
        except BudgetExceeded:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(try_reserve, range(2)))
    assert sum(results) == 1


def test_concurrent_reservations_cannot_exceed_approval_use_count(tmp_path):
    ledger = ApprovalLedger(str(tmp_path / "governance.sqlite3"))
    admin = ApprovalAdmin(ledger)
    executor = ApprovalExecutor(ledger)
    payload = {"body": "One allowed publication"}
    grant = make_grant(admin, payload=payload, max_uses=1)

    def try_reserve(key):
        try:
            reserve(executor, grant, key=key, payload=payload)
            return True
        except ApprovalExhausted:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(try_reserve, ("concurrent:one", "concurrent:two")))
    assert sum(results) == 1
    saved = ledger.get_approval(grant.approval_id)
    assert saved is not None
    assert saved.use_count == 1



def test_action_class_must_match_conservative_action_classifier(tmp_path):
    ledger = ApprovalLedger(str(tmp_path / "governance.sqlite3"))
    admin = ApprovalAdmin(ledger)
    executor = ApprovalExecutor(ledger)
    payload = {"plan": "basic"}
    with pytest.raises(ApprovalScopeMismatch):
        admin.grant(
            action="purchase_service",
            action_class=ActionClass.EXTERNAL_WRITE,
            target="vendor:basic-plan",
            request_hash=request_fingerprint(payload),
            expires_at=NOW + timedelta(hours=1),
            approved_by="owner",
            approval_reference="mismatch",
            now=NOW,
        )
    with pytest.raises(ApprovalScopeMismatch):
        admin.grant(
            action="unknown_action",
            action_class=ActionClass.EXTERNAL_WRITE,
            target="vendor:basic-plan",
            request_hash=request_fingerprint(payload),
            expires_at=NOW + timedelta(hours=1),
            approved_by="owner",
            approval_reference="unknown",
            now=NOW,
        )


def test_only_vnd_budget_units_are_enabled(tmp_path):
    ledger = ApprovalLedger(str(tmp_path / "governance.sqlite3"))
    admin = ApprovalAdmin(ledger)
    executor = ApprovalExecutor(ledger)
    with pytest.raises(ValueError):
        admin.set_budget_limit(
            scope="global", period="daily", currency="USD",
            limit_minor=1000, configured_by="owner", now=NOW,
        )


def test_target_rejects_query_strings_and_fragments(tmp_path):
    ledger = ApprovalLedger(str(tmp_path / "governance.sqlite3"))
    admin = ApprovalAdmin(ledger)
    executor = ApprovalExecutor(ledger)
    with pytest.raises(ValueError):
        make_grant(admin, target="https://example.com/publish?token=secret")
    with pytest.raises(ValueError):
        make_grant(admin, target="https://example.com/publish#fragment")

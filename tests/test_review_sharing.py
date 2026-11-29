from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import sqlite3

import pytest

from ai_company.llm.data_sharing import (
    DataShareGrantConflict,
    DataShareGrantExhausted,
    DataShareNotAuthorized,
)
from ai_company.llm.review_sharing import (
    BusinessReviewSharingAdmin,
    BusinessReviewSharingExecutor,
    BusinessReviewSharingLedger,
    ReviewShareExpired,
    ReviewShareRouteMismatch,
)

NOW = datetime(2026, 11, 29, 1, 0, tzinfo=timezone.utc)
TASK = "123e4567-e89b-12d3-a456-426614174000"
ROUTES = {
    "research": {"provider": "deepseek", "model": "deepseek-test"},
    "strategy": {"provider": "deepseek", "model": "deepseek-test"},
    "critic": {"provider": "groq", "model": "groq-test"},
    "executive": {"provider": "openai", "model": "openai-test"},
}


class Request:
    def __init__(self, system="system prompt", user="public market hypothesis"):
        self.system_prompt = system
        self.user_prompt = user


def setup(tmp_path):
    ledger = BusinessReviewSharingLedger(str(tmp_path / "review-sharing.sqlite3"))
    return ledger, BusinessReviewSharingAdmin(ledger), BusinessReviewSharingExecutor(ledger)


def create(admin, *, routes=None, expiry=NOW + timedelta(minutes=30), max_bytes=100000):
    return admin.create_review_grant(
        task_id=TASK,
        routes=routes or ROUTES,
        data_scope="public_business_information",
        max_payload_bytes=max_bytes,
        expires_at=expiry,
        approved_by="review_owner",
        approval_reference="review-consent-2026-001",
        now=NOW,
    )


def test_one_review_grant_authorizes_each_approved_role_once(tmp_path):
    _ledger, admin, executor = setup(tmp_path)
    grant = create(admin)
    first = executor.authorize(
        "deepseek", "deepseek-test", Request(user="research task"), TASK,
        role="research", now=NOW,
    )
    second = executor.authorize(
        "deepseek", "deepseek-test", Request(user="strategy task"), TASK,
        role="strategy", now=NOW,
    )
    third = executor.authorize(
        "groq", "groq-test", Request(user="critic task"), TASK,
        role="critic", now=NOW,
    )
    fourth = executor.authorize(
        "openai", "openai-test", Request(user="executive task"), TASK,
        role="executive", now=NOW,
    )
    assert grant.max_uses == 4
    assert [first.use_number, second.use_number, third.use_number, fourth.use_number] == [1, 2, 3, 4]
    assert admin.get_grant(TASK)["use_count"] == 4


def test_secondary_research_requires_explicit_fifth_route(tmp_path):
    _ledger, admin, executor = setup(tmp_path)
    routes = dict(ROUTES)
    routes["research_secondary"] = {"provider": "groq", "model": "groq-test"}
    create(admin, routes=routes)
    permit = executor.authorize(
        "groq", "groq-test", Request(user="second opinion"), TASK,
        role="research_secondary", now=NOW,
    )
    assert permit.use_number == 1


@pytest.mark.parametrize(
    ("provider", "model", "role", "task_id"),
    [
        ("openai", "openai-test", "research", TASK),
        ("deepseek", "another-model", "research", TASK),
        ("deepseek", "deepseek-test", "research_secondary", TASK),
        ("deepseek", "deepseek-test", "unknown_role", TASK),
        ("deepseek", "deepseek-test", "research", "different-task-id"),
    ],
)
def test_role_provider_model_and_task_must_match_consent(tmp_path, provider, model, role, task_id):
    _ledger, admin, executor = setup(tmp_path)
    create(admin)
    with pytest.raises(DataShareNotAuthorized):
        executor.authorize(provider, model, Request(), task_id, role=role, now=NOW)


def test_role_cannot_reuse_the_same_review_grant(tmp_path):
    _ledger, admin, executor = setup(tmp_path)
    create(admin)
    executor.authorize("deepseek", "deepseek-test", Request(), TASK, role="research", now=NOW)
    with pytest.raises(DataShareGrantConflict):
        executor.authorize("deepseek", "deepseek-test", Request(user="changed"), TASK, role="research", now=NOW)


def test_grant_refuses_confidential_scope_or_unknown_roles(tmp_path):
    _ledger, admin, _executor = setup(tmp_path)
    with pytest.raises(ValueError, match="public_business_information"):
        admin.create_review_grant(
            task_id=TASK, routes=ROUTES, data_scope="confidential",
            max_payload_bytes=1000, expires_at=NOW + timedelta(minutes=20),
            approved_by="review_owner", approval_reference="review-consent-2026-001", now=NOW,
        )
    invalid = dict(ROUTES)
    invalid["shell"] = {"provider": "openai", "model": "openai-test"}
    with pytest.raises(ValueError, match="unsupported agent role"):
        create(admin, routes=invalid)


def test_prompt_byte_ceiling_and_expiry_are_enforced(tmp_path):
    _ledger, admin, executor = setup(tmp_path)
    create(admin, max_bytes=20)
    with pytest.raises(DataShareNotAuthorized, match="byte ceiling"):
        executor.authorize("deepseek", "deepseek-test", Request(user="x" * 100), TASK, role="research", now=NOW)

    _ledger2, admin2, executor2 = setup(tmp_path / "expired")
    admin2.create_review_grant(
        task_id=TASK,
        routes=ROUTES,
        data_scope="public_business_information",
        max_payload_bytes=100000,
        expires_at=NOW - timedelta(seconds=1),
        approved_by="review_owner",
        approval_reference="review-consent-2026-001",
        now=NOW - timedelta(minutes=5),
    )
    with pytest.raises(ReviewShareExpired):
        executor2.authorize("deepseek", "deepseek-test", Request(), TASK, role="research", now=NOW)


def test_revoke_blocks_remaining_roles(tmp_path):
    _ledger, admin, executor = setup(tmp_path)
    grant = create(admin)
    assert admin.revoke(grant.grant_id, revoked_by="review_owner") is True
    with pytest.raises(DataShareNotAuthorized):
        executor.authorize("deepseek", "deepseek-test", Request(), TASK, role="research", now=NOW)


def test_concurrent_role_authorizations_consume_exactly_the_approved_slots(tmp_path):
    _ledger, admin, executor = setup(tmp_path)
    create(admin)
    attempts = [
        ("research", "deepseek", "deepseek-test"),
        ("strategy", "deepseek", "deepseek-test"),
        ("critic", "groq", "groq-test"),
        ("executive", "openai", "openai-test"),
        ("research", "deepseek", "deepseek-test"),
    ]

    def call(item):
        role, provider, model = item
        try:
            return executor.authorize(
                provider, model, Request(user=role), TASK, role=role, now=NOW
            )
        except (DataShareGrantConflict, DataShareGrantExhausted):
            return None

    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(call, attempts))
    assert sum(item is not None for item in results) == 4
    assert admin.get_grant(TASK)["use_count"] == 4


def test_prompt_text_is_not_persisted_but_hash_and_route_are_audited(tmp_path):
    path = str(tmp_path / "review-sharing.sqlite3")
    ledger = BusinessReviewSharingLedger(path)
    admin = BusinessReviewSharingAdmin(ledger)
    executor = BusinessReviewSharingExecutor(ledger)
    create(admin)
    secret_phrase = "unique-private-prompt-body-DO-NOT-STORE"
    executor.authorize(
        "deepseek", "deepseek-test", Request(user=secret_phrase), TASK,
        role="research", now=NOW,
    )
    with sqlite3.connect(path) as connection:
        stored = " ".join(
            str(value)
            for table in ("business_review_share_grants", "business_review_share_uses", "business_review_share_events")
            for row in connection.execute(f"SELECT * FROM {table}")
            for value in row
        )
    assert secret_phrase not in stored
    assert len(admin.list_events()) >= 2

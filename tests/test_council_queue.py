import asyncio
from dataclasses import replace

import pytest

from ai_company.council_queue import enqueue_council_review
from ai_company.config import get_settings
from ai_company.privacy import ProviderDataPolicyError
from ai_company.worker_service import WorkerService
from ai_company.work_queue import IdempotencyConflict, WorkQueue


def _payload(**overrides):
    payload = {
        "objective": "Evaluate one narrowly scoped business workflow opportunity.",
        "constraints": ["Use only public business information", "Do not take external actions"],
        "data_scope": "public_business_information",
        "provider_sharing_consent": True,
        "evidence_claim_ids": [],
    }
    payload.update(overrides)
    return payload


def test_enqueue_is_idempotent_and_never_schedules_automatic_billable_retries(tmp_path):
    settings = get_settings()
    queue = WorkQueue(str(tmp_path / "queue.sqlite3"))
    first = enqueue_council_review(
        queue, settings, _payload(), idempotency_key="council:review:001"
    )
    second = enqueue_council_review(
        queue, settings, _payload(), idempotency_key="council:review:001"
    )

    assert first.id == second.id
    assert first.status == "pending"
    assert first.max_attempts == 1
    assert queue.status_counts()["pending"] == 1


def test_reusing_idempotency_key_for_different_review_is_rejected(tmp_path):
    settings = get_settings()
    queue = WorkQueue(str(tmp_path / "queue.sqlite3"))
    enqueue_council_review(
        queue, settings, _payload(), idempotency_key="council:review:conflict"
    )

    with pytest.raises(IdempotencyConflict):
        enqueue_council_review(
            queue,
            settings,
            _payload(objective="Evaluate a different customer workflow opportunity."),
            idempotency_key="council:review:conflict",
        )


def test_sensitive_content_is_rejected_before_queue_persistence(tmp_path):
    settings = get_settings()
    queue = WorkQueue(str(tmp_path / "queue.sqlite3"))

    with pytest.raises(ProviderDataPolicyError):
        enqueue_council_review(
            queue,
            settings,
            _payload(objective="Contact seller at private.person@example.com for review."),
            idempotency_key="council:review:private",
        )

    assert queue.status_counts()["pending"] == 0


def test_live_review_requires_public_scope_and_explicit_provider_consent(tmp_path):
    settings = replace(get_settings(), demo_mode=False)
    queue = WorkQueue(str(tmp_path / "queue.sqlite3"))

    with pytest.raises(ProviderDataPolicyError):
        enqueue_council_review(
            queue,
            settings,
            _payload(data_scope="unclassified", provider_sharing_consent=False),
            idempotency_key="council:review:no-consent",
        )

    assert queue.status_counts()["pending"] == 0


def test_worker_executes_queued_council_review_in_demo_mode_without_network(tmp_path):
    service = WorkerService(str(tmp_path / "queue.sqlite3"))
    queued = service.enqueue_council_review(
        _payload(),
        idempotency_key="council:review:demo-worker",
    )

    result = asyncio.run(service.run_once())

    assert result[0] is not None
    assert result[0].id == queued.id
    assert result[0].status == "succeeded"
    assert result[0].max_attempts == 1
    assert result[0].result["collaboration"]["demo_mode"] is True
    assert result[0].result["collaboration"]["live_model_calls"] == 0
    assert set(result[0].result["agents"]) == {
        "research",
        "research_secondary",
        "strategy",
        "critic",
        "executive",
    }
    assert all(agent["demo"] for agent in result[0].result["agents"].values())
    assert "external publishing" in " ".join(result[0].result["limitations"]).lower()

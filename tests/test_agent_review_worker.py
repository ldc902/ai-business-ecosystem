from __future__ import annotations

import asyncio

import pytest

from ai_company.agent_review_worker import (
    AgentReviewWorkerError,
    LocalAgentReviewWorker,
)


def review(run_id="run-1", **overrides):
    value = {
        "run_id": run_id,
        "review_message_id": "review-message-1",
        "source_message_id": "task-message-1",
        "verdict": "blocked",
        "findings_count": 3,
        "run_status_changed": False,
        "approval_enabled": False,
        "code_execution_enabled": False,
    }
    value.update(overrides)
    return value


class FakeReviewer:
    def __init__(self, values):
        self.values = list(values)
        self.calls = 0

    async def process_once(self):
        self.calls += 1
        return self.values.pop(0) if self.values else None


def test_reviewer_worker_processes_only_configured_review_limit():
    reviewer = FakeReviewer([review("run-1"), review("run-2"), review("run-3")])
    worker = LocalAgentReviewWorker(reviewer, max_reviews=2)

    summary = asyncio.run(worker.run())

    assert summary.reviews_recorded == 2
    assert [item["run_id"] for item in summary.outcomes] == ["run-1", "run-2"]
    assert reviewer.calls == 2
    assert summary.approval_enabled is False
    assert summary.execution_enabled is False


def test_reviewer_worker_stops_after_bounded_idle_polls():
    reviewer = FakeReviewer([])
    sleeps = []

    async def fake_sleep(seconds):
        sleeps.append(seconds)

    worker = LocalAgentReviewWorker(
        reviewer,
        max_reviews=2,
        max_idle_polls=3,
        poll_interval_seconds=0.5,
        sleep=fake_sleep,
    )
    summary = asyncio.run(worker.run())

    assert summary.reviews_recorded == 0
    assert summary.idle_polls == 3
    assert reviewer.calls == 3
    assert sleeps == [0.5, 0.5]


@pytest.mark.parametrize(
    "bad_result",
    [
        review(verdict="approved"),
        review(run_status_changed=True),
        review(approval_enabled=True),
        review(code_execution_enabled=True),
        review(run_id=""),
        None,
        "not-a-dictionary",
    ],
)
def test_reviewer_worker_rejects_approval_or_malformed_outcomes(bad_result):
    if bad_result is None:
        reviewer = FakeReviewer([None])
    else:
        reviewer = FakeReviewer([bad_result])
    worker = LocalAgentReviewWorker(reviewer)

    if bad_result is None:
        summary = asyncio.run(worker.run())
        assert summary.reviews_recorded == 0
    else:
        with pytest.raises(AgentReviewWorkerError):
            asyncio.run(worker.run())


@pytest.mark.parametrize(
    "kwargs",
    [
        {"max_reviews": 0},
        {"max_reviews": 101},
        {"max_idle_polls": 0},
        {"max_idle_polls": 61},
        {"poll_interval_seconds": 0},
        {"poll_interval_seconds": 31},
    ],
)
def test_reviewer_worker_rejects_unbounded_settings(kwargs):
    with pytest.raises(ValueError):
        LocalAgentReviewWorker(FakeReviewer([]), **kwargs)


def test_reviewer_worker_preserves_operator_validation_evidence_summary():
    item = review(
        "run-with-validation",
        validation_evidence_status="matched_passed",
        validation_evidence_test_count=12,
        validation_evidence_passed_count=12,
        validation_evidence_failure_count=0,
        validation_evidence_error_count=0,
        validation_evidence_skipped_count=0,
        validation_evidence_source_branch="feature/review-client-test",
        validation_evidence_source_sha="a" * 40,
    )
    summary = asyncio.run(LocalAgentReviewWorker(FakeReviewer([item])).run())

    assert summary.outcomes[0]["validation_evidence_status"] == "matched_passed"
    assert summary.outcomes[0]["validation_evidence_test_count"] == 12
    assert summary.outcomes[0]["validation_evidence_source_sha"] == "a" * 40
    assert summary.outcomes[0]["verdict"] == "blocked"


@pytest.mark.parametrize(
    "overrides",
    [
        {"validation_evidence_status": "approved"},
        {"validation_evidence_status": "matched_passed", "validation_evidence_test_count": True},
        {"validation_evidence_status": "matched_passed", "validation_evidence_failure_count": -1},
    ],
)
def test_reviewer_worker_rejects_invalid_validation_evidence_summary(overrides):
    with pytest.raises(AgentReviewWorkerError):
        asyncio.run(LocalAgentReviewWorker(FakeReviewer([review(**overrides)])).run())

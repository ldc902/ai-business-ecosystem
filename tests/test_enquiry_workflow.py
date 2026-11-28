from datetime import datetime, timedelta, timezone

import pytest

from ai_company.workflows import (
    EnquiryWorkflow,
    SimulationOutcome,
    WorkflowNotReadyError,
    WorkflowStatus,
    WorkflowTransitionError,
)


NOW = datetime(2026, 11, 28, 0, 0, tzinfo=timezone.utc)


def event_payload(**overrides):
    payload = {
        "event_id": "SYN-0001",
        "idempotency_key": "synthetic:0001",
        "category": "sales",
        "summary_code": "product_question",
        "received_at": "2026-11-28T00:00:00+00:00",
    }
    payload.update(overrides)
    return payload


def test_happy_path_requires_approval_before_simulated_completion():
    workflow = EnquiryWorkflow()
    submitted = workflow.submit(event_payload(), now=NOW)

    assert submitted.status == "accepted"
    assert submitted.item is not None
    assert submitted.item.status is WorkflowStatus.QUEUED

    prepared = workflow.process(
        "SYN-0001",
        SimulationOutcome.SUCCESS,
        now=NOW + timedelta(seconds=1),
    )
    assert prepared.status is WorkflowStatus.AWAITING_APPROVAL
    assert prepared.simulated_side_effect is False

    with pytest.raises(WorkflowTransitionError):
        workflow.simulate_send("SYN-0001", now=NOW + timedelta(seconds=2))

    approved = workflow.approve(
        "SYN-0001",
        "OPS-01",
        now=NOW + timedelta(seconds=3),
    )
    assert approved.status is WorkflowStatus.APPROVED
    assert approved.approved_by_code == "OPS-01"
    assert approved.simulated_side_effect is False

    completed = workflow.simulate_send(
        "SYN-0001",
        now=NOW + timedelta(seconds=4),
    )
    assert completed.status is WorkflowStatus.SIMULATED_COMPLETED
    assert completed.simulated_side_effect is True
    assert [entry.action for entry in completed.audit] == [
        "submitted",
        "processing_succeeded_waiting_for_approval",
        "human_approval_recorded",
        "simulated_send_completed",
    ]


def test_identical_duplicate_is_not_enqueued_twice():
    workflow = EnquiryWorkflow()
    first = workflow.submit(event_payload(), now=NOW)
    duplicate = workflow.submit(event_payload(), now=NOW + timedelta(seconds=1))

    assert first.status == "accepted"
    assert duplicate.status == "duplicate"
    assert duplicate.item is first.item
    report = workflow.report()
    assert report.accepted_count == 1
    assert report.duplicate_count == 1


def test_reusing_idempotency_key_for_different_event_is_conflict():
    workflow = EnquiryWorkflow()
    first = workflow.submit(event_payload(), now=NOW)
    conflict = workflow.submit(
        event_payload(summary_code="different_question"),
        now=NOW + timedelta(seconds=1),
    )

    assert first.status == "accepted"
    assert conflict.status == "idempotency_conflict"
    assert conflict.issue_codes == ("idempotency_key_reused_with_different_event",)
    assert workflow.report().accepted_count == 1
    assert workflow.report().idempotency_conflict_count == 1


def test_event_id_cannot_be_reused_with_another_idempotency_key():
    workflow = EnquiryWorkflow()
    workflow.submit(event_payload(), now=NOW)
    conflict = workflow.submit(
        event_payload(idempotency_key="synthetic:another"),
        now=NOW + timedelta(seconds=1),
    )

    assert conflict.status == "event_id_conflict"
    assert conflict.issue_codes == ("event_id_already_exists",)
    assert workflow.report().event_id_conflict_count == 1


def test_missing_unknown_and_invalid_fields_are_rejected_safely():
    workflow = EnquiryWorkflow()
    missing = workflow.submit({"event_id": "SYN-0002"}, now=NOW)
    unknown = workflow.submit(
        event_payload(unexpected="not allowed"),
        now=NOW,
    )
    invalid = workflow.submit(
        event_payload(category="finance", summary_code="contains spaces"),
        now=NOW,
    )

    assert missing.status == "invalid"
    assert "missing_required_fields" in missing.issue_codes
    assert unknown.status == "invalid"
    assert unknown.issue_codes == ("unknown_fields",)
    assert invalid.status == "invalid"
    assert "invalid_category" in invalid.issue_codes
    assert "invalid_summary_code" in invalid.issue_codes
    assert workflow.report().invalid_count == 3


def test_non_object_and_naive_event_timestamp_are_rejected():
    workflow = EnquiryWorkflow()
    non_object = workflow.submit(["not", "an", "object"], now=NOW)
    naive = workflow.submit(
        event_payload(received_at="2026-11-28T00:00:00"),
        now=NOW,
    )

    assert non_object.issue_codes == ("payload_not_object",)
    assert naive.issue_codes == ("invalid_received_at",)


def test_timeout_retries_only_after_due_time_and_stops_at_limit():
    workflow = EnquiryWorkflow(max_attempts=2, retry_delay_seconds=30)
    workflow.submit(event_payload(), now=NOW)

    waiting = workflow.process(
        "SYN-0001",
        SimulationOutcome.TIMEOUT,
        now=NOW + timedelta(seconds=1),
    )
    assert waiting.status is WorkflowStatus.RETRY_WAIT
    assert waiting.attempts == 1
    assert waiting.next_attempt_at == NOW + timedelta(seconds=31)
    assert waiting.error_code == "simulated_timeout"

    with pytest.raises(WorkflowNotReadyError):
        workflow.process(
            "SYN-0001",
            SimulationOutcome.SUCCESS,
            now=NOW + timedelta(seconds=30),
        )

    failed = workflow.process(
        "SYN-0001",
        SimulationOutcome.TIMEOUT,
        now=NOW + timedelta(seconds=31),
    )
    assert failed.status is WorkflowStatus.FAILED
    assert failed.attempts == 2
    assert failed.next_attempt_at is None
    assert failed.error_code == "retry_exhausted"
    assert workflow.report().attempt_count == 2


def test_transient_failure_can_retry_then_recover():
    workflow = EnquiryWorkflow(max_attempts=3, retry_delay_seconds=10)
    workflow.submit(event_payload(), now=NOW)

    waiting = workflow.process(
        "SYN-0001",
        SimulationOutcome.TRANSIENT_FAILURE,
        now=NOW,
    )
    assert waiting.status is WorkflowStatus.RETRY_WAIT

    recovered = workflow.process(
        "SYN-0001",
        SimulationOutcome.SUCCESS,
        now=NOW + timedelta(seconds=10),
    )
    assert recovered.status is WorkflowStatus.AWAITING_APPROVAL
    assert recovered.attempts == 2
    assert recovered.error_code is None


@pytest.mark.parametrize(
    ("outcome", "expected_code"),
    [
        (SimulationOutcome.PERMISSION_DENIED, "simulated_permission_denied"),
        (SimulationOutcome.MALFORMED_RESPONSE, "simulated_malformed_response"),
    ],
)
def test_permission_and_malformed_failures_become_visible_exceptions(
    outcome,
    expected_code,
):
    workflow = EnquiryWorkflow(max_attempts=5)
    workflow.submit(event_payload(), now=NOW)

    item = workflow.process("SYN-0001", outcome, now=NOW + timedelta(seconds=1))
    assert item.status is WorkflowStatus.EXCEPTION
    assert item.attempts == 1
    assert item.error_code == expected_code
    assert workflow.report().exception_count == 1

    with pytest.raises(WorkflowTransitionError):
        workflow.approve("SYN-0001", "OPS-01", now=NOW + timedelta(seconds=2))


def test_human_rejection_holds_item_and_prevents_simulated_send():
    workflow = EnquiryWorkflow()
    workflow.submit(event_payload(), now=NOW)
    workflow.process("SYN-0001", SimulationOutcome.SUCCESS, now=NOW)

    held = workflow.reject("SYN-0001", now=NOW + timedelta(seconds=1))
    assert held.status is WorkflowStatus.HELD
    assert held.error_code == "human_rejected"
    with pytest.raises(WorkflowTransitionError):
        workflow.simulate_send("SYN-0001", now=NOW + timedelta(seconds=2))


def test_reviewer_code_and_outcome_values_are_validated():
    workflow = EnquiryWorkflow()
    workflow.submit(event_payload(), now=NOW)
    workflow.process("SYN-0001", SimulationOutcome.SUCCESS, now=NOW)

    with pytest.raises(ValueError):
        workflow.approve("SYN-0001", "seller@example.com", now=NOW)
    with pytest.raises(ValueError):
        workflow.process("SYN-0001", "success", now=NOW)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"max_attempts": 0},
        {"max_attempts": 6},
        {"max_attempts": True},
        {"retry_delay_seconds": 0},
        {"retry_delay_seconds": 3601},
        {"retry_delay_seconds": False},
    ],
)
def test_workflow_bounds_retry_configuration(kwargs):
    with pytest.raises(ValueError):
        EnquiryWorkflow(**kwargs)


def test_aggregate_report_contains_no_event_content():
    workflow = EnquiryWorkflow()
    workflow.submit(event_payload(), now=NOW)
    workflow.submit(event_payload(), now=NOW)
    workflow.submit({"event_id": "invalid"}, now=NOW)
    workflow.process(
        "SYN-0001",
        SimulationOutcome.PERMISSION_DENIED,
        now=NOW + timedelta(seconds=1),
    )

    report = workflow.report().to_dict()
    assert report["accepted_count"] == 1
    assert report["invalid_count"] == 1
    assert report["duplicate_count"] == 1
    assert report["exception_count"] == 1
    assert report["status_counts"]["exception"] == 1
    assert "SYN-0001" not in repr(report)
    assert "product_question" not in repr(report)


def test_unknown_task_is_not_silently_ignored():
    workflow = EnquiryWorkflow()
    with pytest.raises(KeyError, match="Unknown workflow task"):
        workflow.process("missing", SimulationOutcome.SUCCESS, now=NOW)

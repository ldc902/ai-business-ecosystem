import sqlite3

import pytest

from ai_company.agent_message_ledger import (
    AgentMessageConflict,
    AgentMessageError,
    AgentMessageLedger,
    AgentMessageNotFound,
)


def message_args(**overrides):
    values = {
        "sender_agent_id": "research",
        "recipient_agent_id": "critic",
        "message_type": "task_context",
        "correlation_id": "b6edc54d-c317-48a2-a6ec-6c7f4ec1de88",
        "task_id": "research_summary",
        "payload": {
            "objective": "Summarize the evidence and list material uncertainties.",
            "acceptance_criteria": ["Cite the evidence.", "Separate facts from assumptions."],
        },
        "idempotency_key": "message-task-context-v1",
        "actor": "test-human-owner",
    }
    values.update(overrides)
    return values


def test_message_persists_as_typed_envelope_with_append_only_event(tmp_path):
    database = str(tmp_path / "agent-messages.sqlite3")
    ledger = AgentMessageLedger(database)

    message, created = ledger.record_message(**message_args())

    assert created is True
    assert message["schema_version"] == 1
    assert message["sender_agent_id"] == "research"
    assert message["recipient_agent_id"] == "critic"
    assert message["message_type"] == "task_context"
    assert message["status"] == "recorded"
    assert message["payload"]["acceptance_criteria"] == [
        "Cite the evidence.",
        "Separate facts from assumptions.",
    ]
    assert ledger.get_message(message["message_id"]) == message

    reopened = AgentMessageLedger(database)
    events = reopened.list_events(message["message_id"])
    assert len(events) == 1
    assert events[0]["sequence"] == 1
    assert events[0]["event_type"] == "message_recorded"
    assert events[0]["actor"] == "test-human-owner"
    assert events[0]["details"]["delivery_enabled"] is False
    assert events[0]["details"]["execution_enabled"] is False


def test_message_idempotency_replay_does_not_duplicate_audit_event(tmp_path):
    ledger = AgentMessageLedger(str(tmp_path / "agent-messages.sqlite3"))

    first, created = ledger.record_message(**message_args())
    replay, replay_created = ledger.record_message(**message_args())

    assert created is True
    assert replay_created is False
    assert replay["message_id"] == first["message_id"]
    assert len(ledger.list_events(first["message_id"])) == 1


def test_idempotency_key_conflict_is_rejected(tmp_path):
    ledger = AgentMessageLedger(str(tmp_path / "agent-messages.sqlite3"))
    ledger.record_message(**message_args())

    with pytest.raises(AgentMessageConflict):
        ledger.record_message(
            **message_args(payload={
                "objective": "Use a different task objective for the same key.",
                "acceptance_criteria": ["The conflicting request is rejected."],
            })
        )


def test_payload_schema_and_agent_identity_are_strict(tmp_path):
    ledger = AgentMessageLedger(str(tmp_path / "agent-messages.sqlite3"))

    with pytest.raises(AgentMessageError):
        ledger.record_message(**message_args(payload={"note": "wrong message type payload"}))
    with pytest.raises(AgentMessageError):
        ledger.record_message(**message_args(sender_agent_id="unregistered_agent"))
    with pytest.raises(AgentMessageError):
        ledger.record_message(**message_args(recipient_agent_id="research"))
    with pytest.raises(AgentMessageError):
        ledger.record_message(**message_args(correlation_id="not-a-uuid"))


def test_inbox_and_correlation_filters_are_bounded(tmp_path):
    ledger = AgentMessageLedger(str(tmp_path / "agent-messages.sqlite3"))
    first, _ = ledger.record_message(**message_args())
    ledger.record_message(**message_args(
        recipient_agent_id="strategy",
        idempotency_key="message-task-context-v2",
    ))

    inbox = ledger.list_messages(recipient_agent_id="critic")
    correlated = ledger.list_messages(correlation_id=first["correlation_id"])
    assert len(inbox) == 1
    assert inbox[0]["message_id"] == first["message_id"]
    assert len(correlated) == 2
    with pytest.raises(AgentMessageError):
        ledger.list_messages(limit=501)


def test_owner_transition_is_audited_and_terminal(tmp_path):
    ledger = AgentMessageLedger(str(tmp_path / "agent-messages.sqlite3"))
    message, _ = ledger.record_message(**message_args())

    updated = ledger.transition_message(
        message["message_id"],
        new_status="acknowledged",
        actor="test-human-owner",
        reason="Owner records the local acknowledgement for this envelope.",
    )
    assert updated["status"] == "acknowledged"
    events = ledger.list_events(message["message_id"])
    assert [event["event_type"] for event in events] == [
        "message_recorded",
        "message_acknowledged",
    ]
    assert events[-1]["actor"] == "test-human-owner"
    with pytest.raises(AgentMessageError):
        ledger.transition_message(
            message["message_id"],
            new_status="rejected",
            actor="test-human-owner",
            reason="A terminal message cannot be transitioned again.",
        )


def test_message_identity_and_audit_events_cannot_be_rewritten(tmp_path):
    ledger = AgentMessageLedger(str(tmp_path / "agent-messages.sqlite3"))
    message, _ = ledger.record_message(**message_args())

    with sqlite3.connect(ledger.database_path) as conn:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "UPDATE agent_messages SET payload_json='{}' WHERE message_id=?",
                (message["message_id"],),
            )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "UPDATE agent_message_events SET actor='changed' WHERE message_id=?",
                (message["message_id"],),
            )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "DELETE FROM agent_message_events WHERE message_id=?",
                (message["message_id"],),
            )


def test_message_payload_types_reject_non_string_discriminators(tmp_path):
    ledger = AgentMessageLedger(str(tmp_path / "agent-messages.sqlite3"))
    with pytest.raises(AgentMessageError):
        ledger.record_message(**message_args(
            message_type="review_result",
            payload={"verdict": [], "findings": []},
        ))


@pytest.mark.parametrize(
    ("message_type", "payload"),
    [
        (
            "task_result",
            {"summary": "Research completed.", "artifact_refs": ["report:001"]},
        ),
        (
            "review_request",
            {
                "artifact_refs": ["proposal:001"],
                "review_scope": "Check factual support and acceptance criteria.",
            },
        ),
        (
            "review_result",
            {"verdict": "changes_requested", "findings": ["Clarify the source of the estimate."]},
        ),
        (
            "status_update",
            {"status": "blocked", "summary": "Waiting for a missing acceptance criterion."},
        ),
        (
            "artifact_reference",
            {"artifact_id": "artifact-001", "artifact_kind": "test_report"},
        ),
        (
            "coordination_note",
            {"note": "The reviewer should inspect the acceptance criteria before proceeding."},
        ),
    ],
)
def test_each_supported_message_type_has_a_validated_payload_contract(
    tmp_path, message_type, payload
):
    ledger = AgentMessageLedger(str(tmp_path / "agent-messages.sqlite3"))
    message, created = ledger.record_message(
        **message_args(
            message_type=message_type,
            payload=payload,
            idempotency_key=f"message-{message_type}-schema-v1",
        )
    )

    assert created is True
    assert message["message_type"] == message_type
    assert message["payload"] == payload


def test_inbox_delivery_attempts_are_persistent_and_redeliver_until_acknowledged(tmp_path):
    database = str(tmp_path / "agent-messages.sqlite3")
    ledger = AgentMessageLedger(database)
    message, _ = ledger.record_message(**message_args())

    first = ledger.receive_inbox(recipient_agent_id="critic")
    assert len(first) == 1
    assert first[0]["message_id"] == message["message_id"]
    assert first[0]["delivery_attempt"] == 1
    assert first[0]["redelivered"] is False

    reopened = AgentMessageLedger(database)
    second = reopened.receive_inbox(recipient_agent_id="critic")
    assert len(second) == 1
    assert second[0]["message_id"] == message["message_id"]
    assert second[0]["delivery_attempt"] == 2
    assert second[0]["redelivered"] is True

    events = reopened.list_events(message["message_id"])
    assert [event["event_type"] for event in events] == [
        "message_recorded",
        "message_delivery_attempted",
        "message_delivery_attempted",
    ]
    assert [event["details"]["delivery_attempt"] for event in events[1:]] == [1, 2]
    assert reopened.get_message(message["message_id"])["status"] == "recorded"


def test_recipient_acknowledgement_is_atomic_idempotent_and_persistent(tmp_path):
    database = str(tmp_path / "agent-messages.sqlite3")
    ledger = AgentMessageLedger(database)
    message, _ = ledger.record_message(**message_args())
    ledger.receive_inbox(recipient_agent_id="critic")

    acknowledged, changed = ledger.acknowledge_message(
        message["message_id"], recipient_agent_id="critic"
    )
    replay, replay_changed = ledger.acknowledge_message(
        message["message_id"], recipient_agent_id="critic"
    )

    assert changed is True
    assert replay_changed is False
    assert acknowledged["status"] == "acknowledged"
    assert replay == acknowledged

    reopened = AgentMessageLedger(database)
    events = reopened.list_events(message["message_id"])
    assert [event["event_type"] for event in events] == [
        "message_recorded",
        "message_delivery_attempted",
        "message_acknowledged",
    ]
    assert events[-1]["actor"] == "critic"
    assert events[-1]["details"]["acknowledgement"] == "recipient"
    assert reopened.get_message(message["message_id"])["status"] == "acknowledged"


def test_acknowledgement_rejects_foreign_unknown_undelivered_and_rejected_messages(tmp_path):
    database = str(tmp_path / "agent-messages.sqlite3")
    ledger = AgentMessageLedger(database)
    message, _ = ledger.record_message(**message_args())

    with pytest.raises(AgentMessageNotFound):
        ledger.acknowledge_message(
            message["message_id"], recipient_agent_id="strategy"
        )
    with pytest.raises(AgentMessageNotFound):
        ledger.acknowledge_message(
            "00000000-0000-4000-8000-000000000000", recipient_agent_id="critic"
        )
    with pytest.raises(AgentMessageError, match="delivered"):
        ledger.acknowledge_message(
            message["message_id"], recipient_agent_id="critic"
        )

    ledger.transition_message(
        message["message_id"],
        new_status="rejected",
        actor="test-human-owner",
        reason="Owner rejected the message before recipient acknowledgement.",
    )
    with pytest.raises(AgentMessageError, match="rejected"):
        ledger.acknowledge_message(
            message["message_id"], recipient_agent_id="critic"
        )
    assert ledger.get_message(message["message_id"])["status"] == "rejected"

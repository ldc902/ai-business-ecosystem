import sqlite3

import pytest

from ai_company.owner_goal_ledger import (
    OwnerGoalConflict,
    OwnerGoalError,
    OwnerGoalLedger,
)


def create_goal(ledger, **overrides):
    values = {
        "objective": "Create a safe, reviewable owner-command intake workflow.",
        "constraints": ["Do not call providers.", "Do not execute generated code."],
        "priority": 80,
        "idempotency_key": "owner-goal-intake-v1",
        "actor": "local-human-owner",
    }
    values.update(overrides)
    return ledger.create_goal(**values)


def test_goal_creation_persists_initial_state_and_append_only_event(tmp_path):
    database = str(tmp_path / "owner-goals.sqlite3")
    ledger = OwnerGoalLedger(database)

    goal, created = create_goal(ledger)

    assert created is True
    assert goal["status"] == "received"
    assert goal["priority"] == 80
    assert goal["assigned_role"] is None
    assert goal["dependency_plan"] == []
    assert goal["artifact_refs"] == []
    assert goal["review_result"] is None

    reopened = OwnerGoalLedger(database)
    assert reopened.get_goal(goal["goal_id"]) == goal
    events = reopened.list_events(goal["goal_id"])
    assert len(events) == 1
    assert events[0]["sequence"] == 1
    assert events[0]["event_type"] == "goal_received"
    assert events[0]["actor"] == "local-human-owner"
    assert events[0]["details"] == {"constraint_count": 2, "priority": 80}


def test_idempotent_replay_returns_same_goal_without_duplicate_event(tmp_path):
    ledger = OwnerGoalLedger(str(tmp_path / "owner-goals.sqlite3"))

    first, created = create_goal(ledger)
    replay, replay_created = create_goal(ledger)

    assert created is True
    assert replay_created is False
    assert replay["goal_id"] == first["goal_id"]
    assert len(ledger.list_events(first["goal_id"])) == 1


def test_reused_idempotency_key_with_different_goal_is_rejected(tmp_path):
    ledger = OwnerGoalLedger(str(tmp_path / "owner-goals.sqlite3"))
    create_goal(ledger)

    with pytest.raises(OwnerGoalConflict):
        create_goal(
            ledger,
            objective="Replace the original owner goal with a different objective.",
        )


def test_goal_transition_appends_audited_state_change(tmp_path):
    ledger = OwnerGoalLedger(str(tmp_path / "owner-goals.sqlite3"))
    goal, _ = create_goal(ledger)

    updated = ledger.transition_goal(
        goal["goal_id"],
        new_status="planning",
        actor="local-human-owner",
        reason="Owner started the planning phase.",
    )

    assert updated["status"] == "planning"
    events = ledger.list_events(goal["goal_id"])
    assert [event["event_type"] for event in events] == [
        "goal_received",
        "status_changed",
    ]
    assert events[1]["sequence"] == 2
    assert events[1]["details"] == {
        "from": "received",
        "to": "planning",
        "reason": "Owner started the planning phase.",
    }


@pytest.mark.parametrize(
    ("new_status", "reason"),
    [
        ("accepted", "Skip directly to accepted."),
        ("done", "Attempt to finish an unplanned goal."),
        ("unknown", "Try an unknown state."),
    ],
)
def test_invalid_goal_transition_is_rejected_without_mutation(
    tmp_path, new_status, reason
):
    ledger = OwnerGoalLedger(str(tmp_path / "owner-goals.sqlite3"))
    goal, _ = create_goal(ledger)

    with pytest.raises(OwnerGoalError):
        ledger.transition_goal(
            goal["goal_id"],
            new_status=new_status,
            actor="local-human-owner",
            reason=reason,
        )

    assert ledger.get_goal(goal["goal_id"])["status"] == "received"
    assert len(ledger.list_events(goal["goal_id"])) == 1


def test_goal_identity_and_audit_events_cannot_be_rewritten(tmp_path):
    database = str(tmp_path / "owner-goals.sqlite3")
    ledger = OwnerGoalLedger(database)
    goal, _ = create_goal(ledger)
    event = ledger.list_events(goal["goal_id"])[0]

    with sqlite3.connect(database) as connection:
        with pytest.raises(sqlite3.IntegrityError, match="identity is immutable"):
            connection.execute(
                "UPDATE owner_goals SET objective=? WHERE goal_id=?",
                ("rewritten objective", goal["goal_id"]),
            )
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            connection.execute(
                "UPDATE owner_goal_events SET event_type=? WHERE event_id=?",
                ("rewritten", event["event_id"]),
            )
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            connection.execute(
                "DELETE FROM owner_goal_events WHERE event_id=?",
                (event["event_id"],),
            )


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"objective": "short"}, "objective"),
        ({"priority": True}, "priority"),
        ({"priority": 101}, "priority"),
        ({"constraints": ["duplicate", "duplicate"]}, "duplicates"),
        ({"idempotency_key": "contains spaces"}, "idempotency_key"),
        ({"actor": "invalid actor"}, "actor"),
    ],
)
def test_invalid_goal_fields_are_rejected(tmp_path, overrides, message):
    ledger = OwnerGoalLedger(str(tmp_path / "owner-goals.sqlite3"))
    with pytest.raises(OwnerGoalError, match=message):
        create_goal(ledger, **overrides)

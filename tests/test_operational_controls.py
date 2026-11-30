import sqlite3

import pytest

from ai_company.operational_controls import (
    OperationalControlError,
    OperationalControlLedger,
)


def test_control_ledger_defaults_fail_closed_for_publishing(tmp_path):
    ledger = OperationalControlLedger(str(tmp_path / "controls.sqlite3"))

    state = ledger.get_state()

    assert state["worker_paused"] is False
    assert state["spend_paused"] is False
    assert state["publishing_paused"] is True
    assert state["emergency_stopped"] is False
    assert state["autonomy_paused"] is False
    assert state["updated_at"]
    assert ledger.list_events() == []


def test_pause_state_and_audit_survive_new_ledger_instance(tmp_path):
    database = str(tmp_path / "controls.sqlite3")
    ledger = OperationalControlLedger(database)

    paused = ledger.pause_worker(actor="configured-owner", reason_code="maintenance")
    paused = ledger.pause_spend(actor="configured-owner", reason_code="budget_limit")
    resumed = OperationalControlLedger(database).get_state()

    assert paused["worker_paused"] is True
    assert paused["spend_paused"] is True
    assert resumed["worker_paused"] is True
    assert resumed["spend_paused"] is True
    events = OperationalControlLedger(database).list_events(limit=10)
    assert [event["event_type"] for event in events] == ["spend_paused", "worker_paused"]
    assert events[0]["reason_code"] == "budget_limit"
    assert events[0]["before_state"]["spend_paused"] is False
    assert events[0]["after_state"]["spend_paused"] is True
    assert all(event["actor"] == "configured-owner" for event in events)


def test_emergency_stop_is_atomic_and_requires_explicit_resumes(tmp_path):
    ledger = OperationalControlLedger(str(tmp_path / "controls.sqlite3"))

    stopped = ledger.emergency_stop(actor="configured-owner", reason_code="security_incident")

    assert all(stopped[field] is True for field in (
        "worker_paused", "spend_paused", "publishing_paused",
        "emergency_stopped", "autonomy_paused",
    ))
    with pytest.raises(OperationalControlError, match="Emergency stop is latched"):
        ledger.resume_worker(actor="configured-owner")

    cleared = ledger.clear_emergency_stop(actor="configured-owner")
    assert cleared["emergency_stopped"] is False
    assert cleared["worker_paused"] is True
    assert cleared["spend_paused"] is True
    assert cleared["publishing_paused"] is True
    assert cleared["autonomy_paused"] is True

    worker_resumed = ledger.resume_worker(actor="configured-owner")
    assert worker_resumed["worker_paused"] is False
    assert worker_resumed["spend_paused"] is True
    assert worker_resumed["publishing_paused"] is True
    assert worker_resumed["autonomy_paused"] is True


def test_publishing_remains_paused_after_other_subsystems_resume(tmp_path):
    ledger = OperationalControlLedger(str(tmp_path / "controls.sqlite3"))
    ledger.emergency_stop(actor="configured-owner")
    ledger.clear_emergency_stop(actor="configured-owner")

    ledger.resume_worker(actor="configured-owner")
    ledger.resume_spend(actor="configured-owner")
    ledger.resume_autonomy(actor="configured-owner")

    state = ledger.get_state()
    assert state["worker_paused"] is False
    assert state["spend_paused"] is False
    assert state["autonomy_paused"] is False
    assert state["publishing_paused"] is True


def test_emergency_stop_can_be_reasserted_and_cannot_be_cleared_by_resume(tmp_path):
    ledger = OperationalControlLedger(str(tmp_path / "controls.sqlite3"))
    ledger.emergency_stop(actor="configured-owner")
    ledger.emergency_stop(actor="configured-owner", reason_code="safety_review")

    assert ledger.get_state()["emergency_stopped"] is True
    with pytest.raises(OperationalControlError, match="Emergency stop is latched"):
        ledger.resume_spend(actor="configured-owner")


def test_invalid_actor_reason_and_limit_are_rejected(tmp_path):
    ledger = OperationalControlLedger(str(tmp_path / "controls.sqlite3"))

    with pytest.raises(OperationalControlError, match="actor"):
        ledger.pause_worker(actor="owner\nforged")
    with pytest.raises(OperationalControlError, match="reason_code"):
        ledger.pause_worker(actor="configured-owner", reason_code="run arbitrary SQL")
    with pytest.raises(OperationalControlError, match="limit"):
        ledger.list_events(limit=0)


def test_audit_events_are_append_only(tmp_path):
    database = str(tmp_path / "controls.sqlite3")
    ledger = OperationalControlLedger(database)
    ledger.pause_worker(actor="configured-owner")
    event = ledger.list_events()[0]

    with sqlite3.connect(database) as connection:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            connection.execute(
                "UPDATE operational_control_events SET reason_code='maintenance' WHERE event_id=?",
                (event["event_id"],),
            )
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            connection.execute(
                "DELETE FROM operational_control_events WHERE event_id=?",
                (event["event_id"],),
            )

    assert len(ledger.list_events()) == 1


def test_state_and_audit_roll_back_together_on_event_insert_failure(tmp_path):
    database = str(tmp_path / "controls.sqlite3")
    ledger = OperationalControlLedger(database)
    with sqlite3.connect(database) as connection:
        connection.execute(
            """
            CREATE TRIGGER reject_operational_audit
            BEFORE INSERT ON operational_control_events
            BEGIN
                SELECT RAISE(ABORT, 'synthetic audit insert failure');
            END
            """
        )

    with pytest.raises(sqlite3.IntegrityError, match="synthetic audit insert failure"):
        ledger.pause_worker(actor="configured-owner")

    state = ledger.get_state()
    assert state["worker_paused"] is False
    assert ledger.list_events() == []


def test_missing_or_corrupt_control_row_fails_closed(tmp_path):
    database = str(tmp_path / "controls.sqlite3")
    ledger = OperationalControlLedger(database)
    with sqlite3.connect(database) as connection:
        connection.execute("DELETE FROM operational_control_state WHERE singleton_id=1")

    with pytest.raises(RuntimeError, match="missing.*fail closed"):
        ledger.get_state()


def test_reinitialization_does_not_reset_existing_control_flags_or_audit(tmp_path):
    database = str(tmp_path / "controls.sqlite3")
    first = OperationalControlLedger(database)
    first.pause_publishing(actor="configured-owner", reason_code="safety_review")

    second = OperationalControlLedger(database)

    assert second.get_state()["publishing_paused"] is True
    assert len(second.list_events()) == 1


def test_concurrent_subsystem_transitions_preserve_every_flag_and_event(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    database = str(tmp_path / "controls.sqlite3")

    def pause(index):
        ledger = OperationalControlLedger(database)
        if index % 2:
            return ledger.pause_worker(actor=f"owner-{index}")
        return ledger.pause_spend(actor=f"owner-{index}")

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(pause, range(16)))

    ledger = OperationalControlLedger(database)
    state = ledger.get_state()
    assert state["worker_paused"] is True
    assert state["spend_paused"] is True
    assert state["publishing_paused"] is True
    events = ledger.list_events(limit=100)
    assert len(events) == 16
    assert len({event["event_id"] for event in events}) == 16


def test_invalid_persisted_flag_fails_closed(tmp_path):
    database = str(tmp_path / "controls.sqlite3")
    ledger = OperationalControlLedger(database)
    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA ignore_check_constraints=ON")
        connection.execute(
            "UPDATE operational_control_state SET worker_paused=2 WHERE singleton_id=1"
        )

    with pytest.raises(RuntimeError, match="corrupt.*fail closed"):
        ledger.get_state()

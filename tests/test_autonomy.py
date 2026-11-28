from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from ai_company.autonomy import AutonomyController, AutonomyError


def _snapshot(now=None):
    instant = now or datetime(2026, 11, 28, 8, 0, tzinfo=timezone.utc)
    evidence = [
        SimpleNamespace(
            evidence_id="evidence-1",
            status_code=200,
            trust_label="untrusted_external_data",
            source_host="example.com",
            retrieved_at=instant.isoformat(),
        )
    ]
    claims = [
        SimpleNamespace(status="source_supported"),
        SimpleNamespace(status="disputed"),
    ]
    schedules = [SimpleNamespace(enabled=True), SimpleNamespace(enabled=False)]
    return {
        "cycle_key": instant.date().isoformat(),
        "evidence_records": evidence,
        "claims": claims,
        "queue_status": {"pending": 2, "running": 1, "succeeded": 10},
        "schedules": schedules,
        "now": instant,
    }


def test_autonomy_control_defaults_enabled_but_read_only(tmp_path):
    controller = AutonomyController(str(tmp_path / "autonomy.sqlite3"))

    status = controller.status()

    assert status["enabled"] is True
    assert status["paused"] is False
    assert status["state"] == "enabled"
    assert status["cycle_count"] == 0
    assert status["latest_cycle"] is None
    assert status["provider_calls_performed_by_cycle"] == 0
    assert status["external_actions_performed_by_cycle"] == 0


def test_cycle_uses_aggregate_evidence_and_claim_state_and_persists(tmp_path):
    controller = AutonomyController(str(tmp_path / "autonomy.sqlite3"))

    result = controller.run_cycle(**_snapshot())

    assert result["status"] == "completed"
    assert result["recommendation"] == "human_review_disputed_claims"
    assert result["evidence_count"] == 1
    assert result["fresh_evidence_count"] == 1
    assert result["source_host_count"] == 1
    assert result["claim_count"] == 2
    assert result["disputed_claim_count"] == 1
    assert result["pending_queue_count"] == 3
    assert result["enabled_schedule_count"] == 1
    assert result["result"]["guardrails"]["provider_calls"] == 0
    assert result["result"]["guardrails"]["external_writes"] == 0
    assert result["result"]["guardrails"]["financial_actions"] == 0
    assert result["result"]["claims"]["source_supported_is_not_truth_verified"] is True

    saved = controller.get_cycle(result["cycle_key"])
    assert saved is not None
    assert saved.cycle_id == result["cycle_id"]
    assert controller.status()["cycle_count"] == 1


def test_cycle_key_is_idempotent_across_retries(tmp_path):
    controller = AutonomyController(str(tmp_path / "autonomy.sqlite3"))
    first = controller.run_cycle(**_snapshot())
    changed = _snapshot()
    changed["evidence_records"] = []
    changed["claims"] = []
    second = controller.run_cycle(**changed)

    assert second["cycle_id"] == first["cycle_id"]
    assert second["result"] == first["result"]
    assert controller.status()["cycle_count"] == 1


def test_paused_cycle_is_persisted_as_skipped_and_resume_is_auditable(tmp_path):
    controller = AutonomyController(str(tmp_path / "autonomy.sqlite3"))

    paused = controller.pause(actor="human-owner", reason="owner_requested")
    assert paused["paused"] is True
    assert paused["state"] == "paused"
    assert paused["last_control_actor"] == "human-owner"

    result = controller.run_cycle(**_snapshot())
    assert result["status"] == "skipped"
    assert result["recommendation"] == "no_work_executed"
    assert result["evidence_count"] == 0
    assert result["result"]["operating_mode"] == "paused_or_disabled"

    resumed = controller.resume(actor="human-owner")
    assert resumed["paused"] is False
    assert resumed["state"] == "enabled"
    assert resumed["last_control_actor"] == "human-owner"
    events = controller.list_control_events(limit=10)
    assert [event["event_type"] for event in events] == ["resumed", "paused"]
    assert all(event["actor"] == "human-owner" for event in events)


def test_cycle_rejects_invalid_dates_and_negative_queue_counts(tmp_path):
    controller = AutonomyController(str(tmp_path / "autonomy.sqlite3"))
    args = _snapshot()
    args["cycle_key"] = "2026-02-30"
    with pytest.raises(AutonomyError, match="calendar date"):
        controller.run_cycle(**args)

    args = _snapshot()
    args["queue_status"] = {"pending": -1}
    with pytest.raises(AutonomyError, match="non-negative"):
        controller.run_cycle(**args)


@pytest.mark.parametrize(
    ("actor", "reason"),
    [
        ("", "owner_requested"),
        ("owner", "free_form_reason"),
    ],
)
def test_pause_rejects_unvalidated_actor_or_reason(tmp_path, actor, reason):
    controller = AutonomyController(str(tmp_path / "autonomy.sqlite3"))
    with pytest.raises(AutonomyError):
        controller.pause(actor=actor, reason=reason)


def test_cycle_rejects_naive_time(tmp_path):
    controller = AutonomyController(str(tmp_path / "autonomy.sqlite3"))
    args = _snapshot()
    args["now"] = datetime(2026, 11, 28, 8, 0)
    with pytest.raises(ValueError, match="timezone-aware"):
        controller.run_cycle(**args)

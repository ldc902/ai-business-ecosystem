import sqlite3
from dataclasses import replace

from fastapi.testclient import TestClient

from ai_company import api
from ai_company.operational_controls import OperationalControlLedger


OWNER_KEY = "operational-control-owner-key-" + "x" * 40
REQUEST = {"reason_code": "maintenance"}


def setup_owner(monkeypatch, tmp_path):
    ledger = OperationalControlLedger(str(tmp_path / "operational-controls.sqlite3"))
    monkeypatch.setattr(api, "operational_control_ledger", ledger)
    monkeypatch.setattr(
        api,
        "settings",
        replace(
            api.settings,
            app_env="development",
            owner_admin_api_key=OWNER_KEY,
            owner_approver_id="server-configured-owner",
            demo_mode=True,
            embedded_worker_enabled=False,
        ),
    )
    return ledger


def owner_headers():
    return {"Authorization": f"Bearer {OWNER_KEY}"}


def test_operational_control_routes_require_separate_owner_authentication(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)

    with TestClient(api.app) as client:
        missing = client.get("/v1/owner/operational-controls/status")
        ordinary = client.get(
            "/v1/owner/operational-controls/status",
            headers={"Authorization": "Bearer ordinary-application-key"},
        )
        accepted = client.get(
            "/v1/owner/operational-controls/status", headers=owner_headers()
        )

    assert missing.status_code == 401
    assert ordinary.status_code == 401
    assert accepted.status_code == 200
    assert accepted.json()["publishing_paused"] is True


def test_operational_control_transition_uses_server_actor_and_rejects_actor_spoofing(
    monkeypatch, tmp_path
):
    ledger = setup_owner(monkeypatch, tmp_path)

    with TestClient(api.app) as client:
        spoofed = client.post(
            "/v1/owner/operational-controls/worker/pause",
            json={**REQUEST, "actor": "client-controlled-owner"},
            headers=owner_headers(),
        )
        paused = client.post(
            "/v1/owner/operational-controls/worker/pause",
            json=REQUEST,
            headers=owner_headers(),
        )
        events = client.get(
            "/v1/owner/operational-controls/events", headers=owner_headers()
        )

    assert spoofed.status_code == 422
    assert paused.status_code == 200
    assert paused.json()["worker_paused"] is True
    assert events.status_code == 200
    assert events.json()["count"] == 1
    event = events.json()["events"][0]
    assert event["actor"] == "server-configured-owner"
    assert event["reason_code"] == "maintenance"
    assert event["before_state"]["worker_paused"] is False
    assert event["after_state"]["worker_paused"] is True
    assert ledger.get_state()["worker_paused"] is True


def test_emergency_stop_requires_latch_clear_then_explicit_subsystem_resume(
    monkeypatch, tmp_path
):
    setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        stop = client.post(
            "/v1/owner/operational-controls/emergency-stop",
            json={"reason_code": "security_incident"},
            headers=owner_headers(),
        )
        blocked_resume = client.post(
            "/v1/owner/operational-controls/worker/resume",
            json=REQUEST,
            headers=owner_headers(),
        )
        clear = client.post(
            "/v1/owner/operational-controls/emergency-stop/clear",
            json={"reason_code": "operational_recovery"},
            headers=owner_headers(),
        )
        worker_resume = client.post(
            "/v1/owner/operational-controls/worker/resume",
            json=REQUEST,
            headers=owner_headers(),
        )
        final = client.get(
            "/v1/owner/operational-controls/status", headers=owner_headers()
        )

    assert stop.status_code == 200
    assert stop.json()["emergency_stopped"] is True
    assert all(stop.json()[field] is True for field in (
        "worker_paused", "spend_paused", "publishing_paused", "autonomy_paused"
    ))
    assert blocked_resume.status_code == 409
    assert clear.status_code == 200
    assert clear.json()["emergency_stopped"] is False
    assert clear.json()["worker_paused"] is True
    assert worker_resume.status_code == 200
    assert final.status_code == 200
    assert final.json()["worker_paused"] is False
    assert final.json()["spend_paused"] is True
    assert final.json()["publishing_paused"] is True
    assert final.json()["autonomy_paused"] is True


def test_publishing_cannot_be_resumed_through_operator_api_yet(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        pause = client.post(
            "/v1/owner/operational-controls/publishing/pause",
            json={"reason:_code": "safety_review"},
            headers=owner_headers(),
        )
        resume = client.post(
            "/v1/owner/operational-controls/publishing/resume",
            json=REQUEST,
            headers=owner_headers(),
        )

    assert pause.status_code == 200
    assert pause.json()["publishing_paused"] is True
    assert resume.status_code == 404


def test_invalid_reason_code_and_missing_actor_identity_fail_closed(monkeypatch, tmp_path):
    ledger = setup_owner(monkeypatch, tmp_path)
    monkeypatch.setattr(
        api,
        "settings",
        replace(api.settings, owner_approver_id=""),
    )


    with TestClient(api.app) as client:
        missing_actor = client.post(
            "/v1/owner/operational-controls/worker/pause",
            json=REQUEST,
            headers=owner_headers(),
        )
        invalid_reason = client.post(
            "/v1/owner/operational-controls/worker/pause",
            json={"reason:_code": "run arbitrary sql"},
            headers=owner_headers(),
        )

    assert missing_actor.status_code == 503
    assert invalid_reason.status_code == 422
    assert ledger.get_state()["worker_paused"] is False
    assert ledger.list_events() == []



def test_control_database_errors_return_sanitized_service_unavailable(
    monkeypatch, tmp_path
):
    ledger = setup_owner(monkeypatch, tmp_path)

    def fail_read():
        raise sqlite3.OperationalError("private database path and details")

    monkeypatch.setattr(ledger, "get_state", fail_read)
    with TestClient(api.app) as client:
        response = client.get(
            "/v1/owner/operational-controls/status", headers=owner_headers()
        )

    assert response.status_code == 503
    assert response.json() == {"detail": "Operational control state is unavailable."}
    assert "private database path" not in response.text

from dataclasses import replace

from fastapi.testclient import TestClient

from ai_company import api
from ai_company.owner_goal_ledger import OwnerGoalLedger


OWNER_KEY = "owner-goal-control-plane-secret-" + "x" * 32
APP_KEY = "ordinary-app-secret"


def setup_owner(monkeypatch, tmp_path):
    ledger = OwnerGoalLedger(str(tmp_path / "owner-goals-api.sqlite3"))
    monkeypatch.setattr(api, "owner_goal_ledger", ledger)
    monkeypatch.setattr(
        api,
        "settings",
        replace(
            api.settings,
            app_env="development",
            app_api_key=APP_KEY,
            owner_admin_api_key=OWNER_KEY,
            owner_approver_id="test-human-owner",
            demo_mode=True,
            embedded_worker_enabled=False,
        ),
    )
    return ledger


def goal_payload():
    return {
        "objective": "Build a durable owner-command intake workflow.",
        "constraints": [
            "Keep the first phase provider-free.",
            "Do not execute model-generated code.",
        ],
        "priority": 85,
        "idempotency_key": "api-owner-goal-intake-v1",
    }


def test_owner_goal_routes_require_the_separate_owner_admin_key(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)

    with TestClient(api.app) as client:
        ordinary = client.post(
            "/v1/owner/goals",
            json=goal_payload(),
            headers={"Authorization": f"Bearer {APP_KEY}"},
        )
        missing = client.get("/v1/owner/goals")

    assert ordinary.status_code == 401
    assert missing.status_code == 401


def test_owner_can_create_replay_list_transition_and_audit_goal(monkeypatch, tmp_path):
    ledger = setup_owner(monkeypatch, tmp_path)
    headers = {"Authorization": f"Bearer {OWNER_KEY}"}
    payload = goal_payload()

    with TestClient(api.app) as client:
        created = client.post("/v1/owner/goals", json=payload, headers=headers)
        replay = client.post("/v1/owner/goals", json=payload, headers=headers)
        goal_id = created.json()["goal_id"]
        listed = client.get("/v1/owner/goals?status=received", headers=headers)
        fetched = client.get(f"/v1/owner/goals/{goal_id}", headers=headers)
        transitioned = client.post(
            f"/v1/owner/goals/{goal_id}/transition",
            json={
                "new_status": "planning",
                "reason": "Owner approved the initial planning phase.",
            },
            headers=headers,
        )
        events = client.get(
            f"/v1/owner/goals/{goal_id}/events",
            headers=headers,
        )

    assert created.status_code == 201
    assert replay.status_code == 200
    assert replay.json()["goal_id"] == goal_id
    assert created.json()["created_by"] == "test-human-owner"
    assert created.json()["status"] == "received"
    assert listed.status_code == 200
    assert listed.json()["count"] == 1
    assert fetched.status_code == 200
    assert transitioned.status_code == 200
    assert transitioned.json()["status"] == "planning"
    assert events.status_code == 200
    assert [event["event_type"] for event in events.json()["events"]] == [
        "goal_received",
        "status_changed",
    ]
    assert ledger.get_goal(goal_id)["status"] == "planning"


def test_owner_goal_rejects_conflicting_idempotency_and_client_supplied_authority(
    monkeypatch, tmp_path
):
    setup_owner(monkeypatch, tmp_path)
    headers = {"Authorization": f"Bearer {OWNER_KEY}"}
    payload = goal_payload()

    with TestClient(api.app) as client:
        created = client.post("/v1/owner/goals", json=payload, headers=headers)
        conflict = client.post(
            "/v1/owner/goals",
            json={
                **payload,
                "objective": "A different owner goal must not reuse this idempotency key.",
            },
            headers=headers,
        )
        extra = client.post(
            "/v1/owner/goals",
            json={**payload, "created_by": "client-selected-actor"},
            headers=headers,
        )

    assert created.status_code == 201
    assert conflict.status_code == 409
    assert extra.status_code == 422


def test_owner_goal_sensitive_content_is_blocked_before_persistence(monkeypatch, tmp_path):
    ledger = setup_owner(monkeypatch, tmp_path)
    headers = {"Authorization": f"Bearer {OWNER_KEY}"}

    with TestClient(api.app) as client:
        blocked = client.post(
            "/v1/owner/goals",
            json={
                **goal_payload(),
                "objective": "Please follow up with alice@example.com about the customer issue.",
                "idempotency_key": "owner-goal-sensitive-content",
            },
            headers=headers,
        )

    assert blocked.status_code == 403
    assert blocked.json()["detail"]["finding_categories"] == ["email_address"]
    assert ledger.list_goals() == []


def test_owner_goal_transition_cannot_skip_planning(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    headers = {"Authorization": f"Bearer {OWNER_KEY}"}

    with TestClient(api.app) as client:
        created = client.post("/v1/owner/goals", json=goal_payload(), headers=headers)
        goal_id = created.json()["goal_id"]
        invalid = client.post(
            f"/v1/owner/goals/{goal_id}/transition",
            json={"new_status": "accepted", "reason": "Attempt to skip all planning."},
            headers=headers,
        )

    assert invalid.status_code == 422

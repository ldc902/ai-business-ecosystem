from dataclasses import replace

from fastapi.testclient import TestClient

from ai_company import api
from ai_company.agent_message_ledger import AgentMessageLedger


OWNER_KEY = "agent-message-owner-control-secret-" + "x" * 32
APP_KEY = "ordinary-app-secret"


def setup_owner(monkeypatch, tmp_path):
    ledger = AgentMessageLedger(str(tmp_path / "agent-messages-api.sqlite3"))
    monkeypatch.setattr(api, "agent_message_ledger", ledger)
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


def message_payload():
    return {
        "sender_agent_id": "research",
        "recipient_agent_id": "critic",
        "message_type": "task_context",
        "correlation_id": "b6edc54d-c317-48a2-a6ec-6c7f4ec1de88",
        "task_id": "research_summary",
        "payload": {
            "objective": "Summarize the evidence and list material uncertainties.",
            "acceptance_criteria": ["Cite the evidence.", "Separate facts from assumptions."],
        },
        "idempotency_key": "api-message-task-context-v1",
    }


def test_agent_message_routes_require_the_separate_owner_admin_key(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        denied_post = client.post(
            "/v1/owner/agent-messages",
            json=message_payload(),
            headers={"Authorization": f"Bearer {APP_KEY}"},
        )
        denied_read = client.get(
            "/v1/owner/agent-messages",
            headers={"Authorization": f"Bearer {APP_KEY}"},
        )
        missing = client.get("/v1/owner/agent-messages")
    assert denied_post.status_code == 401
    assert denied_read.status_code == 401
    assert missing.status_code == 401


def test_owner_can_record_replay_list_read_and_transition_message(monkeypatch, tmp_path):
    ledger = setup_owner(monkeypatch, tmp_path)
    headers = {"Authorization": f"Bearer {OWNER_KEY}"}

    with TestClient(api.app) as client:
        created = client.post("/v1/owner/agent-messages", json=message_payload(), headers=headers)
        replay = client.post("/v1/owner/agent-messages", json=message_payload(), headers=headers)
        message_id = created.json()["message_id"]
        inbox = client.get(
            "/v1/owner/agent-messages?recipient_agent_id=critic",
            headers=headers,
        )
        fetched = client.get(f"/v1/owner/agent-messages/{message_id}", headers=headers)
        transitioned = client.post(
            f"/v1/owner/agent-messages/{message_id}/transition",
            json={
                "new_status": "acknowledged",
                "reason": "Owner records the local acknowledgement after review.",
            },
            headers=headers,
        )
        history = client.get(
            f"/v1/owner/agent-messages/{message_id}/events",
            headers=headers,
        )

    assert created.status_code == 201
    assert created.json()["status"] == "recorded"
    assert created.json()["delivery_enabled"] is False
    assert created.json()["execution_enabled"] is False
    assert replay.status_code == 200
    assert replay.json()["message_id"] == message_id
    assert inbox.status_code == 200
    assert inbox.json()["count"] == 1
    assert inbox.json()["delivery_enabled"] is False
    assert fetched.status_code == 200
    assert transitioned.status_code == 200
    assert transitioned.json()["status"] == "acknowledged"
    assert [event["event_type"] for event in history.json()["events"]] == [
        "message_recorded",
        "message_acknowledged",
    ]
    assert history.json()["events"][-1]["actor"] == "test-human-owner"
    assert ledger.get_message(message_id)["status"] == "acknowledged"


def test_owner_message_rejects_invalid_payload_and_client_supplied_authority(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    headers = {"Authorization": f"Bearer {OWNER_KEY}"}
    with TestClient(api.app) as client:
        invalid_payload = client.post(
            "/v1/owner/agent-messages",
            json={**message_payload(), "payload": {"note": "not a task context"}},
            headers=headers,
        )
        extra_authority = client.post(
            "/v1/owner/agent-messages",
            json={**message_payload(), "actor": "client-selected-agent"},
            headers=headers,
        )
    assert invalid_payload.status_code == 422
    assert extra_authority.status_code == 422


def test_sensitive_message_payload_is_blocked_before_persistence(monkeypatch, tmp_path):
    ledger = setup_owner(monkeypatch, tmp_path)
    headers = {"Authorization": f"Bearer {OWNER_KEY}"}
    payload = {
        "sender_agent_id": "research",
        "recipient_agent_id": "critic",
        "message_type": "coordination_note",
        "correlation_id": "b6edc54d-c317-48a2-a6ec-6c7f4ec1de88",
        "task_id": None,
        "payload": {"note": "Contact the customer at alice@example.com about this issue."},
        "idempotency_key": "sensitive-message-test-1",
    }
    with TestClient(api.app) as client:
        blocked = client.post("/v1/owner/agent-messages", json=payload, headers=headers)
    assert blocked.status_code == 403
    assert blocked.json()["detail"]["finding_categories"] == ["email_address"]
    assert ledger.list_messages() == []


def test_message_transition_rejects_unauthorized_status_and_unknown_message(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    headers = {"Authorization": f"Bearer {OWNER_KEY}"}
    with TestClient(api.app) as client:
        missing = client.post(
            "/v1/owner/agent-messages/00000000-0000-4000-8000-000000000000/transition",
            json={"new_status": "acknowledged", "reason": "Owner records an acknowledgement."},
            headers=headers,
        )
        wrong_status = client.post(
            "/v1/owner/agent-messages/00000000-0000-4000-8000-000000000000/transition",
            json={"new_status": "recorded", "reason": "This status is not transitionable."},
            headers=headers,
        )
    assert missing.status_code == 404
    assert wrong_status.status_code == 422

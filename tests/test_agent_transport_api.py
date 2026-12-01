from dataclasses import replace

from fastapi.testclient import TestClient

from ai_company import api
from ai_company.agent_credentials import AgentCredentialLedger
from ai_company.agent_message_ledger import AgentMessageLedger


APP_KEY = "ordinary-app-key-not-an-agent-credential"


def setup_transport(monkeypatch, tmp_path):
    message_ledger = AgentMessageLedger(str(tmp_path / "agent-messages.sqlite3"))
    credential_ledger = AgentCredentialLedger(str(tmp_path / "agent-credentials.sqlite3"))
    monkeypatch.setattr(api, "agent_message_ledger", message_ledger)
    monkeypatch.setattr(api, "agent_credential_ledger", credential_ledger)
    monkeypatch.setattr(
        api,
        "settings",
        replace(
            api.settings,
            app_env="development",
            app_api_key=APP_KEY,
            owner_admin_api_key="owner-control-key-for-tests",
            owner_approver_id="test-human-owner",
            demo_mode=True,
            embedded_worker_enabled=False,
        ),
    )
    research = credential_ledger.issue_credential(
        agent_id="research", actor="test-human-owner"
    )
    strategy = credential_ledger.issue_credential(
        agent_id="strategy", actor="test-human-owner"
    )
    return message_ledger, credential_ledger, research, strategy


def message_body(**overrides):
    body = {
        "recipient_agent_id": "critic",
        "message_type": "task_context",
        "correlation_id": "b6edc54d-c317-48a2-a6ec-6c7f4ec1de88",
        "task_id": "research_summary",
        "payload": {
            "objective": "Summarize the evidence and identify material uncertainty.",
            "acceptance_criteria": [
                "Cite supporting evidence.",
                "Separate facts from assumptions.",
            ],
        },
        "idempotency_key": "agent-message-task-context-v1",
    }
    body.update(overrides)
    return body


def client(peer="127.0.0.1"):
    return TestClient(api.app, client=(peer, 54321))


def test_agent_submission_derives_sender_from_credential_and_records_only(monkeypatch, tmp_path):
    _, _, research, _ = setup_transport(monkeypatch, tmp_path)
    with client() as test_client:
        response = test_client.post(
            "/v1/agent/messages",
            json=message_body(),
            headers={"Authorization": f"Bearer {research['credential']}"},
        )
    assert response.status_code == 201
    data = response.json()
    assert data["sender_agent_id"] == "research"
    assert data["recipient_agent_id"] == "critic"
    assert data["status"] == "recorded"
    assert data["delivery_enabled"] is False
    assert data["execution_enabled"] is False
    assert data["idempotency_key"] == "agent-message-task-context-v1"
    assert response.headers["cache-control"] == "no-store, max-age=0"
    assert response.headers["pragma"] == "no-cache"



def test_agent_submission_requires_a_valid_bearer_credential(monkeypatch, tmp_path):
    setup_transport(monkeypatch, tmp_path)
    with client() as test_client:
        missing = test_client.post("/v1/agent/messages", json=message_body())
        invalid = test_client.post(
            "/v1/agent/messages",
            json=message_body(),
            headers={"Authorization": "Bearer not-a-valid-agent-token"},
        )
    assert missing.status_code == 401
    assert invalid.status_code == 401


def test_revoked_agent_credential_is_rejected_immediately(monkeypatch, tmp_path):
    _, ledger, research, _ = setup_transport(monkeypatch, tmp_path)
    ledger.revoke_credential(
        research["metadata"]["credential_id"],
        actor="test-human-owner",
        reason="Revoke credential for the transport test.",
    )
    with client() as test_client:
        response = test_client.post(
            "/v1/agent/messages",
            json=message_body(),
            headers={"Authorization": f"Bearer {research['credential']}"},
        )
    assert response.status_code == 401


def test_client_cannot_spoof_sender_identity_in_request_body(monkeypatch, tmp_path):
    _, _, research, _ = setup_transport(monkeypatch, tmp_path)
    with client() as test_client:
        response = test_client.post(
            "/v1/agent/messages",
            json=message_body(sender_agent_id="executive"),
            headers={"Authorization": f"Bearer {research['credential']}"},
        )
    assert response.status_code == 422


def test_agent_idempotency_keys_are_namespaced_by_authenticated_sender(monkeypatch, tmp_path):
    ledger, _, research, strategy = setup_transport(monkeypatch, tmp_path)
    with client() as test_client:
        first = test_client.post(
            "/v1/agent/messages",
            json=message_body(),
            headers={"Authorization": f"Bearer {research['credential']}"},
        )
        second = test_client.post(
            "/v1/agent/messages",
            json=message_body(),
            headers={"Authorization": f"Bearer {strategy['credential']}"},
        )
    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["message_id"] != second.json()["message_id"]
    assert first.json()["sender_agent_id"] == "research"
    assert second.json()["sender_agent_id"] == "strategy"
    assert len(ledger.list_messages()) == 2


def test_agent_submission_replay_is_idempotent_and_content_conflict_is_409(monkeypatch, tmp_path):
    _, _, research, _ = setup_transport(monkeypatch, tmp_path)
    headers = {"Authorization": f"Bearer {research['credential']}"}
    with client() as test_client:
        first = test_client.post("/v1/agent/messages", json=message_body(), headers=headers)
        replay = test_client.post("/v1/agent/messages", json=message_body(), headers=headers)
        conflict = test_client.post(
            "/v1/agent/messages",
            json=message_body(
                payload={
                    "objective": "A materially different objective for the same key.",
                    "acceptance_criteria": [
                        "Cite supporting evidence.",
                        "Separate facts from assumptions.",
                    ],
                }
            ),
            headers=headers,
        )
    assert first.status_code == 201
    assert replay.status_code == 200
    assert replay.json()["message_id"] == first.json()["message_id"]
    assert conflict.status_code == 409


def test_agent_cannot_send_a_message_to_itself(monkeypatch, tmp_path):
    _, _, research, _ = setup_transport(monkeypatch, tmp_path)
    with client() as test_client:
        response = test_client.post(
            "/v1/agent/messages",
            json=message_body(recipient_agent_id="research"),
            headers={"Authorization": f"Bearer {research['credential']}"},
        )
    assert response.status_code == 422


def test_agent_transport_rejects_non_loopback_peer_even_with_valid_credential(monkeypatch, tmp_path):
    _, _, research, _ = setup_transport(monkeypatch, tmp_path)
    with client("192.0.2.25") as test_client:
        response = test_client.post(
            "/v1/agent/messages",
            json=message_body(),
            headers={"Authorization": f"Bearer {research['credential']}"},
        )
    assert response.status_code == 403


def test_ordinary_application_key_is_not_an_agent_credential(monkeypatch, tmp_path):
    setup_transport(monkeypatch, tmp_path)
    with client() as test_client:
        response = test_client.post(
            "/v1/agent/messages",
            json=message_body(),
            headers={"Authorization": f"Bearer {APP_KEY}"},
        )
    assert response.status_code == 401


def test_sensitive_agent_payload_is_blocked_before_persistence(monkeypatch, tmp_path):
    ledger, _, research, _ = setup_transport(monkeypatch, tmp_path)
    with client() as test_client:
        response = test_client.post(
            "/v1/agent/messages",
            json=message_body(
                payload={
                    "objective": "Send the report to person@example.com and summarize findings.",
                    "acceptance_criteria": [
                        "Cite supporting evidence.",
                        "Separate facts from assumptions.",
                    ],
                }
            ),
            headers={"Authorization": f"Bearer {research['credential']}"},
        )
    assert response.status_code == 403
    assert ledger.list_messages() == []

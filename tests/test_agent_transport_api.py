from dataclasses import replace

from fastapi.testclient import TestClient

from ai_company import api
from ai_company.agent_credentials import AgentCredentialLedger
from ai_company.agent_message_ledger import AgentMessageLedger
from ai_company.agent_registry import AgentRegistry


APP_KEY = "ordinary-app-key-not-an-agent-credential"


def _enable_agent(registry, agent_id: str):
    registry.configure_agent(
        agent_id,
        display_name=f"{agent_id.title()} Specialist",
        role=agent_id,
        provider="ollama_local",
        model="qwen3:1.7b",
        adapter_version="ollama-local-v1",
        modalities=["text"],
        capabilities=[],
        declared_scopes=[],
        actor="test-human-owner",
        reason="Prepare the identity for agent transport tests.",
    )
    registry.transition_agent(
        agent_id,
        new_status="enabled",
        actor="test-human-owner",
        reason="Enable the identity for local transport tests.",
    )


def setup_transport(monkeypatch, tmp_path):
    database = str(tmp_path / "agent-transport.sqlite3")
    message_ledger = AgentMessageLedger(database)
    credential_ledger = AgentCredentialLedger(database)
    registry = AgentRegistry(database)
    for agent_id in ("research", "strategy", "critic", "reviewer"):
        _enable_agent(registry, agent_id)
    monkeypatch.setattr(api, "agent_message_ledger", message_ledger)
    monkeypatch.setattr(api, "agent_credential_ledger", credential_ledger)
    monkeypatch.setattr(api, "agent_registry", registry)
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



def test_inbox_returns_only_messages_for_authenticated_recipient_in_stable_order(monkeypatch, tmp_path):
    ledger, credentials, research, strategy = setup_transport(monkeypatch, tmp_path)
    critic = credentials.issue_credential(agent_id="critic", actor="test-human-owner")
    reviewer = credentials.issue_credential(agent_id="reviewer", actor="test-human-owner")

    with client() as test_client:
        first = test_client.post(
            "/v1/agent/messages",
            json=message_body(idempotency_key="inbox-first"),
            headers={"Authorization": f"Bearer {research['credential']}"},
        )
        second = test_client.post(
            "/v1/agent/messages",
            json=message_body(idempotency_key="inbox-second"),
            headers={"Authorization": f"Bearer {strategy['credential']}"},
        )
        other_recipient = test_client.post(
            "/v1/agent/messages",
            json=message_body(
                recipient_agent_id="reviewer",
                idempotency_key="inbox-other-recipient",
            ),
            headers={"Authorization": f"Bearer {research['credential']}"},
        )
        inbox = test_client.post(
            "/v1/agent/inbox/receive",
            json={},
            headers={"Authorization": f"Bearer {critic['credential']}"},
        )

    assert first.status_code == second.status_code == other_recipient.status_code == 201
    assert inbox.status_code == 200
    data = inbox.json()
    assert data["agent_id"] == "critic"
    assert data["count"] == 2
    expected_order = sorted(
        [first.json(), second.json()],
        key=lambda item: (item["created_at"], item["message_id"]),
    )
    assert [item["message_id"] for item in data["messages"]] == [
        item["message_id"] for item in expected_order
    ]
    assert all(item["recipient_agent_id"] == "critic" for item in data["messages"])
    assert data["delivery_enabled"] is True
    assert data["execution_enabled"] is False
    assert inbox.headers["cache-control"] == "no-store, max-age=0"
    assert inbox.headers["pragma"] == "no-cache"
    assert ledger.get_message(other_recipient.json()["message_id"])["recipient_agent_id"] == "reviewer"


def test_inbox_redelivers_pending_message_and_appends_each_delivery_attempt(monkeypatch, tmp_path):
    ledger, credentials, research, _ = setup_transport(monkeypatch, tmp_path)
    critic = credentials.issue_credential(agent_id="critic", actor="test-human-owner")
    headers = {"Authorization": f"Bearer {critic['credential']}"}

    with client() as test_client:
        sent = test_client.post(
            "/v1/agent/messages",
            json=message_body(idempotency_key="inbox-redelivery"),
            headers={"Authorization": f"Bearer {research['credential']}"},
        )
        first = test_client.post("/v1/agent/inbox/receive", json={}, headers=headers)
        second = test_client.post("/v1/agent/inbox/receive", json={}, headers=headers)
        message_id = sent.json()["message_id"]
        history = test_client.get(
            f"/v1/owner/agent-messages/{message_id}/events",
            headers={"Authorization": "Bearer owner-control-key-for-tests"},
        )

    assert sent.status_code == 201
    assert first.status_code == second.status_code == 200
    first_item = first.json()["messages"][0]
    second_item = second.json()["messages"][0]
    assert first_item["message_id"] == second_item["message_id"] == message_id
    assert first_item["delivery_attempt"] == 1
    assert first_item["redelivered"] is False
    assert second_item["delivery_attempt"] == 2
    assert second_item["redelivered"] is True
    assert [event["event_type"] for event in history.json()["events"]] == [
        "message_recorded",
        "message_delivery_attempted",
        "message_delivery_attempted",
    ]
    assert [event["details"]["delivery_attempt"] for event in history.json()["events"][1:]] == [1, 2]
    assert [event["actor"] for event in history.json()["events"][1:]] == ["critic", "critic"]
    assert ledger.get_message(message_id)["status"] == "recorded"


def test_inbox_requires_an_active_agent_credential(monkeypatch, tmp_path):
    _, credentials, _, _ = setup_transport(monkeypatch, tmp_path)
    critic = credentials.issue_credential(agent_id="critic", actor="test-human-owner")
    credentials.revoke_credential(
        critic["metadata"]["credential_id"],
        actor="test-human-owner",
        reason="Revoke inbox access for the authentication test.",
    )
    with client() as test_client:
        missing = test_client.post("/v1/agent/inbox/receive", json={})
        invalid = test_client.post(
            "/v1/agent/inbox/receive",
            json={},
            headers={"Authorization": "Bearer invalid-agent-token"},
        )
        revoked = test_client.post(
            "/v1/agent/inbox/receive",
            json={},
            headers={"Authorization": f"Bearer {critic['credential']}"},
        )
    assert missing.status_code == invalid.status_code == revoked.status_code == 401


def test_inbox_rejects_non_loopback_peer_even_with_valid_credential(monkeypatch, tmp_path):
    _, credentials, _, _ = setup_transport(monkeypatch, tmp_path)
    critic = credentials.issue_credential(agent_id="critic", actor="test-human-owner")
    with client("192.0.2.26") as test_client:
        response = test_client.post(
            "/v1/agent/inbox/receive",
            json={},
            headers={"Authorization": f"Bearer {critic['credential']}"},
        )
    assert response.status_code == 403


def test_inbox_request_cannot_select_another_recipient_or_exceed_limit(monkeypatch, tmp_path):
    _, credentials, _, _ = setup_transport(monkeypatch, tmp_path)
    critic = credentials.issue_credential(agent_id="critic", actor="test-human-owner")
    headers = {"Authorization": f"Bearer {critic['credential']}"}
    with client() as test_client:
        spoofed_recipient = test_client.post(
            "/v1/agent/inbox/receive",
            json={"recipient_agent_id": "reviewer"},
            headers=headers,
        )
        invalid_limit = test_client.post(
            "/v1/agent/inbox/receive",
            json={"limit": 101},
            headers=headers,
        )
    assert spoofed_recipient.status_code == 422
    assert invalid_limit.status_code == 422


def test_inbox_excludes_messages_rejected_by_owner(monkeypatch, tmp_path):
    _, credentials, research, _ = setup_transport(monkeypatch, tmp_path)
    critic = credentials.issue_credential(agent_id="critic", actor="test-human-owner")
    headers = {"Authorization": f"Bearer {critic['credential']}"}
    with client() as test_client:
        rejected = test_client.post(
            "/v1/agent/messages",
            json=message_body(idempotency_key="inbox-rejected"),
            headers={"Authorization": f"Bearer {research['credential']}"},
        )
        rejected_id = rejected.json()["message_id"]
        rejected_transition = test_client.post(
            f"/v1/owner/agent-messages/{rejected_id}/transition",
            json={
                "new_status": "rejected",
                "reason": "Owner rejected this message before recipient review.",
            },
            headers={"Authorization": "Bearer owner-control-key-for-tests"},
        )
        pending = test_client.post(
            "/v1/agent/messages",
            json=message_body(idempotency_key="inbox-still-pending"),
            headers={"Authorization": f"Bearer {research['credential']}"},
        )
        inbox = test_client.post("/v1/agent/inbox/receive", json={}, headers=headers)

    assert rejected.status_code == pending.status_code == 201
    assert rejected_transition.status_code == 200
    assert rejected_transition.json()["status"] == "rejected"
    assert inbox.status_code == 200
    assert [item["message_id"] for item in inbox.json()["messages"]] == [
        pending.json()["message_id"]
    ]



def test_recipient_can_acknowledge_a_delivered_message_and_audit_identity(monkeypatch, tmp_path):
    _, credentials, research, _ = setup_transport(monkeypatch, tmp_path)
    critic = credentials.issue_credential(agent_id="critic", actor="test-human-owner")
    sender_headers = {"Authorization": f"Bearer {research['credential']}"}
    recipient_headers = {"Authorization": f"Bearer {critic['credential']}"}

    with client() as test_client:
        sent = test_client.post(
            "/v1/agent/messages",
            json=message_body(idempotency_key="acknowledge-success"),
            headers=sender_headers,
        )
        message_id = sent.json()["message_id"]
        received = test_client.post(
            "/v1/agent/inbox/receive", json={}, headers=recipient_headers
        )
        acknowledged = test_client.post(
            f"/v1/agent/messages/{message_id}/acknowledge",
            headers=recipient_headers,
        )
        history = test_client.get(
            f"/v1/owner/agent-messages/{message_id}/events",
            headers={"Authorization": "Bearer owner-control-key-for-tests"},
        )

    assert sent.status_code == 201
    assert received.status_code == 200
    assert acknowledged.status_code == 200
    data = acknowledged.json()
    assert data["status"] == "acknowledged"
    assert data["acknowledged_now"] is True
    assert data["delivery_enabled"] is True
    assert data["execution_enabled"] is False
    assert acknowledged.headers["cache-control"] == "no-store, max-age=0"
    assert acknowledged.headers["pragma"] == "no-cache"
    assert [event["event_type"] for event in history.json()["events"]] == [
        "message_recorded",
        "message_delivery_attempted",
        "message_acknowledged",
    ]
    assert history.json()["events"][-1]["actor"] == "critic"
    assert history.json()["events"][-1]["details"]["acknowledgement"] == "recipient"


def test_recipient_acknowledgement_is_idempotent_without_duplicate_audit(monkeypatch, tmp_path):
    _, credentials, research, _ = setup_transport(monkeypatch, tmp_path)
    critic = credentials.issue_credential(agent_id="critic", actor="test-human-owner")
    sender_headers = {"Authorization": f"Bearer {research['credential']}"}
    recipient_headers = {"Authorization": f"Bearer {critic['credential']}"}

    with client() as test_client:
        sent = test_client.post(
            "/v1/agent/messages",
            json=message_body(idempotency_key="acknowledge-idempotent"),
            headers=sender_headers,
        )
        message_id = sent.json()["message_id"]
        test_client.post("/v1/agent/inbox/receive", json={}, headers=recipient_headers)
        first = test_client.post(
            f"/v1/agent/messages/{message_id}/acknowledge", headers=recipient_headers
        )
        replay = test_client.post(
            f"/v1/agent/messages/{message_id}/acknowledge", headers=recipient_headers
        )
        history = test_client.get(
            f"/v1/owner/agent-messages/{message_id}/events",
            headers={"Authorization": "Bearer owner-control-key-for-tests"},
        )

    assert first.status_code == replay.status_code == 200
    assert first.json()["acknowledged_now"] is True
    assert replay.json()["acknowledged_now"] is False
    assert replay.json()["message_id"] == message_id
    assert [event["event_type"] for event in history.json()["events"]].count(
        "message_acknowledged"
    ) == 1


def test_non_recipient_cannot_acknowledge_another_agents_message(monkeypatch, tmp_path):
    ledger, credentials, research, _ = setup_transport(monkeypatch, tmp_path)
    critic = credentials.issue_credential(agent_id="critic", actor="test-human-owner")
    strategy = credentials.issue_credential(agent_id="strategy", actor="test-human-owner")
    with client() as test_client:
        sent = test_client.post(
            "/v1/agent/messages",
            json=message_body(idempotency_key="acknowledge-wrong-recipient"),
            headers={"Authorization": f"Bearer {research['credential']}"},
        )
        message_id = sent.json()["message_id"]
        test_client.post(
            "/v1/agent/inbox/receive",
            json={},
            headers={"Authorization": f"Bearer {critic['credential']}"},
        )
        denied = test_client.post(
            f"/v1/agent/messages/{message_id}/acknowledge",
            headers={"Authorization": f"Bearer {strategy['credential']}"},
        )
    assert sent.status_code == 201
    assert denied.status_code == 404
    assert ledger.get_message(message_id)["status"] == "recorded"


def test_agent_cannot_acknowledge_before_message_is_delivered(monkeypatch, tmp_path):
    ledger, credentials, research, _ = setup_transport(monkeypatch, tmp_path)
    critic = credentials.issue_credential(agent_id="critic", actor="test-human-owner")
    with client() as test_client:
        sent = test_client.post(
            "/v1/agent/messages",
            json=message_body(idempotency_key="acknowledge-before-delivery"),
            headers={"Authorization": f"Bearer {research['credential']}"},
        )
        message_id = sent.json()["message_id"]
        denied = test_client.post(
            f"/v1/agent/messages/{message_id}/acknowledge",
            headers={"Authorization": f"Bearer {critic['credential']}"},
        )
    assert sent.status_code == 201
    assert denied.status_code == 409
    assert ledger.get_message(message_id)["status"] == "recorded"


def test_recipient_cannot_acknowledge_owner_rejected_message(monkeypatch, tmp_path):
    ledger, credentials, research, _ = setup_transport(monkeypatch, tmp_path)
    critic = credentials.issue_credential(agent_id="critic", actor="test-human-owner")
    with client() as test_client:
        sent = test_client.post(
            "/v1/agent/messages",
            json=message_body(idempotency_key="acknowledge-owner-rejected"),
            headers={"Authorization": f"Bearer {research['credential']}"},
        )
        message_id = sent.json()["message_id"]
        rejected = test_client.post(
            f"/v1/owner/agent-messages/{message_id}/transition",
            json={
                "new_status": "rejected",
                "reason": "Owner rejected this message before recipient acknowledgement.",
            },
            headers={"Authorization": "Bearer owner-control-key-for-tests"},
        )
        denied = test_client.post(
            f"/v1/agent/messages/{message_id}/acknowledge",
            headers={"Authorization": f"Bearer {critic['credential']}"},
        )
    assert rejected.status_code == 200
    assert denied.status_code == 409
    assert ledger.get_message(message_id)["status"] == "rejected"


def test_acknowledgement_requires_an_active_agent_credential(monkeypatch, tmp_path):
    _, credentials, research, _ = setup_transport(monkeypatch, tmp_path)
    critic = credentials.issue_credential(agent_id="critic", actor="test-human-owner")
    credentials.revoke_credential(
        critic["metadata"]["credential_id"],
        actor="test-human-owner",
        reason="Revoke agent credential for acknowledgement authentication test.",
    )
    with client() as test_client:
        missing = test_client.post(
            "/v1/agent/messages/00000000-0000-4000-8000-000000000000/acknowledge"
        )
        invalid = test_client.post(
            "/v1/agent/messages/00000000-0000-4000-8000-000000000000/acknowledge",
            headers={"Authorization": "Bearer invalid-agent-token"},
        )
        revoked = test_client.post(
            "/v1/agent/messages/00000000-0000-4000-8000-000000000000/acknowledge",
            headers={"Authorization": f"Bearer {critic['credential']}"},
        )
    assert missing.status_code == invalid.status_code == revoked.status_code == 401


def test_acknowledgement_rejects_non_loopback_peer(monkeypatch, tmp_path):
    _, credentials, _, _ = setup_transport(monkeypatch, tmp_path)
    critic = credentials.issue_credential(agent_id="critic", actor="test-human-owner")
    with client("192.0.2.27") as test_client:
        response = test_client.post(
            "/v1/agent/messages/00000000-0000-4000-8000-000000000000/acknowledge",
            headers={"Authorization": f"Bearer {critic['credential']}"},
        )
    assert response.status_code == 403


def test_pausing_agent_revokes_credentials_and_blocks_old_token_after_reenable(
    monkeypatch, tmp_path
):
    _, ledger, research, _ = setup_transport(monkeypatch, tmp_path)
    owner_headers = {"Authorization": "Bearer owner-control-key-for-tests"}
    old_token = research["credential"]

    with client() as test_client:
        paused = test_client.post(
            "/v1/owner/agents/research/transition",
            json={
                "new_status": "paused",
                "reason": "Pause the research agent for credential rotation.",
            },
            headers=owner_headers,
        )
        blocked = test_client.post(
            "/v1/agent/messages",
            json=message_body(),
            headers={"Authorization": f"Bearer {old_token}"},
        )
        issue_while_paused = test_client.post(
            "/v1/owner/agent-credentials",
            json={"agent_id": "research"},
            headers=owner_headers,
        )
        reenabled = test_client.post(
            "/v1/owner/agents/research/transition",
            json={
                "new_status": "enabled",
                "reason": "Re-enable research after credential rotation.",
            },
            headers=owner_headers,
        )
        old_after_reenable = test_client.post(
            "/v1/agent/messages",
            json=message_body(),
            headers={"Authorization": f"Bearer {old_token}"},
        )
        new_credential = test_client.post(
            "/v1/owner/agent-credentials",
            json={"agent_id": "research"},
            headers=owner_headers,
        )
        new_token = new_credential.json()["credential"]
        new_request = test_client.post(
            "/v1/agent/messages",
            json=message_body(idempotency_key="after-reenable-new-token"),
            headers={"Authorization": f"Bearer {new_token}"},
        )

    assert paused.status_code == 200
    assert paused.json()["status"] == "paused"
    assert paused.json()["revoked_credential_count"] == 1
    assert blocked.status_code == 401
    assert issue_while_paused.status_code == 409
    assert reenabled.status_code == 200
    assert reenabled.json()["status"] == "enabled"
    assert old_after_reenable.status_code == 401
    assert new_credential.status_code == 201
    assert new_request.status_code == 201
    assert ledger.authenticate(old_token, require_enabled_agent=True) is None
    assert ledger.authenticate(new_token, require_enabled_agent=True)["agent_id"] == "research"


def test_paused_recipient_cannot_receive_new_agent_messages(monkeypatch, tmp_path):
    _, _, research, _ = setup_transport(monkeypatch, tmp_path)
    owner_headers = {"Authorization": "Bearer owner-control-key-for-tests"}

    with client() as test_client:
        paused = test_client.post(
            "/v1/owner/agents/critic/transition",
            json={
                "new_status": "paused",
                "reason": "Pause critic while its roster assignment is reviewed.",
            },
            headers=owner_headers,
        )
        submitted = test_client.post(
            "/v1/agent/messages",
            json=message_body(idempotency_key="to-paused-recipient"),
            headers={"Authorization": f"Bearer {research['credential']}"},
        )

    assert paused.status_code == 200
    assert paused.json()["status"] == "paused"
    assert submitted.status_code == 422

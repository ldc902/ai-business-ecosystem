from dataclasses import replace

from fastapi.testclient import TestClient

from ai_company import api
from ai_company.agent_catalog import AGENT_IDS
from ai_company.agent_credentials import AgentCredentialLedger
from ai_company.agent_message_ledger import AgentMessageLedger
from ai_company.agent_registry import AgentRegistry


OWNER_KEY = "authenticated-agent-owner-secret-" + "x" * 32
APP_KEY = "ordinary-app-secret"
CORRELATION_ID = "b6edc54d-c317-48a2-a6ec-6c7f4ec1de88"


def _enable_agent(registry: AgentRegistry, agent_id: str) -> None:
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
        reason="Prepare the identity for authenticated messaging tests.",
    )
    registry.transition_agent(
        agent_id,
        new_status="enabled",
        actor="test-human-owner",
        reason="Enable the local test agent identity.",
    )


def setup_agents(monkeypatch, tmp_path):
    database = str(tmp_path / "authenticated-agent-messaging.sqlite3")
    registry = AgentRegistry(database)
    credentials = AgentCredentialLedger(database)
    messages = AgentMessageLedger(database)
    for agent_id in ("research", "critic"):
        _enable_agent(registry, agent_id)
    research = credentials.issue_credential(
        agent_id="research",
        actor="test-human-owner",
        require_enabled_agent=True,
    )
    critic = credentials.issue_credential(
        agent_id="critic",
        actor="test-human-owner",
        require_enabled_agent=True,
    )
    monkeypatch.setattr(api, "agent_registry", registry)
    monkeypatch.setattr(api, "agent_credential_ledger", credentials)
    monkeypatch.setattr(api, "agent_message_ledger", messages)
    monkeypatch.setattr(
        api,
        "settings",
        replace(
            api.settings,
            app_env="development",
            app_api_key=APP_KEY,
            owner_admin_api_key=OWNER_KEY,
            demo_mode=True,
            embedded_worker_enabled=False,
        ),
    )
    return {
        "registry": registry,
        "credentials": credentials,
        "messages": messages,
        "research_token": research["credential"],
        "critic_token": critic["credential"],
    }


def headers(token: str):
    return {"Authorization": f"Bearer {token}"}


def task_message(**overrides):
    values = {
        "recipient_agent_id": "critic",
        "message_type": "task_context",
        "correlation_id": CORRELATION_ID,
        "task_id": "research_summary",
        "payload": {
            "objective": "Summarize the evidence and list material uncertainties.",
            "acceptance_criteria": [
                "Cite the evidence.",
                "Separate facts from assumptions.",
            ],
        },
        "idempotency_key": "agent-message-task-context-v1",
    }
    values.update(overrides)
    return values


def test_agent_endpoints_reject_missing_owner_and_ordinary_app_credentials(monkeypatch, tmp_path):
    context = setup_agents(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        missing = client.post("/v1/agent/messages", json=task_message())
        owner_token = client.post(
            "/v1/agent/messages",
            json=task_message(),
            headers=headers(OWNER_KEY),
        )
        app_token = client.post(
            "/v1/agent/messages",
            json=task_message(),
            headers=headers(APP_KEY),
        )
    assert missing.status_code == 401
    assert owner_token.status_code == 401
    assert app_token.status_code == 401
    assert context["messages"].list_messages() == []


def test_agent_sender_is_derived_from_credential_and_body_cannot_select_identity(monkeypatch, tmp_path):
    context = setup_agents(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        sent = client.post(
            "/v1/agent/messages",
            json=task_message(),
            headers=headers(context["research_token"]),
        )
        forged = client.post(
            "/v1/agent/messages",
            json=task_message(sender_agent_id="critic"),
            headers=headers(context["research_token"]),
        )
        self_send = client.post(
            "/v1/agent/messages",
            json=task_message(recipient_agent_id="research"),
            headers=headers(context["research_token"]),
        )

    assert sent.status_code == 201
    assert sent.headers["cache-control"] == "no-store, max-age=0"
    assert sent.json()["sender_agent_id"] == "research"
    assert sent.json()["recipient_agent_id"] == "critic"
    assert sent.json()["delivery_enabled"] is False
    assert sent.json()["execution_enabled"] is False
    assert forged.status_code == 422
    assert self_send.status_code == 422
    assert len(context["messages"].list_messages()) == 1


def test_agent_idempotency_keys_are_scoped_to_authenticated_sender(monkeypatch, tmp_path):
    context = setup_agents(monkeypatch, tmp_path)
    first_payload = task_message(idempotency_key="shared-client-key")
    second_payload = task_message(
        recipient_agent_id="research",
        idempotency_key="shared-client-key",
    )
    with TestClient(api.app) as client:
        first = client.post(
            "/v1/agent/messages",
            json=first_payload,
            headers=headers(context["research_token"]),
        )
        second = client.post(
            "/v1/agent/messages",
            json=second_payload,
            headers=headers(context["critic_token"]),
        )
        replay = client.post(
            "/v1/agent/messages",
            json=first_payload,
            headers=headers(context["research_token"]),
        )
    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["message_id"] != second.json()["message_id"]
    assert first.json()["sender_agent_id"] == "research"
    assert second.json()["sender_agent_id"] == "critic"
    assert replay.status_code == 200
    assert replay.json()["message_id"] == first.json()["message_id"]
    assert len(context["messages"].list_messages()) == 2


def test_inbox_is_recipient_scoped_and_acknowledgement_is_recipient_only(monkeypatch, tmp_path):
    context = setup_agents(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        sent = client.post(
            "/v1/agent/messages",
            json=task_message(),
            headers=headers(context["research_token"]),
        )
        message_id = sent.json()["message_id"]
        research_inbox = client.post(
            "/v1/agent/inbox/receive",
            json={"limit": 10},
            headers=headers(context["research_token"]),
        )
        critic_inbox = client.post(
            "/v1/agent/inbox/receive",
            json={"limit": 10},
            headers=headers(context["critic_token"]),
        )
        critic_redelivery = client.post(
            "/v1/agent/inbox/receive",
            json={"limit": 10},
            headers=headers(context["critic_token"]),
        )
        foreign_ack = client.post(
            f"/v1/agent/messages/{message_id}/acknowledge",
            headers=headers(context["research_token"]),
        )
        acknowledged = client.post(
            f"/v1/agent/messages/{message_id}/acknowledge",
            headers=headers(context["critic_token"]),
        )
        replay_ack = client.post(
            f"/v1/agent/messages/{message_id}/acknowledge",
            headers=headers(context["critic_token"]),
        )

    assert sent.status_code == 201
    assert research_inbox.status_code == 200
    assert research_inbox.json()["count"] == 0
    assert critic_inbox.status_code == 200
    assert critic_inbox.json()["count"] == 1
    assert critic_inbox.json()["messages"][0]["message_id"] == message_id
    assert critic_inbox.json()["messages"][0]["delivery_attempt"] == 1
    assert critic_redelivery.json()["messages"][0]["delivery_attempt"] == 2
    assert foreign_ack.status_code == 404
    assert acknowledged.status_code == 200
    assert acknowledged.json()["status"] == "acknowledged"
    assert acknowledged.json()["acknowledged_now"] is True
    assert replay_ack.status_code == 200
    assert replay_ack.json()["acknowledged_now"] is False
    assert [event["event_type"] for event in context["messages"].list_events(message_id)] == [
        "message_recorded",
        "message_delivery_attempted",
        "message_delivery_attempted",
        "message_acknowledged",
    ]


def test_revoked_credential_and_paused_agent_are_denied_immediately(monkeypatch, tmp_path):
    context = setup_agents(monkeypatch, tmp_path)
    credential = context["credentials"].list_credentials(agent_id="research")[0]
    context["credentials"].revoke_credential(
        credential["credential_id"],
        actor="test-human-owner",
        reason="Revoke the local research agent credential.",
    )
    with TestClient(api.app) as client:
        revoked = client.post(
            "/v1/agent/messages",
            json=task_message(),
            headers=headers(context["research_token"]),
        )
        pause = client.post(
            "/v1/owner/agents/critic/transition",
            json={"new_status": "paused", "reason": "Pause the critic agent for security review."},
            headers=headers(OWNER_KEY),
        )
        paused = client.post(
            "/v1/agent/inbox/receive",
            json={"limit": 10},
            headers=headers(context["critic_token"]),
        )

    assert revoked.status_code == 401
    assert pause.status_code == 200
    assert pause.json()["revoked_credential_count"] == 1
    assert paused.status_code == 401


def test_owner_can_inspect_agent_messages_without_enabling_execution(monkeypatch, tmp_path):
    context = setup_agents(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        sent = client.post(
            "/v1/agent/messages",
            json=task_message(),
            headers=headers(context["research_token"]),
        )
        message_id = sent.json()["message_id"]
        owner_list = client.get(
            "/v1/owner/agent-messages?recipient_agent_id=critic",
            headers=headers(OWNER_KEY),
        )
        owner_detail = client.get(
            f"/v1/owner/agent-messages/{message_id}",
            headers=headers(OWNER_KEY),
        )
    assert owner_list.status_code == 200
    assert owner_list.json()["count"] == 1
    assert owner_list.json()["delivery_enabled"] is False
    assert owner_detail.status_code == 200
    assert owner_detail.json()["execution_enabled"] is False

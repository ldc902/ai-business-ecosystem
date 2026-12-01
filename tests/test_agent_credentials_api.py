from dataclasses import replace

from fastapi.testclient import TestClient

from ai_company import api
from ai_company.agent_credentials import AgentCredentialLedger
from ai_company.agent_registry import AgentRegistry


OWNER_KEY = "agent-credential-owner-control-secret-" + "x" * 32
APP_KEY = "ordinary-app-secret"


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
        reason="Prepare the identity for credential API tests.",
    )
    registry.transition_agent(
        agent_id,
        new_status="enabled",
        actor="test-human-owner",
        reason="Enable the test identity for credential API checks.",
    )


def setup_owner(monkeypatch, tmp_path):
    database = str(tmp_path / "agent-credentials-api.sqlite3")
    ledger = AgentCredentialLedger(database)
    registry = AgentRegistry(database)
    _enable_agent(registry, "research")
    _enable_agent(registry, "critic")
    monkeypatch.setattr(api, "agent_credential_ledger", ledger)
    monkeypatch.setattr(api, "agent_registry", registry)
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


def owner_headers():
    return {"Authorization": f"Bearer {OWNER_KEY}"}


def test_agent_credential_routes_require_owner_admin(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        denied_issue = client.post(
            "/v1/owner/agent-credentials",
            json={"agent_id": "research"},
            headers={"Authorization": f"Bearer {APP_KEY}"},
        )
        denied_list = client.get(
            "/v1/owner/agent-credentials",
            headers={"Authorization": f"Bearer {APP_KEY}"},
        )
        missing = client.get("/v1/owner/agent-credentials")

    assert denied_issue.status_code == 401
    assert denied_list.status_code == 401
    assert missing.status_code == 401


def test_owner_can_issue_and_list_credential_without_exposing_token_again(monkeypatch, tmp_path):
    ledger = setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        issued = client.post(
            "/v1/owner/agent-credentials",
            json={"agent_id": "research"},
            headers=owner_headers(),
        )
        listed = client.get(
            "/v1/owner/agent-credentials?agent_id=research",
            headers=owner_headers(),
        )

    assert issued.status_code == 201
    assert issued.headers["cache-control"] == "no-store, max-age=0"
    token = issued.json()["credential"]
    credential_id = issued.json()["credential_id"]
    assert token.startswith(f"aic_{credential_id}_")
    assert issued.json()["agent_id"] == "research"
    assert listed.status_code == 200
    assert listed.json()["count"] == 1
    listed_item = listed.json()["credentials"][0]
    assert listed_item["credential_id"] == credential_id
    assert "credential" not in listed_item
    assert "token_digest" not in listed_item
    assert token not in listed.text
    assert ledger.authenticate(token)["agent_id"] == "research"


def test_owner_can_revoke_credential_and_repeat_without_duplicate_audit(monkeypatch, tmp_path):
    ledger = setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        issued = client.post(
            "/v1/owner/agent-credentials",
            json={"agent_id": "critic"},
            headers=owner_headers(),
        )
        credential_id = issued.json()["credential_id"]
        first = client.post(
            f"/v1/owner/agent-credentials/{credential_id}/revoke",
            json={"reason": "Owner is rotating the local critic credential."},
            headers=owner_headers(),
        )
        replay = client.post(
            f"/v1/owner/agent-credentials/{credential_id}/revoke",
            json={"reason": "Owner is rotating the local critic credential."},
            headers=owner_headers(),
        )
        history = client.get(
            f"/v1/owner/agent-credentials/{credential_id}/events",
            headers=owner_headers(),
        )

    assert issued.status_code == 201
    assert first.status_code == 200
    assert first.json()["revoked"] is True
    assert first.json()["revoked_now"] is True
    assert replay.status_code == 200
    assert replay.json()["revoked_now"] is False
    assert history.status_code == 200
    assert [event["event_type"] for event in history.json()["events"]] == [
        "credential_issued",
        "credential_revoked",
    ]
    assert ledger.authenticate(issued.json()["credential"]) is None
    assert [event["event_type"] for event in ledger.list_events(credential_id)] == [
        "credential_issued",
        "credential_revoked",
    ]


def test_owner_credential_api_rejects_unknown_agent_and_client_authority(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        unknown_agent = client.post(
            "/v1/owner/agent-credentials",
            json={"agent_id": "unregistered"},
            headers=owner_headers(),
        )
        client_actor = client.post(
            "/v1/owner/agent-credentials",
            json={"agent_id": "research", "actor": "client-selected-owner"},
            headers=owner_headers(),
        )

    assert unknown_agent.status_code == 422
    assert client_actor.status_code == 422


def test_owner_cannot_issue_credential_to_a_registered_but_disabled_agent(
    monkeypatch, tmp_path
):
    setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/agent-credentials",
            json={"agent_id": "strategy"},
            headers=owner_headers(),
        )

    assert response.status_code == 409
    assert "enable the agent" in response.json()["detail"].lower()

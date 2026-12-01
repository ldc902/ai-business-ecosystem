from __future__ import annotations

from dataclasses import replace

from fastapi.testclient import TestClient

from ai_company import api
from ai_company.agent_registry import AgentRegistry


OWNER_KEY = "agent-registry-owner-secret-" + "x" * 32


def setup_owner(monkeypatch, tmp_path):
    settings = replace(
        api.settings,
        app_env="development",
        demo_mode=True,
        embedded_worker_enabled=False,
        owner_admin_api_key=OWNER_KEY,
        owner_approver_id="local-test-owner",
    )
    registry = AgentRegistry(str(tmp_path / "agent-registry.sqlite3"))
    monkeypatch.setattr(api, "settings", settings)
    monkeypatch.setattr(api, "agent_registry", registry)
    return registry


def headers():
    return {"Authorization": f"Bearer {OWNER_KEY}"}


def profile_payload(**overrides):
    values = {
        "display_name": "Research Specialist",
        "role": "research",
        "provider": "groq",
        "model": "llama-3.3-70b-versatile",
        "adapter_version": "openai-compatible-chat-v1",
        "modalities": ["text"],
        "capabilities": ["evidence_research", "source_synthesis"],
        "declared_scopes": ["research:read"],
        "reason": "Configure the first research agent profile.",
    }
    values.update(overrides)
    return values


def test_agent_registry_routes_are_owner_only(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)

    with TestClient(api.app) as client:
        listing = client.get("/v1/owner/agents")
        detail = client.get("/v1/owner/agents/research")
        events = client.get("/v1/owner/agents/research/events")

    assert listing.status_code == 401
    assert detail.status_code == 401
    assert events.status_code == 401


def test_owner_can_list_registered_agents_without_enabling_dispatch(monkeypatch, tmp_path):
    registry = setup_owner(monkeypatch, tmp_path)

    with TestClient(api.app) as client:
        response = client.get("/v1/owner/agents", headers=headers())
        detail = client.get("/v1/owner/agents/research", headers=headers())

    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 9
    assert payload["provider_dispatch_enabled"] is False
    research = next(item for item in payload["agents"] if item["agent_id"] == "research")
    assert research["status"] == "registered"
    assert research["runtime_routing_enabled"] is False
    assert detail.status_code == 200
    assert detail.json() == registry.get_agent("research")


def test_owner_can_configure_agent_and_inspect_audit_without_granting_permission(
    monkeypatch, tmp_path
):
    registry = setup_owner(monkeypatch, tmp_path)

    with TestClient(api.app) as client:
        configured = client.put(
            "/v1/owner/agents/research",
            json=profile_payload(),
            headers=headers(),
        )
        events = client.get(
            "/v1/owner/agents/research/events",
            headers=headers(),
        )

    assert configured.status_code == 200
    profile = configured.json()
    assert profile["provider"] == "groq"
    assert profile["model"] == "llama-3.3-70b-versatile"
    assert profile["declared_scopes"] == ["research:read"]
    assert profile["runtime_routing_enabled"] is False
    assert profile["effective_permissions_managed_elsewhere"] is True
    assert events.status_code == 200
    assert events.json()["count"] == 2
    assert events.json()["events"][-1]["event_type"] == "agent_configured"
    assert registry.get_agent("research") == profile


def test_owner_can_pause_and_enable_registry_entry_but_api_still_reports_no_dispatch(
    monkeypatch, tmp_path
):
    setup_owner(monkeypatch, tmp_path)

    with TestClient(api.app) as client:
        not_ready = client.post(
            "/v1/owner/agents/research/transition",
            json={"new_status": "enabled", "reason": "Try enabling before configuration."},
            headers=headers(),
        )
        configured = client.put(
            "/v1/owner/agents/research",
            json=profile_payload(),
            headers=headers(),
        )
        enabled = client.post(
            "/v1/owner/agents/research/transition",
            json={"new_status": "enabled", "reason": "Enable the configured roster identity."},
            headers=headers(),
        )
        paused = client.post(
            "/v1/owner/agents/research/transition",
            json={"new_status": "paused", "reason": "Pause pending provider integration."},
            headers=headers(),
        )

    assert not_ready.status_code == 422
    assert configured.status_code == 200
    assert enabled.status_code == 200
    assert enabled.json()["status"] == "enabled"
    assert enabled.json()["runtime_routing_enabled"] is False
    assert enabled.json()["provider_dispatch_enabled"] is False
    assert paused.status_code == 200
    assert paused.json()["status"] == "paused"
    assert paused.json()["provider_dispatch_enabled"] is False


def test_agent_registry_api_rejects_provider_metadata_mismatch_and_unknown_agent(
    monkeypatch, tmp_path
):
    setup_owner(monkeypatch, tmp_path)

    with TestClient(api.app) as client:
        mismatch = client.put(
            "/v1/owner/agents/research",
            json=profile_payload(adapter_version=None),
            headers=headers(),
        )
        unknown = client.get("/v1/owner/agents/unknown_agent", headers=headers())

    assert mismatch.status_code == 422
    assert unknown.status_code == 422


def test_agent_registry_api_rejects_secrets_and_unrecognized_profile_fields(
    monkeypatch, tmp_path
):
    setup_owner(monkeypatch, tmp_path)
    payload = profile_payload(api_key="must-never-be-accepted")

    with TestClient(api.app) as client:
        response = client.put(
            "/v1/owner/agents/research",
            json=payload,
            headers=headers(),
        )

    assert response.status_code == 422
    assert "must-never-be-accepted" not in response.text

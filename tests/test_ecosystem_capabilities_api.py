from __future__ import annotations

from dataclasses import replace

from fastapi.testclient import TestClient

from ai_company import api
from ai_company.agent_credentials import AgentCredentialLedger
from ai_company.agent_registry import AgentRegistry
from ai_company.portfolio_registry import PortfolioRegistry


OWNER_KEY = "ecosystem-capabilities-owner-secret-" + "x" * 32


class FakeSpendAdmin:
    def list_rate_cards(self, *, limit):
        return []

    def list_limits(self):
        return []

    def list_unresolved(self, *, limit):
        return []

    def usage_summary(self):
        return {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}


class FakeDataSharingAdmin:
    def list_grants(self, *, limit):
        return []


def setup_owner(monkeypatch, tmp_path, *, local_inference_enabled=False):
    settings = replace(
        api.settings,
        app_env="development",
        host="127.0.0.1",
        demo_mode=True,
        embedded_worker_enabled=False,
        owner_admin_api_key=OWNER_KEY,
        owner_approver_id="local-test-owner",
        local_inference_enabled=local_inference_enabled,
        proposal_sandbox_enabled=True,
        proposal_sandbox_security_attested=True,
    )
    database = str(tmp_path / "capabilities.sqlite3")
    agent_registry = AgentRegistry(database)
    credentials = AgentCredentialLedger(database)
    portfolio = PortfolioRegistry(database)
    issued = credentials.issue_credential(
        agent_id="research",
        actor="local-human-owner",
    )

    monkeypatch.setattr(api, "settings", settings)
    monkeypatch.setattr(api, "agent_registry", agent_registry)
    monkeypatch.setattr(api, "agent_credential_ledger", credentials)
    monkeypatch.setattr(api, "portfolio_registry", portfolio)
    monkeypatch.setattr(api, "provider_spend_admin", FakeSpendAdmin())
    monkeypatch.setattr(api, "provider_data_sharing_admin", FakeDataSharingAdmin())

    provider_snapshot = {
        "provider_adapters": [
            {
                "provider": "openai",
                "adapter": "openai-responses",
                "adapter_supported": True,
                "credential_configured": True,
                "model_configured": True,
                "model": "gpt-6-luna",
                "route_configured": True,
                "runtime_state": "demo_mode_no_network",
            }
        ],
        "business_council_routes": [
            {"role": "research", "provider": "openai", "route_configured": True},
        ],
        "development_role_routes": [],
        "live_mode_gate": {"locked": True, "blockers": ["demo_mode_enabled"]},
    }
    probe = {"calls": 0}

    def fake_readiness(*args, **kwargs):
        probe["calls"] += 1
        return provider_snapshot

    monkeypatch.setattr(api, "build_provider_readiness_snapshot", fake_readiness)
    return issued["credential"], probe


def headers():
    return {"Authorization": f"Bearer {OWNER_KEY}"}


def test_capability_snapshot_is_owner_only_and_no_store(monkeypatch, tmp_path):
    _, probe = setup_owner(monkeypatch, tmp_path)

    with TestClient(api.app) as client:
        denied = client.get("/v1/owner/capabilities")
        allowed = client.get("/v1/owner/capabilities", headers=headers())

    assert denied.status_code == 401
    assert allowed.status_code == 200
    assert allowed.headers["cache-control"] == "no-store, private"
    assert allowed.headers["vary"] == "Authorization"
    assert probe["calls"] == 1


def test_capability_snapshot_does_not_confuse_configuration_with_live_operation(
    monkeypatch, tmp_path
):
    credential, probe = setup_owner(monkeypatch, tmp_path)

    with TestClient(api.app) as client:
        response = client.get("/v1/owner/capabilities", headers=headers())

    assert response.status_code == 200
    payload = response.json()
    assert payload["operating_tier"] == "local_demo"
    assert payload["network_probe_performed"] is False
    assert payload["provider_calls_performed"] is False
    assert payload["provider_federation"]["configured_business_route_count"] == 1
    assert payload["provider_federation"]["cloud_provider_calls_enabled"] is False
    assert payload["provider_federation"]["live_cross_provider_task_verified"] is False
    assert payload["agent_ecosystem"]["registered_agent_count"] == 9
    assert payload["agent_ecosystem"]["active_credential_count"] == 1
    assert payload["agent_ecosystem"]["registry_based_task_routing_enabled"] is False
    assert payload["runtime"]["worker"]["state"] == "disabled"
    assert payload["product_factory"]["ecosystem_product_handoff_accepted"] is False
    assert payload["acceptance"]["full_founding_vision_complete"] is False
    assert credential not in response.text
    assert "api_key" not in response.text
    assert probe["calls"] == 1


def test_capability_snapshot_keeps_local_inference_and_sandbox_gates_distinct(
    monkeypatch, tmp_path
):
    setup_owner(monkeypatch, tmp_path, local_inference_enabled=True)

    with TestClient(api.app) as client:
        response = client.get("/v1/owner/capabilities", headers=headers())

    assert response.status_code == 200
    payload = response.json()
    assert payload["local_inference"]["enabled_by_configuration"] is True
    assert payload["local_inference"]["connected_to_business_gateway"] is False
    assert payload["local_inference"]["connected_to_development_orchestrator"] is False
    assert payload["development_factory"]["proposal_sandbox_feature_flag"] is True
    assert payload["development_factory"]["proposal_sandbox_security_attested_flag"] is True
    assert payload["development_factory"]["model_generated_code_execution_enabled"] is False
    assert payload["development_factory"]["target_host_acceptance_verified"] is False

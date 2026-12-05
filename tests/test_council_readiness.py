from dataclasses import replace
import json

from ai_company.agent_registry import AgentRegistry
from ai_company.config import ProviderConfig, get_settings
from ai_company.council_readiness import build_council_runtime_readiness


def _profiles(tmp_path):
    registry = AgentRegistry(str(tmp_path / "agents.sqlite3"))
    return registry, registry.list_agents()


def _live_settings():
    base = get_settings()
    providers = {
        name: ProviderConfig(
            name=name,
            base_url=provider.base_url,
            api_key=f"{name}-secret-must-not-be-returned-" + "x" * 32,
            model=f"{name}-model",
        )
        for name, provider in base.providers.items()
    }
    return replace(
        base,
        demo_mode=False,
        providers=providers,
        role_provider={
            "research": "deepseek",
            "strategy": "deepseek",
            "critic": "groq",
            "executive": "openai",
        },
        openai_agent_dispatch_enabled=True,
        deepseek_agent_dispatch_enabled=True,
        groq_agent_dispatch_enabled=True,
    )


def test_demo_council_readiness_identifies_existing_simulation_without_claiming_operation(tmp_path):
    registry, profiles = _profiles(tmp_path)
    settings = replace(get_settings(), demo_mode=True)

    report = build_council_runtime_readiness(settings, profiles)

    assert report["existing_deliberation_protocol"].startswith("five_role_")
    assert report["status"] == "demo_simulation_only"
    assert report["production_ready"] is False
    assert report["live_provider_execution_ready"] is False
    assert report["integration"]["business_orchestrator_gateway"] == "demo_only_legacy_gateway"
    assert report["integration"]["source_bound_provider_executor"] == (
        "available_for_individual_agent_runs"
    )
    assert report["integration"]["council_role_run_binding"] == "not_integrated"
    assert "demo_mode_prevents_live_provider_execution" in report["blockers"]
    assert report["agent_registry"]["profile_count"] == len(profiles)
    assert report["agent_registry"]["enabled_profile_count"] == 0
    assert report["provider_network_calls_made"] is False


def test_live_council_readiness_stays_blocked_even_when_provider_routes_are_configured(tmp_path):
    registry, profiles = _profiles(tmp_path)
    settings = _live_settings()

    report = build_council_runtime_readiness(settings, profiles)

    assert report["mode"] == "live_requested"
    assert report["status"] == "blocked_integration"
    assert report["production_ready"] is False
    assert report["live_provider_execution_ready"] is False
    assert report["distinct_model_configured_provider_count"] == 3
    assert all(
        report["role_routes"][role]["model_configured"]
        for role in ("research", "strategy", "critic", "executive")
    )
    assert all(
        report["role_routes"][role]["dispatch_switch_enabled"]
        for role in ("research", "strategy", "critic", "executive")
    )
    assert "live_mode_fail_closed_until_council_integration_is_complete" in report["blockers"]
    assert report["provider_network_calls_made"] is False


def test_council_readiness_never_echoes_provider_credentials(tmp_path):
    registry, profiles = _profiles(tmp_path)
    settings = _live_settings()

    report = build_council_runtime_readiness(settings, profiles)
    serialized = json.dumps(report)

    for provider in settings.providers.values():
        assert provider.api_key not in serialized
    assert "secret-must-not-be-returned" not in serialized
    assert report["credentials_or_secrets_read"] is False
    assert report["budget_reservations_created"] is False
    assert report["external_actions_performed"] is False

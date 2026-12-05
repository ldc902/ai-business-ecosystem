from __future__ import annotations

from typing import Any

from .config import Settings


_REQUIRED_ROLES = ("research", "strategy", "critic", "executive")
_OPTIONAL_ROLES = ("research_secondary",)
_PROVIDER_SWITCHES = {
    "openai": "openai_agent_dispatch_enabled",
    "deepseek": "deepseek_agent_dispatch_enabled",
    "groq": "groq_agent_dispatch_enabled",
}


def build_council_runtime_readiness(
    settings: Settings,
    agent_profiles: list[dict[str, Any]],
) -> dict[str, Any]:
    """Describe the council's real execution wiring without contacting providers.

    The five-role deliberation protocol already exists, but the queued council handler
    still uses the demo-only legacy gateway. The separate source-bound reserved provider
    executor is available to individual agent runs; it is not yet connected to each
    council role or to a multi-agent approval decision. This report deliberately remains
    blocked until those integrations are implemented and tested.
    """
    if not isinstance(agent_profiles, list):
        raise TypeError("agent_profiles must be a list.")

    role_routes: dict[str, dict[str, Any]] = {}
    configured_provider_ids: set[str] = set()
    for role in _REQUIRED_ROLES:
        provider_id = settings.role_provider.get(role, "")
        provider = settings.providers.get(provider_id)
        model_configured = bool(
            provider is not None
            and isinstance(provider.model, str)
            and provider.model.strip()
        )
        if model_configured and provider_id:
            configured_provider_ids.add(provider_id)
        switch_name = _PROVIDER_SWITCHES.get(provider_id)
        role_routes[role] = {
            "provider": provider_id or None,
            "model_configured": model_configured,
            "dispatch_switch_enabled": bool(
                switch_name and getattr(settings, switch_name, False)
            ),
        }

    secondary_provider_id = settings.secondary_research_provider
    primary_provider_id = settings.role_provider.get("research", "")
    if not secondary_provider_id:
        secondary_status = "disabled"
        secondary_model_configured = False
    elif secondary_provider_id == primary_provider_id:
        secondary_status = "same_provider_not_independent"
        secondary_model_configured = False
    else:
        secondary_provider = settings.providers.get(secondary_provider_id)
        secondary_model_configured = bool(
            secondary_provider is not None
            and isinstance(secondary_provider.model, str)
            and secondary_provider.model.strip()
        )
        secondary_status = (
            "model_configured" if secondary_model_configured else "model_missing"
        )
        if secondary_model_configured:
            configured_provider_ids.add(secondary_provider_id)

    secondary_switch_name = _PROVIDER_SWITCHES.get(secondary_provider_id)
    role_routes["research_secondary"] = {
        "provider": secondary_provider_id or None,
        "model_configured": secondary_model_configured,
        "dispatch_switch_enabled": bool(
            secondary_switch_name
            and getattr(settings, secondary_switch_name, False)
        ),
        "status": secondary_status,
        "optional": True,
    }

    enabled_profiles = [
        profile for profile in agent_profiles
        if isinstance(profile, dict) and profile.get("status") == "enabled"
    ]
    configured_enabled_profiles = [
        profile for profile in enabled_profiles
        if all(profile.get(field) for field in ("provider", "model", "adapter_version"))
    ]
    runtime_routable_profiles = [
        profile for profile in enabled_profiles
        if profile.get("runtime_routing_enabled") is True
    ]

    blockers = [
        "business_orchestrator_uses_demo_only_legacy_gateway",
        "queued_council_handler_is_not_bound_to_source_bound_role_runs",
        "per_role_council_dispatch_is_not_bound_to_one_shot_reservations",
        "independent_multi_agent_council_approval_gate_is_not_integrated",
    ]
    if settings.demo_mode:
        blockers.append("demo_mode_prevents_live_provider_execution")
    else:
        blockers.append("live_mode_fail_closed_until_council_integration_is_complete")

    return {
        "mode": "demo" if settings.demo_mode else "live_requested",
        "status": "demo_simulation_only" if settings.demo_mode else "blocked_integration",
        "existing_deliberation_protocol": (
            "five_role_independent_research_strategy_critic_executive"
        ),
        "production_ready": False,
        "live_provider_execution_ready": False,
        "required_roles": list(_REQUIRED_ROLES),
        "optional_roles": list(_OPTIONAL_ROLES),
        "role_routes": role_routes,
        "distinct_model_configured_provider_count": len(configured_provider_ids),
        "agent_registry": {
            "profile_count": len(agent_profiles),
            "enabled_profile_count": len(enabled_profiles),
            "configured_enabled_profile_count": len(configured_enabled_profiles),
            "runtime_routable_profile_count": len(runtime_routable_profiles),
        },
        "integration": {
            "business_orchestrator_gateway": "demo_only_legacy_gateway",
            "queued_council_handler": "legacy_council_handler",
            "source_bound_provider_executor": "available_for_individual_agent_runs",
            "council_role_run_binding": "not_integrated",
            "council_one_shot_reservation_binding": "not_integrated",
            "independent_council_approval_gate": "not_integrated",
        },
        "blockers": blockers,
        "provider_network_calls_made": False,
        "credentials_or_secrets_read": False,
        "budget_reservations_created": False,
        "external_actions_performed": False,
        "note": (
            "This is a read-only diagnostic, not an authorization or execution endpoint. "
            "Configured models, enabled dispatch switches, or agent profiles do not prove "
            "provider connectivity, owner approval, available budget, or operational readiness."
        ),
    }

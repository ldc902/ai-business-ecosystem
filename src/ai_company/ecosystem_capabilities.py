from __future__ import annotations

from collections import Counter
from typing import Any


def _status_counts(items: list[dict[str, Any]], field: str) -> dict[str, int]:
    counts = Counter(
        str(item.get(field) or "unknown")
        for item in items
        if isinstance(item, dict)
    )
    return {str(key): counts[key] for key in sorted(counts)}


def build_ecosystem_capability_snapshot(
    settings: Any,
    *,
    provider_readiness: dict[str, Any],
    worker: dict[str, Any],
    agent_profiles: list[dict[str, Any]],
    active_agent_credential_count: int,
    products: list[dict[str, Any]],
    work_items: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compose a read-only, evidence-bounded view of the current ecosystem.

    This function performs no network probes and no writes. Configuration presence,
    owner registry state and prior bounded test evidence are reported separately from
    live provider connectivity, autonomous execution and production operation.
    """
    if not isinstance(provider_readiness, dict):
        raise ValueError("provider_readiness must be an object.")
    for name, value in (
        ("agent_profiles", agent_profiles),
        ("products", products),
        ("work_items", work_items),
    ):
        if not isinstance(value, list) or any(not isinstance(item, dict) for item in value):
            raise ValueError(f"{name} must be a list of objects.")
    if isinstance(active_agent_credential_count, bool) or not isinstance(
        active_agent_credential_count, int
    ) or active_agent_credential_count < 0:
        raise ValueError("active_agent_credential_count must be a non-negative integer.")
    if not isinstance(worker, dict):
        raise ValueError("worker must be an object.")

    raw_providers = provider_readiness.get("provider_adapters", [])
    if not isinstance(raw_providers, list):
        raw_providers = []
    providers = [
        {
            "provider": item.get("provider"),
            "adapter": item.get("adapter"),
            "adapter_supported": bool(item.get("adapter_supported")),
            "credential_configured": bool(item.get("credential_configured")),
            "model_configured": bool(item.get("model_configured")),
            "model": item.get("model"),
            "route_configured": bool(item.get("route_configured")),
            "runtime_state": item.get("runtime_state", "unknown"),
            "network_probe_performed": False,
        }
        for item in raw_providers
        if isinstance(item, dict)
    ]

    business_routes = provider_readiness.get("business_council_routes", [])
    if not isinstance(business_routes, list):
        business_routes = []
    configured_business_routes = [
        item for item in business_routes
        if isinstance(item, dict) and item.get("route_configured") is True
    ]
    distinct_business_providers = sorted(
        {
            item.get("provider")
            for item in configured_business_routes
            if isinstance(item.get("provider"), str)
        }
    )

    development_routes = provider_readiness.get("development_role_routes", [])
    if not isinstance(development_routes, list):
        development_routes = []
    configured_development_routes = [
        item for item in development_routes
        if isinstance(item, dict) and item.get("route_configured") is True
    ]

    live_gate = provider_readiness.get("live_mode_gate", {})
    if not isinstance(live_gate, dict):
        live_gate = {}

    agent_ids = sorted(
        item["agent_id"]
        for item in agent_profiles
        if isinstance(item.get("agent_id"), str)
    )
    product_states = _status_counts(products, "lifecycle_status")
    work_item_states = _status_counts(work_items, "status")
    agent_states = _status_counts(agent_profiles, "status")

    worker_state = worker.get("state", "unknown")
    worker_running = worker.get("running") is True

    proposal_enabled = bool(getattr(settings, "proposal_sandbox_enabled", False))
    proposal_attested = bool(getattr(settings, "proposal_sandbox_security_attested", False))
    local_inference_enabled = bool(getattr(settings, "local_inference_enabled", False))

    return {
        "schema_version": 1,
        "operating_tier": (
            "local_demo" if bool(getattr(settings, "demo_mode", True))
            else "live_preflight_blocked"
        ),
        "snapshot_scope": "local_configuration_and_persistent_registry_only",
        "snapshot_performed_at_runtime": True,
        "network_probe_performed": False,
        "provider_calls_performed": False,
        "runtime": {
            "api_process": "serving",
            "worker": {
                "state": worker_state,
                "running": worker_running,
                "configured_enabled": bool(getattr(settings, "embedded_worker_enabled", False)),
            },
            "database": "configured_persistent_store",
            "restart_recovery_verified": False,
            "backup_restore_verified": False,
        },
        "agent_ecosystem": {
            "registered_agent_count": len(agent_profiles),
            "agent_ids": agent_ids,
            "states": agent_states,
            "active_credential_count": active_agent_credential_count,
            "authenticated_message_transport": "loopback_only",
            "model_agent_process_health_verified": False,
            "registry_based_task_routing_enabled": False,
            "effective_permissions_managed_by_separate_controls": True,
            "multi_agent_model_collaboration_verified": False,
        },
        "provider_federation": {
            "providers": providers,
            "configured_business_route_count": len(configured_business_routes),
            "configured_development_route_count": len(configured_development_routes),
            "distinct_configured_business_provider_count": len(distinct_business_providers),
            "distinct_configured_business_providers": distinct_business_providers,
            "cloud_provider_calls_enabled": False,
            "live_cross_provider_task_verified": False,
            "provider_usage_and_cost_gate_locked": bool(live_gate.get("locked", True)),
            "provider_readiness_blockers": live_gate.get("blockers", []),
            "network_probe_performed": False,
        },
        "development_factory": {
            "orchestrator_source_available": True,
            "owner_prompt_preview_available": True,
            "provider_backed_run_api_available": False,
            "proposal_artifacts_reviewable": True,
            "proposal_sandbox_feature_flag": proposal_enabled,
            "proposal_sandbox_security_attested_flag": proposal_attested,
            "model_generated_code_execution_enabled": False,
            "target_host_acceptance_verified": False,
            "host_shell_fallback_allowed": False,
        },
        "local_inference": {
            "provider": "ollama_local",
            "model": getattr(settings, "local_inference_model", "qwen3:1.7b"),
            "enabled_by_configuration": local_inference_enabled,
            "loopback_only": True,
            "connected_to_business_gateway": False,
            "connected_to_development_orchestrator": False,
            "connected_to_worker": False,
            "cloud_fallback_enabled": False,
        },
        "product_factory": {
            "registered_product_count": len(products),
            "product_states": product_states,
            "registered_work_item_count": len(work_items),
            "work_item_states": work_item_states,
            "ecosystem_product_handoff_accepted": False,
        },
        "multimodal_and_tools": {
            "deterministic_creative_planning_available": True,
            "general_generative_media_provider_connected": False,
            "governed_tool_registry_available": False,
            "image_audio_video_generation_dispatch_enabled": False,
        },
        "business_and_finance": {
            "market_research_records_available": True,
            "customer_outreach_enabled": False,
            "public_listing_or_publishing_enabled": False,
            "advertising_enabled": False,
            "contracts_or_purchases_enabled": False,
            "financial_transactions_enabled": False,
            "verified_owner_revenue": False,
            "self_funding_or_reinvestment_enabled": False,
        },
        "autonomy_and_safety": {
            "owner_command_intake_available": True,
            "durable_agent_registry_available": True,
            "owner_approval_required_for_external_or_irreversible_actions": True,
            "provider_spend_default_deny": bool(live_gate.get("locked", True)),
            "emergency_operational_controls_available": True,
            "self_granted_privileges_allowed": False,
        },
        "acceptance": {
            "minimum_operational_gate_passed": False,
            "provider_connected_pilot_passed": False,
            "product_handoff_gate_passed": False,
            "business_monetization_gate_passed": False,
            "full_founding_vision_complete": False,
        },
        "interpretation": (
            "This snapshot reports local settings and ledger metadata only. Configured "
            "credentials, agent profiles, message records or preview routes do not prove "
            "provider connectivity, live multi-agent collaboration, production operation, "
            "product handoff, monetization or completion of the founding vision."
        ),
    }

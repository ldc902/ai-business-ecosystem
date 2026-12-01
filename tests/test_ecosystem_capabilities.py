from __future__ import annotations

from dataclasses import replace

import pytest

from ai_company.config import get_settings
from ai_company.ecosystem_capabilities import build_ecosystem_capability_snapshot


def base_inputs():
    settings = replace(
        get_settings(),
        demo_mode=True,
        embedded_worker_enabled=False,
        local_inference_enabled=False,
        proposal_sandbox_enabled=False,
        proposal_sandbox_security_attested=False,
    )
    provider_readiness = {
        "provider_adapters": [
            {
                "provider": "openai",
                "adapter": "openai-responses",
                "adapter_supported": True,
                "credential_configured": True,
                "model_configured": True,
                "model": "test-model",
                "route_configured": True,
                "runtime_state": "demo_mode_no_network",
            },
            {
                "provider": "groq",
                "adapter": "openai-compatible-chat-completions",
                "adapter_supported": True,
                "credential_configured": False,
                "model_configured": False,
                "model": None,
                "route_configured": False,
                "runtime_state": "demo_mode_no_network",
            },
        ],
        "business_council_routes": [
            {"role": "research", "provider": "openai", "route_configured": True},
            {"role": "strategy", "provider": "groq", "route_configured": False},
        ],
        "development_role_routes": [
            {"role": "architect", "provider": "openai", "route_configured": True},
        ],
        "live_mode_gate": {
            "locked": True,
            "blockers": ["demo_mode_enabled", "exact_rate_card_required"],
        },
        "provider_calls_enabled": False,
        "network_probe_performed": False,
    }
    agents = [
        {
            "agent_id": "research",
            "role": "research",
            "provider": "openai",
            "model": "test-model",
            "adapter_version": "test-adapter-v1",
            "status": "registered",
        },
        {
            "agent_id": "critic",
            "role": "critic",
            "provider": None,
            "model": None,
            "adapter_version": None,
            "status": "registered",
        },
    ]
    products = [{"product_id": "csv_schema_guard", "lifecycle_status": "development"}]
    work_items = [
        {"work_item_id": "work-1", "status": "backlog"},
        {"work_item_id": "work-2", "status": "blocked"},
    ]
    worker = {"state": "disabled", "running": False}
    return settings, provider_readiness, agents, products, work_items, worker


def test_snapshot_separates_configuration_from_verified_capabilities():
    settings, providers, agents, products, work_items, worker = base_inputs()

    snapshot = build_ecosystem_capability_snapshot(
        settings,
        provider_readiness=providers,
        worker=worker,
        agent_profiles=agents,
        active_agent_credential_count=1,
        products=products,
        work_items=work_items,
    )

    assert snapshot["operating_tier"] == "local_demo"
    assert snapshot["provider_federation"]["configured_business_route_count"] == 1
    assert snapshot["provider_federation"]["distinct_configured_business_provider_count"] == 1
    assert snapshot["provider_federation"]["cloud_provider_calls_enabled"] is False
    assert snapshot["provider_federation"]["live_cross_provider_task_verified"] is False
    assert snapshot["agent_ecosystem"]["registered_agent_count"] == 2
    assert snapshot["agent_ecosystem"]["model_agent_process_health_verified"] is False
    assert snapshot["agent_ecosystem"]["multi_agent_model_collaboration_verified"] is False
    assert snapshot["development_factory"]["provider_backed_run_api_available"] is False
    assert snapshot["development_factory"]["model_generated_code_execution_enabled"] is False
    assert snapshot["product_factory"]["registered_product_count"] == 1
    assert snapshot["product_factory"]["registered_work_item_count"] == 2
    assert snapshot["product_factory"]["ecosystem_product_handoff_accepted"] is False
    assert snapshot["acceptance"]["full_founding_vision_complete"] is False


def test_two_configured_vendor_routes_do_not_claim_live_cross_provider_collaboration():
    settings, providers, agents, products, work_items, worker = base_inputs()
    providers["business_council_routes"][1]["route_configured"] = True
    providers["business_council_routes"][1]["provider"] = "groq"
    groq = next(item for item in providers["provider_adapters"] if item["provider"] == "groq")
    groq["credential_configured"] = True
    groq["model_configured"] = True
    groq["model"] = "llama-test-model"
    groq["route_configured"] = True

    snapshot = build_ecosystem_capability_snapshot(
        settings,
        provider_readiness=providers,
        worker=worker,
        agent_profiles=agents,
        active_agent_credential_count=2,
        products=products,
        work_items=work_items,
    )

    federation = snapshot["provider_federation"]
    assert federation["distinct_configured_business_provider_count"] == 2
    assert federation["cloud_provider_calls_enabled"] is False
    assert federation["live_cross_provider_task_verified"] is False
    assert snapshot["acceptance"]["provider_connected_pilot_passed"] is False


def test_enabling_local_and_proposal_flags_does_not_claim_target_host_acceptance():
    settings, providers, agents, products, work_items, worker = base_inputs()
    settings = replace(
        settings,
        local_inference_enabled=True,
        proposal_sandbox_enabled=True,
        proposal_sandbox_security_attested=True,
    )

    snapshot = build_ecosystem_capability_snapshot(
        settings,
        provider_readiness=providers,
        worker=worker,
        agent_profiles=agents,
        active_agent_credential_count=0,
        products=products,
        work_items=work_items,
    )

    assert snapshot["local_inference"]["enabled_by_configuration"] is True
    assert snapshot["local_inference"]["connected_to_business_gateway"] is False
    assert snapshot["local_inference"]["connected_to_development_orchestrator"] is False
    assert snapshot["development_factory"]["proposal_sandbox_feature_flag"] is True
    assert snapshot["development_factory"]["proposal_sandbox_security_attested_flag"] is True
    assert snapshot["development_factory"]["model_generated_code_execution_enabled"] is False
    assert snapshot["development_factory"]["target_host_acceptance_verified"] is False
    assert snapshot["development_factory"]["host_shell_fallback_allowed"] is False


def test_snapshot_keeps_publishing_advertising_finance_and_reinvestment_disabled():
    settings, providers, agents, products, work_items, worker = base_inputs()

    snapshot = build_ecosystem_capability_snapshot(
        settings,
        provider_readiness=providers,
        worker=worker,
        agent_profiles=agents,
        active_agent_credential_count=0,
        products=products,
        work_items=work_items,
    )

    business = snapshot["business_and_finance"]
    assert business["customer_outreach_enabled"] is False
    assert business["public_listing_or_publishing_enabled"] is False
    assert business["advertising_enabled"] is False
    assert business["contracts_or_purchases_enabled"] is False
    assert business["financial_transactions_enabled"] is False
    assert business["verified_owner_revenue"] is False
    assert business["self_funding_or_reinvestment_enabled"] is False


def test_invalid_snapshot_inputs_fail_closed():
    settings, providers, agents, products, work_items, worker = base_inputs()

    for change in (
        {"active_agent_credential_count": -1},
        {"active_agent_credential_count": True},
    ):
        with pytest.raises(ValueError):
            build_ecosystem_capability_snapshot(
                settings,
                provider_readiness=providers,
                worker=worker,
                agent_profiles=agents,
                active_agent_credential_count=change["active_agent_credential_count"],
                products=products,
                work_items=work_items,
            )

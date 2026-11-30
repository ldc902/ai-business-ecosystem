from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


SUPPORTED_ADAPTERS = {
    "openai": "openai-compatible-chat-completions",
    "deepseek": "openai-compatible-chat-completions",
    "groq": "openai-compatible-chat-completions",
}
NOT_REGISTERED_PROVIDERS = ("anthropic", "google_gemini")
REQUIRED_COUNCIL_ROLES = ("research", "strategy", "critic", "executive")
DEVELOPMENT_ROLES = ("architect", "implementer", "test_engineer", "reviewer")
LIVE_MODE_LOCK_REASON = "business_council_live_mode_locked_pending_validation"


def _configured(provider_config: Any) -> bool:
    return bool(provider_config is not None and getattr(provider_config, "configured", False))


def _current_rate_card(card: dict[str, Any], now: datetime) -> bool:
    if card.get("revoked_at") is not None:
        return False
    try:
        valid_from = datetime.fromisoformat(str(card["valid_from"]).replace("Z", "+00:00"))
        expires_at = datetime.fromisoformat(str(card["expires_at"]).replace("Z", "+00:00"))
    except (KeyError, TypeError, ValueError):
        return False
    if (
        valid_from.tzinfo is None
        or valid_from.utcoffset() is None
        or expires_at.tzinfo is None
        or expires_at.utcoffset() is None
    ):
        return False
    if not valid_from <= now < expires_at:
        return False
    if card.get("provider") == "deepseek" and any(
        card.get(field) is None
        for field in (
            "off_peak_input_micro_usd_per_million",
            "off_peak_cached_input_micro_usd_per_million",
            "off_peak_output_micro_usd_per_million",
        )
    ):
        return False
    return True


def build_provider_readiness_snapshot(
    settings: Any,
    *,
    rate_cards: list[dict[str, Any]],
    spend_limits: list[dict[str, Any]],
    unresolved_reservations: list[dict[str, Any]],
    usage_summary: dict[str, int],
    data_share_grants: list[dict[str, Any]],
    now: datetime | None = None,
) -> dict[str, Any]:
    """Build a read-only configuration/gate inventory; never probes provider networks."""
    instant = now or datetime.now(timezone.utc)
    if instant.tzinfo is None or instant.utcoffset() is None:
        raise ValueError("now must be timezone-aware.")
    instant = instant.astimezone(timezone.utc)

    providers = settings.providers
    provider_rows: list[dict[str, Any]] = []
    for name, config in sorted(providers.items()):
        has_credential = bool(config.api_key.strip())
        has_model = bool(config.model.strip())
        configured = _configured(config)
        provider_rows.append(
            {
                "provider": name,
                "adapter": SUPPORTED_ADAPTERS.get(name),
                "adapter_supported": name in SUPPORTED_ADAPTERS,
                "base_url": config.base_url,
                "credential_configured": has_credential,
                "model_configured": has_model,
                "model": config.model if has_model else None,
                "route_configured": configured,
                "runtime_state": (
                    "demo_mode_no_network"
                    if settings.demo_mode
                    else "registered_but_live_mode_locked"
                ),
                "network_probe_performed": False,
            }
        )

    def route_status(role: str, provider_name: str | None) -> dict[str, Any]:
        config = providers.get(provider_name or "")
        return {
            "role": role,
            "provider": provider_name or None,
            "model": config.model if config is not None and config.model.strip() else None,
            "route_configured": _configured(config),
            "adapter_supported": bool(provider_name in SUPPORTED_ADAPTERS),
        }

    business_routes = [
        route_status(role, settings.role_provider.get(role))
        for role in REQUIRED_COUNCIL_ROLES
    ]
    development_routes = [
        route_status(role, settings.development_role_provider.get(role))
        for role in DEVELOPMENT_ROLES
    ]
    configured_business_routes = [
        route for route in business_routes if route["route_configured"]
    ]
    distinct_configured_providers = sorted(
        {route["provider"] for route in configured_business_routes}
    )
    required_routes_complete = len(configured_business_routes) == len(REQUIRED_COUNCIL_ROLES)

    secondary_name = settings.secondary_research_provider or ""
    secondary = route_status("research_secondary", secondary_name)
    primary_research_provider = settings.role_provider.get("research", "")
    secondary["independent_from_primary"] = bool(
        secondary_name and secondary_name != primary_research_provider
    )
    secondary["live_independent_analysis_verified"] = False
    if not secondary_name:
        secondary["status"] = "disabled"
    elif secondary_name == primary_research_provider:
        secondary["status"] = "not_independent_same_provider"
    elif not secondary["route_configured"]:
        secondary["status"] = "provider_not_configured"
    elif settings.demo_mode:
        secondary["status"] = "demo_only"
    else:
        secondary["status"] = "configured_but_live_mode_locked"

    configured_model_routes = sorted(
        {
            (route["provider"], route["model"])
            for route in business_routes
            if route["route_configured"] and route["provider"] and route["model"]
        }
    )
    current_cards = [
        card for card in rate_cards if _current_rate_card(card, instant)
    ]
    rate_card_coverage = []
    for provider_name, model_name in configured_model_routes:
        matching = [
            card
            for card in current_cards
            if card.get("provider") == provider_name and card.get("model") == model_name
        ]
        rate_card_coverage.append(
            {
                "provider": provider_name,
                "model": model_name,
                "current_card_count": len(matching),
                "covered": len(matching) == 1,
                "status": (
                    "exactly_one_current_card"
                    if len(matching) == 1
                    else "missing_card" if not matching else "duplicate_current_cards"
                ),
            }
        )

    configured_limit_scopes = {
        (item.get("scope_type"), item.get("scope_key"), item.get("period"))
        for item in spend_limits
    }
    required_static_scopes = {
        ("global", "global", "per_call"),
        ("global", "global", "daily"),
        ("global", "global", "monthly"),
        ("project", settings.provider_spend_project_id, "per_call"),
        ("project", settings.provider_spend_project_id, "daily"),
        ("project", settings.provider_spend_project_id, "monthly"),
    }
    for provider_name, model_name in configured_model_routes:
        required_static_scopes.update(
            {
                ("provider", provider_name, "daily"),
                ("provider", provider_name, "monthly"),
                ("model", f"{provider_name}|{model_name}", "daily"),
                ("model", f"{provider_name}|{model_name}", "monthly"),
            }
        )
    missing_spend_scopes = sorted(
        f"{scope_type}:{scope_key}:{period}"
        for scope_type, scope_key, period in required_static_scopes
        if (scope_type, scope_key, period) not in configured_limit_scopes
    )

    active_data_grants = [
        grant for grant in data_share_grants if grant.get("status") == "active"
    ]
    app_key = settings.app_api_key.strip()
    app_key_strong = len(app_key) >= 32 and not any(
        ord(char) < 32 or ord(char) == 127 for char in app_key
    )
    billing_attested = bool(settings.live_provider_billing_limits_confirmed)
    data_sharing_attested = bool(settings.live_data_sharing_review_confirmed)
    positive_spend_cap = (
        isinstance(settings.max_review_spend_micro_usd, int)
        and not isinstance(settings.max_review_spend_micro_usd, bool)
        and settings.max_review_spend_micro_usd > 0
    )
    no_unresolved_reservations = not unresolved_reservations

    blockers: list[str] = []
    if settings.demo_mode:
        blockers.append("demo_mode_enabled")
    if not app_key_strong:
        blockers.append("strong_application_api_key_required")
    if not required_routes_complete:
        blockers.append("one_or_more_required_business_role_routes_not_configured")
    if len(distinct_configured_providers) < 2:
        blockers.append("at_least_two_distinct_business_role_providers_required")
    if not billing_attested:
        blockers.append("provider_billing_limits_owner_confirmation_required")
    if not data_sharing_attested:
        blockers.append("data_sharing_and_retention_owner_review_required")
    if not positive_spend_cap:
        blockers.append("positive_review_spend_cap_required")
    if not configured_model_routes:
        blockers.append("no_configured_business_provider_model_routes")
    if any(not item["covered"] for item in rate_card_coverage):
        blockers.append("exact_current_provider_model_rate_cards_required")
    if missing_spend_scopes:
        blockers.append("required_global_project_provider_and_model_spend_limits_missing")
    if not no_unresolved_reservations:
        blockers.append("unresolved_provider_spend_reservations_must_be_reconciled")
    blockers.extend(
        [
            "a_task_specific_per_task_spend_limit_is_required_before_each_task_dispatch",
            "an_exact_task_provider_model_prompt_hash_data_sharing_grant_is_required",
            LIVE_MODE_LOCK_REASON,
        ]
    )

    return {
        "mode": "demo" if settings.demo_mode else "live_preflight_blocked",
        "provider_calls_enabled": False,
        "network_probe_performed": False,
        "provider_adapters": provider_rows,
        "not_registered_provider_families": list(NOT_REGISTERED_PROVIDERS),
        "business_council_routes": business_routes,
        "development_role_routes": development_routes,
        "secondary_research": secondary,
        "live_mode_gate": {
            "locked": True,
            "lock_reason": LIVE_MODE_LOCK_REASON,
            "application_api_key_strong": app_key_strong,
            "required_business_role_routes_configured": required_routes_complete,
            "distinct_configured_business_provider_count": len(distinct_configured_providers),
            "distinct_configured_business_providers": distinct_configured_providers,
            "provider_billing_limits_owner_attested": billing_attested,
            "data_sharing_review_owner_attested": data_sharing_attested,
            "positive_review_spend_cap_configured": positive_spend_cap,
            "current_rate_card_coverage": rate_card_coverage,
            "missing_static_spend_limit_scopes": missing_spend_scopes,
            "dynamic_task_per_task_limit_required": True,
            "unresolved_reservation_count": len(unresolved_reservations),
            "exact_payload_data_sharing_grant_count": len(data_share_grants),
            "active_exact_payload_data_sharing_grant_count": len(active_data_grants),
            "exact_payload_grant_required_per_provider_call": True,
            "usage_summary": usage_summary,
            "blockers": sorted(set(blockers)),
        },
        "interpretation": (
            "Configured means a credential and exact model ID are present; it does not prove "
            "that a provider accepted a request. This snapshot performs no network probe. "
            "Demo mode is a no-network/no-billing switch, and business-council live mode remains "
            "hard-locked pending end-to-end validation and owner-side approvals."
        ),
    }

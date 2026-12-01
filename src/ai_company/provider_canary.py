from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit

from .llm.spend_ledger import _cost_micro_usd, _prompt_token_ceiling


CANARY_PROVIDER = "openai"
CANARY_TASK_ID = "openai_connectivity_canary"
CANARY_SYSTEM_PROMPT = (
    "You are performing a bounded provider connectivity check. "
    "Do not use tools, browse, or request private information. "
    "Return only the exact acknowledgement requested by the user."
)
CANARY_USER_PROMPT = "Reply with exactly: OPENAI_CANARY_OK"
CANARY_MAX_OUTPUT_TOKENS = 32
OPENAI_OFFICIAL_BASE_URL = "https://api.openai.com/v1"


def _now(value: datetime | None) -> datetime:
    instant = value or datetime.now(timezone.utc)
    if instant.tzinfo is None or instant.utcoffset() is None:
        raise ValueError("now must be timezone-aware.")
    return instant.astimezone(timezone.utc)


def _parse_instant(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed.astimezone(timezone.utc)


def _payload_fingerprint() -> tuple[str, int]:
    encoded = json.dumps(
        {
            "system_prompt": CANARY_SYSTEM_PROMPT,
            "user_prompt": CANARY_USER_PROMPT,
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest(), len(encoded)


def _official_openai_pricing_source(value: Any) -> bool:
    if not isinstance(value, str) or len(value) > 2048:
        return False
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError:
        return False
    host = (parsed.hostname or "").lower().rstrip(".")
    return (
        parsed.scheme == "https"
        and (host == "openai.com" or host.endswith(".openai.com"))
        and port in (None, 443)
        and parsed.username is None
        and parsed.password is None
        and not parsed.query
        and not parsed.fragment
        and parsed.path.startswith("/")
    )


def _current_rate_card(card: dict[str, Any], instant: datetime, model: str) -> bool:
    valid_from = _parse_instant(card.get("valid_from"))
    expires_at = _parse_instant(card.get("expires_at"))
    return (
        card.get("provider") == CANARY_PROVIDER
        and card.get("model") == model
        and card.get("revoked_at") is None
        and _official_openai_pricing_source(card.get("pricing_source_url"))
        and bool(str(card.get("pricing_review_reference") or "").strip())
        and valid_from is not None
        and valid_from <= instant
        and expires_at is not None
        and expires_at > instant
    )


def _active_exact_grant(
    grant: dict[str, Any],
    *,
    instant: datetime,
    payload_hash: str,
    payload_bytes: int,
    model: str,
) -> bool:
    expiry = _parse_instant(grant.get("expires_at"))
    use_count = grant.get("use_count")
    max_uses = grant.get("max_uses")
    max_bytes = grant.get("max_payload_bytes")
    return (
        grant.get("task_id") == CANARY_TASK_ID
        and grant.get("provider") == CANARY_PROVIDER
        and grant.get("model") == model
        and grant.get("payload_sha256") == payload_hash
        and grant.get("status") == "active"
        and expiry is not None
        and expiry > instant
        and isinstance(use_count, int)
        and not isinstance(use_count, bool)
        and isinstance(max_uses, int)
        and not isinstance(max_uses, bool)
        and use_count < max_uses
        and isinstance(max_bytes, int)
        and not isinstance(max_bytes, bool)
        and max_bytes >= payload_bytes
    )


def build_openai_canary_preview(
    settings: Any,
    *,
    rate_cards: list[dict[str, Any]],
    spend_limits: list[dict[str, Any]],
    unresolved_reservations: list[dict[str, Any]],
    data_share_grants: list[dict[str, Any]],
    now: datetime | None = None,
) -> dict[str, Any]:
    """Build owner-facing, no-network preflight for the fixed OpenAI canary.

    This helper deliberately has no provider client, network transport, spend
    reservation, or data-sharing mutation capability. Execution is a separate
    owner-only service and is never invoked by this read-only preview.
    """
    instant = _now(now)
    payload_hash, payload_bytes = _payload_fingerprint()
    blockers: list[str] = []

    provider = settings.providers.get(CANARY_PROVIDER)
    model = provider.model.strip() if provider is not None else ""
    credential_configured = bool(provider and provider.api_key.strip())
    route_configured = bool(provider and model)
    official_endpoint = bool(
        provider is not None and provider.base_url == OPENAI_OFFICIAL_BASE_URL
    )

    if provider is None:
        blockers.append("openai_provider_adapter_not_configured")
    elif not credential_configured:
        blockers.append("openai_api_credential_not_configured")
    if not route_configured:
        blockers.append("openai_model_not_configured")
    if provider is not None and not official_endpoint:
        blockers.append("openai_official_endpoint_mismatch")

    current_cards = [
        card for card in rate_cards if _current_rate_card(card, instant, model)
    ] if model else []
    estimated_max_reservation_micro_usd: int | None = None
    reservation_input_token_ceiling: int | None = None
    if len(current_cards) == 1:
        card = current_cards[0]
        rate_fields = (
            card.get("input_micro_usd_per_million"),
            card.get("cached_input_micro_usd_per_million"),
            card.get("cache_write_micro_usd_per_million"),
            card.get("cache_write_30m_micro_usd_per_million"),
            card.get("cache_write_12h_micro_usd_per_million"),
            card.get("output_micro_usd_per_million"),
        )
        if all(
            isinstance(value, int) and not isinstance(value, bool) and value >= 0
            for value in rate_fields
        ) and rate_fields[0] > 0 and rate_fields[5] > 0:
            reservation_input_token_ceiling = _prompt_token_ceiling(
                CANARY_SYSTEM_PROMPT, CANARY_USER_PROMPT
            )
            reservation_input_rate = max(
                rate_fields[0], rate_fields[2], rate_fields[3], rate_fields[4]
            )
            estimated_max_reservation_micro_usd = _cost_micro_usd(
                (
                    (reservation_input_token_ceiling, reservation_input_rate),
                    (CANARY_MAX_OUTPUT_TOKENS, rate_fields[5]),
                )
            )
        else:
            blockers.append("exact_openai_rate_card_cost_fields_invalid")
    if len(current_cards) == 0:
        blockers.append("exact_current_openai_model_rate_card_missing")
    elif len(current_cards) > 1:
        blockers.append("multiple_current_openai_model_rate_cards")

    project_id = getattr(settings, "provider_spend_project_id", "")
    required_scopes: list[tuple[str, str, str]] = [
        ("global", "global", "per_call"),
        ("global", "global", "daily"),
        ("global", "global", "monthly"),
        ("project", project_id, "per_call"),
        ("project", project_id, "daily"),
        ("project", project_id, "monthly"),
        ("provider", CANARY_PROVIDER, "daily"),
        ("provider", CANARY_PROVIDER, "monthly"),
        ("task", CANARY_TASK_ID, "per_task"),
    ]
    if model:
        required_scopes.extend(
            [
                ("model", f"{CANARY_PROVIDER}|{model}", "daily"),
                ("model", f"{CANARY_PROVIDER}|{model}", "monthly"),
            ]
        )
    configured_limits = {
        (item.get("scope_type"), item.get("scope_key"), item.get("period")): item
        for item in spend_limits
    }
    missing_limits: list[str] = []
    invalid_limits: list[str] = []
    for scope_type, scope_key, period in required_scopes:
        key = (scope_type, scope_key, period)
        item = configured_limits.get(key)
        label = f"{scope_type}:{scope_key}:{period}"
        if item is None:
            missing_limits.append(label)
            continue
        amount = item.get("limit_micro_usd")
        if (
            isinstance(amount, bool)
            or not isinstance(amount, int)
            or amount <= 0
        ):
            invalid_limits.append(label)
    if missing_limits:
        blockers.append("required_openai_canary_spend_limits_missing")
    if invalid_limits:
        blockers.append("required_openai_canary_spend_limits_invalid")

    if unresolved_reservations:
        blockers.append("unresolved_provider_spend_reservations_require_reconciliation")

    active_matching_grants = [
        grant
        for grant in data_share_grants
        if _active_exact_grant(
            grant,
            instant=instant,
            payload_hash=payload_hash,
            payload_bytes=payload_bytes,
            model=model,
        )
    ] if model else []
    if len(active_matching_grants) == 0:
        blockers.append("exact_openai_canary_data_sharing_grant_missing_or_unusable")
    elif len(active_matching_grants) > 1:
        blockers.append("multiple_active_exact_openai_canary_data_sharing_grants")

    if not bool(getattr(settings, "live_provider_billing_limits_confirmed", False)):
        blockers.append("provider_billing_limits_owner_attestation_missing")
    if not bool(getattr(settings, "live_data_sharing_review_confirmed", False)):
        blockers.append("data_sharing_and_retention_review_attestation_missing")
    if not bool(getattr(settings, "provider_connectivity_canary_enabled", False)):
        blockers.append("openai_canary_feature_flag_disabled")

    # Execution is implemented as a separate owner-only path. A configured feature
    # flag and complete local gates can make it available, but this read-only preview
    # never invokes it; the POST route still requires an exact owner authorization phrase.

    return {
        "provider": CANARY_PROVIDER,
        "model": model or None,
        "official_endpoint": OPENAI_OFFICIAL_BASE_URL,
        "official_endpoint_matches": official_endpoint,
        "credential_configured": credential_configured,
        "credential_value_disclosed": False,
        "demo_mode": bool(settings.demo_mode),
        "provider_connectivity_canary_enabled": bool(
            getattr(settings, "provider_connectivity_canary_enabled", False)
        ),
        "provider_calls_enabled": False,
        "network_probe_performed": False,
        "execution_implemented": True,
        "execution_available": not blockers,
        "task_id": CANARY_TASK_ID,
        "system_prompt": CANARY_SYSTEM_PROMPT,
        "user_prompt": CANARY_USER_PROMPT,
        "max_output_tokens": CANARY_MAX_OUTPUT_TOKENS,
        "payload_sha256": payload_hash,
        "payload_bytes": payload_bytes,
        "rate_card": {
            "current_exact_card_count": len(current_cards),
            "covered": len(current_cards) == 1,
            "rate_card_id": (
                current_cards[0].get("rate_card_id") if len(current_cards) == 1 else None
            ),
            "pricing_review_reference": (
                current_cards[0].get("pricing_review_reference")
                if len(current_cards) == 1 else None
            ),
            "currency": "USD",
            "estimated_max_reservation_micro_usd": (
                estimated_max_reservation_micro_usd
            ),
            "input_token_ceiling": reservation_input_token_ceiling,
            "output_token_ceiling": CANARY_MAX_OUTPUT_TOKENS,
        },
        "spend_limits": {
            "required_scope_count": len(required_scopes),
            "configured_scope_count": len(required_scopes) - len(missing_limits),
            "missing_scopes": missing_limits,
            "invalid_scopes": invalid_limits,
            "capacity_rechecked_transactionally_before_reservation": True,
        },
        "unresolved_reservation_count": len(unresolved_reservations),
        "data_sharing": {
            "matching_active_grant_count": len(active_matching_grants),
            "grant_id": (
                active_matching_grants[0].get("grant_id")
                if len(active_matching_grants) == 1 else None
            ),
            "max_uses_remaining": (
                active_matching_grants[0]["max_uses"]
                - active_matching_grants[0]["use_count"]
                if len(active_matching_grants) == 1 else 0
            ),
        },
        "owner_attestations": {
            "provider_billing_limits_confirmed": bool(
                getattr(settings, "live_provider_billing_limits_confirmed", False)
            ),
            "data_sharing_and_retention_review_confirmed": bool(
                getattr(settings, "live_data_sharing_review_confirmed", False)
            ),
        },
        "ready_for_owner_review": not any(
            blocker not in {
                "openai_canary_feature_flag_disabled",
            }
            for blocker in blockers
        ),
        "blockers": sorted(set(blockers)),
        "note": (
            "No provider request, spend reservation, or data-sharing mutation was made. "
            "This preview is not authorization to spend. A separate owner-only execution "
            "route requires an exact one-call authorization phrase; the global business-council "
            "live-mode lock remains unchanged."
        ),
    }

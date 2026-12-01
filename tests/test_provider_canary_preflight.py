from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from fastapi.testclient import TestClient

from ai_company import api
from ai_company.config import ProviderConfig, get_settings
from ai_company.provider_canary import (
    CANARY_MAX_OUTPUT_TOKENS,
    CANARY_SYSTEM_PROMPT,
    CANARY_TASK_ID,
    CANARY_USER_PROMPT,
    OPENAI_OFFICIAL_BASE_URL,
    build_openai_canary_preview,
)
from ai_company.llm.data_sharing import payload_fingerprint


NOW = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
MODEL = "gpt-canary-test-model"
PRIVATE_KEY = "openai-private-test-key-must-never-be-returned"


def settings(*, canary_enabled=True, credential=True, base_url=OPENAI_OFFICIAL_BASE_URL):
    return replace(
        api.settings,
        app_env="development",
        app_api_key="ordinary-api-key-for-test-only",
        owner_admin_api_key="owner-admin-preview-test-key-" + "x" * 32,
        owner_approver_id="canary-test-owner",
        demo_mode=True,
        embedded_worker_enabled=False,
        providers={
            "openai": ProviderConfig(
                name="openai",
                base_url=base_url,
                api_key=PRIVATE_KEY if credential else "",
                model=MODEL,
            )
        },
        provider_spend_project_id="canary-project",
        provider_connectivity_canary_enabled=canary_enabled,
        live_provider_billing_limits_confirmed=True,
        live_data_sharing_review_confirmed=True,
    )


def rate_card(model=MODEL, *, revoked_at=None, valid_from=None, expires_at=None):
    valid_from_value = (
        valid_from
        if isinstance(valid_from, str)
        else (valid_from or NOW - timedelta(days=1)).isoformat()
    )
    return {
        "rate_card_id": "test-rate-card-id",
        "provider": "openai",
        "model": model,
        "revoked_at": revoked_at,
        "pricing_source_url": "https://platform.openai.com/docs/pricing",
        "pricing_review_reference": "owner-price-review-2026-001",
        "input_micro_usd_per_million": 1_000_000,
        "cached_input_micro_usd_per_million": 0,
        "cache_write_micro_usd_per_million": 2_000_000,
        "cache_write_30m_micro_usd_per_million": 3_000_000,
        "cache_write_12h_micro_usd_per_million": 4_000_000,
        "output_micro_usd_per_million": 5_000_000,
        "valid_from": valid_from_value,
        "expires_at": (expires_at or NOW + timedelta(days=1)).isoformat(),
    }


def spend_limits(*, omit=None):
    scopes = [
        ("global", "global", "per_call"),
        ("global", "global", "daily"),
        ("global", "global", "monthly"),
        ("project", "canary-project", "per_call"),
        ("project", "canary-project", "daily"),
        ("project", "canary-project", "monthly"),
        ("provider", "openai", "daily"),
        ("provider", "openai", "monthly"),
        ("model", f"openai|{MODEL}", "daily"),
        ("model", f"openai|{MODEL}", "monthly"),
        ("task", CANARY_TASK_ID, "per_task"),
    ]
    return [
        {
            "scope_type": scope_type,
            "scope_key": scope_key,
            "period": period,
            "limit_micro_usd": 2_000_000,
        }
        for scope_type, scope_key, period in scopes
        if (scope_type, scope_key, period) != omit
    ]


def data_grant(
    *, payload_hash=None, expiry=None, status="active", use_count=0, max_uses=1, max_bytes=None
):
    exact_hash, payload_bytes = payload_fingerprint(CANARY_SYSTEM_PROMPT, CANARY_USER_PROMPT)
    payload_hash = payload_hash or exact_hash
    return {
        "grant_id": "canary-data-grant-id",
        "task_id": CANARY_TASK_ID,
        "provider": "openai",
        "model": MODEL,
        "payload_sha256": payload_hash,
        "max_payload_bytes": max_bytes if max_bytes is not None else payload_bytes,
        "expires_at": (expiry or NOW + timedelta(hours=1)).isoformat(),
        "max_uses": max_uses,
        "use_count": use_count,
        "status": status,
    }


def build(settings_value=None, *, cards=None, limits=None, unresolved=None, grants=None):
    return build_openai_canary_preview(
        settings_value or settings(),
        rate_cards=[rate_card()] if cards is None else cards,
        spend_limits=spend_limits() if limits is None else limits,
        unresolved_reservations=[] if unresolved is None else unresolved,
        data_share_grants=[data_grant()] if grants is None else grants,
        now=NOW,
    )


def test_preflight_returns_exact_fixed_prompt_hash_and_reports_separate_execution_gate():
    snapshot = build()

    expected_hash, expected_bytes = payload_fingerprint(
        CANARY_SYSTEM_PROMPT, CANARY_USER_PROMPT
    )
    assert snapshot["provider"] == "openai"
    assert snapshot["model"] == MODEL
    assert snapshot["official_endpoint_matches"] is True
    assert snapshot["credential_configured"] is True
    assert snapshot["credential_value_disclosed"] is False
    assert snapshot["task_id"] == CANARY_TASK_ID
    assert snapshot["system_prompt"] == CANARY_SYSTEM_PROMPT
    assert snapshot["user_prompt"] == CANARY_USER_PROMPT
    assert snapshot["max_output_tokens"] == CANARY_MAX_OUTPUT_TOKENS == 32
    assert snapshot["payload_sha256"] == expected_hash
    assert snapshot["payload_bytes"] == expected_bytes
    expected_input_ceiling = (
        len(CANARY_SYSTEM_PROMPT.encode("utf-8"))
        + len(CANARY_USER_PROMPT.encode("utf-8"))
        + 256
    )
    expected_max_reservation = (
        expected_input_ceiling * 4_000_000
        + CANARY_MAX_OUTPUT_TOKENS * 5_000_000
        + 999_999
    ) // 1_000_000
    assert snapshot["rate_card"]["input_token_ceiling"] == expected_input_ceiling
    assert snapshot["rate_card"]["estimated_max_reservation_micro_usd"] == expected_max_reservation
    assert snapshot["ready_for_owner_review"] is True
    assert snapshot["provider_calls_enabled"] is False
    assert snapshot["network_probe_performed"] is False
    assert snapshot["execution_implemented"] is True
    assert snapshot["execution_available"] is True
    assert "openai_canary_execution_not_implemented" not in snapshot["blockers"]


def test_provider_canary_flag_defaults_off_and_can_be_explicitly_enabled(monkeypatch):
    monkeypatch.delenv("PROVIDER_CONNECTIVITY_CANARY_ENABLED", raising=False)
    assert get_settings().provider_connectivity_canary_enabled is False

    monkeypatch.setenv("PROVIDER_CONNECTIVITY_CANARY_ENABLED", "true")
    assert get_settings().provider_connectivity_canary_enabled is True


def test_preflight_reports_all_required_spend_scopes_and_exact_active_grant():
    snapshot = build()

    assert snapshot["spend_limits"]["required_scope_count"] == 11
    assert snapshot["spend_limits"]["configured_scope_count"] == 11
    assert snapshot["spend_limits"]["missing_scopes"] == []
    assert snapshot["spend_limits"]["invalid_scopes"] == []
    assert snapshot["data_sharing"]["matching_active_grant_count"] == 1
    assert snapshot["data_sharing"]["grant_id"] == "canary-data-grant-id"
    assert snapshot["data_sharing"]["max_uses_remaining"] == 1


def test_feature_flag_defaults_off_and_is_a_reported_blocker():
    snapshot = build(settings(canary_enabled=False))

    assert snapshot["provider_connectivity_canary_enabled"] is False
    assert "openai_canary_feature_flag_disabled" in snapshot["blockers"]
    assert snapshot["provider_calls_enabled"] is False
    assert snapshot["execution_available"] is False


def test_missing_credentials_wrong_endpoint_and_malformed_rate_card_fail_closed():
    missing_credential = build(settings_value=settings(credential=False))
    wrong_endpoint = build(
        settings_value=settings(base_url="https://attacker.example/v1")
    )
    malformed_card = rate_card(valid_from="not-a-time")

    assert "openai_api_credential_not_configured" in missing_credential["blockers"]
    assert missing_credential["credential_configured"] is False
    assert "openai_official_endpoint_mismatch" in wrong_endpoint["blockers"]
    assert wrong_endpoint["official_endpoint_matches"] is False
    invalid_rate = build(cards=[malformed_card])
    assert "exact_current_openai_model_rate_card_missing" in invalid_rate["blockers"]


def test_missing_invalid_or_unresolved_spend_controls_are_reported():
    missing_scope = spend_limits(omit=("task", CANARY_TASK_ID, "per_task"))
    invalid_scope = spend_limits()
    invalid_scope[0]["limit_micro_usd"] = 0

    missing = build(limits=missing_scope)
    invalid = build(limits=invalid_scope)
    unresolved = build(unresolved=[{"reservation_id": "pending-reservation"}])

    assert "required_openai_canary_spend_limits_missing" in missing["blockers"]
    assert missing["spend_limits"]["missing_scopes"] == [
        f"task:{CANARY_TASK_ID}:per_task"
    ]
    assert "required_openai_canary_spend_limits_invalid" in invalid["blockers"]
    assert invalid["spend_limits"]["invalid_scopes"] == ["global:global:per_call"]
    assert "unresolved_provider_spend_reservations_require_reconciliation" in unresolved["blockers"]


def test_exact_data_grant_must_match_scope_expiry_status_uses_and_payload_size():
    changed_hash = data_grant(payload_hash="0" * 64)
    expired = data_grant(expiry=NOW - timedelta(seconds=1))
    revoked = data_grant(status="revoked")
    exhausted = data_grant(use_count=1, max_uses=1)
    too_small = data_grant(max_bytes=1)

    for bad_grant in (changed_hash, expired, revoked, exhausted, too_small):
        snapshot = build(grants=[bad_grant])
        assert "exact_openai_canary_data_sharing_grant_missing_or_unusable" in snapshot["blockers"]
        assert snapshot["data_sharing"]["matching_active_grant_count"] == 0


def test_duplicate_rate_cards_or_exact_grants_are_not_accepted():
    duplicate_card = build(cards=[rate_card(), rate_card()])
    duplicate_grant = build(grants=[data_grant(), data_grant()])

    assert "multiple_current_openai_model_rate_cards" in duplicate_card["blockers"]
    assert duplicate_card["rate_card"]["covered"] is False
    assert "multiple_active_exact_openai_canary_data_sharing_grants" in duplicate_grant["blockers"]
    assert duplicate_grant["data_sharing"]["matching_active_grant_count"] == 2


def test_endpoint_is_owner_only_no_store_and_never_calls_provider(monkeypatch):
    test_settings = settings(canary_enabled=False)
    monkeypatch.setattr(api, "settings", test_settings)
    monkeypatch.setattr(
        api,
        "provider_spend_admin",
        SimpleNamespace(
            list_rate_cards=lambda limit=1000: [rate_card()],
            list_limits=lambda: spend_limits(),
            list_unresolved=lambda limit=1000: [],
        ),
    )
    monkeypatch.setattr(
        api,
        "provider_data_sharing_admin",
        SimpleNamespace(list_grants=lambda limit=1000: [data_grant()]),
    )

    async def fail_if_called(*args, **kwargs):
        raise AssertionError("No provider request is permitted during preflight.")

    monkeypatch.setattr(api.gateway, "complete", fail_if_called)
    owner_headers = {"Authorization": f"Bearer {test_settings.owner_admin_api_key}"}
    with TestClient(api.app) as client:
        denied = client.get(
            "/v1/owner/providers/openai-canary/preview",
            headers={"Authorization": "Bearer ordinary-api-key-for-test-only"},
        )
        accepted = client.get(
            "/v1/owner/providers/openai-canary/preview",
            headers=owner_headers,
        )

    assert denied.status_code == 401
    assert accepted.status_code == 200
    body = accepted.json()
    assert body["provider_calls_enabled"] is False
    assert body["network_probe_performed"] is False
    assert body["execution_available"] is False
    assert body["provider_connectivity_canary_enabled"] is False
    assert PRIVATE_KEY not in accepted.text
    assert "api_key" not in body
    assert accepted.headers["cache-control"] == "no-store, private"
    assert accepted.headers["pragma"] == "no-cache"

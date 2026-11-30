from __future__ import annotations

from datetime import datetime, timedelta, timezone
from dataclasses import replace

from fastapi.testclient import TestClient

from ai_company import api
from ai_company.config import ProviderConfig
from ai_company.provider_readiness import build_provider_readiness_snapshot


def sample_settings():
    return replace(
        api.settings,
        app_env="development",
        app_api_key="ordinary-app-key-that-is-not-32-characters",
        owner_admin_api_key="owner-admin-test-secret-" + "x" * 32,
        owner_approver_id="readiness-test-owner",
        demo_mode=True,
        embedded_worker_enabled=False,
        providers={
            "openai": ProviderConfig(
                name="openai",
                base_url="https://api.openai.com/v1",
                api_key="openai-private-test-key",
                model="gpt-test-model",
            ),
            "deepseek": ProviderConfig(
                name="deepseek",
                base_url="https://api.deepseek.com",
                api_key="",
                model="deepseek-test-model",
            ),
            "groq": ProviderConfig(
                name="groq",
                base_url="https://api.groq.com/openai/v1",
                api_key="groq-private-test-key",
                model="groq-test-model",
            ),
        },
        role_provider={
            "research": "deepseek",
            "strategy": "deepseek",
            "critic": "groq",
            "executive": "openai",
        },
        secondary_research_provider="groq",
        development_role_provider={
            "architect": "openai",
            "implementer": "openai",
            "test_engineer": "openai",
            "reviewer": "openai",
        },
        live_provider_billing_limits_confirmed=False,
        live_data_sharing_review_confirmed=False,
        max_review_spend_micro_usd=0,
        provider_spend_project_id="readiness-project",
    )


def test_readiness_snapshot_reports_adapters_routes_and_blockers_without_secrets():
    settings = sample_settings()
    snapshot = build_provider_readiness_snapshot(
        settings,
        rate_cards=[],
        spend_limits=[],
        unresolved_reservations=[],
        usage_summary={
            "outstanding_micro_usd": 0,
            "committed_micro_usd": 0,
            "overage_micro_usd": 0,
            "unresolved_count": 0,
        },
        data_share_grants=[],
    )

    assert snapshot["mode"] == "demo"
    assert snapshot["provider_calls_enabled"] is False
    assert snapshot["network_probe_performed"] is False
    adapters = {item["provider"]: item for item in snapshot["provider_adapters"]}
    assert set(adapters) == {"openai", "deepseek", "groq"}
    assert adapters["openai"]["route_configured"] is True
    assert adapters["deepseek"]["credential_configured"] is False
    assert adapters["deepseek"]["route_configured"] is False
    assert adapters["groq"]["adapter"] == "openai-compatible-chat-completions"
    assert snapshot["not_registered_provider_families"] == ["anthropic", "google_gemini"]
    assert snapshot["secondary_research"]["independent_from_primary"] is True
    assert snapshot["secondary_research"]["live_independent_analysis_verified"] is False
    assert snapshot["live_mode_gate"]["locked"] is True
    assert "demo_mode_enabled" in snapshot["live_mode_gate"]["blockers"]
    assert "business_council_live_mode_locked_pending_validation" in snapshot["live_mode_gate"]["blockers"]
    serialized = repr(snapshot)
    assert "openai-private-test-key" not in serialized
    assert "groq-private-test-key" not in serialized


def test_readiness_snapshot_checks_exact_rate_cards_and_required_static_spend_scopes():
    settings = sample_settings()
    settings = replace(
        settings,
        providers={
            name: ProviderConfig(
                name=name,
                base_url=config.base_url,
                api_key="configured-test-key",
                model=config.model,
            )
            for name, config in settings.providers.items()
        },
    )
    now = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
    routes = {
        ("deepseek", "deepseek-test-model"),
        ("groq", "groq-test-model"),
        ("openai", "gpt-test-model"),
    }
    cards = []
    for provider, model in routes:
        card = {
            "provider": provider,
            "model": model,
            "revoked_at": None,
            "valid_from": (now - timedelta(days=1)).isoformat(),
            "expires_at": (now + timedelta(days=1)).isoformat(),
        }
        if provider == "deepseek":
            card.update({
                "off_peak_input_micro_usd_per_million": 1,
                "off_peak_cached_input_micro_usd_per_million": 1,
                "off_peak_output_micro_usd_per_million": 1,
            })
        cards.append(card)
    scopes = [
        ("global", "global", "per_call"),
        ("global", "global", "daily"),
        ("global", "global", "monthly"),
        ("project", "readiness-project", "per_call"),
        ("project", "readiness-project", "daily"),
        ("project", "readiness-project", "monthly"),
    ]
    for provider, model in routes:
        scopes.extend([
            ("provider", provider, "daily"),
            ("provider", provider, "monthly"),
            ("model", f"{provider}|{model}", "daily"),
            ("model", f"{provider}|{model}", "monthly"),
        ])
    snapshot = build_provider_readiness_snapshot(
        settings,
        rate_cards=cards,
        spend_limits=[
            {"scope_type": scope, "scope_key": key, "period": period}
            for scope, key, period in scopes
        ],
        unresolved_reservations=[],
        usage_summary={"outstanding_micro_usd": 0, "committed_micro_usd": 0, "overage_micro_usd": 0, "unresolved_count": 0},
        data_share_grants=[],
        now=now,
    )

    gate = snapshot["live_mode_gate"]
    assert gate["required_business_role_routes_configured"] is True
    assert gate["distinct_configured_business_provider_count"] == 3
    assert all(item["covered"] for item in gate["current_rate_card_coverage"])
    assert gate["missing_static_spend_limit_scopes"] == []
    assert gate["dynamic_task_per_task_limit_required"] is True
    assert "business_council_live_mode_locked_pending_validation" in gate["blockers"]


def test_provider_readiness_endpoint_is_owner_only_and_never_returns_credentials(monkeypatch):
    from types import SimpleNamespace

    settings = sample_settings()
    monkeypatch.setattr(api, "settings", settings)
    monkeypatch.setattr(
        api,
        "provider_spend_admin",
        SimpleNamespace(
            list_rate_cards=lambda limit=100: [],
            list_limits=lambda: [],
            list_unresolved=lambda limit=100: [],
            usage_summary=lambda: {
                "outstanding_micro_usd": 0,
                "committed_micro_usd": 0,
                "overage_micro_usd": 0,
                "unresolved_count": 0,
            },
        ),
    )
    monkeypatch.setattr(
        api,
        "provider_data_sharing_admin",
        SimpleNamespace(list_grants=lambda limit=100: []),
    )
    headers = {"Authorization": f"Bearer {settings.owner_admin_api_key}"}
    async def fail_if_called(*args, **kwargs):
        raise AssertionError("Readiness inspection must never call a provider.")

    monkeypatch.setattr(api.gateway, "complete", fail_if_called)
    with TestClient(api.app) as client:
        denied = client.get(
            "/v1/owner/providers/readiness",
            headers={"Authorization": "Bearer ordinary-app-key"},
        )
        accepted = client.get("/v1/owner/providers/readiness", headers=headers)

    assert denied.status_code == 401
    assert accepted.status_code == 200
    assert accepted.json()["provider_calls_enabled"] is False
    assert accepted.json()["network_probe_performed"] is False
    assert "openai-private-test-key" not in accepted.text
    assert "groq-private-test-key" not in accepted.text

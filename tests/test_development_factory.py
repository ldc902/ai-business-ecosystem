from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from ai_company.config import get_settings
from ai_company.development.contracts import DevelopmentTask
from ai_company.development.factory import build_openai_development_orchestrator
from ai_company.llm.data_sharing import ProviderDataSharingLedger, payload_fingerprint
from ai_company.llm.spend_ledger import ProviderSpendAdmin, ProviderSpendLedger

NOW = datetime.now(timezone.utc)


def settings_with(
    *,
    demo_mode=True,
    app_api_key="",
    owner_admin_api_key="",
    owner_approver_id="",
    billing_attested=False,
    data_attested=False,
):
    current = get_settings()
    providers = dict(current.providers)
    providers["openai"] = replace(
        providers["openai"],
        api_key="test-only-key-" + "p" * 40,
        model="test-only-model",
    )
    return replace(
        current,
        demo_mode=demo_mode,
        app_api_key=app_api_key,
        owner_admin_api_key=owner_admin_api_key,
        owner_approver_id=owner_approver_id,
        live_provider_billing_limits_confirmed=billing_attested,
        live_data_sharing_review_confirmed=data_attested,
        providers=providers,
        max_output_tokens_per_agent=512,
    )


def task():
    return DevelopmentTask(
        task_id="architecture",
        role="architect",
        objective="Review the high-level module boundaries.",
        acceptance_criteria=("Identify dependencies and failure cases.",),
    )


def ledgers(tmp_path):
    spend = ProviderSpendLedger(str(tmp_path / "spend.sqlite3"))
    sharing = ProviderDataSharingLedger(str(tmp_path / "sharing.sqlite3"))
    return spend, sharing


def test_demo_mode_keeps_factory_spend_gate_deny_all_even_with_provider_credentials(tmp_path):
    spend, sharing = ledgers(tmp_path)
    orchestrator = build_openai_development_orchestrator(
        settings_with(demo_mode=True),
        spend,
        sharing,
    )

    result = asyncio.run(orchestrator.run("factory-demo-001", (task(),)))

    assert result.status == "failed"
    assert result.tasks[0].error_code == "paid_usage_not_authorized"
    guarded = orchestrator._providers["architect"]
    assert guarded._provider._client is None


def test_missing_owner_or_billing_attestation_keeps_factory_deny_all(tmp_path):
    spend, sharing = ledgers(tmp_path)
    settings = settings_with(
        demo_mode=False,
        app_api_key="app-secret-" + "a" * 32,
        owner_admin_api_key="owner-secret-" + "b" * 32,
        owner_approver_id="configured-owner",
        billing_attested=True,
        data_attested=False,
    )
    orchestrator = build_openai_development_orchestrator(settings, spend, sharing)

    result = asyncio.run(orchestrator.run("factory-attestation-001", (task(),)))

    assert result.tasks[0].error_code == "paid_usage_not_authorized"
    assert orchestrator._providers["architect"]._provider._client is None


def test_missing_reviewed_rate_card_blocks_before_openai_client_creation(tmp_path):
    spend, sharing = ledgers(tmp_path)
    settings = settings_with(
        demo_mode=False,
        app_api_key="app-secret-" + "a" * 32,
        owner_admin_api_key="owner-secret-" + "b" * 32,
        owner_approver_id="configured-owner",
        billing_attested=True,
        data_attested=True,
    )
    orchestrator = build_openai_development_orchestrator(settings, spend, sharing)

    result = asyncio.run(orchestrator.run("factory-rate-card-001", (task(),)))

    assert result.tasks[0].error_code == "RateCardUnavailable"
    assert orchestrator._providers["architect"]._provider._client is None


def test_missing_any_spend_limit_blocks_before_openai_client_creation(tmp_path):
    spend, sharing = ledgers(tmp_path)
    settings = settings_with(
        demo_mode=False,
        app_api_key="app-secret-" + "a" * 32,
        owner_admin_api_key="owner-secret-" + "b" * 32,
        owner_approver_id="configured-owner",
        billing_attested=True,
        data_attested=True,
    )
    admin = ProviderSpendAdmin(spend)
    admin.add_rate_card(
        provider="openai",
        model="test-only-model",
        version=1,
        input_micro_usd_per_million=1000000,
        cached_input_micro_usd_per_million=100000,
        cache_write_micro_usd_per_million=2500000,
        cache_write_30m_micro_usd_per_million=1250000,
        cache_write_12h_micro_usd_per_million=2500000,
        output_micro_usd_per_million=2000000,
        pricing_source_url="https://openai.com/api/pricing/",
        pricing_review_reference="owner-pricing-review-001",
        pricing_reviewed_by="configured-owner",
        valid_from=NOW - timedelta(minutes=1),
        expires_at=NOW + timedelta(days=7),
        created_by="configured-owner",
        now=NOW,
    )
    orchestrator = build_openai_development_orchestrator(settings, spend, sharing)

    result = asyncio.run(orchestrator.run("factory-budget-001", (task(),)))

    assert result.tasks[0].error_code == "SpendLimitMissing"
    assert orchestrator._providers["architect"]._provider._client is None


def test_missing_exact_data_share_grant_cancels_spend_hold_before_openai_client_creation(tmp_path):
    spend, sharing = ledgers(tmp_path)
    settings = settings_with(
        demo_mode=False,
        app_api_key="app-secret-" + "a" * 32,
        owner_admin_api_key="owner-secret-" + "b" * 32,
        owner_approver_id="configured-owner",
        billing_attested=True,
        data_attested=True,
    )
    admin = ProviderSpendAdmin(spend)
    admin.add_rate_card(
        provider="openai",
        model="test-only-model",
        version=1,
        input_micro_usd_per_million=1000000,
        cached_input_micro_usd_per_million=100000,
        cache_write_micro_usd_per_million=2500000,
        cache_write_30m_micro_usd_per_million=1250000,
        cache_write_12h_micro_usd_per_million=2500000,
        output_micro_usd_per_million=2000000,
        pricing_source_url="https://openai.com/api/pricing/",
        pricing_review_reference="owner-pricing-review-002",
        pricing_reviewed_by="configured-owner",
        valid_from=NOW - timedelta(minutes=1),
        expires_at=NOW + timedelta(days=7),
        created_by="configured-owner",
        now=NOW,
    )
    orchestrator = build_openai_development_orchestrator(settings, spend, sharing)
    request = orchestrator._build_request(task(), ())
    digest, _ = payload_fingerprint(request.system_prompt, request.user_prompt)
    logical_id = orchestrator._logical_task_id(digest)
    for scope_type, scope_key, period in (
        ("global", "global", "per_call"),
        ("global", "global", "daily"),
        ("global", "global", "monthly"),
        ("provider", "openai", "daily"),
        ("provider", "openai", "monthly"),
        ("model", "openai|test-only-model", "daily"),
        ("model", "openai|test-only-model", "monthly"),
        ("project", settings.provider_spend_project_id, "per_call"),
        ("project", settings.provider_spend_project_id, "daily"),
        ("project", settings.provider_spend_project_id, "monthly"),
        ("task", logical_id, "per_task"),
    ):
        admin.set_limit(
            scope_type=scope_type,
            scope_key=scope_key,
            period=period,
            limit_micro_usd=1000000,
            configured_by="configured-owner",
            now=NOW,
        )

    result = asyncio.run(orchestrator.run("factory-data-share-001", (task(),)))

    assert result.tasks[0].error_code == "data_sharing_not_authorized"
    assert result.tasks[0].authorization_task_id == logical_id
    assert result.tasks[0].authorization_payload_sha256 == digest
    assert result.tasks[0].guarded_call_attempted is True
    assert admin.usage_summary()["outstanding_micro_usd"] == 0
    assert orchestrator._providers["architect"]._provider._client is None


def test_missing_openai_credential_keeps_factory_default_deny_even_with_owner_attestations(tmp_path):
    spend, sharing = ledgers(tmp_path)
    settings = settings_with(
        demo_mode=False,
        app_api_key="app-secret-" + "a" * 32,
        owner_admin_api_key="owner-secret-" + "b" * 32,
        owner_approver_id="configured-owner",
        billing_attested=True,
        data_attested=True,
    )
    providers = dict(settings.providers)
    providers["openai"] = replace(
        providers["openai"],
        api_key="",
    )
    settings = replace(settings, providers=providers)
    orchestrator = build_openai_development_orchestrator(settings, spend, sharing)

    result = asyncio.run(orchestrator.run("factory-missing-key-001", (task(),)))

    assert result.status == "failed"
    assert result.tasks[0].error_code == "paid_usage_not_authorized"
    assert spend._admin_usage_summary()["unresolved_count"] == 0
    assert orchestrator._providers["architect"]._provider._client is None

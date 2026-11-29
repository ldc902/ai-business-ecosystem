from __future__ import annotations

import asyncio

import pytest
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from ai_company.config import get_settings
from ai_company.development.contracts import DevelopmentTask
from ai_company.development.factory import (
    build_development_orchestrator,
    build_openai_development_orchestrator,
)
from ai_company.providers import OpenAICompatibleChatProvider
from ai_company.llm.openai_responses import OpenAIResponsesProvider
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


def test_development_roles_route_to_explicit_openai_deepseek_and_groq_adapters(tmp_path):
    current = settings_with(demo_mode=True)
    providers = dict(current.providers)
    providers["deepseek"] = replace(
        providers["deepseek"],
        api_key="deepseek-test-key-" + "d" * 40,
        model="deepseek-test-model",
    )
    providers["groq"] = replace(
        providers["groq"],
        api_key="groq-test-key-" + "g" * 40,
        model="groq-test-model",
    )
    routes = {
        "architect": "deepseek",
        "implementer": "openai",
        "test_engineer": "groq",
        "reviewer": "deepseek",
    }
    settings = replace(
        current,
        providers=providers,
        development_role_provider=routes,
    )
    spend, sharing = ledgers(tmp_path)
    orchestrator = build_development_orchestrator(settings, spend, sharing)

    assert orchestrator._providers["architect"] is orchestrator._providers["reviewer"]
    assert orchestrator._providers["architect"].provider_name == "deepseek"
    assert orchestrator._providers["architect"].configured_model == "deepseek-test-model"
    assert isinstance(
        orchestrator._providers["architect"]._provider,
        OpenAICompatibleChatProvider,
    )
    assert orchestrator._providers["implementer"].provider_name == "openai"
    assert isinstance(
        orchestrator._providers["implementer"]._provider,
        OpenAIResponsesProvider,
    )
    assert orchestrator._providers["test_engineer"].provider_name == "groq"
    assert isinstance(
        orchestrator._providers["test_engineer"]._provider,
        OpenAICompatibleChatProvider,
    )

    distinct_guarded_providers = (
        orchestrator._providers["architect"],
        orchestrator._providers["implementer"],
        orchestrator._providers["test_engineer"],
    )
    assert all(
        guarded._spend_gate is distinct_guarded_providers[0]._spend_gate
        for guarded in distinct_guarded_providers
    )
    assert all(
        guarded._data_sharing_gate is distinct_guarded_providers[0]._data_sharing_gate
        for guarded in distinct_guarded_providers
    )

    tasks = {
        "architect": DevelopmentTask(
            task_id="architecture",
            role="architect",
            objective="Review provider-independent module boundaries.",
            acceptance_criteria=("Identify one safe boundary.",),
        ),
        "implementer": DevelopmentTask(
            task_id="implementation",
            role="implementer",
            objective="Propose a small isolated feature.",
            acceptance_criteria=("Return a patch proposal.",),
            allowed_paths=("src/ai_company/features/*.py",),
        ),
        "test_engineer": DevelopmentTask(
            task_id="tests",
            role="test_engineer",
            objective="Propose a regression test.",
            acceptance_criteria=("Return a test-only patch.",),
            allowed_paths=("tests/test_feature.py",),
        ),
        "reviewer": DevelopmentTask(
            task_id="review",
            role="reviewer",
            objective="Review the proposed design.",
            acceptance_criteria=("Identify risks.",),
        ),
    }
    previews = {
        role: orchestrator.preview("multi-provider-preview", task)
        for role, task in tasks.items()
    }

    assert {
        role: (preview.provider, preview.model)
        for role, preview in previews.items()
    } == {
        "architect": ("deepseek", "deepseek-test-model"),
        "implementer": ("openai", "test-only-model"),
        "test_engineer": ("groq", "groq-test-model"),
        "reviewer": ("deepseek", "deepseek-test-model"),
    }
    assert all(preview.privacy_allowed for preview in previews.values())
    assert orchestrator._providers["architect"]._provider._client is None
    assert orchestrator._providers["implementer"]._provider._client is None
    assert orchestrator._providers["test_engineer"]._provider._client is None


def test_missing_one_selected_development_provider_keeps_all_roles_deny_all(tmp_path):
    settings = settings_with(
        demo_mode=False,
        app_api_key="app-secret-" + "a" * 32,
        owner_admin_api_key="owner-secret-" + "b" * 32,
        owner_approver_id="configured-owner",
        billing_attested=True,
        data_attested=True,
    )
    providers = dict(settings.providers)
    providers["deepseek"] = replace(
        providers["deepseek"],
        api_key="",
        model="deepseek-test-model",
    )
    settings = replace(
        settings,
        providers=providers,
        development_role_provider={
            "architect": "deepseek",
            "implementer": "openai",
            "test_engineer": "openai",
            "reviewer": "openai",
        },
    )
    spend, sharing = ledgers(tmp_path)
    orchestrator = build_development_orchestrator(settings, spend, sharing)

    result = asyncio.run(orchestrator.run("factory-missing-secondary-key", (task(),)))

    assert result.status == "failed"
    assert result.tasks[0].error_code == "paid_usage_not_authorized"
    assert orchestrator._providers["architect"]._provider._client is None
    assert orchestrator._providers["implementer"]._provider._client is None


def test_factory_rejects_incomplete_or_unknown_development_role_routes(tmp_path):
    current = settings_with()
    spend, sharing = ledgers(tmp_path)

    with pytest.raises(ValueError, match="all four development roles"):
        build_development_orchestrator(
            replace(current, development_role_provider={"architect": "openai"}),
            spend,
            sharing,
        )

    with pytest.raises(ValueError, match="Unsupported development provider"):
        build_development_orchestrator(
            replace(
                current,
                development_role_provider={
                    "architect": "openai",
                    "implementer": "openai",
                    "test_engineer": "openai",
                    "reviewer": "meta",
                },
            ),
            spend,
            sharing,
        )

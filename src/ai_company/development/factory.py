from __future__ import annotations

from ai_company.config import Settings
from ai_company.llm.data_sharing import (
    DenyAllProviderDataSharingGate,
    ProviderDataSharingExecutor,
    ProviderDataSharingLedger,
)
from ai_company.llm.openai_responses import OpenAIResponsesProvider
from ai_company.llm.spend import DenyAllProviderSpendGate, SpendGuardedProvider
from ai_company.llm.spend_ledger import ProviderSpendExecutor, ProviderSpendLedger

from .orchestrator import DevelopmentOrchestrator


def build_openai_development_orchestrator(
    settings: Settings,
    spend_ledger: ProviderSpendLedger,
    data_sharing_ledger: ProviderDataSharingLedger,
    *,
    max_concurrency: int = 2,
    max_output_tokens: int | None = None,
) -> DevelopmentOrchestrator:
    """Build an OpenAI-first development coordinator with fail-closed gates.

    Paid requests remain denied unless demo mode is disabled, the application and
    separate owner-admin credentials are configured, and the existing operator
    attestations for provider billing and data-sharing review are true. Even then,
    each invocation still needs an exact reviewed OpenAI rate card, all six spend
    limits, and an exact prompt/task/model data-sharing grant.

    The factory does not start a worker or make a provider call.
    """
    provider_config = settings.providers.get("openai")
    if provider_config is None:
        raise ValueError("OpenAI provider configuration is unavailable.")

    def strong_secret(value: str) -> bool:
        return (
            isinstance(value, str)
            and len(value.strip()) >= 32
            and not any(ord(char) < 32 or ord(char) == 127 for char in value)
        )

    owner_admin_configured = (
        strong_secret(settings.owner_admin_api_key)
        and isinstance(settings.owner_approver_id, str)
        and bool(settings.owner_approver_id.strip())
        and not any(
            ord(char) < 32 or ord(char) == 127
            for char in settings.owner_approver_id
        )
    )
    app_auth_configured = strong_secret(settings.app_api_key)
    live_control_attestations = (
        not settings.demo_mode
        and app_auth_configured
        and owner_admin_configured
        and strong_secret(provider_config.api_key)
        and isinstance(provider_config.model, str)
        and bool(provider_config.model.strip())
        and settings.live_provider_billing_limits_confirmed
        and settings.live_data_sharing_review_confirmed
    )

    if live_control_attestations:
        spend_gate = ProviderSpendExecutor(spend_ledger)
        data_sharing_gate = ProviderDataSharingExecutor(data_sharing_ledger)
    else:
        spend_gate = DenyAllProviderSpendGate()
        data_sharing_gate = DenyAllProviderDataSharingGate()

    provider = OpenAIResponsesProvider(
        provider_config,
        timeout_seconds=settings.llm_timeout_seconds,
    )
    guarded = SpendGuardedProvider(
        provider,
        spend_gate,
        data_sharing_gate,
        default_project_id=settings.provider_spend_project_id,
    )
    return DevelopmentOrchestrator(
        {
            "architect": guarded,
            "implementer": guarded,
            "test_engineer": guarded,
            "reviewer": guarded,
        },
        max_concurrency=max_concurrency,
        max_output_tokens=(
            max_output_tokens
            if max_output_tokens is not None
            else min(settings.max_output_tokens_per_agent, 2048)
        ),
    )

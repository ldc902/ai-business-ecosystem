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
from ai_company.providers import OpenAICompatibleChatProvider

from .orchestrator import DevelopmentOrchestrator


_DEVELOPMENT_ROLES = (
    "architect",
    "implementer",
    "test_engineer",
    "reviewer",
)
_SUPPORTED_PROVIDERS = {"openai", "deepseek", "groq"}


def build_development_orchestrator(
    settings: Settings,
    spend_ledger: ProviderSpendLedger,
    data_sharing_ledger: ProviderDataSharingLedger,
    *,
    max_concurrency: int = 2,
    max_output_tokens: int | None = None,
) -> DevelopmentOrchestrator:
    """Build a per-role, multi-provider development council with fail-closed gates.

    OpenAI uses its stateless Responses adapter. DeepSeek and Groq use the shared
    OpenAI-compatible Chat Completions adapter with provider-specific usage
    normalization. Each distinct provider is instantiated once and then routed
    only to the roles explicitly configured for it.

    Any missing credential/model on any selected route keeps *all* development
    roles on deny-all gates. Even when credentials and operator attestations are
    present, each call still needs the exact provider/model rate card, every
    applicable spend limit, and an exact prompt/task/provider/model grant.

    The factory never starts a worker, creates credentials, or makes a provider call.
    """
    routes = settings.development_role_provider
    if not isinstance(routes, dict) or set(routes) != set(_DEVELOPMENT_ROLES):
        raise ValueError("development_role_provider must configure all four development roles.")

    selected_configs = {}
    for role in _DEVELOPMENT_ROLES:
        provider_name = routes[role]
        if provider_name not in _SUPPORTED_PROVIDERS:
            raise ValueError(f"Unsupported development provider for role '{role}'.")
        provider_config = settings.providers.get(provider_name)
        if provider_config is None or provider_config.name != provider_name:
            raise ValueError(f"Development provider configuration is unavailable for '{role}'.")
        selected_configs[provider_name] = provider_config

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
    every_selected_provider_configured = all(
        strong_secret(config.api_key)
        and isinstance(config.model, str)
        and bool(config.model.strip())
        for config in selected_configs.values()
    )
    live_control_attestations = (
        not settings.demo_mode
        and app_auth_configured
        and owner_admin_configured
        and every_selected_provider_configured
        and settings.live_provider_billing_limits_confirmed
        and settings.live_data_sharing_review_confirmed
    )

    if live_control_attestations:
        spend_gate = ProviderSpendExecutor(spend_ledger)
        data_sharing_gate = ProviderDataSharingExecutor(data_sharing_ledger)
    else:
        spend_gate = DenyAllProviderSpendGate()
        data_sharing_gate = DenyAllProviderDataSharingGate()

    guarded_by_provider: dict[str, SpendGuardedProvider] = {}
    for provider_name, provider_config in selected_configs.items():
        if provider_name == "openai":
            adapter = OpenAIResponsesProvider(
                provider_config,
                timeout_seconds=settings.llm_timeout_seconds,
            )
        else:
            adapter = OpenAICompatibleChatProvider(
                provider_config,
                timeout_seconds=settings.llm_timeout_seconds,
            )
        guarded_by_provider[provider_name] = SpendGuardedProvider(
            adapter,
            spend_gate,
            data_sharing_gate,
            default_project_id=settings.provider_spend_project_id,
        )

    providers_by_role = {
        role: guarded_by_provider[routes[role]]
        for role in _DEVELOPMENT_ROLES
    }
    return DevelopmentOrchestrator(
        providers_by_role,
        max_concurrency=max_concurrency,
        max_output_tokens=(
            max_output_tokens
            if max_output_tokens is not None
            else min(settings.max_output_tokens_per_agent, 2048)
        ),
    )


def build_openai_development_orchestrator(
    settings: Settings,
    spend_ledger: ProviderSpendLedger,
    data_sharing_ledger: ProviderDataSharingLedger,
    *,
    max_concurrency: int = 2,
    max_output_tokens: int | None = None,
) -> DevelopmentOrchestrator:
    """Backward-compatible name for the provider-routed development factory."""
    return build_development_orchestrator(
        settings,
        spend_ledger,
        data_sharing_ledger,
        max_concurrency=max_concurrency,
        max_output_tokens=max_output_tokens,
    )

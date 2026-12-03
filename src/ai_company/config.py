from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class ProviderConfig:
    name: str
    base_url: str
    api_key: str = field(repr=False)
    model: str

    @property
    def configured(self) -> bool:
        return bool(self.api_key.strip() and self.model.strip())


@dataclass(frozen=True)
class Settings:
    app_env: str
    app_api_key: str = field(repr=False)
    owner_admin_api_key: str = field(repr=False)
    owner_approver_id: str
    host: str
    port: int
    database_path: str
    demo_mode: bool
    embedded_worker_enabled: bool
    max_agent_calls_per_review: int
    max_output_tokens_per_agent: int
    llm_timeout_seconds: int
    max_concurrent_reviews: int
    providers: dict[str, ProviderConfig]
    role_provider: dict[str, str]
    secondary_research_provider: str
    agent_artifact_root: str = ""
    live_provider_billing_limits_confirmed: bool = False
    live_data_sharing_review_confirmed: bool = False
    openai_agent_dispatch_enabled: bool = False
    deepseek_agent_dispatch_enabled: bool = False
    groq_agent_dispatch_enabled: bool = False


def _int_env(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc
    if value <= 0:
        raise ValueError(f"{name} must be greater than zero")
    return value


def _bool_env(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    normalized = raw.strip().lower()
    if normalized not in {"true", "false", "1", "0", "yes", "no"}:
        raise ValueError(f"{name} must be one of true/false, 1/0, or yes/no")
    return normalized in {"true", "1", "yes"}


def get_settings() -> Settings:
    providers = {
        "openai": ProviderConfig(
            name="openai",
            base_url="https://api.openai.com/v1",
            # Provider API keys are retrieved only from the OS keyring by the governed runtime.
            api_key="",
            model=os.getenv("OPENAI_MODEL", ""),
        ),
        "deepseek": ProviderConfig(
            name="deepseek",
            base_url="https://api.deepseek.com",
            # Provider API keys are retrieved only from the OS keyring by the governed runtime.
            api_key="",
            model=os.getenv("DEEPSEEK_MODEL", ""),
        ),
        "groq": ProviderConfig(
            name="groq",
            base_url="https://api.groq.com/openai/v1",
            # Provider API keys are retrieved only from the OS keyring by the governed runtime.
            api_key="",
            model=os.getenv("GROQ_MODEL", ""),
        ),
    }
    role_provider = {
        "research": os.getenv("RESEARCH_PROVIDER", "deepseek").lower(),
        "strategy": os.getenv("STRATEGY_PROVIDER", "deepseek").lower(),
        "critic": os.getenv("CRITIC_PROVIDER", "groq").lower(),
        "executive": os.getenv("EXECUTIVE_PROVIDER", "openai").lower(),
    }
    unknown = set(role_provider.values()) - set(providers)
    if unknown:
        raise ValueError(f"Unknown provider(s) in role routing: {', '.join(sorted(unknown))}")
    secondary_research_provider = os.getenv(
        "SECONDARY_RESEARCH_PROVIDER",
        "groq",
    ).strip().lower()
    if secondary_research_provider and secondary_research_provider not in providers:
        raise ValueError(
            "SECONDARY_RESEARCH_PROVIDER must be empty or one of: "
            + ", ".join(sorted(providers))
        )

    demo_mode = _bool_env("DEMO_MODE", True)
    embedded_worker_enabled = _bool_env("EMBEDDED_WORKER_ENABLED", False)
    live_provider_billing_limits_confirmed = _bool_env(
        "LIVE_PROVIDER_BILLING_LIMITS_CONFIRMED", False
    )
    live_data_sharing_review_confirmed = _bool_env(
        "LIVE_DATA_SHARING_REVIEW_CONFIRMED", False
    )
    openai_agent_dispatch_enabled = _bool_env("OPENAI_AGENT_DISPATCH_ENABLED", False)
    deepseek_agent_dispatch_enabled = _bool_env("DEEPSEEK_AGENT_DISPATCH_ENABLED", False)
    groq_agent_dispatch_enabled = _bool_env("GROQ_AGENT_DISPATCH_ENABLED", False)

    max_agent_calls = _int_env("MAX_AGENT_CALLS_PER_REVIEW", 5)
    if not 4 <= max_agent_calls <= 5:
        raise ValueError("MAX_AGENT_CALLS_PER_REVIEW must be between 4 and 5")

    max_output_tokens = _int_env("MAX_OUTPUT_TOKENS_PER_AGENT", 1200)
    if max_output_tokens > 4096:
        raise ValueError("MAX_OUTPUT_TOKENS_PER_AGENT must not exceed 4096")
    llm_timeout_seconds = _int_env("LLM_TIMEOUT_SECONDS", 45)
    if not 5 <= llm_timeout_seconds <= 120:
        raise ValueError("LLM_TIMEOUT_SECONDS must be between 5 and 120")

    max_concurrent_reviews = _int_env("MAX_CONCURRENT_REVIEWS", 1)
    if max_concurrent_reviews > 4:
        raise ValueError("MAX_CONCURRENT_REVIEWS must not exceed 4")

    owner_admin_api_key = os.getenv("OWNER_ADMIN_API_KEY", "").strip()
    owner_approver_id = os.getenv("OWNER_APPROVER_ID", "").strip()
    if owner_admin_api_key:
        if len(owner_admin_api_key) < 32:
            raise ValueError("OWNER_ADMIN_API_KEY must contain at least 32 characters.")
        if not owner_approver_id or len(owner_approver_id) > 128:
            raise ValueError(
                "OWNER_APPROVER_ID must contain 1-128 characters when owner admin is configured."
            )
        if any(ord(char) < 32 or ord(char) == 127 for char in owner_approver_id):
            raise ValueError("OWNER_APPROVER_ID cannot contain control characters.")

    return Settings(
        app_env=os.getenv("APP_ENV", "development"),
        app_api_key=os.getenv("APP_API_KEY", ""),
        owner_admin_api_key=owner_admin_api_key,
        owner_approver_id=owner_approver_id,
        host=os.getenv("HOST", "127.0.0.1"),
        port=_int_env("PORT", 8000),
        database_path=os.getenv("DATABASE_PATH", "./data/ai_company.sqlite3"),
        demo_mode=demo_mode,
        embedded_worker_enabled=embedded_worker_enabled,
        max_agent_calls_per_review=max_agent_calls,
        max_output_tokens_per_agent=max_output_tokens,
        llm_timeout_seconds=llm_timeout_seconds,
        max_concurrent_reviews=max_concurrent_reviews,
        providers=providers,
        role_provider=role_provider,
        secondary_research_provider=secondary_research_provider,
        agent_artifact_root=os.getenv("AGENT_ARTIFACT_ROOT", "").strip(),
        live_provider_billing_limits_confirmed=live_provider_billing_limits_confirmed,
        live_data_sharing_review_confirmed=live_data_sharing_review_confirmed,
        openai_agent_dispatch_enabled=openai_agent_dispatch_enabled,
        deepseek_agent_dispatch_enabled=deepseek_agent_dispatch_enabled,
        groq_agent_dispatch_enabled=groq_agent_dispatch_enabled,
    )


def ensure_database_directory(database_path: str) -> None:
    Path(database_path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)



class ProductionAuthenticationError(RuntimeError):
    """Production API startup was refused because its bearer key is unsafe or missing."""


def _is_strong_api_key(value: object) -> bool:
    """Accept only sufficiently long keys made of printable, non-whitespace characters."""
    return (
        isinstance(value, str)
        and len(value) >= 32
        and value == value.strip()
        and all(char.isprintable() and not char.isspace() for char in value)
    )


def validate_production_authentication(settings: Settings) -> None:
    """Require a strong API bearer key for every production startup, including demo mode.

    Demo mode disables provider inference and billing; it does not disable HTTP
    authentication. This check is intentionally separate from live-provider readiness.
    """
    if settings.app_env.strip().lower() != "production":
        return

    if not _is_strong_api_key(settings.app_api_key):
        raise ProductionAuthenticationError(
            "Production startup requires APP_API_KEY with at least 32 non-whitespace characters."
        )


class LiveModeConfigurationError(RuntimeError):
    """Live mode was requested without its minimum operational guardrails."""

    def __init__(self, checks: list[str]) -> None:
        self.checks = tuple(sorted(set(checks)))
        super().__init__(
            "Live mode readiness checks failed: " + ", ".join(self.checks)
        )


def validate_live_mode_readiness(settings: Settings) -> dict[str, object]:
    """Validate live-provider readiness before model inference or dispatch.

    Production HTTP authentication is enforced separately by the FastAPI lifespan;
    this function is also used by a standalone worker that exposes no HTTP API.
    Operator confirmation flags are attestations; this code cannot verify provider-side
    billing controls or independently assess data-retention agreements.
    """
    if settings.demo_mode:
        return {
            "mode": "demo",
            "ready": True,
            "checks": {
                "api_authentication": "not_required_in_demo_mode",
                "required_provider_routes": "not_contacted",
                "distinct_provider_count": 0,
                "provider_billing_limits": "not_required_in_demo_mode",
                "data_sharing_review": "not_required_in_demo_mode",
            },
        }

    failures: list[str] = [
        "governed_provider_dispatch_runtime_not_integrated",
    ]
    if not _is_strong_api_key(settings.app_api_key):
        failures.append("strong_app_api_key_required")

    required_roles = ("research", "strategy", "critic", "executive")
    configured_providers: set[str] = set()
    missing_routes: list[str] = []
    for role in required_roles:
        provider_name = settings.role_provider.get(role, "")
        provider = settings.providers.get(provider_name)
        if provider is None or not provider.configured:
            missing_routes.append(role)
        else:
            configured_providers.add(provider_name)
    if missing_routes:
        failures.append("required_provider_routes_missing:" + ",".join(sorted(missing_routes)))
    if len(configured_providers) < 2:
        failures.append("at_least_two_configured_providers_required")

    if not settings.live_provider_billing_limits_confirmed:
        failures.append("provider_billing_limits_operator_confirmation_required")
    if not settings.live_data_sharing_review_confirmed:
        failures.append("data_sharing_and_retention_review_confirmation_required")

    if failures:
        raise LiveModeConfigurationError(failures)

    return {
        "mode": "live",
        "ready": True,
        "checks": {
            "api_authentication": "configured",
            "required_provider_routes": "configured",
            "distinct_provider_count": len(configured_providers),
            "provider_billing_limits": "operator_attested_not_independently_verified",
            "data_sharing_review": "operator_attested_not_independently_verified",
        },
    }

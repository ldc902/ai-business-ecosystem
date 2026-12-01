from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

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
    development_role_provider: dict[str, str] = field(
        default_factory=lambda: {
            "architect": "openai",
            "implementer": "openai",
            "test_engineer": "openai",
            "reviewer": "openai",
        }
    )
    live_provider_billing_limits_confirmed: bool = False
    live_data_sharing_review_confirmed: bool = False
    max_review_spend_micro_usd: int = 0
    provider_spend_project_id: str = "ai-business-ecosystem"
    openai_aggregate_reads_enabled: bool = False
    openai_admin_api_key: str = field(default="", repr=False)
    proposal_repository_checkouts: dict[str, str] = field(default_factory=dict)
    proposal_snapshot_workspace_root: str = ""
    proposal_sandbox_runtime_executable: str = ""
    proposal_sandbox_image_ref: str = ""
    proposal_sandbox_enabled: bool = False
    proposal_sandbox_security_attested: bool = False
    provider_connectivity_canary_enabled: bool = False
    local_inference_enabled: bool = False
    local_inference_model: str = "qwen3:1.7b"
    local_inference_timeout_seconds: int = 120
    local_inference_max_output_tokens: int = 256


def _proposal_repository_checkouts_env() -> dict[str, str]:
    """Load trusted repository URL -> absolute local checkout paths from process config."""
    raw = os.getenv("PROPOSAL_REPOSITORY_CHECKOUTS_JSON", "").strip()
    if not raw:
        return {}
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("PROPOSAL_REPOSITORY_CHECKOUTS_JSON must be valid JSON.") from exc
    if not isinstance(value, dict) or len(value) > 25:
        raise ValueError(
            "PROPOSAL_REPOSITORY_CHECKOUTS_JSON must be an object with at most 25 entries."
        )
    result: dict[str, str] = {}
    for repository_url, configured_path in value.items():
        if not isinstance(repository_url, str) or len(repository_url) > 500:
            raise ValueError("Proposal checkout map contains an invalid repository URL.")
        parsed = urlsplit(repository_url)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("Proposal checkout keys must be public HTTPS repository URLs.")
        if not isinstance(configured_path, str) or not configured_path.strip():
            raise ValueError("Proposal checkout paths must be non-empty absolute directory paths.")
        checkout = Path(configured_path).expanduser()
        if not checkout.is_absolute() or not checkout.is_dir():
            raise ValueError("Proposal checkout paths must point to existing absolute directories.")
        result[repository_url] = str(checkout.resolve())
    return result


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


def _nonnegative_int_env(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc
    if value < 0:
        raise ValueError(f"{name} must not be negative")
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
            api_key=os.getenv("OPENAI_API_KEY", ""),
            model=os.getenv("OPENAI_MODEL", ""),
        ),
        "deepseek": ProviderConfig(
            name="deepseek",
            base_url="https://api.deepseek.com",
            api_key=os.getenv("DEEPSEEK_API_KEY", ""),
            model=os.getenv("DEEPSEEK_MODEL", ""),
        ),
        "groq": ProviderConfig(
            name="groq",
            base_url="https://api.groq.com/openai/v1",
            api_key=os.getenv("GROQ_API_KEY", ""),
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

    development_role_provider = {
        "architect": os.getenv("DEVELOPMENT_ARCHITECT_PROVIDER", "openai").strip().lower(),
        "implementer": os.getenv("DEVELOPMENT_IMPLEMENTER_PROVIDER", "openai").strip().lower(),
        "test_engineer": os.getenv("DEVELOPMENT_TEST_ENGINEER_PROVIDER", "openai").strip().lower(),
        "reviewer": os.getenv("DEVELOPMENT_REVIEWER_PROVIDER", "openai").strip().lower(),
    }
    unknown_development = set(development_role_provider.values()) - set(providers)
    if unknown_development:
        raise ValueError(
            "Unknown provider(s) in development role routing: "
            + ", ".join(sorted(unknown_development))
        )

    demo_mode = _bool_env("DEMO_MODE", True)
    embedded_worker_enabled = _bool_env("EMBEDDED_WORKER_ENABLED", False)
    provider_spend_project_id = os.getenv(
        "PROVIDER_SPEND_PROJECT_ID",
        "ai-business-ecosystem",
    ).strip()
    if not re.fullmatch(r"^[a-z][a-z0-9_-]{1,63}$", provider_spend_project_id):
        raise ValueError(
            "PROVIDER_SPEND_PROJECT_ID must be a safe lowercase project identifier"
        )
    live_provider_billing_limits_confirmed = _bool_env(
        "LIVE_PROVIDER_BILLING_LIMITS_CONFIRMED", False
    )
    live_data_sharing_review_confirmed = _bool_env(
        "LIVE_DATA_SHARING_REVIEW_CONFIRMED", False
    )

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
    host = os.getenv("HOST", "127.0.0.1").strip()
    local_inference_enabled = _bool_env("LOCAL_INFERENCE_ENABLED", False)
    local_inference_model = os.getenv("LOCAL_INFERENCE_MODEL", "qwen3:1.7b").strip()
    if local_inference_model != "qwen3:1.7b":
        raise ValueError("LOCAL_INFERENCE_MODEL must match the pinned local model allowlist.")
    local_inference_timeout_seconds = _int_env("LOCAL_INFERENCE_TIMEOUT_SECONDS", 120)
    if not 10 <= local_inference_timeout_seconds <= 180:
        raise ValueError("LOCAL_INFERENCE_TIMEOUT_SECONDS must be between 10 and 180.")
    local_inference_max_output_tokens = _int_env("LOCAL_INFERENCE_MAX_OUTPUT_TOKENS", 256)
    if not 16 <= local_inference_max_output_tokens <= 256:
        raise ValueError("LOCAL_INFERENCE_MAX_OUTPUT_TOKENS must be between 16 and 256.")
    openai_aggregate_reads_enabled = _bool_env("OPENAI_AGGREGATE_READS_ENABLED", False)
    openai_admin_api_key = os.getenv("OPENAI_ADMIN_API_KEY", "").strip()
    if openai_admin_api_key and any(
        ord(char) < 32 or ord(char) == 127 for char in openai_admin_api_key
    ):
        raise ValueError("OPENAI_ADMIN_API_KEY cannot contain control characters.")
    if openai_aggregate_reads_enabled:
        if len(openai_admin_api_key) < 32:
            raise ValueError(
                "OPENAI_ADMIN_API_KEY must contain at least 32 characters when aggregate reads are enabled."
            )
        if not owner_admin_api_key or not owner_approver_id:
            raise ValueError(
                "OPENAI_AGGREGATE_READS_ENABLED requires OWNER_ADMIN_API_KEY and OWNER_APPROVER_ID."
            )
    if owner_admin_api_key:
        if len(owner_admin_api_key) < 32:
            raise ValueError("OWNER_ADMIN_API_KEY must contain at least 32 characters.")
        if not owner_approver_id or len(owner_approver_id) > 128:
            raise ValueError(
                "OWNER_APPROVER_ID must contain 1-128 characters when owner admin is configured."
            )
        if any(ord(char) < 32 or ord(char) == 127 for char in owner_approver_id):
            raise ValueError("OWNER_APPROVER_ID cannot contain control characters.")

    if local_inference_enabled:
        if not owner_admin_api_key or not owner_approver_id:
            raise ValueError(
                "LOCAL_INFERENCE_ENABLED requires OWNER_ADMIN_API_KEY and OWNER_APPROVER_ID."
            )
        if host not in {"127.0.0.1", "::1", "localhost"}:
            raise ValueError("LOCAL_INFERENCE_ENABLED requires a loopback HOST binding.")

    return Settings(
        app_env=os.getenv("APP_ENV", "development"),
        app_api_key=os.getenv("APP_API_KEY", ""),
        owner_admin_api_key=owner_admin_api_key,
        owner_approver_id=owner_approver_id,
        host=host,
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
        development_role_provider=development_role_provider,
        live_provider_billing_limits_confirmed=live_provider_billing_limits_confirmed,
        live_data_sharing_review_confirmed=live_data_sharing_review_confirmed,
        max_review_spend_micro_usd=_nonnegative_int_env("MAX_REVIEW_SPEND_MICRO_USD", 0),
        provider_spend_project_id=provider_spend_project_id,
        openai_aggregate_reads_enabled=openai_aggregate_reads_enabled,
        openai_admin_api_key=openai_admin_api_key,
        proposal_repository_checkouts=_proposal_repository_checkouts_env(),
        proposal_snapshot_workspace_root=os.getenv("PROPOSAL_SNAPSHOT_WORKSPACE_ROOT", "").strip(),
        proposal_sandbox_runtime_executable=os.getenv(
            "PROPOSAL_SANDBOX_RUNTIME_EXECUTABLE", ""
        ).strip(),
        proposal_sandbox_image_ref=os.getenv("PROPOSAL_SANDBOX_IMAGE_REF", "").strip(),
        proposal_sandbox_enabled=_bool_env("PROPOSAL_SANDBOX_ENABLED", False),
        proposal_sandbox_security_attested=_bool_env("PROPOSAL_SANDBOX_SECURITY_ATTESTED", False),
        provider_connectivity_canary_enabled=_bool_env(
            "PROVIDER_CONNECTIVITY_CANARY_ENABLED", False
        ),
        local_inference_enabled=local_inference_enabled,
        local_inference_model=local_inference_model,
        local_inference_timeout_seconds=local_inference_timeout_seconds,
        local_inference_max_output_tokens=local_inference_max_output_tokens,
    )


def ensure_database_directory(database_path: str) -> None:
    Path(database_path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)



class LiveModeConfigurationError(RuntimeError):
    """Live mode was requested without its minimum operational guardrails."""

    def __init__(self, checks: list[str]) -> None:
        self.checks = tuple(sorted(set(checks)))
        super().__init__(
            "Live mode readiness checks failed: " + ", ".join(self.checks)
        )


def validate_live_mode_readiness(settings: Settings) -> dict[str, object]:
    """Fail closed before enabling any live model-provider request.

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

    failures: list[str] = []
    app_key = settings.app_api_key.strip()
    if len(app_key) < 32 or any(ord(char) < 32 or ord(char) == 127 for char in app_key):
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

    if (
        isinstance(settings.max_review_spend_micro_usd, bool)
        or not isinstance(settings.max_review_spend_micro_usd, int)
        or settings.max_review_spend_micro_usd <= 0
    ):
        failures.append("positive_review_spend_cap_required")
    if (
        not isinstance(settings.provider_spend_project_id, str)
        or not re.fullmatch(r"^[a-z][a-z0-9_-]{1,63}$", settings.provider_spend_project_id)
    ):
        failures.append("valid_provider_spend_project_id_required")

    # Controls are wired into API and worker gateways, but live mode remains locked
    # until end-to-end tests and owner-side provider billing limits are independently verified.
    failures.append("business_council_live_mode_locked_pending_validation")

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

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
        return bool(self.api_key and self.model)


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
    allow_live_model_data_sharing: bool
    max_agent_calls_per_review: int
    max_output_tokens_per_agent: int
    llm_timeout_seconds: int
    max_concurrent_reviews: int
    providers: dict[str, ProviderConfig]
    role_provider: dict[str, str]
    secondary_research_provider: str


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
    value = raw.strip().lower()
    if value not in {"true", "false", "1", "0", "yes", "no"}:
        raise ValueError(f"{name} must be one of true/false, 1/0, or yes/no")
    return value in {"true", "1", "yes"}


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

    demo_mode_raw = os.getenv("DEMO_MODE", "true").strip().lower()
    if demo_mode_raw not in {"true", "false", "1", "0", "yes", "no"}:
        raise ValueError("DEMO_MODE must be one of true/false, 1/0, or yes/no")
    demo_mode = demo_mode_raw in {"true", "1", "yes"}
    allow_live_model_data_sharing = _bool_env(
        "ALLOW_LIVE_MODEL_DATA_SHARING",
        False,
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
        allow_live_model_data_sharing=allow_live_model_data_sharing,
        max_agent_calls_per_review=max_agent_calls,
        max_output_tokens_per_agent=max_output_tokens,
        llm_timeout_seconds=llm_timeout_seconds,
        max_concurrent_reviews=max_concurrent_reviews,
        providers=providers,
        role_provider=role_provider,
        secondary_research_provider=secondary_research_provider,
    )


def ensure_database_directory(database_path: str) -> None:
    Path(database_path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)

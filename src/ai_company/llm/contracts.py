from __future__ import annotations

from dataclasses import dataclass
import hashlib
import re
from typing import Literal, Protocol, runtime_checkable


def openai_client_request_id(reservation_id: str) -> str:
    """Derive a stable, opaque OpenAI correlation ID from the durable reservation ID."""
    if not isinstance(reservation_id, str) or not reservation_id or len(reservation_id) > 256:
        raise ValueError("reservation_id must be a non-empty bounded string.")
    digest = hashlib.sha256(reservation_id.encode("utf-8")).hexdigest()
    return f"aibiz-{digest}"


class ProviderError(RuntimeError):
    """Safe provider error that never retains raw request/response bodies."""

    def __init__(self, provider: str, code: str, error_type: str | None = None) -> None:
        self.provider = provider
        self.code = code
        self.error_type = error_type
        detail = f" ({error_type})" if error_type else ""
        super().__init__(f"{provider} provider error: {code}{detail}")


@dataclass(frozen=True)
class GenerationRequest:
    system_prompt: str
    user_prompt: str
    max_output_tokens: int
    model: str | None = None
    project_id: str | None = None
    client_request_id: str | None = None
    reasoning_effort: (
        Literal["none", "minimal", "low", "medium", "high", "xhigh", "max"] | None
    ) = None

    def __post_init__(self) -> None:
        if not isinstance(self.system_prompt, str) or not self.system_prompt.strip():
            raise ValueError("system_prompt must be a non-empty string")
        if not isinstance(self.user_prompt, str) or not self.user_prompt.strip():
            raise ValueError("user_prompt must be a non-empty string")
        if (
            isinstance(self.max_output_tokens, bool)
            or not isinstance(self.max_output_tokens, int)
            or not 16 <= self.max_output_tokens <= 4096
        ):
            raise ValueError("max_output_tokens must be an integer between 16 and 4096")
        if self.model is not None and (
            not isinstance(self.model, str) or not self.model.strip()
        ):
            raise ValueError("model must be None or a non-empty string")
        if self.project_id is not None and (
            not isinstance(self.project_id, str)
            or not re.fullmatch(r"^[a-z][a-z0-9_-]{1,63}$", self.project_id)
        ):
            raise ValueError("project_id must be None or a safe lowercase project identifier")
        if self.client_request_id is not None and (
            not isinstance(self.client_request_id, str)
            or not re.fullmatch(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$", self.client_request_id)
        ):
            raise ValueError("client_request_id must be None or a bounded safe ASCII identifier")

        if self.reasoning_effort is not None and self.reasoning_effort not in {
            "none",
            "minimal",
            "low",
            "medium",
            "high",
            "xhigh",
            "max",
        }:
            raise ValueError("reasoning_effort must be a supported effort value or None")


@dataclass(frozen=True)
class TokenUsage:
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    cached_input_tokens: int = 0
    cache_write_input_tokens: int = 0
    cache_write_30m_tokens: int | None = None
    cache_write_12h_tokens: int | None = None
    reasoning_output_tokens: int = 0

    def __post_init__(self) -> None:
        for name, value in vars(self).items():
            if name in {"cache_write_30m_tokens", "cache_write_12h_tokens"}:
                if value is not None and (
                    isinstance(value, bool) or not isinstance(value, int) or value < 0
                ):
                    raise ValueError(f"{name} must be None or a non-negative integer")
                continue
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")
        if self.total_tokens != self.input_tokens + self.output_tokens:
            raise ValueError("total_tokens must equal input_tokens plus output_tokens")
        if self.cached_input_tokens > self.input_tokens:
            raise ValueError("cached_input_tokens cannot exceed input_tokens")
        if self.cache_write_input_tokens > self.input_tokens - self.cached_input_tokens:
            raise ValueError("cache_write_input_tokens cannot exceed non-cached input_tokens")
        ttl_breakdown_present = (
            self.cache_write_30m_tokens is not None
            or self.cache_write_12h_tokens is not None
        )
        if ttl_breakdown_present and (
            self.cache_write_30m_tokens is None or self.cache_write_12h_tokens is None
        ):
            raise ValueError("Both cache-write TTL counts must be present together")
        if ttl_breakdown_present and (
            self.cache_write_30m_tokens + self.cache_write_12h_tokens
            != self.cache_write_input_tokens
        ):
            raise ValueError("30-minute and 12-hour cache-write counts must sum to cache_write_input_tokens")
        if self.reasoning_output_tokens > self.output_tokens:
            raise ValueError("reasoning_output_tokens cannot exceed output_tokens")


@dataclass(frozen=True)
class GenerationResponse:
    provider: str
    model: str
    text: str
    usage: TokenUsage
    request_id: str | None = None


@runtime_checkable
class ModelProvider(Protocol):
    provider_name: str
    configured_model: str

    async def generate(self, request: GenerationRequest) -> GenerationResponse:
        """Generate a response using one configured provider and model."""

    async def close(self) -> None:
        """Release provider client resources."""

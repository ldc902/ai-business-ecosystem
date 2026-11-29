from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Callable
from urllib.parse import urlsplit

from ai_company.config import ProviderConfig

from .contracts import GenerationRequest, GenerationResponse, ProviderError, TokenUsage


class OpenAIResponsesProvider:
    """Minimal, stateless OpenAI Responses adapter.

    This adapter deliberately exposes no tools, conversation persistence, file access,
    web search, or code execution. Application-level spend reservation must wrap calls
    before this adapter is made reachable from a live orchestrator.
    """

    provider_name = "openai"

    def __init__(
        self,
        config: ProviderConfig,
        timeout_seconds: int = 45,
        *,
        client: Any | None = None,
        client_factory: Callable[..., Any] | None = None,
    ) -> None:
        if config.name != self.provider_name:
            raise ValueError("OpenAIResponsesProvider requires the 'openai' provider config")
        parsed_base_url = urlsplit(config.base_url)
        try:
            port = parsed_base_url.port
        except ValueError:
            raise ValueError("OpenAI provider base_url contains an invalid port") from None
        if (
            parsed_base_url.scheme != "https"
            or parsed_base_url.hostname != "api.openai.com"
            or parsed_base_url.path.rstrip("/") != "/v1"
            or port not in (None, 443)
            or parsed_base_url.username
            or parsed_base_url.password
            or parsed_base_url.query
            or parsed_base_url.fragment
        ):
            raise ValueError("OpenAI provider base_url must be https://api.openai.com/v1")
        if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, int):
            raise ValueError("timeout_seconds must be an integer")
        if not 5 <= timeout_seconds <= 120:
            raise ValueError("timeout_seconds must be between 5 and 120")
        self._config = config
        self._timeout_seconds = timeout_seconds
        self._client = client
        self._client_factory = client_factory

    @property
    def configured_model(self) -> str:
        return self._config.model

    async def generate(self, request: GenerationRequest) -> GenerationResponse:
        if not self._config.configured:
            raise ProviderError(self.provider_name, "provider_not_configured")
        if request.model is not None and request.model != self._config.model:
            raise ProviderError(self.provider_name, "model_not_allowlisted")

        try:
            client = self._get_client()
            request_arguments = {
                "model": self._config.model,
                "instructions": request.system_prompt,
                "input": request.user_prompt,
                "max_output_tokens": request.max_output_tokens,
                "service_tier": "default",
                "store": False,
                "tools": [],
                "parallel_tool_calls": False,
            }
            if request.client_request_id is not None:
                request_arguments["extra_headers"] = {
                    "X-Client-Request-Id": request.client_request_id
                }
            response = await client.responses.create(**request_arguments)
        except ProviderError:
            raise
        except Exception as exc:
            # Never retain provider exception text; SDK errors may contain private metadata.
            raise ProviderError(
                self.provider_name,
                "request_failed",
                error_type=type(exc).__name__,
            ) from None

        if getattr(response, "status", None) != "completed":
            raise ProviderError(self.provider_name, "response_not_completed")
        if getattr(response, "service_tier", None) != "default":
            raise ProviderError(self.provider_name, "service_tier_mismatch")

        output_text = getattr(response, "output_text", None)
        if not isinstance(output_text, str) or not output_text:
            raise ProviderError(self.provider_name, "empty_text_output")

        actual_model = getattr(response, "model", None)
        if not isinstance(actual_model, str) or actual_model != self._config.model:
            # Never substitute the requested model for missing/aliased provider identity:
            # the exact returned model is what must match the reviewed rate card.
            raise ProviderError(self.provider_name, "response_model_mismatch")

        raw_usage = getattr(response, "usage", None)
        if raw_usage is None:
            # Never interpret missing usage as a free request.
            raise ProviderError(self.provider_name, "usage_missing")
        if _has_nonzero_usage(getattr(response, "tool_usage", None)):
            # Hosted-tool usage is separate from base model tokens. This adapter has no
            # enabled tools or matching tool-price ledger, so positive tool usage blocks.
            raise ProviderError(self.provider_name, "usage_unrecognized")
        try:
            _validate_response_usage_fields(raw_usage)
            input_details = _usage_field(raw_usage, "input_tokens_details", None)
            output_details = _usage_field(raw_usage, "output_tokens_details", None)
            for details_name, details in (
                ("input_tokens_details", input_details),
                ("output_tokens_details", output_details),
            ):
                if details is not None and not _is_usage_object(details):
                    raise ValueError(f"{details_name} must be an object.")
            cache_write_details = _usage_field(
                input_details, "cache_write_tokens_details", None
            )
            if cache_write_details is not None and not _is_usage_object(cache_write_details):
                raise ValueError("cache_write_tokens_details must be an object.")

            usage = TokenUsage(
                input_tokens=_required_non_negative_int(
                    _usage_field(raw_usage, "input_tokens", None)
                ),
                output_tokens=_required_non_negative_int(
                    _usage_field(raw_usage, "output_tokens", None)
                ),
                total_tokens=_required_non_negative_int(
                    _usage_field(raw_usage, "total_tokens", None)
                ),
                cached_input_tokens=_optional_non_negative_int(
                    _usage_field(input_details, "cached_tokens", 0)
                ),
                cache_write_input_tokens=_optional_non_negative_int(
                    _usage_field(input_details, "cache_write_tokens", 0)
                ),
                cache_write_30m_tokens=(
                    None
                    if cache_write_details is None
                    else _required_non_negative_int(
                        _usage_field(cache_write_details, "ttl_30m_tokens", None)
                    )
                ),
                cache_write_12h_tokens=(
                    None
                    if cache_write_details is None
                    else _required_non_negative_int(
                        _usage_field(cache_write_details, "ttl_12h_tokens", None)
                    )
                ),
                reasoning_output_tokens=_optional_non_negative_int(
                    _usage_field(output_details, "reasoning_tokens", 0)
                ),
            )
        except ValueError:
            raise ProviderError(self.provider_name, "usage_invalid") from None

        return GenerationResponse(
            provider=self.provider_name,
            model=actual_model,
            text=output_text,
            usage=usage,
            request_id=(
                _optional_string(getattr(response, "_request_id", None))
                or _optional_string(getattr(response, "id", None))
            ),
        )

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        if self._client_factory is not None:
            self._client = self._client_factory(
                api_key=self._config.api_key,
                base_url=self._config.base_url,
                timeout=self._timeout_seconds,
                max_retries=0,
            )
            return self._client

        try:
            from openai import AsyncOpenAI
        except ImportError:
            raise ProviderError(self.provider_name, "openai_sdk_not_installed") from None

        self._client = AsyncOpenAI(
            api_key=self._config.api_key,
            base_url=self._config.base_url,
            timeout=self._timeout_seconds,
            max_retries=0,
        )
        return self._client

    async def close(self) -> None:
        if self._client is None:
            return
        close = getattr(self._client, "close", None)
        try:
            if callable(close):
                await close()
        except Exception as exc:
            raise ProviderError(
                self.provider_name,
                "client_close_failed",
                error_type=type(exc).__name__,
            ) from None
        finally:
            self._client = None


_ALLOWED_RESPONSE_USAGE_TOKEN_FIELDS = {
    "usage": {"input_tokens", "output_tokens", "total_tokens"},
    "usage.input_tokens_details": {"cached_tokens", "cache_write_tokens"},
    "usage.input_tokens_details.cache_write_tokens_details": {
        "ttl_30m_tokens",
        "ttl_12h_tokens",
    },
    "usage.output_tokens_details": {"reasoning_tokens"},
}


def _usage_field(value: Any, name: str, default: Any = None) -> Any:
    if isinstance(value, Mapping):
        return value.get(name, default)
    return getattr(value, name, default)


def _is_usage_object(value: Any) -> bool:
    return isinstance(value, Mapping) or hasattr(value, "__dict__")


def _usage_pairs(value: Any) -> list[tuple[str, Any]]:
    if isinstance(value, Mapping):
        return [(str(key), item) for key, item in value.items()]
    try:
        return [(str(key), item) for key, item in vars(value).items()]
    except (TypeError, AttributeError):
        return []


def _validate_response_usage_fields(value: Any, path: str = "usage") -> None:
    """Reject positive token dimensions that the text spend ledger cannot price."""
    if isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            _validate_response_usage_fields(item, f"{path}[{index}]")
        return

    allowed = _ALLOWED_RESPONSE_USAGE_TOKEN_FIELDS.get(path, set())
    for name, item in _usage_pairs(value):
        current = f"{path}.{name}"
        if name.endswith("_tokens") and name not in allowed:
            if item is not None and item != 0:
                raise ValueError("Provider returned an unsupported token usage category.")
        if (
            isinstance(item, (Mapping, list, tuple))
            or hasattr(item, "__dict__")
        ):
            _validate_response_usage_fields(item, current)


def _has_nonzero_usage(value: Any) -> bool:
    """Check separate hosted-tool usage without assuming it is priced by TokenUsage."""
    if isinstance(value, Mapping):
        return any(_has_nonzero_usage(item) for item in value.values())
    if isinstance(value, (list, tuple)):
        return any(_has_nonzero_usage(item) for item in value)
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if hasattr(value, "__dict__"):
        return _has_nonzero_usage(vars(value))
    return False


def _required_non_negative_int(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError("Provider usage must contain non-negative integer token counts")
    return value


def _optional_non_negative_int(value: Any) -> int:
    # Call sites provide zero only when a field is genuinely absent. An explicit null
    # is malformed/unknown usage and must not be silently converted into free tokens.
    return _required_non_negative_int(value)


def _optional_string(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None

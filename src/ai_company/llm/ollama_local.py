from __future__ import annotations

from collections.abc import Mapping
import re
from typing import Any, Callable

from .contracts import GenerationRequest, GenerationResponse, ProviderError, TokenUsage


_OLLAMA_BASE_URL = "http://127.0.0.1:11434/v1"
_OLLAMA_DUMMY_API_KEY = "ollama-local-no-secret"
_MODEL_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$")


def _field(value: Any, name: str) -> Any:
    if isinstance(value, Mapping):
        return value.get(name)
    return getattr(value, name, None)


def _normalize_local_usage(usage: Any) -> TokenUsage:
    if usage is None or (not isinstance(usage, Mapping) and not hasattr(usage, "__dict__")):
        raise ValueError("Local model response omitted inspectable usage statistics.")

    fields = {}
    for name in ("prompt_tokens", "completion_tokens", "total_tokens"):
        value = _field(usage, name)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"Local model usage field {name} must be a non-negative integer.")
        fields[name] = value

    if fields["total_tokens"] != fields["prompt_tokens"] + fields["completion_tokens"]:
        raise ValueError("Local model usage totals are inconsistent.")

    return TokenUsage(
        input_tokens=fields["prompt_tokens"],
        output_tokens=fields["completion_tokens"],
        total_tokens=fields["total_tokens"],
    )


class OllamaLocalProvider:
    """Text-only Ollama adapter pinned to a loopback-only local HTTP endpoint.

    This adapter is deliberately separate from billable cloud-provider routing.
    It accepts no configurable base URL, does not use environment HTTP proxies,
    disables redirects and retries, and has no cloud fallback. It is not wired
    into the business council or worker by default.
    """

    provider_name = "ollama_local"
    base_url = _OLLAMA_BASE_URL

    def __init__(
        self,
        model: str,
        timeout_seconds: int = 180,
        *,
        client: Any | None = None,
        client_factory: Callable[..., Any] | None = None,
    ) -> None:
        if (
            not isinstance(model, str)
            or not _MODEL_ID.fullmatch(model)
            or model.lower().endswith(":cloud")
        ):
            raise ValueError("model must be a bounded local Ollama model identifier, not a cloud model.")
        if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, int):
            raise ValueError("timeout_seconds must be an integer.")
        if not 10 <= timeout_seconds <= 300:
            raise ValueError("timeout_seconds must be between 10 and 300 seconds.")
        if client is not None and client_factory is not None:
            raise ValueError("Provide either client or client_factory, not both.")

        self.configured_model = model
        self._timeout_seconds = timeout_seconds
        self._client = client
        self._client_factory = client_factory
        self._http_client: Any | None = None

    async def generate(self, request: GenerationRequest) -> GenerationResponse:
        if not isinstance(request, GenerationRequest):
            raise TypeError("request must be a GenerationRequest.")
        if request.model is not None and request.model != self.configured_model:
            raise ProviderError(self.provider_name, "model_not_allowlisted")
        if request.reasoning_effort is not None:
            raise ProviderError(self.provider_name, "reasoning_effort_not_supported")

        try:
            client = await self._get_client()
            response = await client.chat.completions.create(
                model=self.configured_model,
                messages=[
                    {"role": "system", "content": request.system_prompt},
                    {"role": "user", "content": request.user_prompt},
                ],
                max_tokens=request.max_output_tokens,
                stream=False,
            )
        except ProviderError:
            raise
        except Exception as exc:
            raise ProviderError(
                self.provider_name,
                "local_request_failed",
                error_type=type(exc).__name__,
            ) from None

        try:
            actual_model = getattr(response, "model", None)
            if actual_model != self.configured_model:
                raise ProviderError(self.provider_name, "response_model_mismatch")
            choices = response.choices
            if not choices:
                raise ProviderError(self.provider_name, "empty_provider_response")
            text = choices[0].message.content
            if not isinstance(text, str) or not text.strip():
                raise ProviderError(self.provider_name, "empty_provider_message")
            usage = _normalize_local_usage(response.usage)
        except ProviderError:
            raise
        except Exception as exc:
            raise ProviderError(
                self.provider_name,
                "usage_or_response_invalid",
                error_type=type(exc).__name__,
            ) from None

        request_id = getattr(response, "id", None)
        if not isinstance(request_id, str) or not request_id:
            request_id = None
        return GenerationResponse(
            provider=self.provider_name,
            model=self.configured_model,
            text=text,
            usage=usage,
            request_id=request_id,
        )

    async def _get_client(self) -> Any:
        if self._client is not None:
            return self._client

        try:
            import httpx
            from openai import AsyncOpenAI
        except ImportError as exc:
            raise ProviderError(
                self.provider_name,
                "local_client_dependency_missing",
                error_type=type(exc).__name__,
            ) from None

        # Ignore HTTP_PROXY/HTTPS_PROXY and do not follow any server redirect.
        # This prevents local prompts from being sent to an environment proxy.
        self._http_client = httpx.AsyncClient(
            trust_env=False,
            follow_redirects=False,
            timeout=self._timeout_seconds,
        )
        try:
            if self._client_factory is not None:
                self._client = self._client_factory(
                    api_key=_OLLAMA_DUMMY_API_KEY,
                    base_url=self.base_url,
                    timeout=self._timeout_seconds,
                    max_retries=0,
                    http_client=self._http_client,
                )
            else:
                self._client = AsyncOpenAI(
                    api_key=_OLLAMA_DUMMY_API_KEY,
                    base_url=self.base_url,
                    timeout=self._timeout_seconds,
                    max_retries=0,
                    http_client=self._http_client,
                )
        except Exception:
            http_client = self._http_client
            self._http_client = None
            try:
                await http_client.aclose()
            except Exception:
                pass
            raise
        return self._client

    async def close(self) -> None:
        client = self._client
        http_client = self._http_client
        self._client = None
        self._http_client = None

        close_error: Exception | None = None
        close = getattr(client, "close", None)
        if callable(close):
            try:
                await close()
            except Exception as exc:
                close_error = exc

        # Close the transport explicitly as well. This is idempotent for the
        # OpenAI SDK-owned transport and also covers injected client factories.
        if http_client is not None:
            try:
                await http_client.aclose()
            except Exception as exc:
                if close_error is None:
                    close_error = exc

        if close_error is not None:
            raise ProviderError(
                self.provider_name,
                "client_close_failed",
                error_type=type(close_error).__name__,
            ) from None

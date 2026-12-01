from __future__ import annotations

from collections.abc import Mapping
import inspect
import re
from typing import Any, Callable

from .contracts import GenerationRequest, GenerationResponse, ProviderError, TokenUsage


_OLLAMA_CHAT_URL = "http://127.0.0.1:11434/api/chat"
_MODEL_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$")


def _normalize_local_usage(payload: Any) -> TokenUsage:
    if not isinstance(payload, Mapping):
        raise ValueError("Local model response must be a JSON object.")

    prompt_tokens = payload.get("prompt_eval_count")
    completion_tokens = payload.get("eval_count")

    for name, value in (
        ("prompt_eval_count", prompt_tokens),
        ("eval_count", completion_tokens),
    ):
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"Local model usage field {name} must be a non-negative integer.")

    return TokenUsage(
        input_tokens=prompt_tokens,
        output_tokens=completion_tokens,
        total_tokens=prompt_tokens + completion_tokens,
    )


class OllamaLocalProvider:
    """Text-only Ollama adapter pinned to a loopback-only native chat endpoint.

    This adapter is deliberately separate from billable cloud-provider routing.
    It accepts no configurable URL, ignores environment HTTP proxies, disables
    redirects and retries, explicitly disables model thinking, and has no cloud
    fallback. It is not wired into the business council or worker by default.
    """

    provider_name = "ollama_local"
    endpoint = _OLLAMA_CHAT_URL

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

    async def generate(self, request: GenerationRequest) -> GenerationResponse:
        if not isinstance(request, GenerationRequest):
            raise TypeError("request must be a GenerationRequest.")
        if request.model is not None and request.model != self.configured_model:
            raise ProviderError(self.provider_name, "model_not_allowlisted")
        if request.reasoning_effort is not None:
            raise ProviderError(self.provider_name, "reasoning_effort_not_supported")

        payload = {
            "model": self.configured_model,
            "messages": [
                {"role": "system", "content": request.system_prompt},
                {"role": "user", "content": request.user_prompt},
            ],
            "stream": False,
            "think": False,
            "options": {"num_ctx": 4096, "num_predict": request.max_output_tokens},
        }

        try:
            client = await self._get_client()
            response = await client.post(self.endpoint, json=payload)
            response.raise_for_status()
            body = response.json()
        except ProviderError:
            raise
        except Exception as exc:
            raise ProviderError(
                self.provider_name,
                "local_request_failed",
                error_type=type(exc).__name__,
            ) from None

        try:
            if not isinstance(body, Mapping):
                raise ValueError("Local model response must be a JSON object.")

            actual_model = body.get("model")
            if actual_model != self.configured_model:
                raise ProviderError(self.provider_name, "response_model_mismatch")

            if body.get("done") is not True:
                raise ProviderError(self.provider_name, "incomplete_provider_response")

            message = body.get("message")
            if not isinstance(message, Mapping):
                raise ValueError("Local model response omitted its message object.")

            # Ollama keeps reasoning separate in message.thinking. It is never
            # returned to callers; only the final assistant content is exposed.
            text = message.get("content")
            if not isinstance(text, str) or not text.strip():
                raise ProviderError(self.provider_name, "empty_provider_message")

            tool_calls = message.get("tool_calls")
            if tool_calls:
                raise ProviderError(self.provider_name, "unexpected_tool_calls")

            usage = _normalize_local_usage(body)
        except ProviderError:
            raise
        except Exception as exc:
            raise ProviderError(
                self.provider_name,
                "usage_or_response_invalid",
                error_type=type(exc).__name__,
            ) from None

        request_id = body.get("id")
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
        except ImportError as exc:
            raise ProviderError(
                self.provider_name,
                "local_client_dependency_missing",
                error_type=type(exc).__name__,
            ) from None

        try:
            if self._client_factory is not None:
                self._client = self._client_factory(
                    trust_env=False,
                    follow_redirects=False,
                    timeout=self._timeout_seconds,
                )
            else:
                self._client = httpx.AsyncClient(
                    trust_env=False,
                    follow_redirects=False,
                    timeout=self._timeout_seconds,
                )
        except Exception as exc:
            raise ProviderError(
                self.provider_name,
                "local_client_initialization_failed",
                error_type=type(exc).__name__,
            ) from None
        return self._client

    async def close(self) -> None:
        client = self._client
        self._client = None
        if client is None:
            return

        close = getattr(client, "aclose", None)
        if not callable(close):
            close = getattr(client, "close", None)
        if not callable(close):
            return

        try:
            result = close()
            if inspect.isawaitable(result):
                await result
        except Exception as exc:
            raise ProviderError(
                self.provider_name,
                "client_close_failed",
                error_type=type(exc).__name__,
            ) from None

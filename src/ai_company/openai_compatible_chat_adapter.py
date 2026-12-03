from __future__ import annotations

import hashlib
import hmac
import inspect
import json
import re
from typing import Any, Callable

from .openai_responses_adapter import (
    OpenAIResponsesResult,
    ProviderAdapterError,
    ProviderAttemptPermit,
    _bounded_tokens,
    _consume_permit,
    _read_field,
)
from .provider_dispatch_executor import ProviderCredentialLease, is_broker_issued_lease
from .provider_dispatch_intent import PROVIDER_MODEL_INSTRUCTIONS


_PROVIDER_BASE_URLS = {
    "deepseek": "https://api.deepseek.com",
    "groq": "https://api.groq.com/openai/v1",
}
_RESPONSE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{7,199}$")
_MAX_OUTPUT_CHARS = 200_000


def _default_chat_client_factory(
    *,
    api_key: str,
    base_url: str,
    timeout: float,
    max_retries: int,
) -> Any:
    try:
        from openai import AsyncOpenAI
    except ImportError:
        raise ProviderAdapterError(
            "The OpenAI-compatible Python SDK is unavailable; no provider request was sent."
        ) from None
    return AsyncOpenAI(
        api_key=api_key,
        base_url=base_url,
        timeout=timeout,
        max_retries=max_retries,
    )


class OpenAICompatibleChatCompletionsAdapter:
    """One-shot, tool-free DeepSeek/Groq Chat Completions adapter.

    The provider is selected from a fixed allowlist, never from a caller-supplied URL.
    The exact request body is bound into the owner-approved reservation fingerprint.
    Network execution is disabled by default; retries, streaming and tool calls are rejected.
    """

    def __init__(
        self,
        *,
        provider_name: str,
        network_enabled: bool = False,
        timeout_seconds: float = 45.0,
        client_factory: Callable[..., Any] | None = None,
    ) -> None:
        if provider_name not in _PROVIDER_BASE_URLS:
            raise ValueError("provider_name must be deepseek or groq.")
        if not isinstance(network_enabled, bool):
            raise TypeError("network_enabled must be a boolean.")
        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not 5 <= timeout_seconds <= 120
        ):
            raise ValueError("timeout_seconds must be between 5 and 120.")
        if client_factory is not None and not callable(client_factory):
            raise TypeError("client_factory must be callable.")
        self.provider_name = provider_name
        self.base_url = _PROVIDER_BASE_URLS[provider_name]
        self.network_enabled = network_enabled
        self.timeout_seconds = float(timeout_seconds)
        self.client_factory = client_factory or _default_chat_client_factory

    def _validate_request(self, lease: ProviderCredentialLease) -> dict[str, Any]:
        if not is_broker_issued_lease(lease):
            raise ProviderAdapterError("The adapter requires a broker-issued credential lease.")
        if lease.provider_name != self.provider_name:
            raise ProviderAdapterError("The adapter provider does not match the credential lease.")
        raw = lease.model_input_json
        if not isinstance(raw, str) or len(raw.encode("utf-8")) > 24_000:
            raise ProviderAdapterError("The approved model input envelope is missing or oversized.")
        digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
        if not hmac.compare_digest(digest, lease.model_input_sha256):
            raise ProviderAdapterError("The model input no longer matches the owner-approved fingerprint.")
        try:
            envelope = json.loads(raw)
        except (TypeError, ValueError):
            raise ProviderAdapterError("The approved Chat Completions envelope is not valid JSON.") from None
        if not isinstance(envelope, dict) or set(envelope) != {"provider_name", "request_body"}:
            raise ProviderAdapterError("The approved Chat Completions envelope has an unsupported shape.")
        if envelope["provider_name"] != self.provider_name:
            raise ProviderAdapterError("The approved envelope provider does not match this adapter.")
        body = envelope["request_body"]
        output_limit_field = (
            "max_completion_tokens" if self.provider_name == "groq" else "max_tokens"
        )
        expected_body_fields = {
            "model", "messages", output_limit_field, "n", "stream"
        }
        if not isinstance(body, dict) or set(body) != expected_body_fields:
            raise ProviderAdapterError("The approved Chat Completions request body has an unsupported shape.")
        output_limit = body[output_limit_field]
        if (
            body["model"] != lease.model_name
            or isinstance(output_limit, bool)
            or not isinstance(output_limit, int)
            or output_limit != lease.requested_output_tokens
            or isinstance(body["n"], bool)
            or body["n"] != 1
            or body["stream"] is not False
        ):
            raise ProviderAdapterError("The approved request fields do not match the credential lease.")
        messages = body["messages"]
        if not isinstance(messages, list) or len(messages) != 2:
            raise ProviderAdapterError("The approved request must contain exactly system and user messages.")
        expected = (
            ("system", PROVIDER_MODEL_INSTRUCTIONS),
            ("user", None),
        )
        for message, (role, expected_content) in zip(messages, expected, strict=True):
            if not isinstance(message, dict) or set(message) != {"role", "content"}:
                raise ProviderAdapterError("The approved message shape is invalid.")
            if message["role"] != role or not isinstance(message["content"], str):
                raise ProviderAdapterError("The approved message role or content is invalid.")
            if expected_content is not None and message["content"] != expected_content:
                raise ProviderAdapterError("The approved system instruction does not match the reviewed contract.")
        try:
            input_data = json.loads(messages[1]["content"])
        except (TypeError, ValueError):
            raise ProviderAdapterError("The exact approved model input is not valid JSON.") from None
        if not isinstance(input_data, dict):
            raise ProviderAdapterError("The exact approved model input must be a JSON object.")
        return body

    async def execute(self, permit: ProviderAttemptPermit) -> OpenAIResponsesResult:
        if not self.network_enabled:
            raise ProviderAdapterError(
                f"{self.provider_name} network execution is disabled. No provider request was sent."
            )
        if not _consume_permit(permit):
            raise ProviderAdapterError(
                "The adapter requires an unused one-time provider-attempt permit."
            )
        lease = permit.lease
        body = self._validate_request(lease)
        client = None
        response = None
        try:
            client = self.client_factory(
                api_key=lease.api_key,
                base_url=self.base_url,
                timeout=self.timeout_seconds,
                max_retries=0,
            )
            chat = getattr(client, "chat", None)
            completions = getattr(chat, "completions", None)
            create = getattr(completions, "create", None)
            if not callable(create):
                raise ProviderAdapterError("The configured client has no Chat Completions API.")
            response = await create(**body)
        except ProviderAdapterError:
            raise
        except Exception:
            raise ProviderAdapterError(
                f"The {self.provider_name} request failed or timed out; provider outcome is uncertain. Do not retry."
            ) from None
        finally:
            if client is not None:
                close = getattr(client, "close", None)
                if callable(close):
                    try:
                        closed = close()
                        if inspect.isawaitable(closed):
                            await closed
                    except Exception:
                        pass

        response_id = _read_field(response, "id")
        response_model = _read_field(response, "model")
        choices = _read_field(response, "choices")
        if not isinstance(response_id, str) or not _RESPONSE_ID.fullmatch(response_id):
            raise ProviderAdapterError(f"{self.provider_name} returned an invalid response identifier.")
        if response_model != lease.model_name:
            raise ProviderAdapterError(f"{self.provider_name} returned an unexpected model identifier.")
        if not isinstance(choices, (list, tuple)) or len(choices) != 1:
            raise ProviderAdapterError(
                f"{self.provider_name} must return exactly one Chat Completions choice."
            )

        choice = choices[0]
        finish_reason = _read_field(choice, "finish_reason")
        message = _read_field(choice, "message")
        if finish_reason != "stop":
            raise ProviderAdapterError(
                f"{self.provider_name} returned a non-final or unsupported finish reason; reconcile without retry."
            )
        if _read_field(message, "role") != "assistant":
            raise ProviderAdapterError(f"{self.provider_name} returned an invalid assistant message.")
        output_text = _read_field(message, "content")
        if (
            not isinstance(output_text, str)
            or not output_text.strip()
            or len(output_text) > _MAX_OUTPUT_CHARS
        ):
            raise ProviderAdapterError(f"{self.provider_name} returned empty or oversized output text.")
        if (
            _read_field(message, "tool_calls") not in (None, [])
            or _read_field(message, "function_call") is not None
            or _read_field(message, "refusal") not in (None, "")
        ):
            raise ProviderAdapterError(
                f"{self.provider_name} returned a tool call or refusal outside the approved text-only contract."
            )

        usage = _read_field(response, "usage")
        input_tokens = _bounded_tokens(_read_field(usage, "prompt_tokens"), "input")
        output_tokens = _bounded_tokens(_read_field(usage, "completion_tokens"), "output")
        total_tokens = _bounded_tokens(_read_field(usage, "total_tokens"), "total")
        if total_tokens != input_tokens + output_tokens:
            raise ProviderAdapterError(f"{self.provider_name} total token usage does not reconcile.")

        input_details = _read_field(usage, "prompt_tokens_details")
        if self.provider_name == "deepseek":
            cache_hit = _bounded_tokens(
                _read_field(usage, "prompt_cache_hit_tokens"), "prompt cache hit"
            )
            cache_miss = _bounded_tokens(
                _read_field(usage, "prompt_cache_miss_tokens"), "prompt cache miss"
            )
            if cache_hit + cache_miss != input_tokens:
                raise ProviderAdapterError("DeepSeek cache hit/miss usage does not equal prompt_tokens.")
            if input_details is not None:
                reported_cached = _read_field(input_details, "cached_tokens")
                if reported_cached is not None and _bounded_tokens(
                    reported_cached, "cached input"
                ) != cache_hit:
                    raise ProviderAdapterError("DeepSeek cached_tokens does not match prompt_cache_hit_tokens.")
            server_tool_use = _read_field(usage, "server_tool_use")
            if server_tool_use is not None:
                for name in ("tool_search", "tool_fetch", "tool_image_search"):
                    value = _read_field(server_tool_use, name)
                    if value is not None and _bounded_tokens(value, name) != 0:
                        raise ProviderAdapterError(
                            "DeepSeek server-side tool usage is not included in this text-only price schedule."
                        )
            cached_input_tokens = cache_hit
        else:
            cached_value = (
                _read_field(input_details, "cached_tokens")
                if input_details is not None
                else 0
            )
            cached_input_tokens = _bounded_tokens(
                0 if cached_value is None else cached_value, "cached input"
            )
            usage_breakdown = _read_field(usage, "usage_breakdown")
            if usage_breakdown not in (None, [], {}):
                raise ProviderAdapterError(
                    "Groq returned compound-model usage that cannot be reconciled to this single-model schedule."
                )

        if cached_input_tokens > input_tokens:
            raise ProviderAdapterError(f"{self.provider_name} cached input usage exceeds total input usage.")
        completion_details = _read_field(usage, "completion_tokens_details")
        if completion_details is not None:
            for name in ("reasoning_tokens", "safety_tokens"):
                value = _read_field(completion_details, name)
                if value is not None and _bounded_tokens(value, name) > output_tokens:
                    raise ProviderAdapterError(
                        f"{self.provider_name} completion detail exceeds total completion usage."
                    )
        if input_tokens > lease.requested_input_tokens:
            raise ProviderAdapterError(f"{self.provider_name} input usage exceeded the approved token ceiling.")
        if output_tokens > lease.requested_output_tokens:
            raise ProviderAdapterError(f"{self.provider_name} output usage exceeded the approved token ceiling.")

        return OpenAIResponsesResult(
            response_id=response_id,
            model=lease.model_name,
            output_text=output_text,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cached_input_tokens=cached_input_tokens,
            cache_write_30m_tokens=0,
            cache_write_12h_tokens=0,
        )

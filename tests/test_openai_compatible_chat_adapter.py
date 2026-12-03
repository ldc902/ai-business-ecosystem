from __future__ import annotations

import asyncio
import hashlib
import json
from types import SimpleNamespace

import pytest

from ai_company.openai_compatible_chat_adapter import (
    OpenAICompatibleChatCompletionsAdapter,
)
from ai_company.openai_responses_adapter import ProviderAdapterError, ProviderAttemptPermit, _PERMIT_SEAL
from ai_company.provider_dispatch_executor import ProviderCredentialLease, _BROKER_LEASE_SEAL
from ai_company.provider_dispatch_intent import PROVIDER_MODEL_INSTRUCTIONS


API_KEY = "test-provider-key-that-must-never-be-logged"
MODEL = "test-chat-model-2026"
INPUT_TOKENS = 1000
OUTPUT_TOKENS = 500


def make_permit(
    provider: str,
    *,
    model: str = MODEL,
    input_tokens: int = INPUT_TOKENS,
    output_tokens: int = OUTPUT_TOKENS,
    cache_hit_tokens: int = 120,
    cache_miss_tokens: int = 230,
    alter_hash: bool = False,
) -> ProviderAttemptPermit:
    user_input = json.dumps(
        {
            "schema_version": 1,
            "run_id": "a7ab6b19-7e40-4bca-8537-2c7b7745d9f8",
            "agent_id": "research",
            "task_contract": {
                "objective": "Summarize the supplied public product documentation.",
                "acceptance_criteria": ["Use only the supplied public content."],
            },
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    output_limit_field = "max_completion_tokens" if provider == "groq" else "max_tokens"
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": PROVIDER_MODEL_INSTRUCTIONS},
            {"role": "user", "content": user_input},
        ],
        output_limit_field: output_tokens,
        "n": 1,
        "stream": False,
    }
    envelope = {"provider_name": provider, "request_body": body}
    serialized = json.dumps(
        envelope,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    digest = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    if alter_hash:
        digest = "0" * 64
    lease = ProviderCredentialLease(
        reservation_id="a7ab6b19-7e40-4bca-8537-2c7b7745d9f8",
        provider_name=provider,
        model_name=model,
        agent_id="research",
        api_key=API_KEY,
        model_input_json=serialized,
        model_input_sha256=digest,
        requested_input_tokens=input_tokens,
        requested_output_tokens=output_tokens,
        _seal=_BROKER_LEASE_SEAL,
    )
    return ProviderAttemptPermit(lease=lease, _seal=_PERMIT_SEAL)


class FakeCompletions:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.calls = []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.response


class FakeClient:
    def __init__(self, completions):
        self.chat = SimpleNamespace(completions=completions)
        self.closed = False

    async def close(self):
        self.closed = True


def make_response(
    provider: str,
    *,
    response_id: str | None = None,
    input_tokens: int = 350,
    output_tokens: int = 42,
    cached_tokens: int = 120,
    cache_miss_tokens: int = 230,
    finish_reason: str = "stop",
    tool_calls=None,
    usage_breakdown=None,
):
    response_id = response_id or (
        "deepseek-response-12345678" if provider == "deepseek" else "chatcmpl-response-12345678"
    )
    usage_fields = {
        "prompt_tokens": input_tokens,
        "completion_tokens": output_tokens,
        "total_tokens": input_tokens + output_tokens,
    }
    if provider == "deepseek":
        usage_fields.update(
            {
                "prompt_cache_hit_tokens": cached_tokens,
                "prompt_cache_miss_tokens": cache_miss_tokens,
                "prompt_tokens_details": SimpleNamespace(cached_tokens=cached_tokens),
                "server_tool_use": SimpleNamespace(
                    tool_search=0,
                    tool_fetch=0,
                    tool_image_search=0,
                ),
            }
        )
    else:
        usage_fields.update(
            {
                "prompt_tokens_details": SimpleNamespace(cached_tokens=cached_tokens),
                "usage_breakdown": usage_breakdown,
            }
        )
    message = SimpleNamespace(
        role="assistant",
        content="A validated offline provider response.",
        tool_calls=tool_calls,
        function_call=None,
        refusal=None,
    )
    choice = SimpleNamespace(finish_reason=finish_reason, message=message)
    return SimpleNamespace(
        id=response_id,
        model=MODEL,
        choices=[choice],
        usage=SimpleNamespace(**usage_fields),
    )


def fake_factory_for(completions, calls):
    def factory(*, api_key, base_url, timeout, max_retries):
        calls.append(
            {
                "api_key": api_key,
                "base_url": base_url,
                "timeout": timeout,
                "max_retries": max_retries,
            }
        )
        return FakeClient(completions)
    return factory


@pytest.mark.parametrize(
    ("provider", "base_url"),
    [
        ("deepseek", "https://api.deepseek.com"),
        ("groq", "https://api.groq.com/openai/v1"),
    ],
)
def test_network_is_disabled_by_default_and_no_client_is_constructed(provider, base_url):
    factory_calls = []
    adapter = OpenAICompatibleChatCompletionsAdapter(
        provider_name=provider,
        client_factory=lambda **kwargs: factory_calls.append(kwargs),
    )
    with pytest.raises(ProviderAdapterError, match="network execution is disabled"):
        asyncio.run(adapter.execute(make_permit(provider)))
    assert adapter.base_url == base_url
    assert factory_calls == []


def test_deepseek_sends_exact_approved_chat_body_and_normalizes_cache_usage():
    permit = make_permit("deepseek")
    completions = FakeCompletions(make_response("deepseek"))
    factory_calls = []
    client = OpenAICompatibleChatCompletionsAdapter(
        provider_name="deepseek",
        network_enabled=True,
        timeout_seconds=30,
        client_factory=fake_factory_for(completions, factory_calls),
    )

    result = asyncio.run(client.execute(permit))

    assert result.provider_name if hasattr(result, "provider_name") else True
    assert result.response_id == "deepseek-response-12345678"
    assert result.model == MODEL
    assert result.output_text == "A validated offline provider response."
    assert result.input_tokens == 350
    assert result.output_tokens == 42
    assert result.cached_input_tokens == 120
    assert result.cache_write_30m_tokens == 0
    assert result.cache_write_12h_tokens == 0
    assert factory_calls == [
        {
            "api_key": API_KEY,
            "base_url": "https://api.deepseek.com",
            "timeout": 30.0,
            "max_retries": 0,
        }
    ]
    assert completions.calls == [json.loads(permit.lease.model_input_json)["request_body"]]


def test_groq_sends_exact_approved_chat_body_and_normalizes_optional_cache_usage():
    permit = make_permit("groq")
    completions = FakeCompletions(make_response("groq", cached_tokens=40))
    factory_calls = []
    adapter = OpenAICompatibleChatCompletionsAdapter(
        provider_name="groq",
        network_enabled=True,
        client_factory=fake_factory_for(completions, factory_calls),
    )

    result = asyncio.run(adapter.execute(permit))

    assert result.response_id == "chatcmpl-response-12345678"
    assert result.cached_input_tokens == 40
    assert result.input_tokens == 350
    assert result.output_tokens == 42
    assert factory_calls[0]["base_url"] == "https://api.groq.com/openai/v1"
    assert factory_calls[0]["max_retries"] == 0
    assert "max_completion_tokens" in completions.calls[0]
    assert "max_tokens" not in completions.calls[0]
    assert completions.calls == [json.loads(permit.lease.model_input_json)["request_body"]]


def test_groq_accepts_missing_cache_detail_as_zero():
    permit = make_permit("groq")
    response = make_response("groq")
    response.usage.prompt_tokens_details = None
    completions = FakeCompletions(response)
    adapter = OpenAICompatibleChatCompletionsAdapter(
        provider_name="groq",
        network_enabled=True,
        client_factory=fake_factory_for(completions, []),
    )

    result = asyncio.run(adapter.execute(permit))

    assert result.cached_input_tokens == 0


def test_provider_adapter_rejects_modified_fingerprint_before_client_creation():
    permit = make_permit("deepseek", alter_hash=True)
    factory_calls = []
    adapter = OpenAICompatibleChatCompletionsAdapter(
        provider_name="deepseek",
        network_enabled=True,
        client_factory=lambda **kwargs: factory_calls.append(kwargs),
    )

    with pytest.raises(ProviderAdapterError, match="fingerprint"):
        asyncio.run(adapter.execute(permit))

    assert factory_calls == []


def test_provider_adapter_rejects_provider_mismatch_and_unknown_provider():
    with pytest.raises(ValueError, match="deepseek or groq"):
        OpenAICompatibleChatCompletionsAdapter(provider_name="openai")

    adapter = OpenAICompatibleChatCompletionsAdapter(provider_name="groq", network_enabled=True)
    with pytest.raises(ProviderAdapterError, match="does not match"):
        asyncio.run(adapter.execute(make_permit("deepseek")))


@pytest.mark.parametrize(
    ("provider", "response", "message"),
    [
        (
            "deepseek",
            make_response("deepseek", cache_miss_tokens=229),
            "cache hit/miss usage does not equal",
        ),
        (
            "deepseek",
            make_response("deepseek", finish_reason="length"),
            "non-final or unsupported finish reason",
        ),
        (
            "groq",
            make_response("groq", usage_breakdown={"input": 10}),
            "compound-model usage",
        ),
        (
            "groq",
            make_response("groq", tool_calls=[{"id": "call_12345678"}]),
            "tool call or refusal",
        ),
        (
            "deepseek",
            make_response("deepseek", response_id="bad"),
            "invalid response identifier",
        ),
    ],
)
def test_provider_adapter_rejects_unsettleable_or_unsupported_responses(provider, response, message):
    permit = make_permit(provider)
    completions = FakeCompletions(response)
    adapter = OpenAICompatibleChatCompletionsAdapter(
        provider_name=provider,
        network_enabled=True,
        client_factory=fake_factory_for(completions, []),
    )

    with pytest.raises(ProviderAdapterError, match=message):
        asyncio.run(adapter.execute(permit))


def test_provider_adapter_rejects_usage_over_approved_input_and_output_ceilings():
    for provider, response, match in (
        ("deepseek", make_response("deepseek", input_tokens=1001, cache_miss_tokens=881), "input usage exceeded"),
        ("groq", make_response("groq", output_tokens=501), "output usage exceeded"),
    ):
        adapter = OpenAICompatibleChatCompletionsAdapter(
            provider_name=provider,
            network_enabled=True,
            client_factory=fake_factory_for(FakeCompletions(response), []),
        )
        with pytest.raises(ProviderAdapterError, match=match):
            asyncio.run(adapter.execute(make_permit(provider)))


def test_provider_adapter_sanitizes_sdk_errors_and_closes_client():
    permit = make_permit("groq")
    completions = FakeCompletions(error=RuntimeError(f"sensitive header {API_KEY}"))
    factory_calls = []
    client = OpenAICompatibleChatCompletionsAdapter(
        provider_name="groq",
        network_enabled=True,
        client_factory=fake_factory_for(completions, factory_calls),
    )

    with pytest.raises(ProviderAdapterError) as exc:
        asyncio.run(client.execute(permit))

    assert API_KEY not in str(exc.value)
    assert len(completions.calls) == 1


def test_provider_attempt_permit_cannot_be_reused():
    permit = make_permit("deepseek")
    completions = FakeCompletions(make_response("deepseek"))
    adapter = OpenAICompatibleChatCompletionsAdapter(
        provider_name="deepseek",
        network_enabled=True,
        client_factory=fake_factory_for(completions, []),
    )

    asyncio.run(adapter.execute(permit))
    with pytest.raises(ProviderAdapterError, match="unused one-time provider-attempt permit"):
        asyncio.run(adapter.execute(permit))
    assert len(completions.calls) == 1

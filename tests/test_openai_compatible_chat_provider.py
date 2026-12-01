from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from ai_company.config import ProviderConfig
from ai_company.llm.contracts import GenerationRequest, ProviderError
from ai_company.providers import OpenAICompatibleChatProvider


_ENDPOINTS = {
    "openai": ("https://api.openai.com/v1", "max_completion_tokens"),
    "deepseek": ("https://api.deepseek.com", "max_tokens"),
    "groq": ("https://api.groq.com/openai/v1", "max_completion_tokens"),
}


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
    def __init__(self, response=None, error=None):
        self.chat = SimpleNamespace(completions=FakeCompletions(response, error))
        self.closed = False

    async def close(self):
        self.closed = True


def config(provider, *, api_key="test-provider-key", model="test-model", base_url=None):
    default_url, _ = _ENDPOINTS[provider]
    return ProviderConfig(
        name=provider,
        base_url=base_url or default_url,
        api_key=api_key,
        model=model,
    )


def usage(provider):
    common = {
        "prompt_tokens": 100,
        "completion_tokens": 20,
        "total_tokens": 120,
        "completion_tokens_details": {"reasoning_tokens": 3},
    }
    if provider == "deepseek":
        return {
            **common,
            "prompt_cache_hit_tokens": 30,
            "prompt_cache_miss_tokens": 70,
            "prompt_tokens_details": {"cached_tokens": 30},
        }
    return {
        **common,
        "prompt_tokens_details": {"cached_tokens": 30},
    }


_USAGE_UNSET = object()


def response(
    provider,
    *,
    model="test-model",
    text="provider answer",
    usage_override=_USAGE_UNSET,
    service_tier="default",
):
    return SimpleNamespace(
        id=f"{provider}-request-001",
        model=model,
        service_tier=service_tier,
        choices=[SimpleNamespace(message=SimpleNamespace(content=text))],
        usage=usage(provider) if usage_override is _USAGE_UNSET else usage_override,
    )


def request(**overrides):
    values = {
        "system_prompt": "You are a bounded specialist.",
        "user_prompt": "Review this synthetic task.",
        "max_output_tokens": 384,
    }
    values.update(overrides)
    return GenerationRequest(**values)


@pytest.mark.parametrize(
    ("provider", "token_field"),
    [(provider, details[1]) for provider, details in _ENDPOINTS.items()],
)
def test_provider_adapter_uses_exact_endpoint_model_and_provider_token_parameter(
    provider, token_field
):
    client = FakeClient(response(provider))
    factory_calls = []

    def client_factory(**kwargs):
        factory_calls.append(kwargs)
        return client

    adapter = OpenAICompatibleChatProvider(
        config(provider),
        timeout_seconds=30,
        client_factory=client_factory,
    )

    result = asyncio.run(adapter.generate(request()))

    assert result.provider == provider
    assert result.model == "test-model"
    assert result.text == "provider answer"
    assert result.request_id == f"{provider}-request-001"
    assert result.usage.input_tokens == 100
    assert result.usage.output_tokens == 20
    assert result.usage.total_tokens == 120
    assert result.usage.cached_input_tokens == 30

    assert factory_calls == [
        {
            "api_key": "test-provider-key",
            "base_url": _ENDPOINTS[provider][0],
            "timeout": 30,
            "max_retries": 0,
        }
    ]
    sent = client.chat.completions.calls[0]
    assert sent["model"] == "test-model"
    assert sent["messages"] == [
        {"role": "system", "content": "You are a bounded specialist."},
        {"role": "user", "content": "Review this synthetic task."},
    ]
    assert sent[token_field] == 384
    assert "reasoning_effort" not in sent
    assert "stream" not in sent
    assert "tools" not in sent


@pytest.mark.parametrize(
    ("provider", "base_url"),
    [
        ("openai", "https://attacker.example/v1"),
        ("openai", "http://api.openai.com/v1"),
        ("openai", "https://api.openai.com:8443/v1"),
        ("openai", "https://user:pass@api.openai.com/v1"),
        ("openai", "https://api.openai.com/v1?redirect=attacker"),
        ("openai", "https://api.openai.com/v1#fragment"),
        ("deepseek", "https://attacker.example"),
        ("deepseek", "https://api.deepseek.com/v1"),
        ("deepseek", "https://api.deepseek.com:8443"),
        ("groq", "https://api.groq.com.evil.example/openai/v1"),
        ("groq", "https://api.groq.com/v2"),
    ],
)
def test_provider_credentials_cannot_be_sent_to_unapproved_base_urls(provider, base_url):
    with pytest.raises(ValueError, match="approved HTTPS endpoint"):
        OpenAICompatibleChatProvider(config(provider, base_url=base_url))


def test_unknown_provider_and_invalid_timeout_are_rejected():
    with pytest.raises(ValueError, match="does not support"):
        OpenAICompatibleChatProvider(
            ProviderConfig(
                name="meta",
                base_url="https://api.meta.example",
                api_key="test-key",
                model="test-model",
            )
        )
    with pytest.raises(ValueError, match="timeout_seconds"):
        OpenAICompatibleChatProvider(config("groq"), timeout_seconds=True)


def test_unconfigured_provider_fails_before_injected_client_is_called():
    client = FakeClient(response("groq"))
    adapter = OpenAICompatibleChatProvider(config("groq", api_key=""), client=client)

    with pytest.raises(ProviderError) as exc:
        asyncio.run(adapter.generate(request()))

    assert exc.value.code == "provider_not_configured"
    assert client.chat.completions.calls == []


def test_model_override_cannot_escape_configured_model():
    client = FakeClient(response("deepseek"))
    adapter = OpenAICompatibleChatProvider(config("deepseek"), client=client)

    with pytest.raises(ProviderError) as exc:
        asyncio.run(adapter.generate(request(model="unapproved-model")))

    assert exc.value.code == "model_not_allowlisted"
    assert client.chat.completions.calls == []


def test_response_model_mismatch_is_rejected():
    client = FakeClient(response("groq", model="different-model"))
    adapter = OpenAICompatibleChatProvider(config("groq"), client=client)

    with pytest.raises(ProviderError) as exc:
        asyncio.run(adapter.generate(request()))

    assert exc.value.code == "response_model_mismatch"


@pytest.mark.parametrize(
    "bad_usage",
    [
        None,
        {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 999},
        {
            "prompt_tokens": 100,
            "completion_tokens": 20,
            "total_tokens": 120,
            "prompt_tokens_details": {"audio_tokens": 10},
        },
    ],
)
def test_missing_or_unpriced_usage_is_rejected(bad_usage, provider="groq"):
    client = FakeClient(response(provider, usage_override=bad_usage))
    adapter = OpenAICompatibleChatProvider(config(provider), client=client)

    with pytest.raises(ProviderError) as exc:
        asyncio.run(adapter.generate(request()))

    assert exc.value.code == "usage_unrecognized"


def test_empty_or_non_text_provider_message_is_rejected():
    for text in ("", None, [{"type": "text", "text": "not-normalized"}]):
        client = FakeClient(response("openai", text=text))
        adapter = OpenAICompatibleChatProvider(config("openai"), client=client)
        with pytest.raises(ProviderError) as exc:
            asyncio.run(adapter.generate(request()))
        assert exc.value.code == "empty_provider_message"


def test_sdk_request_failure_is_sanitized_and_not_retried():
    client = FakeClient(error=RuntimeError("private prompt and provider credential"))
    adapter = OpenAICompatibleChatProvider(config("deepseek"), client=client)

    with pytest.raises(ProviderError) as exc:
        asyncio.run(adapter.generate(request()))

    assert exc.value.code == "request_failed"
    assert exc.value.error_type == "RuntimeError"
    assert "private prompt" not in str(exc.value)
    assert "provider credential" not in str(exc.value)
    assert len(client.chat.completions.calls) == 1


def test_client_close_releases_injected_client():
    client = FakeClient(response("groq"))
    adapter = OpenAICompatibleChatProvider(config("groq"), client=client)

    asyncio.run(adapter.close())

    assert client.closed is True



def test_openai_chat_pins_standard_service_tier_and_validates_the_returned_tier():
    fake = FakeClient(response("openai"))
    provider = OpenAICompatibleChatProvider(config("openai"), client=fake)

    result = asyncio.run(provider.generate(request()))

    assert result.provider == "openai"
    assert fake.chat.completions.calls[0]["service_tier"] == "default"

def test_openai_chat_forwards_explicit_reasoning_effort_when_requested():
    fake = FakeClient(response("openai", model="gpt-6-luna"))
    provider = OpenAICompatibleChatProvider(
        config("openai", model="gpt-6-luna"),
        client=fake,
    )

    result = asyncio.run(
        provider.generate(request(model="gpt-6-luna", reasoning_effort="none"))
    )

    sent = fake.chat.completions.calls[0]
    assert sent["reasoning_effort"] == "none"
    assert sent["service_tier"] == "default"
    assert sent["max_completion_tokens"] == 384
    assert result.model == "gpt-6-luna"


@pytest.mark.parametrize("provider_name", ["deepseek", "groq"])
def test_non_openai_provider_rejects_reasoning_effort_before_dispatch(provider_name):
    fake = FakeClient(response(provider_name))
    provider = OpenAICompatibleChatProvider(config(provider_name), client=fake)

    with pytest.raises(ProviderError) as captured:
        asyncio.run(provider.generate(request(reasoning_effort="none")))

    assert captured.value.code == "reasoning_effort_not_supported"
    assert fake.chat.completions.calls == []


def test_generation_request_rejects_unknown_reasoning_effort():
    with pytest.raises(ValueError, match="reasoning_effort"):
        request(reasoning_effort="turbo")


@pytest.mark.parametrize("actual_tier", ["priority", "flex", "scale", "auto", None])
def test_openai_chat_rejects_a_non_default_or_missing_billing_tier(actual_tier):
    fake = FakeClient(response("openai", service_tier=actual_tier))
    provider = OpenAICompatibleChatProvider(config("openai"), client=fake)

    with pytest.raises(ProviderError) as captured:
        asyncio.run(provider.generate(request()))

    assert captured.value.code == "service_tier_mismatch"
    assert fake.chat.completions.calls[0]["service_tier"] == "default"


def test_openai_chat_rejects_response_without_service_tier_field():
    payload = response("openai")
    del payload.service_tier
    fake = FakeClient(payload)
    provider = OpenAICompatibleChatProvider(config("openai"), client=fake)

    with pytest.raises(ProviderError) as captured:
        asyncio.run(provider.generate(request()))

    assert captured.value.code == "service_tier_mismatch"


def test_deepseek_and_groq_do_not_receive_openai_only_service_tier_parameter():
    for provider_name in ("deepseek", "groq"):
        fake = FakeClient(response(provider_name))
        provider = OpenAICompatibleChatProvider(config(provider_name), client=fake)

        asyncio.run(provider.generate(request()))

        assert "service_tier" not in fake.chat.completions.calls[0]

def test_openai_chat_sends_caller_correlation_id_and_prefers_server_request_id():
    payload = response("openai")
    payload._request_id = "req_openai_http_001"
    client = FakeClient(payload)
    adapter = OpenAICompatibleChatProvider(
        config("openai"),
        client=client,
    )

    result = asyncio.run(
        adapter.generate(
            request(client_request_id="aibiz-correlation-test-001")
        )
    )

    assert client.chat.completions.calls[0]["extra_headers"] == {
        "X-Client-Request-Id": "aibiz-correlation-test-001"
    }
    assert result.request_id == "req_openai_http_001"


def test_groq_prefers_its_vendor_trace_id_over_the_compatibility_response_id():
    payload = response("groq")
    payload.x_groq = {"id": "req_groq_vendor_001"}
    client = FakeClient(payload)
    adapter = OpenAICompatibleChatProvider(
        config("groq"),
        client=client,
    )

    result = asyncio.run(adapter.generate(request()))

    assert result.request_id == "req_groq_vendor_001"
    assert "extra_headers" not in client.chat.completions.calls[0]


@pytest.mark.parametrize("provider", ["deepseek", "groq"])
def test_openai_client_request_id_is_never_sent_to_other_providers(provider):
    client = FakeClient(response(provider))
    adapter = OpenAICompatibleChatProvider(
        config(provider),
        client=client,
    )

    asyncio.run(
        adapter.generate(request(client_request_id="aibiz-must-not-be-forwarded"))
    )

    assert "extra_headers" not in client.chat.completions.calls[0]


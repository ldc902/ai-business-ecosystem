from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from ai_company.llm.contracts import GenerationRequest, ProviderError
from ai_company.llm.ollama_local import OllamaLocalProvider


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


_USAGE_UNSET = object()


def make_response(*, model="qwen3:1.7b", content="local answer", usage=_USAGE_UNSET):
    actual_usage = (
        {
            "prompt_tokens": 80,
            "completion_tokens": 24,
            "total_tokens": 104,
        }
        if usage is _USAGE_UNSET
        else usage
    )
    return SimpleNamespace(
        id="ollama-request-001",
        model=model,
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
        usage=actual_usage,
    )


def make_request(**overrides):
    values = {
        "system_prompt": "You are a local assistant.",
        "user_prompt": "Summarize this synthetic text.",
        "max_output_tokens": 128,
    }
    values.update(overrides)
    return GenerationRequest(**values)


def test_local_adapter_pins_loopback_url_and_sends_no_tools_or_streaming():
    client = FakeClient(make_response())
    factory_calls = []

    def factory(**kwargs):
        factory_calls.append(kwargs)
        return client

    provider = OllamaLocalProvider(
        "qwen3:1.7b",
        timeout_seconds=120,
        client_factory=factory,
    )

    result = asyncio.run(provider.generate(make_request()))

    assert result.provider == "ollama_local"
    assert result.model == "qwen3:1.7b"
    assert result.text == "local answer"
    assert result.request_id == "ollama-request-001"
    assert result.usage.input_tokens == 80
    assert result.usage.output_tokens == 24
    assert result.usage.total_tokens == 104

    assert len(factory_calls) == 1
    args = factory_calls[0]
    assert args["api_key"] == "ollama-local-no-secret"
    assert args["base_url"] == "http://127.0.0.1:11434/v1"
    assert args["timeout"] == 120
    assert args["max_retries"] == 0
    assert args["http_client"]._trust_env is False
    assert args["http_client"].follow_redirects is False

    sent = client.chat.completions.calls[0]
    assert sent == {
        "model": "qwen3:1.7b",
        "messages": [
            {"role": "system", "content": "You are a local assistant."},
            {"role": "user", "content": "Summarize this synthetic text."},
        ],
        "max_tokens": 128,
        "stream": False,
    }


def test_injected_client_avoids_constructing_any_network_client():
    client = FakeClient(make_response())
    provider = OllamaLocalProvider("qwen3:1.7b", client=client)

    result = asyncio.run(provider.generate(make_request()))

    assert result.text == "local answer"
    assert provider._http_client is None


def test_unapproved_model_override_is_rejected_before_dispatch():
    client = FakeClient(make_response())
    provider = OllamaLocalProvider("qwen3:1.7b", client=client)

    with pytest.raises(ProviderError) as captured:
        asyncio.run(provider.generate(make_request(model="another-model")))

    assert captured.value.code == "model_not_allowlisted"
    assert client.chat.completions.calls == []


def test_unknown_reasoning_effort_is_rejected_before_dispatch():
    client = FakeClient(make_response())
    provider = OllamaLocalProvider("qwen3:1.7b", client=client)

    with pytest.raises(ProviderError) as captured:
        asyncio.run(provider.generate(make_request(reasoning_effort="low")))

    assert captured.value.code == "reasoning_effort_not_supported"
    assert client.chat.completions.calls == []


@pytest.mark.parametrize(
    "model",
    ["", "../model", "qwen3:1.7b\nignore", " model", "x" * 129, "gemma4:cloud"],
)
def test_invalid_model_ids_are_rejected(model):
    with pytest.raises(ValueError, match="Ollama model identifier"):
        OllamaLocalProvider(model)


@pytest.mark.parametrize("timeout", [True, 9, 301, 30.5, "120"])
def test_invalid_timeouts_are_rejected(timeout):
    with pytest.raises(ValueError, match="timeout_seconds"):
        OllamaLocalProvider("qwen3:1.7b", timeout_seconds=timeout)


def test_response_model_mismatch_is_rejected():
    client = FakeClient(make_response(model="different-model"))
    provider = OllamaLocalProvider("qwen3:1.7b", client=client)

    with pytest.raises(ProviderError) as captured:
        asyncio.run(provider.generate(make_request()))

    assert captured.value.code == "response_model_mismatch"


@pytest.mark.parametrize("content", ["", "  ", None, [{"type": "text", "text": "x"}]])
def test_empty_or_non_text_responses_are_rejected(content):
    client = FakeClient(make_response(content=content))
    provider = OllamaLocalProvider("qwen3:1.7b", client=client)

    with pytest.raises(ProviderError):
        asyncio.run(provider.generate(make_request()))


@pytest.mark.parametrize(
    "usage",
    [
        None,
        {"prompt_tokens": 80, "completion_tokens": 24, "total_tokens": 999},
        {"prompt_tokens": True, "completion_tokens": 24, "total_tokens": 25},
        {"prompt_tokens": 80, "completion_tokens": -1, "total_tokens": 79},
        {"prompt_tokens": 80, "completion_tokens": 24},
    ],
)
def test_missing_or_invalid_local_usage_is_rejected(usage):
    client = FakeClient(make_response(usage=usage))
    provider = OllamaLocalProvider("qwen3:1.7b", client=client)

    with pytest.raises(ProviderError) as captured:
        asyncio.run(provider.generate(make_request()))

    assert captured.value.code == "usage_or_response_invalid"


def test_factory_transport_is_closed_when_provider_closes():
    client = FakeClient(make_response())
    factory_calls = []

    def factory(**kwargs):
        factory_calls.append(kwargs)
        return client

    provider = OllamaLocalProvider("qwen3:1.7b", client_factory=factory)
    asyncio.run(provider.generate(make_request()))
    transport = factory_calls[0]["http_client"]
    assert transport.is_closed is False

    asyncio.run(provider.close())

    assert transport.is_closed is True
    assert client.closed is True


def test_http_transport_is_closed_if_client_factory_raises():
    created = []

    def broken_factory(**kwargs):
        created.append(kwargs["http_client"])
        raise RuntimeError("synthetic factory failure")

    provider = OllamaLocalProvider("qwen3:1.7b", client_factory=broken_factory)
    with pytest.raises(ProviderError) as captured:
        asyncio.run(provider.generate(make_request()))

    assert captured.value.code == "local_request_failed"
    assert created[0].is_closed is True
    assert provider._http_client is None


def test_local_request_failure_is_sanitized_and_not_retried():
    client = FakeClient(error=RuntimeError("private prompt and proxy secret"))
    provider = OllamaLocalProvider("qwen3:1.7b", client=client)

    with pytest.raises(ProviderError) as captured:
        asyncio.run(provider.generate(make_request()))

    assert captured.value.code == "local_request_failed"
    assert captured.value.error_type == "RuntimeError"
    assert "private prompt" not in str(captured.value)
    assert "proxy secret" not in str(captured.value)
    assert len(client.chat.completions.calls) == 1


def test_client_close_releases_injected_client():
    client = FakeClient(make_response())
    provider = OllamaLocalProvider("qwen3:1.7b", client=client)

    asyncio.run(provider.close())

    assert client.closed is True


def test_provider_close_without_client_is_safe():
    provider = OllamaLocalProvider("qwen3:1.7b")
    asyncio.run(provider.close())

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from ai_company.llm.contracts import GenerationRequest, ProviderError
from ai_company.llm.ollama_local import OllamaLocalProvider


class FakeHTTPResponse:
    def __init__(self, body=None, error=None):
        self.body = body
        self.error = error

    def raise_for_status(self):
        if self.error is not None:
            raise self.error

    def json(self):
        return self.body


class FakeHTTPClient:
    def __init__(self, body=None, error=None):
        self.response = FakeHTTPResponse(body, error)
        self.calls = []
        self.closed = False

    async def post(self, url, *, json):
        self.calls.append({"url": url, "json": json})
        return self.response

    async def aclose(self):
        self.closed = True


_USAGE_UNSET = object()


def make_response(
    *,
    model="qwen3:1.7b",
    content="local answer",
    thinking="private reasoning that must not be returned",
    prompt_eval_count=80,
    eval_count=24,
    done=True,
    tool_calls=None,
):
    message = {
        "role": "assistant",
        "content": content,
        "thinking": thinking,
    }
    if tool_calls is not None:
        message["tool_calls"] = tool_calls
    return {
        "model": model,
        "message": message,
        "done": done,
        "prompt_eval_count": prompt_eval_count,
        "eval_count": eval_count,
    }


def make_request(**overrides):
    values = {
        "system_prompt": "You are a local assistant.",
        "user_prompt": "Summarize this synthetic text.",
        "max_output_tokens": 128,
    }
    values.update(overrides)
    return GenerationRequest(**values)


def test_local_adapter_uses_native_loopback_chat_api_and_disables_thinking():
    client = FakeHTTPClient(make_response())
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
    assert "private reasoning" not in result.text
    assert result.request_id is None
    assert result.usage.input_tokens == 80
    assert result.usage.output_tokens == 24
    assert result.usage.total_tokens == 104

    assert factory_calls == [
        {
            "trust_env": False,
            "follow_redirects": False,
            "timeout": 120,
        }
    ]
    sent = client.calls[0]
    assert sent["url"] == "http://127.0.0.1:11434/api/chat"
    assert sent["json"] == {
        "model": "qwen3:1.7b",
        "messages": [
            {"role": "system", "content": "You are a local assistant."},
            {"role": "user", "content": "Summarize this synthetic text."},
        ],
        "stream": False,
        "think": False,
        "options": {"num_ctx": 4096, "num_predict": 128},
    }


def test_injected_client_avoids_constructing_any_network_client():
    client = FakeHTTPClient(make_response())
    provider = OllamaLocalProvider("qwen3:1.7b", client=client)

    result = asyncio.run(provider.generate(make_request()))

    assert result.text == "local answer"
    assert len(client.calls) == 1


def test_native_httpx_transport_serializes_request_without_network():
    import httpx
    import json

    observed = []

    def handler(request):
        observed.append(request)
        return httpx.Response(200, json=make_response(content="httpx local answer"))

    client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        trust_env=False,
        follow_redirects=False,
        timeout=30,
    )
    provider = OllamaLocalProvider("qwen3:1.7b", client=client)

    result = asyncio.run(provider.generate(make_request()))
    asyncio.run(provider.close())

    assert result.text == "httpx local answer"
    assert len(observed) == 1
    assert str(observed[0].url) == "http://127.0.0.1:11434/api/chat"
    assert json.loads(observed[0].content) == {
        "model": "qwen3:1.7b",
        "messages": [
            {"role": "system", "content": "You are a local assistant."},
            {"role": "user", "content": "Summarize this synthetic text."},
        ],
        "stream": False,
        "think": False,
        "options": {"num_ctx": 4096, "num_predict": 128},
    }
    assert client.is_closed is True


def test_unapproved_model_override_is_rejected_before_dispatch():
    client = FakeHTTPClient(make_response())
    provider = OllamaLocalProvider("qwen3:1.7b", client=client)

    with pytest.raises(ProviderError) as captured:
        asyncio.run(provider.generate(make_request(model="another-model")))

    assert captured.value.code == "model_not_allowlisted"
    assert client.calls == []


def test_unknown_reasoning_effort_is_rejected_before_dispatch():
    client = FakeHTTPClient(make_response())
    provider = OllamaLocalProvider("qwen3:1.7b", client=client)

    with pytest.raises(ProviderError) as captured:
        asyncio.run(provider.generate(make_request(reasoning_effort="low")))

    assert captured.value.code == "reasoning_effort_not_supported"
    assert client.calls == []


@pytest.mark.parametrize(
    "model",
    ["", "../model", "qwen3:1.7b\\nignore", " model", "x" * 129, "gemma4:cloud"],
)
def test_invalid_model_ids_are_rejected(model):
    with pytest.raises(ValueError, match="Ollama model identifier"):
        OllamaLocalProvider(model)


@pytest.mark.parametrize("timeout", [True, 9, 301, 30.5, "120"])
def test_invalid_timeouts_are_rejected(timeout):
    with pytest.raises(ValueError, match="timeout_seconds"):
        OllamaLocalProvider("qwen3:1.7b", timeout_seconds=timeout)


def test_response_model_mismatch_is_rejected():
    client = FakeHTTPClient(make_response(model="different-model"))
    provider = OllamaLocalProvider("qwen3:1.7b", client=client)

    with pytest.raises(ProviderError) as captured:
        asyncio.run(provider.generate(make_request()))

    assert captured.value.code == "response_model_mismatch"


@pytest.mark.parametrize("content", ["", "  ", None, [{"type": "text", "text": "x"}]])
def test_empty_or_non_text_responses_are_rejected(content):
    client = FakeHTTPClient(make_response(content=content))
    provider = OllamaLocalProvider("qwen3:1.7b", client=client)

    with pytest.raises(ProviderError) as captured:
        asyncio.run(provider.generate(make_request()))

    assert captured.value.code == "empty_provider_message"


@pytest.mark.parametrize(
    ("prompt_tokens", "completion_tokens"),
    [
        (True, 24),
        (80, False),
        (-1, 24),
        (80, -1),
        (80.5, 24),
        (80, "24"),
        (None, 24),
        (80, None),
    ],
)
def test_missing_or_invalid_local_usage_is_rejected(prompt_tokens, completion_tokens):
    client = FakeHTTPClient(
        make_response(
            prompt_eval_count=prompt_tokens,
            eval_count=completion_tokens,
        )
    )
    provider = OllamaLocalProvider("qwen3:1.7b", client=client)

    with pytest.raises(ProviderError) as captured:
        asyncio.run(provider.generate(make_request()))

    assert captured.value.code == "usage_or_response_invalid"


def test_missing_usage_fields_are_rejected():
    body = make_response()
    body.pop("prompt_eval_count")
    client = FakeHTTPClient(body)
    provider = OllamaLocalProvider("qwen3:1.7b", client=client)

    with pytest.raises(ProviderError) as captured:
        asyncio.run(provider.generate(make_request()))

    assert captured.value.code == "usage_or_response_invalid"


def test_incomplete_native_response_is_rejected():
    client = FakeHTTPClient(make_response(done=False))
    provider = OllamaLocalProvider("qwen3:1.7b", client=client)

    with pytest.raises(ProviderError) as captured:
        asyncio.run(provider.generate(make_request()))

    assert captured.value.code == "incomplete_provider_response"


def test_unexpected_tool_calls_are_rejected():
    client = FakeHTTPClient(make_response(tool_calls=[{"function": {"name": "run"}}]))
    provider = OllamaLocalProvider("qwen3:1.7b", client=client)

    with pytest.raises(ProviderError) as captured:
        asyncio.run(provider.generate(make_request()))

    assert captured.value.code == "unexpected_tool_calls"


def test_local_request_failure_is_sanitized_and_not_retried():
    client = FakeHTTPClient(error=RuntimeError("private prompt and proxy secret"))
    provider = OllamaLocalProvider("qwen3:1.7b", client=client)

    with pytest.raises(ProviderError) as captured:
        asyncio.run(provider.generate(make_request()))

    assert captured.value.code == "local_request_failed"
    assert captured.value.error_type == "RuntimeError"
    assert "private prompt" not in str(captured.value)
    assert "proxy secret" not in str(captured.value)
    assert len(client.calls) == 1


def test_http_client_factory_failure_is_sanitized():
    def broken_factory(**kwargs):
        raise RuntimeError("local proxy secret")

    provider = OllamaLocalProvider("qwen3:1.7b", client_factory=broken_factory)

    with pytest.raises(ProviderError) as captured:
        asyncio.run(provider.generate(make_request()))

    assert captured.value.code == "local_client_initialization_failed"
    assert captured.value.error_type == "RuntimeError"
    assert "local proxy secret" not in str(captured.value)


def test_factory_transport_is_closed_when_provider_closes():
    client = FakeHTTPClient(make_response())
    provider = OllamaLocalProvider(
        "qwen3:1.7b",
        client_factory=lambda **kwargs: client,
    )
    asyncio.run(provider.generate(make_request()))
    assert client.closed is False

    asyncio.run(provider.close())

    assert client.closed is True


def test_injected_client_is_closed():
    client = FakeHTTPClient(make_response())
    provider = OllamaLocalProvider("qwen3:1.7b", client=client)

    asyncio.run(provider.close())

    assert client.closed is True


def test_provider_close_without_client_is_safe():
    provider = OllamaLocalProvider("qwen3:1.7b")
    asyncio.run(provider.close())

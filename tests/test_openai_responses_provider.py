from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from ai_company.config import ProviderConfig
from ai_company.llm.contracts import GenerationRequest, ProviderError
from ai_company.llm.openai_responses import OpenAIResponsesProvider


class FakeResponses:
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
        self.responses = FakeResponses(response=response, error=error)
        self.closed = False

    async def close(self):
        self.closed = True


def config(*, api_key="test-key", model="test-model", base_url="https://api.openai.com/v1"):
    return ProviderConfig(
        name="openai",
        base_url=base_url,
        api_key=api_key,
        model=model,
    )


def response(
    *,
    status="completed",
    text="ok",
    model="test-model",
    service_tier="default",
):
    return SimpleNamespace(
        id="resp_test_123",
        status=status,
        output_text=text,
        model=model,
        service_tier=service_tier,
        usage=SimpleNamespace(
            input_tokens=120,
            output_tokens=35,
            total_tokens=155,
            input_tokens_details=SimpleNamespace(
                cached_tokens=20,
                cache_write_tokens=2,
                cache_write_tokens_details=SimpleNamespace(ttl_30m_tokens=1, ttl_12h_tokens=1),
            ),
            output_tokens_details=SimpleNamespace(reasoning_tokens=5),
        ),
    )


def request(**overrides):
    values = {
        "system_prompt": "You are a bounded specialist agent.",
        "user_prompt": "Review this task.",
        "max_output_tokens": 512,
    }
    values.update(overrides)
    return GenerationRequest(**values)


def test_openai_responses_adapter_sends_stateless_tool_free_request_and_normalizes_usage():
    client = FakeClient(response=response())
    provider = OpenAIResponsesProvider(config(), client=client)

    result = asyncio.run(provider.generate(request()))

    assert result.provider == "openai"
    assert result.model == "test-model"
    assert result.text == "ok"
    assert result.request_id == "resp_test_123"
    assert result.usage.input_tokens == 120
    assert result.usage.output_tokens == 35
    assert result.usage.total_tokens == 155
    assert result.usage.cached_input_tokens == 20
    assert result.usage.cache_write_input_tokens == 2
    assert result.usage.cache_write_30m_tokens == 1
    assert result.usage.cache_write_12h_tokens == 1
    assert result.usage.reasoning_output_tokens == 5

    sent = client.responses.calls[0]
    assert sent["model"] == "test-model"
    assert sent["instructions"] == "You are a bounded specialist agent."
    assert sent["input"] == "Review this task."
    assert sent["max_output_tokens"] == 512
    assert sent["store"] is False
    assert sent["tools"] == []
    assert sent["parallel_tool_calls"] is False


def test_unconfigured_provider_fails_before_client_call():
    client = FakeClient(response=response())
    provider = OpenAIResponsesProvider(config(api_key=""), client=client)

    with pytest.raises(ProviderError) as exc:
        asyncio.run(provider.generate(request()))

    assert exc.value.code == "provider_not_configured"
    assert client.responses.calls == []


def test_model_override_cannot_escape_configured_allowlist():
    client = FakeClient(response=response())
    provider = OpenAIResponsesProvider(config(), client=client)

    with pytest.raises(ProviderError) as exc:
        asyncio.run(provider.generate(request(model="unapproved-model")))

    assert exc.value.code == "model_not_allowlisted"
    assert client.responses.calls == []


@pytest.mark.parametrize("returned_model", ["different-model", "", None])
def test_provider_returned_model_must_match_the_exact_rate_card_model(returned_model):
    client = FakeClient(response=model_response(returned_model))
    provider = OpenAIResponsesProvider(config(), client=client)

    with pytest.raises(ProviderError) as exc:
        asyncio.run(provider.generate(request()))

    assert exc.value.code == "response_model_mismatch"


def model_response(model):
    return response(model=model)


def test_missing_provider_returned_model_is_not_replaced_with_configured_model():
    invalid = response()
    del invalid.model
    provider = OpenAIResponsesProvider(config(), client=FakeClient(response=invalid))

    with pytest.raises(ProviderError) as exc:
        asyncio.run(provider.generate(request()))

    assert exc.value.code == "response_model_mismatch"


@pytest.mark.parametrize(
    ("details_field", "counter_field"),
    [
        ("input_tokens_details", "image_tokens"),
        ("input_tokens_details", "audio_tokens"),
        ("output_tokens_details", "audio_tokens"),
    ],
)
def test_positive_unpriced_usage_categories_fail_closed(details_field, counter_field):
    invalid = response()
    setattr(getattr(invalid.usage, details_field), counter_field, 7)
    provider = OpenAIResponsesProvider(config(), client=FakeClient(response=invalid))

    with pytest.raises(ProviderError) as exc:
        asyncio.run(provider.generate(request()))

    assert exc.value.code == "usage_invalid"


@pytest.mark.parametrize(
    ("details_field", "invalid_value"),
    [
        ("input_tokens_details", ["not-an-object"]),
        ("output_tokens_details", "not-an-object"),
    ],
)
def test_usage_detail_containers_must_be_objects(details_field, invalid_value):
    invalid = response()
    setattr(invalid.usage, details_field, invalid_value)
    provider = OpenAIResponsesProvider(config(), client=FakeClient(response=invalid))

    with pytest.raises(ProviderError) as exc:
        asyncio.run(provider.generate(request()))

    assert exc.value.code == "usage_invalid"


def test_cache_write_detail_container_must_be_an_object():
    invalid = response()
    invalid.usage.input_tokens_details.cache_write_tokens_details = ["not-an-object"]
    provider = OpenAIResponsesProvider(config(), client=FakeClient(response=invalid))

    with pytest.raises(ProviderError) as exc:
        asyncio.run(provider.generate(request()))

    assert exc.value.code == "usage_invalid"


@pytest.mark.parametrize(
    ("details_field", "counter_field"),
    [
        ("input_tokens_details", "cached_tokens"),
        ("input_tokens_details", "cache_write_tokens"),
        ("output_tokens_details", "reasoning_tokens"),
    ],
)
def test_explicit_null_optional_usage_counter_is_not_counted_as_zero(
    details_field, counter_field
):
    invalid = response()
    setattr(getattr(invalid.usage, details_field), counter_field, None)
    provider = OpenAIResponsesProvider(config(), client=FakeClient(response=invalid))

    with pytest.raises(ProviderError) as exc:
        asyncio.run(provider.generate(request()))

    assert exc.value.code == "usage_invalid"


def test_mapping_usage_details_are_normalized_consistently():
    invalid = response()
    invalid.usage = {
        "input_tokens": 120,
        "output_tokens": 35,
        "total_tokens": 155,
        "input_tokens_details": {
            "cached_tokens": 20,
            "cache_write_tokens": 2,
            "cache_write_tokens_details": {
                "ttl_30m_tokens": 1,
                "ttl_12h_tokens": 1,
            },
        },
        "output_tokens_details": {"reasoning_tokens": 5},
    }
    provider = OpenAIResponsesProvider(config(), client=FakeClient(response=invalid))

    result = asyncio.run(provider.generate(request()))

    assert result.usage.input_tokens == 120
    assert result.usage.cached_input_tokens == 20
    assert result.usage.cache_write_input_tokens == 2
    assert result.usage.cache_write_30m_tokens == 1
    assert result.usage.cache_write_12h_tokens == 1
    assert result.usage.reasoning_output_tokens == 5


def test_nested_list_with_unpriced_token_counter_fails_closed():
    invalid = response()
    invalid.usage.other_usage_details = [
        {"future_multimodal_tokens": 4}
    ]
    provider = OpenAIResponsesProvider(config(), client=FakeClient(response=invalid))

    with pytest.raises(ProviderError) as exc:
        asyncio.run(provider.generate(request()))

    assert exc.value.code == "usage_invalid"


def test_positive_hosted_tool_usage_fails_closed_when_no_tool_budget_exists():
    invalid = response()
    invalid.tool_usage = SimpleNamespace(
        web_search=SimpleNamespace(num_requests=1)
    )
    provider = OpenAIResponsesProvider(config(), client=FakeClient(response=invalid))

    with pytest.raises(ProviderError) as exc:
        asyncio.run(provider.generate(request()))

    assert exc.value.code == "usage_unrecognized"


def test_zero_hosted_tool_usage_does_not_block_text_only_response():
    valid = response()
    valid.tool_usage = SimpleNamespace(
        web_search=SimpleNamespace(num_requests=0),
        image_gen=SimpleNamespace(
            input_tokens=0,
            output_tokens=0,
            total_tokens=0,
        ),
    )
    provider = OpenAIResponsesProvider(config(), client=FakeClient(response=valid))

    result = asyncio.run(provider.generate(request()))

    assert result.usage.input_tokens == 120


def test_non_completed_response_is_rejected_without_exposing_response_body():
    client = FakeClient(response=response(status="incomplete", text="partial private output"))
    provider = OpenAIResponsesProvider(config(), client=client)

    with pytest.raises(ProviderError) as exc:
        asyncio.run(provider.generate(request()))

    assert exc.value.code == "response_not_completed"
    assert "partial private output" not in str(exc.value)


def test_empty_text_response_is_rejected():
    client = FakeClient(response=response(text=""))
    provider = OpenAIResponsesProvider(config(), client=client)

    with pytest.raises(ProviderError) as exc:
        asyncio.run(provider.generate(request()))

    assert exc.value.code == "empty_text_output"


def test_provider_exception_is_sanitized():
    client = FakeClient(error=RuntimeError("secret-key and private request body"))
    provider = OpenAIResponsesProvider(config(), client=client)

    with pytest.raises(ProviderError) as exc:
        asyncio.run(provider.generate(request()))

    assert exc.value.code == "request_failed"
    assert exc.value.error_type == "RuntimeError"
    assert "secret-key" not in str(exc.value)
    assert "private request body" not in str(exc.value)


def test_close_releases_injected_async_client():
    client = FakeClient(response=response())
    provider = OpenAIResponsesProvider(config(), client=client)

    asyncio.run(provider.close())

    assert client.closed is True


def test_invalid_request_limits_are_rejected_before_provider_execution():
    with pytest.raises(ValueError):
        request(max_output_tokens=True)
    with pytest.raises(ValueError):
        request(max_output_tokens=0)
    with pytest.raises(ValueError):
        request(system_prompt=" ")


def test_non_openai_base_urls_cannot_receive_openai_credentials():
    unsafe = config(base_url="https://attacker.example/v1")
    with pytest.raises(ValueError, match="base_url"):
        OpenAIResponsesProvider(unsafe)


def test_nonstandard_or_malformed_ports_are_rejected():
    for url in (
        "https://api.openai.com:8443/v1",
        "https://api.openai.com:not-a-port/v1",
    ):
        with pytest.raises(ValueError):
            OpenAIResponsesProvider(config(base_url=url))


def test_factory_failure_is_sanitized():
    def failing_factory(**kwargs):
        raise RuntimeError("provider credential leaked in error")

    provider = OpenAIResponsesProvider(config(), client_factory=failing_factory)
    with pytest.raises(ProviderError) as exc:
        asyncio.run(provider.generate(request()))

    assert exc.value.code == "request_failed"
    assert "credential leaked" not in str(exc.value)


def test_missing_usage_is_rejected_instead_of_being_counted_as_zero():
    bare = SimpleNamespace(
        id="resp_without_usage",
        status="completed",
        output_text="ok",
        model="test-model",
        service_tier="default",
        usage=None,
    )
    client = FakeClient(response=bare)
    provider = OpenAIResponsesProvider(config(), client=client)

    with pytest.raises(ProviderError) as exc:
        asyncio.run(provider.generate(request()))

    assert exc.value.code == "usage_missing"
    assert "zero" not in str(exc.value)
    assert len(client.responses.calls) == 1


def test_inconsistent_total_token_count_is_rejected():
    invalid = response()
    invalid.usage.total_tokens = 156
    provider = OpenAIResponsesProvider(config(), client=FakeClient(response=invalid))

    with pytest.raises(ProviderError) as exc:
        asyncio.run(provider.generate(request()))

    assert exc.value.code == "usage_invalid"


def test_cached_and_reasoning_token_counts_cannot_exceed_their_totals():
    cached_invalid = response()
    cached_invalid.usage.input_tokens_details.cached_tokens = 121
    reasoning_invalid = response()
    reasoning_invalid.usage.output_tokens_details.reasoning_tokens = 36

    for invalid in (cached_invalid, reasoning_invalid):
        provider = OpenAIResponsesProvider(config(), client=FakeClient(response=invalid))
        with pytest.raises(ProviderError) as exc:
            asyncio.run(provider.generate(request()))
        assert exc.value.code == "usage_invalid"


def test_cache_write_tokens_cannot_overlap_cached_or_regular_input_tokens():
    invalid = response()
    invalid.usage.input_tokens_details.cache_write_tokens = 101
    provider = OpenAIResponsesProvider(config(), client=FakeClient(response=invalid))

    with pytest.raises(ProviderError) as exc:
        asyncio.run(provider.generate(request()))

    assert exc.value.code == "usage_invalid"


def test_openai_cache_write_ttl_breakdown_must_sum_to_total_cache_write_tokens():
    invalid = response()
    invalid.usage.input_tokens_details.cache_write_tokens_details.ttl_12h_tokens = 2
    provider = OpenAIResponsesProvider(config(), client=FakeClient(response=invalid))

    with pytest.raises(ProviderError) as exc:
        asyncio.run(provider.generate(request()))

    assert exc.value.code == "usage_invalid"



def test_openai_responses_pins_default_service_tier_and_rejects_mismatch():
    fake = FakeClient(response())
    provider = OpenAIResponsesProvider(config(), client=fake)

    result = asyncio.run(provider.generate(request()))

    assert result.provider == "openai"
    assert fake.responses.calls[0]["service_tier"] == "default"


@pytest.mark.parametrize("actual_tier", ["priority", "flex", "scale", "auto", "ultrafast", None])
def test_openai_responses_rejects_non_default_or_missing_service_tier(actual_tier):
    fake = FakeClient(response(service_tier=actual_tier))
    provider = OpenAIResponsesProvider(config(), client=fake)

    with pytest.raises(ProviderError) as captured:
        asyncio.run(provider.generate(request()))

    assert captured.value.code == "service_tier_mismatch"
    assert fake.responses.calls[0]["service_tier"] == "default"


def test_openai_responses_rejects_response_without_service_tier_field():
    payload = response()
    del payload.service_tier
    fake = FakeClient(payload)
    provider = OpenAIResponsesProvider(config(), client=fake)

    with pytest.raises(ProviderError) as captured:
        asyncio.run(provider.generate(request()))

    assert captured.value.code == "service_tier_mismatch"

def test_openai_responses_sends_client_correlation_id_and_prefers_http_request_id():
    payload = response()
    payload._request_id = "req_openai_responses_http_001"
    client = FakeClient(response=payload)
    provider = OpenAIResponsesProvider(config(), client=client)

    result = asyncio.run(
        provider.generate(
            request(client_request_id="aibiz-responses-correlation-001")
        )
    )

    assert client.responses.calls[0]["extra_headers"] == {
        "X-Client-Request-Id": "aibiz-responses-correlation-001"
    }
    assert result.request_id == "req_openai_responses_http_001"


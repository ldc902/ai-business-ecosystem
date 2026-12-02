from __future__ import annotations

import asyncio
import hashlib
import json
from types import SimpleNamespace

import pytest

from ai_company.openai_responses_adapter import (
    OpenAIResponsesAdapter,
    ProviderAdapterError,
    ProviderAttemptPermit,
)
from ai_company.provider_dispatch_executor import (
    ProviderCredentialLease,
    _BROKER_LEASE_SEAL,
)
from ai_company.openai_responses_adapter import _PERMIT_SEAL
from ai_company.provider_dispatch_intent import PROVIDER_MODEL_INSTRUCTIONS


API_KEY = "test-key-that-must-never-be-logged-123456"


def make_permit(
    *,
    provider="openai",
    model="gpt-test-2026",
    output_tokens=500,
    input_tokens=1000,
    input_text=None,
):
    input_text = input_text or json.dumps(
        {
            "schema_version": 1,
            "run_id": "test-run",
            "task_contract": {
                "objective": "Summarize the public product documentation.",
                "acceptance_criteria": ["Use only the supplied public content."],
            },
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    envelope = {
        "model": model,
        "instructions": PROVIDER_MODEL_INSTRUCTIONS,
        "input": input_text,
        "max_output_tokens": output_tokens,
        "store": False,
        "stream": False,
    }
    serialized = json.dumps(
        envelope,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    lease = ProviderCredentialLease(
        reservation_id="a7ab6b19-7e40-4bca-8537-2c7b7745d9f8",
        provider_name=provider,
        model_name=model,
        agent_id="research",
        api_key=API_KEY,
        model_input_json=serialized,
        model_input_sha256=hashlib.sha256(serialized.encode("utf-8")).hexdigest(),
        requested_input_tokens=input_tokens,
        requested_output_tokens=output_tokens,
        _seal=_BROKER_LEASE_SEAL,
    )
    return ProviderAttemptPermit(lease=lease, _seal=_PERMIT_SEAL)


class FakeResponses:
    def __init__(self, response=None, error=None):
        self.response = response or SimpleNamespace(
            id="resp_test12345",
            status="completed",
            output_text="A validated offline test response.",
            usage=SimpleNamespace(
                input_tokens=350,
                output_tokens=42,
                total_tokens=392,
                input_tokens_details=SimpleNamespace(
                    cached_tokens=0,
                    cache_write_tokens=0,
                    cache_write_tokens_details=SimpleNamespace(ttl_30m_tokens=0, ttl_12h_tokens=0),
                ),
            ),
        )
        self.error = error
        self.calls = []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.response


class FakeClient:
    def __init__(self, responses):
        self.responses = responses
        self.closed = False

    async def close(self):
        self.closed = True


def fake_factory_for(responses, calls):
    def factory(*, api_key, timeout, max_retries):
        calls.append(
            {
                "api_key": api_key,
                "timeout": timeout,
                "max_retries": max_retries,
            }
        )
        return FakeClient(responses)
    return factory


def test_network_is_disabled_by_default_and_no_client_is_constructed():
    factory_calls = []
    adapter = OpenAIResponsesAdapter(
        client_factory=lambda **kwargs: factory_calls.append(kwargs)
    )
    with pytest.raises(ProviderAdapterError, match="network execution is disabled"):
        asyncio.run(adapter.execute(make_permit()))
    assert factory_calls == []


def test_openai_adapter_sends_exact_approved_responses_body_with_zero_retries():
    permit = make_permit()
    responses = FakeResponses()
    factory_calls = []
    adapter = OpenAIResponsesAdapter(
        network_enabled=True,
        timeout_seconds=30,
        client_factory=fake_factory_for(responses, factory_calls),
    )

    result = asyncio.run(adapter.execute(permit))

    assert result.response_id == "resp_test12345"
    assert result.model == "gpt-test-2026"
    assert result.output_text == "A validated offline test response."
    assert result.input_tokens == 350
    assert result.output_tokens == 42
    assert result.cost_settled is False
    assert result.budget_status == "reserved"
    assert factory_calls == [
        {"api_key": API_KEY, "timeout": 30.0, "max_retries": 0}
    ]
    assert responses.calls == [
        {
            "model": "gpt-test-2026",
            "instructions": PROVIDER_MODEL_INSTRUCTIONS,
            "input": json.loads(permit.lease.model_input_json)["input"],
            "max_output_tokens": 500,
            "store": False,
            "stream": False,
        }
    ]


def test_adapter_rejects_a_modified_approved_input_fingerprint_before_client_creation():
    permit = make_permit()
    lease = permit.lease
    changed = ProviderCredentialLease(
        reservation_id=lease.reservation_id,
        provider_name=lease.provider_name,
        model_name=lease.model_name,
        agent_id=lease.agent_id,
        api_key=lease.api_key,
        model_input_json=lease.model_input_json.replace("public", "private"),
        model_input_sha256=lease.model_input_sha256,
        requested_input_tokens=lease.requested_input_tokens,
        requested_output_tokens=lease.requested_output_tokens,
        _seal=_BROKER_LEASE_SEAL,
    )
    changed_permit = ProviderAttemptPermit(lease=changed, _seal=_PERMIT_SEAL)
    factory_calls = []
    adapter = OpenAIResponsesAdapter(
        network_enabled=True,
        client_factory=lambda **kwargs: factory_calls.append(kwargs),
    )

    with pytest.raises(ProviderAdapterError, match="fingerprint"):
        asyncio.run(adapter.execute(changed_permit))
    assert factory_calls == []


def test_adapter_rejects_non_openai_lease_before_client_creation():
    permit = make_permit(provider="deepseek")
    factory_calls = []
    adapter = OpenAIResponsesAdapter(
        network_enabled=True,
        client_factory=lambda **kwargs: factory_calls.append(kwargs),
    )
    with pytest.raises(ProviderAdapterError, match="only OpenAI"):
        asyncio.run(adapter.execute(permit))
    assert factory_calls == []


def test_adapter_requires_a_broker_issued_lease_and_attempt_permit():
    lease = make_permit().lease
    forged = ProviderCredentialLease(
        reservation_id=lease.reservation_id,
        provider_name=lease.provider_name,
        model_name=lease.model_name,
        agent_id=lease.agent_id,
        api_key=lease.api_key,
        model_input_json=lease.model_input_json,
        model_input_sha256=lease.model_input_sha256,
        requested_input_tokens=lease.requested_input_tokens,
        requested_output_tokens=lease.requested_output_tokens,
        _seal=object(),
    )
    factory_calls = []
    adapter = OpenAIResponsesAdapter(
        network_enabled=True,
        client_factory=lambda **kwargs: factory_calls.append(kwargs),
    )

    with pytest.raises(ProviderAdapterError, match="one-time provider-attempt permit"):
        asyncio.run(adapter.execute(object()))
    with pytest.raises(ProviderAdapterError, match="broker-issued credential lease"):
        asyncio.run(adapter.execute(ProviderAttemptPermit(lease=forged, _seal=_PERMIT_SEAL)))
    assert factory_calls == []


@pytest.mark.parametrize(
    "response,match",
    [
        (
            SimpleNamespace(
                id="resp_test12345",
                status="incomplete",
                output_text="partial",
                usage=SimpleNamespace(input_tokens=10, output_tokens=10, input_tokens_details=SimpleNamespace(cached_tokens=0, cache_write_tokens=0)),
            ),
            "non-completed response",
        ),
        (
            SimpleNamespace(
                id="not-a-response-id",
                status="completed",
                output_text="text",
                usage=SimpleNamespace(input_tokens=10, output_tokens=10, input_tokens_details=SimpleNamespace(cached_tokens=0, cache_write_tokens=0)),
            ),
            "invalid response identifier",
        ),
        (
            SimpleNamespace(
                id="resp_test12345",
                status="completed",
                output_text="",
                usage=SimpleNamespace(input_tokens=10, output_tokens=10, input_tokens_details=SimpleNamespace(cached_tokens=0, cache_write_tokens=0)),
            ),
            "empty or oversized",
        ),
        (
            SimpleNamespace(
                id="resp_test12345",
                status="completed",
                output_text="text",
                usage=SimpleNamespace(input_tokens=1001, output_tokens=10, input_tokens_details=SimpleNamespace(cached_tokens=0, cache_write_tokens=0)),
            ),
            "input usage exceeded",
        ),
        (
            SimpleNamespace(
                id="resp_test12345",
                status="completed",
                output_text="text",
                usage=SimpleNamespace(input_tokens=10, output_tokens=501, input_tokens_details=SimpleNamespace(cached_tokens=0, cache_write_tokens=0)),
            ),
            "output usage exceeded",
        ),
        (
            SimpleNamespace(
                id="resp_test12345",
                status="completed",
                output_text="text",
                usage=SimpleNamespace(input_tokens=True, output_tokens=10, input_tokens_details=SimpleNamespace(cached_tokens=0, cache_write_tokens=0)),
            ),
            "invalid input usage",
        ),
    ],
)
def test_adapter_rejects_incomplete_or_unbounded_provider_responses(response, match):
    permit = make_permit()
    fake = FakeResponses(response=response)
    adapter = OpenAIResponsesAdapter(
        network_enabled=True,
        client_factory=fake_factory_for(fake, []),
    )
    with pytest.raises(ProviderAdapterError, match=match):
        asyncio.run(adapter.execute(permit))


def test_adapter_sanitizes_sdk_errors_and_does_not_leak_api_key():
    permit = make_permit()
    fake = FakeResponses(error=RuntimeError(f"request failed with {API_KEY}"))
    adapter = OpenAIResponsesAdapter(
        network_enabled=True,
        client_factory=fake_factory_for(fake, []),
    )
    with pytest.raises(ProviderAdapterError) as exc:
        asyncio.run(adapter.execute(permit))
    assert API_KEY not in str(exc.value)


def test_adapter_rejects_unexpected_approved_envelope_fields():
    permit = make_permit()
    payload = json.loads(permit.lease.model_input_json)
    payload["tools"] = [{"type": "function"}]
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    lease = ProviderCredentialLease(
        reservation_id=permit.lease.reservation_id,
        provider_name="openai",
        model_name=permit.lease.model_name,
        agent_id="research",
        api_key=API_KEY,
        model_input_json=serialized,
        model_input_sha256=hashlib.sha256(serialized.encode()).hexdigest(),
        requested_input_tokens=1000,
        requested_output_tokens=500,
        _seal=_BROKER_LEASE_SEAL,
    )
    factory_calls = []
    adapter = OpenAIResponsesAdapter(
        network_enabled=True,
        client_factory=lambda **kwargs: factory_calls.append(kwargs),
    )
    with pytest.raises(ProviderAdapterError, match="unsupported shape"):
        asyncio.run(adapter.execute(ProviderAttemptPermit(lease=lease, _seal=_PERMIT_SEAL)))
    assert factory_calls == []


def test_attempt_permit_cannot_be_reused_for_a_second_adapter_call():
    permit = make_permit()
    responses = FakeResponses()
    factory_calls = []
    adapter = OpenAIResponsesAdapter(
        network_enabled=True,
        client_factory=fake_factory_for(responses, factory_calls),
    )

    asyncio.run(adapter.execute(permit))

    with pytest.raises(ProviderAdapterError, match="unused one-time provider-attempt permit"):
        asyncio.run(adapter.execute(permit))

    assert len(responses.calls) == 1
    assert len(factory_calls) == 1

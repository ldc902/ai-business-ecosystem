from __future__ import annotations

from dataclasses import dataclass, field
from types import SimpleNamespace

import pytest

from ai_company.provider_adapter_contract import (
    ProviderAdapterContractError,
    ProviderAdapterRegistry,
    ProviderAdapterResult,
    ProviderAttemptPermit,
    _PROVIDER_ATTEMPT_SEAL,
    consume_provider_attempt_permit,
    validate_provider_adapter_result,
)
from ai_company.provider_dispatch_executor import (
    ProviderCredentialLease,
    _BROKER_LEASE_SEAL,
)


@dataclass
class FakeAdapter:
    provider_name: str = "groq"
    adapter_version: str = "openai-compatible-chat-v1"
    network_enabled: bool = False
    calls: int = 0

    async def execute(self, permit: ProviderAttemptPermit) -> ProviderAdapterResult:
        self.calls += 1
        return ProviderAdapterResult(
            provider_name=self.provider_name,
            response_id="chatcmpl-test-123",
            model=permit.lease.model_name,
            output_text="synthetic response",
            input_tokens=20,
            output_tokens=5,
        )


def make_lease() -> ProviderCredentialLease:
    return ProviderCredentialLease(
        reservation_id="a7ab6b19-7e40-4bca-8537-2c7b7745d9f8",
        provider_name="groq",
        model_name="llama-test",
        agent_id="research",
        api_key="not-a-real-key",
        model_input_json='{"test":true}',
        model_input_sha256="a" * 64,
        requested_input_tokens=100,
        requested_output_tokens=50,
        _seal=_BROKER_LEASE_SEAL,
    )


def test_registry_resolves_only_exact_provider_and_adapter_version():
    adapter = FakeAdapter()
    registry = ProviderAdapterRegistry([adapter])

    assert registry.resolve("groq", "openai-compatible-chat-v1") is adapter
    assert registry.registered_adapters() == (
        registry._key("groq", "openai-compatible-chat-v1"),
    )

    with pytest.raises(ProviderAdapterContractError, match="exact provider/version pair"):
        registry.resolve("groq", "openai-compatible-chat-v2")
    with pytest.raises(ProviderAdapterContractError, match="exact provider/version pair"):
        registry.resolve("deepseek", "openai-compatible-chat-v1")


def test_registry_rejects_duplicate_provider_version_pair():
    registry = ProviderAdapterRegistry([FakeAdapter()])

    with pytest.raises(ProviderAdapterContractError, match="already registered"):
        registry.register(FakeAdapter())


@pytest.mark.parametrize(
    ("provider", "version"),
    [
        ("", "v1"),
        ("Groq", "v1"),
        ("groq/", "v1"),
        ("groq", ""),
        ("groq", "v 1"),
    ],
)
def test_registry_rejects_invalid_provider_or_adapter_identifiers(provider, version):
    with pytest.raises(ProviderAdapterContractError):
        ProviderAdapterRegistry._key(provider, version)


def test_registry_rejects_adapters_without_an_explicit_boolean_network_switch():
    class MissingNetworkSwitch:
        provider_name = "groq"
        adapter_version = "v1"

        async def execute(self, _permit):
            raise AssertionError("This adapter must never be called.")

    with pytest.raises(ProviderAdapterContractError, match="network_enabled"):
        ProviderAdapterRegistry([MissingNetworkSwitch()])


def test_registry_rejects_objects_without_an_execute_method():
    class InvalidAdapter:
        provider_name = "groq"
        adapter_version = "v1"
        network_enabled = False

    with pytest.raises(ProviderAdapterContractError, match="execute"):
        ProviderAdapterRegistry([InvalidAdapter()])


def test_common_provider_attempt_permit_is_sealed_and_single_use():
    lease = make_lease()
    permit = ProviderAttemptPermit(lease=lease, _seal=_PROVIDER_ATTEMPT_SEAL)

    assert consume_provider_attempt_permit(permit) is True
    assert consume_provider_attempt_permit(permit) is False

    forged = ProviderAttemptPermit(lease=lease, _seal=object())
    assert consume_provider_attempt_permit(forged) is False
    assert "not-a-real-key" not in repr(permit)


def test_normalized_provider_result_accepts_non_openai_response_id_and_redacts_output():
    raw = SimpleNamespace(
        provider_name="groq",
        response_id="chatcmpl-test-123",
        model="llama-test",
        output_text="private provider output must not appear in repr",
        input_tokens=100,
        output_tokens=20,
        cached_input_tokens=10,
        cache_write_30m_tokens=5,
        cache_write_12h_tokens=0,
    )

    result = validate_provider_adapter_result(
        raw,
        expected_provider="groq",
        expected_model="llama-test",
    )

    assert result.provider_name == "groq"
    assert result.response_id == "chatcmpl-test-123"
    assert result.input_tokens == 100
    assert result.output_tokens == 20
    assert result.cached_input_tokens == 10
    assert result.cache_write_30m_tokens == 5
    assert "private provider output" not in repr(result)
    assert result.output_text == "private provider output must not appear in repr"


@pytest.mark.parametrize(
    ("overrides", "expected_message"),
    [
        ({"provider_name": "deepseek"}, "provider does not match"),
        ({"model": "another-model"}, "model does not match"),
        ({"response_id": "bad id with spaces"}, "identifier is invalid"),
        ({"response_id": ""}, "identifier is invalid"),
        ({"output_text": ""}, "empty or oversized"),
        ({"input_tokens": True}, "input_tokens is invalid"),
        ({"input_tokens": -1}, "input_tokens is invalid"),
        ({"output_tokens": 1_000_001}, "output_tokens is invalid"),
        ({"cached_input_tokens": 80}, "exceeds total input"),
        ({"cache_write_30m_tokens": 80}, "exceeds total input"),
    ],
)
def test_normalized_provider_result_rejects_mismatched_or_invalid_usage(
    overrides, expected_message
):
    values = {
        "provider_name": "groq",
        "response_id": "chatcmpl-test-123",
        "model": "llama-test",
        "output_text": "synthetic response",
        "input_tokens": 100,
        "output_tokens": 20,
        "cached_input_tokens": 10,
        "cache_write_30m_tokens": 5,
        "cache_write_12h_tokens": 0,
    }
    values.update(overrides)

    with pytest.raises(ProviderAdapterContractError, match=expected_message):
        validate_provider_adapter_result(
            SimpleNamespace(**values),
            expected_provider="groq",
            expected_model="llama-test",
        )


def test_normalized_provider_result_rejects_oversized_output():
    raw = SimpleNamespace(
        provider_name="groq",
        response_id="chatcmpl-test-123",
        model="llama-test",
        output_text="x" * 200_001,
        input_tokens=1,
        output_tokens=1,
        cached_input_tokens=0,
        cache_write_30m_tokens=0,
        cache_write_12h_tokens=0,
    )
    with pytest.raises(ProviderAdapterContractError, match="empty or oversized"):
        validate_provider_adapter_result(
            raw,
            expected_provider="groq",
            expected_model="llama-test",
        )

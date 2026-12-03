from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from .provider_dispatch_executor import ProviderCredentialLease


_PROVIDER_NAME = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_ADAPTER_VERSION = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$")
_PROVIDER_RESPONSE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{2,204}$")
_MAX_PROVIDER_TOKENS = 1_000_000
_MAX_PROVIDER_OUTPUT_CHARS = 200_000


class ProviderAdapterContractError(ValueError):
    """A provider adapter, response or registration failed the common execution contract."""


@dataclass(frozen=True, slots=True)
class ProviderAdapterKey:
    provider_name: str
    adapter_version: str


@dataclass(slots=True)
class ProviderAttemptPermit:
    """Single-use capability created only after the durable attempt marker is committed."""

    lease: ProviderCredentialLease = field(repr=False, compare=False)
    _seal: object = field(repr=False, compare=False)
    _consumed: bool = field(default=False, init=False, repr=False, compare=False)

    def __repr__(self) -> str:
        return (
            "ProviderAttemptPermit("
            f"reservation_id={self.lease.reservation_id!r}, "
            f"provider_name={self.lease.provider_name!r}, "
            f"model_name={self.lease.model_name!r}, "
            "credential=<redacted>)"
        )


_PROVIDER_ATTEMPT_SEAL = object()


def consume_provider_attempt_permit(value: Any) -> bool:
    """Consume a sealed permit once; the SQLite attempt marker remains the durable gate."""
    if (
        not isinstance(value, ProviderAttemptPermit)
        or value._seal is not _PROVIDER_ATTEMPT_SEAL
        or value._consumed
    ):
        return False
    value._consumed = True
    return True


@dataclass(frozen=True, slots=True)
class ProviderAdapterResult:
    """Common normalized response shape returned by every execution adapter."""

    provider_name: str
    response_id: str
    model: str
    output_text: str = field(repr=False, compare=False)
    input_tokens: int
    output_tokens: int
    cached_input_tokens: int = 0
    cache_write_30m_tokens: int = 0
    cache_write_12h_tokens: int = 0

    def __repr__(self) -> str:
        return (
            "ProviderAdapterResult("
            f"provider_name={self.provider_name!r}, response_id={self.response_id!r}, "
            f"model={self.model!r}, output_text=<redacted>, "
            f"input_tokens={self.input_tokens}, output_tokens={self.output_tokens}, "
            f"cached_input_tokens={self.cached_input_tokens}, "
            f"cache_write_30m_tokens={self.cache_write_30m_tokens}, "
            f"cache_write_12h_tokens={self.cache_write_12h_tokens})"
        )


@runtime_checkable
class ProviderExecutionAdapter(Protocol):
    """Versioned provider transport registered behind the shared approval and usage ledger."""

    provider_name: str
    adapter_version: str
    network_enabled: bool

    async def execute(self, permit: ProviderAttemptPermit) -> ProviderAdapterResult:
        """Execute exactly one request using the already-issued one-shot permit."""


class ProviderAdapterRegistry:
    """Default-deny registry keyed by exact provider name and immutable adapter version."""

    def __init__(self, adapters: tuple[ProviderExecutionAdapter, ...] | list[ProviderExecutionAdapter] = ()) -> None:
        self._adapters: dict[ProviderAdapterKey, ProviderExecutionAdapter] = {}
        for adapter in adapters:
            self.register(adapter)

    @staticmethod
    def _key(provider_name: Any, adapter_version: Any) -> ProviderAdapterKey:
        if not isinstance(provider_name, str) or not _PROVIDER_NAME.fullmatch(provider_name):
            raise ProviderAdapterContractError("Provider adapter provider_name is invalid.")
        if not isinstance(adapter_version, str) or not _ADAPTER_VERSION.fullmatch(adapter_version):
            raise ProviderAdapterContractError("Provider adapter adapter_version is invalid.")
        return ProviderAdapterKey(provider_name=provider_name, adapter_version=adapter_version)

    def register(self, adapter: ProviderExecutionAdapter) -> ProviderAdapterKey:
        """Register one explicit adapter implementation; duplicate keys are rejected."""
        if not callable(getattr(adapter, "execute", None)):
            raise ProviderAdapterContractError("A provider adapter must expose execute().")
        if not isinstance(getattr(adapter, "network_enabled", None), bool):
            raise ProviderAdapterContractError("A provider adapter must expose a boolean network_enabled flag.")
        key = self._key(
            getattr(adapter, "provider_name", None),
            getattr(adapter, "adapter_version", None),
        )
        if key in self._adapters:
            raise ProviderAdapterContractError(
                "A provider adapter is already registered for this exact provider/version pair."
            )
        self._adapters[key] = adapter
        return key

    def resolve(self, provider_name: str, adapter_version: str) -> ProviderExecutionAdapter:
        """Resolve an exact pair; no compatible-version fallback or provider guessing is allowed."""
        key = self._key(provider_name, adapter_version)
        adapter = self._adapters.get(key)
        if adapter is None:
            raise ProviderAdapterContractError(
                "No provider adapter is registered for this exact provider/version pair."
            )
        return adapter

    def registered_adapters(self) -> tuple[ProviderAdapterKey, ...]:
        """Return immutable registration identities without exposing credentials or state."""
        return tuple(
            sorted(
                self._adapters,
                key=lambda item: (item.provider_name, item.adapter_version),
            )
        )


def _token_count(value: Any, field_name: str) -> int:
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or not 0 <= value <= _MAX_PROVIDER_TOKENS
    ):
        raise ProviderAdapterContractError(f"Provider usage field {field_name} is invalid.")
    return value


def validate_provider_adapter_result(
    value: Any,
    *,
    expected_provider: str,
    expected_model: str,
) -> ProviderAdapterResult:
    """Validate and copy provider output into the common, provider-neutral receipt shape."""
    key_provider = ProviderAdapterRegistry._key(expected_provider, "validation-v1").provider_name
    if not isinstance(expected_model, str) or not 1 <= len(expected_model) <= 128:
        raise ProviderAdapterContractError("The reserved model identifier is invalid.")
    if any(ord(character) < 32 or ord(character) == 127 for character in expected_model):
        raise ProviderAdapterContractError("The reserved model identifier is invalid.")

    provider_name = getattr(value, "provider_name", None)
    response_id = getattr(value, "response_id", None)
    model = getattr(value, "model", None)
    output_text = getattr(value, "output_text", None)
    if provider_name != key_provider:
        raise ProviderAdapterContractError("The adapter result provider does not match the reservation.")
    if model != expected_model:
        raise ProviderAdapterContractError("The adapter result model does not match the reservation.")
    if not isinstance(response_id, str) or not _PROVIDER_RESPONSE_ID.fullmatch(response_id):
        raise ProviderAdapterContractError("The provider response identifier is invalid.")
    if (
        not isinstance(output_text, str)
        or not output_text.strip()
        or len(output_text) > _MAX_PROVIDER_OUTPUT_CHARS
    ):
        raise ProviderAdapterContractError("The provider response text is empty or oversized.")

    input_tokens = _token_count(getattr(value, "input_tokens", None), "input_tokens")
    output_tokens = _token_count(getattr(value, "output_tokens", None), "output_tokens")
    cached_input_tokens = _token_count(
        getattr(value, "cached_input_tokens", 0),
        "cached_input_tokens",
    )
    cache_write_30m_tokens = _token_count(
        getattr(value, "cache_write_30m_tokens", 0),
        "cache_write_30m_tokens",
    )
    cache_write_12h_tokens = _token_count(
        getattr(value, "cache_write_12h_tokens", 0),
        "cache_write_12h_tokens",
    )
    if cached_input_tokens + cache_write_30m_tokens + cache_write_12h_tokens > input_tokens:
        raise ProviderAdapterContractError(
            "Cached and cache-write input usage exceeds total input usage."
        )

    return ProviderAdapterResult(
        provider_name=provider_name,
        response_id=response_id,
        model=model,
        output_text=output_text,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cached_input_tokens=cached_input_tokens,
        cache_write_30m_tokens=cache_write_30m_tokens,
        cache_write_12h_tokens=cache_write_12h_tokens,
    )

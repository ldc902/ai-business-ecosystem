from __future__ import annotations

import hashlib
import hmac
import inspect
import json
import re
from dataclasses import dataclass, field
from typing import Any, Callable

from .approvals import ApprovalExecutor
from .provider_dispatch_executor import (
    ProviderCredentialLease,
    ReservedProviderCredentialBroker,
    is_broker_issued_lease,
)
from .provider_dispatch import ProviderDispatchPolicyError, ProviderDispatchPolicyLedger
from .provider_pricing import ProviderModelPricingLedger, ProviderPricingError
from .provider_dispatch_intent import PROVIDER_MODEL_INSTRUCTIONS
from .provider_adapter_contract import (
    ProviderAdapterContractError,
    ProviderAdapterRegistry,
    ProviderAdapterResult as OpenAIResponsesResult,
    ProviderAttemptPermit,
    _PROVIDER_ATTEMPT_SEAL as _PERMIT_SEAL,
    consume_provider_attempt_permit as _consume_permit,
    validate_provider_adapter_result,
)


_RESPONSE_ID = re.compile(r"^resp_[A-Za-z0-9_-]{3,200}$")
_MAX_OUTPUT_CHARS = 200_000


class ProviderAdapterError(RuntimeError):
    """A provider response was not safely completed or could not be validated."""


def _read_field(value: Any, name: str) -> Any:
    if isinstance(value, dict):
        return value.get(name)
    return getattr(value, name, None)


def _bounded_tokens(value: Any, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0 or value > 1_000_000:
        raise ProviderAdapterError(f"The OpenAI response contained invalid {field_name} usage.")
    return value


def _default_openai_client_factory(
    *,
    api_key: str,
    timeout: float,
    max_retries: int,
) -> Any:
    try:
        from openai import AsyncOpenAI
    except ImportError:
        raise ProviderAdapterError(
            "The OpenAI SDK is unavailable in this runtime; no provider request was sent."
        ) from None
    return AsyncOpenAI(
        api_key=api_key,
        timeout=timeout,
        max_retries=max_retries,
    )


class OpenAIResponsesAdapter:
    """Narrow, non-tool OpenAI Responses adapter.

    Network I/O is disabled by default. This adapter accepts only a one-shot permit created
    by ProviderDispatchExecutionService after the broker's credential handoff and the
    database's atomic single-attempt marker. SDK retries, streaming, background work,
    provider-side response storage and tools are disabled.
    """

    provider_name = "openai"
    adapter_version = "openai-adapter-v1"

    def __init__(
        self,
        *,
        network_enabled: bool = False,
        timeout_seconds: float = 45.0,
        client_factory: Callable[..., Any] | None = None,
    ) -> None:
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
        self.network_enabled = network_enabled
        self.timeout_seconds = float(timeout_seconds)
        self.client_factory = client_factory or _default_openai_client_factory

    @staticmethod
    def _validate_request(lease: ProviderCredentialLease) -> dict[str, Any]:
        if not is_broker_issued_lease(lease):
            raise ProviderAdapterError("The adapter requires a broker-issued credential lease.")
        if lease.provider_name != "openai":
            raise ProviderAdapterError("This adapter accepts only OpenAI credential leases.")
        raw = lease.model_input_json
        if not isinstance(raw, str) or len(raw.encode("utf-8")) > 24_000:
            raise ProviderAdapterError("The approved model input envelope is missing or oversized.")
        digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
        if not hmac.compare_digest(digest, lease.model_input_sha256):
            raise ProviderAdapterError("The model input no longer matches the owner-approved fingerprint.")
        try:
            envelope = json.loads(raw)
        except (TypeError, ValueError):
            raise ProviderAdapterError("The approved model input envelope is not valid JSON.") from None
        if not isinstance(envelope, dict) or set(envelope) != {
            "model", "instructions", "input", "max_output_tokens", "store", "stream"
        }:
            raise ProviderAdapterError("The approved model input envelope has an unsupported shape.")
        if (
            envelope["model"] != lease.model_name
            or envelope["instructions"] != PROVIDER_MODEL_INSTRUCTIONS
            or not isinstance(envelope["input"], str)
            or not envelope["input"]
            or envelope["max_output_tokens"] != lease.requested_output_tokens
            or envelope["store"] is not False
            or envelope["stream"] is not False
        ):
            raise ProviderAdapterError("The approved request fields do not match the credential lease.")
        try:
            input_data = json.loads(envelope["input"])
        except (TypeError, ValueError):
            raise ProviderAdapterError("The exact approved model input is not valid JSON.") from None
        if not isinstance(input_data, dict):
            raise ProviderAdapterError("The exact approved model input must be a JSON object.")
        return envelope

    async def execute(self, permit: ProviderAttemptPermit) -> OpenAIResponsesResult:
        if not self.network_enabled:
            raise ProviderAdapterError(
                "OpenAI network execution is disabled. No provider request was sent."
            )
        if not _consume_permit(permit):
            raise ProviderAdapterError(
                "The OpenAI adapter requires an unused one-time provider-attempt permit."
            )
        lease = permit.lease
        envelope = self._validate_request(lease)
        client = None
        response = None
        try:
            client = self.client_factory(
                api_key=lease.api_key,
                timeout=self.timeout_seconds,
                max_retries=0,
            )
            responses = getattr(client, "responses", None)
            create = getattr(responses, "create", None)
            if not callable(create):
                raise ProviderAdapterError("The configured OpenAI client has no Responses API.")
            response = await create(
                model=envelope["model"],
                instructions=envelope["instructions"],
                input=envelope["input"],
                max_output_tokens=envelope["max_output_tokens"],
                store=False,
                stream=False,
            )
        except ProviderAdapterError:
            raise
        except Exception:
            # Do not expose SDK exception content: it may contain request headers or credentials.
            raise ProviderAdapterError(
                "The OpenAI request failed or timed out; provider outcome is uncertain. Do not retry."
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

        status = _read_field(response, "status")
        response_id = _read_field(response, "id")
        output_text = _read_field(response, "output_text")
        usage = _read_field(response, "usage")
        if status != "completed":
            raise ProviderAdapterError(
                "OpenAI returned a non-completed response; the reservation remains held for reconciliation."
            )
        if not isinstance(response_id, str) or not _RESPONSE_ID.fullmatch(response_id):
            raise ProviderAdapterError("OpenAI returned an invalid response identifier.")
        if not isinstance(output_text, str) or not output_text.strip() or len(output_text) > _MAX_OUTPUT_CHARS:
            raise ProviderAdapterError("OpenAI returned empty or oversized output text.")
        input_tokens = _bounded_tokens(_read_field(usage, "input_tokens"), "input")
        output_tokens = _bounded_tokens(_read_field(usage, "output_tokens"), "output")
        input_details = _read_field(usage, "input_tokens_details")
        if input_details is None:
            raise ProviderAdapterError("OpenAI omitted input token cache details; exact cost cannot be reconciled.")
        cached_input_tokens = _bounded_tokens(
            _read_field(input_details, "cached_tokens"), "cached input"
        )
        cache_write_tokens = _bounded_tokens(
            _read_field(input_details, "cache_write_tokens"), "cache-write input"
        )
        write_details = _read_field(input_details, "cache_write_tokens_details")
        if cache_write_tokens:
            write_30m_tokens = _bounded_tokens(
                _read_field(write_details, "ttl_30m_tokens"), "30-minute cache-write"
            )
            write_12h_tokens = _bounded_tokens(
                _read_field(write_details, "ttl_12h_tokens"), "12-hour cache-write"
            )
            if write_30m_tokens + write_12h_tokens != cache_write_tokens:
                raise ProviderAdapterError(
                    "OpenAI cache-write token details do not reconcile; cost cannot be settled."
                )
        else:
            write_30m_tokens = 0
            write_12h_tokens = 0
        if cached_input_tokens + write_30m_tokens + write_12h_tokens > input_tokens:
            raise ProviderAdapterError("OpenAI detailed input token usage exceeds total input usage.")
        total_tokens = _read_field(usage, "total_tokens")
        if total_tokens is not None and total_tokens != input_tokens + output_tokens:
            raise ProviderAdapterError("OpenAI total token usage does not reconcile.")
        if input_tokens > lease.requested_input_tokens:
            raise ProviderAdapterError("OpenAI input usage exceeded the approved token ceiling.")
        if output_tokens > lease.requested_output_tokens:
            raise ProviderAdapterError("OpenAI output usage exceeded the approved token ceiling.")

        return OpenAIResponsesResult(
            provider_name=self.provider_name,
            response_id=response_id,
            model=lease.model_name,
            output_text=output_text,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cached_input_tokens=cached_input_tokens,
            cache_write_30m_tokens=write_30m_tokens,
            cache_write_12h_tokens=write_12h_tokens,
        )


@dataclass(frozen=True, slots=True)
class ProviderExecutionReceipt:
    reservation_id: str
    provider_name: str
    model_name: str
    response_id: str
    output_text: str = field(repr=False, compare=False)
    input_tokens: int = 0
    output_tokens: int = 0
    cached_input_tokens: int = 0
    cache_write_30m_tokens: int = 0
    cache_write_12h_tokens: int = 0
    actual_cost_vnd_minor: int | None = None
    budget_status: str = "reserved"
    metering_pending: bool = True

    def __repr__(self) -> str:
        return (
            "ProviderExecutionReceipt("
            f"reservation_id={self.reservation_id!r}, provider_name={self.provider_name!r}, "
            f"model_name={self.model_name!r}, response_id={self.response_id!r}, "
            "output_text=<redacted>, "
            f"input_tokens={self.input_tokens}, output_tokens={self.output_tokens}, "
            f"cached_input_tokens={self.cached_input_tokens}, "
            f"cache_write_30m_tokens={self.cache_write_30m_tokens}, "
            f"cache_write_12h_tokens={self.cache_write_12h_tokens}, "
            f"actual_cost_vnd_minor={self.actual_cost_vnd_minor!r}, "
            f"budget_status={self.budget_status!r}, metering_pending={self.metering_pending!r})"
        )


class ProviderDispatchExecutionService:
    """One-attempt provider coordinator using exact, default-deny adapter registrations."""

    def __init__(
        self,
        *,
        policies: ProviderDispatchPolicyLedger,
        broker: ReservedProviderCredentialBroker,
        pricing_ledger: ProviderModelPricingLedger,
        approval_executor: Any,
        openai_adapter: OpenAIResponsesAdapter | None = None,
        adapter_registry: ProviderAdapterRegistry | None = None,
    ) -> None:
        if not isinstance(policies, ProviderDispatchPolicyLedger):
            raise TypeError("policies must be a ProviderDispatchPolicyLedger.")
        if not isinstance(broker, ReservedProviderCredentialBroker):
            raise TypeError("broker must be a ReservedProviderCredentialBroker.")
        if not isinstance(pricing_ledger, ProviderModelPricingLedger):
            raise TypeError("pricing_ledger must be a ProviderModelPricingLedger.")
        if not isinstance(approval_executor, ApprovalExecutor):
            raise TypeError("approval_executor must be an ApprovalExecutor.")
        if adapter_registry is None:
            if not isinstance(openai_adapter, OpenAIResponsesAdapter):
                raise TypeError(
                    "openai_adapter must be an OpenAIResponsesAdapter when no registry is supplied."
                )
            adapter_registry = ProviderAdapterRegistry((openai_adapter,))
        elif not isinstance(adapter_registry, ProviderAdapterRegistry):
            raise TypeError("adapter_registry must be a ProviderAdapterRegistry.")
        elif openai_adapter is not None:
            raise TypeError("Pass either openai_adapter or adapter_registry, not both.")

        self.policies = policies
        self.broker = broker
        self.openai_adapter = openai_adapter
        self.adapter_registry = adapter_registry
        self.pricing_ledger = pricing_ledger
        self.approval_executor = approval_executor

    async def execute_openai(
        self,
        reservation_id: str,
        *,
        authenticated_agent_id: str,
    ) -> ProviderExecutionReceipt:
        """Compatibility entry point for the currently exposed OpenAI-only agent route."""
        return await self.execute_provider(
            reservation_id,
            authenticated_agent_id=authenticated_agent_id,
            expected_provider_name="openai",
        )

    async def execute_provider(
        self,
        reservation_id: str,
        *,
        authenticated_agent_id: str,
        expected_provider_name: str | None = None,
    ) -> ProviderExecutionReceipt:
        """Execute exactly one registered provider/version using the shared approval/receipt ledger.

        The API currently registers only OpenAI Responses. Other providers fail closed until
        their exact adapter version is implemented, registered, covered by transport/usage
        tests, and exposed through a separately gated route.
        """
        try:
            reservation = self.policies.get_reservation(reservation_id)
        except ProviderDispatchPolicyError:
            raise ProviderAdapterError(
                "The provider reservation could not be read safely; no credential was fetched."
            ) from None
        if reservation is None:
            raise ProviderAdapterError(
                "The provider reservation was not found; no credential was fetched."
            )

        provider_name = reservation.get("provider_name")
        model_name = reservation.get("model_name")
        adapter_version = reservation.get("adapter_version")
        if expected_provider_name is not None and provider_name != expected_provider_name:
            raise ProviderAdapterError(
                "The provider reservation does not match this execution entry point; no credential was fetched."
            )
        try:
            adapter = self.adapter_registry.resolve(provider_name, adapter_version)
        except ProviderAdapterContractError:
            raise ProviderAdapterError(
                "No adapter is registered for this exact provider/version pair. "
                "No credential was fetched and no request was sent."
            ) from None
        if not adapter.network_enabled:
            raise ProviderAdapterError(
                "The selected provider adapter is disabled. "
                "No credential was fetched and no request was sent."
            )

        try:
            if not self.policies.has_valid_pricing_binding(reservation_id):
                raise ProviderAdapterError(
                    "An owner-confirmed pricing schedule must be bound before any credential or provider request."
                )
        except ProviderDispatchPolicyError:
            raise ProviderAdapterError(
                "The reservation's pricing binding could not be validated; no credential was fetched."
            ) from None

        lease = self.broker.acquire(
            reservation_id,
            authenticated_agent_id=authenticated_agent_id,
            actor=authenticated_agent_id,
        )
        try:
            self.policies.begin_provider_attempt(
                reservation_id,
                actor=authenticated_agent_id,
            )
        except ProviderDispatchPolicyError:
            # Credential handoff was committed, but the adapter was not invoked.
            raise ProviderAdapterError(
                "The provider attempt could not be safely claimed. No request was sent."
            ) from None

        permit = ProviderAttemptPermit(lease=lease, _seal=_PERMIT_SEAL)
        try:
            raw_result = await adapter.execute(permit)
            result = validate_provider_adapter_result(
                raw_result,
                expected_provider=provider_name,
                expected_model=model_name,
            )
        except Exception as exc:
            try:
                self.policies.mark_dispatch_uncertain(
                    reservation_id,
                    approval_executor=self.approval_executor,
                    actor=authenticated_agent_id,
                    reason_code="provider_outcome_uncertain",
                )
            except Exception:
                pass
            if isinstance(exc, ProviderAdapterError):
                raise
            if isinstance(exc, ProviderAdapterContractError):
                raise ProviderAdapterError(
                    "The provider response did not satisfy the normalized usage contract. "
                    "The VND reservation remains held; do not retry."
                ) from None
            raise ProviderAdapterError(
                "The provider attempt ended with an unknown outcome. "
                "The VND reservation remains held; do not retry."
            ) from None

        try:
            self.policies.record_provider_response(
                reservation_id,
                response_id=result.response_id,
                input_tokens=result.input_tokens,
                output_tokens=result.output_tokens,
                cached_input_tokens=result.cached_input_tokens,
                cache_write_30m_tokens=result.cache_write_30m_tokens,
                cache_write_12h_tokens=result.cache_write_12h_tokens,
                actor=authenticated_agent_id,
            )
        except Exception:
            try:
                self.policies.mark_dispatch_uncertain(
                    reservation_id,
                    approval_executor=self.approval_executor,
                    actor=authenticated_agent_id,
                    reason_code="provider_receipt_persistence_failed",
                )
            except Exception:
                pass
            raise ProviderAdapterError(
                "The provider returned a response but the usage receipt could not be persisted. "
                "The budget remains held and the attempt must be reconciled."
            ) from None

        try:
            settled = self.pricing_ledger.settle_provider_response(
                reservation_id,
                dispatch_ledger=self.policies,
                approval_executor=self.approval_executor,
                actor=authenticated_agent_id,
            )
        except Exception:
            try:
                self.policies.mark_dispatch_uncertain(
                    reservation_id,
                    approval_executor=self.approval_executor,
                    actor=authenticated_agent_id,
                    reason_code="provider_cost_settlement_failed",
                )
            except Exception:
                pass
            raise ProviderAdapterError(
                "Provider usage was recorded, but deterministic VND settlement failed. "
                "The budget remains held and requires owner reconciliation."
            ) from None

        return ProviderExecutionReceipt(
            reservation_id=reservation_id,
            provider_name=result.provider_name,
            model_name=result.model,
            response_id=result.response_id,
            output_text=result.output_text,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            cached_input_tokens=result.cached_input_tokens,
            cache_write_30m_tokens=result.cache_write_30m_tokens,
            cache_write_12h_tokens=result.cache_write_12h_tokens,
            actual_cost_vnd_minor=settled["actual_cost_vnd_minor"],
            budget_status=settled["status"],
            metering_pending=False,
        )

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import re
from typing import Protocol

from ai_company.privacy import ProviderDataPolicyError, require_provider_safe_texts

from .contracts import (
    GenerationRequest,
    GenerationResponse,
    ModelProvider,
    ProviderError,
    TokenUsage,
    openai_client_request_id,
)
from .data_sharing import (
    DataSharePermit,
    DataSharingError,
    DenyAllProviderDataSharingGate,
    payload_fingerprint,
)


_IDEMPOTENCY_KEY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_TASK_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
_PROJECT_ID = re.compile(r"^[a-z][a-z0-9_-]{1,63}$")
_PROVIDER_REQUEST_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,255}$")


class ProviderSpendPaused(RuntimeError):
    """Owner controls currently prohibit new reservations or provider dispatch."""



@dataclass(frozen=True)
class SpendReservation:
    reservation_id: str
    provider: str
    model: str
    task_id: str
    idempotency_key: str
    max_cost_micro_usd: int

    def __post_init__(self) -> None:
        if (
            not isinstance(self.reservation_id, str)
            or not self.reservation_id.strip()
            or len(self.reservation_id) > 128
        ):
            raise ValueError("reservation_id must contain 1-128 characters")
        if (
            not isinstance(self.provider, str)
            or not self.provider.strip()
            or not isinstance(self.model, str)
            or not self.model.strip()
        ):
            raise ValueError("provider and model must be non-empty strings")
        if not isinstance(self.task_id, str) or not _TASK_ID.fullmatch(self.task_id):
            raise ValueError("task_id must be a safe lowercase task identifier")
        if not isinstance(self.idempotency_key, str) or not _IDEMPOTENCY_KEY.fullmatch(
            self.idempotency_key
        ):
            raise ValueError("idempotency_key must be 1-128 safe ASCII characters")
        if (
            isinstance(self.max_cost_micro_usd, bool)
            or not isinstance(self.max_cost_micro_usd, int)
            or self.max_cost_micro_usd <= 0
        ):
            raise ValueError("max_cost_micro_usd must be a positive integer")


class ProviderSpendGate(Protocol):
    def mark_dispatched(self, reservation: SpendReservation) -> bool:
        """Atomically claim this reservation's single provider-dispatch attempt."""

    def reserve(
        self,
        provider: str,
        model: str,
        request: GenerationRequest,
        task_id: str,
        idempotency_key: str,
    ) -> SpendReservation:
        """Atomically reserve a hard upper bound before sending a billable request."""

    def settle(
        self,
        reservation: SpendReservation,
        usage: TokenUsage,
        *,
        provider_request_id: str | None = None,
    ) -> None:
        """Reconcile usage and the optional provider request identity."""

    def cancel_unsent(self, reservation: SpendReservation, reason_code: str) -> bool:
        """Release a reservation only when the provider adapter was definitely not called."""


class ProviderDataSharingGate(Protocol):
    def authorize(
        self,
        provider: str,
        model: str,
        request: GenerationRequest,
        task_id: str,
        *,
        role: str | None = None,
    ) -> DataSharePermit:
        """Consume one owner grant for the exact request payload."""


class DenyAllProviderSpendGate:
    """Default policy: paid provider requests are prohibited until a real gate is configured."""

    def reserve(
        self,
        provider: str,
        model: str,
        request: GenerationRequest,
        task_id: str,
        idempotency_key: str,
    ) -> SpendReservation:
        raise ProviderError(provider, "paid_usage_not_authorized")

    def mark_dispatched(self, reservation: SpendReservation) -> bool:
        raise ProviderError(reservation.provider, "spend_gate_not_configured")

    def settle(
        self,
        reservation: SpendReservation,
        usage: TokenUsage,
        *,
        provider_request_id: str | None = None,
    ) -> None:
        raise ProviderError(reservation.provider, "spend_gate_not_configured")

    def cancel_unsent(self, reservation: SpendReservation, reason_code: str) -> bool:
        raise ProviderError(reservation.provider, "spend_gate_not_configured")


class SpendGuardedProvider:
    """Require spend reservation and exact data-sharing authorization before model calls.

    Spend is reserved first. A missing or mismatched data-sharing grant causes a safe
    pre-send release because the underlying model adapter has not been invoked. A durable,
    one-time dispatch claim is committed before adapter entry. If a worker fails after that
    claim, the reservation remains unresolved: the request may or may not have reached the
    provider, so no automatic retry or release is safe without owner reconciliation.
    """

    def __init__(
        self,
        provider: ModelProvider,
        spend_gate: ProviderSpendGate | None = None,
        data_sharing_gate: ProviderDataSharingGate | None = None,
        *,
        default_project_id: str = "ai-business-ecosystem",
    ) -> None:
        if (
            not isinstance(default_project_id, str)
            or not _PROJECT_ID.fullmatch(default_project_id)
        ):
            raise ValueError("default_project_id must be a safe lowercase project identifier")
        self._provider = provider
        self._spend_gate = spend_gate or DenyAllProviderSpendGate()
        self._data_sharing_gate = data_sharing_gate or DenyAllProviderDataSharingGate()
        self._default_project_id = default_project_id

    @property
    def provider_name(self) -> str:
        """Expose immutable route identity without leaking provider credentials."""
        return self._provider.provider_name

    @property
    def configured_model(self) -> str:
        """Expose the exact configured model used by preview and audit metadata."""
        return self._provider.configured_model

    def _cancel_unsent(self, reservation: SpendReservation, reason_code: str) -> None:
        cancel = getattr(self._spend_gate, "cancel_unsent", None)
        if not callable(cancel):
            raise ProviderError(
                reservation.provider,
                "pre_send_reservation_reconciliation_required",
            )
        try:
            cancel(reservation, reason_code)
        except Exception as exc:
            raise ProviderError(
                reservation.provider,
                "pre_send_reservation_reconciliation_required",
                error_type=type(exc).__name__,
            ) from None

    async def generate(
        self,
        request: GenerationRequest,
        *,
        task_id: str,
        idempotency_key: str,
        role: str | None = None,
    ) -> GenerationResponse:
        if not isinstance(task_id, str) or not _TASK_ID.fullmatch(task_id):
            raise ValueError("task_id must be a safe lowercase task identifier")
        if not isinstance(idempotency_key, str) or not _IDEMPOTENCY_KEY.fullmatch(
            idempotency_key
        ):
            raise ValueError("idempotency_key must be 1-128 safe ASCII characters")
        if role is not None and (
            not isinstance(role, str) or not re.fullmatch(r"^[a-z][a-z0-9_]{0,63}$", role)
        ):
            raise ValueError("role must be None or a safe lowercase agent identifier")

        if not isinstance(request, GenerationRequest):
            raise TypeError("request must be a GenerationRequest")

        # Snapshot even validated dataclass subclasses. A subclass can override
        # attribute access, so repeatedly reading its fields could make the privacy
        # scan, spend reservation, consent hash, and outbound request disagree.
        requested_project_id = request.project_id
        if requested_project_id not in {None, self._default_project_id}:
            raise ProviderError(
                self._provider.provider_name,
                "project_identity_mismatch",
            )
        request = GenerationRequest(
            system_prompt=request.system_prompt,
            user_prompt=request.user_prompt,
            max_output_tokens=request.max_output_tokens,
            model=request.model,
            project_id=requested_project_id or self._default_project_id,
            # Caller-supplied correlation IDs are discarded; the spend reservation
            # is the trusted source for the provider-visible OpenAI client request ID.
            client_request_id=None,
            reasoning_effort=request.reasoning_effort,
        )

        provider_name = self._provider.provider_name
        configured_model = self._provider.configured_model
        if request.model is not None and request.model != configured_model:
            raise ProviderError(provider_name, "model_not_allowlisted")

        # Common secret/PII screening is an independent precondition; an exact owner
        # data-sharing grant does not override this deny rule or classify arbitrary data.
        try:
            require_provider_safe_texts([request.system_prompt, request.user_prompt])
        except (ProviderDataPolicyError, ValueError, TypeError):
            raise ProviderError(provider_name, "provider_data_policy_blocked") from None

        try:
            reservation = self._spend_gate.reserve(
                provider_name,
                configured_model,
                request,
                task_id,
                idempotency_key,
            )
        except ProviderSpendPaused:
            raise ProviderError(provider_name, "provider_spend_paused") from None
        if (
            not isinstance(reservation, SpendReservation)
            or reservation.provider != provider_name
            or reservation.model != configured_model
            or reservation.task_id != task_id
            or reservation.idempotency_key != idempotency_key
        ):
            raise ProviderError(provider_name, "invalid_spend_reservation")

        try:
            permit = self._data_sharing_gate.authorize(
                provider_name,
                configured_model,
                request,
                task_id,
                role=role,
            )
            expected_hash, expected_bytes = payload_fingerprint(
                request.system_prompt,
                request.user_prompt,
            )
            if (
                not isinstance(permit, DataSharePermit)
                or permit.provider != provider_name
                or permit.model != configured_model
                or permit.task_id != task_id
                or permit.payload_sha256 != expected_hash
                or permit.payload_bytes != expected_bytes
            ):
                raise DataSharingError("The data-sharing permit does not match the exact provider payload.")
        except DataSharingError:
            self._cancel_unsent(reservation, "data_sharing_not_authorized")
            raise ProviderError(provider_name, "data_sharing_not_authorized") from None
        except Exception as exc:
            self._cancel_unsent(reservation, "data_sharing_check_failed")
            raise ProviderError(
                provider_name,
                "data_sharing_authorization_failed",
                error_type=type(exc).__name__,
            ) from None

        # Atomically claim this reservation's single provider handoff immediately before
        # I/O; the ledger also freezes DeepSeek's time-tier price in this transaction.
        mark_dispatched = getattr(self._spend_gate, "mark_dispatched", None)
        if not callable(mark_dispatched):
            self._cancel_unsent(reservation, "dispatch_claim_unavailable")
            raise ProviderError(provider_name, "dispatch_claim_not_supported")
        try:
            dispatch_confirmed = mark_dispatched(reservation)
        except ProviderSpendPaused:
            self._cancel_unsent(reservation, "provider_spend_paused")
            raise ProviderError(provider_name, "provider_spend_paused") from None
        except Exception as exc:
            self._cancel_unsent(reservation, "pricing_dispatch_failed")
            raise ProviderError(
                provider_name,
                "pricing_dispatch_failed",
                error_type=type(exc).__name__,
            ) from None
        if dispatch_confirmed is not True:
            # Another worker may already own the dispatch claim. Never cancel or
            # release that reservation: its provider request may be in flight.
            raise ProviderError(provider_name, "dispatch_already_claimed")

        provider_client_request_id = None
        if provider_name == "openai":
            provider_client_request_id = openai_client_request_id(
                reservation.reservation_id
            )
        provider_request = GenerationRequest(
            system_prompt=request.system_prompt,
            user_prompt=request.user_prompt,
            max_output_tokens=request.max_output_tokens,
            model=request.model,
            project_id=request.project_id,
            client_request_id=provider_client_request_id,
            reasoning_effort=request.reasoning_effort,
        )

        try:
            response = await self._provider.generate(provider_request)
        except asyncio.CancelledError:
            # Cancellation does not prove the provider did not process or bill the request.
            raise
        except ProviderError:
            raise
        except Exception as exc:
            raise ProviderError(
                provider_name, "request_failed", error_type=type(exc).__name__
            ) from None

        if response.provider != reservation.provider or response.model != reservation.model:
            raise ProviderError(provider_name, "reservation_identity_mismatch")

        provider_request_id = response.request_id
        if (
            not isinstance(provider_request_id, str)
            or not _PROVIDER_REQUEST_ID.fullmatch(provider_request_id)
        ):
            provider_request_id = None

        try:
            self._spend_gate.settle(
                reservation,
                response.usage,
                provider_request_id=provider_request_id,
            )
        except Exception as exc:
            raise ProviderError(
                response.provider,
                "usage_settlement_failed",
                error_type=type(exc).__name__,
            ) from None
        return response

    async def close(self) -> None:
        await self._provider.close()

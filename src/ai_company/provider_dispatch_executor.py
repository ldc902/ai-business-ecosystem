from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from .approvals import ApprovalExecutor
from .credential_store import CredentialStoreError, KeyringSecretStore
from .provider_dispatch_intent import (
    ProviderDispatchCoordinator,
    ProviderDispatchIntentError,
)


_BROKER_LEASE_SEAL = object()


def is_broker_issued_lease(value: Any) -> bool:
    return isinstance(value, ProviderCredentialLease) and value._seal is _BROKER_LEASE_SEAL




class ProviderCredentialBrokerError(PermissionError):
    """A local provider credential was not eligible to be issued for this reserved run."""


@dataclass(frozen=True, slots=True)
class ProviderCredentialLease:
    """Short-lived in-memory credential material for one already-reserved provider intent."""

    reservation_id: str
    provider_name: str
    model_name: str
    agent_id: str
    api_key: str = field(repr=False, compare=False)
    model_input_json: str = field(repr=False, compare=False)
    model_input_sha256: str
    requested_input_tokens: int
    requested_output_tokens: int
    _seal: object = field(repr=False, compare=False)

    def __repr__(self) -> str:
        return (
            "ProviderCredentialLease("
            f"reservation_id={self.reservation_id!r}, "
            f"provider_name={self.provider_name!r}, "
            f"model_name={self.model_name!r}, "
            f"agent_id={self.agent_id!r}, api_key=<redacted>, model_input=<redacted>)"
        )
    """Short-lived in-memory credential material for one already-reserved provider intent."""

    reservation_id: str
    provider_name: str
    model_name: str
    agent_id: str
    api_key: str = field(repr=False, compare=False)

    def __repr__(self) -> str:
        return (
            "ProviderCredentialLease("
            f"reservation_id={self.reservation_id!r}, "
            f"provider_name={self.provider_name!r}, "
            f"model_name={self.model_name!r}, "
            f"agent_id={self.agent_id!r}, api_key=<redacted>)"
        )


class ReservedProviderCredentialBroker:
    """Issue a keyring credential once, only after re-validating a reserved source-bound run.

    This broker never constructs a provider SDK client or sends a request. It consumes the
    reservation's one-time credential marker before returning the secret to the local caller.
    If the process stops after that marker is committed, the reservation must be reconciled
    by an owner; it cannot fetch the credential again.
    """

    def __init__(
        self,
        *,
        coordinator: ProviderDispatchCoordinator,
        approval_executor: ApprovalExecutor,
        credential_store: Any,
    ) -> None:
        if not isinstance(coordinator, ProviderDispatchCoordinator):
            raise TypeError("coordinator must be a ProviderDispatchCoordinator.")
        if not isinstance(approval_executor, ApprovalExecutor):
            raise TypeError("approval_executor must be an ApprovalExecutor.")
        if not isinstance(credential_store, KeyringSecretStore):
            raise TypeError("credential_store must be an approved KeyringSecretStore instance.")
        self.coordinator = coordinator
        self.approval_executor = approval_executor
        self.credential_store = credential_store

    def acquire(
        self,
        reservation_id: str,
        *,
        authenticated_agent_id: str,
        actor: str,
    ) -> ProviderCredentialLease:
        policies = self.coordinator.policies
        if not isinstance(actor, str) or actor != authenticated_agent_id:
            raise ProviderCredentialBrokerError(
                "The audit actor must be the authenticated agent assigned to this run."
            )
        reservation = policies.get_reservation(reservation_id)
        if reservation is None:
            raise ProviderCredentialBrokerError("Provider dispatch reservation was not found.")
        if reservation["status"] != "reserved":
            raise ProviderCredentialBrokerError(
                "Only a currently reserved provider request may obtain a credential."
            )
        try:
            price_is_valid = policies.has_valid_pricing_binding(reservation_id)
        except ProviderDispatchPolicyError:
            price_is_valid = False
        if not price_is_valid:
            raise ProviderCredentialBrokerError(
                "An owner-confirmed immutable pricing schedule must be bound before credential access."
            )
        if bool(reservation.get("credential_issued")):
            raise ProviderCredentialBrokerError(
                "This provider reservation has already issued its one-time credential."
            )
        if reservation["agent_id"] != authenticated_agent_id:
            raise ProviderCredentialBrokerError(
                "The authenticated agent does not own this provider reservation."
            )

        try:
            intent = self.coordinator.prepare(
                run_id=reservation["run_id"],
                authenticated_agent_id=authenticated_agent_id,
                data_classification=reservation["data_classification"],
                provider_sharing_consent=True,
                requested_input_tokens=reservation["requested_input_tokens"],
                requested_output_tokens=reservation["requested_output_tokens"],
                estimated_cost_vnd_minor=reservation["estimated_cost_vnd_minor"],
            )
        except ProviderDispatchIntentError:
            raise ProviderCredentialBrokerError(
                "The source-bound run, agent profile, privacy policy or provider policy is no longer eligible."
            ) from None

        payload = intent.approval_request_payload
        immutable_bindings = {
            "provider_name": reservation["provider_name"],
            "model_name": reservation["model_name"],
            "agent_id": reservation["agent_id"],
            "run_id": reservation["run_id"],
            "correlation_id": reservation["correlation_id"],
            "agent_registry_version": reservation["agent_registry_version"],
            "agent_role": reservation["agent_role"],
            "adapter_version": reservation["adapter_version"],
            "source_branch": reservation["source_branch"],
            "source_sha": reservation["source_sha"],
            "task_contract_sha256": reservation["task_contract_sha256"],
            "model_input_sha256": reservation["model_input_sha256"],
            "data_classification": reservation["data_classification"],
            "requested_input_tokens": reservation["requested_input_tokens"],
            "requested_output_tokens": reservation["requested_output_tokens"],
            "estimated_cost_vnd_minor": reservation["estimated_cost_vnd_minor"],
        }
        if any(payload.get(key) != expected for key, expected in immutable_bindings.items()):
            raise ProviderCredentialBrokerError(
                "The current source-bound task no longer matches the provider reservation."
            )
        if intent.approval_request_hash == "":
            raise ProviderCredentialBrokerError("The exact provider approval fingerprint is missing.")

        now = datetime.now(timezone.utc).isoformat(timespec="microseconds")
        grant = self.approval_executor.get_approval(reservation["approval_id"])
        if (
            grant is None
            or grant.status != "active"
            or grant.action != "call_ai_provider"
            or grant.action_class != "financial"
            or grant.target != f"{intent.provider_name}:{intent.model_name}"
            or grant.request_hash != intent.approval_request_hash
            or grant.max_uses != 1
            or grant.use_count != 1
            or grant.max_amount_minor is None
            or grant.max_amount_minor < reservation["estimated_cost_vnd_minor"]
            or grant.currency != "VND"
            or grant.expires_at <= now
        ):
            raise ProviderCredentialBrokerError(
                "The exact one-shot owner approval is no longer active or does not match this run."
            )

        budget = self.approval_executor.get_reservation_by_key(
            reservation["approval_budget_key"]
        )
        if (
            budget is None
            or budget.reservation_id != reservation["budget_reservation_id"]
            or budget.approval_id != reservation["approval_id"]
            or budget.status != "reserved"
            or budget.action != "call_ai_provider"
            or budget.target != f"{intent.provider_name}:{intent.model_name}"
            or budget.scope != f"provider_{intent.provider_name}"
            or budget.currency != "VND"
            or budget.amount_minor != reservation["estimated_cost_vnd_minor"]
        ):
            raise ProviderCredentialBrokerError(
                "The exact VND budget reservation is no longer active."
            )

        try:
            # Read only after every identity, source, consent, policy, approval and budget check.
            secret = self.credential_store.get_secret(intent.provider_name)
        except CredentialStoreError:
            raise ProviderCredentialBrokerError(
                "The local operating-system keyring has no usable credential for this provider."
            ) from None
        except Exception:
            raise ProviderCredentialBrokerError(
                "The local credential backend failed; no provider request was sent."
            ) from None

        try:
            claimed = policies.claim_credential_for_dispatch(
                reservation_id,
                actor=actor,
            )
        except Exception:
            # Do not return the in-memory secret if the one-time durable marker failed.
            secret = None
            raise ProviderCredentialBrokerError(
                "The one-time credential handoff could not be safely committed."
            ) from None

        if not claimed.get("credential_issued"):
            secret = None
            raise ProviderCredentialBrokerError(
                "The provider reservation did not confirm its one-time credential marker."
            )

        return ProviderCredentialLease(
            reservation_id=reservation_id,
            provider_name=intent.provider_name,
            model_name=intent.model_name,
            agent_id=intent.agent_id,
            api_key=secret,
            model_input_json=intent.model_input_json,
            model_input_sha256=intent.model_input_sha256,
            requested_input_tokens=intent.requested_input_tokens,
            requested_output_tokens=intent.requested_output_tokens,
            _seal=_BROKER_LEASE_SEAL,
        )

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
from typing import Any

from .approvals import ApprovalExecutor
from .council_review_dispatch import CouncilReviewProviderDispatchCoordinator
from .council_review_execution import (
    CouncilExecutionReceiptError,
    CouncilExecutionReceiptSigner,
    CouncilExecutionReceiptVerifier,
    SignedCouncilExecutionReceipt,
)
from .council_review_ledger import CouncilReviewLedger, CouncilReviewLedgerError
from .openai_responses_adapter import (
    ProviderAdapterError,
    ProviderDispatchExecutionService,
    ProviderExecutionReceipt,
)
from .provider_dispatch import ProviderDispatchPolicyError, ProviderDispatchPolicyLedger
from .provider_dispatch_intent import PreparedProviderDispatch, ProviderDispatchIntentError
from .provider_pricing import ProviderCostQuote, ProviderModelPricingLedger, ProviderPricingError


class CouncilReviewExecutionOrchestrationError(RuntimeError):
    """A source-bound Council review could not prepare, reserve or attest execution."""


@dataclass(frozen=True, slots=True)
class PreparedCouncilProviderExecution:
    """Exact preview bound to one assignment, provider input and immutable price quote."""

    assignment_id: str
    round_id: str
    run_id: str
    agent_id: str
    pricing_schedule_id: str
    quote: ProviderCostQuote
    intent: PreparedProviderDispatch = field(repr=False)
    data_classification: str = "public_business_information"
    provider_sharing_consent: bool = True


@dataclass(frozen=True, slots=True)
class CouncilReviewExecutionResult:
    """One settled reviewer execution plus its verified signed receipt; output is not persisted."""

    reservation_id: str
    assignment_id: str
    receipt_id: str
    signed_receipt: dict[str, Any] = field(repr=False)
    review_output: str = field(repr=False)
    output_sha256: str = ""

    def workflow_payload(self) -> dict[str, Any]:
        """Return only the signed receipt and exact output required by the vote receiver."""
        return {
            "signed_receipt": self.signed_receipt,
            "review_output": self.review_output,
        }


class CouncilReviewExecutionService:
    """Join Council assignments to the existing spend, credential, executor and receipt path.

    This is a trusted in-process service, not an HTTP endpoint. It never creates a
    parallel budget or credential mechanism. Provider execution is disabled by default;
    enabling it requires a separate action-specific owner authorization and trusted
    host configuration. No request body, workflow output or caller boolean can turn it on.
    """

    def __init__(
        self,
        *,
        coordinator: CouncilReviewProviderDispatchCoordinator,
        ledger: CouncilReviewLedger,
        policies: ProviderDispatchPolicyLedger,
        pricing_ledger: ProviderModelPricingLedger,
        approval_executor: ApprovalExecutor,
        provider_executor: ProviderDispatchExecutionService,
        receipt_signer: CouncilExecutionReceiptSigner,
        receipt_verifier: CouncilExecutionReceiptVerifier,
        provider_execution_enabled: bool = False,
    ) -> None:
        if not isinstance(coordinator, CouncilReviewProviderDispatchCoordinator):
            raise TypeError("coordinator must be a CouncilReviewProviderDispatchCoordinator.")
        if not isinstance(ledger, CouncilReviewLedger):
            raise TypeError("ledger must be a CouncilReviewLedger.")
        if not isinstance(policies, ProviderDispatchPolicyLedger):
            raise TypeError("policies must be a ProviderDispatchPolicyLedger.")
        if not isinstance(pricing_ledger, ProviderModelPricingLedger):
            raise TypeError("pricing_ledger must be a ProviderModelPricingLedger.")
        if not isinstance(approval_executor, ApprovalExecutor):
            raise TypeError("approval_executor must be an ApprovalExecutor.")
        if not isinstance(provider_executor, ProviderDispatchExecutionService):
            raise TypeError("provider_executor must be a ProviderDispatchExecutionService.")
        if not isinstance(receipt_signer, CouncilExecutionReceiptSigner):
            raise TypeError("receipt_signer must be a CouncilExecutionReceiptSigner.")
        if not isinstance(receipt_verifier, CouncilExecutionReceiptVerifier):
            raise TypeError("receipt_verifier must be a CouncilExecutionReceiptVerifier.")
        if not isinstance(provider_execution_enabled, bool):
            raise TypeError("provider_execution_enabled must be a boolean.")
        database_paths = {
            coordinator.council_ledger.database_path,
            ledger.database_path,
            policies.database_path,
            pricing_ledger.database_path,
            provider_executor.policies.database_path,
            provider_executor.pricing_ledger.database_path,
            provider_executor.broker.coordinator.policies.database_path,
            receipt_verifier.ledger.database_path,
            receipt_verifier.policies.database_path,
            receipt_verifier.signature_store.database_path,
        }
        if len(database_paths) != 1:
            raise ValueError("All Council, provider, pricing, approval and receipt stores must share one database.")
        if coordinator.council_ledger.database_path != ledger.database_path:
            raise ValueError("The coordinator and execution service must use the same Council ledger.")
        if coordinator.policies is not policies or provider_executor.policies is not policies:
            raise ValueError("All components must use the same provider dispatch policy ledger.")
        if provider_executor.pricing_ledger is not pricing_ledger:
            raise ValueError("The provider executor and orchestration service must use the same pricing ledger.")
        if provider_executor.approval_executor is not approval_executor:
            raise ValueError("The provider executor and orchestration service must use the same ApprovalExecutor.")
        if provider_executor.broker.coordinator is not coordinator:
            raise ValueError("The credential broker must revalidate the exact Council-aware coordinator.")
        if receipt_verifier.ledger is not ledger or receipt_verifier.policies is not policies:
            raise ValueError("The trusted receipt verifier must use the same Council and provider ledgers.")

        self.coordinator = coordinator
        self.ledger = ledger
        self.policies = policies
        self.pricing_ledger = pricing_ledger
        self.approval_executor = approval_executor
        self.provider_executor = provider_executor
        self.receipt_signer = receipt_signer
        self.receipt_verifier = receipt_verifier
        self.provider_execution_enabled = provider_execution_enabled

    def prepare(
        self,
        *,
        run_id: str,
        authenticated_agent_id: str,
        pricing_schedule_id: str,
        requested_input_tokens: int,
        requested_output_tokens: int,
        provider_sharing_consent: bool,
    ) -> PreparedCouncilProviderExecution:
        """Create a deterministic exact-price preview. This method does not reserve or spend."""
        if provider_sharing_consent is not True:
            raise CouncilReviewExecutionOrchestrationError(
                "Explicit provider-sharing consent is required before preparation."
            )
        try:
            assignment = self.ledger.get_assignment_by_run_id(run_id)
            if assignment is None or assignment.get("agent_id") != authenticated_agent_id:
                raise CouncilReviewExecutionOrchestrationError(
                    "The authenticated reviewer does not own this immutable Council assignment."
                )
            review_round = self.ledger.get_round(assignment["round_id"])
            if self.ledger.get_round_status(assignment["round_id"]) != "awaiting_votes":
                raise CouncilReviewExecutionOrchestrationError(
                    "All three mandatory reviewer assignments must exist and the round must accept votes."
                )
            schedule = self.pricing_ledger.get_schedule(pricing_schedule_id)
            if (
                schedule is None
                or not schedule.get("owner_confirmed")
                or schedule.get("provider_name") != assignment.get("provider_id")
                or schedule.get("model_name") != assignment.get("model_id")
            ):
                raise CouncilReviewExecutionOrchestrationError(
                    "An owner-confirmed price schedule for the exact assigned provider/model is required."
                )
            quote = self.pricing_ledger.quote_reservation_ceiling(
                pricing_schedule_id,
                input_tokens=requested_input_tokens,
                output_tokens=requested_output_tokens,
            )
            intent = self.coordinator.prepare(
                run_id=run_id,
                authenticated_agent_id=authenticated_agent_id,
                data_classification="public_business_information",
                provider_sharing_consent=True,
                requested_input_tokens=requested_input_tokens,
                requested_output_tokens=requested_output_tokens,
                estimated_cost_vnd_minor=quote.estimated_cost_vnd_minor,
            )
        except (ProviderPricingError, ProviderDispatchPolicyError, ProviderDispatchIntentError, CouncilReviewLedgerError):
            raise CouncilReviewExecutionOrchestrationError(
                "The assigned reviewer, current round, provider policy or owner price quote is no longer eligible."
            ) from None

        if (
            intent.provider_name != assignment["provider_id"]
            or intent.model_name != assignment["model_id"]
            or intent.agent_id != assignment["agent_id"]
            or intent.run_id != assignment["run_id"]
            or intent.task_contract_sha256 != assignment["task_contract_sha256"]
            or quote.provider_name != assignment["provider_id"]
            or quote.model_name != assignment["model_id"]
            or quote.estimated_cost_vnd_minor != intent.estimated_cost_vnd_minor
        ):
            raise CouncilReviewExecutionOrchestrationError(
                "The provider intent or immutable price quote differs from the assigned reviewer."
            )
        return PreparedCouncilProviderExecution(
            assignment_id=assignment["assignment_id"],
            round_id=review_round["round_id"],
            run_id=assignment["run_id"],
            agent_id=assignment["agent_id"],
            pricing_schedule_id=pricing_schedule_id,
            quote=quote,
            intent=intent,
        )

    def reserve(
        self,
        prepared: PreparedCouncilProviderExecution,
        *,
        approval_id: str,
        actor: str,
    ) -> dict[str, Any]:
        """Use the existing one-shot approval and VND budget path, then bind the exact price."""
        if not isinstance(prepared, PreparedCouncilProviderExecution):
            raise TypeError("prepared must be a PreparedCouncilProviderExecution.")
        assignment = self.ledger.get_assignment_by_run_id(prepared.run_id)
        if (
            assignment is None
            or assignment.get("assignment_id") != prepared.assignment_id
            or assignment.get("round_id") != prepared.round_id
            or assignment.get("agent_id") != prepared.agent_id
        ):
            raise CouncilReviewExecutionOrchestrationError(
                "Prepared provider intent no longer matches the immutable Council assignment."
            )
        schedule = self.pricing_ledger.get_schedule(prepared.pricing_schedule_id)
        if (
            schedule is None
            or not schedule.get("owner_confirmed")
            or schedule.get("provider_name") != assignment["provider_id"]
            or schedule.get("model_name") != assignment["model_id"]
        ):
            raise CouncilReviewExecutionOrchestrationError(
                "The prepared owner-confirmed model price schedule is no longer eligible."
            )
        current_quote = self.pricing_ledger.quote_reservation_ceiling(
            prepared.pricing_schedule_id,
            input_tokens=prepared.intent.requested_input_tokens,
            output_tokens=prepared.intent.requested_output_tokens,
        )
        if (
            current_quote.pricing_schedule_id != prepared.quote.pricing_schedule_id
            or current_quote.price_version != prepared.quote.price_version
            or current_quote.estimated_cost_vnd_minor != prepared.quote.estimated_cost_vnd_minor
            or current_quote.estimated_cost_vnd_minor != prepared.intent.estimated_cost_vnd_minor
        ):
            raise CouncilReviewExecutionOrchestrationError(
                "The exact owner-approved model price changed after preparation; create a new preview."
            )
        if self.ledger.get_round_status(prepared.round_id) != "awaiting_votes":
            raise CouncilReviewExecutionOrchestrationError(
                "The Council review round is no longer accepting provider reservations."
            )
        try:
            reservation = self.coordinator.reserve(
                approval_executor=self.approval_executor,
                approval_id=approval_id,
                run_id=prepared.run_id,
                authenticated_agent_id=prepared.agent_id,
                data_classification=prepared.data_classification,
                provider_sharing_consent=prepared.provider_sharing_consent,
                requested_input_tokens=prepared.intent.requested_input_tokens,
                requested_output_tokens=prepared.intent.requested_output_tokens,
                estimated_cost_vnd_minor=prepared.quote.estimated_cost_vnd_minor,
                idempotency_key=f"council-review-{prepared.assignment_id}",
                actor=actor,
            )
        except (ProviderDispatchIntentError, ProviderDispatchPolicyError):
            raise CouncilReviewExecutionOrchestrationError(
                "The existing exact-scope owner approval or VND reservation gate rejected this Council dispatch."
            ) from None

        # If binding fails after the VND reservation commits, the reservation remains held
        # but cannot reach the credential broker or provider executor. Reconciliation is
        # required; this service never retries a reservation or silently changes its price.
        try:
            binding = self.pricing_ledger.bind_schedule_to_reservation(
                reservation["reservation_id"],
                pricing_schedule_id=prepared.pricing_schedule_id,
                dispatch_ledger=self.policies,
                actor=actor,
            )
        except ProviderPricingError:
            raise CouncilReviewExecutionOrchestrationError(
                "The VND reservation exists but the exact price binding failed; it remains non-executable and requires reconciliation."
            ) from None
        return {
            **reservation,
            "pricing_binding": binding,
            "provider_dispatch_enabled": False,
            "execution_enabled": False,
            "note": "Owner-approved VND reservation and exact price binding recorded; no provider credential was fetched and no model request was sent.",
        }

    async def execute_and_attest(
        self,
        reservation_id: str,
        *,
        authenticated_agent_id: str,
    ) -> CouncilReviewExecutionResult:
        """Execute once and attest only when trusted host configuration explicitly enables it."""
        if not self.provider_execution_enabled:
            raise CouncilReviewExecutionOrchestrationError(
                "Council provider execution is disabled. No credential was fetched and no provider request was sent."
            )
        reservation = self.policies.get_reservation(reservation_id)
        if reservation is None:
            raise CouncilReviewExecutionOrchestrationError("The provider reservation was not found.")
        assignment = self.ledger.get_assignment_by_run_id(reservation["run_id"])
        if (
            assignment is None
            or assignment.get("agent_id") != authenticated_agent_id
            or assignment.get("assignment_id") is None
            or assignment.get("round_id") is None
            or reservation.get("agent_id") != assignment.get("agent_id")
            or reservation.get("agent_role") != assignment.get("role")
            or reservation.get("provider_name") != assignment.get("provider_id")
            or reservation.get("model_name") != assignment.get("model_id")
            or reservation.get("task_contract_sha256") != assignment.get("task_contract_sha256")
            or reservation.get("status") != "reserved"
        ):
            raise CouncilReviewExecutionOrchestrationError(
                "The reserved provider dispatch no longer matches an active Council assignment."
            )
        if self.ledger.get_round_status(assignment["round_id"]) != "awaiting_votes":
            raise CouncilReviewExecutionOrchestrationError(
                "The Council round is stale, expired, blocked or no longer accepting reviewer execution."
            )
        try:
            execution: ProviderExecutionReceipt = await self.provider_executor.execute_provider(
                reservation_id,
                authenticated_agent_id=authenticated_agent_id,
            )
        except ProviderAdapterError:
            raise CouncilReviewExecutionOrchestrationError(
                "The shared one-attempt provider executor rejected or could not complete this review. Do not retry."
            ) from None

        try:
            signed = self.receipt_signer.issue(
                ledger=self.ledger,
                policies=self.policies,
                assignment_id=assignment["assignment_id"],
                execution=execution,
            )
            verified = self.receipt_verifier.verify_and_record(signed)
        except (CouncilExecutionReceiptError, CouncilReviewLedgerError, ProviderDispatchPolicyError):
            raise CouncilReviewExecutionOrchestrationError(
                "The provider attempt has already settled; its Council receipt could not be attested. Do not retry the provider call."
            ) from None
        if (
            verified.get("verification_status") != "verified"
            or verified.get("receipt_sha256") != signed.evidence_sha256
            or verified.get("output_sha256")
                != hashlib.sha256(execution.output_text.encode("utf-8")).hexdigest()
        ):
            raise CouncilReviewExecutionOrchestrationError(
                "The signed provider execution attestation did not verify against the settled Council record."
            )
        return CouncilReviewExecutionResult(
            reservation_id=reservation_id,
            assignment_id=assignment["assignment_id"],
            receipt_id=verified["receipt_id"],
            signed_receipt=signed.to_dict(),
            review_output=execution.output_text,
            output_sha256=verified["output_sha256"],
        )

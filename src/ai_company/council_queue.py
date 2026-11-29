from __future__ import annotations

import asyncio
from uuid import UUID
from typing import Any

from .agents import BusinessOrchestrator
from .config import Settings
from .privacy import ProviderDataPolicyError, validate_review_data_policy
from .providers import LLMGateway
from .storage import Store
from .worker import SafeTaskError
from .llm.review_sharing import BusinessReviewSharingAdmin
from .llm.spend_ledger import ProviderSpendAdmin
from .work_queue import WorkItem, WorkQueue


_PAYLOAD_KEYS = {
    "objective",
    "constraints",
    "data_scope",
    "provider_sharing_consent",
    "evidence_claim_ids",
}
_DATA_SCOPES = {
    "unclassified",
    "public_business_information",
    "confidential",
    "personal_or_sensitive",
}


def normalize_council_review_payload(
    payload: dict[str, Any],
    settings: Settings,
) -> dict[str, Any]:
    """Validate a council job without persisting or forwarding unsafe input."""
    if not isinstance(payload, dict) or set(payload) != _PAYLOAD_KEYS:
        raise ValueError("Council review payload has an invalid field set.")

    objective = payload["objective"]
    if not isinstance(objective, str):
        raise ValueError("objective must be a string.")
    objective = objective.strip()
    if not 10 <= len(objective) <= 5000:
        raise ValueError("objective must contain 10-5000 characters.")

    constraints = payload["constraints"]
    if not isinstance(constraints, list) or len(constraints) > 20:
        raise ValueError("constraints must be a list containing at most 20 strings.")
    normalized_constraints: list[str] = []
    for item in constraints:
        if not isinstance(item, str):
            raise ValueError("Every constraint must be a string.")
        item = item.strip()
        if not 1 <= len(item) <= 500:
            raise ValueError("Each constraint must contain 1-500 characters.")
        normalized_constraints.append(item)

    data_scope = payload["data_scope"]
    if not isinstance(data_scope, str) or data_scope not in _DATA_SCOPES:
        raise ValueError("data_scope is not supported.")

    consent = payload["provider_sharing_consent"]
    if not isinstance(consent, bool):
        raise ValueError("provider_sharing_consent must be a boolean.")

    claim_ids = payload["evidence_claim_ids"]
    if not isinstance(claim_ids, list) or len(claim_ids) > 10:
        raise ValueError("evidence_claim_ids must be a list containing at most 10 UUIDs.")
    normalized_claim_ids: list[str] = []
    for claim_id in claim_ids:
        if not isinstance(claim_id, str) or len(claim_id) != 36:
            raise ValueError("evidence_claim_ids must contain canonical UUID strings.")
        try:
            canonical = str(UUID(claim_id))
        except ValueError as exc:
            raise ValueError("evidence_claim_ids must contain canonical UUID strings.") from exc
        if canonical != claim_id:
            raise ValueError("evidence_claim_ids must contain canonical UUID strings.")
        normalized_claim_ids.append(canonical)
    if len(set(normalized_claim_ids)) != len(normalized_claim_ids):
        raise ValueError("evidence_claim_ids must not contain duplicates.")

    validate_review_data_policy(
        objective,
        normalized_constraints,
        demo_mode=settings.demo_mode,
        data_scope=data_scope,
        provider_sharing_consent=consent,
    )
    return {
        "objective": objective,
        "constraints": normalized_constraints,
        "data_scope": data_scope,
        "provider_sharing_consent": consent,
        "evidence_claim_ids": normalized_claim_ids,
    }


def enqueue_council_review(
    queue: WorkQueue,
    settings: Settings,
    payload: dict[str, Any],
    *,
    idempotency_key: str,
) -> WorkItem:
    """Persist an allowlisted, pre-screened council job with no automatic billable retry."""
    normalized = normalize_council_review_payload(payload, settings)
    return queue.enqueue(
        "business_opportunity_review",
        normalized,
        idempotency_key=idempotency_key,
        max_attempts=1,
        max_outstanding=10,
    )


class CouncilReviewTaskHandler:
    """Run one queued multi-provider review; this handler has no external-write tools."""

    def __init__(
        self,
        settings: Settings,
        gateway: LLMGateway,
        store: Store,
        *,
        provider_spend_admin: ProviderSpendAdmin | None = None,
        review_sharing_admin: BusinessReviewSharingAdmin | None = None,
    ) -> None:
        self.settings = settings
        self.orchestrator = BusinessOrchestrator(
            settings,
            gateway,
            store,
            provider_spend_admin=provider_spend_admin,
            review_sharing_admin=review_sharing_admin,
        )
        self._semaphore = asyncio.Semaphore(settings.max_concurrent_reviews)

    async def handle(self, item: WorkItem) -> dict[str, Any]:
        try:
            payload = normalize_council_review_payload(item.payload, self.settings)
        except ProviderDataPolicyError as exc:
            raise SafeTaskError("provider_data_policy_blocked") from exc
        except (TypeError, ValueError) as exc:
            raise SafeTaskError("invalid_council_review_payload") from exc

        async with self._semaphore:
            return await self.orchestrator.review_opportunity(
                payload["objective"],
                payload["constraints"],
                data_scope=payload["data_scope"],
                provider_sharing_consent=payload["provider_sharing_consent"],
                evidence_claim_ids=payload["evidence_claim_ids"],
            )

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping
from urllib.parse import urlsplit


OPPORTUNITY_WEIGHTS: Mapping[str, int] = MappingProxyType({
    "customer_pain": 20,
    "willingness_to_pay": 20,
    "acquisition_reachability": 15,
    "differentiation": 10,
    "delivery_feasibility": 10,
    "gross_margin_potential": 15,
    "risk_manageability": 10,
})
_OPPORTUNITY_ID = re.compile(r"^[a-z][a-z0-9_]{1,63}$")


@dataclass(frozen=True)
class Opportunity:
    """Evidence-backed business hypothesis; a score is not proof of demand."""

    opportunity_id: str
    name: str
    sector: str
    target_buyer: str
    revenue_model: str
    scores: Mapping[str, int]
    evidence_confidence: float
    evidence_refs: tuple[str, ...] = ()
    hard_blockers: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.opportunity_id, str) or not _OPPORTUNITY_ID.fullmatch(
            self.opportunity_id
        ):
            raise ValueError("opportunity_id must be a lowercase identifier.")
        for field_name, value, maximum in (
            ("name", self.name, 160),
            ("sector", self.sector, 80),
            ("target_buyer", self.target_buyer, 240),
            ("revenue_model", self.revenue_model, 160),
        ):
            if not isinstance(value, str) or not 1 <= len(value.strip()) <= maximum:
                raise ValueError(f"{field_name} must contain 1-{maximum} non-whitespace characters.")
        if not isinstance(self.scores, Mapping) or set(self.scores) != set(OPPORTUNITY_WEIGHTS):
            raise ValueError("scores must contain exactly the configured opportunity criteria.")
        for criterion, score in self.scores.items():
            if isinstance(score, bool) or not isinstance(score, int) or not 1 <= score <= 5:
                raise ValueError(f"{criterion} score must be an integer from 1 to 5.")
        if (
            isinstance(self.evidence_confidence, bool)
            or not isinstance(self.evidence_confidence, (int, float))
            or not math.isfinite(self.evidence_confidence)
            or not 0.0 <= self.evidence_confidence <= 1.0
        ):
            raise ValueError("evidence_confidence must be a finite number from 0.0 to 1.0.")
        if not isinstance(self.evidence_refs, tuple):
            raise ValueError("evidence_refs must be a tuple of HTTPS URLs.")
        for reference in self.evidence_refs:
            parsed = urlsplit(reference) if isinstance(reference, str) else None
            if (
                parsed is None
                or parsed.scheme != "https"
                or not parsed.hostname
                or parsed.username is not None
                or parsed.password is not None
                or parsed.fragment
            ):
                raise ValueError("each evidence reference must be an HTTPS URL without credentials or fragment.")
        if not isinstance(self.hard_blockers, tuple) or any(
            not isinstance(item, str) or not item.strip() or len(item) > 160
            for item in self.hard_blockers
        ):
            raise ValueError("hard_blockers must be a tuple of non-empty labels.")


@dataclass(frozen=True)
class OpportunityScore:
    opportunity_id: str
    weighted_score: float
    confidence_adjusted_score: float
    evidence_confidence: float
    evidence_count: int
    hard_blockers: tuple[str, ...]

    @property
    def has_unresolved_blockers(self) -> bool:
        return bool(self.hard_blockers)


def score_opportunity(opportunity: Opportunity) -> OpportunityScore:
    """Return a 0-100 weighted score and confidence-discounted research score.

    Each criterion is rated 1-5. Weights sum to 100. Confidence discounts the
    score but never makes missing evidence look like a verified opportunity.
    """
    weighted_score = sum(
        OPPORTUNITY_WEIGHTS[key] * opportunity.scores[key] / 5
        for key in OPPORTUNITY_WEIGHTS
    )
    # An evidence-free claim cannot receive a positive confidence-adjusted score.
    confidence = opportunity.evidence_confidence if opportunity.evidence_refs else 0.0
    adjusted = weighted_score * confidence
    return OpportunityScore(
        opportunity_id=opportunity.opportunity_id,
        weighted_score=round(weighted_score, 2),
        confidence_adjusted_score=round(adjusted, 2),
        evidence_confidence=round(confidence, 4),
        evidence_count=len(opportunity.evidence_refs),
        hard_blockers=opportunity.hard_blockers,
    )


def rank_opportunities(opportunities: tuple[Opportunity, ...]) -> tuple[OpportunityScore, ...]:
    """Rank hypotheses deterministically; unresolved blockers remain visible."""
    if not isinstance(opportunities, tuple):
        raise ValueError("opportunities must be supplied as a tuple.")
    identifiers = [item.opportunity_id for item in opportunities]
    if len(identifiers) != len(set(identifiers)):
        raise ValueError("opportunity IDs must be unique.")
    scored = [score_opportunity(item) for item in opportunities]
    return tuple(sorted(
        scored,
        key=lambda item: (
            -item.confidence_adjusted_score,
            -item.weighted_score,
            item.opportunity_id,
        ),
    ))

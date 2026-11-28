import pytest

from ai_company.opportunity_portfolio import (
    OPPORTUNITY_WEIGHTS,
    Opportunity,
    rank_opportunities,
    score_opportunity,
)


def make_opportunity(
    opportunity_id="data_ops_service",
    *,
    confidence=0.8,
    refs=("https://example.com/evidence",),
    blockers=(),
):
    return Opportunity(
        opportunity_id=opportunity_id,
        name="Data operations service",
        sector="Business services",
        target_buyer="Small online merchants",
        revenue_model="Fixed-price service",
        scores={
            "customer_pain": 4,
            "willingness_to_pay": 3,
            "acquisition_reachability": 4,
            "differentiation": 3,
            "delivery_feasibility": 5,
            "gross_margin_potential": 4,
            "risk_manageability": 4,
        },
        evidence_confidence=confidence,
        evidence_refs=refs,
        hard_blockers=blockers,
    )


def test_weights_sum_to_one_hundred():
    assert sum(OPPORTUNITY_WEIGHTS.values()) == 100


def test_score_is_weighted_and_confidence_adjusted():
    opportunity = make_opportunity()
    result = score_opportunity(opportunity)

    assert result.weighted_score == 76.0
    assert result.confidence_adjusted_score == 60.8
    assert result.evidence_count == 1


def test_evidence_free_hypothesis_is_discounted_to_zero():
    result = score_opportunity(make_opportunity(refs=(), confidence=1.0))

    assert result.weighted_score > 0
    assert result.confidence_adjusted_score == 0
    assert result.evidence_confidence == 0


def test_blockers_are_preserved_not_hidden_by_a_high_score():
    result = score_opportunity(make_opportunity(blockers=("owner_account_required",)))

    assert result.confidence_adjusted_score > 0
    assert result.has_unresolved_blockers
    assert result.hard_blockers == ("owner_account_required",)


def test_rank_is_deterministic_and_uses_confidence_adjusted_score():
    low_confidence = make_opportunity("low_confidence", confidence=0.2)
    high_confidence = make_opportunity("high_confidence", confidence=0.9)

    ranked = rank_opportunities((low_confidence, high_confidence))

    assert [item.opportunity_id for item in ranked] == ["high_confidence", "low_confidence"]


def test_duplicate_ids_are_rejected():
    item = make_opportunity()

    with pytest.raises(ValueError, match="unique"):
        rank_opportunities((item, item))


@pytest.mark.parametrize("score", [0, 6, True, 2.5])
def test_criterion_scores_reject_invalid_values(score):
    item = make_opportunity()
    invalid_scores = dict(item.scores)
    invalid_scores["customer_pain"] = score

    with pytest.raises(ValueError, match="integer from 1 to 5"):
        Opportunity(
            opportunity_id=item.opportunity_id,
            name=item.name,
            sector=item.sector,
            target_buyer=item.target_buyer,
            revenue_model=item.revenue_model,
            scores=invalid_scores,
            evidence_confidence=item.evidence_confidence,
            evidence_refs=item.evidence_refs,
        )


def test_invalid_source_url_is_rejected():
    item = make_opportunity()

    with pytest.raises(ValueError, match="HTTPS URL"):
        Opportunity(
            opportunity_id=item.opportunity_id,
            name=item.name,
            sector=item.sector,
            target_buyer=item.target_buyer,
            revenue_model=item.revenue_model,
            scores=item.scores,
            evidence_confidence=item.evidence_confidence,
            evidence_refs=("http://example.com/not-secure",),
        )


def test_confidence_must_be_finite_and_between_zero_and_one():
    item = make_opportunity()

    with pytest.raises(ValueError, match="finite number"):
        Opportunity(
            opportunity_id=item.opportunity_id,
            name=item.name,
            sector=item.sector,
            target_buyer=item.target_buyer,
            revenue_model=item.revenue_model,
            scores=item.scores,
            evidence_confidence=float("nan"),
        )

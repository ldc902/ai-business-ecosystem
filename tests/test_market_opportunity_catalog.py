from __future__ import annotations

import pytest

from ai_company.market_opportunity_catalog import (
    OPPORTUNITY_CATALOG,
    OPPORTUNITY_BY_ID,
    PORTFOLIO_RESEARCH_DATE,
    SOURCE_URLS,
    get_opportunity,
    rank_research_candidates,
)


def test_catalog_has_unique_ids_and_known_evidence_sources() -> None:
    identifiers = [item.opportunity_id for item in OPPORTUNITY_CATALOG]
    assert len(identifiers) == len(set(identifiers))
    assert set(identifiers) == set(OPPORTUNITY_BY_ID)
    assert PORTFOLIO_RESEARCH_DATE == "2026-11-28"
    for item in OPPORTUNITY_CATALOG:
        assert item.evidence_refs
        assert all(url.startswith("https://") for url in item.evidence_refs)
        assert item.hard_blockers


def test_finance_ops_is_current_research_priority_not_market_proof() -> None:
    ranked = rank_research_candidates()
    assert ranked[0].opportunity_id == "finance_ops_exception_desk"
    assert ranked[0].weighted_score == 69.0
    assert ranked[0].confidence_adjusted_score == 31.05
    assert ranked[0].has_unresolved_blockers is True


def test_human_first_lead_recovery_is_kept_but_competition_is_visible() -> None:
    opportunity = get_opportunity("human_first_lead_recovery_audit")
    assert len(opportunity.evidence_refs) == 4
    assert any("incumbents" in item for item in opportunity.hard_blockers)
    ranked = {item.opportunity_id: item for item in rank_research_candidates()}
    assert ranked[opportunity.opportunity_id].confidence_adjusted_score < 31.05


def test_generic_csv_is_not_over_prioritized_despite_easy_delivery() -> None:
    ranked = {item.opportunity_id: item for item in rank_research_candidates()}
    generic = ranked["generic_csv_quality_tools"]
    assert generic.weighted_score == 56.0
    assert generic.confidence_adjusted_score == 11.2
    assert generic.has_unresolved_blockers is True


def test_unknown_opportunity_lookup_fails_closed() -> None:
    with pytest.raises(KeyError, match="Unknown research opportunity"):
        get_opportunity("create_anything")
    with pytest.raises(KeyError, match="Unknown research opportunity"):
        get_opportunity(None)  # type: ignore[arg-type]


def test_source_registry_is_small_and_explicit() -> None:
    assert set(SOURCE_URLS) == {
        "datos_smb_finance_2026",
        "quo_callback_study_2026",
        "jobber_automations",
        "reddit_cleaning_followup",
        "reddit_smallbusiness_followup",
        "sku_io_ops_index_2026",
        "openrefine",
        "csvkit",
    }

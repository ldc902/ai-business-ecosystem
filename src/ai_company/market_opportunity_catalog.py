from __future__ import annotations

from types import MappingProxyType
from typing import Mapping

from .opportunity_portfolio import Opportunity, OpportunityScore, rank_opportunities


PORTFOLIO_RESEARCH_DATE = "2026-11-28"

# Public evidence sources used for the current cross-sector review. Vendor studies
# are labelled as such in the accompanying decision memo; none is purchase proof.
SOURCE_URLS: Mapping[str, str] = MappingProxyType({
    "datos_smb_finance_2026": (
        "https://www.fiserv.com/content/dam/fiserv-ent/final-files/marketing-collateral/"
        "white-papers/datos-smb-case-study-0726.pdf"
    ),
    "quo_callback_study_2026": "https://www.quo.com/blog/small-business-callback-statistics/",
    "jobber_automations": "https://help.getjobber.com/en/articles/automations/",
    "reddit_cleaning_followup": (
        "https://www.reddit.com/r/cleaningbusiness/comments/1xmu551/"
        "simple_missedcall_setup_thats_been_working_for/"
    ),
    "reddit_smallbusiness_followup": (
        "https://www.reddit.com/r/smallbusiness/comments/1reuvvi/"
        "inquiries_and_then_follow_up_how_to_manage_them/"
    ),
    "sku_io_ops_index_2026": "https://www.sku.io/research/ecommerce-ops-pain-index/",
    "openrefine": "https://openrefine.org/",
    "csvkit": "https://csvkit.readthedocs.io/en/latest/",
})


def _scores(**values: int) -> Mapping[str, int]:
    return MappingProxyType(values)


# Scores are explicit internal prioritization judgments, not measured market facts.
# Evidence confidence discounts them and must be recalibrated as new evidence arrives.
OPPORTUNITY_CATALOG: tuple[Opportunity, ...] = (
    Opportunity(
        opportunity_id="finance_ops_exception_desk",
        name="Cross-system finance operations exception desk",
        sector="SMB finance operations",
        target_buyer=(
            "Bookkeeping/accounting service firms and small businesses that reconcile "
            "invoice, payment, and accounting exports across tools"
        ),
        revenue_model="Fixed-scope implementation or local software licence",
        scores=_scores(
            customer_pain=4,
            willingness_to_pay=4,
            acquisition_reachability=3,
            differentiation=3,
            delivery_feasibility=3,
            gross_margin_potential=4,
            risk_manageability=2,
        ),
        evidence_confidence=0.45,
        evidence_refs=(SOURCE_URLS["datos_smb_finance_2026"],),
        hard_blockers=(
            "No real buyer interviews or paid commitments",
            "Financial exports require data minimization and security review",
            "No bank connections, accounting writes, payment decisions, or money movement",
            "Willingness-to-pay evidence is stated preference, not observed purchasing",
        ),
    ),
    Opportunity(
        opportunity_id="human_first_lead_recovery_audit",
        name="Human-first lead response and quote follow-up audit",
        sector="Home services and local professional services",
        target_buyer="Small contractors and agencies managing inbound leads for service firms",
        revenue_model="Fixed-scope workflow audit and implementation service",
        scores=_scores(
            customer_pain=5,
            willingness_to_pay=3,
            acquisition_reachability=3,
            differentiation=2,
            delivery_feasibility=4,
            gross_margin_potential=4,
            risk_manageability=4,
        ),
        evidence_confidence=0.35,
        evidence_refs=(
            SOURCE_URLS["quo_callback_study_2026"],
            SOURCE_URLS["jobber_automations"],
            SOURCE_URLS["reddit_cleaning_followup"],
            SOURCE_URLS["reddit_smallbusiness_followup"],
        ),
        hard_blockers=(
            "Automated missed-call and quote-follow-up features are already sold by incumbents",
            "Very low-volume firms may be served by free CRM/task tools",
            "No verified willingness to pay for a separate audit or implementation",
            "No telephony, SMS, email, or customer-account integration is authorized",
        ),
    ),
    Opportunity(
        opportunity_id="ecommerce_ops_reconciliation",
        name="Cross-channel ecommerce operations exception reporting",
        sector="E-commerce operations",
        target_buyer="Small and midsize online sellers, operators, and outsourced ecommerce teams",
        revenue_model="Local software licence or setup service",
        scores=_scores(
            customer_pain=4,
            willingness_to_pay=3,
            acquisition_reachability=3,
            differentiation=2,
            delivery_feasibility=4,
            gross_margin_potential=4,
            risk_manageability=4,
        ),
        evidence_confidence=0.30,
        evidence_refs=(SOURCE_URLS["sku_io_ops_index_2026"],),
        hard_blockers=(
            "Evidence is from a vendor's evaluation-call sample, not a representative survey",
            "Incumbent platforms and integrations already solve parts of the workflow",
            "No customer export has been validated",
            "Do not process buyer personal data or claim transaction-level accounting assurance",
        ),
    ),
    Opportunity(
        opportunity_id="generic_csv_quality_tools",
        name="Generic CSV cleaning and schema utilities",
        sector="Developer and data productivity",
        target_buyer="Analysts, developers, freelancers, and small operations teams",
        revenue_model="One-time download or open-source sponsorship",
        scores=_scores(
            customer_pain=2,
            willingness_to_pay=2,
            acquisition_reachability=3,
            differentiation=1,
            delivery_feasibility=5,
            gross_margin_potential=3,
            risk_manageability=5,
        ),
        evidence_confidence=0.20,
        evidence_refs=(
            SOURCE_URLS["openrefine"],
            SOURCE_URLS["csvkit"],
        ),
        hard_blockers=(
            "Strong free open-source substitutes already exist",
            "No audience, marketplace listing, paying customer, or validated price",
            "Generic utility positioning is not differentiated",
        ),
    ),
)

OPPORTUNITY_BY_ID: Mapping[str, Opportunity] = MappingProxyType(
    {item.opportunity_id: item for item in OPPORTUNITY_CATALOG}
)


def get_opportunity(opportunity_id: str) -> Opportunity:
    """Return a known portfolio candidate; never synthesize candidates from user strings."""
    try:
        return OPPORTUNITY_BY_ID[opportunity_id]
    except (KeyError, TypeError):
        raise KeyError("Unknown research opportunity.") from None


def rank_research_candidates() -> tuple[OpportunityScore, ...]:
    """Return the deterministic, confidence-adjusted research-priority ranking."""
    return rank_opportunities(OPPORTUNITY_CATALOG)

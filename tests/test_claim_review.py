import hashlib
import sqlite3
from datetime import datetime, timezone

import pytest

from ai_company.claim_ledger import ClaimCitationInput, ClaimLedger
from ai_company.claim_review import ClaimReviewError, ClaimReviewLedger
from ai_company.source_evidence import EvidenceStore, SourceDocument


NOW = datetime(2026, 11, 28, 4, 0, tzinfo=timezone.utc)


def _claim_with_evidence(database, *, text, quote, path):
    evidence_store = EvidenceStore(database)
    ledger = ClaimLedger(database)
    body = f"Public source. {quote} End of excerpt."
    url = f"https://research.example/{path}"
    evidence = evidence_store.save(
        SourceDocument(
            requested_url=url,
            final_url=url,
            source_host="research.example",
            retrieved_at=NOW.isoformat(),
            status_code=200,
            content_type="text/plain",
            title="Public source",
            text=body,
            content_sha256=hashlib.sha256(body.encode()).hexdigest(),
        )
    )
    claim = ledger.create_claim(
        text,
        claim_kind="source_observation",
        citations=[
            ClaimCitationInput(
                evidence_id=evidence.evidence_id,
                relationship="context",
                excerpt=quote,
            )
        ],
        now=NOW,
    )
    return ledger, claim, evidence


def test_human_review_is_append_only_and_separate_from_source_reference_status(tmp_path):
    database = str(tmp_path / "claim-review.sqlite3")
    _ledger, claim, evidence = _claim_with_evidence(
        database,
        text="The public page documents the settlement export.",
        quote="The page documents a downloadable settlement export for sellers.",
        path="settlement",
    )
    review_ledger = ClaimReviewLedger(database)

    review = review_ledger.record_review(
        claim.claim_id,
        reviewer_id="primary-owner",
        verdict="supports_claim",
        evidence_ids=[evidence.evidence_id],
        rationale="The quoted passage directly describes the export capability.",
        now=NOW,
    )
    second = review_ledger.record_review(
        claim.claim_id,
        reviewer_id="primary-owner",
        verdict="requires_domain_expert",
        evidence_ids=[evidence.evidence_id],
        rationale="The claim also needs a domain expert to assess its practical scope.",
        now=NOW,
    )

    history = review_ledger.list_reviews(claim.claim_id)
    assert review.review_id != second.review_id
    assert len(history) == 2
    assert history[0].review_id == second.review_id
    assert history[1].review_id == review.review_id
    assert review_ledger.latest_review(claim.claim_id) == second

    # Human semantic judgement does not mutate the original claim or its automated status.
    after = _ledger.get_claim(claim.claim_id, now=NOW)
    assert after is not None
    assert after.status == claim.status == "unsubstantiated"
    assert after.evidence[0].relationship == "context"


def test_review_must_reference_evidence_already_attached_to_that_claim(tmp_path):
    database = str(tmp_path / "review-evidence-scope.sqlite3")
    _ledger, claim, _evidence = _claim_with_evidence(
        database,
        text="The source describes seller fees.",
        quote="The source explains one seller fee category and calculation.",
        path="fees",
    )
    _other_ledger, _other_claim, other_evidence = _claim_with_evidence(
        database,
        text="The source describes settlement reports.",
        quote="The source explains a separate settlement report and its fields.",
        path="reports",
    )
    review_ledger = ClaimReviewLedger(database)

    with pytest.raises(ClaimReviewError) as exc:
        review_ledger.record_review(
            claim.claim_id,
            reviewer_id="primary-owner",
            verdict="supports_claim",
            evidence_ids=[other_evidence.evidence_id],
            rationale="This reference does not belong to the selected claim.",
            now=NOW,
        )
    assert exc.value.code == "evidence_not_attached_to_claim"
    assert review_ledger.list_reviews(claim.claim_id) == []


def test_review_rejects_unknown_claim_and_invalid_verdict(tmp_path):
    database = str(tmp_path / "review-validation.sqlite3")
    _ledger, claim, evidence = _claim_with_evidence(
        database,
        text="The source describes seller fees.",
        quote="The source explains one seller fee category and calculation.",
        path="fees",
    )
    review_ledger = ClaimReviewLedger(database)

    with pytest.raises(ClaimReviewError, match="invalid_review_verdict"):
        review_ledger.record_review(
            claim.claim_id,
            reviewer_id="primary-owner",
            verdict="verified",
            evidence_ids=[evidence.evidence_id],
            rationale="A reviewer cannot use a factual verification label here.",
            now=NOW,
        )
    with pytest.raises(ClaimReviewError, match="unknown_claim_id"):
        review_ledger.record_review(
            "00000000-0000-4000-8000-000000000001",
            reviewer_id="primary-owner",
            verdict="supports_claim",
            evidence_ids=[evidence.evidence_id],
            rationale="This claim identifier does not exist in the ledger.",
            now=NOW,
        )


def test_review_rejects_duplicate_missing_or_invalid_evidence_ids(tmp_path):
    database = str(tmp_path / "review-evidence-validation.sqlite3")
    _ledger, claim, evidence = _claim_with_evidence(
        database,
        text="The source describes seller fees.",
        quote="The source explains one seller fee category and calculation.",
        path="fees",
    )
    review_ledger = ClaimReviewLedger(database)
    args = {
        "reviewer_id": "primary-owner",
        "verdict": "supports_claim",
        "rationale": "The quoted passage directly describes the claim.",
        "now": NOW,
    }

    with pytest.raises(ClaimReviewError, match="invalid_evidence_id_count"):
        review_ledger.record_review(claim.claim_id, evidence_ids=[], **args)
    with pytest.raises(ClaimReviewError, match="duplicate_evidence_id"):
        review_ledger.record_review(
            claim.claim_id,
            evidence_ids=[evidence.evidence_id, evidence.evidence_id],
            **args,
        )
    with pytest.raises(ClaimReviewError, match="invalid_evidence_id"):
        review_ledger.record_review(claim.claim_id, evidence_ids=["not-a-uuid"], **args)


def test_review_rationale_is_screened_and_matched_values_are_not_stored(tmp_path):
    database = str(tmp_path / "review-private.sqlite3")
    _ledger, claim, evidence = _claim_with_evidence(
        database,
        text="The source describes seller fees.",
        quote="The source explains one seller fee category and calculation.",
        path="fees",
    )
    review_ledger = ClaimReviewLedger(database)
    private_value = "The seller contact is person@example.com and was verified."
    with pytest.raises(ClaimReviewError) as exc:
        review_ledger.record_review(
            claim.claim_id,
            reviewer_id="primary-owner",
            verdict="supports_claim",
            evidence_ids=[evidence.evidence_id],
            rationale=private_value,
            now=NOW,
        )
    assert exc.value.code == "rationale_sensitive_pattern_detected"
    assert "email_address" in exc.value.categories
    assert private_value not in str(exc.value)
    assert review_ledger.list_reviews(claim.claim_id) == []

    with sqlite3.connect(database) as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM research_claim_semantic_reviews"
        ).fetchone()[0]
    assert count == 0


def test_review_requires_server_supplied_reviewer_identity_and_aware_timestamp(tmp_path):
    database = str(tmp_path / "review-reviewer.sqlite3")
    _ledger, claim, evidence = _claim_with_evidence(
        database,
        text="The source describes seller fees.",
        quote="The source explains one seller fee category and calculation.",
        path="fees",
    )
    review_ledger = ClaimReviewLedger(database)
    base = {
        "claim_id": claim.claim_id,
        "verdict": "supports_claim",
        "evidence_ids": [evidence.evidence_id],
        "rationale": "The selected passage states the same narrow point.",
    }
    with pytest.raises(ClaimReviewError, match="invalid_reviewer_identity"):
        review_ledger.record_review(reviewer_id="", now=NOW, **base)
    with pytest.raises(ClaimReviewError, match="timezone_aware_timestamp_required"):
        review_ledger.record_review(
            reviewer_id="primary-owner",
            now=datetime(2026, 11, 28, 4, 0),
            **base,
        )

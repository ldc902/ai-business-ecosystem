import hashlib
from datetime import datetime, timedelta, timezone

import pytest

from ai_company.claim_ledger import (
    ClaimCitationInput,
    ClaimConflict,
    ClaimLedger,
)
from ai_company.source_evidence import (
    EvidenceStore,
    SourceDocument,
    UNTRUSTED_SOURCE_LABEL,
)


NOW = datetime(2026, 11, 28, 1, 0, tzinfo=timezone.utc)


def _save_evidence(store, *, text, day=28, host="research.example", path="/policy"):
    body = text.encode("utf-8")
    url = f"https://{host}{path}"
    retrieved_at = datetime(2026, 11, day, 0, 0, tzinfo=timezone.utc).isoformat()
    return store.save(
        SourceDocument(
            requested_url=url,
            final_url=url,
            source_host=host,
            retrieved_at=retrieved_at,
            status_code=200,
            content_type="text/plain",
            title="Public research source",
            text=text,
            content_sha256=hashlib.sha256(body).hexdigest(),
            trust_label=UNTRUSTED_SOURCE_LABEL,
        )
    )


def _citation(evidence, relationship, excerpt):
    return ClaimCitationInput(
        evidence_id=evidence.evidence_id,
        relationship=relationship,
        excerpt=excerpt,
    )


def test_claim_requires_exact_excerpt_from_stored_evidence_and_is_source_supported(tmp_path):
    evidence_store = EvidenceStore(str(tmp_path / "research.sqlite3"))
    ledger = ClaimLedger(str(tmp_path / "research.sqlite3"))
    excerpt = "The platform published a revised transaction fee guide."
    evidence = _save_evidence(
        evidence_store,
        text=f"Public policy update. {excerpt} The effective date is stated in the guide.",
    )

    claim = ledger.create_claim(
        "The platform published a revised transaction fee guide.",
        claim_kind="source_observation",
        citations=[_citation(evidence, "supports", excerpt)],
        freshness_days=30,
        now=NOW,
    )

    assert claim.status == "source_supported"
    assert claim.fresh_support_count == 1
    assert claim.fresh_contradiction_count == 0
    assert claim.evidence[0].evidence_id == evidence.evidence_id
    assert claim.evidence[0].source_url == evidence.final_url
    assert claim.evidence[0].content_sha256 == evidence.content_sha256
    assert claim.evidence[0].trust_label == UNTRUSTED_SOURCE_LABEL
    assert claim.evidence[0].is_fresh is True
    assert "not independent verification" in claim.verification_note


def test_fresh_contradictory_evidence_marks_claim_disputed(tmp_path):
    store = EvidenceStore(str(tmp_path / "research.sqlite3"))
    ledger = ClaimLedger(str(tmp_path / "research.sqlite3"))
    support_excerpt = "The published fee percentage is six percent for eligible orders."
    contradiction_excerpt = "The published fee percentage is five percent for eligible orders."
    supporting = _save_evidence(
        store,
        text=f"Official page excerpt: {support_excerpt}",
        host="official.example",
        path="/fees",
    )
    contradicting = _save_evidence(
        store,
        text=f"Different source excerpt: {contradiction_excerpt}",
        host="government.example",
        path="/notice",
    )

    claim = ledger.create_claim(
        "The transaction fee is six percent.",
        claim_kind="source_observation",
        citations=[
            _citation(supporting, "supports", support_excerpt),
            _citation(contradicting, "contradicts", contradiction_excerpt),
        ],
        now=NOW,
    )

    assert claim.status == "disputed"
    assert claim.fresh_support_count == 1
    assert claim.fresh_contradiction_count == 1
    assert {item.relationship for item in claim.evidence} == {"supports", "contradicts"}


def test_old_supporting_evidence_marks_claim_stale(tmp_path):
    store = EvidenceStore(str(tmp_path / "research.sqlite3"))
    ledger = ClaimLedger(str(tmp_path / "research.sqlite3"))
    excerpt = "The seller fee schedule was described in this older page."
    old = _save_evidence(
        store,
        text=f"Archived source: {excerpt}",
        day=1,
    )

    claim = ledger.create_claim(
        "The seller fee schedule has this published structure.",
        claim_kind="source_observation",
        citations=[_citation(old, "supports", excerpt)],
        freshness_days=14,
        now=NOW,
    )

    assert claim.status == "stale"
    assert claim.fresh_support_count == 0
    assert claim.stale_reference_count == 1
    assert claim.evidence[0].is_fresh is False


def test_context_only_evidence_does_not_support_a_claim(tmp_path):
    store = EvidenceStore(str(tmp_path / "research.sqlite3"))
    ledger = ClaimLedger(str(tmp_path / "research.sqlite3"))
    excerpt = "The vendor describes a marketplace reconciliation product."
    evidence = _save_evidence(store, text=f"Vendor text: {excerpt}")

    claim = ledger.create_claim(
        "A hypothesis about the competitive landscape.",
        claim_kind="hypothesis",
        citations=[_citation(evidence, "context", excerpt)],
        now=NOW,
    )

    assert claim.status == "unsubstantiated"
    assert claim.fresh_support_count == 0
    assert claim.fresh_contradiction_count == 0
    assert claim.claim_kind == "hypothesis"


def test_future_timestamp_is_not_treated_as_fresh(tmp_path):
    store = EvidenceStore(str(tmp_path / "research.sqlite3"))
    ledger = ClaimLedger(str(tmp_path / "research.sqlite3"))
    excerpt = "This statement is dated in the future and is not current evidence."
    future = store.save(
        SourceDocument(
            requested_url="https://research.example/future",
            final_url="https://research.example/future",
            source_host="research.example",
            retrieved_at=(NOW + timedelta(days=2)).isoformat(),
            status_code=200,
            content_type="text/plain",
            title="Future timestamp test",
            text=excerpt,
            content_sha256=hashlib.sha256(excerpt.encode()).hexdigest(),
        )
    )

    claim = ledger.create_claim(
        "A future-dated statement.",
        claim_kind="source_observation",
        citations=[_citation(future, "supports", excerpt)],
        now=NOW,
    )
    assert claim.status == "stale"
    assert claim.evidence[0].is_fresh is False


def test_claim_creation_is_idempotent_and_can_append_new_citations(tmp_path):
    store = EvidenceStore(str(tmp_path / "research.sqlite3"))
    ledger = ClaimLedger(str(tmp_path / "research.sqlite3"))
    first_excerpt = "The official source explains how settlements are displayed."
    second_excerpt = "A second source explains the same settlement display process."
    first = _save_evidence(store, text=f"First page: {first_excerpt}", path="/one")
    second = _save_evidence(
        store,
        text=f"Second page: {second_excerpt}",
        host="second.example",
        path="/two",
    )

    original = ledger.create_claim(
        "Seller Center provides a settled transactions view.",
        claim_kind="source_observation",
        citations=[_citation(first, "supports", first_excerpt)],
        now=NOW,
    )
    repeated = ledger.create_claim(
        "  seller center provides a settled transactions view.  ",
        claim_kind="source_observation",
        citations=[_citation(first, "supports", first_excerpt)],
        now=NOW,
    )
    appended = ledger.create_claim(
        "Seller Center provides a settled transactions view.",
        claim_kind="source_observation",
        citations=[_citation(second, "supports", second_excerpt)],
        now=NOW + timedelta(minutes=1),
    )

    assert original.claim_id == repeated.claim_id == appended.claim_id
    assert len(appended.evidence) == 2
    assert len(ledger.list_events()) == 3
    assert len(ledger.list_recent()) == 1


def test_adding_a_contradiction_changes_assessment_without_rewriting_claim(tmp_path):
    store = EvidenceStore(str(tmp_path / "research.sqlite3"))
    ledger = ClaimLedger(str(tmp_path / "research.sqlite3"))
    support_excerpt = "The official fee page states that the fee is six percent."
    contradiction_excerpt = "Another official notice states that the fee is seven percent."
    support = _save_evidence(store, text=f"Support: {support_excerpt}", path="/support")
    contradiction = _save_evidence(
        store,
        text=f"Contradiction: {contradiction_excerpt}",
        host="second.example",
        path="/contradiction",
    )

    initial = ledger.create_claim(
        "The listed fee is six percent.",
        claim_kind="source_observation",
        citations=[_citation(support, "supports", support_excerpt)],
        now=NOW,
    )
    disputed = ledger.add_citation(
        initial.claim_id,
        _citation(contradiction, "contradicts", contradiction_excerpt),
        now=NOW,
    )

    assert disputed.claim_id == initial.claim_id
    assert disputed.claim_text == initial.claim_text
    assert disputed.status == "disputed"
    assert len(disputed.evidence) == 2
    assert [event["event_type"] for event in ledger.list_events()] == [
        "citation_added",
        "claim_created",
        "citation_added",
    ]


def test_claim_rejects_paraphrased_or_unknown_evidence_excerpts(tmp_path):
    store = EvidenceStore(str(tmp_path / "research.sqlite3"))
    ledger = ClaimLedger(str(tmp_path / "research.sqlite3"))
    excerpt = "The public page describes the seller settlement process."
    evidence = _save_evidence(store, text=f"Visible page: {excerpt}")

    with pytest.raises(ValueError, match="verbatim"):
        ledger.create_claim(
            "The public page describes settlement.",
            claim_kind="source_observation",
            citations=[
                _citation(
                    evidence,
                    "supports",
                    "The web page talks about the seller settlement process.",
                )
            ],
            now=NOW,
        )

    with pytest.raises(ValueError, match="unknown evidence"):
        ledger.create_claim(
            "A claim with an unknown source.",
            claim_kind="source_observation",
            citations=[
                ClaimCitationInput(
                    evidence_id="missing-evidence-id",
                    relationship="supports",
                    excerpt=excerpt,
                )
            ],
            now=NOW,
        )

    assert ledger.list_recent() == []


def test_claim_definition_conflict_and_input_bounds_are_rejected(tmp_path):
    store = EvidenceStore(str(tmp_path / "research.sqlite3"))
    ledger = ClaimLedger(str(tmp_path / "research.sqlite3"))
    excerpt = "The source documents the published seller fee structure."
    evidence = _save_evidence(store, text=f"Public text: {excerpt}")
    citations = [_citation(evidence, "supports", excerpt)]

    ledger.create_claim(
        "The published seller fee structure is described here.",
        claim_kind="source_observation",
        citations=citations,
        freshness_days=30,
        now=NOW,
    )
    with pytest.raises(ClaimConflict):
        ledger.create_claim(
            "The published seller fee structure is described here.",
            claim_kind="source_observation",
            citations=citations,
            freshness_days=14,
            now=NOW,
        )
    with pytest.raises(ValueError):
        ledger.create_claim(
            "x" * 1001,
            claim_kind="source_observation",
            citations=citations,
            now=NOW,
        )
    with pytest.raises(ValueError):
        ledger.create_claim(
            "A claim with an invalid kind.",
            claim_kind="verified_fact",
            citations=citations,
            now=NOW,
        )
    with pytest.raises(ValueError):
        ledger.create_claim(
            "A claim with an invalid freshness window.",
            claim_kind="source_observation",
            citations=citations,
            freshness_days=0,
            now=NOW,
        )


def test_claim_ledger_limits_and_timezone_validation(tmp_path):
    ledger = ClaimLedger(str(tmp_path / "research.sqlite3"))
    with pytest.raises(ValueError, match="between 1 and 500"):
        ledger.list_recent(limit=0)
    with pytest.raises(ValueError, match="timezone-aware"):
        ledger.list_recent(now=datetime(2026, 11, 28, 1, 0))
    assert ledger.get_claim("missing-claim") is None

import hashlib
from dataclasses import replace
from datetime import datetime, timezone

from fastapi.testclient import TestClient

from ai_company import api
from ai_company.claim_ledger import ClaimCitationInput, ClaimLedger
from ai_company.claim_review import ClaimReviewLedger
from ai_company.source_evidence import EvidenceStore, SourceDocument


NOW = datetime(2026, 11, 28, 4, 30, tzinfo=timezone.utc)
OWNER_KEY = "owner-report-preview-key-" + "x" * 32


def _setup_preview_api(monkeypatch, tmp_path, *, owner_key=OWNER_KEY):
    database = str(tmp_path / "owner-report-preview.sqlite3")
    evidence_store = EvidenceStore(database)
    ledger = ClaimLedger(database)
    quote = "The official guide documents a downloadable monthly settlement report."
    body = f"Visible public documentation. {quote} End of page."
    url = "https://research.example/settlement-report"
    evidence = evidence_store.save(
        SourceDocument(
            requested_url=url,
            final_url=url,
            source_host="research.example",
            retrieved_at=NOW.isoformat(),
            status_code=200,
            content_type="text/plain",
            title="Public settlement guide",
            text=body,
            content_sha256=hashlib.sha256(body.encode()).hexdigest(),
        )
    )
    claim = ledger.create_claim(
        "The guide documents a downloadable monthly settlement report.",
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
    reviews = ClaimReviewLedger(database)
    review = reviews.record_review(
        claim.claim_id,
        reviewer_id="configured-human-owner",
        verdict="supports_claim",
        evidence_ids=[evidence.evidence_id],
        rationale="The excerpt directly names the report capability stated in the claim.",
        now=NOW,
    )

    monkeypatch.setattr(api, "claim_ledger", ledger)
    monkeypatch.setattr(api, "claim_review_ledger", reviews)
    monkeypatch.setattr(
        api,
        "settings",
        replace(
            api.settings,
            app_env="development",
            app_api_key="ordinary-api-key",
            owner_admin_api_key=owner_key,
            owner_approver_id="configured-human-owner",
        ),
    )
    return ledger, reviews, claim, review, evidence


def test_report_preview_requires_the_separate_owner_admin_key(monkeypatch, tmp_path):
    _ledger, _reviews, claim, _review, _evidence = _setup_preview_api(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        missing = client.get("/v1/owner/research/reports/latest")
        ordinary = client.get(
            "/v1/owner/research/reports/latest",
            headers={"Authorization": "Bearer ordinary-api-key"},
        )

    assert missing.status_code == 401
    assert ordinary.status_code == 401


def test_report_preview_fails_closed_when_owner_admin_key_is_unset(monkeypatch, tmp_path):
    _setup_preview_api(monkeypatch, tmp_path, owner_key="")
    with TestClient(api.app) as client:
        response = client.get("/v1/owner/research/reports/latest")

    assert response.status_code == 503
    assert "not configured" in response.json()["detail"]


def test_owner_report_preview_is_read_only_and_keeps_human_verdict_separate(
    monkeypatch,
    tmp_path,
):
    ledger, reviews, claim, review, evidence = _setup_preview_api(monkeypatch, tmp_path)
    headers = {"Authorization": f"Bearer {OWNER_KEY}"}
    before_claim = ledger.get_claim(claim.claim_id, now=NOW)
    before_reviews = reviews.list_reviews(claim.claim_id)

    with TestClient(api.app) as client:
        response = client.get(
            "/v1/owner/research/reports/latest?title=Owner%20preview&limit=10",
            headers=headers,
        )

    after_claim = ledger.get_claim(claim.claim_id, now=NOW)
    after_reviews = reviews.list_reviews(claim.claim_id)
    payload = response.json()

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store, private"
    assert payload["title"] == "Owner preview"
    assert payload["claim_count"] == 1
    assert payload["source_reference_count"] == 1
    assert payload["human_review_count"] == 1
    assert payload["delivery"] == "local_api_response_only"
    assert "Human verdict:** supports_claim" in payload["markdown"]
    assert "Assessment:** unsubstantiated" in payload["markdown"]
    assert review.review_id in payload["markdown"]
    assert evidence.evidence_id in payload["markdown"]
    assert "not saved, published, emailed, uploaded" in payload["note"]

    # A human supports verdict never upgrades the deterministic source assessment.
    assert before_claim is not None and after_claim is not None
    assert before_claim.status == after_claim.status == "unsubstantiated"
    assert before_claim.evidence[0].relationship == "context"
    assert after_claim.evidence[0].relationship == "context"
    assert before_reviews == after_reviews
    assert after_reviews[0].review_id == review.review_id


def test_report_preview_rejects_out_of_range_query_parameters(monkeypatch, tmp_path):
    _setup_preview_api(monkeypatch, tmp_path)
    headers = {"Authorization": f"Bearer {OWNER_KEY}"}
    with TestClient(api.app) as client:
        invalid_limit = client.get(
            "/v1/owner/research/reports/latest?limit=101",
            headers=headers,
        )
        invalid_title = client.get(
            "/v1/owner/research/reports/latest?title=",
            headers=headers,
        )

    assert invalid_limit.status_code == 422
    assert invalid_title.status_code == 422

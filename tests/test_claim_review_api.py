import hashlib
from dataclasses import replace
from datetime import datetime, timezone

from fastapi.testclient import TestClient

from ai_business import api
from ai_business.claim_ledger import ClaimCitationInput, ClaimLedger
from ai_business.claim_review import ClaimReviewLedger
from ai_business.source_evidence import EvidenceStore, SourceDocument


NOW = datetime(2026, 11, 28, 4, 30, tzinfo=timezone.utc)
OWNER_KEY = "owner-semantic-review-key-" + "x" * 32


def _setup_review_api(monkeypatch, tmp_path):
    database = str(tmp_path / "owner-claim-review.sqlite3")
    store = EvidenceStore(database)
    ledger = ClaimLedger(database)
    quote = "The source describes a downloadable monthly settlement report."
    body = f"Visible public page. {quote} End of page."
    url = "https://research.example/settlement"
    evidence = store.save(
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
        "The source documents a downloadable settlement report.",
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
    review_ledger = ClaimReviewLedger(database)
    monkeypatch.setattr(api, "claim_review_ledger", review_ledger)
    monkeypatch.setattr(
        api,
        "settings",
        replace(
            api.settings,
            app_env="development",
            app_api_key="ordinary-api-key",
            owner_admin_api_key=OWNER_KEY,
            owner_approver_id="configured-human-owner",
        ),
    )
    return ledger, review_ledger, claim, evidence, quote


def _payload(evidence_id, **extra):
    return {
        "verdict": "supports_claim",
        "evidence_ids": [evidence_id],
        "rationale": "The exact passage describes the capability stated in the claim.",
        **extra,
    }


def test_owner_claim_review_requires_separate_owner_key(monkeypatch, tmp_path):
    _ledger, _reviews, claim, evidence, _quote = _setup_review_api(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        ordinary = client.post(
            f"/v1/owner/research/claims/{claim.claim_id}/reviews",
            json=_payload(evidence.evidence_id),
            headers={"Authorization": "Bearer ordinary-api-key"},
        )
        missing = client.post(
            f"/v1/owner/research/claims/{claim.claim_id}/reviews",
            json=_payload(evidence.evidence_id),
        )

    assert ordinary.status_code == 401
    assert missing.status_code == 401


def test_owner_claim_review_uses_server_configured_reviewer_and_is_append_only(
    monkeypatch,
    tmp_path,
):
    ledger, review_ledger, claim, evidence, _quote = _setup_review_api(monkeypatch, tmp_path)
    headers = {"Authorization": f"Bearer {OWNER_KEY}"}
    with TestClient(api.app) as client:
        first = client.post(
            f"/v1/owner/research/claims/{claim.claim_id}/reviews",
            json=_payload(evidence.evidence_id),
            headers=headers,
        )
        second = client.post(
            f"/v1/owner/research/claims/{claim.claim_id}/reviews",
            json=_payload(
                evidence.evidence_id,
                verdict="requires_domain_expert",
                rationale="The fee interpretation still needs an accountant's review.",
            ),
            headers=headers,
        )
        history = client.get(
            f"/v1/owner/research/claims/{claim.claim_id}/reviews",
            headers=headers,
        )

    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["reviewer_id"] == "configured-human-owner"
    assert "reviewer_id" not in _payload(evidence.evidence_id)
    assert history.status_code == 200
    assert history.json()["count"] == 2
    assert history.json()["reviews"][0]["review_id"] == second.json()["review_id"]
    assert history.json()["reviews"][1]["review_id"] == first.json()["review_id"]
    assert review_ledger.latest_review(claim.claim_id).verdict == "requires_domain_expert"

    # Human semantic review never rewrites the source-reference ledger.
    unchanged = ledger.get_claim(claim.claim_id, now=NOW)
    assert unchanged.status == "unsubstantiated"
    assert unchanged.evidence[0].relationship == "context"


def test_owner_claim_review_rejects_unattached_evidence_and_client_actor(monkeypatch, tmp_path):
    _ledger, _reviews, claim, evidence, _quote = _setup_review_api(monkeypatch, tmp_path)
    headers = {"Authorization": f"Bearer {OWNER_KEY}"}
    with TestClient(api.app) as client:
        wrong_evidence = client.post(
            f"/v1/owner/research/claims/{claim.claim_id}/reviews",
            json=_payload("00000000-0000-4000-8000-000000000001"),
            headers=headers,
        )
        forged_actor = client.post(
            f"/v1/owner/research/claims/{claim.claim_id}/reviews",
            json=_payload(evidence.evidence_id, reviewer_id="attacker"),
            headers=headers,
        )

    assert wrong_evidence.status_code == 422
    assert wrong_evidence.json()["detail"]["code"] == "evidence_not_attached_to_claim"
    assert forged_actor.status_code == 422


def test_owner_claim_review_rejects_sensitive_rationale_without_reflecting_value(
    monkeypatch,
    tmp_path,
):
    _ledger, review_ledger, claim, evidence, _quote = _setup_review_api(monkeypatch, tmp_path)
    private_value = "Seller contact person@example.com confirms this issue."
    with TestClient(api.app) as client:
        response = client.post(
            f"/v1/owner/research/claims/{claim.claim_id}/reviews",
            json=_payload(evidence.evidence_id, rationale=private_value),
            headers={"Authorization": f"Bearer {OWNER_KEY}"},
        )

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "rationale_sensitive_pattern_detected"
    assert "email_address" in response.json()["detail"]["finding_categories"]
    assert "person@example.com" not in response.text
    assert review_ledger.list_reviews(claim.claim_id) == []


def test_owner_claim_review_returns_not_found_for_unknown_claim(monkeypatch, tmp_path):
    _ledger, _reviews, _claim, evidence, _quote = _setup_review_api(monkeypatch, tmp_path)
    unknown = "00000000-0000-4000-8000-000000000001"
    with TestClient(api.app) as client:
        response = client.post(
            f"/v1/owner/research/claims/{unknown}/reviews",
            json=_payload(evidence.evidence_id),
            headers={"Authorization": f"Bearer {OWNER_KEY}"},
        )
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "unknown_claim_id"

from __future__ import annotations

import json

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from dataclasses import replace
import hashlib

from ai_company.council_review_envelope import canonical_json_bytes
from ai_company.council_review_http import CouncilReviewHTTPError, create_council_review_router
from ai_company.council_review_http_idempotency import CouncilReviewHTTPIdempotencyStore
from ai_company.council_review_ledger import CouncilReviewLedger
from council_review_evidence_fixtures import build_inputs


class StubRegistrationService:
    def __init__(self, result=None, error=None):
        self.result = result or {
            "schema_version": 1,
            "status": "registered",
            "round_id": "0aa0d7de-2e8b-4f3a-a2c1-0eb391d4b4a0",
            "assignments_created": False,
            "votes_created": False,
            "merge_authorized": False,
            "deployment_authorized": False,
        }
        self.error = error
        self.calls = []

    def register_current_pull_request(self, pull_request_number, *, read_token, round_id=None):
        self.calls.append((pull_request_number, read_token, round_id))
        if self.error is not None:
            raise self.error
        return {**self.result, "round_id": round_id}


class StubAdmissionService:
    def __init__(self, result=None, error=None):
        self.result = result or {
            "schema_version": 1,
            "status": "admitted",
            "role": "architect",
            "vote_authorized": False,
            "model_execution_proven": False,
            "merge_authorized": False,
            "deployment_authorized": False,
        }
        self.error = error
        self.calls = []

    def admit(self, round_id, token):
        self.calls.append((round_id, token))
        if self.error is not None:
            raise self.error
        return self.result


async def allow_owner():
    return {"sub": "test-owner"}


async def allow_rate_limit():
    return None


async def allow_transport():
    return None


def make_client(tmp_path, *, read_token_supplier=None, owner_dependency=allow_owner,
                rate_dependency=allow_rate_limit, transport_dependency=allow_transport,
                registration=None, admission=None, ledger=None):
    registration = registration or StubRegistrationService()
    admission = admission or StubAdmissionService()
    ledger = ledger or CouncilReviewLedger(str(tmp_path / "http-router.sqlite3"))
    supplier_calls = []

    def supplier():
        supplier_calls.append(True)
        if read_token_supplier is not None:
            return read_token_supplier()
        return "short-lived-server-side-read-token"

    idempotency_store = CouncilReviewHTTPIdempotencyStore(ledger.database_path)
    router = create_council_review_router(
        registration_service=registration,
        admission_service=admission,
        ledger=ledger,
        repository_full_name="ldc902/ai-business-ecosystem",
        idempotency_store=idempotency_store,
        owner_auth_dependency=owner_dependency,
        rate_limit_dependency=rate_dependency,
        transport_security_dependency=transport_dependency,
        read_token_supplier=supplier,
    )
    app = FastAPI()
    app.state.ledger = ledger
    app.state.idempotency_store = idempotency_store
    app.include_router(router)
    return TestClient(app), registration, admission, ledger, supplier_calls


def assert_no_store(response):
    assert response.headers["cache-control"] == "no-store, private, max-age=0"
    assert response.headers["pragma"] == "no-cache"
    assert response.headers["expires"] == "0"


def test_owner_round_creation_uses_trusted_token_source_and_no_store(tmp_path):
    client, registration, _admission, _ledger, supplier_calls = make_client(tmp_path)

    response = client.post(
        "/v1/owner/council/review-rounds",
        json={"pull_request_number": 208},
        headers={"Idempotency-Key": "owner-create-round-208-001"},
    )

    assert response.status_code == 201
    assert registration.calls == [(208, "short-lived-server-side-read-token", response.json()["round_id"])]
    assert supplier_calls == [True]
    assert "short-lived-server-side-read-token" not in response.text
    assert response.json()["merge_authorized"] is False
    assert response.json()["deployment_authorized"] is False
    assert_no_store(response)


@pytest.mark.parametrize(
    "body",
    [
        b'{"pull_request_number":208,"agent_id":"forged"}',
        b'{"pull_request_number":208,"read_token":"attacker-controlled"}',
        b'{"pull_request_number":208,"provider":"openai"}',
    ],
)
def test_owner_round_creation_rejects_unknown_fields(tmp_path, body):
    client, registration, _admission, _ledger, supplier_calls = make_client(tmp_path)

    response = client.post(
        "/v1/owner/council/review-rounds",
        content=body,
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 422
    assert registration.calls == []
    assert supplier_calls == []
    assert_no_store(response)


def test_owner_round_creation_rejects_duplicate_json_keys(tmp_path):
    client, registration, _admission, _ledger, supplier_calls = make_client(tmp_path)

    response = client.post(
        "/v1/owner/council/review-rounds",
        content=b'{"pull_request_number":208,"pull_request_number":209}',
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 400
    assert registration.calls == []
    assert supplier_calls == []
    assert_no_store(response)


def test_owner_round_creation_enforces_body_size_and_content_type(tmp_path):
    client, registration, _admission, _ledger, supplier_calls = make_client(tmp_path)

    too_large = client.post(
        "/v1/owner/council/review-rounds",
        content=b'{"padding":"' + (b"x" * 5000) + b'"}',
        headers={"Content-Type": "application/json"},
    )
    wrong_type = client.post(
        "/v1/owner/council/review-rounds",
        content=b'{"pull_request_number":208}',
        headers={"Content-Type": "text/plain"},
    )

    assert too_large.status_code == 413
    assert wrong_type.status_code == 415
    assert registration.calls == []
    assert supplier_calls == []
    assert_no_store(too_large)
    assert_no_store(wrong_type)


def test_owner_round_creation_maps_unavailable_registration_to_503(tmp_path):
    from ai_company.council_review_round_registration import CouncilReviewRoundRegistrationUnavailable

    client, registration, _admission, _ledger, _supplier_calls = make_client(
        tmp_path,
        registration=StubRegistrationService(error=CouncilReviewRoundRegistrationUnavailable("private details")),
    )

    response = client.post(
        "/v1/owner/council/review-rounds",
        json={"pull_request_number": 208},
        headers={"Idempotency-Key": "owner-create-round-208-002"},
    )

    assert response.status_code == 503
    assert "private details" not in response.text
    assert_no_store(response)


def test_pr_scoped_reviewer_admission_resolves_the_unique_active_round(tmp_path):
    client, _registration, admission, ledger, _supplier_calls = make_client(tmp_path)
    envelope, _source, _checks, _policy = build_inputs()
    ledger.create_round(envelope, policy_version="stage98/1", created_by="bootstrap-service")
    token = "eyJhbGciOiJSUzI1NiJ9.payload.signature"

    response = client.post(
        f"/v1/agent/council/reviews/pull-requests/{envelope.pull_request_number}/admission",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert admission.calls == [(envelope.round_id, token)]
    assert response.json()["vote_authorized"] is False
    assert response.json()["model_execution_proven"] is False
    assert_no_store(response)


def test_pr_scoped_reviewer_admission_rejects_missing_active_round(tmp_path):
    client, _registration, admission, _ledger, _supplier_calls = make_client(tmp_path)

    response = client.post(
        "/v1/agent/council/reviews/pull-requests/208/admission",
        headers={"Authorization": "Bearer eyJhbGciOiJSUzI1NiJ9.payload.signature"},
    )

    assert response.status_code == 404
    assert admission.calls == []
    assert_no_store(response)


def test_pr_scoped_reviewer_admission_fails_closed_for_ambiguous_active_rounds(tmp_path):
    client, _registration, admission, ledger, _supplier_calls = make_client(tmp_path)
    envelope, _source, _checks, _policy = build_inputs()
    ledger.create_round(envelope, policy_version="stage98/1", created_by="bootstrap-service")
    duplicate = replace(envelope, round_id="11111111-1111-4111-8111-111111111111")
    ledger.create_round(duplicate, policy_version="stage98/1", created_by="bootstrap-service")

    response = client.post(
        f"/v1/agent/council/reviews/pull-requests/{envelope.pull_request_number}/admission",
        headers={"Authorization": "Bearer eyJhbGciOiJSUzI1NiJ9.payload.signature"},
    )

    assert response.status_code == 409
    assert admission.calls == []
    assert_no_store(response)


def test_pr_scoped_reviewer_admission_rejects_request_body_and_invalid_token_header(tmp_path):
    client, _registration, admission, ledger, _supplier_calls = make_client(tmp_path)
    envelope, _source, _checks, _policy = build_inputs()
    ledger.create_round(envelope, policy_version="stage98/1", created_by="bootstrap-service")

    body_response = client.post(
        f"/v1/agent/council/reviews/pull-requests/{envelope.pull_request_number}/admission",
        json={"round_id": envelope.round_id},
        headers={"Authorization": "Bearer a.b.c"},
    )
    duplicate_headers = client.post(
        f"/v1/agent/council/reviews/pull-requests/{envelope.pull_request_number}/admission",
        headers=[("Authorization", "Bearer token-one"), ("Authorization", "Bearer token-two")],
    )

    assert body_response.status_code == 400
    assert duplicate_headers.status_code == 401
    assert admission.calls == []
    assert_no_store(body_response)
    assert_no_store(duplicate_headers)


def test_reviewer_admission_accepts_only_bearer_header_and_empty_body(tmp_path):
    from uuid import uuid4

    client, _registration, admission, _ledger, _supplier_calls = make_client(tmp_path)
    round_id = str(uuid4())

    response = client.post(
        f"/v1/agent/council/reviews/{round_id}/admission",
        headers={"Authorization": "Bearer eyJhbGciOiJSUzI1NiJ9.payload.signature"},
    )

    assert response.status_code == 200
    assert admission.calls == [(round_id, "eyJhbGciOiJSUzI1NiJ9.payload.signature")]
    assert "eyJhbGci" not in response.text
    assert response.json()["vote_authorized"] is False
    assert response.json()["model_execution_proven"] is False
    assert_no_store(response)


@pytest.mark.parametrize(
    "authorization",
    [
        None,
        "Basic dXNlcjpwYXNz",
        "Bearer ",
        "Bearer token with spaces",
        "Bearer " + ("x" * 33_000),
    ],
    ids=["missing", "basic-scheme", "empty-bearer", "bearer-with-spaces", "oversized-bearer-token"],
)
def test_reviewer_admission_rejects_invalid_authorization(tmp_path, authorization):
    from uuid import uuid4

    client, _registration, admission, _ledger, _supplier_calls = make_client(tmp_path)
    headers = {} if authorization is None else {"Authorization": authorization}

    response = client.post(
        f"/v1/agent/council/reviews/{uuid4()}/admission",
        headers=headers,
    )

    assert response.status_code == 401
    assert admission.calls == []
    assert_no_store(response)


def test_reviewer_admission_rejects_body_and_noncanonical_round_id(tmp_path):
    client, _registration, admission, _ledger, _supplier_calls = make_client(tmp_path)

    body_response = client.post(
        "/v1/agent/council/reviews/0aa0d7de-2e8b-4f3a-a2c1-0eb391d4b4a0/admission",
        content=b'{"role":"architect"}',
        headers={"Authorization": "Bearer a.b.c"},
    )
    id_response = client.post(
        "/v1/agent/council/reviews/0AA0D7DE-2E8B-4F3A-A2C1-0EB391D4B4A0/admission",
        headers={"Authorization": "Bearer a.b.c"},
    )

    assert body_response.status_code == 400
    assert id_response.status_code == 404
    assert admission.calls == []
    assert_no_store(body_response)
    assert_no_store(id_response)


def test_owner_inspection_excludes_credential_ids_and_event_payloads(tmp_path):
    client, _registration, _admission, ledger, _supplier_calls = make_client(tmp_path)
    envelope, _source, _checks, _policy = build_inputs()
    ledger.create_round(envelope, policy_version="stage98/1", created_by="test-owner")

    response = client.get(f"/v1/owner/council/review-rounds/{envelope.round_id}")
    events = client.get(f"/v1/owner/council/review-rounds/{envelope.round_id}/events")
    decision = client.get(f"/v1/owner/council/review-rounds/{envelope.round_id}/decision")

    assert response.status_code == 200
    assert response.json()["round"]["status"] == "awaiting_assignments"
    assert response.json()["merge_authorized"] is False
    assert response.json()["deployment_authorized"] is False
    assert events.status_code == 200
    assert events.json()["payloads_redacted"] is True
    assert all("payload_json" not in event for event in events.json()["events"])
    assert decision.status_code == 200
    assert decision.json()["decision"] is None
    assert decision.json()["decision_is_advisory_only"] is True
    assert decision.json()["live_freshness_verified"] is False
    for result in (response, events, decision):
        assert_no_store(result)


def test_owner_dependencies_are_applied_and_auth_errors_are_not_cached(tmp_path):
    async def deny_owner():
        raise HTTPException(status_code=401, detail="unauthorized")

    client, registration, _admission, _ledger, supplier_calls = make_client(
        tmp_path,
        owner_dependency=deny_owner,
    )
    response = client.post(
        "/v1/owner/council/review-rounds",
        json={"pull_request_number": 208},
    )

    assert response.status_code == 401
    assert registration.calls == []
    assert supplier_calls == []
    assert_no_store(response)



def test_owner_round_creation_replays_completed_response_without_token_or_registration(tmp_path):
    client, registration, _admission, _ledger, supplier_calls = make_client(tmp_path)
    headers = {"Idempotency-Key": "owner-create-replay-001"}
    payload = {"pull_request_number": 208}

    first = client.post("/v1/owner/council/review-rounds", json=payload, headers=headers)
    second = client.post("/v1/owner/council/review-rounds", json=payload, headers=headers)

    assert first.status_code == second.status_code == 201
    assert second.json() == first.json()
    assert registration.calls == [(208, "short-lived-server-side-read-token", first.json()["round_id"])]
    assert supplier_calls == [True]
    assert_no_store(first)
    assert_no_store(second)


def test_owner_round_creation_rejects_idempotency_key_reuse_with_different_pr(tmp_path):
    client, registration, _admission, _ledger, supplier_calls = make_client(tmp_path)
    headers = {"Idempotency-Key": "owner-create-conflict-001"}

    first = client.post(
        "/v1/owner/council/review-rounds",
        json={"pull_request_number": 208},
        headers=headers,
    )
    second = client.post(
        "/v1/owner/council/review-rounds",
        json={"pull_request_number": 209},
        headers=headers,
    )

    assert first.status_code == 201
    assert second.status_code == 409
    assert registration.calls == [(208, "short-lived-server-side-read-token", first.json()["round_id"])]
    assert supplier_calls == [True]
    assert_no_store(second)


def test_owner_round_creation_requires_one_idempotency_key(tmp_path):
    client, registration, _admission, _ledger, supplier_calls = make_client(tmp_path)

    response = client.post(
        "/v1/owner/council/review-rounds",
        json={"pull_request_number": 208},
    )

    assert response.status_code == 400
    assert registration.calls == []
    assert supplier_calls == []
    assert_no_store(response)


def test_owner_round_creation_recovers_when_round_persisted_before_response(tmp_path):
    client, registration, _admission, ledger, supplier_calls = make_client(tmp_path)
    key = "owner-create-recover-001"
    request_sha = hashlib.sha256(
        canonical_json_bytes({"pull_request_number": 208})
    ).hexdigest()
    claim = client.app.state.idempotency_store.begin(key, request_sha)
    envelope, _source, _checks, _policy = build_inputs()
    persisted = replace(envelope, round_id=claim.round_id)
    ledger.create_round(persisted, policy_version="stage98/1", created_by="test-owner")

    response = client.post(
        "/v1/owner/council/review-rounds",
        json={"pull_request_number": 208},
        headers={"Idempotency-Key": key},
    )

    assert response.status_code == 201
    assert response.json()["round_id"] == claim.round_id
    assert response.json()["registration_recovered_from_ledger"] is True
    assert response.json()["merge_authorized"] is False
    assert registration.calls == []
    assert supplier_calls == []
    assert_no_store(response)



def test_owner_round_creation_rejects_duplicate_idempotency_headers(tmp_path):
    client, registration, _admission, _ledger, supplier_calls = make_client(tmp_path)

    response = client.post(
        "/v1/owner/council/review-rounds",
        json={"pull_request_number": 208},
        headers=[
            ("Idempotency-Key", "owner-create-duplicate-header-001"),
            ("Idempotency-Key", "owner-create-duplicate-header-002"),
        ],
    )

    assert response.status_code == 400
    assert registration.calls == []
    assert supplier_calls == []
    assert_no_store(response)


def test_router_requires_idempotency_store_to_share_council_database(tmp_path):
    ledger = CouncilReviewLedger(str(tmp_path / "council.sqlite3"))
    separate_store = CouncilReviewHTTPIdempotencyStore(str(tmp_path / "other.sqlite3"))

    with pytest.raises(CouncilReviewHTTPError, match="same SQLite database"):
        create_council_review_router(
            registration_service=StubRegistrationService(),
            admission_service=StubAdmissionService(),
            ledger=ledger,
            repository_full_name="ldc902/ai-business-ecosystem",
            idempotency_store=separate_store,
            owner_auth_dependency=allow_owner,
            rate_limit_dependency=allow_rate_limit,
            transport_security_dependency=allow_transport,
            read_token_supplier=lambda: "not-used",
        )


def test_unexpected_dependency_failure_still_gets_no_store_headers(tmp_path):
    client, _registration, _admission, _ledger, _supplier_calls = make_client(tmp_path)

    async def broken_transport():
        raise RuntimeError("internal transport detail")

    client.app.dependency_overrides[allow_transport] = broken_transport
    safe_client = TestClient(client.app, raise_server_exceptions=False)
    response = safe_client.get(
        "/v1/owner/council/review-rounds/0aa0d7de-2e8b-4f3a-a2c1-0eb391d4b4a0"
    )

    assert response.status_code == 500
    assert "internal transport detail" not in response.text
    assert_no_store(response)

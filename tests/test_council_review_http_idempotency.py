from __future__ import annotations

import sqlite3

import pytest

from ai_company.council_review_http_idempotency import (
    CouncilReviewHTTPIdempotencyStore,
    CouncilReviewIdempotencyConflict,
)


def fingerprint(value: str) -> str:
    import hashlib

    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def test_begin_creates_hashed_claim_and_stable_round_id(tmp_path):
    path = str(tmp_path / "council.sqlite3")
    store = CouncilReviewHTTPIdempotencyStore(path)
    key = "owner-create-round-208-001"
    digest = fingerprint('{"pull_request_number":208}')

    first = store.begin(key, digest)
    second = store.begin(key, digest)

    assert first.state == "claimed"
    assert second.state == "in_progress"
    assert first.round_id == second.round_id
    assert first.attempt_id == second.attempt_id
    from uuid import UUID
    assert str(UUID(first.round_id)) == first.round_id

    with sqlite3.connect(path) as connection:
        claim_rows = connection.execute(
            "SELECT key_sha256, request_sha256, round_id FROM council_review_http_idempotency_claims"
        ).fetchall()
        event_rows = connection.execute(
            "SELECT event_type, attempt_id FROM council_review_http_idempotency_events ORDER BY sequence"
        ).fetchall()
    assert len(claim_rows) == 1
    assert key not in str(claim_rows)
    assert claim_rows[0][0] != key
    assert [row[0] for row in event_rows] == ["started"]


def test_completed_response_is_replayed_without_creating_another_attempt(tmp_path):
    path = str(tmp_path / "council.sqlite3")
    store = CouncilReviewHTTPIdempotencyStore(path)
    key = "owner-create-round-replay-001"
    claim = store.begin(key, fingerprint("pr:208"))
    response = {
        "schema_version": 1,
        "status": "registered",
        "round_id": claim.round_id,
        "merge_authorized": False,
    }

    stored = store.complete(claim, status_code=201, response=response)
    replay = store.begin(key, fingerprint("pr:208"))

    assert stored == {"status_code": 201, "response": response}
    assert replay.state == "replay"
    assert replay.status_code == 201
    assert replay.response == response
    with sqlite3.connect(path) as connection:
        events = connection.execute(
            "SELECT event_type FROM council_review_http_idempotency_events ORDER BY sequence"
        ).fetchall()
    assert [row[0] for row in events] == ["started", "completed"]


def test_reusing_key_with_different_request_fingerprint_conflicts(tmp_path):
    store = CouncilReviewHTTPIdempotencyStore(str(tmp_path / "council.sqlite3"))
    key = "owner-create-round-conflict-001"
    store.begin(key, fingerprint("pr:208"))

    with pytest.raises(CouncilReviewIdempotencyConflict, match="different request content"):
        store.begin(key, fingerprint("pr:209"))


def test_released_claim_can_be_retried_with_same_deterministic_round_id(tmp_path):
    path = str(tmp_path / "council.sqlite3")
    store = CouncilReviewHTTPIdempotencyStore(path)
    key = "owner-create-round-retry-001"
    digest = fingerprint("pr:208")
    first = store.begin(key, digest)

    store.release(first)
    retry = store.begin(key, digest)

    assert retry.state == "claimed"
    assert retry.round_id == first.round_id
    assert retry.attempt_id != first.attempt_id
    with sqlite3.connect(path) as connection:
        events = connection.execute(
            "SELECT event_type FROM council_review_http_idempotency_events ORDER BY sequence"
        ).fetchall()
    assert [row[0] for row in events] == ["started", "released", "started"]


def test_same_response_completion_is_idempotent_for_same_attempt(tmp_path):
    path = str(tmp_path / "council.sqlite3")
    store = CouncilReviewHTTPIdempotencyStore(path)
    claim = store.begin("owner-create-round-double-complete-001", fingerprint("pr:208"))
    response = {"status": "registered", "round_id": claim.round_id}

    first = store.complete(claim, status_code=201, response=response)
    second = store.complete(claim, status_code=201, response={"changed": True})

    assert first == second
    assert second["response"] == response


@pytest.mark.parametrize(
    "key",
    ["", "contains space", "unicode-é", "x" * 129],
)
def test_invalid_idempotency_key_is_rejected(tmp_path, key):
    store = CouncilReviewHTTPIdempotencyStore(str(tmp_path / "council.sqlite3"))

    with pytest.raises(CouncilReviewIdempotencyConflict):
        store.begin(key, fingerprint("pr:208"))


def test_append_only_claim_and_event_triggers_reject_mutation(tmp_path):
    path = str(tmp_path / "council.sqlite3")
    store = CouncilReviewHTTPIdempotencyStore(path)
    claim = store.begin("owner-create-round-append-only-001", fingerprint("pr:208"))
    with sqlite3.connect(path) as connection:
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "UPDATE council_review_http_idempotency_claims SET request_sha256=? WHERE key_sha256=?",
                (fingerprint("tampered"), claim.key_sha256),
            )
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "DELETE FROM council_review_http_idempotency_events WHERE key_sha256=?",
                (claim.key_sha256,),
            )


def test_store_requires_bounded_lease(tmp_path):
    with pytest.raises(ValueError, match="lease_seconds"):
        CouncilReviewHTTPIdempotencyStore(str(tmp_path / "council.sqlite3"), lease_seconds=1)



def test_completed_event_requires_non_null_success_status_code(tmp_path):
    path = str(tmp_path / "council.sqlite3")
    store = CouncilReviewHTTPIdempotencyStore(path)
    claim = store.begin("owner-create-round-null-status-001", fingerprint("pr:208"))

    with sqlite3.connect(path) as connection:
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                """
                INSERT INTO council_review_http_idempotency_events
                    (key_sha256, sequence, event_type, attempt_id, status_code, response_json, created_at)
                VALUES (?, 2, 'completed', ?, NULL, '{}', '2026-12-06T00:00:00Z')
                """,
                (claim.key_sha256, claim.attempt_id),
            )

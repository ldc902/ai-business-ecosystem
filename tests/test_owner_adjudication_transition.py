from __future__ import annotations

import sqlite3

import pytest

from ai_company.owner_adjudication_transition import (
    OwnerAdjudicationTransitionConflict,
    OwnerAdjudicationTransitionError,
    OwnerAdjudicationTransitionLedger,
    OwnerAdjudicationTransitionNotFound,
)


RUN_ID = "5f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
OTHER_RUN_ID = "6f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
WORK_ITEM_ID = "4f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
ADJUDICATION_ID = "3f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
SECOND_ADJUDICATION_ID = "2f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
OWNER_ID = "configured-owner-operator"
CONTRACT_SHA = "a" * 64


def _create_ledger(
    tmp_path,
    *,
    verdict="supports_all_criteria",
    status="awaiting_review",
    work_status="owner_review",
    owner_id=OWNER_ID,
    contract_sha=CONTRACT_SHA,
    artifact_bytes_verified=1,
    artifact_sha256="c" * 64,
    second_adjudication=False,
):
    database = tmp_path / "owner-adjudication-transition.sqlite3"
    with sqlite3.connect(database) as conn:
        conn.execute(
            """
            CREATE TABLE agent_runs (
                run_id TEXT PRIMARY KEY,
                work_item_id TEXT NOT NULL,
                task_contract_sha256 TEXT NOT NULL,
                status TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE portfolio_work_items (
                work_item_id TEXT PRIMARY KEY,
                status TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE owner_run_adjudications (
                adjudication_id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL,
                task_contract_sha256 TEXT NOT NULL,
                owner_id TEXT NOT NULL,
                verdict TEXT NOT NULL,
                artifact_bytes_verified INTEGER NOT NULL,
                artifact_sha256 TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE portfolio_events (
                event_id TEXT PRIMARY KEY,
                entity_type TEXT NOT NULL,
                entity_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                actor TEXT NOT NULL,
                details_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            "INSERT INTO portfolio_work_items VALUES (?, ?, ?)",
            (WORK_ITEM_ID, work_status, "2026-12-02T00:00:00+00:00"),
        )
        conn.execute(
            "INSERT INTO agent_runs VALUES (?, ?, ?, ?)",
            (RUN_ID, WORK_ITEM_ID, CONTRACT_SHA, status),
        )
        conn.execute(
            "INSERT INTO owner_run_adjudications VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                ADJUDICATION_ID,
                RUN_ID,
                contract_sha,
                owner_id,
                verdict,
                artifact_bytes_verified,
                artifact_sha256,
                "2026-12-02T00:00:00.000001+00:00",
            ),
        )
        if second_adjudication:
            conn.execute(
                "INSERT INTO owner_run_adjudications VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    SECOND_ADJUDICATION_ID,
                    RUN_ID,
                    CONTRACT_SHA,
                    OWNER_ID,
                    "supports_all_criteria",
                    1,
                    "c" * 64,
                    "2026-12-02T00:00:00.000002+00:00",
                ),
            )
    return OwnerAdjudicationTransitionLedger(str(database)), database


def _apply(ledger, *, adjudication_id=ADJUDICATION_ID, reason=None, key="stage84-transition-v1",
           actor=OWNER_ID, run_id=RUN_ID):
    return ledger.apply(
        run_id,
        adjudication_id=adjudication_id,
        actor=actor,
        reason=reason or "Apply the exact owner adjudication to its linked work item.",
        idempotency_key=key,
    )


def _state(database):
    with sqlite3.connect(database) as conn:
        work = conn.execute(
            "SELECT status FROM portfolio_work_items WHERE work_item_id=?",
            (WORK_ITEM_ID,),
        ).fetchone()[0]
        run = conn.execute(
            "SELECT status FROM agent_runs WHERE run_id=?",
            (RUN_ID,),
        ).fetchone()[0]
        events = conn.execute(
            "SELECT event_type, details_json FROM portfolio_events WHERE entity_id=?",
            (WORK_ITEM_ID,),
        ).fetchall()
        receipts = conn.execute(
            "SELECT * FROM owner_adjudication_work_item_transitions"
        ).fetchall()
    return work, run, events, receipts


@pytest.mark.parametrize(
    ("verdict", "expected"),
    [
        ("supports_all_criteria", "accepted"),
        ("changes_requested", "rejected"),
        ("rejected", "rejected"),
        ("insufficient_evidence", "blocked"),
        ("requires_domain_expert", "blocked"),
    ],
)
def test_owner_adjudication_maps_to_constrained_work_item_state(tmp_path, verdict, expected):
    ledger, database = _create_ledger(tmp_path, verdict=verdict)

    transition, created, work_status, run_status = _apply(ledger)

    assert created is True
    assert transition.from_status == "owner_review"
    assert transition.to_status == expected
    assert transition.owner_verdict == verdict
    assert transition.adjudication_id == ADJUDICATION_ID
    assert transition.task_contract_sha256 == CONTRACT_SHA
    assert work_status == expected
    assert run_status == "awaiting_review"
    work, run, events, receipts = _state(database)
    assert work == expected
    assert run == "awaiting_review"
    assert len(events) == 1
    assert events[0][0] == "owner_adjudication_applied"
    assert len(receipts) == 1


def test_owner_adjudication_transition_is_idempotent_and_conflicts_on_changed_request(tmp_path):
    ledger, database = _create_ledger(tmp_path)

    first, created, _, _ = _apply(ledger)
    replay, replay_created, work_status, run_status = _apply(ledger)

    assert created is True
    assert replay_created is False
    assert replay.transition_id == first.transition_id
    assert work_status == "accepted"
    assert run_status == "awaiting_review"
    assert len(_state(database)[2]) == 1
    assert len(_state(database)[3]) == 1

    with pytest.raises(OwnerAdjudicationTransitionConflict):
        _apply(
            ledger,
            reason="A different owner reason must not reuse the previous key.",
        )
    assert len(_state(database)[2]) == 1


@pytest.mark.parametrize(
    ("verdict", "artifact_bytes_verified", "artifact_sha256"),
    [
        ("supports_all_criteria", 0, "c" * 64),
        ("changes_requested", 0, "c" * 64),
        ("rejected", 1, "not-a-sha256"),
        ("supports_all_criteria", 1, None),
    ],
)
def test_accept_or_reject_requires_byte_verified_artifact_and_full_digest(
    tmp_path, verdict, artifact_bytes_verified, artifact_sha256
):
    ledger, database = _create_ledger(
        tmp_path,
        verdict=verdict,
        artifact_bytes_verified=artifact_bytes_verified,
        artifact_sha256=artifact_sha256,
    )

    with pytest.raises(
        OwnerAdjudicationTransitionError,
        match="byte-verified artifact with a valid SHA-256 digest",
    ):
        _apply(ledger)

    work, run, events, receipts = _state(database)
    assert work == "owner_review"
    assert run == "awaiting_review"
    assert events == []
    assert receipts == []


def test_blocked_adjudication_does_not_require_verified_artifact(tmp_path):
    ledger, database = _create_ledger(
        tmp_path,
        verdict="requires_domain_expert",
        artifact_bytes_verified=0,
        artifact_sha256=None,
    )

    transition, created, work_status, run_status = _apply(ledger)

    assert created is True
    assert transition.to_status == "blocked"
    assert work_status == "blocked"
    assert run_status == "awaiting_review"
    assert _state(database)[2][0][0] == "owner_adjudication_applied"


def test_only_latest_adjudication_can_transition_the_work_item(tmp_path):
    ledger, database = _create_ledger(tmp_path, second_adjudication=True)

    with pytest.raises(OwnerAdjudicationTransitionConflict):
        _apply(ledger, adjudication_id=ADJUDICATION_ID)

    work, run, events, receipts = _state(database)
    assert work == "owner_review"
    assert run == "awaiting_review"
    assert events == []
    assert receipts == []


@pytest.mark.parametrize(
    ("kwargs", "error"),
    [
        ({"status": "running"}, OwnerAdjudicationTransitionError),
        ({"work_status": "proposal_ready"}, OwnerAdjudicationTransitionError),
        ({"owner_id": "different-owner"}, OwnerAdjudicationTransitionError),
        ({"contract_sha": "b" * 64}, OwnerAdjudicationTransitionError),
    ],
)
def test_transition_rejects_invalid_owner_run_or_work_item_state(tmp_path, kwargs, error):
    ledger, database = _create_ledger(tmp_path, **kwargs)

    with pytest.raises(error):
        _apply(ledger)

    work, run, events, receipts = _state(database)
    assert work == kwargs.get("work_status", "owner_review")
    assert run == kwargs.get("status", "awaiting_review")
    assert events == []
    assert receipts == []


def test_transition_rejects_unknown_run_or_adjudication(tmp_path):
    ledger, database = _create_ledger(tmp_path)

    with pytest.raises(OwnerAdjudicationTransitionNotFound):
        _apply(ledger, run_id=OTHER_RUN_ID)

    with pytest.raises(OwnerAdjudicationTransitionNotFound):
        _apply(ledger, adjudication_id=SECOND_ADJUDICATION_ID)

    assert _state(database)[0] == "owner_review"
    assert _state(database)[2:] == ([], [])


@pytest.mark.parametrize(
    ("reason", "key"),
    [
        ("The contact email is owner@example.com and must not be stored.", "stage84-key"),
        ("Apply the adjudication with a reviewed rationale for this task.", "0912345678"),
    ],
)
def test_transition_privacy_screens_reason_and_idempotency_key(tmp_path, reason, key):
    ledger, database = _create_ledger(tmp_path)

    with pytest.raises(OwnerAdjudicationTransitionError, match="privacy policy"):
        _apply(ledger, reason=reason, key=key)

    work, run, events, receipts = _state(database)
    assert work == "owner_review"
    assert run == "awaiting_review"
    assert events == []
    assert receipts == []


def test_transition_rolls_back_work_item_if_portfolio_event_insert_fails(tmp_path):
    ledger, database = _create_ledger(tmp_path)
    with sqlite3.connect(database) as conn:
        conn.execute(
            """
            CREATE TRIGGER reject_transition_event
            BEFORE INSERT ON portfolio_events
            BEGIN
                SELECT RAISE(ABORT, 'test event failure');
            END
            """
        )

    with pytest.raises(OwnerAdjudicationTransitionConflict):
        _apply(ledger)

    with sqlite3.connect(database) as conn:
        assert conn.execute(
            "SELECT status FROM portfolio_work_items WHERE work_item_id=?",
            (WORK_ITEM_ID,),
        ).fetchone()[0] == "owner_review"
        assert conn.execute(
            "SELECT COUNT(*) FROM owner_adjudication_work_item_transitions"
        ).fetchone()[0] == 0
        assert conn.execute(
            "SELECT COUNT(*) FROM portfolio_events WHERE entity_id=?",
            (WORK_ITEM_ID,),
        ).fetchone()[0] == 0


def test_transition_receipts_are_append_only(tmp_path):
    ledger, database = _create_ledger(tmp_path)
    transition, _, _, _ = _apply(ledger)

    with sqlite3.connect(database) as conn:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute(
                "UPDATE owner_adjudication_work_item_transitions SET reason=? WHERE transition_id=?",
                ("Attempt to rewrite the owner transition receipt.", transition.transition_id),
            )
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute(
                "DELETE FROM owner_adjudication_work_item_transitions WHERE transition_id=?",
                (transition.transition_id,),
            )

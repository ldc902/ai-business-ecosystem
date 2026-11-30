import sqlite3

import pytest

from ai_company.proposal_validation_ledger import (
    ProposalValidationLedger,
    ProposalValidationLedgerError,
)

PROPOSAL_ID = "123e4567-e89b-42d3-a456-426614174000"
ARTIFACT_SHA = "a" * 64
SOURCE_SHA = "b" * 40
MANIFEST_SHA = "c" * 64
PROFILE_SHA = "e" * 64
IMAGE_REF = "registry.example/validator@sha256:" + "d" * 64


def create_attempt(ledger):
    return ledger.start_attempt(
        proposal_id=PROPOSAL_ID,
        artifact_sha256=ARTIFACT_SHA,
        source_sha=SOURCE_SHA,
        manifest_sha256=MANIFEST_SHA,
        image_ref=IMAGE_REF,
        validator_version="python-fixed-v1",
        validator_profile_sha256=PROFILE_SHA,
    )


def test_validation_ledger_persists_identity_and_ordered_events(tmp_path):
    database = str(tmp_path / "validation.sqlite3")
    ledger = ProposalValidationLedger(database)
    run_id = create_attempt(ledger)
    ledger.append_event(run_id, "snapshot_materialized", {"file_count": 7, "total_bytes": 4096})
    ledger.append_event(
        run_id,
        "validator_completed",
        {
            "success": True,
            "failure_code": None,
            "steps": [{
                "command_id": "compile",
                "output_sha256": "f" * 64,
                "exit_code": 0,
                "container_cleanup_verified": True,
            }],
        },
    )
    ledger.append_event(run_id, "snapshot_cleanup_verified", {"verified": True})
    ledger.finish(run_id, "succeeded")

    reopened = ProposalValidationLedger(database)
    record = reopened.get_run(run_id)
    assert record is not None
    assert record["status"] == "succeeded"
    assert record["proposal_id"] == PROPOSAL_ID
    assert record["artifact_sha256"] == ARTIFACT_SHA
    assert record["source_sha"] == SOURCE_SHA
    assert record["manifest_sha256"] == MANIFEST_SHA
    assert record["image_ref"] == IMAGE_REF
    assert record["image_digest"] == "d" * 64
    assert record["validator_version"] == "python-fixed-v1"
    assert record["validator_profile_sha256"] == PROFILE_SHA
    assert [event["sequence"] for event in record["events"]] == [1, 2, 3, 4, 5]
    assert reopened.list_for_proposal(PROPOSAL_ID)[0]["run_id"] == run_id


def test_validation_ledger_rejects_updates_and_deletes(tmp_path):
    database = str(tmp_path / "validation.sqlite3")
    ledger = ProposalValidationLedger(database)
    run_id = create_attempt(ledger)
    with sqlite3.connect(database) as connection:
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            connection.execute(
                "UPDATE proposal_validation_runs SET validator_version='changed' WHERE run_id=?",
                (run_id,),
            )
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            connection.execute(
                "DELETE FROM proposal_validation_events WHERE run_id=?",
                (run_id,),
            )


def test_validation_ledger_rejects_unpinned_or_invalid_identity(tmp_path):
    ledger = ProposalValidationLedger(str(tmp_path / "validation.sqlite3"))
    with pytest.raises(ProposalValidationLedgerError, match="pinned"):
        ledger.start_attempt(
            proposal_id=PROPOSAL_ID,
            artifact_sha256=ARTIFACT_SHA,
            source_sha=SOURCE_SHA,
            manifest_sha256=MANIFEST_SHA,
            image_ref="registry.example/validator:latest",
            validator_version="python-fixed-v1",
            validator_profile_sha256=PROFILE_SHA,
        )
    with pytest.raises(ProposalValidationLedgerError, match="proposal_id"):
        ledger.start_attempt(
            proposal_id="not-a-uuid",
            artifact_sha256=ARTIFACT_SHA,
            source_sha=SOURCE_SHA,
            manifest_sha256=MANIFEST_SHA,
            image_ref=IMAGE_REF,
            validator_version="python-fixed-v1",
            validator_profile_sha256=PROFILE_SHA,
        )


def test_validation_ledger_rejects_unknown_or_oversized_events(tmp_path):
    ledger = ProposalValidationLedger(str(tmp_path / "validation.sqlite3"))
    run_id = create_attempt(ledger)
    with pytest.raises(ProposalValidationLedgerError, match="event type"):
        ledger.append_event(run_id, "raw_output", {})
    with pytest.raises(ProposalValidationLedgerError, match="size limit"):
        ledger.append_event(run_id, "validation_failed", {"reason": "x" * 40_000})


def test_validation_ledger_marks_incomplete_attempt_as_started(tmp_path):
    ledger = ProposalValidationLedger(str(tmp_path / "validation.sqlite3"))
    run_id = create_attempt(ledger)
    record = ledger.get_run(run_id)
    assert record is not None
    assert record["status"] == "started"
    assert len(record["events"]) == 1



def test_validation_ledger_rejects_events_after_finalization(tmp_path):
    ledger = ProposalValidationLedger(str(tmp_path / "validation.sqlite3"))
    run_id = create_attempt(ledger)
    ledger.finish(run_id, "blocked", "sandbox_execution_disabled")
    with pytest.raises(ProposalValidationLedgerError, match="already finalized"):
        ledger.append_event(run_id, "validation_failed", {"failure_code": "late_event"})
    record = ledger.get_run(run_id)
    assert record is not None
    assert record["status"] == "blocked"
    assert record["events"][-1]["event_type"] == "attempt_finished"

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

import pytest

from ai_company.artifact_evidence import ReadOnlyArtifactEvidenceReader
from ai_company.owner_completion import (
    OwnerAttestedWorkItemCompletionLedger,
    OwnerCompletionConflict,
    OwnerCompletionError,
    OwnerCompletionNotFound,
)


RUN_ID = "5f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
WORK_ITEM_ID = "4f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
ADJUDICATION_ID = "3f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
TRANSITION_ID = "2f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
OWNER_ID = "configured-owner-operator"
SOURCE_BRANCH = "feat/source-bound-task"
SOURCE_SHA = "a" * 40
CONTRACT_SHA = "b" * 64
ALLOWLIST = [
    "docs/build-evidence.json",
    "docs/test-evidence.json",
    "dist/result.txt",
]
BUILD_REF = "docs/build-evidence.json"
TEST_REF = "docs/test-evidence.json"
OUTPUT_REF = "dist/result.txt"
OUTPUT_BYTES = b"deterministic text build output\n"


def _write_evidence(
    workspace: Path,
    *,
    source_sha: str = SOURCE_SHA,
    build_status: str = "passed",
    test_status: str = "passed",
    passed_tests: int = 1090,
    failed_tests: int = 0,
    skipped_tests: int = 0,
    output_ref: str = OUTPUT_REF,
    output_sha256: str | None = None,
):
    (workspace / "docs").mkdir(parents=True, exist_ok=True)
    (workspace / "dist").mkdir(parents=True, exist_ok=True)
    (workspace / OUTPUT_REF).write_bytes(OUTPUT_BYTES)
    actual_output_sha = hashlib.sha256(OUTPUT_BYTES).hexdigest()
    build = {
        "schema": "ai-business-ecosystem.build-evidence.v1",
        "source_sha": source_sha,
        "status": build_status,
        "command": "python -m build",
        "output_ref": output_ref,
        "output_sha256": output_sha256 or actual_output_sha,
    }
    test = {
        "schema": "ai-business-ecosystem.test-evidence.v1",
        "source_sha": source_sha,
        "status": test_status,
        "command": "pytest -q",
        "passed_tests": passed_tests,
        "failed_tests": failed_tests,
        "skipped_tests": skipped_tests,
    }
    build_bytes = json.dumps(build, sort_keys=True, separators=(",", ":")).encode("utf-8")
    test_bytes = json.dumps(test, sort_keys=True, separators=(",", ":")).encode("utf-8")
    (workspace / BUILD_REF).write_bytes(build_bytes)
    (workspace / TEST_REF).write_bytes(test_bytes)
    return {
        "build_sha": hashlib.sha256(build_bytes).hexdigest(),
        "test_sha": hashlib.sha256(test_bytes).hexdigest(),
        "output_sha": actual_output_sha,
    }


def _fixture(
    tmp_path: Path,
    *,
    verdict: str = "supports_all_criteria",
    owner_id: str = OWNER_ID,
    source_sha: str = SOURCE_SHA,
    contract_sha: str = CONTRACT_SHA,
    run_status: str = "awaiting_review",
    work_status: str = "accepted",
    add_later_adjudication: bool = False,
):
    database = tmp_path / "owner-completion.sqlite3"
    with sqlite3.connect(database) as conn:
        conn.execute(
            """
            CREATE TABLE agent_runs (
                run_id TEXT PRIMARY KEY,
                work_item_id TEXT NOT NULL,
                source_branch TEXT NOT NULL,
                source_sha TEXT NOT NULL,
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
                path_allowlist_json TEXT NOT NULL,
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
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE owner_adjudication_work_item_transitions (
                transition_id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL,
                work_item_id TEXT NOT NULL,
                adjudication_id TEXT NOT NULL,
                task_contract_sha256 TEXT NOT NULL,
                owner_verdict TEXT NOT NULL,
                from_status TEXT NOT NULL,
                to_status TEXT NOT NULL,
                actor TEXT NOT NULL,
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
            "INSERT INTO portfolio_work_items VALUES (?, ?, ?, ?)",
            (WORK_ITEM_ID, work_status, json.dumps(ALLOWLIST), "2026-12-02T00:00:00+00:00"),
        )
        conn.execute(
            "INSERT INTO agent_runs VALUES (?, ?, ?, ?, ?, ?)",
            (RUN_ID, WORK_ITEM_ID, SOURCE_BRANCH, source_sha, CONTRACT_SHA, run_status),
        )
        conn.execute(
            "INSERT INTO owner_run_adjudications VALUES (?, ?, ?, ?, ?, ?)",
            (
                ADJUDICATION_ID,
                RUN_ID,
                contract_sha,
                owner_id,
                verdict,
                "2026-12-02T00:00:00.000001+00:00",
            ),
        )
        conn.execute(
            "INSERT INTO owner_adjudication_work_item_transitions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                TRANSITION_ID,
                RUN_ID,
                WORK_ITEM_ID,
                ADJUDICATION_ID,
                CONTRACT_SHA,
                verdict,
                "owner_review",
                "accepted",
                OWNER_ID,
                "2026-12-02T00:00:00.000002+00:00",
            ),
        )
        if add_later_adjudication:
            conn.execute(
                "INSERT INTO owner_run_adjudications VALUES (?, ?, ?, ?, ?, ?)",
                (
                    "6f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82",
                    RUN_ID,
                    CONTRACT_SHA,
                    OWNER_ID,
                    "supports_all_criteria",
                    "2026-12-02T00:00:00.000003+00:00",
                ),
            )
    workspace = tmp_path / "evidence-workspace"
    hashes = _write_evidence(workspace, source_sha=source_sha)
    reader = ReadOnlyArtifactEvidenceReader(str(workspace))
    ledger = OwnerAttestedWorkItemCompletionLedger(str(database))
    return ledger, database, reader, hashes, workspace


def _complete(
    ledger,
    hashes,
    reader,
    *,
    adjudication_id=ADJUDICATION_ID,
    reason="The owner inspected the exact build and test evidence files.",
    key="owner-completion-test-v1",
    actor=OWNER_ID,
    run_id=RUN_ID,
    build_ref=BUILD_REF,
    test_ref=TEST_REF,
    build_sha=None,
    test_sha=None,
):
    return ledger.complete(
        run_id,
        adjudication_id=adjudication_id,
        build_evidence_ref=build_ref,
        build_evidence_sha256=build_sha or hashes["build_sha"],
        test_evidence_ref=test_ref,
        test_evidence_sha256=test_sha or hashes["test_sha"],
        actor=actor,
        reason=reason,
        idempotency_key=key,
        artifact_reader=reader,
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
            "SELECT * FROM owner_attested_work_item_completions"
        ).fetchall()
    return work, run, events, receipts


def test_owner_can_complete_accepted_work_with_exact_source_bound_evidence(tmp_path):
    ledger, database, reader, hashes, _ = _fixture(tmp_path)

    record, created, status = _complete(ledger, hashes, reader)

    assert created is True
    assert status == "done"
    assert record.run_id == RUN_ID
    assert record.work_item_id == WORK_ITEM_ID
    assert record.adjudication_id == ADJUDICATION_ID
    assert record.adjudication_transition_id == TRANSITION_ID
    assert record.source_branch == SOURCE_BRANCH
    assert record.source_sha == SOURCE_SHA
    assert record.task_contract_sha256 == CONTRACT_SHA
    assert record.build_evidence_sha256 == hashes["build_sha"]
    assert record.build_output_sha256 == hashes["output_sha"]
    assert record.test_evidence_sha256 == hashes["test_sha"]
    assert record.passed_tests == 1090
    assert record.failed_tests == 0
    assert record.skipped_tests == 0
    work, run, events, receipts = _state(database)
    assert work == "done"
    assert run == "awaiting_review"
    assert len(events) == 1
    assert events[0][0] == "owner_attested_completion"
    assert len(receipts) == 1
    assert json.loads(events[0][1])["completion_semantics"] == "owner_attested"


def test_completion_replay_is_idempotent_and_changed_content_conflicts(tmp_path):
    ledger, database, reader, hashes, _ = _fixture(tmp_path)

    first, created, _ = _complete(ledger, hashes, reader)
    replay, replay_created, status = _complete(ledger, hashes, reader)

    assert created is True
    assert replay_created is False
    assert replay.completion_id == first.completion_id
    assert status == "done"
    assert len(_state(database)[2]) == 1
    assert len(_state(database)[3]) == 1

    with pytest.raises(OwnerCompletionConflict):
        _complete(
            ledger,
            hashes,
            reader,
            reason="A different owner statement cannot reuse the same idempotency key.",
        )
    assert len(_state(database)[3]) == 1


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        ({"verdict": "changes_requested"}, OwnerCompletionError),
        ({"owner_id": "other-owner"}, OwnerCompletionError),
        ({"contract_sha": "c" * 64}, OwnerCompletionError),
        ({"run_status": "running"}, OwnerCompletionError),
        ({"work_status": "owner_review"}, OwnerCompletionError),
        ({"source_sha": "not-a-commit-sha"}, OwnerCompletionError),
        ({"add_later_adjudication": True}, OwnerCompletionConflict),
    ],
)
def test_completion_requires_exact_accepted_adjudication_and_state(tmp_path, kwargs, expected):
    ledger, database, reader, hashes, _ = _fixture(tmp_path, **kwargs)

    with pytest.raises(expected):
        _complete(ledger, hashes, reader)

    work, run, events, receipts = _state(database)
    assert work == kwargs.get("work_status", "accepted")
    assert run == kwargs.get("run_status", "awaiting_review")
    assert events == []
    assert receipts == []


def test_completion_requires_exact_recorded_transition_to_accepted(tmp_path):
    ledger, database, reader, hashes, _ = _fixture(tmp_path)
    with sqlite3.connect(database) as conn:
        conn.execute(
            "UPDATE owner_adjudication_work_item_transitions SET to_status='rejected'"
        )
    with pytest.raises(OwnerCompletionError):
        _complete(ledger, hashes, reader)
    assert _state(database)[0] == "accepted"
    assert _state(database)[2:] == ([], [])


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("source_sha", "d" * 40),
        ("build_status", "failed"),
        ("test_status", "failed"),
        ("passed_tests", 0),
        ("failed_tests", 1),
        ("skipped_tests", -1),
        ("output_sha256", "e" * 64),
    ],
)
def test_completion_rejects_mismatched_or_failed_evidence(tmp_path, field, value):
    ledger, database, reader, hashes, workspace = _fixture(tmp_path)
    values = {field: value}
    _write_evidence(workspace, **values)
    hashes = {
        "build_sha": hashlib.sha256((workspace / BUILD_REF).read_bytes()).hexdigest(),
        "test_sha": hashlib.sha256((workspace / TEST_REF).read_bytes()).hexdigest(),
        "output_sha": hashlib.sha256(OUTPUT_BYTES).hexdigest(),
    }

    with pytest.raises(OwnerCompletionError):
        _complete(ledger, hashes, reader)
    assert _state(database)[0] == "accepted"
    assert _state(database)[2:] == ([], [])


def test_completion_requires_evidence_refs_inside_exact_task_allowlist(tmp_path):
    ledger, database, reader, hashes, _ = _fixture(tmp_path)
    with pytest.raises(OwnerCompletionError):
        _complete(ledger, hashes, reader, build_ref="../outside.json")
    assert _state(database)[0] == "accepted"
    assert _state(database)[2:] == ([], [])


def test_completion_rejects_same_build_and_test_file(tmp_path):
    ledger, database, reader, hashes, _ = _fixture(tmp_path)
    with pytest.raises(OwnerCompletionError, match="separate files"):
        _complete(ledger, hashes, reader, test_ref=BUILD_REF)
    assert _state(database)[0] == "accepted"
    assert _state(database)[2:] == ([], [])


def test_completion_rejects_output_reference_outside_allowlist(tmp_path):
    ledger, database, reader, hashes, workspace = _fixture(tmp_path)
    _write_evidence(workspace, output_ref="../outside.txt")
    hashes = {
        "build_sha": hashlib.sha256((workspace / BUILD_REF).read_bytes()).hexdigest(),
        "test_sha": hashlib.sha256((workspace / TEST_REF).read_bytes()).hexdigest(),
        "output_sha": hashlib.sha256(OUTPUT_BYTES).hexdigest(),
    }
    with pytest.raises(OwnerCompletionError):
        _complete(ledger, hashes, reader)
    assert _state(database)[0] == "accepted"
    assert _state(database)[2:] == ([], [])


def test_completion_requires_a_configured_artifact_reader(tmp_path):
    ledger, database, _, hashes, _ = _fixture(tmp_path)
    with pytest.raises(OwnerCompletionError, match="workspace"):
        _complete(ledger, hashes, None)
    assert _state(database)[0] == "accepted"
    assert _state(database)[2:] == ([], [])


@pytest.mark.parametrize(
    ("reason", "key"),
    [
        ("A contact address owner@example.com was included in the reason.", "safe-key-v1"),
        ("The owner inspected reports with a safe reason.", "0912345678"),
    ],
)
def test_completion_privacy_screens_persisted_reason_and_idempotency_key(
    tmp_path, reason, key
):
    ledger, database, reader, hashes, _ = _fixture(tmp_path)
    with pytest.raises(OwnerCompletionError, match="privacy policy"):
        _complete(ledger, hashes, reader, reason=reason, key=key)
    assert _state(database)[0] == "accepted"
    assert _state(database)[2:] == ([], [])


def test_completion_receipt_is_append_only_and_guards_done_without_receipt(tmp_path):
    ledger, database, reader, hashes, _ = _fixture(tmp_path)

    with sqlite3.connect(database) as conn:
        with pytest.raises(sqlite3.IntegrityError, match="completion requires"):
            conn.execute(
                "UPDATE portfolio_work_items SET status='done' WHERE work_item_id=?",
                (WORK_ITEM_ID,),
            )

    record, _, _ = _complete(ledger, hashes, reader)
    with sqlite3.connect(database) as conn:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute(
                "UPDATE owner_attested_work_item_completions SET reason=? WHERE completion_id=?",
                ("Rewrite immutable completion receipt reason.", record.completion_id),
            )
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute(
                "DELETE FROM owner_attested_work_item_completions WHERE completion_id=?",
                (record.completion_id,),
            )


def test_completion_rejects_unknown_adjudication(tmp_path):
    ledger, database, reader, hashes, _ = _fixture(tmp_path)
    with pytest.raises(OwnerCompletionNotFound):
        _complete(
            ledger,
            hashes,
            reader,
            adjudication_id="6f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82",
        )
    assert _state(database)[0] == "accepted"
    assert _state(database)[2:] == ([], [])

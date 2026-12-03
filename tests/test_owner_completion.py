from __future__ import annotations

import hashlib
import json
import sqlite3

import pytest

from ai_company.artifact_evidence import ReadOnlyArtifactEvidenceReader
from ai_company.github_actions_provenance import GitHubActionsUnavailable, GitHubActionsVerificationError
from ai_company.owner_completion import (
    OwnerAttestedWorkItemCompletionLedger,
    OwnerCompletionConflict,
    OwnerCompletionError,
)

RUN_ID = "5f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
WORK_ITEM_ID = "4f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
ADJUDICATION_ID = "3f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
TRANSITION_ID = "2f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
OWNER_ID = "configured-owner-operator"
SOURCE_SHA = "b" * 40
CONTRACT_SHA = "a" * 64
ARTIFACT_SHA = "c" * 64
BUILD_REF = "docs/build-evidence.json"
TEST_REF = "docs/test-evidence.json"
OUTPUT_REF = "dist/product-output.txt"
ALLOWLIST = [BUILD_REF, TEST_REF, OUTPUT_REF]


class FakeGitHubVerifier:
    def __init__(self, *, error=None):
        self.error = error
        self.calls = []

    def verify(self, *, repository_url, workflow_run_id, expected_branch, expected_sha):
        self.calls.append((repository_url, workflow_run_id, expected_branch, expected_sha))
        if self.error is not None:
            raise self.error
        from types import SimpleNamespace
        return SimpleNamespace(
            repository_full_name="example/product",
            workflow_run_id=workflow_run_id,
            workflow_run_url=f"https://github.com/example/product/actions/runs/{workflow_run_id}",
            workflow_id=123,
            workflow_name="CI",
            workflow_path=".github/workflows/ci.yml",
            event="push",
            head_branch=expected_branch,
            head_sha=expected_sha,
            status="completed",
            conclusion="success",
            run_attempt=1,
            run_created_at="2026-12-03T00:00:00Z",
            run_updated_at="2026-12-03T00:01:00Z",
            job_names=("test (3.11)", "test (3.12)"),
            jobs_sha256="e" * 64,
            verification_sha256="f" * 64,
            verified_at="2026-12-03T00:02:00+00:00",
        )


def _write_reports(workspace, *, source_sha=SOURCE_SHA, passed=42, failed=0, skipped=0,
                   output_text=None, output_sha_override=None):
    output_text = output_text if output_text is not None else f"Built product for {source_sha}\n"
    output_path = workspace / OUTPUT_REF
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(output_text.encode("utf-8"))
    output_sha = output_sha_override or hashlib.sha256(output_text.encode("utf-8")).hexdigest()
    build_doc = {
        "schema": "ai-business-ecosystem.build-evidence.v1",
        "source_sha": source_sha,
        "status": "passed",
        "command": "python -m build",
        "output_ref": OUTPUT_REF,
        "output_sha256": output_sha,
    }
    test_doc = {
        "schema": "ai-business-ecosystem.test-evidence.v1",
        "source_sha": source_sha,
        "status": "passed",
        "command": "python -m pytest -q",
        "passed_tests": passed,
        "failed_tests": failed,
        "skipped_tests": skipped,
    }
    build_bytes = json.dumps(build_doc, sort_keys=True, separators=(",", ":")).encode("utf-8")
    test_bytes = json.dumps(test_doc, sort_keys=True, separators=(",", ":")).encode("utf-8")
    build_path = workspace / BUILD_REF
    test_path = workspace / TEST_REF
    build_path.parent.mkdir(parents=True, exist_ok=True)
    test_path.parent.mkdir(parents=True, exist_ok=True)
    build_path.write_bytes(build_bytes)
    test_path.write_bytes(test_bytes)
    return {
        "build_sha": hashlib.sha256(build_bytes).hexdigest(),
        "test_sha": hashlib.sha256(test_bytes).hexdigest(),
        "build_doc": build_doc,
        "test_doc": test_doc,
        "output_text": output_text,
    }


def _context(tmp_path, *, artifact_bytes_verified=1, artifact_sha=ARTIFACT_SHA,
             verdict="supports_all_criteria", run_status="awaiting_review",
             work_status="accepted", actor=OWNER_ID, transition_status="accepted"):
    database = tmp_path / "owner-completion.sqlite3"
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    reports = _write_reports(workspace)
    with sqlite3.connect(database) as conn:
        conn.executescript(
            """
            CREATE TABLE agent_runs (
                run_id TEXT PRIMARY KEY,
                work_item_id TEXT NOT NULL,
                source_branch TEXT NOT NULL,
                source_sha TEXT NOT NULL,
                task_contract_sha256 TEXT NOT NULL,
                status TEXT NOT NULL
            );
            CREATE TABLE portfolio_products (
                product_id TEXT PRIMARY KEY,
                repository_url TEXT NOT NULL
            );
            CREATE TABLE portfolio_work_items (
                work_item_id TEXT PRIMARY KEY,
                product_id TEXT NOT NULL,
                status TEXT NOT NULL,
                path_allowlist_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE owner_run_adjudications (
                adjudication_id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL,
                task_contract_sha256 TEXT NOT NULL,
                owner_id TEXT NOT NULL,
                verdict TEXT NOT NULL,
                artifact_bytes_verified INTEGER NOT NULL,
                artifact_sha256 TEXT,
                created_at TEXT NOT NULL
            );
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
                reason TEXT NOT NULL,
                idempotency_key TEXT NOT NULL UNIQUE,
                request_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE portfolio_events (
                event_id TEXT PRIMARY KEY,
                entity_type TEXT NOT NULL,
                entity_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                actor TEXT NOT NULL,
                details_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )
        conn.execute(
            "INSERT INTO agent_runs VALUES (?, ?, ?, ?, ?, ?)",
            (RUN_ID, WORK_ITEM_ID, "feature/completion-test", SOURCE_SHA, CONTRACT_SHA, run_status),
        )
        conn.execute(
            "INSERT INTO portfolio_products VALUES (?, ?)",
            ("completion_test", "https://github.com/example/product"),
        )
        conn.execute(
            "INSERT INTO portfolio_work_items VALUES (?, ?, ?, ?, ?)",
            (WORK_ITEM_ID, "completion_test", work_status, json.dumps(ALLOWLIST), "2026-12-02T00:00:00+00:00"),
        )
        conn.execute(
            "INSERT INTO owner_run_adjudications VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (ADJUDICATION_ID, RUN_ID, CONTRACT_SHA, actor, verdict, artifact_bytes_verified,
             artifact_sha, "2026-12-02T00:00:01+00:00"),
        )
        conn.execute(
            "INSERT INTO owner_adjudication_work_item_transitions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (TRANSITION_ID, RUN_ID, WORK_ITEM_ID, ADJUDICATION_ID, CONTRACT_SHA,
             verdict, "owner_review", transition_status, actor,
             "Apply the exact owner decision to this work item.",
             "stage84-accepted-transition-v1", "d" * 64, "2026-12-02T00:00:02+00:00"),
        )
    reader = ReadOnlyArtifactEvidenceReader(str(workspace))
    ledger = OwnerAttestedWorkItemCompletionLedger(str(database))
    verifier = FakeGitHubVerifier()
    return {
        "database": database,
        "workspace": workspace,
        "reader": reader,
        "ledger": ledger,
        "verifier": verifier,
        "reports": reports,
    }


def _complete(context, **overrides):
    values = {
        "run_id": RUN_ID,
        "adjudication_id": ADJUDICATION_ID,
        "workflow_run_id": 46935000001,
        "build_evidence_ref": BUILD_REF,
        "build_evidence_sha256": context["reports"]["build_sha"],
        "test_evidence_ref": TEST_REF,
        "test_evidence_sha256": context["reports"]["test_sha"],
        "actor": OWNER_ID,
        "reason": "I inspected the exact source-bound build and test evidence.",
        "idempotency_key": "stage85-completion-receipt-v1",
        "artifact_reader": context["reader"],
        "github_verifier": context["verifier"],
    }
    values.update(overrides)
    return context["ledger"].complete(**values)


def _state(database):
    with sqlite3.connect(database) as conn:
        work = conn.execute(
            "SELECT status FROM portfolio_work_items WHERE work_item_id=?", (WORK_ITEM_ID,)
        ).fetchone()[0]
        run = conn.execute(
            "SELECT status FROM agent_runs WHERE run_id=?", (RUN_ID,)
        ).fetchone()[0]
        receipts = conn.execute(
            "SELECT * FROM owner_attested_work_item_completions"
        ).fetchall()
        events = conn.execute(
            "SELECT event_type, details_json FROM portfolio_events WHERE entity_id=?",
            (WORK_ITEM_ID,),
        ).fetchall()
    return work, run, receipts, events


def test_owner_attested_completion_atomically_marks_work_done(tmp_path):
    context = _context(tmp_path)

    record, created, status = _complete(context)

    assert created is True
    assert status == "done"
    assert record.run_id == RUN_ID
    assert record.work_item_id == WORK_ITEM_ID
    assert record.adjudication_id == ADJUDICATION_ID
    assert record.source_sha == SOURCE_SHA
    assert record.owner_adjudication_transition_id == TRANSITION_ID
    assert record.passed_tests == 42
    assert record.failed_tests == 0
    assert record.skipped_tests == 0
    assert record.workflow_run_id == 46935000001
    assert record.repository_full_name == "example/product"
    assert record.workflow_job_names == ("test (3.11)", "test (3.12)")
    assert record.completion_semantics == "owner_attested_github_actions_metadata_verified"
    assert record.automated_ci_attestation_verified is False
    assert record.artifact_signature_verified is False
    assert context["verifier"].calls[0] == (
        "https://github.com/example/product", 46935000001, "feature/completion-test", SOURCE_SHA
    )
    work, run, receipts, events = _state(context["database"])
    assert work == "done"
    assert run == "awaiting_review"
    assert len(receipts) == 1
    assert len(events) == 1
    assert events[0][0] == "owner_attested_completion"
    details = json.loads(events[0][1])
    assert details["completion_semantics"] == "owner_attested_github_actions_metadata_verified"
    assert details["github_actions_metadata_verified"] is True
    assert details["automated_ci_attestation_verified"] is False
    assert details["external_actions_enabled"] is False


def test_completion_is_idempotent_and_conflicts_on_changed_request(tmp_path):
    context = _context(tmp_path)
    first, created, _ = _complete(context)
    replay, replay_created, status = _complete(context)

    assert created is True
    assert replay_created is False
    assert replay.completion_id == first.completion_id
    assert status == "done"
    assert len(_state(context["database"])[2]) == 1

    with pytest.raises(OwnerCompletionConflict):
        _complete(
            context,
            reason="A changed owner reason cannot reuse the same idempotency key.",
        )
    assert len(_state(context["database"])[2]) == 1


def test_sqlite_trigger_blocks_direct_done_transition_without_receipt(tmp_path):
    context = _context(tmp_path)

    with sqlite3.connect(context["database"]) as conn:
        with pytest.raises(sqlite3.IntegrityError, match="owner-attested receipt"):
            conn.execute(
                "UPDATE portfolio_work_items SET status='done' WHERE work_item_id=?",
                (WORK_ITEM_ID,),
            )

    assert _state(context["database"])[0] == "accepted"
    assert _state(context["database"])[2] == []


def test_completion_rejects_missing_artifact_workspace(tmp_path):
    context = _context(tmp_path)
    with pytest.raises(OwnerCompletionError, match="workspace"):
        _complete(context, artifact_reader=None)
    assert _state(context["database"])[0] == "accepted"


def test_completion_rejects_unverified_or_malformed_adjudication_artifact_digest(tmp_path):
    context = _context(tmp_path, artifact_bytes_verified=0, artifact_sha=ARTIFACT_SHA)
    with pytest.raises(OwnerCompletionError, match="byte-verified artifact"):
        _complete(context)
    assert _state(context["database"])[0] == "accepted"
    assert _state(context["database"])[2] == []


@pytest.mark.parametrize(
    "artifact_sha",
    ["not-a-digest", None, "A" * 64],
)
def test_completion_rejects_malformed_adjudication_sha256(tmp_path, artifact_sha):
    context = _context(tmp_path, artifact_sha=artifact_sha)
    with pytest.raises(OwnerCompletionError, match="byte-verified artifact"):
        _complete(context)
    assert _state(context["database"])[0] == "accepted"


def test_completion_requires_latest_adjudication(tmp_path):
    context = _context(tmp_path)
    with sqlite3.connect(context["database"]) as conn:
        conn.execute(
            "INSERT INTO owner_run_adjudications VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("6f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82", RUN_ID, CONTRACT_SHA,
             OWNER_ID, "insufficient_evidence", 0, None, "2026-12-02T00:00:03+00:00"),
        )

    with pytest.raises(OwnerCompletionConflict, match="latest"):
        _complete(context)
    assert _state(context["database"])[0] == "accepted"
    assert _state(context["database"])[2] == []


def test_completion_requires_exact_latest_accepted_transition(tmp_path):
    context = _context(tmp_path)
    with sqlite3.connect(context["database"]) as conn:
        conn.execute(
            "INSERT INTO owner_adjudication_work_item_transitions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("7f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82", RUN_ID, WORK_ITEM_ID,
             ADJUDICATION_ID, CONTRACT_SHA, "supports_all_criteria", "owner_review",
             "blocked", OWNER_ID, "A later transition changed the work-item outcome.",
             "stage84-later-transition-v1", "e" * 64, "2026-12-02T00:00:03+00:00"),
        )

    with pytest.raises(OwnerCompletionError, match="latest owner-adjudication transition"):
        _complete(context)
    assert _state(context["database"])[0] == "accepted"
    assert _state(context["database"])[2] == []


def test_completion_rejects_non_owner_or_non_accepted_adjudication(tmp_path):
    context = _context(tmp_path, actor="different-owner")
    with pytest.raises(OwnerCompletionError, match="configured owner"):
        _complete(context)
    assert _state(context["database"])[2] == []


def test_completion_rejects_non_awaiting_review_agent_run(tmp_path):
    context = _context(tmp_path, run_status="blocked")
    with pytest.raises(OwnerCompletionError, match="awaiting_review"):
        _complete(context)
    assert _state(context["database"])[0] == "accepted"


def test_completion_rejects_non_accepted_work_item(tmp_path):
    context = _context(tmp_path, work_status="owner_review")
    with pytest.raises(OwnerCompletionError, match="accepted work item"):
        _complete(context)
    assert _state(context["database"])[0] == "owner_review"


def test_completion_rejects_source_sha_mismatch_in_evidence(tmp_path):
    context = _context(tmp_path)
    reports = _write_reports(context["workspace"], source_sha="e" * 40)
    with pytest.raises(OwnerCompletionError, match="exact source commit"):
        _complete(
            context,
            build_evidence_sha256=reports["build_sha"],
            test_evidence_sha256=reports["test_sha"],
        )
    assert _state(context["database"])[0] == "accepted"
    assert _state(context["database"])[2] == []


def test_completion_rejects_build_output_digest_mismatch(tmp_path):
    context = _context(tmp_path)
    reports = _write_reports(
        context["workspace"],
        output_sha_override="f" * 64,
    )
    with pytest.raises(OwnerCompletionError, match="output bytes"):
        _complete(
            context,
            build_evidence_sha256=reports["build_sha"],
            test_evidence_sha256=reports["test_sha"],
        )
    assert _state(context["database"])[0] == "accepted"


@pytest.mark.parametrize(
    ("passed", "failed", "skipped"),
    [(0, 0, 0), (42, 1, 0), (42, 0, -1)],
)
def test_completion_rejects_invalid_test_counters(tmp_path, passed, failed, skipped):
    context = _context(tmp_path)
    reports = _write_reports(context["workspace"], passed=passed, failed=failed, skipped=skipped)
    with pytest.raises(OwnerCompletionError, match="Test evidence"):
        _complete(
            context,
            build_evidence_sha256=reports["build_sha"],
            test_evidence_sha256=reports["test_sha"],
        )
    assert _state(context["database"])[0] == "accepted"


def test_completion_rejects_unallowlisted_artifact_reference(tmp_path):
    context = _context(tmp_path)
    with pytest.raises(OwnerCompletionError, match="task allowlist"):
        _complete(context, build_evidence_ref="../outside.json")
    assert _state(context["database"])[0] == "accepted"


def test_completion_rejects_github_actions_run_for_wrong_source(tmp_path):
    context = _context(tmp_path)
    context["verifier"] = FakeGitHubVerifier(error=GitHubActionsVerificationError("mismatched source"))
    with pytest.raises(OwnerCompletionError, match="GitHub Actions run"):
        _complete(context)
    assert _state(context["database"])[0] == "accepted"
    assert _state(context["database"])[2] == []


def test_completion_fails_closed_when_github_actions_api_is_unavailable(tmp_path):
    context = _context(tmp_path)
    context["verifier"] = FakeGitHubVerifier(error=GitHubActionsUnavailable("rate limited"))
    with pytest.raises(GitHubActionsUnavailable):
        _complete(context)
    assert _state(context["database"])[0] == "accepted"
    assert _state(context["database"])[2] == []


def test_completion_receipt_is_append_only_and_failure_rolls_back_all_writes(tmp_path):
    context = _context(tmp_path)
    with sqlite3.connect(context["database"]) as conn:
        conn.execute(
            """
            CREATE TRIGGER reject_completion_event
            BEFORE INSERT ON portfolio_events
            BEGIN
                SELECT RAISE(ABORT, 'test completion event failure');
            END
            """
        )
    with pytest.raises(sqlite3.IntegrityError, match="test completion event failure"):
        _complete(context)
    work, run, receipts, events = _state(context["database"])
    assert work == "accepted"
    assert run == "awaiting_review"
    assert receipts == []
    assert events == []

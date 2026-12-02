from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest

from ai_company.artifact_evidence import ReadOnlyArtifactEvidenceReader
from ai_company.github_actions_provenance import GitHubActionsVerificationError
from ai_company.owner_completion import (
    OwnerCompletionConflict,
    OwnerCompletionError,
    OwnerWorkItemCompletionLedger,
)
from ai_company.portfolio_registry import PortfolioRegistry


OWNER_ID = "test-owner-operator"
PRODUCT_ID = "completion-fixture"
RUN_ID = "5f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
ADJUDICATION_ID = "4f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
SOURCE_SHA = "a" * 40
CONTRACT_SHA = "b" * 64
RESULT_REF = f".agent-artifacts/{RUN_ID}/result.md"
BUILD_REF = f".agent-artifacts/{RUN_ID}/build-evidence.json"
TEST_REF = f".agent-artifacts/{RUN_ID}/test-evidence.json"
OUTPUT_REF = f".agent-artifacts/{RUN_ID}/build-output.txt"
REPOSITORY_URL = "https://github.com/test-owner/test-project"


class FakeGitHubVerifier:
    def __init__(self, *, callback=None, fail=False):
        self.callback = callback
        self.fail = fail
        self.calls = []

    def verify(self, *, repository_url, workflow_run_id, expected_branch, expected_sha):
        self.calls.append((repository_url, workflow_run_id, expected_branch, expected_sha))
        if self.callback is not None:
            self.callback()
        if self.fail:
            raise GitHubActionsVerificationError("workflow run did not match CI profile")
        assert repository_url == REPOSITORY_URL
        assert workflow_run_id == 123456
        assert expected_branch == "feat/completion-test"
        assert expected_sha == SOURCE_SHA
        return SimpleNamespace(
            repository_full_name="test-owner/test-project",
            workflow_run_id=workflow_run_id,
            workflow_run_url=f"{REPOSITORY_URL}/actions/runs/{workflow_run_id}",
            workflow_id=987,
            workflow_name="CI",
            workflow_path=".github/workflows/ci.yml",
            event="push",
            head_branch=expected_branch,
            head_sha=expected_sha,
            status="completed",
            conclusion="success",
            run_attempt=1,
            run_created_at="2026-12-03T00:10:00Z",
            run_updated_at="2026-12-03T00:11:00Z",
            job_names=("test (3.11)", "test (3.12)"),
            jobs_sha256="c" * 64,
            verification_sha256="d" * 64,
            verified_at="2026-12-03T00:12:00+00:00",
        )


def _write_evidence(workspace: Path):
    run_root = workspace / ".agent-artifacts" / RUN_ID
    run_root.mkdir(parents=True)
    result_text = (
        "# Implemented result\n\n"
        "The implementation is bound to the exact source commit.\n"
    )
    (run_root / "result.md").write_text(result_text, encoding="utf-8")
    result_sha = hashlib.sha256(result_text.encode("utf-8")).hexdigest()

    output_text = "Build completed successfully.\n"
    (run_root / "build-output.txt").write_text(output_text, encoding="utf-8")
    output_sha = hashlib.sha256(output_text.encode("utf-8")).hexdigest()

    build_document = {
        "schema": "ai-business-ecosystem.build-evidence.v1",
        "source_sha": SOURCE_SHA,
        "status": "passed",
        "command": "python -m build",
        "output_ref": OUTPUT_REF,
        "output_sha256": output_sha,
    }
    build_text = json.dumps(
        build_document, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    (run_root / "build-evidence.json").write_text(build_text, encoding="utf-8")
    build_sha = hashlib.sha256(build_text.encode("utf-8")).hexdigest()

    test_document = {
        "schema": "ai-business-ecosystem.test-evidence.v1",
        "source_sha": SOURCE_SHA,
        "status": "passed",
        "command": "python -m pytest -q",
        "passed_tests": 1091,
        "failed_tests": 0,
        "skipped_tests": 0,
    }
    test_text = json.dumps(
        test_document, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    (run_root / "test-evidence.json").write_text(test_text, encoding="utf-8")
    test_sha = hashlib.sha256(test_text.encode("utf-8")).hexdigest()
    return {
        "result_sha": result_sha,
        "build_sha": build_sha,
        "test_sha": test_sha,
        "output_sha": output_sha,
        "output_text": output_text,
    }


def _setup_completion(tmp_path):
    database = tmp_path / "completion.sqlite3"
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    evidence = _write_evidence(workspace)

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
            CREATE TABLE owner_run_adjudications (
                adjudication_id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL,
                task_contract_sha256 TEXT NOT NULL,
                owner_id TEXT NOT NULL,
                verdict TEXT NOT NULL,
                artifact_bytes_verified INTEGER NOT NULL,
                artifact_ref TEXT NOT NULL,
                artifact_sha256 TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )

    portfolio = PortfolioRegistry(str(database))
    portfolio.register_product(
        product_id=PRODUCT_ID,
        name="Completion evidence fixture",
        description="A test-only project for the completion gate.",
        repository_url=REPOSITORY_URL,
        branch="main",
        lifecycle_status="development",
        actor=OWNER_ID,
    )
    work_item = portfolio.create_work_item(
        product_id=PRODUCT_ID,
        objective="Complete one source-bound work item after verifying build and test evidence.",
        acceptance_criteria=[
            "The task result is tied to the exact source commit.",
            "Build and test evidence is stored under the task allowlist.",
        ],
        path_allowlist=[RESULT_REF, BUILD_REF, TEST_REF, OUTPUT_REF],
        priority=80,
        idempotency_key="completion-fixture-work-item-v1",
        actor=OWNER_ID,
    )
    for status in ("queued", "planning", "proposal_ready", "owner_review"):
        work_item = portfolio.transition_work_item(
            work_item["work_item_id"],
            new_status=status,
            actor=OWNER_ID,
            reason=f"Move fixture work item into {status}.",
        )

    with sqlite3.connect(database) as conn:
        conn.execute(
            "INSERT INTO agent_runs VALUES (?, ?, ?, ?, ?, ?)",
            (
                RUN_ID,
                work_item["work_item_id"],
                "feat/completion-test",
                SOURCE_SHA,
                CONTRACT_SHA,
                "awaiting_review",
            ),
        )
        conn.execute(
            "INSERT INTO owner_run_adjudications VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                ADJUDICATION_ID,
                RUN_ID,
                CONTRACT_SHA,
                OWNER_ID,
                "supports_all_criteria",
                1,
                RESULT_REF,
                evidence["result_sha"],
                "2026-12-03T00:00:00+00:00",
            ),
        )

    accepted, _created, transition_id = portfolio.transition_work_item_from_adjudication(
        work_item["work_item_id"],
        adjudication_id=ADJUDICATION_ID,
        new_status="accepted",
        owner_id=OWNER_ID,
        reason="The owner accepted the verified task artifact.",
        idempotency_key="completion-fixture-adjudication-transition-v1",
    )
    assert accepted["status"] == "accepted"

    return {
        "database": database,
        "workspace": workspace,
        "evidence": evidence,
        "portfolio": portfolio,
        "work_item": accepted,
        "transition_id": transition_id,
        "ledger": OwnerWorkItemCompletionLedger(str(database)),
        "reader": ReadOnlyArtifactEvidenceReader(str(workspace), max_artifact_bytes=65_536),
    }


def _complete(context, *, verifier=None, **overrides):
    values = {
        "adjudication_id": ADJUDICATION_ID,
        "workflow_run_id": 123456,
        "build_evidence_ref": BUILD_REF,
        "build_evidence_sha256": context["evidence"]["build_sha"],
        "test_evidence_ref": TEST_REF,
        "test_evidence_sha256": context["evidence"]["test_sha"],
        "actor": OWNER_ID,
        "reason": "The owner reviewed the exact build, test and source-bound task evidence.",
        "idempotency_key": "owner-completion-idempotency-v1",
        "artifact_reader": context["reader"],
        "github_verifier": verifier or FakeGitHubVerifier(),
    }
    values.update(overrides)
    return context["ledger"].complete(RUN_ID, **values)


def test_owner_completion_requires_acceptance_and_exact_evidence_then_marks_work_item_done(tmp_path):
    context = _setup_completion(tmp_path)

    record, created, status = _complete(context)

    assert created is True
    assert status == "done"
    assert record.work_item_id == context["work_item"]["work_item_id"]
    assert record.adjudication_id == ADJUDICATION_ID
    assert record.transition_id == context["transition_id"]
    assert record.task_artifact_ref == RESULT_REF
    assert record.task_artifact_sha256 == context["evidence"]["result_sha"]
    assert record.workflow_run_id == 123456
    assert record.workflow_job_names == ("test (3.11)", "test (3.12)")
    assert record.passed_tests == 1091
    assert record.failed_tests == 0
    assert record.completion_semantics == "owner_attested_github_actions_metadata_verified"
    assert record.automated_ci_attestation_verified is False
    assert record.artifact_signature_verified is False
    assert context["portfolio"].get_work_item(record.work_item_id)["status"] == "done"
    with sqlite3.connect(context["database"]) as conn:
        run_status = conn.execute("SELECT status FROM agent_runs WHERE run_id=?", (RUN_ID,)).fetchone()[0]
    assert run_status == "awaiting_review"
    assert len(context["ledger"].list_for_run(RUN_ID)) == 1


def test_owner_completion_replay_returns_original_receipt_idempotently(tmp_path):
    context = _setup_completion(tmp_path)
    first, created, _status = _complete(context)
    replay, replay_created, replay_status = _complete(context)

    assert created is True
    assert replay_created is False
    assert replay_status == "done"
    assert replay.completion_id == first.completion_id
    assert len(context["ledger"].list_for_run(RUN_ID)) == 1


def test_owner_completion_rejects_idempotency_key_reuse_with_different_reason(tmp_path):
    context = _setup_completion(tmp_path)
    _complete(context)

    with pytest.raises(OwnerCompletionConflict, match="different completion request"):
        _complete(
            context,
            reason="A different owner reason must not reuse the same completion key.",
        )


def test_owner_completion_rejects_wrong_github_actions_source_profile(tmp_path):
    context = _setup_completion(tmp_path)

    with pytest.raises(OwnerCompletionError, match="does not match the required CI profile"):
        _complete(context, verifier=FakeGitHubVerifier(fail=True))

    assert context["portfolio"].get_work_item(context["work_item"]["work_item_id"])["status"] == "accepted"
    assert context["ledger"].list_for_run(RUN_ID) == []


def test_owner_completion_rejects_evidence_file_mutation_before_commit(tmp_path):
    context = _setup_completion(tmp_path)

    def mutate_test_evidence():
        target = context["workspace"] / TEST_REF
        target.write_text('{"status":"failed"}', encoding="utf-8")

    verifier = FakeGitHubVerifier(callback=mutate_test_evidence)
    with pytest.raises(OwnerCompletionError, match="evidence bytes changed"):
        _complete(context, verifier=verifier)

    assert context["portfolio"].get_work_item(context["work_item"]["work_item_id"])["status"] == "accepted"
    assert context["ledger"].list_for_run(RUN_ID) == []


def test_owner_completion_rejects_task_artifact_changed_after_adjudication(tmp_path):
    context = _setup_completion(tmp_path)
    target = context["workspace"] / RESULT_REF
    target.write_text("Changed after the owner adjudicated this artifact.\n", encoding="utf-8")

    with pytest.raises(OwnerCompletionError, match="changed after owner adjudication"):
        _complete(context)

    assert context["portfolio"].get_work_item(context["work_item"]["work_item_id"])["status"] == "accepted"
    assert context["ledger"].list_for_run(RUN_ID) == []


def test_owner_completion_requires_allowlisted_build_and_test_files(tmp_path):
    context = _setup_completion(tmp_path)
    with pytest.raises(OwnerCompletionError, match="exact task allowlist"):
        _complete(context, build_evidence_ref="../outside.json")

    assert context["portfolio"].get_work_item(context["work_item"]["work_item_id"])["status"] == "accepted"


def test_owner_completion_rejects_source_sha_mismatch_in_build_or_test_report(tmp_path):
    context = _setup_completion(tmp_path)
    target = context["workspace"] / TEST_REF
    bad_doc = {
        "schema": "ai-business-ecosystem.test-evidence.v1",
        "source_sha": "c" * 40,
        "status": "passed",
        "command": "python -m pytest -q",
        "passed_tests": 1091,
        "failed_tests": 0,
        "skipped_tests": 0,
    }
    bad_text = json.dumps(bad_doc, sort_keys=True, separators=(",", ":"))
    target.write_text(bad_text, encoding="utf-8")
    bad_sha = hashlib.sha256(bad_text.encode("utf-8")).hexdigest()

    with pytest.raises(OwnerCompletionError, match="exact source commit"):
        _complete(context, test_evidence_sha256=bad_sha)

    assert context["ledger"].list_for_run(RUN_ID) == []


def test_owner_completion_rejects_zero_or_failed_test_counts(tmp_path):
    context = _setup_completion(tmp_path)
    target = context["workspace"] / TEST_REF
    bad_doc = {
        "schema": "ai-business-ecosystem.test-evidence.v1",
        "source_sha": SOURCE_SHA,
        "status": "passed",
        "command": "python -m pytest -q",
        "passed_tests": 0,
        "failed_tests": 1,
        "skipped_tests": 0,
    }
    bad_text = json.dumps(bad_doc, sort_keys=True, separators=(",", ":"))
    target.write_text(bad_text, encoding="utf-8")
    bad_sha = hashlib.sha256(bad_text.encode("utf-8")).hexdigest()

    with pytest.raises(OwnerCompletionError, match="at least one pass and zero failures"):
        _complete(context, test_evidence_sha256=bad_sha)

    assert context["ledger"].list_for_run(RUN_ID) == []


def test_owner_completion_rejects_missing_or_mismatched_owner_adjudication(tmp_path):
    context = _setup_completion(tmp_path)
    with sqlite3.connect(context["database"]) as conn:
        conn.execute(
            "UPDATE owner_run_adjudications SET verdict='changes_requested' WHERE adjudication_id=?",
            (ADJUDICATION_ID,),
        )

    with pytest.raises(OwnerCompletionError, match="all-criteria owner adjudication"):
        _complete(context)

    assert context["portfolio"].get_work_item(context["work_item"]["work_item_id"])["status"] == "accepted"


def test_owner_completion_database_trigger_blocks_direct_done_without_receipt(tmp_path):
    context = _setup_completion(tmp_path)
    with sqlite3.connect(context["database"]) as conn:
        with pytest.raises(sqlite3.IntegrityError, match="requires an owner completion receipt"):
            conn.execute(
                "UPDATE portfolio_work_items SET status='done' WHERE work_item_id=?",
                (context["work_item"]["work_item_id"],),
            )
    assert context["portfolio"].get_work_item(context["work_item"]["work_item_id"])["status"] == "accepted"


def test_owner_completion_receipt_is_append_only(tmp_path):
    context = _setup_completion(tmp_path)
    record, _created, _status = _complete(context)

    with sqlite3.connect(context["database"]) as conn:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute(
                "UPDATE owner_work_item_completions SET reason='modified' WHERE completion_id=?",
                (record.completion_id,),
            )
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute(
                "DELETE FROM owner_work_item_completions WHERE completion_id=?",
                (record.completion_id,),
            )

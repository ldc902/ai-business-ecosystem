from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import replace

from fastapi.testclient import TestClient

from ai_company import api
from ai_company.artifact_evidence import ReadOnlyArtifactEvidenceReader
from ai_company.owner_completion import OwnerAttestedWorkItemCompletionLedger
from ai_company.github_actions_provenance import GitHubActionsUnavailable

OWNER_KEY = "stage85-owner-control-plane-key-" + "x" * 24
OWNER_ID = "configured-owner-operator"
RUN_ID = "5f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
WORK_ITEM_ID = "4f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
ADJUDICATION_ID = "3f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
TRANSITION_ID = "2f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
SOURCE_SHA = "b" * 40
CONTRACT_SHA = "a" * 64


class FakeGitHubVerifier:
    def __init__(self, error=None):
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


def _setup(monkeypatch, tmp_path):
    database = tmp_path / "owner-completion-api.sqlite3"
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    output_ref = "dist/product-output.txt"
    build_ref = "docs/build-evidence.json"
    test_ref = "docs/test-evidence.json"
    output = f"Built source {SOURCE_SHA}\n".encode("utf-8")
    output_path = workspace / output_ref
    output_path.parent.mkdir(parents=True)
    output_path.write_bytes(output)
    build_doc = {
        "schema": "ai-business-ecosystem.build-evidence.v1",
        "source_sha": SOURCE_SHA,
        "status": "passed",
        "command": "python -m build",
        "output_ref": output_ref,
        "output_sha256": hashlib.sha256(output).hexdigest(),
    }
    test_doc = {
        "schema": "ai-business-ecosystem.test-evidence.v1",
        "source_sha": SOURCE_SHA,
        "status": "passed",
        "command": "python -m pytest -q",
        "passed_tests": 10,
        "failed_tests": 0,
        "skipped_tests": 0,
    }
    build_bytes = json.dumps(build_doc, sort_keys=True, separators=(",", ":")).encode()
    test_bytes = json.dumps(test_doc, sort_keys=True, separators=(",", ":")).encode()
    for ref, content in ((build_ref, build_bytes), (test_ref, test_bytes)):
        path = workspace / ref
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    allowlist = [build_ref, test_ref, output_ref]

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
            (RUN_ID, WORK_ITEM_ID, "feat/completion", SOURCE_SHA, CONTRACT_SHA, "awaiting_review"),
        )
        conn.execute(
            "INSERT INTO portfolio_products VALUES (?, ?)",
            ("completion_test", "https://github.com/example/product"),
        )
        conn.execute(
            "INSERT INTO portfolio_work_items VALUES (?, ?, ?, ?, ?)",
            (WORK_ITEM_ID, "completion_test", "accepted", json.dumps(allowlist), "2026-12-02T00:00:00+00:00"),
        )
        conn.execute(
            "INSERT INTO owner_run_adjudications VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (ADJUDICATION_ID, RUN_ID, CONTRACT_SHA, OWNER_ID, "supports_all_criteria",
             1, "c" * 64, "2026-12-02T00:00:01+00:00"),
        )
        conn.execute(
            "INSERT INTO owner_adjudication_work_item_transitions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (TRANSITION_ID, RUN_ID, WORK_ITEM_ID, ADJUDICATION_ID, CONTRACT_SHA,
             "supports_all_criteria", "owner_review", "accepted", OWNER_ID,
             "Apply the exact owner decision to this work item.",
             "stage84-api-transition-v1", "d" * 64, "2026-12-02T00:00:02+00:00"),
        )

    monkeypatch.setattr(api, "settings", replace(
        api.settings,
        app_env="development",
        owner_admin_api_key=OWNER_KEY,
        owner_approver_id=OWNER_ID,
        demo_mode=True,
        embedded_worker_enabled=False,
    ))
    monkeypatch.setattr(api, "artifact_evidence_reader", ReadOnlyArtifactEvidenceReader(str(workspace)))
    ledger = OwnerAttestedWorkItemCompletionLedger(str(database))
    monkeypatch.setattr(api, "owner_attested_work_item_completion_ledger", ledger)
    verifier = FakeGitHubVerifier()
    monkeypatch.setattr(api, "github_actions_run_verifier", verifier)
    return database, ledger, build_ref, test_ref, hashlib.sha256(build_bytes).hexdigest(), hashlib.sha256(test_bytes).hexdigest()


def _payload(build_ref, test_ref, build_sha, test_sha, **overrides):
    value = {
        "adjudication_id": ADJUDICATION_ID,
        "github_actions_run_id": 46935000002,
        "build_evidence_ref": build_ref,
        "build_evidence_sha256": build_sha,
        "test_evidence_ref": test_ref,
        "test_evidence_sha256": test_sha,
        "reason": "I inspected the exact source-bound reports and accept completion.",
        "idempotency_key": "stage85-owner-completion-api-v1",
    }
    value.update(overrides)
    return value


def test_completion_api_requires_separate_owner_control_plane(monkeypatch, tmp_path):
    database, ledger, build_ref, test_ref, build_sha, test_sha = _setup(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        response = client.post(
            f"/v1/owner/agent-runs/{RUN_ID}/complete-work-item",
            json=_payload(build_ref, test_ref, build_sha, test_sha),
        )
    assert response.status_code == 401
    assert ledger.list_for_run(RUN_ID) == []


def test_completion_api_returns_503_when_github_metadata_is_unavailable(monkeypatch, tmp_path):
    database, ledger, build_ref, test_ref, build_sha, test_sha = _setup(monkeypatch, tmp_path)
    monkeypatch.setattr(api, "github_actions_run_verifier", FakeGitHubVerifier(
        error=GitHubActionsUnavailable("rate limited")
    ))
    headers = {"Authorization": f"Bearer {OWNER_KEY}"}
    with TestClient(api.app) as client:
        response = client.post(
            f"/v1/owner/agent-runs/{RUN_ID}/complete-work-item",
            headers=headers,
            json=_payload(build_ref, test_ref, build_sha, test_sha),
        )
    assert response.status_code == 503
    assert ledger.list_for_run(RUN_ID) == []


def test_owner_can_attest_completion_and_replay_exact_receipt(monkeypatch, tmp_path):
    database, ledger, build_ref, test_ref, build_sha, test_sha = _setup(monkeypatch, tmp_path)
    headers = {"Authorization": f"Bearer {OWNER_KEY}"}
    with TestClient(api.app) as client:
        created = client.post(
            f"/v1/owner/agent-runs/{RUN_ID}/complete-work-item",
            headers=headers,
            json=_payload(build_ref, test_ref, build_sha, test_sha),
        )
        replay = client.post(
            f"/v1/owner/agent-runs/{RUN_ID}/complete-work-item",
            headers=headers,
            json=_payload(build_ref, test_ref, build_sha, test_sha),
        )
        history = client.get(
            f"/v1/owner/agent-runs/{RUN_ID}/completion-receipts",
            headers=headers,
        )

    assert created.status_code == 201, created.text
    assert created.headers["cache-control"] == "no-store, max-age=0"
    assert created.json()["completion_semantics"] == "owner_attested_github_actions_metadata_verified"
    assert created.json()["github_actions_metadata_verified"] is True
    assert created.json()["automated_ci_attestation_verified"] is False
    assert created.json()["artifact_signature_verified"] is False
    assert created.json()["release_enabled"] is False
    assert created.json()["publication_enabled"] is False
    assert created.json()["financial_actions_enabled"] is False
    assert created.json()["agent_run_status"] == "awaiting_review"
    assert created.json()["work_item_status"] == "done"
    assert replay.status_code == 200
    assert replay.json()["created"] is False
    assert replay.json()["completion"]["completion_id"] == created.json()["completion"]["completion_id"]
    assert history.status_code == 200
    assert history.json()["count"] == 1
    with sqlite3.connect(database) as conn:
        assert conn.execute(
            "SELECT status FROM portfolio_work_items WHERE work_item_id=?", (WORK_ITEM_ID,)
        ).fetchone()[0] == "done"
        assert conn.execute(
            "SELECT status FROM agent_runs WHERE run_id=?", (RUN_ID,)
        ).fetchone()[0] == "awaiting_review"

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient

from ai_company import api
from ai_company.artifact_evidence import ReadOnlyArtifactEvidenceReader
from ai_company.owner_completion import OwnerAttestedWorkItemCompletionLedger
from ai_company.portfolio_registry import PortfolioRegistry


OWNER_KEY = "owner-completion-control-plane-key-" + "x" * 24
APP_KEY = "ordinary-application-key"
OWNER_ID = "configured-owner-operator"
RUN_ID = "5f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
ADJUDICATION_ID = "3f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
TRANSITION_ID = "2f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
CONTRACT_SHA = "b" * 64
SOURCE_SHA = "a" * 40
BUILD_REF = "docs/build-evidence.json"
TEST_REF = "docs/test-evidence.json"
OUTPUT_REF = "dist/result.txt"
OUTPUT_BYTES = b"deterministic completion artifact\n"


def _context(monkeypatch, tmp_path, *, configure_reader=True):
    database = tmp_path / "owner-completion-api.sqlite3"
    portfolio = PortfolioRegistry(str(database))
    portfolio.register_product(
        product_id="completion_test",
        name="Completion Test Product",
        description="A local test product for owner-attested completion.",
        repository_url="https://github.com/example/completion-test",
        branch="main",
        lifecycle_status="development",
    )
    work = portfolio.create_work_item(
        product_id="completion_test",
        objective="Exercise exact owner-attested completion using local evidence files.",
        acceptance_criteria=["Inspect source-bound build and test evidence."],
        path_allowlist=[BUILD_REF, TEST_REF, OUTPUT_REF],
        priority=50,
        idempotency_key="stage85-api-work-item-v1",
    )
    for status, reason in [
        ("queued", "Move the bounded work item into the queue."),
        ("planning", "Prepare the source-bound task for review."),
        ("proposal_ready", "Record a complete source-bound proposal."),
        ("owner_review", "Require an explicit human adjudication."),
    ]:
        work = portfolio.transition_work_item(
            work["work_item_id"],
            new_status=status,
            actor="test-operator",
            reason=reason,
        )

    with sqlite3.connect(database) as conn:
        # Seed the already-committed Stage 84 owner outcome for this isolated API test.
        conn.execute(
            "UPDATE portfolio_work_items SET status='accepted' WHERE work_item_id=?",
            (work["work_item_id"],),
        )
        conn.execute(
            """
            INSERT INTO portfolio_events(
                event_id, entity_type, entity_id, event_type, actor, details_json, created_at
            ) VALUES (?, 'work_item', ?, 'owner_adjudication_applied', ?, ?, ?)
            """,
            (
                "7f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82",
                work["work_item_id"],
                OWNER_ID,
                json.dumps({"from":"owner_review","to":"accepted","adjudication_id":ADJUDICATION_ID}),
                "2026-12-02T00:00:00.000002+00:00",
            ),
        )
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
            "INSERT INTO agent_runs VALUES (?, ?, ?, ?, ?, ?)",
            (RUN_ID, work["work_item_id"], "feat/api-source-bound", SOURCE_SHA, CONTRACT_SHA, "awaiting_review"),
        )
        conn.execute(
            "INSERT INTO owner_run_adjudications VALUES (?, ?, ?, ?, ?, ?)",
            (
                ADJUDICATION_ID, RUN_ID, CONTRACT_SHA, OWNER_ID, "supports_all_criteria",
                "2026-12-02T00:00:00.000001+00:00",
            ),
        )
        conn.execute(
            "INSERT INTO owner_adjudication_work_item_transitions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                TRANSITION_ID, RUN_ID, work["work_item_id"], ADJUDICATION_ID,
                CONTRACT_SHA, "supports_all_criteria", "owner_review", "accepted",
                OWNER_ID, "2026-12-02T00:00:00.000002+00:00",
            ),
        )

    workspace = tmp_path / "completion-evidence-workspace"
    (workspace / "docs").mkdir(parents=True)
    (workspace / "dist").mkdir(parents=True)
    (workspace / OUTPUT_REF).write_bytes(OUTPUT_BYTES)
    build = {
        "schema": "ai-business-ecosystem.build-evidence.v1",
        "source_sha": SOURCE_SHA,
        "status": "passed",
        "command": "python -m build",
        "output_ref": OUTPUT_REF,
        "output_sha256": hashlib.sha256(OUTPUT_BYTES).hexdigest(),
    }
    test = {
        "schema": "ai-business-ecosystem.test-evidence.v1",
        "source_sha": SOURCE_SHA,
        "status": "passed",
        "command": "pytest -q",
        "passed_tests": 1090,
        "failed_tests": 0,
        "skipped_tests": 0,
    }
    build_bytes = json.dumps(build, sort_keys=True, separators=(",", ":")).encode("utf-8")
    test_bytes = json.dumps(test, sort_keys=True, separators=(",", ":")).encode("utf-8")
    (workspace / BUILD_REF).write_bytes(build_bytes)
    (workspace / TEST_REF).write_bytes(test_bytes)

    reader = ReadOnlyArtifactEvidenceReader(str(workspace)) if configure_reader else None
    ledger = OwnerAttestedWorkItemCompletionLedger(str(database))
    monkeypatch.setattr(api, "portfolio_registry", portfolio)
    monkeypatch.setattr(api, "owner_attested_work_item_completion_ledger", ledger)
    monkeypatch.setattr(api, "artifact_evidence_reader", reader)
    monkeypatch.setattr(
        api,
        "settings",
        replace(
            api.settings,
            app_env="development",
            app_api_key=APP_KEY,
            owner_admin_api_key=OWNER_KEY,
            owner_approver_id=OWNER_ID,
            agent_artifact_root=str(workspace) if configure_reader else "",
            demo_mode=True,
            embedded_worker_enabled=False,
        ),
    )
    return portfolio, ledger, work["work_item_id"], {
        "adjudication_id": ADJUDICATION_ID,
        "build_evidence_ref": BUILD_REF,
        "build_evidence_sha256": hashlib.sha256(build_bytes).hexdigest(),
        "test_evidence_ref": TEST_REF,
        "test_evidence_sha256": hashlib.sha256(test_bytes).hexdigest(),
        "reason": "The owner inspected the exact source-bound build and test evidence.",
        "idempotency_key": "stage85-api-completion-v1",
    }


def _headers():
    return {"Authorization": f"Bearer {OWNER_KEY}"}


def test_completion_api_requires_separate_owner_control_plane(monkeypatch, tmp_path):
    portfolio, ledger, work_item_id, payload = _context(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        response = client.post(
            f"/v1/owner/agent-runs/{RUN_ID}/complete-work-item",
            json=payload,
        )
    assert response.status_code == 401
    assert portfolio.get_work_item(work_item_id)["status"] == "accepted"
    assert ledger.list_for_run(RUN_ID) == []


def test_owner_can_complete_exact_accepted_work_and_inspect_receipt(monkeypatch, tmp_path):
    portfolio, ledger, work_item_id, payload = _context(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        completed = client.post(
            f"/v1/owner/agent-runs/{RUN_ID}/complete-work-item",
            json=payload,
            headers=_headers(),
        )
        replay = client.post(
            f"/v1/owner/agent-runs/{RUN_ID}/complete-work-item",
            json=payload,
            headers=_headers(),
        )
        history = client.get(
            f"/v1/owner/agent-runs/{RUN_ID}/completion-receipts",
            headers=_headers(),
        )

    assert completed.status_code == 201, completed.text
    assert completed.headers["cache-control"] == "no-store, max-age=0"
    assert completed.json()["created"] is True
    assert completed.json()["work_item_status"] == "done"
    assert completed.json()["agent_run_status"] == "awaiting_review"
    assert completed.json()["agent_run_status_changed"] is False
    assert completed.json()["completion_semantics"] == "owner_attested"
    assert completed.json()["automated_ci_attestation_verified"] is False
    assert completed.json()["artifact_signature_verified"] is False
    assert completed.json()["release_enabled"] is False
    assert completed.json()["publication_enabled"] is False
    assert completed.json()["financial_actions_enabled"] is False
    assert replay.status_code == 200
    assert replay.json()["created"] is False
    assert replay.json()["completion"]["completion_id"] == completed.json()["completion"]["completion_id"]
    assert history.status_code == 200
    assert history.json()["count"] == 1
    assert history.json()["completion_semantics"] == "owner_attested"
    assert portfolio.get_work_item(work_item_id)["status"] == "done"
    assert len(ledger.list_for_run(RUN_ID)) == 1

    with sqlite3.connect(portfolio.database_path) as conn:
        run_status = conn.execute(
            "SELECT status FROM agent_runs WHERE run_id=?",
            (RUN_ID,),
        ).fetchone()[0]
    assert run_status == "awaiting_review"


def test_completion_endpoint_fails_closed_without_configured_read_only_workspace(
    monkeypatch, tmp_path
):
    portfolio, ledger, work_item_id, payload = _context(
        monkeypatch, tmp_path, configure_reader=False
    )
    with TestClient(api.app) as client:
        response = client.post(
            f"/v1/owner/agent-runs/{RUN_ID}/complete-work-item",
            json=payload,
            headers=_headers(),
        )
    assert response.status_code == 503
    assert portfolio.get_work_item(work_item_id)["status"] == "accepted"
    assert ledger.list_for_run(RUN_ID) == []


def test_generic_owner_endpoint_cannot_mark_accepted_work_done(monkeypatch, tmp_path):
    portfolio, _, work_item_id, _ = _context(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        response = client.post(
            f"/v1/owner/portfolio/work-items/{work_item_id}/transition",
            json={
                "new_status": "done",
                "reason": "Try to bypass the owner-attested completion receipt.",
            },
            headers=_headers(),
        )
    assert response.status_code == 409
    assert portfolio.get_work_item(work_item_id)["status"] == "accepted"

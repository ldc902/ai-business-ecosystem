from __future__ import annotations

import sqlite3
from dataclasses import replace

from fastapi.testclient import TestClient

from ai_company import api
from ai_company.owner_adjudication_transition import OwnerAdjudicationTransitionLedger
from ai_company.portfolio_registry import PortfolioRegistry


OWNER_KEY = "owner-transition-control-plane-key-" + "x" * 24
APP_KEY = "ordinary-application-key"
OWNER_ID = "configured-owner-operator"
RUN_ID = "5f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
ADJUDICATION_ID = "3f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
CONTRACT_SHA = "a" * 64


def _context(
    monkeypatch,
    tmp_path,
    *,
    verdict="supports_all_criteria",
    owner_id=OWNER_ID,
    artifact_bytes_verified=1,
    artifact_sha256="c" * 64,
):
    database = tmp_path / "owner-adjudication-transition-api.sqlite3"
    portfolio = PortfolioRegistry(str(database))
    portfolio.register_product(
        product_id="transition_test",
        name="Transition Test Product",
        description="An isolated product record for owner adjudication transition tests.",
        repository_url="https://github.com/example/transition-test",
        branch="main",
        lifecycle_status="development",
    )
    work_item = portfolio.create_work_item(
        product_id="transition_test",
        objective="Exercise the source-bound owner adjudication transition API.",
        acceptance_criteria=["Apply the exact owner adjudication to the linked work item."],
        path_allowlist=["src", "tests"],
        priority=50,
        idempotency_key="stage84-api-work-item-v1",
    )
    for status, reason in [
        ("queued", "Move the bounded test task into the queue."),
        ("planning", "Prepare the test task for review."),
        ("proposal_ready", "Record the source-bound review proposal."),
        ("owner_review", "Require an explicit owner adjudication."),
    ]:
        work_item = portfolio.transition_work_item(
            work_item["work_item_id"],
            new_status=status,
            actor="test-operator",
            reason=reason,
        )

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
            "INSERT INTO agent_runs VALUES (?, ?, ?, ?)",
            (RUN_ID, work_item["work_item_id"], CONTRACT_SHA, "awaiting_review"),
        )
        conn.execute(
            "INSERT INTO owner_run_adjudications VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                ADJUDICATION_ID,
                RUN_ID,
                CONTRACT_SHA,
                owner_id,
                verdict,
                artifact_bytes_verified,
                artifact_sha256,
                "2026-12-02T00:00:00.000001+00:00",
            ),
        )

    transitions = OwnerAdjudicationTransitionLedger(str(database))
    monkeypatch.setattr(api, "portfolio_registry", portfolio)
    monkeypatch.setattr(api, "owner_adjudication_transition_ledger", transitions)
    monkeypatch.setattr(
        api,
        "settings",
        replace(
            api.settings,
            app_env="development",
            app_api_key=APP_KEY,
            owner_admin_api_key=OWNER_KEY,
            owner_approver_id=OWNER_ID,
            demo_mode=True,
            embedded_worker_enabled=False,
        ),
    )
    return portfolio, transitions, work_item["work_item_id"]


def _headers():
    return {"Authorization": f"Bearer {OWNER_KEY}"}


def _payload(**overrides):
    value = {
        "adjudication_id": ADJUDICATION_ID,
        "reason": "Apply the exact latest owner adjudication to this work item.",
        "idempotency_key": "stage84-owner-transition-api-v1",
    }
    value.update(overrides)
    return value


def test_apply_adjudication_requires_separate_owner_control_plane(monkeypatch, tmp_path):
    portfolio, transitions, work_item_id = _context(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        response = client.post(
            f"/v1/owner/agent-runs/{RUN_ID}/apply-adjudication",
            json=_payload(),
        )
    assert response.status_code == 401
    assert portfolio.get_work_item(work_item_id)["status"] == "owner_review"
    assert transitions.list_for_run(RUN_ID) == []


def test_owner_can_apply_exact_adjudication_and_replay_without_completing_run(
    monkeypatch, tmp_path
):
    portfolio, transitions, work_item_id = _context(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        created = client.post(
            f"/v1/owner/agent-runs/{RUN_ID}/apply-adjudication",
            json=_payload(),
            headers=_headers(),
        )
        replay = client.post(
            f"/v1/owner/agent-runs/{RUN_ID}/apply-adjudication",
            json=_payload(),
            headers=_headers(),
        )
        history = client.get(
            f"/v1/owner/agent-runs/{RUN_ID}/adjudication-transitions",
            headers=_headers(),
        )

    assert created.status_code == 201, created.text
    assert created.headers["cache-control"] == "no-store, max-age=0"
    assert created.json()["created"] is True
    assert created.json()["transition"]["adjudication_id"] == ADJUDICATION_ID
    assert created.json()["transition"]["to_status"] == "accepted"
    assert created.json()["work_item_status"] == "accepted"
    assert created.json()["agent_run_status"] == "awaiting_review"
    assert created.json()["agent_run_status_changed"] is False
    assert created.json()["completion_enabled"] is False
    assert created.json()["release_enabled"] is False
    assert created.json()["publication_enabled"] is False
    assert created.json()["financial_actions_enabled"] is False
    assert replay.status_code == 200
    assert replay.json()["created"] is False
    assert replay.json()["transition"]["transition_id"] == created.json()["transition"]["transition_id"]
    assert history.status_code == 200
    assert history.json()["count"] == 1
    assert portfolio.get_work_item(work_item_id)["status"] == "accepted"
    events = portfolio.list_events(entity_type="work_item", entity_id=work_item_id)
    assert events[0]["event_type"] == "owner_adjudication_applied"
    assert len(transitions.list_for_run(RUN_ID)) == 1

    with sqlite3.connect(portfolio.database_path) as conn:
        run_status = conn.execute(
            "SELECT status FROM agent_runs WHERE run_id=?",
            (RUN_ID,),
        ).fetchone()[0]
    assert run_status == "awaiting_review"


def test_owner_cannot_bypass_adjudication_or_completion_gates(monkeypatch, tmp_path):
    portfolio, _, work_item_id = _context(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        direct_acceptance = client.post(
            f"/v1/owner/portfolio/work-items/{work_item_id}/transition",
            json={
                "new_status": "accepted",
                "reason": "Try to bypass the exact source-bound adjudication.",
            },
            headers=_headers(),
        )
        direct_completion = client.post(
            f"/v1/owner/portfolio/work-items/{work_item_id}/transition",
            json={
                "new_status": "done",
                "reason": "Try to mark the task complete without attestation.",
            },
            headers=_headers(),
        )
    assert direct_acceptance.status_code == 409
    assert direct_completion.status_code == 409
    assert portfolio.get_work_item(work_item_id)["status"] == "owner_review"


def test_owner_acceptance_api_requires_byte_verified_artifact_digest(monkeypatch, tmp_path):
    portfolio, transitions, work_item_id = _context(
        monkeypatch,
        tmp_path,
        artifact_bytes_verified=0,
        artifact_sha256=None,
    )
    with TestClient(api.app) as client:
        response = client.post(
            f"/v1/owner/agent-runs/{RUN_ID}/apply-adjudication",
            json=_payload(),
            headers=_headers(),
        )

    assert response.status_code == 422
    assert portfolio.get_work_item(work_item_id)["status"] == "owner_review"
    assert transitions.list_for_run(RUN_ID) == []


def test_owner_transition_api_rejects_idempotency_conflict(monkeypatch, tmp_path):
    _context(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        created = client.post(
            f"/v1/owner/agent-runs/{RUN_ID}/apply-adjudication",
            json=_payload(),
            headers=_headers(),
        )
        conflict = client.post(
            f"/v1/owner/agent-runs/{RUN_ID}/apply-adjudication",
            json=_payload(reason="Change the reason while reusing the idempotency key."),
            headers=_headers(),
        )
    assert created.status_code == 201
    assert conflict.status_code == 409

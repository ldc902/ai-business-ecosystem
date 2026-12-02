from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import replace
from types import SimpleNamespace

from fastapi.testclient import TestClient

from ai_company import api
from ai_company.owner_adjudication import OwnerAdjudicationLedger


OWNER_KEY = "owner-adjudication-control-plane-key-" + "x" * 24
APP_KEY = "ordinary-application-key"
OWNER_ID = "configured-owner-operator"
RUN_ID = "5f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
TASK_MESSAGE_ID = "8f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
REVIEW_MESSAGE_ID = "9f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
CORRELATION_ID = "7f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
CONTRACT_SHA = "a" * 64
CONTENT = (
    "# Result\n\n"
    "The implementation reads the pinned source commit.\n"
    "The artifact is written to a fixed run directory.\n"
)


class FakeRuns:
    def __init__(self):
        self.run = {
            "run_id": RUN_ID,
            "status": "awaiting_review",
            "agent_id": "implementer",
            "correlation_id": CORRELATION_ID,
            "task_contract_sha256": CONTRACT_SHA,
            "task_contract": {
                "acceptance_criteria": [
                    "Read the pinned source commit.",
                    "Use a fixed artifact directory.",
                ],
            },
        }
        self.messages = [
            {
                "message_id": TASK_MESSAGE_ID,
                "message_type": "task_result",
                "sender_agent_id": "implementer",
                "recipient_agent_id": "reviewer",
                "correlation_id": CORRELATION_ID,
                "status": "acknowledged",
                "payload": {
                    "summary": CONTENT,
                    "artifact_refs": [f"local-artifact:{RUN_ID}:" + "c" * 64],
                },
            },
            {
                "message_id": REVIEW_MESSAGE_ID,
                "message_type": "review_result",
                "sender_agent_id": "reviewer",
                "recipient_agent_id": "implementer",
                "correlation_id": CORRELATION_ID,
                "status": "recorded",
                "payload": {"verdict": "blocked", "findings": ["blocked finding"]},
            },
        ]

    def get_run(self, run_id):
        return dict(self.run) if run_id == RUN_ID else None

    def list_messages(self, run_id, *, limit=100):
        return list(self.messages[:limit])


class FakeArtifactVerifier:
    def verify(self, *, run, message):
        return SimpleNamespace(
            run_id=RUN_ID,
            relative_path=f".agent-artifacts/{RUN_ID}/result.md",
            sha256=hashlib.sha256(CONTENT.encode("utf-8")).hexdigest(),
            size_bytes=len(CONTENT.encode("utf-8")),
            content=CONTENT,
        )


def _context(monkeypatch, tmp_path):
    database = tmp_path / "owner-adjudication-api.sqlite3"
    runs = FakeRuns()
    with sqlite3.connect(database) as conn:
        conn.execute(
            """
            CREATE TABLE agent_runs (
                run_id TEXT PRIMARY KEY,
                status TEXT NOT NULL,
                task_contract_sha256 TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE agent_messages (
                message_id TEXT PRIMARY KEY,
                message_type TEXT NOT NULL,
                sender_agent_id TEXT NOT NULL,
                recipient_agent_id TEXT NOT NULL,
                correlation_id TEXT NOT NULL,
                status TEXT NOT NULL,
                payload_json TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE agent_run_messages (
                run_id TEXT NOT NULL,
                message_id TEXT NOT NULL,
                linked_by TEXT NOT NULL,
                linked_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            "INSERT INTO agent_runs(run_id, status, task_contract_sha256) VALUES (?, ?, ?)",
            (RUN_ID, "awaiting_review", CONTRACT_SHA),
        )
        for message in runs.messages:
            conn.execute(
                """
                INSERT INTO agent_messages (
                    message_id, message_type, sender_agent_id, recipient_agent_id,
                    correlation_id, status, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    message["message_id"],
                    message["message_type"],
                    message["sender_agent_id"],
                    message["recipient_agent_id"],
                    message["correlation_id"],
                    message["status"],
                    json.dumps(message["payload"], ensure_ascii=False),
                ),
            )
            conn.execute(
                """
                INSERT INTO agent_run_messages (run_id, message_id, linked_by, linked_at)
                VALUES (?, ?, ?, ?)
                """,
                (RUN_ID, message["message_id"], "test-owner", "2026-12-02T00:00:00+00:00"),
            )
    ledger = OwnerAdjudicationLedger(
        str(database),
        runs=runs,
        artifact_verifier=FakeArtifactVerifier(),
    )
    monkeypatch.setattr(api, "owner_adjudication_ledger", ledger)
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
    return runs, ledger


def _headers():
    return {"Authorization": f"Bearer {OWNER_KEY}"}


def _payload(**overrides):
    value = {
        "task_contract_sha256": CONTRACT_SHA,
        "review_message_id": REVIEW_MESSAGE_ID,
        "verdict": "supports_all_criteria",
        "criterion_decisions": [
            {
                "criterion_index": 1,
                "assessment": "supports",
                "evidence_quotes": ["The implementation reads the pinned source commit."],
                "rationale": "The literal artifact excerpt supports this requirement.",
            },
            {
                "criterion_index": 2,
                "assessment": "supports",
                "evidence_quotes": ["The artifact is written to a fixed run directory."],
                "rationale": "The literal artifact excerpt supports this requirement.",
            },
        ],
        "rationale": "The owner reviewed the exact artifact and each quoted excerpt.",
        "idempotency_key": "owner-adjudication-api-v1",
    }
    value.update(overrides)
    return value


def test_owner_adjudication_routes_require_separate_owner_control_plane(monkeypatch, tmp_path):
    runs, ledger = _context(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        missing = client.post(
            f"/v1/owner/agent-runs/{RUN_ID}/adjudications",
            json=_payload(),
        )
        ordinary = client.post(
            f"/v1/owner/agent-runs/{RUN_ID}/adjudications",
            json=_payload(),
            headers={"Authorization": f"Bearer {APP_KEY}"},
        )
        missing_list = client.get(
            f"/v1/owner/agent-runs/{RUN_ID}/adjudications",
        )

    assert missing.status_code == 401
    assert ordinary.status_code == 401
    assert missing_list.status_code == 401
    assert ledger.list_adjudications(RUN_ID) == []
    assert runs.run["status"] == "awaiting_review"


def test_owner_can_record_and_inspect_adjudication_without_transitioning_run(
    monkeypatch, tmp_path
):
    runs, ledger = _context(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        created = client.post(
            f"/v1/owner/agent-runs/{RUN_ID}/adjudications",
            json=_payload(),
            headers=_headers(),
        )
        replay = client.post(
            f"/v1/owner/agent-runs/{RUN_ID}/adjudications",
            json=_payload(),
            headers=_headers(),
        )
        listed = client.get(
            f"/v1/owner/agent-runs/{RUN_ID}/adjudications",
            headers=_headers(),
        )

    assert created.status_code == 201
    assert created.headers["cache-control"] == "no-store"
    assert created.json()["created"] is True
    assert created.json()["owner_id"] == OWNER_ID
    assert created.json()["artifact_bytes_verified"] is True
    assert created.json()["run_status_changed"] is False
    assert created.json()["work_item_status_changed"] is False
    assert created.json()["completion_enabled"] is False
    assert replay.status_code == 200
    assert replay.json()["created"] is False
    assert replay.json()["adjudication_id"] == created.json()["adjudication_id"]
    assert listed.status_code == 200
    assert listed.json()["count"] == 1
    assert listed.json()["adjudications"][0]["verdict"] == "supports_all_criteria"
    assert runs.run["status"] == "awaiting_review"
    assert len(ledger.list_adjudications(RUN_ID)) == 1


def test_owner_adjudication_api_rejects_evidence_quotes_not_in_artifact(monkeypatch, tmp_path):
    _context(monkeypatch, tmp_path)
    payload = _payload()
    payload["criterion_decisions"][0]["evidence_quotes"] = ["This quote does not exist in the artifact."]
    with TestClient(api.app) as client:
        response = client.post(
            f"/v1/owner/agent-runs/{RUN_ID}/adjudications",
            json=payload,
            headers=_headers(),
        )

    assert response.status_code == 422
    assert "adjudication failed" in response.json()["detail"].lower()

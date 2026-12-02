from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

from fastapi.testclient import TestClient

from ai_company import api
from ai_company.owner_completion import OwnerWorkItemCompletion


OWNER_KEY = "owner-completion-control-plane-secret-" + "x" * 32
APP_KEY = "ordinary-application-secret"
OWNER_ID = "test-owner-operator"
RUN_ID = "5f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
ADJUDICATION_ID = "4f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"


def _record():
    return OwnerWorkItemCompletion(
        completion_id="6f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82",
        run_id=RUN_ID,
        work_item_id="7f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82",
        adjudication_id=ADJUDICATION_ID,
        transition_id="8f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82",
        source_branch="feat/completion-api-test",
        source_sha="a" * 40,
        task_contract_sha256="b" * 64,
        task_artifact_ref=f".agent-artifacts/{RUN_ID}/result.md",
        task_artifact_sha256="c" * 64,
        repository_full_name="test-owner/test-project",
        workflow_run_id=123456,
        workflow_run_url="https://github.com/test-owner/test-project/actions/runs/123456",
        workflow_id=987,
        workflow_name="CI",
        workflow_path=".github/workflows/ci.yml",
        workflow_event="push",
        workflow_run_attempt=1,
        workflow_run_created_at="2026-12-03T00:10:00Z",
        workflow_run_updated_at="2026-12-03T00:11:00Z",
        workflow_job_names=("test (3.11)", "test (3.12)"),
        workflow_jobs_sha256="d" * 64,
        workflow_verification_sha256="e" * 64,
        workflow_verified_at="2026-12-03T00:12:00+00:00",
        build_evidence_ref=f".agent-artifacts/{RUN_ID}/build-evidence.json",
        build_evidence_sha256="f" * 64,
        build_command="python -m build",
        build_output_ref=f".agent-artifacts/{RUN_ID}/build-output.txt",
        build_output_sha256="1" * 64,
        test_evidence_ref=f".agent-artifacts/{RUN_ID}/test-evidence.json",
        test_evidence_sha256="2" * 64,
        test_command="python -m pytest -q",
        passed_tests=1091,
        failed_tests=0,
        skipped_tests=0,
        completion_semantics="owner_attested_github_actions_metadata_verified",
        automated_ci_attestation_verified=False,
        artifact_signature_verified=False,
        actor=OWNER_ID,
        reason="The owner reviewed the source-bound build and test evidence.",
        idempotency_key="owner-completion-api-idempotency-v1",
        created_at="2026-12-03T00:13:00+00:00",
    )


class FakeCompletionLedger:
    def __init__(self):
        self.record = _record()
        self.calls = []

    def complete(self, run_id, **kwargs):
        self.calls.append((run_id, kwargs))
        assert run_id == RUN_ID
        assert kwargs["actor"] == OWNER_ID
        assert kwargs["artifact_reader"] is api.completion_artifact_reader
        assert kwargs["github_verifier"] is api.github_actions_run_verifier
        return self.record, True, "done"

    def list_for_run(self, run_id, *, limit=20):
        assert run_id == RUN_ID
        return [self.record][:limit]


def _headers():
    return {"Authorization": f"Bearer {OWNER_KEY}"}


def _payload(**overrides):
    value = {
        "adjudication_id": ADJUDICATION_ID,
        "workflow_run_id": 123456,
        "build_evidence_ref": f".agent-artifacts/{RUN_ID}/build-evidence.json",
        "build_evidence_sha256": "f" * 64,
        "test_evidence_ref": f".agent-artifacts/{RUN_ID}/test-evidence.json",
        "test_evidence_sha256": "2" * 64,
        "reason": "The owner reviewed the exact build and test evidence for this source.",
        "idempotency_key": "owner-completion-api-idempotency-v1",
    }
    value.update(overrides)
    return value


def _setup(monkeypatch):
    ledger = FakeCompletionLedger()
    monkeypatch.setattr(api, "owner_completion_ledger", ledger)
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
    return ledger


def test_owner_completion_route_requires_owner_control_plane_authentication(monkeypatch):
    _setup(monkeypatch)
    with TestClient(api.app) as client:
        missing = client.post(
            f"/v1/owner/agent-runs/{RUN_ID}/complete-work-item",
            json=_payload(),
        )
        ordinary = client.post(
            f"/v1/owner/agent-runs/{RUN_ID}/complete-work-item",
            json=_payload(),
            headers={"Authorization": f"Bearer {APP_KEY}"},
        )

    assert missing.status_code == 401
    assert ordinary.status_code == 401


def test_owner_completion_route_records_owner_attested_metadata_verified_receipt(monkeypatch):
    ledger = _setup(monkeypatch)
    with TestClient(api.app) as client:
        response = client.post(
            f"/v1/owner/agent-runs/{RUN_ID}/complete-work-item",
            json=_payload(),
            headers=_headers(),
        )
        listed = client.get(
            f"/v1/owner/agent-runs/{RUN_ID}/completion-receipts",
            headers=_headers(),
        )

    assert response.status_code == 201
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["created"] is True
    assert body["work_item_status"] == "done"
    assert body["agent_run_status_changed"] is False
    assert body["completion_semantics"] == "owner_attested_github_actions_metadata_verified"
    assert body["automated_ci_attestation_verified"] is False
    assert body["artifact_signature_verified"] is False
    assert body["deployment_enabled"] is False
    assert body["publication_enabled"] is False
    assert ledger.calls[0][1]["workflow_run_id"] == 123456
    assert listed.status_code == 200
    assert listed.json()["count"] == 1
    assert listed.json()["completions"][0]["completion_id"] == body["completion_id"]


def test_owner_completion_route_rejects_invalid_workflow_run_or_hash_before_ledger(monkeypatch):
    ledger = _setup(monkeypatch)
    with TestClient(api.app) as client:
        bad_run = client.post(
            f"/v1/owner/agent-runs/{RUN_ID}/complete-work-item",
            json=_payload(workflow_run_id=0),
            headers=_headers(),
        )
        bad_hash = client.post(
            f"/v1/owner/agent-runs/{RUN_ID}/complete-work-item",
            json=_payload(build_evidence_sha256="not-a-digest"),
            headers=_headers(),
        )

    assert bad_run.status_code == 422
    assert bad_hash.status_code == 422
    assert ledger.calls == []


def test_owner_completion_receipt_query_requires_owner_authentication(monkeypatch):
    _setup(monkeypatch)
    with TestClient(api.app) as client:
        response = client.get(f"/v1/owner/agent-runs/{RUN_ID}/completion-receipts")

    assert response.status_code == 401

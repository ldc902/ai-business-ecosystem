import hashlib
from dataclasses import replace

from fastapi.testclient import TestClient

from ai_company import api
from ai_company.proposal_sandbox import ValidatorRunResult, ValidatorStepResult
from ai_company.proposal_validation import ProposalValidationResult
from ai_company.proposal_validation_ledger import ProposalValidationLedger

OWNER_KEY = "proposal-validation-owner-key-" + "x" * 40
APP_KEY = "ordinary-application-key"
SOURCE_SHA = "a" * 40
MANIFEST_SHA = "b" * 64
ARTIFACT_SHA = "c" * 64
IMAGE_REF = "registry.example/validator@sha256:" + "d" * 64


def configure_owner(monkeypatch):
    monkeypatch.setattr(
        api,
        "settings",
        replace(
            api.settings,
            app_env="development",
            app_api_key=APP_KEY,
            owner_admin_api_key=OWNER_KEY,
            owner_approver_id="configured-owner",
            demo_mode=True,
            embedded_worker_enabled=False,
        ),
    )


def owner_headers():
    return {"Authorization": f"Bearer {OWNER_KEY}"}


def validation_result():
    step = ValidatorStepResult(
        command_id="compile",
        started_at="2026-12-01T00:00:00+00:00",
        finished_at="2026-12-01T00:00:01+00:00",
        exit_code=0,
        timed_out=False,
        output="compile ok",
        output_truncated=False,
        cleanup_verified=True,
        failure_code=None,
    )
    validator = ValidatorRunResult(
        success=True,
        failure_code=None,
        image_ref=IMAGE_REF,
        validator_version="python-fixed-v1",
        source_sha=SOURCE_SHA,
        manifest_sha256=MANIFEST_SHA,
        steps=(step,),
    )
    return ProposalValidationResult(
        run_id="123e4567-e89b-42d3-a456-426614174000",
        proposal_id="proposal-123",
        artifact_sha256=ARTIFACT_SHA,
        source_sha=SOURCE_SHA,
        manifest_sha256=MANIFEST_SHA,
        snapshot_file_count=3,
        snapshot_total_bytes=1234,
        validator=validator,
    )


def test_validation_route_requires_owner_admin_key(monkeypatch):
    configure_owner(monkeypatch)
    monkeypatch.setattr(
        api,
        "_build_proposal_validation_service",
        lambda: (_ for _ in ()).throw(AssertionError("auth must run before service creation")),
    )

    with TestClient(api.app) as client:
        missing = client.post("/v1/owner/proposals/proposal-123/validate")
        ordinary = client.post(
            "/v1/owner/proposals/proposal-123/validate",
            headers={"Authorization": f"Bearer {APP_KEY}"},
        )
    assert missing.status_code == ordinary.status_code == 401


def test_validation_route_fails_closed_when_host_is_not_configured(monkeypatch):
    configure_owner(monkeypatch)
    monkeypatch.setattr(
        api,
        "settings",
        replace(
            api.settings,
            proposal_repository_checkouts={},
            proposal_snapshot_workspace_root="",
            proposal_sandbox_runtime_executable="",
            proposal_sandbox_image_ref="",
            proposal_sandbox_enabled=False,
            proposal_sandbox_security_attested=False,
        ),
    )

    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/proposals/proposal-123/validate",
            headers=owner_headers(),
        )
    assert response.status_code == 503
    assert response.json() == {"detail": "Proposal validation is not configured on this host."}


def test_validation_route_returns_bounded_provenance_and_step_output(monkeypatch):
    configure_owner(monkeypatch)

    class StubService:
        def validate(self, proposal_id):
            assert proposal_id == "proposal-123"
            return validation_result()

    monkeypatch.setattr(api, "_build_proposal_validation_service", lambda: StubService())
    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/proposals/proposal-123/validate",
            headers=owner_headers(),
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["run_id"] == "123e4567-e89b-42d3-a456-426614174000"
    assert payload["artifact_sha256"] == ARTIFACT_SHA
    assert payload["source_sha"] == SOURCE_SHA
    assert payload["manifest_sha256"] == MANIFEST_SHA
    assert payload["snapshot"] == {"file_count": 3, "total_bytes": 1234}
    assert payload["validator"]["success"] is True
    step_payload = payload["validator"]["steps"][0]
    assert step_payload["command_id"] == "compile"
    assert step_payload["output_sha256"] == hashlib.sha256(b"compile ok").hexdigest()
    assert step_payload["cleanup_verified"] is True
    assert "workspace" not in payload



def test_validation_history_routes_are_owner_only_and_read_persisted_events(tmp_path, monkeypatch):
    configure_owner(monkeypatch)
    proposal_id = "123e4567-e89b-42d3-a456-426614174000"
    ledger = ProposalValidationLedger(str(tmp_path / "validation-history.sqlite3"))
    run_id = ledger.start_attempt(
        proposal_id=proposal_id,
        artifact_sha256=ARTIFACT_SHA,
        source_sha=SOURCE_SHA,
        manifest_sha256=MANIFEST_SHA,
        image_ref=IMAGE_REF,
        validator_version="python-fixed-v1",
        validator_profile_sha256="e" * 64,
    )
    ledger.finish(run_id, "blocked", "sandbox_execution_disabled")

    class StubArtifactStore:
        def get_metadata(self, requested_id):
            assert requested_id == proposal_id
            return {"proposal_id": proposal_id}

    monkeypatch.setattr(api, "proposal_validation_ledger", ledger)
    monkeypatch.setattr(api, "proposal_artifact_store", StubArtifactStore())
    with TestClient(api.app) as client:
        missing = client.get(f"/v1/owner/proposals/{proposal_id}/validation-runs")
        history = client.get(
            f"/v1/owner/proposals/{proposal_id}/validation-runs",
            headers=owner_headers(),
        )
        detail = client.get(
            f"/v1/owner/validation-runs/{run_id}",
            headers=owner_headers(),
        )

    assert missing.status_code == 401
    assert history.status_code == 200
    assert history.json()["count"] == 1
    assert history.json()["runs"][0]["run_id"] == run_id
    assert history.json()["runs"][0]["status"] == "blocked"
    assert detail.status_code == 200
    assert detail.json()["events"][-1]["event_type"] == "attempt_finished"

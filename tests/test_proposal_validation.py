from pathlib import Path

import os

import pytest

from _windows_acl import restrict_windows_directory_to_test_principals

from ai_company.portfolio_registry import PortfolioRegistry
from ai_company.proposal_artifacts import ProposalArtifactStore
from ai_company.proposal_sandbox import (
    ProposalSandboxRunner,
    SandboxConfig,
    ValidatorRunResult,
    ValidatorStepResult,
    VALIDATOR_PROFILE,
)
from ai_company.proposal_snapshot import (
    MaterializedProposalSnapshot,
    ProposalSnapshotMaterializer,
)
from ai_company.proposal_validation_ledger import ProposalValidationLedger
from ai_company.proposal_validation import (
    ProposalValidationBlocked,
    ProposalValidationCleanupError,
    ProposalValidationError,
    ProposalValidationService,
)

REPOSITORY_URL = "https://github.com/example/validation-product"
SOURCE_SHA = "a" * 40
MANIFEST_SHA = "b" * 64
ARTIFACT_SHA = "c" * 64
IMAGE_REF = "registry.example/validator@sha256:" + "d" * 64


def build_components(tmp_path: Path, monkeypatch, *, enabled: bool = True, attested: bool = True):
    database = str(tmp_path / "validation.sqlite3")
    checkout = tmp_path / "source-checkout"
    checkout.mkdir()
    workspace_root = tmp_path / "private-snapshots"
    workspace_root.mkdir(mode=0o700)
    if os.name != "nt":
        workspace_root.chmod(0o700)
    restrict_windows_directory_to_test_principals(workspace_root)
    materializer = ProposalSnapshotMaterializer(
        ProposalArtifactStore(database),
        PortfolioRegistry(database),
        {REPOSITORY_URL: checkout},
        workspace_root,
    )
    monkeypatch.setattr(
        materializer,
        "validation_identity",
        lambda proposal_id: {
            "proposal_id": proposal_id,
            "artifact_sha256": ARTIFACT_SHA,
            "source_sha": SOURCE_SHA,
            "manifest_sha256": MANIFEST_SHA,
        },
    )
    ledger = ProposalValidationLedger(database)
    runner = ProposalSandboxRunner(
        SandboxConfig(
            runtime_executable=str(tmp_path / "oci-runtime"),
            image_ref=IMAGE_REF,
            enabled=enabled,
            security_attested=attested,
        )
    )
    snapshot = MaterializedProposalSnapshot(
        workspace=workspace_root / "proposal-snapshot-fixture",
        source_sha=SOURCE_SHA,
        manifest_sha256=MANIFEST_SHA,
        artifact_sha256=ARTIFACT_SHA,
        file_count=3,
        total_bytes=1234,
    )
    step = ValidatorStepResult(
        command_id="compile",
        started_at="2026-12-01T00:00:00+00:00",
        finished_at="2026-12-01T00:00:01+00:00",
        exit_code=0,
        timed_out=False,
        output="",
        output_truncated=False,
        cleanup_verified=True,
        failure_code=None,
    )
    profile_steps = tuple(
        ValidatorStepResult(
            command_id=command.command_id,
            started_at=step.started_at,
            finished_at=step.finished_at,
            exit_code=0,
            timed_out=False,
            output="",
            output_truncated=False,
            cleanup_verified=True,
            failure_code=None,
        )
        for command in VALIDATOR_PROFILE
    )
    result = ValidatorRunResult(
        success=True,
        failure_code=None,
        image_ref=IMAGE_REF,
        validator_version="python-fixed-v1",
        source_sha=SOURCE_SHA,
        manifest_sha256=MANIFEST_SHA,
        steps=profile_steps,
    )
    return materializer, runner, ledger, snapshot, result


def test_validation_blocks_before_snapshot_when_execution_is_disabled(tmp_path, monkeypatch):
    materializer, runner, ledger, _snapshot, _result = build_components(
        tmp_path, monkeypatch, enabled=False, attested=False
    )
    called = False

    def unexpected_materialize(_proposal_id):
        nonlocal called
        called = True
        raise AssertionError("snapshot must not be materialized while disabled")

    monkeypatch.setattr(materializer, "materialize", unexpected_materialize)
    service = ProposalValidationService(materializer, runner, ledger)
    with pytest.raises(ProposalValidationBlocked, match="sandbox_execution_disabled"):
        service.validate("123e4567-e89b-42d3-a456-426614174000")
    assert called is False


def test_validation_requires_security_attestation_before_snapshot(tmp_path, monkeypatch):
    materializer, runner, ledger, _snapshot, _result = build_components(
        tmp_path, monkeypatch, enabled=True, attested=False
    )
    monkeypatch.setattr(
        materializer,
        "materialize",
        lambda _proposal_id: pytest.fail("unattested sandbox must not materialize a snapshot"),
    )
    service = ProposalValidationService(materializer, runner, ledger)
    with pytest.raises(ProposalValidationBlocked, match="sandbox_security_not_attested"):
        service.validate("123e4567-e89b-42d3-a456-426614174000")


def test_validation_runs_fixed_runner_and_cleans_snapshot(tmp_path, monkeypatch):
    materializer, runner, ledger, snapshot, result = build_components(tmp_path, monkeypatch)
    cleaned = []
    calls = []

    monkeypatch.setattr(
        materializer,
        "materialize",
        lambda proposal_id: (calls.append(proposal_id), snapshot)[1],
    )

    def run_profile(workspace, *, source_sha, manifest_sha256):
        assert workspace == snapshot.workspace
        assert source_sha == SOURCE_SHA
        assert manifest_sha256 == MANIFEST_SHA
        return result

    monkeypatch.setattr(runner, "run_profile", run_profile)
    monkeypatch.setattr(materializer, "cleanup", lambda value: cleaned.append(value))
    outcome = ProposalValidationService(materializer, runner, ledger).validate(
        "123e4567-e89b-42d3-a456-426614174000"
    )

    assert calls == ["123e4567-e89b-42d3-a456-426614174000"]
    assert cleaned == [snapshot]
    assert outcome.run_id
    assert outcome.proposal_id == "123e4567-e89b-42d3-a456-426614174000"
    journal = ledger.get_run(outcome.run_id)
    assert journal["status"] == "succeeded"
    assert [event["event_type"] for event in journal["events"]] == [
        "attempt_started", "snapshot_materialized", "validator_completed",
        "snapshot_cleanup_verified", "attempt_finished",
    ]
    assert journal["image_digest"] == "d" * 64
    assert journal["artifact_sha256"] == ARTIFACT_SHA
    assert journal["validator_profile_sha256"]
    assert [step["command_id"] for step in journal["events"][2]["payload"]["steps"]] == [
        command.command_id for command in VALIDATOR_PROFILE
    ]
    assert outcome.artifact_sha256 == ARTIFACT_SHA
    assert outcome.source_sha == SOURCE_SHA
    assert outcome.manifest_sha256 == MANIFEST_SHA
    assert outcome.snapshot_file_count == 3
    assert outcome.snapshot_total_bytes == 1234
    assert outcome.validator is result


def test_validation_cleans_snapshot_when_runner_raises(tmp_path, monkeypatch):
    materializer, runner, ledger, snapshot, _result = build_components(tmp_path, monkeypatch)
    cleaned = []
    monkeypatch.setattr(materializer, "materialize", lambda _proposal_id: snapshot)
    monkeypatch.setattr(materializer, "cleanup", lambda value: cleaned.append(value))

    def fail_run(*_args, **_kwargs):
        raise RuntimeError("synthetic runner failure")

    monkeypatch.setattr(runner, "run_profile", fail_run)
    with pytest.raises(RuntimeError, match="synthetic runner failure"):
        ProposalValidationService(materializer, runner, ledger).validate(
            "123e4567-e89b-42d3-a456-426614174000"
        )
    assert cleaned == [snapshot]
    journal = ledger.list_recent()[0]
    assert journal["status"] == "failed"
    assert journal["failure_code"] == "validator_execution_error"
    assert [event["event_type"] for event in journal["events"]] == [
        "attempt_started",
        "snapshot_materialized",
        "snapshot_cleanup_verified",
        "validation_failed",
        "attempt_finished",
    ]
    failure_event = journal["events"][-2]
    assert failure_event["payload"]["failure_code"] == "validator_execution_error"
    assert failure_event["payload"]["snapshot_cleanup_verified"] is True


def test_validation_fails_closed_when_cleanup_fails(tmp_path, monkeypatch):
    materializer, runner, ledger, snapshot, result = build_components(tmp_path, monkeypatch)
    monkeypatch.setattr(materializer, "materialize", lambda _proposal_id: snapshot)
    monkeypatch.setattr(runner, "run_profile", lambda *_args, **_kwargs: result)
    monkeypatch.setattr(
        materializer,
        "cleanup",
        lambda _snapshot: (_ for _ in ()).throw(OSError("synthetic cleanup failure")),
    )

    with pytest.raises(
        ProposalValidationCleanupError,
        match="proposal_snapshot_cleanup_failed",
    ):
        ProposalValidationService(materializer, runner, ledger).validate(
            "123e4567-e89b-42d3-a456-426614174000"
        )
    journal = ledger.list_recent()[0]
    assert journal["status"] == "cleanup_failed"
    assert journal["failure_code"] == "snapshot_cleanup_unverified"
    assert journal["events"][-2]["event_type"] == "snapshot_cleanup_failed"


def test_validation_rejects_runner_result_for_another_snapshot(tmp_path, monkeypatch):
    materializer, runner, ledger, snapshot, result = build_components(tmp_path, monkeypatch)
    cleaned = []
    wrong_result = ValidatorRunResult(
        success=True,
        failure_code=None,
        image_ref=IMAGE_REF,
        validator_version="python-fixed-v1",
        source_sha="e" * 40,
        manifest_sha256=MANIFEST_SHA,
        steps=result.steps,
    )
    monkeypatch.setattr(materializer, "materialize", lambda _proposal_id: snapshot)
    monkeypatch.setattr(materializer, "cleanup", lambda value: cleaned.append(value))
    monkeypatch.setattr(runner, "run_profile", lambda *_args, **_kwargs: wrong_result)

    with pytest.raises(ProposalValidationError, match="identity did not match"):
        ProposalValidationService(materializer, runner, ledger).validate(
            "123e4567-e89b-42d3-a456-426614174000"
        )
    assert cleaned == [snapshot]


def test_validation_rejects_blank_proposal_id_before_materialization(tmp_path, monkeypatch):
    materializer, runner, ledger, _snapshot, _result = build_components(tmp_path, monkeypatch)
    monkeypatch.setattr(
        materializer,
        "materialize",
        lambda *_args: pytest.fail("blank proposal ID must not reach the materializer"),
    )
    with pytest.raises(ValueError, match="non-empty string"):
        ProposalValidationService(materializer, runner, ledger).validate(" ")



def test_blocked_attempt_is_journaled_without_materializing_snapshot(tmp_path, monkeypatch):
    materializer, runner, ledger, _snapshot, _result = build_components(
        tmp_path, monkeypatch, enabled=False, attested=False
    )
    monkeypatch.setattr(
        materializer,
        "materialize",
        lambda *_args: pytest.fail("disabled validator must not materialize"),
    )
    with pytest.raises(ProposalValidationBlocked):
        ProposalValidationService(materializer, runner, ledger).validate(
            "123e4567-e89b-42d3-a456-426614174000"
        )
    journal = ledger.list_recent()[0]
    assert journal["status"] == "blocked"
    assert journal["failure_code"] == "sandbox_execution_disabled"
    assert [event["event_type"] for event in journal["events"]] == [
        "attempt_started", "attempt_blocked", "attempt_finished"
    ]


def test_validation_rejects_wrong_image_and_validator_identity(tmp_path, monkeypatch):
    materializer, runner, ledger, snapshot, result = build_components(tmp_path, monkeypatch)
    cleaned = []
    wrong = ValidatorRunResult(
        success=True,
        failure_code=None,
        image_ref="registry.example/other@sha256:" + "e" * 64,
        validator_version="python-fixed-v2",
        source_sha=SOURCE_SHA,
        manifest_sha256=MANIFEST_SHA,
        steps=result.steps,
    )
    monkeypatch.setattr(materializer, "materialize", lambda _proposal_id: snapshot)
    monkeypatch.setattr(materializer, "cleanup", lambda value: cleaned.append(value))
    monkeypatch.setattr(runner, "run_profile", lambda *_args, **_kwargs: wrong)
    with pytest.raises(ProposalValidationError, match="identity did not match"):
        ProposalValidationService(materializer, runner, ledger).validate(
            "123e4567-e89b-42d3-a456-426614174000"
        )
    assert cleaned == [snapshot]
    assert ledger.list_recent()[0]["failure_code"] == "validator_provenance_mismatch"



def test_validation_fails_closed_when_validator_container_cleanup_is_unverified(
    tmp_path, monkeypatch
):
    materializer, runner, ledger, snapshot, result = build_components(tmp_path, monkeypatch)
    cleaned = []
    original = result.steps[0]
    unclean_step = ValidatorStepResult(
        command_id=original.command_id,
        started_at=original.started_at,
        finished_at=original.finished_at,
        exit_code=0,
        timed_out=False,
        output=original.output,
        output_truncated=False,
        cleanup_verified=False,
        failure_code="sandbox_cleanup_unverified",
    )
    inconsistent_success = ValidatorRunResult(
        success=True,
        failure_code=None,
        image_ref=IMAGE_REF,
        validator_version="python-fixed-v1",
        source_sha=SOURCE_SHA,
        manifest_sha256=MANIFEST_SHA,
        steps=(unclean_step, *result.steps[1:]),
    )
    monkeypatch.setattr(materializer, "materialize", lambda _proposal_id: snapshot)
    monkeypatch.setattr(materializer, "cleanup", lambda value: cleaned.append(value))
    monkeypatch.setattr(runner, "run_profile", lambda *_args, **_kwargs: inconsistent_success)

    with pytest.raises(
        ProposalValidationCleanupError,
        match="validator_container_cleanup_unverified",
    ):
        ProposalValidationService(materializer, runner, ledger).validate(
            "123e4567-e89b-42d3-a456-426614174000"
        )

    assert cleaned == [snapshot]
    journal = ledger.list_recent()[0]
    assert journal["status"] == "cleanup_failed"
    assert journal["failure_code"] == "validator_cleanup_unverified"
    completed = next(
        event for event in journal["events"]
        if event["event_type"] == "validator_completed"
    )
    assert completed["payload"]["steps"][0]["container_cleanup_verified"] is False
    failed = next(
        event for event in journal["events"]
        if event["event_type"] == "validation_failed"
    )
    assert failed["payload"]["snapshot_cleanup_verified"] is True
    assert failed["payload"]["validator_cleanup_verified"] is False

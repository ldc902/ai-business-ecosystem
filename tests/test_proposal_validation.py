from pathlib import Path

import pytest

from ai_company.portfolio_registry import PortfolioRegistry
from ai_company.proposal_artifacts import ProposalArtifactStore
from ai_company.proposal_sandbox import (
    ProposalSandboxRunner,
    SandboxConfig,
    ValidatorRunResult,
    ValidatorStepResult,
)
from ai_company.proposal_snapshot import (
    MaterializedProposalSnapshot,
    ProposalSnapshotMaterializer,
)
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


def build_components(tmp_path: Path, *, enabled: bool = True, attested: bool = True):
    database = str(tmp_path / "validation.sqlite3")
    checkout = tmp_path / "source-checkout"
    checkout.mkdir()
    workspace_root = tmp_path / "private-snapshots"
    workspace_root.mkdir(mode=0o700)
    workspace_root.chmod(0o700)
    materializer = ProposalSnapshotMaterializer(
        ProposalArtifactStore(database),
        PortfolioRegistry(database),
        {REPOSITORY_URL: checkout},
        workspace_root,
    )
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
    result = ValidatorRunResult(
        success=True,
        failure_code=None,
        image_ref=IMAGE_REF,
        validator_version="python-fixed-v1",
        source_sha=SOURCE_SHA,
        manifest_sha256=MANIFEST_SHA,
        steps=(step,),
    )
    return materializer, runner, snapshot, result


def test_validation_blocks_before_snapshot_when_execution_is_disabled(tmp_path, monkeypatch):
    materializer, runner, _snapshot, _result = build_components(
        tmp_path, enabled=False, attested=False
    )
    called = False

    def unexpected_materialize(_proposal_id):
        nonlocal called
        called = True
        raise AssertionError("snapshot must not be materialized while disabled")

    monkeypatch.setattr(materializer, "materialize", unexpected_materialize)
    service = ProposalValidationService(materializer, runner)
    with pytest.raises(ProposalValidationBlocked, match="sandbox_execution_disabled"):
        service.validate("proposal-123")
    assert called is False


def test_validation_requires_security_attestation_before_snapshot(tmp_path, monkeypatch):
    materializer, runner, _snapshot, _result = build_components(
        tmp_path, enabled=True, attested=False
    )
    monkeypatch.setattr(
        materializer,
        "materialize",
        lambda _proposal_id: pytest.fail("unattested sandbox must not materialize a snapshot"),
    )
    service = ProposalValidationService(materializer, runner)
    with pytest.raises(ProposalValidationBlocked, match="sandbox_security_not_attested"):
        service.validate("proposal-123")


def test_validation_runs_fixed_runner_and_cleans_snapshot(tmp_path, monkeypatch):
    materializer, runner, snapshot, result = build_components(tmp_path)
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
    outcome = ProposalValidationService(materializer, runner).validate("proposal-123")

    assert calls == ["proposal-123"]
    assert cleaned == [snapshot]
    assert outcome.proposal_id == "proposal-123"
    assert outcome.artifact_sha256 == ARTIFACT_SHA
    assert outcome.source_sha == SOURCE_SHA
    assert outcome.manifest_sha256 == MANIFEST_SHA
    assert outcome.snapshot_file_count == 3
    assert outcome.snapshot_total_bytes == 1234
    assert outcome.validator is result


def test_validation_cleans_snapshot_when_runner_raises(tmp_path, monkeypatch):
    materializer, runner, snapshot, _result = build_components(tmp_path)
    cleaned = []
    monkeypatch.setattr(materializer, "materialize", lambda _proposal_id: snapshot)
    monkeypatch.setattr(materializer, "cleanup", lambda value: cleaned.append(value))

    def fail_run(*_args, **_kwargs):
        raise RuntimeError("synthetic runner failure")

    monkeypatch.setattr(runner, "run_profile", fail_run)
    with pytest.raises(RuntimeError, match="synthetic runner failure"):
        ProposalValidationService(materializer, runner).validate("proposal-123")
    assert cleaned == [snapshot]


def test_validation_fails_closed_when_cleanup_fails(tmp_path, monkeypatch):
    materializer, runner, snapshot, result = build_components(tmp_path)
    monkeypatch.setattr(materializer, "materialize", lambda _proposal_id: snapshot)
    monkeypatch.setattr(runner, "run_profile", lambda *_args, **_kwargs: result)
    monkeypatch.setattr(
        materializer,
        "cleanup",
        lambda _snapshot: (_ for _ in ()).throw(OSError("synthetic cleanup failure")),
    )

    with pytest.raises(ProposalValidationCleanupError, match="proposal_snapshot_cleanup_failed"):
        ProposalValidationService(materializer, runner).validate("proposal-123")


def test_validation_rejects_runner_result_for_another_snapshot(tmp_path, monkeypatch):
    materializer, runner, snapshot, result = build_components(tmp_path)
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
        ProposalValidationService(materializer, runner).validate("proposal-123")
    assert cleaned == [snapshot]


def test_validation_rejects_blank_proposal_id_before_materialization(tmp_path, monkeypatch):
    materializer, runner, _snapshot, _result = build_components(tmp_path)
    monkeypatch.setattr(
        materializer,
        "materialize",
        lambda *_args: pytest.fail("blank proposal ID must not reach the materializer"),
    )
    with pytest.raises(ValueError, match="non-empty string"):
        ProposalValidationService(materializer, runner).validate(" ")

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import uuid
from pathlib import Path

import pytest

from ai_company.agent_patch_workspace import LocalPatchBundleMaterializer
from ai_company.agent_proposal_validator import (
    PatchBundleValidationReport,
    ProposalValidationReport,
)
from ai_company.disposable_checkout import (
    DisposableCheckoutConflict,
    DisposableProjectCheckoutBuilder,
)


def _git(root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(root), *args],
        check=True,
        capture_output=True,
        text=True,
        shell=False,
    )
    return result.stdout.strip()


def _make_scenario(
    tmp_path: Path,
    *,
    include_symlink: bool = False,
    receipt_path: str | None = None,
) -> tuple[DisposableProjectCheckoutBuilder, object, Path, Path]:
    repository = tmp_path / "source-repository"
    patch_root = tmp_path / "patch-workspaces"
    checkout_root = tmp_path / "disposable-checkouts"
    repository.mkdir()
    patch_root.mkdir()
    checkout_root.mkdir()
    if os.name != "nt":
        patch_root.chmod(0o700)
        checkout_root.chmod(0o700)

    source_files = {
        "README.md": b"# pinned source\n",
        "app/source/current.py": b"old implementation\n",
        "app/source/untouched.py": b"preserve me\n",
        "assets/reference.bin": b"\x00\xffbinary\x10payload",
    }
    if receipt_path is not None:
        source_files[receipt_path] = b"reserved namespace collision\n"
    for relative_path, content in source_files.items():
        destination = repository / relative_path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content)

    executable = repository / "scripts" / "run.sh"
    executable.parent.mkdir(parents=True, exist_ok=True)
    executable.write_bytes(b"#!/bin/sh\nexit 0\n")
    if os.name != "nt":
        executable.chmod(0o755)

    if include_symlink:
        link = repository / "assets" / "linked.bin"
        try:
            link.symlink_to(repository / "assets" / "reference.bin")
        except (OSError, NotImplementedError):
            pytest.skip("The current platform does not permit creating a symlink.")

    _git(repository, "init")
    _git(repository, "config", "user.name", "Stage 109 Test")
    _git(repository, "config", "user.email", "stage109@example.invalid")
    _git(repository, "add", "--all")
    _git(repository, "commit", "-m", "pinned source tree")
    source_sha = _git(repository, "rev-parse", "HEAD")

    run_id = str(uuid.uuid4())
    manifest_id = str(uuid.uuid4())
    bundle_id = str(uuid.uuid4())
    agent_id = "implementer"
    source_branch = "feature/stage109-fixture"
    task_contract_sha256 = hashlib.sha256(b"stage109-contract").hexdigest()
    changes = [
        {
            "path": "app/source/current.py",
            "operation": "modify",
            "content": "new implementation\n",
        },
        {
            "path": "app/source/new.py",
            "operation": "create",
            "content": "new module\n",
        },
    ]
    manifest_changes = []
    for item in changes:
        raw = item["content"].encode("utf-8", "strict")
        manifest_changes.append(
            {
                "path": item["path"],
                "operation": item["operation"],
                "content_sha256": hashlib.sha256(raw).hexdigest(),
                "content_bytes": len(raw),
            }
        )

    run = {
        "run_id": run_id,
        "agent_id": agent_id,
        "agent_role_snapshot": "implementer",
        "source_branch": source_branch,
        "source_sha": source_sha,
        "task_contract_sha256": task_contract_sha256,
        "status": "awaiting_review",
        "task_contract": {
            "objective": "Prepare a patch for a disposable full-project checkout.",
            "acceptance_criteria": ["Only the assigned source paths are changed."],
            "path_allowlist": ["app/source/*"],
        },
    }
    manifest = {
        "proposal_id": manifest_id,
        "proposal_type": "patch_manifest",
        "run_id": run_id,
        "agent_id": agent_id,
        "source_branch": source_branch,
        "source_sha": source_sha,
        "task_contract_sha256": task_contract_sha256,
        "proposal": {"changes": manifest_changes},
    }
    bundle = {
        "patch_bundle_id": bundle_id,
        "run_id": run_id,
        "manifest_proposal_id": manifest_id,
        "agent_id": agent_id,
        "source_branch": source_branch,
        "source_sha": source_sha,
        "task_contract_sha256": task_contract_sha256,
        "patch_bundle": {
            "manifest_proposal_id": manifest_id,
            "changes": [
                {
                    "path": item["path"],
                    "operation": item["operation"],
                    "content": item["content"],
                }
                for item in changes
            ],
        },
    }

    class RunLedger:
        def get_run(self, requested_run_id):
            return dict(run) if requested_run_id == run_id else None

    class ProposalLedger:
        def get_patch_bundle(self, requested_bundle_id):
            return dict(bundle) if requested_bundle_id == bundle_id else None

        def get_proposal(self, requested_manifest_id):
            return dict(manifest) if requested_manifest_id == manifest_id else None

    class Validator:
        def validate_patch_bundle(self, requested_bundle_id):
            return PatchBundleValidationReport(
                patch_bundle_id=bundle_id,
                run_id=run_id,
                manifest_proposal_id=manifest_id,
                source_branch=source_branch,
                source_sha=source_sha,
                task_contract_sha256=task_contract_sha256,
                status="structurally_valid",
                findings=("fixture",),
            )

        def validate(self, requested_manifest_id):
            return ProposalValidationReport(
                proposal_id=manifest_id,
                run_id=run_id,
                proposal_type="patch_manifest",
                source_branch=source_branch,
                source_sha=source_sha,
                task_contract_sha256=task_contract_sha256,
                status="structurally_valid",
                findings=("fixture",),
            )

    patch_materializer = LocalPatchBundleMaterializer(
        repository,
        patch_root,
        run_ledger=RunLedger(),
        proposal_ledger=ProposalLedger(),
        validator=Validator(),
    )
    patch_reference = patch_materializer.materialize(bundle_id)
    builder = DisposableProjectCheckoutBuilder(repository, patch_root, checkout_root)
    return builder, patch_reference, repository, checkout_root


def test_builder_creates_complete_disposable_checkout_and_applies_validated_patch(tmp_path):
    builder, patch, repository, _ = _make_scenario(tmp_path)

    result = builder.materialize(patch)
    checkout = Path(result.workspace_path)

    assert result.created is True
    assert result.source_sha == patch.source_sha
    assert result.patch_bundle_id == patch.patch_bundle_id
    assert result.source_file_count == 5
    assert result.effective_file_count == 6
    assert result.patch_file_count == 2
    assert result.owner_approval_required is True
    assert result.execution_authorized is False
    assert result.patch_application_enabled is False
    assert result.code_executed is False
    assert result.source_repository_modified is False

    assert (checkout / "README.md").read_bytes() == b"# pinned source\n"
    assert (checkout / "app/source/current.py").read_bytes() == b"new implementation\n"
    assert (checkout / "app/source/untouched.py").read_bytes() == b"preserve me\n"
    assert (checkout / "app/source/new.py").read_bytes() == b"new module\n"
    assert (checkout / "assets/reference.bin").read_bytes() == b"\x00\xffbinary\x10payload"
    assert (checkout / "scripts/run.sh").read_bytes() == b"#!/bin/sh\nexit 0\n"
    assert not (checkout / ".git").exists()
    assert (repository / "app/source/current.py").read_bytes() == b"old implementation\n"

    receipt_bytes = (checkout / "receipt.json").read_bytes()
    receipt = json.loads(receipt_bytes)
    assert receipt["workspace_type"] == "disposable_full_project_checkout"
    assert receipt["includes_git_directory"] is False
    assert receipt["source_sha"] == patch.source_sha
    assert receipt["execution_authorized"] is False
    assert receipt["runtime_execution_enabled"] is False
    assert receipt["source_tree_file_count"] == 5
    assert receipt["effective_file_count"] == 6
    assert "new implementation" not in receipt_bytes.decode("utf-8")
    assert result.receipt_sha256 == hashlib.sha256(receipt_bytes).hexdigest()
    if os.name != "nt":
        assert (checkout / "scripts/run.sh").stat().st_mode & 0o111


@pytest.mark.parametrize("receipt_path", ["receipt.json", "receipt.json/child.py"])
def test_builder_rejects_source_path_in_reserved_receipt_namespace(
    tmp_path, receipt_path
):
    builder, patch, _, _ = _make_scenario(tmp_path, receipt_path=receipt_path)

    with pytest.raises(DisposableCheckoutConflict, match="reserved checkout receipt"):
        builder.materialize(patch)


def test_builder_replay_is_idempotent_and_reverifies_every_file(tmp_path):
    builder, patch, _, _ = _make_scenario(tmp_path)

    first = builder.materialize(patch)
    second = builder.materialize(patch)

    assert first.created is True
    assert second.created is False
    assert second.workspace_path == first.workspace_path
    assert second.receipt_sha256 == first.receipt_sha256
    assert second.source_file_count == first.source_file_count


def test_builder_rejects_tampered_existing_full_checkout(tmp_path):
    builder, patch, _, _ = _make_scenario(tmp_path)
    first = builder.materialize(patch)
    (Path(first.workspace_path) / "README.md").write_bytes(b"tampered\n")

    with pytest.raises(DisposableCheckoutConflict):
        builder.materialize(patch)


def test_builder_rejects_tampered_stage108_before_snapshot(tmp_path):
    builder, patch, _, _ = _make_scenario(tmp_path)
    before = Path(patch.workspace_path) / "before/app/source/current.py"
    before.write_bytes(b"tampered source\n")

    with pytest.raises(DisposableCheckoutConflict):
        builder.materialize(patch)


def test_builder_rejects_symlink_anywhere_in_pinned_source_tree(tmp_path):
    builder, patch, _, _ = _make_scenario(tmp_path, include_symlink=True)

    with pytest.raises(DisposableCheckoutConflict, match="symlink, submodule"):
        builder.materialize(patch)


def test_builder_rejects_overlapping_workspace_roots(tmp_path):
    repository = tmp_path / "repository"
    workspace = tmp_path / "workspace"
    nested = workspace / "nested"
    repository.mkdir()
    workspace.mkdir()
    nested.mkdir()
    if os.name != "nt":
        workspace.chmod(0o700)
        nested.chmod(0o700)

    with pytest.raises(ValueError, match="disjoint"):
        DisposableProjectCheckoutBuilder(repository, workspace, nested)


def test_builder_rejects_stage108_reference_outside_patch_workspace_root(tmp_path):
    builder, patch, _, _ = _make_scenario(tmp_path)
    from dataclasses import replace

    forged = replace(patch, workspace_path=str(tmp_path))
    with pytest.raises(DisposableCheckoutConflict, match="outside its assigned"):
        builder.materialize(forged)


def test_builder_preserves_pinned_source_when_candidate_checkout_is_materialized(tmp_path):
    builder, patch, repository, _ = _make_scenario(tmp_path)
    before = _git(repository, "status", "--porcelain")
    source = _git(repository, "rev-parse", "HEAD")

    builder.materialize(patch)

    assert _git(repository, "status", "--porcelain") == before
    assert _git(repository, "rev-parse", "HEAD") == source

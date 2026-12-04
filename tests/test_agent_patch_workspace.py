from __future__ import annotations

import hashlib
import json
import os
import subprocess
import uuid
from pathlib import Path

import pytest

from ai_company.agent_patch_workspace import (
    LocalPatchBundleMaterializer,
    PatchWorkspaceConflict,
    PatchWorkspaceError,
)
from ai_company.agent_proposal_validator import (
    PatchBundleValidationReport,
    ProposalValidationReport,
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


def _make_materializer(
    tmp_path: Path,
    *,
    source_files: dict[str, bytes] | None = None,
    changes: list[dict] | None = None,
    role: str = "implementer",
    report_status: str = "structurally_valid",
    report_execution_authorized: bool = False,
) -> tuple[LocalPatchBundleMaterializer, dict[str, str], Path, Path, dict]:
    repository = tmp_path / "source-repository"
    workspace_root = tmp_path / "isolated-workspaces"
    repository.mkdir()
    workspace_root.mkdir()
    if os.name != "nt":
        workspace_root.chmod(0o700)

    initial_files = source_files or {"app/source/current.py": b"old source\n"}
    for relative_path, content in initial_files.items():
        target = repository / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)

    _git(repository, "init")
    _git(repository, "config", "user.name", "Stage 108 Test")
    _git(repository, "config", "user.email", "stage108@example.invalid")
    _git(repository, "add", "--all")
    _git(repository, "commit", "-m", "pinned source")
    source_sha = _git(repository, "rev-parse", "HEAD")

    run_id = str(uuid.uuid4())
    manifest_id = str(uuid.uuid4())
    bundle_id = str(uuid.uuid4())
    agent_id = "implementer"
    task_contract_sha256 = hashlib.sha256(b"stage108-contract").hexdigest()
    source_branch = "feature/stage108-fixture"
    patch_changes = changes or [
        {"path": "app/source/current.py", "operation": "modify", "content": "new source\n"},
        {"path": "app/source/new.py", "operation": "create", "content": "new file\n"},
    ]
    manifest_changes = []
    for item in patch_changes:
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
        "agent_role_snapshot": role,
        "source_branch": source_branch,
        "source_sha": source_sha,
        "task_contract_sha256": task_contract_sha256,
        "status": "awaiting_review",
        "task_contract": {
            "objective": "Prepare a bounded patch for isolated review.",
            "acceptance_criteria": ["Only approved files are represented."],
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
                for item in patch_changes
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
                status=report_status,
                findings=("test_fixture",),
                execution_authorized=report_execution_authorized,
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
                findings=("test_fixture",),
            )

    materializer = LocalPatchBundleMaterializer(
        repository,
        workspace_root,
        run_ledger=RunLedger(),
        proposal_ledger=ProposalLedger(),
        validator=Validator(),
    )
    identifiers = {
        "run_id": run_id,
        "manifest_id": manifest_id,
        "bundle_id": bundle_id,
        "source_sha": source_sha,
    }
    return materializer, identifiers, repository, workspace_root, bundle


def test_materializer_creates_sparse_before_after_workspace_without_changing_source(tmp_path):
    materializer, ids, repository, workspace_root, _ = _make_materializer(tmp_path)

    original_source = (repository / "app/source/current.py").read_bytes()
    result = materializer.materialize(ids["bundle_id"])

    workspace = Path(result.workspace_path)
    assert result.created is True
    assert result.run_id == ids["run_id"]
    assert result.patch_bundle_id == ids["bundle_id"]
    assert result.manifest_proposal_id == ids["manifest_id"]
    assert result.source_sha == ids["source_sha"]
    assert result.file_count == 2
    assert result.candidate_bytes == len(b"new source\n") + len(b"new file\n")
    assert result.owner_approval_required is True
    assert result.execution_authorized is False
    assert result.patch_application_enabled is False
    assert result.code_executed is False
    assert result.source_repository_modified is False
    assert workspace_root in workspace.parents

    assert (workspace / "before/app/source/current.py").read_bytes() == original_source
    assert (workspace / "after/app/source/current.py").read_bytes() == b"new source\n"
    assert not (workspace / "before/app/source/new.py").exists()
    assert (workspace / "after/app/source/new.py").read_bytes() == b"new file\n"
    assert (repository / "app/source/current.py").read_bytes() == original_source

    receipt_bytes = (workspace / "receipt.json").read_bytes()
    receipt = json.loads(receipt_bytes)
    assert receipt["workspace_type"] == "sparse_patch_review_snapshot"
    assert receipt["source_sha"] == ids["source_sha"]
    assert receipt["patch_bundle_id"] == ids["bundle_id"]
    assert receipt["execution_authorized"] is False
    assert receipt["patch_application_enabled"] is False
    assert receipt["code_executed"] is False
    assert receipt["source_repository_modified"] is False
    assert "new source" not in receipt_bytes.decode("utf-8")
    assert result.receipt_sha256 == hashlib.sha256(receipt_bytes).hexdigest()


def test_materializer_replay_is_idempotent_and_verifies_existing_bytes(tmp_path):
    materializer, ids, _, _, _ = _make_materializer(tmp_path)

    first = materializer.materialize(ids["bundle_id"])
    second = materializer.materialize(ids["bundle_id"])

    assert first.created is True
    assert second.created is False
    assert second.workspace_path == first.workspace_path
    assert second.receipt_sha256 == first.receipt_sha256
    assert second.file_count == first.file_count


def test_materializer_rejects_tampered_existing_candidate_workspace(tmp_path):
    materializer, ids, _, _, _ = _make_materializer(tmp_path)
    first = materializer.materialize(ids["bundle_id"])
    candidate = Path(first.workspace_path) / "after/app/source/current.py"
    candidate.write_bytes(b"tampered\n")

    with pytest.raises(PatchWorkspaceConflict):
        materializer.materialize(ids["bundle_id"])


def test_materializer_rejects_a_workspace_root_inside_source_repository(tmp_path):
    repository = tmp_path / "repo"
    repository.mkdir()
    workspace = repository / ".patch-workspaces"
    workspace.mkdir()
    _git(repository, "init")
    _git(repository, "config", "user.name", "Test")
    _git(repository, "config", "user.email", "test@example.invalid")
    _git(repository, "commit", "--allow-empty", "-m", "empty")
    with pytest.raises(ValueError, match="must not overlap"):
        LocalPatchBundleMaterializer(
            repository,
            workspace,
            run_ledger=object(),
            proposal_ledger=object(),
            validator=object(),
        )


def test_materializer_rejects_non_validated_bundle(tmp_path):
    materializer, ids, _, _, _ = _make_materializer(tmp_path, report_status="rejected")
    with pytest.raises(PatchWorkspaceError, match="not eligible"):
        materializer.materialize(ids["bundle_id"])


def test_materializer_rejects_execution_authorized_validation_report(tmp_path):
    materializer, ids, _, _, _ = _make_materializer(
        tmp_path, report_execution_authorized=True
    )
    with pytest.raises(PatchWorkspaceError, match="not eligible"):
        materializer.materialize(ids["bundle_id"])


def test_materializer_rejects_agent_write_scope_mismatch(tmp_path):
    materializer, ids, _, _, _ = _make_materializer(
        tmp_path,
        changes=[
            {"path": "src/ai_company/api.py", "operation": "modify", "content": "unsafe\n"}
        ],
    )
    with pytest.raises(PatchWorkspaceError, match="immutable task write scope"):
        materializer.materialize(ids["bundle_id"])


def test_materializer_rejects_create_when_source_path_already_exists(tmp_path):
    materializer, ids, _, _, _ = _make_materializer(
        tmp_path,
        source_files={
            "app/source/current.py": b"old source\n",
            "app/source/new.py": b"already here\n",
        },
        changes=[
            {"path": "app/source/new.py", "operation": "create", "content": "replacement\n"}
        ],
    )
    with pytest.raises(PatchWorkspaceConflict, match="overwrite"):
        materializer.materialize(ids["bundle_id"])


def test_materializer_rejects_modify_when_source_path_is_missing(tmp_path):
    materializer, ids, _, _, _ = _make_materializer(
        tmp_path,
        changes=[
            {"path": "app/source/missing.py", "operation": "modify", "content": "replacement\n"}
        ],
    )
    with pytest.raises(PatchWorkspaceConflict, match="existing tracked source"):
        materializer.materialize(ids["bundle_id"])


def test_materializer_reads_pinned_git_content_not_dirty_working_tree(tmp_path):
    materializer, ids, repository, _, _ = _make_materializer(tmp_path)
    (repository / "app/source/current.py").write_bytes(b"uncommitted local content\n")

    result = materializer.materialize(ids["bundle_id"])
    workspace = Path(result.workspace_path)

    assert (workspace / "before/app/source/current.py").read_bytes() == b"old source\n"
    assert (repository / "app/source/current.py").read_bytes() == b"uncommitted local content\n"
    assert result.source_sha == ids["source_sha"]


def test_materializer_rejects_non_utf8_source_file(tmp_path):
    materializer, ids, _, _, _ = _make_materializer(
        tmp_path,
        source_files={"app/source/current.py": b"\xff\xfe"},
        changes=[
            {"path": "app/source/current.py", "operation": "modify", "content": "replacement\n"}
        ],
    )
    with pytest.raises(PatchWorkspaceError, match="strict UTF-8"):
        materializer.materialize(ids["bundle_id"])


def test_materializer_rechecks_bundle_digest_even_after_validator_report(tmp_path):
    materializer, ids, _, _, bundle = _make_materializer(tmp_path)
    bundle["patch_bundle"]["changes"][0]["content"] = "different content\n"

    with pytest.raises(PatchWorkspaceError, match="manifest digest or size"):
        materializer.materialize(ids["bundle_id"])


def test_materializer_rejects_source_binding_mismatch(tmp_path):
    materializer, ids, _, _, bundle = _make_materializer(tmp_path)
    bundle["source_sha"] = "0" * 40
    # The fake proposal ledger is intentionally source-bound to the original run;
    # a production ledger would reject this metadata before the materializer receives it.
    materializer.proposal_ledger.get_patch_bundle = lambda requested: {
        **bundle,
        "patch_bundle": bundle["patch_bundle"],
    }
    with pytest.raises(PatchWorkspaceError, match="source binding"):
        materializer.materialize(ids["bundle_id"])



def test_materializer_rejects_symlinked_candidate_file_on_replay(tmp_path):
    materializer, ids, repository, _, _ = _make_materializer(tmp_path)
    result = materializer.materialize(ids["bundle_id"])
    candidate = Path(result.workspace_path) / "after/app/source/current.py"
    candidate.unlink()
    try:
        candidate.symlink_to(repository / "app/source/current.py")
    except (OSError, NotImplementedError):
        pytest.skip("The current platform does not permit creating a test symlink.")

    with pytest.raises(PatchWorkspaceConflict):
        materializer.materialize(ids["bundle_id"])



@pytest.mark.skipif(os.name == "nt", reason="POSIX mode bits are not Windows ACLs.")
def test_materializer_rejects_group_or_world_accessible_workspace_root(tmp_path):
    materializer, _, repository, workspace_root, _ = _make_materializer(tmp_path)
    workspace_root.chmod(0o755)

    with pytest.raises(ValueError, match="private to the current user"):
        LocalPatchBundleMaterializer(
            repository,
            workspace_root,
            run_ledger=materializer.run_ledger,
            proposal_ledger=materializer.proposal_ledger,
            validator=materializer.validator,
        )

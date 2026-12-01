from __future__ import annotations

import hashlib
import os
import subprocess
from pathlib import Path

import pytest

from _windows_acl import restrict_windows_directory_to_test_principals

from ai_company.development.contracts import DevelopmentTask
from ai_company.development.orchestrator import ProposedChange
from ai_company.portfolio_registry import PortfolioRegistry
from ai_company.proposal_artifacts import ProposalArtifactStore
from ai_company.proposal_snapshot import (
    ProposalSnapshotError,
    ProposalSnapshotMaterializer,
    ProposalSnapshotUnavailable,
)


REPOSITORY_URL = "https://github.com/example/snapshot-product"
OBJECTIVE = "Prepare a validated disposable source snapshot."
CRITERIA = ("The exact source and proposed files are materialized.",)
PATH_ALLOWLIST = ("src/app/*.py",)


def git(repo: Path, *arguments: str) -> str:
    completed = subprocess.run(
        ["git", "-C", str(repo), *arguments],
        check=True,
        capture_output=True,
        text=True,
    )
    return completed.stdout.strip()


def make_source_repo(tmp_path: Path, *, extra_source: dict[str, bytes] | None = None) -> tuple[Path, str]:
    tmp_path.mkdir(parents=True, exist_ok=True)
    repo = tmp_path / "source-repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    git(repo, "config", "user.name", "Snapshot Test Owner")
    git(repo, "config", "user.email", "snapshot-owner@example.test")
    (repo / "src" / "app").mkdir(parents=True)
    (repo / "tests").mkdir()
    (repo / "scripts").mkdir()
    (repo / "src" / "app" / "existing.py").write_text("VALUE = 1\n", encoding="utf-8")
    (repo / "tests" / "test_smoke.py").write_text("def test_smoke():\n    assert True\n", encoding="utf-8")
    (repo / "scripts" / "check.py").write_text("print('safe')\n", encoding="utf-8")
    (repo / "pyproject.toml").write_text("[tool.pytest.ini_options]\npythonpath = ['src']\n", encoding="utf-8")
    # Tracked root-level secret-like files are deliberately outside the snapshot allowlist.
    (repo / ".env").write_text("SHOULD_NOT_BE_COPIED=1\n", encoding="utf-8")
    for relative_path, content in (extra_source or {}).items():
        target = repo / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "snapshot source")
    return repo, git(repo, "rev-parse", "HEAD")


def create_artifact(
    tmp_path: Path,
    *,
    repo: Path,
    source_sha: str,
    changes: tuple[tuple[str, str, str], ...],
    allow_paths: tuple[str, ...] = PATH_ALLOWLIST,
):
    database = str(tmp_path / "snapshot.sqlite3")
    registry = PortfolioRegistry(database)
    product = registry.register_product(
        product_id="snapshot_product",
        name="Snapshot Product",
        description="Synthetic test product for disposable snapshot materialization.",
        repository_url=REPOSITORY_URL,
        branch="main",
        lifecycle_status="development",
        base_sha="a" * 40,
        head_sha=source_sha,
        actor="test_operator",
    )
    work = registry.create_work_item(
        product_id=product["product_id"],
        objective=OBJECTIVE,
        acceptance_criteria=list(CRITERIA),
        path_allowlist=list(allow_paths),
        idempotency_key="snapshot:work-item",
        actor="test_operator",
    )
    registry.transition_work_item(
        work["work_item_id"],
        new_status="queued",
        actor="test_operator",
        reason="Queue disposable snapshot fixture.",
    )
    registry.transition_work_item(
        work["work_item_id"],
        new_status="planning",
        actor="test_operator",
        reason="Begin disposable snapshot fixture.",
    )
    task = DevelopmentTask(
        task_id="snapshot_impl",
        role="implementer",
        objective=OBJECTIVE,
        acceptance_criteria=CRITERIA,
        allowed_paths=allow_paths,
    )
    proposed = tuple(
        ProposedChange(
            path=path,
            operation=operation,
            content=content,
            content_sha256=hashlib.sha256(content.encode("utf-8")).hexdigest(),
        )
        for path, operation, content in changes
    )
    store = ProposalArtifactStore(database)
    prompt = "No-provider snapshot fixture prompt."
    metadata = store.store_proposal(
        work_item_id=work["work_item_id"],
        source_branch="main",
        source_sha=source_sha,
        plan_id="snapshot_plan",
        task=task,
        provider="local",
        model="synthetic",
        adapter_version="synthetic-no-provider-v1",
        prompt_sha256=hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
        prompt_bytes=len(prompt.encode("utf-8")),
        summary="Materialize a safe source snapshot for testing.",
        changes=proposed,
        actor="configured-owner",
        idempotency_key="snapshot:proposal",
    )
    private_root = tmp_path / "private-snapshots"
    private_root.mkdir(mode=0o700)
    if os.name != "nt":
        os.chmod(private_root, 0o700)
    restrict_windows_directory_to_test_principals(private_root)
    materializer = ProposalSnapshotMaterializer(
        store,
        registry,
        {REPOSITORY_URL: repo},
        private_root,
    )
    return metadata, registry, store, materializer, private_root


def test_materializer_overlays_proposal_on_exact_source_without_touching_checkout(tmp_path):
    repo, source_sha = make_source_repo(tmp_path)
    original = (repo / "src/app/existing.py").read_bytes()
    metadata, _registry, _store, materializer, private_root = create_artifact(
        tmp_path,
        repo=repo,
        source_sha=source_sha,
        changes=(
            ("src/app/existing.py", "modify", "VALUE = 2\n"),
            ("src/app/new.py", "create", "NEW_VALUE = 3\n"),
        ),
    )

    snapshot = materializer.materialize(metadata["proposal_id"])

    assert snapshot.source_sha == source_sha
    assert snapshot.artifact_sha256 == metadata["artifact_sha256"]
    assert len(snapshot.manifest_sha256) == 64
    assert (snapshot.workspace / "src/app/existing.py").read_text(encoding="utf-8") == "VALUE = 2\n"
    assert (snapshot.workspace / "src/app/new.py").read_text(encoding="utf-8") == "NEW_VALUE = 3\n"
    assert (snapshot.workspace / "tests/test_smoke.py").is_file()
    assert (snapshot.workspace / "scripts/check.py").is_file()
    assert (snapshot.workspace / "pyproject.toml").is_file()
    assert not (snapshot.workspace / ".git").exists()
    assert not (snapshot.workspace / ".env").exists()
    assert not (snapshot.workspace / "src/.env.local").exists()
    assert snapshot.workspace.parent == private_root.resolve()
    if os.name != "nt":
        assert snapshot.workspace.stat().st_mode & 0o777 == 0o555
    assert (repo / "src/app/existing.py").read_bytes() == original
    assert not (repo / "src/app/new.py").exists()
    assert git(repo, "status", "--porcelain") == ""

    materializer.cleanup(snapshot)
    assert not snapshot.workspace.exists()


def test_materializer_rejects_unconfigured_checkout_and_stale_source_snapshot(tmp_path):
    repo, source_sha = make_source_repo(tmp_path)
    metadata, _registry, store, _materializer, private_root = create_artifact(
        tmp_path,
        repo=repo,
        source_sha=source_sha,
        changes=(("src/app/existing.py", "modify", "VALUE = 4\n"),),
    )
    unconfigured = ProposalSnapshotMaterializer(store, PortfolioRegistry(store.database_path), {}, private_root)
    with pytest.raises(ProposalSnapshotUnavailable, match="No trusted source checkout"):
        unconfigured.materialize(metadata["proposal_id"])


def test_materializer_rejects_create_or_modify_semantics_that_disagree_with_pinned_tree(tmp_path):
    repo, source_sha = make_source_repo(tmp_path)
    create_existing, _registry, _store, builder1, _root1 = create_artifact(
        tmp_path / "create-existing",
        repo=repo,
        source_sha=source_sha,
        changes=(("src/app/existing.py", "create", "NEW = 1\n"),),
    )
    with pytest.raises(ProposalSnapshotError, match="already exists"):
        builder1.materialize(create_existing["proposal_id"])

    modify_missing, _registry2, _store2, builder2, _root2 = create_artifact(
        tmp_path / "modify-missing",
        repo=repo,
        source_sha=source_sha,
        changes=(("src/app/missing.py", "modify", "NEW = 1\n"),),
    )
    with pytest.raises(ProposalSnapshotError, match="does not exist"):
        builder2.materialize(modify_missing["proposal_id"])


def test_materializer_rejects_symlinks_and_secret_files_inside_allowed_source_roots(tmp_path):
    symlink_repo, symlink_sha = make_source_repo(tmp_path / "symlink", extra_source={})
    (symlink_repo / "src/app/link.py").symlink_to("existing.py")
    git(symlink_repo, "add", "src/app/link.py")
    git(symlink_repo, "commit", "-q", "-m", "add symlink")
    symlink_sha = git(symlink_repo, "rev-parse", "HEAD")
    symlink_meta, _r1, _s1, symlink_builder, _root1 = create_artifact(
        tmp_path / "symlink-artifact",
        repo=symlink_repo,
        source_sha=symlink_sha,
        changes=(("src/app/existing.py", "modify", "VALUE = 2\n"),),
    )
    with pytest.raises(ProposalSnapshotError, match="Symlinks"):
        symlink_builder.materialize(symlink_meta["proposal_id"])

    secret_repo, secret_sha = make_source_repo(tmp_path / "secret", extra_source={
        "src/.env.local": b"SECRET=bad\n",
    })
    secret_meta, _r2, _s2, secret_builder, _root2 = create_artifact(
        tmp_path / "secret-artifact",
        repo=secret_repo,
        source_sha=secret_sha,
        changes=(("src/app/existing.py", "modify", "VALUE = 5\n"),),
    )
    with pytest.raises(ProposalSnapshotError, match="environment or secret"):
        secret_builder.materialize(secret_meta["proposal_id"])


def test_materializer_rejects_case_collisions_in_pinned_source_tree(tmp_path, monkeypatch):
    # Model a Git tree that can contain case-colliding paths even when the host
    # filesystem is case-insensitive and cannot materialize both names on disk.
    materializer = ProposalSnapshotMaterializer.__new__(ProposalSnapshotMaterializer)
    object_sha = "a" * 40
    entries = b"".join(
        (
            b"100644 blob " + object_sha.encode("ascii") + b"\tsrc/app/" + name + b"\x00"
        )
        for name in (b"Case.py", b"case.py")
    )

    def fake_git(_checkout, *arguments, **_kwargs):
        if arguments[0] == "ls-tree":
            return entries
        if arguments[:2] == ("cat-file", "-s"):
            return b"1"
        raise AssertionError(f"Unexpected Git command: {arguments}")

    monkeypatch.setattr(materializer, "_git", fake_git, raising=False)
    with pytest.raises(ProposalSnapshotError, match="case-colliding"):
        materializer._source_entries(tmp_path, "b" * 40)


def test_materializer_rejects_proposals_outside_fixed_snapshot_roots(tmp_path):
    repo, source_sha = make_source_repo(tmp_path)
    metadata, _registry, _store, materializer, _private_root = create_artifact(
        tmp_path,
        repo=repo,
        source_sha=source_sha,
        changes=(("docs/sub/new.md", "create", "A note.\n"),),
        allow_paths=("docs/sub/*.md",),
    )
    with pytest.raises(ProposalSnapshotError, match="outside the fixed validation snapshot allowlist"):
        materializer.materialize(metadata["proposal_id"])


def test_materializer_rejects_private_or_source_checkout_workspace_roots(tmp_path):
    repo, _source_sha = make_source_repo(tmp_path)
    database = str(tmp_path / "minimal.sqlite3")
    registry = PortfolioRegistry(database)
    store = ProposalArtifactStore(database)
    public_root = tmp_path / "public-root"
    public_root.mkdir(mode=0o755)
    if os.name == "nt":
        # Add a real broad Windows allow ACE; chmod cannot model POSIX permissions on NTFS.
        subprocess.run(
            [
                "icacls",
                str(public_root),
                "/grant",
                "*S-1-1-0:(OI)(CI)(M)",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
    else:
        os.chmod(public_root, 0o755)
    with pytest.raises(ValueError, match="private"):
        ProposalSnapshotMaterializer(store, registry, {REPOSITORY_URL: repo}, public_root)

    private_root = tmp_path / "private-root"
    private_root.mkdir(mode=0o700)
    with pytest.raises(ValueError, match="source checkout"):
        ProposalSnapshotMaterializer(store, registry, {REPOSITORY_URL: repo}, repo)


def test_materializer_detects_tampered_persisted_content_before_workspace_creation(tmp_path):
    import sqlite3

    repo, source_sha = make_source_repo(tmp_path)
    metadata, _registry, store, materializer, private_root = create_artifact(
        tmp_path,
        repo=repo,
        source_sha=source_sha,
        changes=(("src/app/existing.py", "modify", "VALUE = 8\n"),),
    )
    with sqlite3.connect(store.database_path) as connection:
        connection.execute("DROP TRIGGER proposal_artifacts_no_update")
        connection.execute(
            "UPDATE proposal_artifacts SET content_json=? WHERE proposal_id=?",
            ('[{"path":"src/app/existing.py","operation":"modify","content_sha256":"' + "0" * 64 + '","content_bytes":9,"content":"TAMPERED"}]',
             metadata["proposal_id"]),
        )

    with pytest.raises(ProposalSnapshotError, match="integrity check"):
        materializer.materialize(metadata["proposal_id"])
    assert list(private_root.iterdir()) == []


def test_materializer_does_not_preserve_source_hardlinks_as_workspace_hardlinks(tmp_path):
    repo, source_sha = make_source_repo(tmp_path)
    second = repo / "src" / "app" / "same-content.py"
    second.write_text("VALUE = 10\n", encoding="utf-8")
    (repo / "src" / "app" / "copy-content.py").write_bytes(second.read_bytes())
    git(repo, "add", "src/app/same-content.py", "src/app/copy-content.py")
    git(repo, "commit", "-q", "-m", "add identical blobs")
    source_sha = git(repo, "rev-parse", "HEAD")
    metadata, _registry, _store, materializer, _root = create_artifact(
        tmp_path / "hardlink", repo=repo, source_sha=source_sha,
        changes=(("src/app/existing.py", "modify", "VALUE = 11\n"),),
    )

    snapshot = materializer.materialize(metadata["proposal_id"])

    left = snapshot.workspace / "src/app/same-content.py"
    right = snapshot.workspace / "src/app/copy-content.py"
    assert left.read_bytes() == right.read_bytes()
    assert left.stat().st_ino != right.stat().st_ino
    materializer.cleanup(snapshot)


def test_materializer_rejects_binary_source_file_modification(tmp_path):
    repo, source_sha = make_source_repo(
        tmp_path, extra_source={"src/app/binary.py": bytes([255, 0, 128])}
    )
    metadata, _registry, _store, materializer, _root = create_artifact(
        tmp_path,
        repo=repo,
        source_sha=source_sha,
        changes=(("src/app/binary.py", "modify", "SAFE = True\n"),),
    )
    with pytest.raises(ProposalSnapshotError, match="Binary or non-UTF-8"):
        materializer.materialize(metadata["proposal_id"])


def test_materializer_rejects_nonportable_source_paths():
    # Reserved Windows device names cannot be created on Windows filesystems;
    # exercise the path validator directly so this guard is tested on every OS.
    with pytest.raises(ProposalSnapshotError, match="non-portable path"):
        ProposalSnapshotMaterializer._validate_source_path("src/app/CON.py")

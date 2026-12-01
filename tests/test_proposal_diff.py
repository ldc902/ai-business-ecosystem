from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

import pytest

from ai_company.development.contracts import DevelopmentTask
from ai_company.development.orchestrator import ProposedChange
from ai_company.portfolio_registry import PortfolioRegistry
from ai_company.proposal_artifacts import ProposalArtifactStore
from ai_company.proposal_diff import ProposalDiffBuilder, ProposalDiffError, ProposalDiffUnavailable


REPOSITORY_URL = "https://github.com/example/diff-product"
OBJECTIVE = "Prepare a bounded source-relative proposal comparison."
CRITERIA = ("The proposal is compared against the exact stored Git source SHA.",)
ALLOWED_PATHS = ("src/app/*.py",)


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    return result.stdout.strip()


def make_repository(tmp_path: Path) -> tuple[Path, str]:
    repo = tmp_path / "checkout"
    repo.mkdir()
    git_init = subprocess.run(
        ["git", "init", "-q", str(repo)],
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert git_init.returncode == 0
    git(repo, "config", "user.name", "Test Owner")
    git(repo, "config", "user.email", "owner@example.test")
    (repo / "src" / "app").mkdir(parents=True)
    (repo / "src" / "app" / "existing.py").write_text("VALUE = 1\n", encoding="utf-8")
    (repo / "src" / "app" / "symlink.py").symlink_to("existing.py")
    (repo / "src" / "app" / "binary.py").write_bytes(b"\xff\x00\x80")
    (repo / "src" / "app" / "nul-byte-data.py").write_bytes(b"VALUE = 1\x00\n")
    (repo / "src" / "app" / "wild[1].py").write_text("WILDCARD = 1\n", encoding="utf-8")
    (repo / "src" / "app" / "wild1.py").write_text("OTHER = 1\n", encoding="utf-8")
    git(repo, "add", "src/app")
    git(repo, "commit", "-q", "-m", "initial source")
    return repo, git(repo, "rev-parse", "HEAD")


def create_proposal(
    tmp_path: Path,
    *,
    repo: Path,
    source_sha: str,
    changes: tuple[tuple[str, str, str], ...],
):
    database = str(tmp_path / "proposal-diff.sqlite3")
    registry = PortfolioRegistry(database)
    product = registry.register_product(
        product_id="diff_product",
        name="Diff Test Product",
        description="Synthetic Git repository fixture.",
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
        path_allowlist=list(ALLOWED_PATHS),
        idempotency_key="proposal-diff:work-item",
        actor="test_operator",
    )
    registry.transition_work_item(
        work["work_item_id"],
        new_status="queued",
        actor="test_operator",
        reason="Queue proposal diff fixture.",
    )
    registry.transition_work_item(
        work["work_item_id"],
        new_status="planning",
        actor="test_operator",
        reason="Begin proposal diff fixture.",
    )
    task = DevelopmentTask(
        task_id="diff_task",
        role="implementer",
        objective=OBJECTIVE,
        acceptance_criteria=CRITERIA,
        allowed_paths=ALLOWED_PATHS,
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
    metadata = store.store_proposal(
        work_item_id=work["work_item_id"],
        source_branch="main",
        source_sha=source_sha,
        plan_id="diff_plan",
        task=task,
        provider="local",
        model="synthetic",
        adapter_version="synthetic-no-provider-v1",
        prompt_sha256=hashlib.sha256(b"diff fixture prompt").hexdigest(),
        prompt_bytes=len(b"diff fixture prompt"),
        summary="A synthetic proposal to compare with a pinned source revision.",
        changes=proposed,
        actor="configured-owner",
        idempotency_key="proposal-diff:artifact",
    )
    builder = ProposalDiffBuilder(store, {REPOSITORY_URL: repo})
    return metadata, store, builder


def test_diff_uses_exact_source_sha_and_never_changes_repository(tmp_path):
    repo, source_sha = make_repository(tmp_path)
    original = (repo / "src/app/existing.py").read_bytes()
    metadata, _store, builder = create_proposal(
        tmp_path,
        repo=repo,
        source_sha=source_sha,
        changes=(
            ("src/app/existing.py", "modify", "VALUE = 2\n"),
            ("src/app/new.py", "create", "NEW_VALUE = 3\n"),
        ),
    )

    result = builder.build_diff(metadata["proposal_id"])

    assert result["source_sha"] == source_sha
    assert result["artifact_sha256"] == metadata["artifact_sha256"]
    assert result["read_only"] is True
    assert result["truncated"] is False
    patches = {item["path"]: item["patch"] for item in result["files"]}
    assert "-VALUE = 1" in patches["src/app/existing.py"]
    assert "+VALUE = 2" in patches["src/app/existing.py"]
    assert "+NEW_VALUE = 3" in patches["src/app/new.py"]
    assert (repo / "src/app/existing.py").read_bytes() == original
    assert not (repo / "src/app/new.py").exists()
    assert git(repo, "status", "--porcelain") == ""


def test_diff_requires_trusted_checkout_and_exact_commit_object(tmp_path):
    repo, source_sha = make_repository(tmp_path)
    metadata, store, _builder = create_proposal(
        tmp_path,
        repo=repo,
        source_sha=source_sha,
        changes=(("src/app/existing.py", "modify", "VALUE = 7\n"),),
    )

    unavailable = ProposalDiffBuilder(store, {})
    with pytest.raises(ProposalDiffUnavailable, match="No trusted read-only checkout"):
        unavailable.build_diff(metadata["proposal_id"])

    stale_metadata, _stale_store, stale_builder = create_proposal(
        tmp_path / "stale",
        repo=repo,
        source_sha="c" * 40,
        changes=(("src/app/existing.py", "modify", "VALUE = 8\n"),),
    )
    with pytest.raises(ProposalDiffUnavailable, match="exact proposal source commit"):
        stale_builder.build_diff(stale_metadata["proposal_id"])


def test_create_and_modify_operations_must_match_pinned_tree_state(tmp_path):
    repo, source_sha = make_repository(tmp_path)
    create_existing, _store1, builder1 = create_proposal(
        tmp_path / "create-existing",
        repo=repo,
        source_sha=source_sha,
        changes=(("src/app/existing.py", "create", "NEW = 1\n"),),
    )
    with pytest.raises(ProposalDiffError, match="already exists"):
        builder1.build_diff(create_existing["proposal_id"])

    modify_missing, _store2, builder2 = create_proposal(
        tmp_path / "modify-missing",
        repo=repo,
        source_sha=source_sha,
        changes=(("src/app/missing.py", "modify", "NEW = 1\n"),),
    )
    with pytest.raises(ProposalDiffError, match="does not exist"):
        builder2.build_diff(modify_missing["proposal_id"])


def test_diff_blocks_symlinks_and_binary_source_blobs(tmp_path):
    repo, source_sha = make_repository(tmp_path)
    symlink, _store1, builder1 = create_proposal(
        tmp_path / "symlink",
        repo=repo,
        source_sha=source_sha,
        changes=(("src/app/symlink.py", "modify", "SAFE = True\n"),),
    )
    with pytest.raises(ProposalDiffError, match="symlinks and submodules"):
        builder1.build_diff(symlink["proposal_id"])

    binary, _store2, builder2 = create_proposal(
        tmp_path / "binary",
        repo=repo,
        source_sha=source_sha,
        changes=(("src/app/binary.py", "modify", "SAFE = True\n"),),
    )
    with pytest.raises(ProposalDiffError, match="non-UTF-8"):
        builder2.build_diff(binary["proposal_id"])


def test_diff_is_bounded_and_rejects_invalid_limits(tmp_path):
    repo, source_sha = make_repository(tmp_path)
    content = "VALUE = '" + "x" * 4096 + "'\n"
    metadata, _store, builder = create_proposal(
        tmp_path,
        repo=repo,
        source_sha=source_sha,
        changes=(("src/app/existing.py", "modify", content),),
    )
    preview = builder.build_diff(metadata["proposal_id"], max_bytes=128)
    assert preview["returned_bytes"] <= 128
    assert preview["truncated"] is True
    assert preview["files"][0]["truncated"] is True
    with pytest.raises(ProposalDiffError, match="max_bytes"):
        builder.build_diff(metadata["proposal_id"], max_bytes=65_537)


def test_git_environment_cannot_redirect_the_trusted_checkout(tmp_path, monkeypatch):
    repo, source_sha = make_repository(tmp_path)
    other_root = tmp_path / "other"
    other_root.mkdir()
    other_repo, _other_sha = make_repository(other_root)
    metadata, _store, builder = create_proposal(
        tmp_path,
        repo=repo,
        source_sha=source_sha,
        changes=(("src/app/existing.py", "modify", "VALUE = 9\n"),),
    )
    monkeypatch.setenv("GIT_DIR", str(other_repo / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(other_repo))

    result = builder.build_diff(metadata["proposal_id"])

    assert result["source_sha"] == source_sha
    assert "+VALUE = 9" in result["files"][0]["patch"]


def test_git_path_lookup_treats_glob_characters_as_literal_filename(tmp_path):
    repo, source_sha = make_repository(tmp_path)
    metadata, _store, builder = create_proposal(
        tmp_path,
        repo=repo,
        source_sha=source_sha,
        changes=(("src/app/wild[1].py", "modify", "WILDCARD = 2\n"),),
    )

    result = builder.build_diff(metadata["proposal_id"])

    assert result["files"][0]["path"] == "src/app/wild[1].py"
    assert "-WILDCARD = 1" in result["files"][0]["patch"]
    assert "+WILDCARD = 2" in result["files"][0]["patch"]


def test_diff_rejects_source_files_containing_nul_bytes(tmp_path):
    repo, source_sha = make_repository(tmp_path)
    metadata, _store, builder = create_proposal(
        tmp_path,
        repo=repo,
        source_sha=source_sha,
        changes=(("src/app/nul-byte-data.py", "modify", "SAFE = True\n"),),
    )

    with pytest.raises(ProposalDiffError, match="NUL bytes"):
        builder.build_diff(metadata["proposal_id"])


def test_diff_rejects_control_characters_in_patch_paths(tmp_path):
    repo, source_sha = make_repository(tmp_path)
    metadata, _store, builder = create_proposal(
        tmp_path,
        repo=repo,
        source_sha=source_sha,
        changes=(("src/app/bad\npath.py", "create", "SAFE = True\n"),),
    )

    with pytest.raises(ProposalDiffError, match="control characters"):
        builder.build_diff(metadata["proposal_id"])

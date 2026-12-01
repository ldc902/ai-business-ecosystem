from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from smoke_test_oci_sandbox import _source_revision  # noqa: E402


def _git(repository: Path, *arguments: str) -> str:
    completed = subprocess.run(
        ["git", *arguments],
        cwd=repository,
        check=True,
        capture_output=True,
        text=True,
    )
    return completed.stdout.strip()


@pytest.fixture
def clean_git_repository(tmp_path: Path) -> tuple[Path, str]:
    repository = tmp_path / "source"
    repository.mkdir()
    _git(repository, "init")
    _git(repository, "config", "user.name", "OCI Acceptance Tests")
    _git(repository, "config", "user.email", "oci-tests@example.invalid")
    (repository / "README.md").write_text("trusted source\n", encoding="utf-8")
    (repository / ".gitignore").write_text("*.egg-info/\n", encoding="utf-8")
    _git(repository, "add", "README.md", ".gitignore")
    _git(repository, "commit", "-m", "baseline")
    return repository, _git(repository, "rev-parse", "HEAD")


def test_source_revision_returns_clean_head_and_matches_ci_sha(
    clean_git_repository: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository, revision = clean_git_repository
    monkeypatch.setenv("GITHUB_SHA", revision)

    assert _source_revision(repository) == revision


def test_source_revision_rejects_modified_tracked_file(
    clean_git_repository: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository, _revision = clean_git_repository
    monkeypatch.delenv("GITHUB_SHA", raising=False)
    (repository / "README.md").write_text("modified source\n", encoding="utf-8")

    with pytest.raises(RuntimeError, match="source_tree_not_clean"):
        _source_revision(repository)


def test_source_revision_rejects_untracked_file(
    clean_git_repository: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository, _revision = clean_git_repository
    monkeypatch.delenv("GITHUB_SHA", raising=False)
    (repository / "untracked.py").write_text("UNTRACKED = True\n", encoding="utf-8")

    with pytest.raises(RuntimeError, match="source_tree_not_clean"):
        _source_revision(repository)


def test_source_revision_rejects_ci_commit_mismatch(
    clean_git_repository: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository, _revision = clean_git_repository
    monkeypatch.setenv("GITHUB_SHA", "a" * 40)

    with pytest.raises(RuntimeError, match="declared_source_sha_mismatch"):
        _source_revision(repository)


def test_source_revision_allows_ignored_generated_metadata(
    clean_git_repository: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository, revision = clean_git_repository
    monkeypatch.delenv("GITHUB_SHA", raising=False)
    generated = repository / "src" / "sample.egg-info"
    generated.mkdir(parents=True)
    (generated / "PKG-INFO").write_text("generated\n", encoding="utf-8")

    assert _source_revision(repository) == revision

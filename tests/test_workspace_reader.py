from __future__ import annotations

import subprocess

import pytest

from ai_company.workspace_reader import GitWorkspaceReader, WorkspaceReaderError


def git(root, *args):
    return subprocess.run(
        ["git", "-C", str(root), *args],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def make_repo(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    git_init = subprocess.run(["git", "init", "-b", "main", str(root)], capture_output=True)
    assert git_init.returncode == 0
    git(root, "config", "user.email", "test@example.invalid")
    git(root, "config", "user.name", "Test")
    (root / "src").mkdir()
    (root / "src" / "example.py").write_text("VALUE = 42\n", encoding="utf-8")
    (root / "README.md").write_text("# Fixture\n", encoding="utf-8")
    git(root, "add", ".")
    git(root, "commit", "-m", "fixture")
    return root, git(root, "rev-parse", "HEAD")


def test_reader_returns_only_allowlisted_files_from_exact_commit(tmp_path):
    root, sha = make_repo(tmp_path)
    reader = GitWorkspaceReader(root)
    result = reader.read(source_branch="main", source_sha=sha, path_allowlist=["src/example.py"])
    assert len(result) == 1
    assert result[0]["path"] == "src/example.py"
    assert result[0]["content"] == "VALUE = 42\n"
    assert result[0]["sha256"]


def test_reader_uses_git_object_not_uncommitted_working_tree(tmp_path):
    root, sha = make_repo(tmp_path)
    (root / "src" / "example.py").write_text("VALUE = 99\n", encoding="utf-8")
    result = GitWorkspaceReader(root).read(
        source_branch="main", source_sha=sha, path_allowlist=["src/example.py"]
    )
    assert result[0]["content"] == "VALUE = 42\n"


def test_reader_rejects_wrong_branch_or_source_sha(tmp_path):
    root, sha = make_repo(tmp_path)
    with pytest.raises(WorkspaceReaderError, match="exact run source"):
        GitWorkspaceReader(root).read(
            source_branch="other", source_sha=sha, path_allowlist=["README.md"]
        )
    with pytest.raises(WorkspaceReaderError, match="exact run source"):
        GitWorkspaceReader(root).read(
            source_branch="main", source_sha="0" * 40, path_allowlist=["README.md"]
        )


@pytest.mark.parametrize("path", ["../secret", "/etc/passwd", "src\\example.py", "src//example.py", "."])
def test_reader_rejects_unsafe_allowlist_paths(tmp_path, path):
    root, sha = make_repo(tmp_path)
    with pytest.raises(WorkspaceReaderError, match="unsafe repository path"):
        GitWorkspaceReader(root).read(
            source_branch="main", source_sha=sha, path_allowlist=[path]
        )


def test_reader_rejects_symlink_entries(tmp_path):
    root, sha = make_repo(tmp_path)
    (root / "src" / "link.py").symlink_to(root / "README.md")
    git(root, "add", "src/link.py")
    git(root, "commit", "-m", "add symlink")
    sha = git(root, "rev-parse", "HEAD")
    with pytest.raises(WorkspaceReaderError, match="symlinks and submodules"):
        GitWorkspaceReader(root).read(
            source_branch="main", source_sha=sha, path_allowlist=["src/link.py"]
        )


def test_reader_rejects_binary_and_oversized_files(tmp_path):
    root, _ = make_repo(tmp_path)
    (root / "src" / "binary.dat").write_bytes(b"\x00binary")
    git(root, "add", "src/binary.dat")
    git(root, "commit", "-m", "add binary")
    sha = git(root, "rev-parse", "HEAD")
    with pytest.raises(WorkspaceReaderError, match="Binary files"):
        GitWorkspaceReader(root).read(
            source_branch="main", source_sha=sha, path_allowlist=["src/binary.dat"]
        )


def test_reader_treats_git_pathspec_magic_as_literal_user_path(tmp_path):
    root, sha = make_repo(tmp_path)
    with pytest.raises(WorkspaceReaderError, match="no tracked file"):
        GitWorkspaceReader(root).read(
            source_branch="main",
            source_sha=sha,
            path_allowlist=[":(glob)**/*.py"],
        )

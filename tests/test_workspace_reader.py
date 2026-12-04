from __future__ import annotations

import subprocess
import threading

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


def test_reader_rejects_nul_containing_files(tmp_path):
    root, _ = make_repo(tmp_path)
    (root / "src" / "binary.dat").write_bytes(b"\x00binary")
    git(root, "add", "src/binary.dat")
    git(root, "commit", "-m", "add binary")
    sha = git(root, "rev-parse", "HEAD")
    with pytest.raises(WorkspaceReaderError, match="NUL-containing data"):
        GitWorkspaceReader(root).read(
            source_branch="main", source_sha=sha, path_allowlist=["src/binary.dat"]
        )


def test_reader_rejects_oversized_files(tmp_path):
    root, _ = make_repo(tmp_path)
    (root / "src" / "oversized.txt").write_text("x" * 8_193, encoding="utf-8")
    git(root, "add", "src/oversized.txt")
    git(root, "commit", "-m", "add oversized source file")
    sha = git(root, "rev-parse", "HEAD")

    with pytest.raises(WorkspaceReaderError, match="per-file byte limit"):
        GitWorkspaceReader(root).read(
            source_branch="main", source_sha=sha, path_allowlist=["src/oversized.txt"]
        )


def test_reader_rejects_workspace_total_byte_limit(tmp_path):
    root, _ = make_repo(tmp_path)
    paths = []
    for index in range(4):
        relative = f"src/part-{index}.txt"
        (root / relative).write_text("x" * 8_192, encoding="utf-8")
        paths.append(relative)
    git(root, "add", "src")
    git(root, "commit", "-m", "add source files exceeding aggregate limit")
    sha = git(root, "rev-parse", "HEAD")

    with pytest.raises(WorkspaceReaderError, match="total byte limit"):
        GitWorkspaceReader(root).read(
            source_branch="main", source_sha=sha, path_allowlist=paths
        )


def test_reader_rejects_workspace_file_count_limit(tmp_path):
    root, _ = make_repo(tmp_path)
    directory = root / "src" / "many"
    directory.mkdir()
    for index in range(13):
        (directory / f"part-{index}.txt").write_text("x\\n", encoding="utf-8")
    git(root, "add", "src/many")
    git(root, "commit", "-m", "add more files than workspace allows")
    sha = git(root, "rev-parse", "HEAD")

    with pytest.raises(WorkspaceReaderError, match="file-count limit"):
        GitWorkspaceReader(root).read(
            source_branch="main", source_sha=sha, path_allowlist=["src/many"]
        )


def test_reader_treats_git_pathspec_magic_as_literal_user_path(tmp_path):
    root, sha = make_repo(tmp_path)
    with pytest.raises(WorkspaceReaderError, match="no tracked file"):
        GitWorkspaceReader(root).read(
            source_branch="main",
            source_sha=sha,
            path_allowlist=[":(glob)**/*.py"],
        )

def test_git_output_limit_is_enforced_while_streaming(tmp_path, monkeypatch):
    class FakeStdout:
        def __init__(self):
            self.requested_sizes = []

        def read(self, size):
            self.requested_sizes.append(size)
            return b"x" * size

        def close(self):
            return None

    class FakeProcess:
        def __init__(self):
            self.stdout = FakeStdout()
            self.returncode = None
            self.killed = False
            self.finished = threading.Event()

        def kill(self):
            self.killed = True
            self.returncode = -9
            self.finished.set()

        def wait(self, timeout=None):
            if not self.finished.wait(timeout):
                raise subprocess.TimeoutExpired("git", timeout)
            return self.returncode

    process = FakeProcess()
    monkeypatch.setattr(
        "ai_company.bounded_git.subprocess.Popen",
        lambda *args, **kwargs: process,
    )

    with pytest.raises(WorkspaceReaderError, match="configured byte limit"):
        GitWorkspaceReader._run_git(tmp_path, "status", max_output=8)

    assert process.killed is True
    assert process.stdout.requested_sizes == [9]

def test_reader_rejects_invalid_utf8_files(tmp_path):
    root, _ = make_repo(tmp_path)
    (root / "src" / "invalid.txt").write_bytes(b"\xff\xfe")
    git(root, "add", "src/invalid.txt")
    git(root, "commit", "-m", "add invalid UTF-8 source")
    sha = git(root, "rev-parse", "HEAD")

    with pytest.raises(WorkspaceReaderError, match="Only UTF-8 source files"):
        GitWorkspaceReader(root).read(
            source_branch="main", source_sha=sha, path_allowlist=["src/invalid.txt"]
        )


def test_reader_rejects_submodule_entries(tmp_path):
    root, base_sha = make_repo(tmp_path)
    git(root, "update-index", "--add", "--cacheinfo", f"160000,{base_sha},src/submodule")
    git(root, "commit", "-m", "add submodule gitlink")
    sha = git(root, "rev-parse", "HEAD")

    with pytest.raises(WorkspaceReaderError, match="symlinks and submodules"):
        GitWorkspaceReader(root).read(
            source_branch="main", source_sha=sha, path_allowlist=["src"]
        )



def test_reader_returns_exact_line_excerpt_with_full_blob_provenance(tmp_path):
    import hashlib

    root, _ = make_repo(tmp_path)
    source = "".join(f"VALUE_{index} = {index}\\n" for index in range(1, 1200))
    target = root / "src" / "large.py"
    target.write_text(source, encoding="utf-8")
    git(root, "add", "src/large.py")
    git(root, "commit", "-m", "add large source file")
    sha = git(root, "rev-parse", "HEAD")

    # Working-tree edits must not affect the source-bound excerpt.
    target.write_text("UNCOMMITTED = True\\n", encoding="utf-8")

    result = GitWorkspaceReader(root).read(
        source_branch="main",
        source_sha=sha,
        path_allowlist=["src/large.py#L100-L102"],
    )

    expected_excerpt = "".join(source.splitlines(keepends=True)[99:102])
    assert len(result) == 1
    assert result[0]["path"] == "src/large.py"
    assert result[0]["content"] == expected_excerpt
    assert result[0]["line_start"] == 100
    assert result[0]["line_end"] == 102
    assert result[0]["source_blob_size_bytes"] == len(source.encode("utf-8"))
    assert result[0]["source_blob_sha256"] == hashlib.sha256(source.encode("utf-8")).hexdigest()
    assert result[0]["sha256"] == hashlib.sha256(expected_excerpt.encode("utf-8")).hexdigest()
    assert result[0]["size_bytes"] == len(expected_excerpt.encode("utf-8"))


def test_reader_rejects_line_range_for_directory_and_out_of_file_range(tmp_path):
    root, _ = make_repo(tmp_path)
    sha = git(root, "rev-parse", "HEAD")

    with pytest.raises(WorkspaceReaderError, match="one exact tracked file"):
        GitWorkspaceReader(root).read(
            source_branch="main", source_sha=sha, path_allowlist=["src#L1-L2"]
        )

    with pytest.raises(WorkspaceReaderError, match="outside the tracked file"):
        GitWorkspaceReader(root).read(
            source_branch="main", source_sha=sha, path_allowlist=["src/example.py#L1-L2"]
        )


def test_reader_rejects_line_excerpt_over_per_excerpt_limit(tmp_path):
    root, _ = make_repo(tmp_path)
    target = root / "src" / "long_line.py"
    target.write_text("x" * 8193, encoding="utf-8")
    git(root, "add", "src/long_line.py")
    git(root, "commit", "-m", "add oversized line")
    sha = git(root, "rev-parse", "HEAD")

    with pytest.raises(WorkspaceReaderError, match="8 KiB per-file limit"):
        GitWorkspaceReader(root).read(
            source_branch="main", source_sha=sha,
            path_allowlist=["src/long_line.py#L1-L1"],
        )


def test_reader_rejects_source_blob_over_ranged_read_safety_limit(tmp_path):
    root, _ = make_repo(tmp_path)
    target = root / "src" / "huge.py"
    target.write_text("x" * (256 * 1024 + 1), encoding="utf-8")
    git(root, "add", "src/huge.py")
    git(root, "commit", "-m", "add source above ranged-read blob limit")
    sha = git(root, "rev-parse", "HEAD")

    with pytest.raises(WorkspaceReaderError, match="256 KiB ranged-read safety limit"):
        GitWorkspaceReader(root).read(
            source_branch="main", source_sha=sha,
            path_allowlist=["src/huge.py#L1-L1"],
        )


def test_reader_aggregate_limit_counts_only_selected_line_excerpts(tmp_path):
    root, _ = make_repo(tmp_path)
    paths = []
    for index in range(4):
        relative = f"src/range-{index}.txt"
        (root / relative).write_text("x" * 8192, encoding="utf-8")
        paths.append(f"{relative}#L1-L1")
    git(root, "add", "src")
    git(root, "commit", "-m", "add bounded source range fixtures")
    sha = git(root, "rev-parse", "HEAD")

    with pytest.raises(WorkspaceReaderError, match="total byte limit"):
        GitWorkspaceReader(root).read(
            source_branch="main", source_sha=sha, path_allowlist=paths
        )


@pytest.mark.parametrize(
    "selector",
    [
        "src/example.py#L0-L10",
        "src/example.py#L10-L2",
        "src/example.py#L1-L501",
        "src/example.py#L1-L2-extra",
    ],
)
def test_reader_rejects_invalid_line_range_selectors(tmp_path, selector):
    root, sha = make_repo(tmp_path)
    with pytest.raises(WorkspaceReaderError, match="line-range selector|line range"):
        GitWorkspaceReader(root).read(
            source_branch="main", source_sha=sha, path_allowlist=[selector]
        )


def test_reader_line_ranges_follow_git_lf_numbering_not_unicode_separators(tmp_path):
    root, _ = make_repo(tmp_path)
    source = "FIRST\\u0085CONTINUATION\\nSECOND\\n"
    target = root / "src" / "unicode_separator.py"
    target.write_text(source, encoding="utf-8")
    git(root, "add", "src/unicode_separator.py")
    git(root, "commit", "-m", "add unicode separator fixture")
    sha = git(root, "rev-parse", "HEAD")

    result = GitWorkspaceReader(root).read(
        source_branch="main", source_sha=sha,
        path_allowlist=["src/unicode_separator.py#L1-L1"],
    )

    assert result[0]["content"] == "FIRST\\u0085CONTINUATION\\n"

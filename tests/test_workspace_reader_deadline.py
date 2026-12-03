from __future__ import annotations

import pytest

from ai_company.workspace_reader import GitWorkspaceReader, WorkspaceReaderError


def test_workspace_reader_stops_before_next_git_call_after_shared_deadline(tmp_path, monkeypatch):
    reader = GitWorkspaceReader(tmp_path)
    ticks = iter((10.0, 10.1, 10.15, 10.2, 10.25, 40.1))
    monkeypatch.setattr("ai_company.workspace_reader.monotonic", lambda: next(ticks))
    calls = []

    def fake_git(root, *args, **kwargs):
        calls.append(args)
        if args == ("rev-parse", "--verify", "HEAD"):
            return ("a" * 40).encode("ascii")
        if args == ("branch", "--show-current"):
            return b"main"
        pytest.fail("Git must not be called again after the shared deadline expires")

    monkeypatch.setattr(reader, "_run_git", fake_git)

    with pytest.raises(WorkspaceReaderError, match="total time limit"):
        reader.read(
            source_branch="main",
            source_sha="a" * 40,
            path_allowlist=["README.md"],
        )

    assert calls == [
        ("rev-parse", "--verify", "HEAD"),
        ("branch", "--show-current"),
    ]

def test_workspace_reader_rejects_git_result_returned_after_shared_deadline(tmp_path, monkeypatch):
    reader = GitWorkspaceReader(tmp_path)
    ticks = iter((10.0, 10.1, 40.1))
    monkeypatch.setattr("ai_company.workspace_reader.monotonic", lambda: next(ticks))
    calls = []

    def fake_git(root, *args, **kwargs):
        calls.append(args)
        return ("a" * 40).encode("ascii")

    monkeypatch.setattr(reader, "_run_git", fake_git)

    with pytest.raises(WorkspaceReaderError, match="total time limit"):
        reader.read(
            source_branch="main",
            source_sha="a" * 40,
            path_allowlist=["README.md"],
        )

    assert calls == [("rev-parse", "--verify", "HEAD")]

def test_workspace_reader_rejects_result_processing_after_shared_deadline(tmp_path, monkeypatch):
    reader = GitWorkspaceReader(tmp_path)
    ticks = iter((10.0, 10.1, 10.2, 10.3, 10.4, 10.5, 10.6, 10.7, 10.8, 10.9, 11.0, 40.1))
    monkeypatch.setattr("ai_company.workspace_reader.monotonic", lambda: next(ticks))
    blob_sha = "b" * 40

    def fake_git(root, *args, **kwargs):
        if args == ("rev-parse", "--verify", "HEAD"):
            return ("a" * 40).encode("ascii")
        if args == ("branch", "--show-current"):
            return b"main"
        if args[:1] == ("ls-tree",):
            return f"100644 blob {blob_sha}\tREADME.md\0".encode("ascii")
        if args[:2] == ("cat-file", "-s"):
            return b"2"
        if args[:2] == ("cat-file", "blob"):
            return b"ok"
        pytest.fail(f"Unexpected Git command: {args!r}")

    monkeypatch.setattr(reader, "_run_git", fake_git)

    with pytest.raises(WorkspaceReaderError, match="total time limit"):
        reader.read(
            source_branch="main",
            source_sha="a" * 40,
            path_allowlist=["README.md"],
        )




def test_workspace_reader_stops_before_next_git_call_after_shared_deadline(tmp_path, monkeypatch):
    reader = GitWorkspaceReader(tmp_path)
    ticks = iter((10.0, 10.1, 10.15, 10.2, 10.25, 40.1))
    monkeypatch.setattr("ai_company.workspace_reader.monotonic", lambda: next(ticks))
    calls = []

    def fake_git(root, *args, **kwargs):
        calls.append(args)
        if args == ("rev-parse", "--verify", "HEAD"):
            return ("a" * 40).encode("ascii")
        if args == ("branch", "--show-current"):
            return b"main"
        pytest.fail("Git must not be called again after the shared deadline expires")

    monkeypatch.setattr(reader, "_run_git", fake_git)

    with pytest.raises(WorkspaceReaderError, match="total time limit"):
        reader.read(
            source_branch="main",
            source_sha="a" * 40,
            path_allowlist=["README.md"],
        )

    assert calls == [
        ("rev-parse", "--verify", "HEAD"),
        ("branch", "--show-current"),
    ]

def test_workspace_reader_rejects_git_result_returned_after_shared_deadline(tmp_path, monkeypatch):
    reader = GitWorkspaceReader(tmp_path)
    ticks = iter((10.0, 10.1, 40.1))
    monkeypatch.setattr("ai_company.workspace_reader.monotonic", lambda: next(ticks))
    calls = []

    def fake_git(root, *args, **kwargs):
        calls.append(args)
        return ("a" * 40).encode("ascii")

    monkeypatch.setattr(reader, "_run_git", fake_git)

    with pytest.raises(WorkspaceReaderError, match="total time limit"):
        reader.read(
            source_branch="main",
            source_sha="a" * 40,
            path_allowlist=["README.md"],
        )

    assert calls == [("rev-parse", "--verify", "HEAD")]

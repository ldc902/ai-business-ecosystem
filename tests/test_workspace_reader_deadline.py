from __future__ import annotations

import pytest

from ai_company.workspace_reader import GitWorkspaceReader, WorkspaceReaderError


def test_workspace_reader_enforces_one_total_deadline_before_git_calls(tmp_path, monkeypatch):
    reader = GitWorkspaceReader(tmp_path)
    ticks = iter((10.0, 40.1))
    monkeypatch.setattr("ai_company.workspace_reader.monotonic", lambda: next(ticks))

    def unexpected_git_call(*args, **kwargs):
        pytest.fail("Git must not be started after the total read deadline expires")

    monkeypatch.setattr(reader, "_run_git", unexpected_git_call)

    with pytest.raises(WorkspaceReaderError, match="total time limit"):
        reader.read(
            source_branch="main",
            source_sha="a" * 40,
            path_allowlist=["README.md"],
        )

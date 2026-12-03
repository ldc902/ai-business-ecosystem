from __future__ import annotations

import os
import subprocess

import pytest

from ai_company.bounded_git import GitCommandTimeoutError, run_bounded_git


def test_bounded_git_closes_stdout_after_success(tmp_path, monkeypatch):
    class FakeStdout:
        def __init__(self):
            self.read_count = 0
            self.closed = False

        def read(self, size):
            self.read_count += 1
            return b"ok" if self.read_count == 1 else b""

        def close(self):
            self.closed = True

    class FakeProcess:
        def __init__(self):
            self.stdout = FakeStdout()
            self.returncode = 0

        def wait(self, timeout=None):
            return self.returncode

        def kill(self):
            self.returncode = -9

    process = FakeProcess()
    monkeypatch.setattr(
        "ai_company.bounded_git.subprocess.Popen",
        lambda *args, **kwargs: process,
    )

    assert run_bounded_git(tmp_path, ("version",), max_output=8) == b"ok"
    assert process.stdout.closed is True

def test_bounded_git_kills_process_when_command_timeout_expires(tmp_path, monkeypatch):
    class FakeStdout:
        def __init__(self):
            self.closed = False

        def read(self, size):
            return b""

        def close(self):
            self.closed = True

    class FakeProcess:
        def __init__(self):
            self.stdout = FakeStdout()
            self.returncode = None
            self.wait_calls = 0
            self.killed = False

        def wait(self, timeout=None):
            self.wait_calls += 1
            if self.wait_calls == 1:
                assert timeout == 0.25
                raise subprocess.TimeoutExpired("git", timeout)
            return self.returncode

        def kill(self):
            self.killed = True
            self.returncode = -9

    process = FakeProcess()
    monkeypatch.setattr(
        "ai_company.bounded_git.subprocess.Popen",
        lambda *args, **kwargs: process,
    )

    with pytest.raises(GitCommandTimeoutError):
        run_bounded_git(tmp_path, ("status",), max_output=8, timeout=0.25)

    assert process.killed is True
    assert process.stdout.closed is True

def test_bounded_git_isolates_repository_and_object_resolution_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_DIR", "redirected-repository")
    monkeypatch.setenv("GIT_WORK_TREE", "redirected-worktree")
    monkeypatch.setenv("GIT_OBJECT_DIRECTORY", "redirected-objects")
    monkeypatch.setenv("GIT_ALTERNATE_OBJECT_DIRECTORIES", "redirected-alternates")
    captured = {}

    class FakeStdout:
        def __init__(self):
            self.read_count = 0
            self.closed = False

        def read(self, size):
            self.read_count += 1
            return b"ok" if self.read_count == 1 else b""

        def close(self):
            self.closed = True

    class FakeProcess:
        def __init__(self):
            self.stdout = FakeStdout()
            self.returncode = 0

        def wait(self, timeout=None):
            return self.returncode

        def kill(self):
            self.returncode = -9

    process = FakeProcess()

    def fake_popen(argv, **kwargs):
        captured["argv"] = argv
        captured["env"] = kwargs["env"]
        return process

    monkeypatch.setattr("ai_company.bounded_git.subprocess.Popen", fake_popen)

    assert run_bounded_git(tmp_path, ("rev-parse", "--verify", "HEAD"), max_output=64) == b"ok"
    environment = captured["env"]
    assert not any(key.upper().startswith("GIT_DIR") for key in environment)
    assert "GIT_WORK_TREE" not in environment
    assert "GIT_OBJECT_DIRECTORY" not in environment
    assert "GIT_ALTERNATE_OBJECT_DIRECTORIES" not in environment
    assert environment["GIT_NO_REPLACE_OBJECTS"] == "1"
    assert environment["GIT_NO_LAZY_FETCH"] == "1"
    assert environment["GIT_OPTIONAL_LOCKS"] == "0"
    assert environment["GIT_CONFIG_NOSYSTEM"] == "1"
    assert environment["GIT_CONFIG_GLOBAL"] == os.devnull
    assert captured["argv"][:3] == ["git", "-C", str(tmp_path)]


from __future__ import annotations

from ai_company.bounded_git import run_bounded_git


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

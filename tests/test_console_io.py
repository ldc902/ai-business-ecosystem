from __future__ import annotations

import io

from ai_company.console_io import configure_utf8_stdio


class ReconfigurableStream:
    def __init__(self) -> None:
        self.encoding = "cp1252"
        self.errors = "strict"

    def reconfigure(self, *, encoding: str, errors: str) -> None:
        self.encoding = encoding
        self.errors = errors


def test_configures_utf8_for_stdout_and_stderr(monkeypatch) -> None:
    stdout = ReconfigurableStream()
    stderr = ReconfigurableStream()
    monkeypatch.setattr("sys.stdout", stdout)
    monkeypatch.setattr("sys.stderr", stderr)

    configure_utf8_stdio()

    assert stdout.encoding == "utf-8"
    assert stderr.encoding == "utf-8"


def test_supports_streams_without_reconfigure(monkeypatch) -> None:
    stdout = io.StringIO()
    stderr = io.StringIO()
    monkeypatch.setattr("sys.stdout", stdout)
    monkeypatch.setattr("sys.stderr", stderr)

    configure_utf8_stdio()

    assert stdout.getvalue() == ""
    assert stderr.getvalue() == ""

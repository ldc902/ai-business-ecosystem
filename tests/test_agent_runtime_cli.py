from __future__ import annotations

import asyncio
from argparse import Namespace
from types import SimpleNamespace

import httpx

from ai_company import agent_runtime_cli
from ai_company.agent_runtime_worker import AgentRuntimeWorkerSummary


def test_loopback_url_accepts_localhost_addresses():
    agent_runtime_cli._validate_loopback_url("http://127.0.0.1:8000")
    agent_runtime_cli._validate_loopback_url("http://localhost:8000/")
    agent_runtime_cli._validate_loopback_url("https://[::1]:8443")


def test_loopback_url_rejects_remote_hosts_and_url_credentials():
    for value in (
        "https://example.com",
        "http://192.0.2.10:8000",
        "http://user:password@127.0.0.1:8000",
        "http://127.0.0.1:8000/path",
        "http://127.0.0.1:8000/?token=secret",
        "file:///tmp/api",
    ):
        try:
            agent_runtime_cli._validate_loopback_url(value)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Remote or unsafe URL was accepted: {value}")


def test_cli_validates_remote_url_before_prompting_for_agent_token(monkeypatch, capsys):
    def unexpected_prompt(_prompt):
        raise AssertionError("Credential prompt must not occur for a remote URL.")

    monkeypatch.setattr(agent_runtime_cli, "_get_hidden_secret", unexpected_prompt)

    result = agent_runtime_cli.main(["--base-url", "https://example.com"])

    assert result == 2
    assert "loopback" in capsys.readouterr().err.lower()


def test_cli_validates_task_bounds_before_prompting_for_agent_token(monkeypatch, capsys):
    def unexpected_prompt(_prompt):
        raise AssertionError("Credential prompt must not occur for invalid bounds.")

    monkeypatch.setattr(agent_runtime_cli, "_get_hidden_secret", unexpected_prompt)

    result = agent_runtime_cli.main(["--max-tasks", "101"])

    assert result == 2
    assert "max-tasks" in capsys.readouterr().err


def test_cli_surfaces_only_sanitized_ollama_adapter_diagnostic(monkeypatch, capsys):
    from ai_company.ollama_adapter import OllamaAdapterError

    token = "aic_never-print-this-local-agent-token"
    fake_http = SimpleNamespace(
        base_url=SimpleNamespace(host="127.0.0.1", scheme="http"),
        get=lambda *_args, **_kwargs: None,
        post=lambda *_args, **_kwargs: None,
    )
    ollama_http = SimpleNamespace(
        base_url=httpx.URL("http://127.0.0.1:11434"),
        post=lambda *_args, **_kwargs: None,
    )

    class FakeAsyncClient:
        def __init__(self, **kwargs):
            self.base_url = kwargs["base_url"]

        async def __aenter__(self):
            return fake_http if self.base_url == "http://127.0.0.1:8000" else ollama_http

        async def __aexit__(self, *_args):
            return None

    class FailingWorker:
        def __init__(self, *_args, **_kwargs):
            pass

        async def run(self):
            raise OllamaAdapterError("Ollama returned an empty assistant response.")

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)
    monkeypatch.setattr(agent_runtime_cli, "AgentRuntimeClient", lambda *_args, **_kwargs: object())
    monkeypatch.setattr(agent_runtime_cli, "LocalMockAgentWorker", FailingWorker)

    result = asyncio.run(
        agent_runtime_cli._run(
            Namespace(
                base_url="http://127.0.0.1:8000",
                ollama_url="http://127.0.0.1:11434",
                max_output_tokens=512,
                agent_id="implementer",
                max_tasks=1,
                max_idle_polls=1,
                poll_interval_seconds=0.1,
            ),
            token,
        )
    )

    output = capsys.readouterr()
    assert result == 1
    assert "Ollama returned an empty assistant response." in output.err
    assert token not in output.out + output.err


def test_cli_runs_bounded_worker_and_never_prints_agent_token(monkeypatch, capsys):
    token = "aic_never-print-this-local-agent-token"
    fake_http = SimpleNamespace(
        base_url=SimpleNamespace(host="127.0.0.1", scheme="http"),
        get=lambda *_args, **_kwargs: None,
        post=lambda *_args, **_kwargs: None,
    )

    ollama_http = SimpleNamespace(
        base_url=httpx.URL("http://127.0.0.1:11434"),
        post=lambda *_args, **_kwargs: None,
    )

    class FakeAsyncClient:
        def __init__(self, **kwargs):
            assert kwargs["base_url"] in {"http://127.0.0.1:8000", "http://127.0.0.1:11434"}
            assert kwargs["follow_redirects"] is False
            assert kwargs["trust_env"] is False
            self.base_url = kwargs["base_url"]

        async def __aenter__(self):
            return fake_http if self.base_url == "http://127.0.0.1:8000" else ollama_http

        async def __aexit__(self, *_args):
            return None

    runtime = object()

    def build_runtime(http_client, **kwargs):
        assert http_client is fake_http
        assert kwargs["bearer_token"] == token
        assert kwargs["agent_id"] == "implementer"
        return runtime

    captured = {}

    class FakeWorker:
        def __init__(self, runtime_client, **kwargs):
            assert runtime_client is runtime
            captured.update(kwargs)

        async def run(self):
            return AgentRuntimeWorkerSummary(
                tasks_processed=1,
                idle_polls=0,
                outcomes=(
                    {
                        "run_id": "run-123",
                        "status": "awaiting_review",
                        "message_id": "message-123",
                        "resumed": False,
                    },
                ),
            )

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)
    monkeypatch.setattr(agent_runtime_cli, "AgentRuntimeClient", build_runtime)
    monkeypatch.setattr(agent_runtime_cli, "LocalMockAgentWorker", FakeWorker)

    result = asyncio.run(
        agent_runtime_cli._run(
            Namespace(
                base_url="http://127.0.0.1:8000",
                ollama_url="http://127.0.0.1:11434",
                max_output_tokens=512,
                agent_id="implementer",
                max_tasks=2,
                max_idle_polls=4,
                poll_interval_seconds=0.5,
            ),
            token,
        )
    )

    output = capsys.readouterr().out
    assert result == 0
    assert "Tasks handed to review: 1" in output
    assert "Simulated only: True" in output
    assert "Provider dispatch enabled: False" in output
    assert "Code execution enabled: False" in output
    assert token not in output
    assert captured == {
        "max_tasks": 2,
        "max_idle_polls": 4,
        "poll_interval_seconds": 0.5,
    }

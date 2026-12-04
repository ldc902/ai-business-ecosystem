from __future__ import annotations

import asyncio
from argparse import Namespace
from types import SimpleNamespace

import httpx

from ai_company import agent_review_cli
from ai_company.agent_review_worker import AgentReviewWorkerSummary


def test_reviewer_cli_rejects_remote_url_before_token_prompt(monkeypatch, capsys):
    def unexpected_prompt(_prompt):
        raise AssertionError("Reviewer credential must not be requested for a remote host.")

    monkeypatch.setattr(agent_review_cli, "_get_hidden_secret", unexpected_prompt)

    result = agent_review_cli.main(["--base-url", "https://example.com"])

    assert result == 2
    assert "loopback" in capsys.readouterr().err.lower()


def test_reviewer_cli_rejects_invalid_review_limits_before_token_prompt(monkeypatch, capsys):
    def unexpected_prompt(_prompt):
        raise AssertionError("Reviewer credential must not be requested for invalid limits.")

    monkeypatch.setattr(agent_review_cli, "_get_hidden_secret", unexpected_prompt)

    result = agent_review_cli.main(["--max-reviews", "101"])

    assert result == 2
    assert "max-reviews" in capsys.readouterr().err


def test_reviewer_cli_runs_bounded_worker_without_printing_token(monkeypatch, capsys):
    token = "aic_reviewer-token-never-print-this"
    fake_http = SimpleNamespace(
        base_url=SimpleNamespace(host="127.0.0.1", scheme="http"),
        get=lambda *_args, **_kwargs: None,
        post=lambda *_args, **_kwargs: None,
    )

    class FakeAsyncClient:
        def __init__(self, **kwargs):
            assert kwargs["base_url"] == "http://127.0.0.1:8000"
            assert kwargs["follow_redirects"] is False
            assert kwargs["trust_env"] is False

        async def __aenter__(self):
            return fake_http

        async def __aexit__(self, *_args):
            return None

    reviewer_client = object()

    def build_reviewer(http_client, **kwargs):
        assert http_client is fake_http
        assert kwargs["bearer_token"] == token
        return reviewer_client

    captured = {}

    class FakeWorker:
        def __init__(self, review_client, **kwargs):
            assert review_client is reviewer_client
            captured.update(kwargs)

        async def run(self):
            return AgentReviewWorkerSummary(
                reviews_recorded=1,
                idle_polls=0,
                outcomes=(
                    {
                        "run_id": "run-456",
                        "review_message_id": "review-456",
                        "source_message_id": "task-456",
                        "verdict": "blocked",
                        "findings_count": 3,
                    },
                ),
            )

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)
    monkeypatch.setattr(agent_review_cli, "AgentReviewClient", build_reviewer)
    monkeypatch.setattr(agent_review_cli, "LocalAgentReviewWorker", FakeWorker)

    result = asyncio.run(
        agent_review_cli._run(
            Namespace(
                base_url="http://127.0.0.1:8000",
                max_reviews=2,
                max_idle_polls=4,
                poll_interval_seconds=0.5,
            ),
            token,
        )
    )

    output = capsys.readouterr().out
    assert result == 0
    assert "Reviews recorded: 1" in output
    assert "Verdict: blocked" in output
    assert "Approval enabled: False" in output
    assert "Code execution enabled: False" in output
    assert token not in output
    assert captured == {
        "max_reviews": 2,
        "max_idle_polls": 4,
        "poll_interval_seconds": 0.5,
    }


def test_reviewer_cli_rejects_remote_semantic_ollama_url_before_token_prompt(monkeypatch, capsys):
    def unexpected_prompt(_prompt):
        raise AssertionError("Reviewer credential must not be requested for a remote semantic model URL.")

    monkeypatch.setattr(agent_review_cli, "_get_hidden_secret", unexpected_prompt)

    result = agent_review_cli.main([
        "--semantic-model",
        "llama3.1:8b",
        "--ollama-url",
        "https://example.com",
    ])

    assert result == 2
    assert "loopback" in capsys.readouterr().err.lower()



  
def test_reviewer_cli_rejects_out_of_range_semantic_timeout_before_token_prompt(monkeypatch, capsys):
    def unexpected_prompt(_prompt):
        raise AssertionError("Reviewer credential must not be requested for an invalid semantic timeout.")

    monkeypatch.setattr(agent_review_cli, "_get_hidden_secret", unexpected_prompt)

    result = agent_review_cli.main(["--semantic-timeout-seconds", "301"])

    assert result == 2
    assert "--semantic-timeout-seconds must be between 30 and 300" in capsys.readouterr().err


def test_reviewer_cli_applies_configured_semantic_timeout(monkeypatch, capsys):
    token = "aic_reviewer-timeout-test-credential"
    api_http = SimpleNamespace(
        base_url=httpx.URL("http://127.0.0.1:8000"),
        get=lambda *_args, **_kwargs: None,
        post=lambda *_args, **_kwargs: None,
    )
    ollama_http = SimpleNamespace(
        base_url=httpx.URL("http://127.0.0.1:11434"),
        get=lambda *_args, **_kwargs: None,
        post=lambda *_args, **_kwargs: None,
    )
    client_options = []

    class FakeAsyncClient:
        def __init__(self, **kwargs):
            client_options.append(kwargs)
            self.client = api_http if kwargs["base_url"] == "http://127.0.0.1:8000" else ollama_http

        async def __aenter__(self):
            return self.client

        async def __aexit__(self, *_args):
            return None

    class FakeWorker:
        def __init__(self, review_client, **_kwargs):
            assert review_client.semantic_assessor is not None
            assert review_client.semantic_assessor.model_name == "gemma3:4b"
            assert review_client.semantic_assessor.http_client is ollama_http

        async def run(self):
            return AgentReviewWorkerSummary(
                reviews_recorded=1,
                idle_polls=0,
                outcomes=(
                    {
                        "run_id": "run-timeout",
                        "review_message_id": "review-timeout",
                        "source_message_id": "task-timeout",
                        "verdict": "blocked",
                        "findings_count": 1,
                    },
                ),
            )

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)
    monkeypatch.setattr(agent_review_cli, "LocalAgentReviewWorker", FakeWorker)

    result = asyncio.run(
        agent_review_cli._run(
            Namespace(
                base_url="http://127.0.0.1:8000",
                semantic_model="gemma3:4b",
                ollama_url="http://127.0.0.1:11434",
                semantic_timeout_seconds=123.0,
                max_reviews=1,
                max_idle_polls=1,
                poll_interval_seconds=0.1,
            ),
            token,
        )
    )

    assert result == 0
    assert len(client_options) == 2
    assert client_options[0]["timeout"].read == 15.0
    assert client_options[1]["timeout"].read == 123.0
    assert client_options[1]["timeout"].connect == 5.0
    assert client_options[1]["follow_redirects"] is False
    assert client_options[1]["trust_env"] is False
    assert "Verdict: blocked" in capsys.readouterr().out


def test_reviewer_cli_rejects_invalid_validation_run_id_before_token_prompt(monkeypatch, capsys):
    def unexpected_prompt(_prompt):
        raise AssertionError("Reviewer credential must not be requested for an invalid validation run ID.")

    monkeypatch.setattr(agent_review_cli, "_get_hidden_secret", unexpected_prompt)

    result = agent_review_cli.main(["--validation-run-id", "../outside"])

    assert result == 2
    assert "canonical UUID" in capsys.readouterr().err


def test_reviewer_cli_requires_one_review_when_validation_bundle_is_supplied(monkeypatch, capsys):
    def unexpected_prompt(_prompt):
        raise AssertionError("Reviewer credential must not be requested for an ambiguous evidence scope.")

    monkeypatch.setattr(agent_review_cli, "_get_hidden_secret", unexpected_prompt)

    result = agent_review_cli.main([
        "--max-reviews", "2",
        "--validation-run-id", "1d4f4f80-9e1d-4f30-8c2a-0f2f4f80a501",
    ])

    assert result == 2
    assert "--max-reviews must be 1" in capsys.readouterr().err

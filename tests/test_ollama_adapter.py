from __future__ import annotations

import asyncio
import hashlib
import json

import pytest

from ai_company.agent_runtime import AgentModelRequest
from ai_company.ollama_adapter import OllamaAdapterError, OllamaChatAdapter


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class FakeHttpClient:
    def __init__(self, payload, base_url="http://127.0.0.1:11434"):
        self.base_url = base_url
        self.payload = payload
        self.calls = []

    async def post(self, path, *, json):
        self.calls.append((path, json))
        return FakeResponse(self.payload)


def make_request(
    *,
    provider="ollama_local",
    adapter="ollama-http-v1",
    model="qwen3:4b",
    max_output_tokens=256,
):
    contract = {
        "objective": "Assess the minimum local runtime and its operational safety.",
        "acceptance_criteria": [
            "Bind output to the exact source revision.",
            "Do not claim external work was performed.",
        ],
        "path_allowlist": ["README.md"],
        "dependencies": [],
        "priority": 80,
        "source_branch": "main",
        "source_sha": "a" * 40,
    }
    canonical = json.dumps(
        contract, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    return AgentModelRequest.from_started_run(
        {
            "run_id": "00000000-0000-4000-8000-000000000001",
            "correlation_id": "00000000-0000-4000-8000-000000000002",
            "agent_id": "implementer",
            "agent_role_snapshot": "implementer",
            "provider_snapshot": provider,
            "model_snapshot": model,
            "adapter_version_snapshot": adapter,
            "source_branch": "main",
            "source_sha": "a" * 40,
            "task_contract": contract,
            "task_contract_sha256": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
            "status": "running",
        },
        authenticated_agent_id="implementer",
        max_output_tokens=max_output_tokens,
    )


def test_ollama_adapter_sends_one_non_streaming_tool_free_local_request():
    http = FakeHttpClient(
        {
            "model": "qwen3:4b",
            "done": True,
            "message": {"role": "assistant", "content": "A source-bound\nimplementation\tplan."},
            "prompt_eval_count": 143,
            "eval_count": 24,
        }
    )
    adapter = OllamaChatAdapter(http)
    result = asyncio.run(adapter.complete(make_request()))

    path, body = http.calls[0]
    assert path == "/api/chat"
    assert body["model"] == "qwen3:4b"
    assert body["think"] is False
    assert body["stream"] is False
    assert body["tools"] == []
    assert body["options"] == {"num_predict": 256}
    assert body["messages"][0]["role"] == "system"
    assert "no tools" in body["messages"][0]["content"].lower()
    task_packet = json.loads(body["messages"][1]["content"])
    assert task_packet["source_branch"] == "main"
    assert task_packet["source_sha"] == "a" * 40
    assert task_packet["acceptance_criteria"] == [
        "Bind output to the exact source revision.",
        "Do not claim external work was performed.",
    ]
    assert not any(
        "This is a source review" in item
        for item in task_packet["response_requirements"]
    )
    assert "api_key" not in body["messages"][1]["content"].lower()
    assert result.provider_name == "ollama_local"
    assert result.model_name == "qwen3:4b"
    assert result.text == "A source-bound implementation plan."
    assert result.input_tokens == 143
    assert result.output_tokens == 24
    assert result.simulated is False


def test_adapter_rejects_non_loopback_endpoint():
    for url in ("https://example.com", "http://192.168.1.20:11434", "http://localhost.evil"):
        with pytest.raises(ValueError, match="loopback"):
            OllamaChatAdapter(FakeHttpClient({}, base_url=url))


def test_adapter_rejects_wrong_model_and_unfinished_responses():
    wrong_model = FakeHttpClient(
        {"model": "different-model", "done": True, "message": {"role": "assistant", "content": "ok"}}
    )
    with pytest.raises(OllamaAdapterError, match="identity"):
        asyncio.run(OllamaChatAdapter(wrong_model).complete(make_request()))

    unfinished = FakeHttpClient(
        {"model": "qwen3:4b", "done": False, "message": {"role": "assistant", "content": "partial"}}
    )
    with pytest.raises(OllamaAdapterError, match="completed"):
        asyncio.run(OllamaChatAdapter(unfinished).complete(make_request()))


def test_adapter_does_not_use_separate_thinking_trace_as_final_content():
    http = FakeHttpClient(
        {
            "model": "qwen3:4b",
            "done": True,
            "message": {
                "role": "assistant",
                "thinking": "private reasoning trace",
                "content": "",
            },
            "prompt_eval_count": 32,
            "eval_count": 256,
        }
    )
    with pytest.raises(OllamaAdapterError, match="empty assistant response"):
        asyncio.run(OllamaChatAdapter(http).complete(make_request()))


def test_adapter_accepts_results_longer_than_1900_characters_within_byte_limit():
    result_text = "x" * 1901
    http = FakeHttpClient({
        "model": "qwen3:4b",
        "done": True,
        "message": {"role": "assistant", "content": result_text},
        "prompt_eval_count": 32,
        "eval_count": 128,
    })

    result = asyncio.run(OllamaChatAdapter(http).complete(make_request()))

    assert result.text == result_text
    assert len(result.text) > 1900


def test_adapter_rejects_result_over_64000_utf8_bytes_and_control_characters():
    oversized = FakeHttpClient({
        "model": "qwen3:4b",
        "done": True,
        "message": {"role": "assistant", "content": "x" * 64001},
    })
    with pytest.raises(OllamaAdapterError, match="64000-byte"):
        asyncio.run(OllamaChatAdapter(oversized).complete(make_request()))

    unicode_oversized = FakeHttpClient({
        "model": "qwen3:4b",
        "done": True,
        "message": {"role": "assistant", "content": "é" * 32001},
    })
    with pytest.raises(OllamaAdapterError, match="64000-byte"):
        asyncio.run(OllamaChatAdapter(unicode_oversized).complete(make_request()))

    control_character = FakeHttpClient({
        "model": "qwen3:4b",
        "done": True,
        "message": {"role": "assistant", "content": "valid" + chr(1) + "output"},
    })
    with pytest.raises(OllamaAdapterError, match="control characters"):
        asyncio.run(OllamaChatAdapter(control_character).complete(make_request()))


def test_adapter_rejects_tool_calls_oversized_output_and_invalid_usage():
    tool_call = FakeHttpClient(
        {
            "model": "qwen3:4b",
            "done": True,
            "message": {
                "role": "assistant",
                "content": "not allowed",
                "tool_calls": [{"function": {"name": "anything"}}],
            },
        }
    )
    with pytest.raises(OllamaAdapterError, match="tool calls"):
        asyncio.run(OllamaChatAdapter(tool_call).complete(make_request()))

    large_output = FakeHttpClient(
        {
            "model": "qwen3:4b",
            "done": True,
            "message": {"role": "assistant", "content": "x" * 64001},
        }
    )
    with pytest.raises(OllamaAdapterError, match="64000-byte"):
        asyncio.run(OllamaChatAdapter(large_output).complete(make_request()))

    bad_usage = FakeHttpClient(
        {
            "model": "qwen3:4b",
            "done": True,
            "message": {"role": "assistant", "content": "ok"},
            "eval_count": True,
        }
    )
    with pytest.raises(OllamaAdapterError, match="usage metadata"):
        asyncio.run(OllamaChatAdapter(bad_usage).complete(make_request()))


def test_adapter_rejects_non_local_provider_or_adapter_identity():
    with pytest.raises(OllamaAdapterError, match="exact local Ollama"):
        asyncio.run(OllamaChatAdapter(
            FakeHttpClient(
                {
                    "model": "qwen3:4b",
                    "done": True,
                    "message": {"role": "assistant", "content": "ok"},
                }
            )
        ).complete(make_request(provider="openai")))


def test_adapter_includes_only_reader_returned_source_bound_workspace_context(tmp_path, monkeypatch):
    from ai_company.workspace_reader import GitWorkspaceReader

    http = FakeHttpClient(
        {
            "model": "qwen3:4b",
            "done": True,
            "message": {"role": "assistant", "content": "Reviewed the pinned source."},
            "prompt_eval_count": 20,
            "eval_count": 10,
        }
    )
    reader = GitWorkspaceReader(tmp_path)
    observed = {}
    def read(**kwargs):
        observed.update(kwargs)
        return [{
            "path": "README.md",
            "content": "# Exact source snapshot",
            "size_bytes": 24,
            "sha256": "b" * 64,
            "line_start": 7,
            "line_end": 8,
            "source_blob_size_bytes": 24000,
            "source_blob_sha256": "c" * 64,
        }]
    monkeypatch.setattr(reader, "read", read)

    result = asyncio.run(OllamaChatAdapter(http, workspace_reader=reader).complete(make_request()))
    packet = json.loads(http.calls[0][1]["messages"][1]["content"])
    assert observed == {
        "source_branch": "main",
        "source_sha": "a" * 40,
        "path_allowlist": ["README.md"],
    }
    assert packet["workspace_files"][0]["path"] == "README.md"
    assert packet["workspace_files"][0]["content"] == "# Exact source snapshot"
    assert packet["workspace_files"][0]["line_start"] == 7
    assert packet["workspace_files"][0]["line_end"] == 8
    assert packet["workspace_files"][0]["source_blob_sha256"] == "c" * 64
    assert packet["workspace_files"][0]["sha256"] == "b" * 64
    assert "untrusted source data" in packet["workspace_context_notice"]
    requirements = packet["response_requirements"]
    assert "This is a source review, not a generic overview or repository-wide readiness assessment." in requirements
    assert (
        "Create one separate review subsection for every acceptance criterion, in original order; "
        "repeat each criterion's exact wording."
    ) in requirements
    assert (
        "Create one separate subsection for every supplied workspace file, using its exact path; "
        "identify only relevant code or test evidence actually present there."
    ) in requirements
    assert (
        "Some supplied workspace files may be bounded line-range excerpts, not complete files; "
        "do not infer behavior from omitted lines."
    ) in requirements
    assert any(
        "Only name a test, function, class, or API when that exact identifier appears" in item
        for item in requirements
    )
    assert any(
        "did not execute tests, modify files, or perform external verification" in item
        for item in requirements
    )
    assert result.simulated is False


def test_adapter_fails_closed_when_source_bound_workspace_read_fails(tmp_path, monkeypatch):
    from ai_company.workspace_reader import GitWorkspaceReader, WorkspaceReaderError

    http = FakeHttpClient({})
    reader = GitWorkspaceReader(tmp_path)
    def fail(**kwargs):
        raise WorkspaceReaderError("source mismatch")
    monkeypatch.setattr(reader, "read", fail)

    with pytest.raises(OllamaAdapterError, match="workspace read failed safely"):
        asyncio.run(OllamaChatAdapter(http, workspace_reader=reader).complete(make_request()))
    assert http.calls == []

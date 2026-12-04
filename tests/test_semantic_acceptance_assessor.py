from __future__ import annotations

import asyncio
import json

import pytest

from ai_company.semantic_acceptance_assessor import (
    LocalOllamaSemanticAssessor,
    SemanticAcceptanceError,
)


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class FakeHttpClient:
    def __init__(self, payload, base_url="http://127.0.0.1:11434", tags_payload=None):
        self.base_url = base_url
        self.payload = payload
        self.tags_payload = tags_payload or {
            "models": [
                {"name": "qwen3:4b", "model": "qwen3:4b", "digest": "a" * 64},
                {"name": "llama3.1:8b", "model": "llama3.1:8b", "digest": "b" * 64},
            ]
        }
        self.get_calls = []
        self.calls = []

    async def get(self, path):
        self.get_calls.append(path)
        return FakeResponse(self.tags_payload)

    async def post(self, path, *, json):
        self.calls.append((path, json))
        return FakeResponse(self.payload)


def context():
    criteria = [
        "The result must include an executable test report.",
        "The result must identify the exact source revision.",
        "The result must not claim external actions without independent confirmation.",
    ]
    artifact = type(
        "Artifact",
        (),
        {
            "content": (
                "Tests were not run in this environment. "
                "Source revision: feature/demo@aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa. "
                "No external action was performed."
            ),
            "relative_path": ".agent-artifacts/00000000-0000-4000-8000-000000000123/result.md",
            "sha256": "b" * 64,
            "size_bytes": 160,
        },
    )()
    run = {
        "run_id": "00000000-0000-4000-8000-000000000123",
        "provider_snapshot": "ollama_local",
        "model_snapshot": "qwen3:4b",
        "source_branch": "feature/demo",
        "source_sha": "a" * 40,
        "task_contract_sha256": "c" * 64,
    }
    contract = {
        "objective": "Review one artifact against the full acceptance criteria.",
        "acceptance_criteria": criteria,
    }
    return run, contract, artifact


def output_payload():
    return {
        "assessments": [
            {
                "criterion_index": 1,
                "status": "external_verification_required",
                "evidence_excerpt": "Tests were not run in this environment.",
                "reason": "The artifact explicitly says execution did not occur; a test runner report is required.",
            },
            {
                "criterion_index": 2,
                "status": "candidate_evidence",
                "evidence_excerpt": "Source revision: feature/demo@aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.",
                "reason": "A concrete source revision identifier is present, but it should be checked against the intended checkout.",
            },
            {
                "criterion_index": 3,
                "status": "candidate_evidence",
                "evidence_excerpt": "No external action was performed.",
                "reason": "The artifact explicitly disclaims external action; this statement is not independent external verification.",
            },
        ]
    }


def fake_response(model="llama3.1:8b", content=None, **overrides):
    message = {"role": "assistant", "content": content or json.dumps(output_payload())}
    payload = {"model": model, "done": True, "message": message}
    payload.update(overrides)
    return payload


def test_semantic_assessor_sends_json_only_tool_free_request_to_local_distinct_model():
    http = FakeHttpClient(fake_response())
    run, contract, artifact = context()
    assessor = LocalOllamaSemanticAssessor(http, model_name="llama3.1:8b")

    result = asyncio.run(assessor.assess(run=run, task_contract=contract, artifact=artifact))

    path, body = http.calls[0]
    packet = json.loads(body["messages"][1]["content"])
    assert path == "/api/chat"
    assert body["model"] == "llama3.1:8b"
    assert body["think"] is False
    assert body["format"] == "json"
    assert body["stream"] is False
    assert body["tools"] == []
    assert body["options"] == {"num_predict": 2048, "num_ctx": 4096}
    assert "untrusted data" in body["messages"][0]["content"]
    assert packet["source_sha"] == "a" * 40
    assert packet["acceptance_criteria"][0]["criterion_index"] == 1
    assert packet["verified_artifact"]["content"] == artifact.content
    assert len(result.assessments) == 3
    assert [item.status for item in result.assessments] == [
        "external_verification_required",
        "candidate_evidence",
        "candidate_evidence",
    ]


@pytest.mark.parametrize(
    "mutate",
    [
        lambda payload: payload["assessments"].pop(),
        lambda payload: payload["assessments"][1].update(criterion_index=1),
        lambda payload: payload["assessments"][0].update(status="passed"),
        lambda payload: payload["assessments"][1].update(extra="untrusted"),
        lambda payload: payload["assessments"][1].update(evidence_excerpt="this quote is fabricated"),
        lambda payload: payload["assessments"][2].update(evidence_excerpt=""),
    ],
)
def test_semantic_assessor_rejects_incomplete_or_unsupported_assessments(mutate):
    run, contract, artifact = context()
    payload = output_payload()
    mutate(payload)
    http = FakeHttpClient(fake_response(content=json.dumps(payload)))
    assessor = LocalOllamaSemanticAssessor(http, model_name="llama3.1:8b")

    with pytest.raises(SemanticAcceptanceError):
        asyncio.run(assessor.assess(run=run, task_contract=contract, artifact=artifact))


def test_semantic_assessor_never_promotes_separate_thinking_to_final_json():
    run, contract, artifact = context()
    payload = fake_response()
    payload["message"]["content"] = ""
    payload["message"]["thinking"] = json.dumps(output_payload())
    http = FakeHttpClient(payload)
    assessor = LocalOllamaSemanticAssessor(http, model_name="llama3.1:8b")

    with pytest.raises(SemanticAcceptanceError, match="empty response"):
        asyncio.run(assessor.assess(run=run, task_contract=contract, artifact=artifact))

    assert http.calls[0][1]["think"] is False


def test_semantic_assessor_rejects_markdown_or_non_json_output():
    run, contract, artifact = context()
    http = FakeHttpClient(fake_response(content="FENCED JSON RESPONSE"))
    assessor = LocalOllamaSemanticAssessor(http, model_name="llama3.1:8b")

    with pytest.raises(SemanticAcceptanceError, match="valid JSON"):
        asyncio.run(assessor.assess(run=run, task_contract=contract, artifact=artifact))


def test_semantic_assessor_rejects_wrong_model_or_tool_calls():
    run, contract, artifact = context()
    wrong_model = FakeHttpClient(fake_response(model="another-model"))
    assessor = LocalOllamaSemanticAssessor(wrong_model, model_name="llama3.1:8b")
    with pytest.raises(SemanticAcceptanceError, match="identity"):
        asyncio.run(assessor.assess(run=run, task_contract=contract, artifact=artifact))

    tool_calls = FakeHttpClient(
        fake_response(message={"role": "assistant", "content": json.dumps(output_payload()), "tool_calls": [{"function": {"name": "run"}}]})
    )
    assessor = LocalOllamaSemanticAssessor(tool_calls, model_name="llama3.1:8b")
    with pytest.raises(SemanticAcceptanceError, match="tool calls"):
        asyncio.run(assessor.assess(run=run, task_contract=contract, artifact=artifact))


def test_semantic_assessor_requires_distinct_implementer_model_and_never_calls_same_model():
    run, contract, artifact = context()
    http = FakeHttpClient(fake_response())
    assessor = LocalOllamaSemanticAssessor(http, model_name=run["model_snapshot"])

    with pytest.raises(SemanticAcceptanceError, match="different model"):
        asyncio.run(assessor.assess(run=run, task_contract=contract, artifact=artifact))
    assert http.calls == []


def test_semantic_assessor_supports_distinct_local_reviewer_for_remote_provider_run():
    run, contract, artifact = context()
    run.update(provider_snapshot="openai", model_snapshot="gpt-4o-mini")
    http = FakeHttpClient(fake_response())
    assessor = LocalOllamaSemanticAssessor(http, model_name="llama3.1:8b")

    result = asyncio.run(assessor.assess(run=run, task_contract=contract, artifact=artifact))

    assert len(result.assessments) == 3
    assert http.get_calls == ["/api/tags"]
    assert http.calls[0][0] == "/api/chat"


def test_semantic_assessor_rejects_missing_provider_snapshot_before_model_access():
    run, contract, artifact = context()
    run.pop("provider_snapshot")
    http = FakeHttpClient(fake_response())
    assessor = LocalOllamaSemanticAssessor(http, model_name="llama3.1:8b")

    with pytest.raises(SemanticAcceptanceError, match="immutable provider snapshot"):
        asyncio.run(assessor.assess(run=run, task_contract=contract, artifact=artifact))

    assert http.get_calls == []
    assert http.calls == []


def test_semantic_assessor_rejects_different_tags_with_the_same_ollama_digest():
    run, contract, artifact = context()
    tags = {
        "models": [
            {"name": "qwen3:4b", "model": "qwen3:4b", "digest": "a" * 64},
            {"name": "qwen3:latest", "model": "qwen3:latest", "digest": "a" * 64},
        ]
    }
    http = FakeHttpClient(fake_response(), tags_payload=tags)
    assessor = LocalOllamaSemanticAssessor(http, model_name="qwen3:latest")

    with pytest.raises(SemanticAcceptanceError, match="same Ollama content digest"):
        asyncio.run(assessor.assess(run=run, task_contract=contract, artifact=artifact))

    assert http.get_calls == ["/api/tags"]
    assert http.calls == []


def test_semantic_assessor_rejects_missing_model_digest_before_inference():
    run, contract, artifact = context()
    tags = {
        "models": [
            {"name": "qwen3:4b", "model": "qwen3:4b", "digest": "a" * 64},
            {"name": "llama3.1:8b", "model": "llama3.1:8b"},
        ]
    }
    http = FakeHttpClient(fake_response(), tags_payload=tags)
    assessor = LocalOllamaSemanticAssessor(http, model_name="llama3.1:8b")

    with pytest.raises(SemanticAcceptanceError, match="no valid content digest"):
        asyncio.run(assessor.assess(run=run, task_contract=contract, artifact=artifact))

    assert http.get_calls == ["/api/tags"]
    assert http.calls == []


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com",
        "http://192.168.1.20:11434",
        "http://localhost.evil",
        "http://user:pass@127.0.0.1:11434",
        "http://127.0.0.1:11434/path",
    ],
)
def test_semantic_assessor_rejects_non_loopback_or_ambiguous_urls(url):
    with pytest.raises(ValueError, match="loopback"):
        LocalOllamaSemanticAssessor(FakeHttpClient({}, base_url=url), model_name="llama3.1:8b")




@pytest.mark.parametrize("status", ["claim_only", "external_verification_required"])
def test_semantic_assessor_accepts_empty_excerpt_for_non_evidence_statuses(status):
    run, contract, artifact = context()
    payload = output_payload()
    payload["assessments"][0].update(
        status=status,
        evidence_excerpt="",
        reason="The available artifact text does not provide inspectable support for this criterion.",
    )
    http = FakeHttpClient(fake_response(content=json.dumps(payload)))
    assessor = LocalOllamaSemanticAssessor(http, model_name="llama3.1:8b")

    result = asyncio.run(assessor.assess(run=run, task_contract=contract, artifact=artifact))

    assert result.assessments[0].status == status
    assert result.assessments[0].evidence_excerpt == ""


def test_semantic_assessor_still_verifies_optional_claim_only_excerpt():
    run, contract, artifact = context()
    payload = output_payload()
    payload["assessments"][0].update(
        status="claim_only",
        evidence_excerpt="fabricated assertion not found in the artifact",
    )
    http = FakeHttpClient(fake_response(content=json.dumps(payload)))
    assessor = LocalOllamaSemanticAssessor(http, model_name="llama3.1:8b")

    with pytest.raises(SemanticAcceptanceError, match="verbatim"):
        asyncio.run(assessor.assess(run=run, task_contract=contract, artifact=artifact))


def test_semantic_assessor_rejects_invalid_model_configuration():
    with pytest.raises(ValueError, match="model name"):
        LocalOllamaSemanticAssessor(FakeHttpClient({}), model_name="bad model tag")

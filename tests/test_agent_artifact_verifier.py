from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from ai_company.agent_artifact_verifier import (
    AgentArtifactVerificationError,
    LocalAgentArtifactVerifier,
)
from ai_company.agent_artifact_writer import LocalAgentArtifactWriter


RUN_ID = "5f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
CORRELATION_ID = "7f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
MESSAGE_ID = "8f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
CONTENT = "# Local result\n\nThe requested change is described here.\n"
_MAX_RESULT_SUMMARY_CHARS = 2000
_RESULT_SUMMARY_PREFIX_CHARS = 1700
_RESULT_SUMMARY_SUFFIX = " — Full result is stored in the attached immutable artifact."


def runtime_summary(content: str) -> str:
    summary = content
    if len(summary) > _MAX_RESULT_SUMMARY_CHARS:
        summary = summary[:_RESULT_SUMMARY_PREFIX_CHARS].rstrip() + _RESULT_SUMMARY_SUFFIX
    return summary.strip()


def make_context(tmp_path: Path, *, content: str = CONTENT):
    repository = tmp_path / "repo"
    repository.mkdir()
    request = SimpleNamespace(
        run_id=RUN_ID,
        agent_id="implementer",
        provider_name="ollama_local",
        model_name="qwen3:4b",
        source_branch="feature/review-test",
        source_sha="a" * 40,
        task_contract_sha256="b" * 64,
    )
    run = {
        "run_id": RUN_ID,
        "correlation_id": CORRELATION_ID,
        "agent_id": "implementer",
        "status": "awaiting_review",
        "provider_snapshot": "ollama_local",
        "model_snapshot": "qwen3:4b",
        "source_branch": "feature/review-test",
        "source_sha": "a" * 40,
        "task_contract_sha256": "b" * 64,
    }
    writer = LocalAgentArtifactWriter(repository)
    receipt = writer.write(request, content)
    message = {
        "message_id": MESSAGE_ID,
        "correlation_id": CORRELATION_ID,
        "sender_agent_id": "implementer",
        "recipient_agent_id": "reviewer",
        "message_type": "task_result",
        "status": "recorded",
        "payload": {
            "summary": runtime_summary(content),
            "artifact_refs": [receipt.reference],
        },
    }
    return repository, run, message, receipt


def test_verifier_checks_content_hash_manifest_and_immutable_run_provenance(tmp_path):
    repository, run, message, receipt = make_context(tmp_path)

    verified = LocalAgentArtifactVerifier(repository).verify(run=run, message=message)

    assert verified.run_id == RUN_ID
    assert verified.relative_path == f".agent-artifacts/{RUN_ID}/result.md"
    assert verified.sha256 == receipt.sha256
    assert verified.size_bytes == len(CONTENT.encode("utf-8"))
    assert verified.content == CONTENT
    assert verified.provider_name == "ollama_local"
    assert verified.model_name == "qwen3:4b"


@pytest.mark.parametrize(
    "mutation",
    [
        "wrong_run",
        "wrong_agent",
        "wrong_provider",
        "wrong_model",
        "wrong_branch",
        "wrong_source_sha",
        "wrong_contract_hash",
    ],
)
def test_verifier_rejects_manifest_provenance_mismatches(tmp_path, mutation):
    repository, run, message, receipt = make_context(tmp_path)
    manifest_path = repository / ".agent-artifacts" / RUN_ID / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    field_for_mutation = {
        "wrong_run": "run_id",
        "wrong_agent": "agent_id",
        "wrong_provider": "provider_name",
        "wrong_model": "model_name",
        "wrong_branch": "source_branch",
        "wrong_source_sha": "source_sha",
        "wrong_contract_hash": "task_contract_sha256",
    }[mutation]
    manifest[field_for_mutation] = "f" * len(str(manifest[field_for_mutation]))
    manifest_path.write_bytes(
        (json.dumps(manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
    )

    with pytest.raises(AgentArtifactVerificationError, match="does not match"):
        LocalAgentArtifactVerifier(repository).verify(run=run, message=message)


def test_verifier_rejects_artifact_tampering_even_when_manifest_is_unchanged(tmp_path):
    repository, run, message, _ = make_context(tmp_path)
    result_path = repository / ".agent-artifacts" / RUN_ID / "result.md"
    result_path.write_text("# Tampered result\n", encoding="utf-8")

    with pytest.raises(AgentArtifactVerificationError, match="byte count|SHA-256"):
        LocalAgentArtifactVerifier(repository).verify(run=run, message=message)


def test_verifier_rejects_message_reference_with_wrong_digest_or_run(tmp_path):
    repository, run, message, _ = make_context(tmp_path)
    message["payload"]["artifact_refs"] = [
        f"local-artifact:{RUN_ID}:{'0' * 64}"
    ]
    with pytest.raises(AgentArtifactVerificationError, match="SHA-256"):
        LocalAgentArtifactVerifier(repository).verify(run=run, message=message)

    message["payload"]["artifact_refs"] = [
        f"local-artifact:00000000-0000-4000-8000-000000000000:{'0' * 64}"
    ]
    with pytest.raises(AgentArtifactVerificationError, match="does not identify this run"):
        LocalAgentArtifactVerifier(repository).verify(run=run, message=message)


def test_verifier_rejects_summary_that_differs_from_verified_artifact_bytes(tmp_path):
    repository, run, message, _ = make_context(tmp_path)
    message["payload"]["summary"] = "A different authenticated summary."

    with pytest.raises(AgentArtifactVerificationError, match="does not exactly match"):
        LocalAgentArtifactVerifier(repository).verify(run=run, message=message)


def test_verifier_accepts_runtime_bounded_summary_preview_for_long_artifact(tmp_path):
    content = "Evidence-backed detail " * 150
    repository, run, message, receipt = make_context(tmp_path, content=content)

    assert len(message["payload"]["summary"]) <= _MAX_RESULT_SUMMARY_CHARS
    assert message["payload"]["summary"] == runtime_summary(content)
    assert message["payload"]["summary"] != content

    verified = LocalAgentArtifactVerifier(repository).verify(run=run, message=message)

    assert verified.content == content
    assert verified.sha256 == receipt.sha256
    assert verified.size_bytes == len(content.encode("utf-8"))


def test_verifier_rejects_modified_runtime_summary_preview(tmp_path):
    content = "Long result section " * 150
    repository, run, message, _ = make_context(tmp_path, content=content)
    original = message["payload"]["summary"]
    message["payload"]["summary"] = "X" + original[1:]

    with pytest.raises(AgentArtifactVerificationError, match="summary preview"):
        LocalAgentArtifactVerifier(repository).verify(run=run, message=message)


def test_verifier_rejects_noncanonical_manifest_json(tmp_path):
    repository, run, message, _ = make_context(tmp_path)
    manifest_path = repository / ".agent-artifacts" / RUN_ID / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    with pytest.raises(AgentArtifactVerificationError, match="canonical JSON"):
        LocalAgentArtifactVerifier(repository).verify(run=run, message=message)


def test_verifier_requires_exactly_one_artifact_reference(tmp_path):
    repository, run, message, _ = make_context(tmp_path)
    message["payload"]["artifact_refs"] = []

    with pytest.raises(AgentArtifactVerificationError, match="Exactly one"):
        LocalAgentArtifactVerifier(repository).verify(run=run, message=message)


def test_verifier_rejects_symlink_result_file(tmp_path):
    repository, run, message, _ = make_context(tmp_path)
    run_dir = repository / ".agent-artifacts" / RUN_ID
    result_path = run_dir / "result.md"
    external = tmp_path / "external.md"
    external.write_text(CONTENT, encoding="utf-8")
    result_path.unlink()
    result_path.symlink_to(external)

    with pytest.raises(AgentArtifactVerificationError, match="not a regular file"):
        LocalAgentArtifactVerifier(repository).verify(run=run, message=message)


def test_verifier_rejects_symlink_run_directory(tmp_path):
    repository, run, message, _ = make_context(tmp_path)
    artifact_root = repository / ".agent-artifacts"
    run_dir = artifact_root / RUN_ID
    external = tmp_path / "external-run"
    external.mkdir()
    manifest = run_dir / "manifest.json"
    result = run_dir / "result.md"
    saved_manifest = manifest.read_bytes()
    saved_result = result.read_bytes()
    manifest.unlink()
    result.unlink()
    run_dir.rmdir()
    (artifact_root / RUN_ID).symlink_to(external, target_is_directory=True)
    (external / "manifest.json").write_bytes(saved_manifest)
    (external / "result.md").write_bytes(saved_result)

    with pytest.raises(AgentArtifactVerificationError, match="not a regular directory"):
        LocalAgentArtifactVerifier(repository).verify(run=run, message=message)


def test_verifier_rejects_missing_artifact_directory_and_manifest(tmp_path):
    repository = tmp_path / "repo"
    repository.mkdir()
    run = {
        "run_id": RUN_ID,
        "correlation_id": CORRELATION_ID,
        "agent_id": "implementer",
        "provider_snapshot": "ollama_local",
        "model_snapshot": "qwen3:4b",
        "source_branch": "main",
        "source_sha": "a" * 40,
        "task_contract_sha256": "b" * 64,
    }
    message = {
        "correlation_id": CORRELATION_ID,
        "sender_agent_id": "implementer",
        "recipient_agent_id": "reviewer",
        "message_type": "task_result",
        "status": "recorded",
        "payload": {
            "summary": CONTENT,
            "artifact_refs": [f"local-artifact:{RUN_ID}:{hashlib.sha256(CONTENT.encode()).hexdigest()}"],
        },
    }

    with pytest.raises(AgentArtifactVerificationError, match="artifact root directory is missing"):
        LocalAgentArtifactVerifier(repository).verify(run=run, message=message)

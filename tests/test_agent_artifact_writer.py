from __future__ import annotations

import hashlib
import json
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest

from ai_company.agent_artifact_writer import (
    AgentArtifactWriterError,
    LocalAgentArtifactWriter,
)


RUN_ID = "00000000-0000-4000-8000-000000000123"
RESULT_TEXT = "# Agent result\n\nA source-bound implementation plan.\n"


def make_request(**overrides):
    values = {
        "run_id": RUN_ID,
        "agent_id": "implementer",
        "provider_name": "ollama_local",
        "model_name": "qwen3:4b",
        "source_branch": "feature/artifact-writer",
        "source_sha": "a" * 40,
        "task_contract_sha256": "b" * 64,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_writer_creates_one_result_and_deterministic_provenance_manifest(tmp_path):
    repository = tmp_path / "repo"
    repository.mkdir()
    writer = LocalAgentArtifactWriter(repository)

    receipt = writer.write(make_request(), RESULT_TEXT)

    result_path = repository / receipt.relative_path
    manifest_path = repository / receipt.manifest_relative_path
    artifact_bytes = RESULT_TEXT.encode("utf-8")
    manifest_bytes = manifest_path.read_bytes()
    manifest = json.loads(manifest_bytes)

    assert result_path.read_bytes() == artifact_bytes
    assert receipt.reference == f"local-artifact:{RUN_ID}:{hashlib.sha256(artifact_bytes).hexdigest()}"
    assert receipt.sha256 == hashlib.sha256(artifact_bytes).hexdigest()
    assert receipt.manifest_sha256 == hashlib.sha256(manifest_bytes).hexdigest()
    assert receipt.size_bytes == len(artifact_bytes)
    assert receipt.relative_path == f".agent-artifacts/{RUN_ID}/result.md"
    assert receipt.manifest_relative_path == f".agent-artifacts/{RUN_ID}/manifest.json"
    assert manifest == {
        "manifest_version": "agent-artifact-manifest-v1",
        "run_id": RUN_ID,
        "agent_id": "implementer",
        "provider_name": "ollama_local",
        "model_name": "qwen3:4b",
        "source_branch": "feature/artifact-writer",
        "source_sha": "a" * 40,
        "task_contract_sha256": "b" * 64,
        "artifacts": [
            {
                "path": "result.md",
                "media_type": "text/markdown; charset=utf-8",
                "size_bytes": len(artifact_bytes),
                "sha256": hashlib.sha256(artifact_bytes).hexdigest(),
            }
        ],
    }
    assert manifest_bytes.endswith(b"\n")


def test_writer_is_idempotent_only_for_identical_output_and_provenance(tmp_path):
    repository = tmp_path / "repo"
    repository.mkdir()
    writer = LocalAgentArtifactWriter(repository)

    first = writer.write(make_request(), RESULT_TEXT)
    repeated = writer.write(make_request(), RESULT_TEXT)

    assert repeated == first
    with pytest.raises(AgentArtifactWriterError, match="does not match"):
        writer.write(make_request(), "# Different result\n")
    assert (repository / first.relative_path).read_text(encoding="utf-8") == RESULT_TEXT


@pytest.mark.parametrize(
    "overrides",
    [
        {"run_id": "../escape"},
        {"run_id": str(uuid.uuid4()).upper()},
        {"source_sha": "not-a-commit"},
        {"task_contract_sha256": "not-a-digest"},
        {"source_branch": "main\ninjected"},
    ],
)
def test_writer_rejects_invalid_run_or_source_metadata(tmp_path, overrides):
    repository = tmp_path / "repo"
    repository.mkdir()
    writer = LocalAgentArtifactWriter(repository)

    with pytest.raises(AgentArtifactWriterError):
        writer.write(make_request(**overrides), RESULT_TEXT)

    assert not (repository / ".agent-artifacts").exists()


@pytest.mark.parametrize("text", ["", "   \n", "unsafe\x00content"])
def test_writer_rejects_empty_or_nul_containing_artifacts(tmp_path, text):
    repository = tmp_path / "repo"
    repository.mkdir()
    writer = LocalAgentArtifactWriter(repository)

    with pytest.raises(AgentArtifactWriterError):
        writer.write(make_request(), text)

    assert not (repository / ".agent-artifacts").exists()


def test_writer_enforces_64_kibibyte_artifact_limit(tmp_path):
    repository = tmp_path / "repo"
    repository.mkdir()
    writer = LocalAgentArtifactWriter(repository)

    with pytest.raises(AgentArtifactWriterError, match="64 KiB"):
        writer.write(make_request(), "x" * (64 * 1024 + 1))


def test_writer_rejects_a_symlink_artifact_root(tmp_path):
    repository = tmp_path / "repo"
    external = tmp_path / "external"
    repository.mkdir()
    external.mkdir()
    (repository / ".agent-artifacts").symlink_to(external, target_is_directory=True)
    writer = LocalAgentArtifactWriter(repository)

    with pytest.raises(AgentArtifactWriterError, match="symbolic link"):
        writer.write(make_request(), RESULT_TEXT)

    assert list(external.iterdir()) == []


def test_writer_rejects_a_symlink_run_directory(tmp_path):
    repository = tmp_path / "repo"
    repository.mkdir()
    artifact_root = repository / ".agent-artifacts"
    artifact_root.mkdir()
    external = tmp_path / "external"
    external.mkdir()
    (artifact_root / RUN_ID).symlink_to(external, target_is_directory=True)
    writer = LocalAgentArtifactWriter(repository)

    with pytest.raises(AgentArtifactWriterError, match="symbolic-link"):
        writer.write(make_request(), RESULT_TEXT)

    assert list(external.iterdir()) == []


def test_writer_rejects_symlink_artifact_files_in_existing_run_directory(tmp_path):
    repository = tmp_path / "repo"
    repository.mkdir()
    artifact_root = repository / ".agent-artifacts"
    run_dir = artifact_root / RUN_ID
    run_dir.mkdir(parents=True)
    external = tmp_path / "external.md"
    external.write_text(RESULT_TEXT, encoding="utf-8")
    (run_dir / "result.md").symlink_to(external)
    writer = LocalAgentArtifactWriter(repository)

    with pytest.raises(AgentArtifactWriterError, match="Symbolic-link artifact"):
        writer.write(make_request(), RESULT_TEXT)

    assert external.read_text(encoding="utf-8") == RESULT_TEXT


def test_writer_does_not_create_caller_selected_paths_or_modify_source_files(tmp_path):
    repository = tmp_path / "repo"
    repository.mkdir()
    source = repository / "README.md"
    source.write_text("tracked source is unchanged\n", encoding="utf-8")
    writer = LocalAgentArtifactWriter(repository)

    receipt = writer.write(make_request(), RESULT_TEXT)

    assert source.read_text(encoding="utf-8") == "tracked source is unchanged\n"
    assert sorted(path.name for path in (repository / ".agent-artifacts" / RUN_ID).iterdir()) == [
        "manifest.json",
        "result.md",
    ]
    assert Path(receipt.relative_path).parts[0] == ".agent-artifacts"

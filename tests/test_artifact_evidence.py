from __future__ import annotations

import hashlib

import pytest

from ai_company.artifact_evidence import (
    ArtifactEvidenceError,
    ReadOnlyArtifactEvidenceReader,
)


def test_reader_returns_exact_utf8_bytes_and_sha256(tmp_path):
    root = tmp_path / "workspace"
    target = root / "docs" / "README.md"
    target.parent.mkdir(parents=True)
    content = "Acceptance evidence: test suite passed.\n"
    target.write_text(content, encoding="utf-8")

    reader = ReadOnlyArtifactEvidenceReader(str(root))
    evidence = reader.read_text(
        "docs/README.md",
        path_allowlist=["docs/README.md"],
    )

    encoded = content.encode("utf-8")
    assert evidence.artifact_ref == "docs/README.md"
    assert evidence.text == content
    assert evidence.byte_length == len(encoded)
    assert evidence.sha256 == hashlib.sha256(encoded).hexdigest()


@pytest.mark.parametrize(
    "reference",
    [
        "/etc/passwd",
        "../outside.txt",
        "docs/../outside.txt",
        "docs//README.md",
        "./README.md",
        "docs\\README.md",
        "",
        "docs/\x00README.md",
    ],
)
def test_reader_rejects_unsafe_relative_references(tmp_path, reference):
    root = tmp_path / "workspace"
    root.mkdir()
    reader = ReadOnlyArtifactEvidenceReader(str(root))

    with pytest.raises(ArtifactEvidenceError):
        reader.read_text(reference, path_allowlist=[reference])


def test_reader_requires_exact_task_path_allowlist_entry(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    (root / "README.md").write_text("safe", encoding="utf-8")
    reader = ReadOnlyArtifactEvidenceReader(str(root))

    with pytest.raises(ArtifactEvidenceError, match="exact task path allowlist"):
        reader.read_text("README.md", path_allowlist=["docs/README.md"])


def test_reader_rejects_symlinks_and_outside_targets(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("outside", encoding="utf-8")
    link = root / "linked.txt"
    link.symlink_to(outside)

    reader = ReadOnlyArtifactEvidenceReader(str(root))
    with pytest.raises(ArtifactEvidenceError, match="Symlink"):
        reader.read_text("linked.txt", path_allowlist=["linked.txt"])


def test_reader_rejects_directories_oversized_and_non_utf8_files(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    (root / "directory").mkdir()
    (root / "large.txt").write_bytes(b"x" * 33)
    (root / "binary.bin").write_bytes(b"\xff\xfe\xfa")

    reader = ReadOnlyArtifactEvidenceReader(str(root), max_artifact_bytes=32)
    with pytest.raises(ArtifactEvidenceError, match="regular artifact files"):
        reader.read_text("directory", path_allowlist=["directory"])
    with pytest.raises(ArtifactEvidenceError, match="size limit"):
        reader.read_text("large.txt", path_allowlist=["large.txt"])
    with pytest.raises(ArtifactEvidenceError, match="UTF-8"):
        reader.read_text("binary.bin", path_allowlist=["binary.bin"])


def test_reader_rejects_missing_workspace_and_invalid_size_settings(tmp_path):
    with pytest.raises(ValueError, match="cannot be resolved"):
        ReadOnlyArtifactEvidenceReader(str(tmp_path / "missing"))
    with pytest.raises(ValueError, match="max_artifact_bytes"):
        ReadOnlyArtifactEvidenceReader(str(tmp_path), max_artifact_bytes=0)


def test_reader_rejects_utf8_text_with_embedded_binary_control_characters(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    (root / "nul.txt").write_bytes(b"valid-prefix\x00invalid-binary-control")

    reader = ReadOnlyArtifactEvidenceReader(str(root))
    with pytest.raises(ArtifactEvidenceError, match="control characters"):
        reader.read_text("nul.txt", path_allowlist=["nul.txt"])

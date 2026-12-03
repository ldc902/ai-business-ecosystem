from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from ai_company.github_artifact_attestations import (
    GitHubArtifactAttestationError,
    GitHubArtifactAttestationUnavailable,
    verify_github_artifact_attestation,
)


REPOSITORY_URL = "https://github.com/acme/example-product"
SOURCE_SHA = "a" * 40


def verification_payload(artifact_sha256: str) -> list[dict]:
    return [{
        "attestation": {"bundle": {"mediaType": "application/vnd.dev.sigstore.bundle.v0.3+json"}},
        "verificationResult": {
            "signature": {"certificate": {"sourceRepositoryIdentifier": "123456"}},
            "verifiedTimestamps": [{"type": "Tlog", "uri": "https://rekor.sigstore.dev", "timestamp": "2026-12-03T00:00:00Z"}],
            "statement": {
                "_type": "https://in-toto.io/Statement/v1",
                "predicateType": "https://slsa.dev/provenance/v1",
                "subject": [{
                    "name": "ai_business_ecosystem-0.3.4-py3-none-any.whl",
                    "digest": {"sha256": artifact_sha256},
                }],
                "predicate": {},
            },
        },
    }]


def make_files(tmp_path: Path) -> tuple[Path, Path, bytes, bytes]:
    artifact_bytes = b"wheel bytes bound to one source commit\n"
    bundle_bytes = b'{"mediaType":"application/vnd.dev.sigstore.bundle.v0.3+json"}\n'
    artifact = tmp_path / "product.whl"
    bundle = tmp_path / "attestation.bundle.jsonl"
    artifact.write_bytes(artifact_bytes)
    bundle.write_bytes(bundle_bytes)
    return artifact, bundle, artifact_bytes, bundle_bytes


def test_verifies_signed_bundle_for_exact_artifact_repository_workflow_and_source(tmp_path):
    artifact, bundle, artifact_bytes, bundle_bytes = make_files(tmp_path)
    calls = []

    def fake_runner(command, **kwargs):
        calls.append((command, kwargs))
        artifact_copy = Path(command[3])
        bundle_copy = Path(command[command.index("--bundle") + 1])
        assert artifact_copy.read_bytes() == artifact_bytes
        assert bundle_copy.read_bytes() == bundle_bytes
        assert kwargs["shell"] is False
        assert kwargs["stdin"] == subprocess.DEVNULL
        assert kwargs["env"].get("GH_TOKEN") is None
        assert kwargs["env"].get("GITHUB_TOKEN") is None
        assert kwargs["env"]["GH_CONFIG_DIR"] == kwargs["env"]["HOME"]
        assert Path(kwargs["env"]["GH_CONFIG_DIR"]).is_dir()
        return subprocess.CompletedProcess(
            command,
            0,
            stdout=json.dumps(verification_payload(hashlib.sha256(artifact_bytes).hexdigest())),
            stderr="",
        )

    result = verify_github_artifact_attestation(
        artifact_path=artifact,
        bundle_path=bundle,
        repository_url=REPOSITORY_URL,
        source_branch="main",
        source_sha=SOURCE_SHA,
        runner=fake_runner,
    )

    command, _ = calls[0]
    assert command[:3] == ["gh", "attestation", "verify"]
    assert command[command.index("--repo") + 1] == "acme/example-product"
    assert command[command.index("--signer-workflow") + 1] == (
        "acme/example-product/.github/workflows/build-attestation.yml"
    )
    assert command[command.index("--source-ref") + 1] == "refs/heads/main"
    assert command[command.index("--source-digest") + 1] == SOURCE_SHA
    assert command[command.index("--predicate-type") + 1] == "https://slsa.dev/provenance/v1"
    assert "--deny-self-hosted-runners" in command
    assert result.artifact_sha256 == hashlib.sha256(artifact_bytes).hexdigest()
    assert result.bundle_sha256 == hashlib.sha256(bundle_bytes).hexdigest()
    assert result.repository_full_name == "acme/example-product"
    assert result.source_sha == SOURCE_SHA
    assert result.attestation_count == 1
    assert not Path(command[3]).exists()
    assert not Path(command[command.index("--bundle") + 1]).exists()


@pytest.mark.parametrize(
    ("source_branch", "source_sha", "repository_url"),
    [
        ("feature/branch", SOURCE_SHA, REPOSITORY_URL),
        ("main", "A" * 40, REPOSITORY_URL),
        ("main", SOURCE_SHA, "https://github.com.evil.test/acme/example-product"),
    ],
)
def test_rejects_unapproved_source_identity_before_invoking_cli(
    tmp_path, source_branch, source_sha, repository_url
):
    artifact, bundle, _, _ = make_files(tmp_path)

    def forbidden_runner(*_args, **_kwargs):
        raise AssertionError("Invalid source identity must fail before CLI invocation.")

    with pytest.raises(GitHubArtifactAttestationError):
        verify_github_artifact_attestation(
            artifact_path=artifact,
            bundle_path=bundle,
            repository_url=repository_url,
            source_branch=source_branch,
            source_sha=source_sha,
            runner=forbidden_runner,
        )


def test_rejects_signed_statement_for_different_artifact_bytes(tmp_path):
    artifact, bundle, _, _ = make_files(tmp_path)

    def fake_runner(command, **kwargs):
        return subprocess.CompletedProcess(
            command,
            0,
            stdout=json.dumps(verification_payload("b" * 64)),
            stderr="",
        )

    with pytest.raises(GitHubArtifactAttestationError, match="exact artifact bytes"):
        verify_github_artifact_attestation(
            artifact_path=artifact,
            bundle_path=bundle,
            repository_url=REPOSITORY_URL,
            source_branch="main",
            source_sha=SOURCE_SHA,
            runner=fake_runner,
        )


@pytest.mark.parametrize(
    "mutate",
    [
        lambda payload: payload[0]["verificationResult"].pop("signature"),
        lambda payload: payload[0]["verificationResult"].update({"verifiedTimestamps": []}),
        lambda payload: payload[0]["verificationResult"]["statement"].update(
            {"predicateType": "https://example.test/unknown"}
        ),
        lambda payload: payload[0]["verificationResult"]["statement"].update({"subject": []}),
    ],
)
def test_rejects_untrusted_or_malformed_verification_output(tmp_path, mutate):
    artifact, bundle, artifact_bytes, _ = make_files(tmp_path)
    payload = verification_payload(hashlib.sha256(artifact_bytes).hexdigest())
    mutate(payload)

    def fake_runner(command, **kwargs):
        return subprocess.CompletedProcess(command, 0, stdout=json.dumps(payload), stderr="")

    with pytest.raises(GitHubArtifactAttestationError):
        verify_github_artifact_attestation(
            artifact_path=artifact,
            bundle_path=bundle,
            repository_url=REPOSITORY_URL,
            source_branch="main",
            source_sha=SOURCE_SHA,
            runner=fake_runner,
        )


def test_rejects_cli_verification_failure_without_leaking_cli_output(tmp_path):
    artifact, bundle, _, _ = make_files(tmp_path)

    def fake_runner(command, **kwargs):
        return subprocess.CompletedProcess(command, 1, stdout="", stderr="sensitive cli detail")

    with pytest.raises(GitHubArtifactAttestationError, match="rejected"):
        verify_github_artifact_attestation(
            artifact_path=artifact,
            bundle_path=bundle,
            repository_url=REPOSITORY_URL,
            source_branch="main",
            source_sha=SOURCE_SHA,
            runner=fake_runner,
        )


def test_missing_cli_and_timeout_are_reported_as_unavailable(tmp_path):
    artifact, bundle, _, _ = make_files(tmp_path)

    def missing_cli(*_args, **_kwargs):
        raise FileNotFoundError

    with pytest.raises(GitHubArtifactAttestationUnavailable):
        verify_github_artifact_attestation(
            artifact_path=artifact,
            bundle_path=bundle,
            repository_url=REPOSITORY_URL,
            source_branch="main",
            source_sha=SOURCE_SHA,
            runner=missing_cli,
        )

    def timed_out(*_args, **_kwargs):
        raise subprocess.TimeoutExpired("gh", 90)

    with pytest.raises(GitHubArtifactAttestationUnavailable):
        verify_github_artifact_attestation(
            artifact_path=artifact,
            bundle_path=bundle,
            repository_url=REPOSITORY_URL,
            source_branch="main",
            source_sha=SOURCE_SHA,
            runner=timed_out,
        )


def test_refuses_symlinked_artifact_or_attestation_bundle(tmp_path):
    artifact, bundle, _, _ = make_files(tmp_path)
    artifact_link = tmp_path / "artifact-link.whl"
    bundle_link = tmp_path / "bundle-link.jsonl"
    artifact_link.symlink_to(artifact)
    bundle_link.symlink_to(bundle)

    def forbidden_runner(*_args, **_kwargs):
        raise AssertionError("Symlinks must be rejected before CLI invocation.")

    with pytest.raises(GitHubArtifactAttestationError, match="regular file"):
        verify_github_artifact_attestation(
            artifact_path=artifact_link,
            bundle_path=bundle,
            repository_url=REPOSITORY_URL,
            source_branch="main",
            source_sha=SOURCE_SHA,
            runner=forbidden_runner,
        )
    with pytest.raises(GitHubArtifactAttestationError, match="regular file"):
        verify_github_artifact_attestation(
            artifact_path=artifact,
            bundle_path=bundle_link,
            repository_url=REPOSITORY_URL,
            source_branch="main",
            source_sha=SOURCE_SHA,
            runner=forbidden_runner,
        )


def test_rejects_attestation_without_verified_rekor_timestamp(tmp_path):
    artifact, bundle, artifact_bytes, _ = make_files(tmp_path)

    def fake_runner(command, **kwargs):
        payload = verification_payload(hashlib.sha256(artifact_bytes).hexdigest())
        payload[0]["verificationResult"]["verifiedTimestamps"] = [
            {"type": "TSA", "uri": "https://tsa.example.test", "timestamp": "2026-12-03T00:00:00Z"}
        ]
        return subprocess.CompletedProcess(command, 0, json.dumps(payload), "")

    with pytest.raises(GitHubArtifactAttestationError, match="verified public Rekor"):
        verify_github_artifact_attestation(
            artifact_path=artifact,
            bundle_path=bundle,
            repository_url=REPOSITORY_URL,
            source_branch="main",
            source_sha=SOURCE_SHA,
            runner=fake_runner,
        )


def test_rejects_non_in_toto_attestation_statement_type(tmp_path):
    artifact, bundle, artifact_bytes, _ = make_files(tmp_path)

    def fake_runner(command, **kwargs):
        payload = verification_payload(hashlib.sha256(artifact_bytes).hexdigest())
        payload[0]["verificationResult"]["statement"]["_type"] = "https://example.test/statement"
        return subprocess.CompletedProcess(command, 0, json.dumps(payload), "")

    with pytest.raises(GitHubArtifactAttestationError, match="in-toto/SLSA"):
        verify_github_artifact_attestation(
            artifact_path=artifact,
            bundle_path=bundle,
            repository_url=REPOSITORY_URL,
            source_branch="main",
            source_sha=SOURCE_SHA,
            runner=fake_runner,
        )


@pytest.mark.parametrize(
    "timestamp",
    [
        {"type": "TSA", "uri": "https://rekor.sigstore.dev", "timestamp": "2026-12-03T00:00:00Z"},
        {"type": "Tlog", "uri": "http://rekor.sigstore.dev", "timestamp": "2026-12-03T00:00:00Z"},
        {"type": "Tlog", "uri": "https://rekor.sigstore.dev.evil.test", "timestamp": "2026-12-03T00:00:00Z"},
        {"type": "Tlog", "uri": "https://rekor.sigstore.dev?redirect=evil", "timestamp": "2026-12-03T00:00:00Z"},
    ],
)
def test_rejects_non_public_or_non_rekor_timestamp(tmp_path, timestamp):
    artifact, bundle, artifact_bytes, _ = make_files(tmp_path)

    def fake_runner(command, **kwargs):
        payload = verification_payload(hashlib.sha256(artifact_bytes).hexdigest())
        payload[0]["verificationResult"]["verifiedTimestamps"] = [timestamp]
        return subprocess.CompletedProcess(command, 0, json.dumps(payload), "")

    with pytest.raises(GitHubArtifactAttestationError, match="verified public Rekor"):
        verify_github_artifact_attestation(
            artifact_path=artifact,
            bundle_path=bundle,
            repository_url=REPOSITORY_URL,
            source_branch="main",
            source_sha=SOURCE_SHA,
            runner=fake_runner,
        )

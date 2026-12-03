from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlsplit

from .github_actions_provenance import GitHubActionsVerificationError, repository_full_name


_SLSA_PREDICATE = "https://slsa.dev/provenance/v1"
_SIGNER_WORKFLOW_PATH = ".github/workflows/build-attestation.yml"
_SOURCE_BRANCH = "main"
_SOURCE_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_MAX_ARTIFACT_BYTES = 250 * 1024 * 1024
_MAX_BUNDLE_BYTES = 20 * 1024 * 1024
_MAX_VERIFICATION_OUTPUT_BYTES = 4 * 1024 * 1024
_REKOR_HOST = "rekor.sigstore.dev"


class GitHubArtifactAttestationError(ValueError):
    """An artifact or signed provenance statement did not satisfy the pinned policy."""


class GitHubArtifactAttestationUnavailable(RuntimeError):
    """The local GitHub CLI or required verification service was unavailable."""


@dataclass(frozen=True)
class VerifiedGitHubArtifactAttestation:
    repository_full_name: str
    signer_workflow: str
    source_ref: str
    source_sha: str
    predicate_type: str
    artifact_sha256: str
    artifact_size_bytes: int
    bundle_sha256: str
    attestation_count: int
    verified_at: str


def _copy_regular_file(
    source_value: str | os.PathLike[str],
    *,
    destination_directory: str,
    label: str,
    maximum_bytes: int,
) -> tuple[str, str, int]:
    """Copy one non-symlink regular file to a private temp file and hash the copied bytes."""
    source_path = Path(source_value)
    try:
        before = source_path.lstat()
    except OSError:
        raise GitHubArtifactAttestationError(f"{label} file could not be read.") from None
    if not stat.S_ISREG(before.st_mode) or stat.S_ISLNK(before.st_mode):
        raise GitHubArtifactAttestationError(f"{label} must be a regular file, not a link.")
    if before.st_size < 1 or before.st_size > maximum_bytes:
        raise GitHubArtifactAttestationError(f"{label} file size is outside the allowed limit.")

    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        source_fd = os.open(os.fspath(source_path), flags)
    except OSError:
        raise GitHubArtifactAttestationError(f"{label} file could not be opened safely.") from None

    destination_path = Path(destination_directory) / f"{label}{source_path.suffix or '.bin'}"
    destination_flags = (
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    )
    destination_fd: int | None = None
    digest = hashlib.sha256()
    total_bytes = 0
    try:
        opened = os.fstat(source_fd)
        if (
            not stat.S_ISREG(opened.st_mode)
            or (before.st_ino and opened.st_ino != before.st_ino)
            or (before.st_dev and opened.st_dev != before.st_dev)
            or opened.st_size != before.st_size
        ):
            raise GitHubArtifactAttestationError(f"{label} file changed while it was opened.")
        destination_fd = os.open(
            os.fspath(destination_path),
            destination_flags,
            0o600,
        )
        with os.fdopen(source_fd, "rb") as source, os.fdopen(destination_fd, "wb") as destination:
            source_fd = -1
            destination_fd = None
            while True:
                chunk = source.read(1024 * 1024)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > maximum_bytes:
                    raise GitHubArtifactAttestationError(f"{label} file exceeds the allowed size.")
                digest.update(chunk)
                destination.write(chunk)
            destination.flush()
            os.fsync(destination.fileno())
            after = os.fstat(source.fileno())
            if total_bytes != opened.st_size or after.st_size != opened.st_size:
                raise GitHubArtifactAttestationError(f"{label} file changed while it was copied.")
    except GitHubArtifactAttestationError:
        destination_path.unlink(missing_ok=True)
        raise
    except OSError:
        destination_path.unlink(missing_ok=True)
        raise GitHubArtifactAttestationError(f"{label} file could not be copied safely.") from None
    finally:
        if source_fd >= 0:
            os.close(source_fd)
        if destination_fd is not None:
            os.close(destination_fd)

    return str(destination_path), digest.hexdigest(), total_bytes


def _child_environment(private_config_directory: str) -> dict[str, str]:
    """Give GitHub CLI an isolated config home and never forward stored auth or arbitrary env."""
    allowed = (
        "PATH",
        "SYSTEMROOT",
        "WINDIR",
        "TEMP",
        "TMP",
    )
    environment = {key: os.environ[key] for key in allowed if key in os.environ}
    environment.update({
        "HOME": private_config_directory,
        "USERPROFILE": private_config_directory,
        "GH_CONFIG_DIR": private_config_directory,
        "GH_PROMPT_DISABLED": "1",
        "GH_NO_UPDATE_NOTIFIER": "1",
        "LANG": "C.UTF-8",
    })
    return environment


def _positive_timeout(value: Any) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not 5.0 <= float(value) <= 180.0
    ):
        raise ValueError("timeout_seconds must be between 5 and 180 seconds.")
    return float(value)


def _is_verified_public_rekor_timestamp(timestamp: Any) -> bool:
    """Accept only GitHub CLI-verified Tlog timestamps from the public Rekor service."""
    if (
        not isinstance(timestamp, dict)
        or timestamp.get("type") != "Tlog"
        or not isinstance(timestamp.get("timestamp"), str)
        or not timestamp["timestamp"]
    ):
        return False
    uri = timestamp.get("uri")
    if not isinstance(uri, str):
        return False
    try:
        parsed_uri = urlsplit(uri)
        return (
            parsed_uri.scheme == "https"
            and parsed_uri.hostname == _REKOR_HOST
            and parsed_uri.port is None
            and parsed_uri.username is None
            and parsed_uri.password is None
            and parsed_uri.path in ("", "/")
            and not parsed_uri.query
            and not parsed_uri.fragment
        )
    except ValueError:
        return False


def _validate_verification_output(
    value: str,
    *,
    expected_artifact_sha256: str,
) -> int:
    if not isinstance(value, str) or len(value.encode("utf-8")) > _MAX_VERIFICATION_OUTPUT_BYTES:
        raise GitHubArtifactAttestationError("GitHub CLI returned an oversized verification result.")
    try:
        payload = json.loads(value)
    except (ValueError, json.JSONDecodeError):
        raise GitHubArtifactAttestationError("GitHub CLI returned invalid verification JSON.") from None
    if not isinstance(payload, list) or not payload or len(payload) > 30:
        raise GitHubArtifactAttestationError("No bounded set of verified artifact attestations was returned.")

    verified_count = 0
    for entry in payload:
        if not isinstance(entry, dict):
            raise GitHubArtifactAttestationError("GitHub CLI returned a malformed attestation result.")
        verification = entry.get("verificationResult")
        if not isinstance(verification, dict):
            raise GitHubArtifactAttestationError("GitHub CLI did not return a verification result.")
        signature = verification.get("signature")
        certificate = signature.get("certificate") if isinstance(signature, dict) else None
        timestamps = verification.get("verifiedTimestamps")
        statement = verification.get("statement")
        if not isinstance(certificate, dict) or not certificate:
            raise GitHubArtifactAttestationError("The verified attestation has no signing certificate.")
        if not isinstance(timestamps, list) or not any(
            _is_verified_public_rekor_timestamp(timestamp) for timestamp in timestamps
        ):
            raise GitHubArtifactAttestationError(
                "The attestation has no verified public Rekor transparency-log proof."
            )
        if (
            not isinstance(statement, dict)
            or statement.get("_type") != "https://in-toto.io/Statement/v1"
            or statement.get("predicateType") != _SLSA_PREDICATE
        ):
            raise GitHubArtifactAttestationError("The attestation does not use the pinned in-toto/SLSA provenance statement.")
        subjects = statement.get("subject")
        if not isinstance(subjects, list) or not subjects:
            raise GitHubArtifactAttestationError("The signed statement has no artifact subject.")
        digest_matches = any(
            isinstance(subject, dict)
            and isinstance(subject.get("digest"), dict)
            and subject["digest"].get("sha256") == expected_artifact_sha256
            for subject in subjects
        )
        if not digest_matches:
            raise GitHubArtifactAttestationError("The signed statement does not identify the exact artifact bytes.")
        verified_count += 1

    return verified_count


def verify_github_artifact_attestation(
    *,
    artifact_path: str | os.PathLike[str],
    bundle_path: str | os.PathLike[str],
    repository_url: str,
    source_branch: str,
    source_sha: str,
    gh_executable: str = "gh",
    timeout_seconds: float = 90.0,
    runner: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
) -> VerifiedGitHubArtifactAttestation:
    """Verify a local artifact and Sigstore bundle using GitHub CLI's attestation verifier.

    This policy is deliberately limited to artifacts built from the repository's main
    branch by this repository's pinned build-attestation workflow. The GitHub CLI performs
    certificate, transparency-log and bundle verification; this module additionally
    checks the signed statement's subject digest against a private copy of the artifact.
    """
    try:
        repository = repository_full_name(repository_url)
    except GitHubActionsVerificationError as exc:
        raise GitHubArtifactAttestationError(str(exc)) from None
    if source_branch != _SOURCE_BRANCH:
        raise GitHubArtifactAttestationError("Cryptographic build attestations are accepted only for main.")
    if not isinstance(source_sha, str) or not _SOURCE_SHA_RE.fullmatch(source_sha):
        raise GitHubArtifactAttestationError("source_sha must be a full lowercase 40-character commit SHA.")
    if not isinstance(gh_executable, str) or not gh_executable or len(gh_executable) > 260:
        raise ValueError("gh_executable must be a non-empty executable name or path.")
    timeout = _positive_timeout(timeout_seconds)

    signer_workflow = f"{repository}/{_SIGNER_WORKFLOW_PATH}"
    source_ref = "refs/heads/main"

    with tempfile.TemporaryDirectory(prefix="ai-ecosystem-attestation-") as temporary_directory:
        gh_config_directory = Path(temporary_directory) / "gh-config"
        gh_config_directory.mkdir(mode=0o700)
        artifact_copy, artifact_sha256, artifact_size = _copy_regular_file(
            artifact_path,
            destination_directory=temporary_directory,
            label="subject",
            maximum_bytes=_MAX_ARTIFACT_BYTES,
        )
        bundle_copy, bundle_sha256, _ = _copy_regular_file(
            bundle_path,
            destination_directory=temporary_directory,
            label="bundle",
            maximum_bytes=_MAX_BUNDLE_BYTES,
        )
        command = [
            gh_executable,
            "attestation",
            "verify",
            artifact_copy,
            "--repo",
            repository,
            "--bundle",
            bundle_copy,
            "--signer-workflow",
            signer_workflow,
            "--source-ref",
            source_ref,
            "--source-digest",
            source_sha,
            "--predicate-type",
            _SLSA_PREDICATE,
            "--deny-self-hosted-runners",
            "--format",
            "json",
        ]
        try:
            completed = runner(
                command,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
                shell=False,
                env=_child_environment(str(gh_config_directory)),
            )
        except (FileNotFoundError, PermissionError, subprocess.TimeoutExpired, OSError):
            raise GitHubArtifactAttestationUnavailable(
                "GitHub CLI attestation verification could not be completed."
            ) from None
        if completed.returncode != 0:
            raise GitHubArtifactAttestationError(
                "GitHub CLI rejected the artifact attestation or its trust policy."
            )
        attestation_count = _validate_verification_output(
            completed.stdout,
            expected_artifact_sha256=artifact_sha256,
        )

    return VerifiedGitHubArtifactAttestation(
        repository_full_name=repository,
        signer_workflow=signer_workflow,
        source_ref=source_ref,
        source_sha=source_sha,
        predicate_type=_SLSA_PREDICATE,
        artifact_sha256=artifact_sha256,
        artifact_size_bytes=artifact_size,
        bundle_sha256=bundle_sha256,
        attestation_count=attestation_count,
        verified_at=datetime.now(timezone.utc).isoformat(timespec="microseconds"),
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify a GitHub Actions SLSA artifact attestation for a main-branch build."
    )
    parser.add_argument("--artifact", required=True, help="Path to the downloaded build artifact (for example, a wheel).")
    parser.add_argument("--bundle", required=True, help="Path to the downloaded Sigstore/GitHub attestation bundle.")
    parser.add_argument("--repository-url", required=True, help="Registered HTTPS github.com repository URL.")
    parser.add_argument("--source-branch", default="main", help="Expected source branch; this policy accepts main only.")
    parser.add_argument("--source-sha", required=True, help="Expected full 40-character source commit SHA.")
    parser.add_argument("--gh-executable", default="gh", help="GitHub CLI executable name or path.")
    args = parser.parse_args(argv)

    try:
        result = verify_github_artifact_attestation(
            artifact_path=args.artifact,
            bundle_path=args.bundle,
            repository_url=args.repository_url,
            source_branch=args.source_branch,
            source_sha=args.source_sha,
            gh_executable=args.gh_executable,
        )
    except (GitHubArtifactAttestationError, GitHubArtifactAttestationUnavailable, ValueError) as exc:
        print(f"Attestation verification failed: {exc}", file=sys.stderr)
        return 2

    print(json.dumps(asdict(result), sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

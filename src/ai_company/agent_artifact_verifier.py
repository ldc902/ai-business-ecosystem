from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any


_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_REFERENCE_RE = re.compile(
    r"^local-artifact:([0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}):([0-9a-f]{64})$"
)
_MAX_ARTIFACT_BYTES = 64 * 1024
_MAX_MANIFEST_BYTES = 8192
_RESULT_NAME = "result.md"
_MANIFEST_NAME = "manifest.json"
_MAX_RESULT_SUMMARY_CHARS = 2000
_RESULT_SUMMARY_PREFIX_CHARS = 1700
_RESULT_SUMMARY_SUFFIX = " — Full result is stored in the attached immutable artifact."


class AgentArtifactVerificationError(RuntimeError):
    """A local artifact did not match its immutable run and message provenance."""


@dataclass(frozen=True, slots=True)
class VerifiedAgentArtifact:
    """Verified artifact bytes and provenance, not a semantic quality approval."""

    run_id: str
    relative_path: str
    sha256: str
    size_bytes: int
    content: str
    provider_name: str
    model_name: str


class LocalAgentArtifactVerifier:
    """Read and verify one fixed run-scoped result without modifying local files.

    The verifier derives the only permitted directory and filenames from the immutable
    run UUID. It does not accept arbitrary artifact paths. It verifies the result hash
    against the task-result reference, the manifest's canonical encoding and source/run
    fields, and the exact bounded summary preview allowed by the authenticated
    task-result message contract. The full artifact remains the verified review input.

    A successful verification establishes byte integrity and provenance consistency.
    It does not establish that the text satisfies the task's semantic acceptance criteria.
    """

    def __init__(self, repository_root: str | Path) -> None:
        try:
            root = Path(repository_root).expanduser().resolve(strict=True)
        except (OSError, RuntimeError):
            raise ValueError("repository_root must be an existing directory.") from None
        if not root.is_dir():
            raise ValueError("repository_root must be an existing directory.")
        self.repository_root = root
        self.artifact_root = root / ".agent-artifacts"

    @staticmethod
    def _canonical_json(value: Any) -> bytes:
        try:
            return (
                json.dumps(
                    value,
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                    allow_nan=False,
                )
                + "\n"
            ).encode("utf-8", "strict")
        except (TypeError, ValueError, UnicodeEncodeError):
            raise AgentArtifactVerificationError("The artifact manifest is not canonical JSON.") from None

    @staticmethod
    def _expected_summary_preview(content: str) -> str:
        """Mirror runtime truncation and message-ledger whitespace normalization."""
        summary = content
        if len(summary) > _MAX_RESULT_SUMMARY_CHARS:
            summary = (
                summary[:_RESULT_SUMMARY_PREFIX_CHARS].rstrip()
                + _RESULT_SUMMARY_SUFFIX
            )
        # AgentMessageLedger._clean_text stores the stripped summary, while the
        # immutable artifact intentionally preserves the model's original bytes.
        return summary.strip()

    @staticmethod
    def _read_regular_file(path: Path, *, maximum: int, label: str) -> bytes:
        try:
            details_before = path.lstat()
        except OSError:
            raise AgentArtifactVerificationError(f"The {label} file is missing or unreadable.") from None
        if stat.S_ISLNK(details_before.st_mode) or not stat.S_ISREG(details_before.st_mode):
            raise AgentArtifactVerificationError(f"The {label} path is not a regular file.")
        if details_before.st_size > maximum:
            raise AgentArtifactVerificationError(f"The {label} file exceeds its configured byte limit.")

        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
        try:
            descriptor = os.open(str(path), flags)
        except OSError:
            raise AgentArtifactVerificationError(f"The {label} file could not be opened safely.") from None
        try:
            details_after = os.fstat(descriptor)
            if (
                not stat.S_ISREG(details_after.st_mode)
                or details_after.st_size > maximum
                or details_after.st_ino != details_before.st_ino
                or details_after.st_dev != details_before.st_dev
            ):
                raise AgentArtifactVerificationError(f"The {label} file changed during verification.")
            with os.fdopen(descriptor, "rb") as stream:
                descriptor = -1
                data = stream.read(maximum + 1)
            if len(data) > maximum:
                raise AgentArtifactVerificationError(f"The {label} file exceeds its configured byte limit.")
            return data
        except OSError:
            raise AgentArtifactVerificationError(f"The {label} file could not be read completely.") from None
        finally:
            if descriptor >= 0:
                os.close(descriptor)

    @staticmethod
    def _plain_directory(path: Path, *, label: str) -> None:
        try:
            details = path.lstat()
        except OSError:
            raise AgentArtifactVerificationError(f"The {label} directory is missing.") from None
        if stat.S_ISLNK(details.st_mode) or not stat.S_ISDIR(details.st_mode):
            raise AgentArtifactVerificationError(f"The {label} path is not a regular directory.")

    @staticmethod
    def _run_identity(run: Any) -> dict[str, str]:
        if not isinstance(run, dict):
            raise AgentArtifactVerificationError("The source-bound run record is malformed.")
        run_id = run.get("run_id")
        try:
            if not isinstance(run_id, str) or str(uuid.UUID(run_id)) != run_id:
                raise ValueError
        except (ValueError, TypeError, AttributeError):
            raise AgentArtifactVerificationError("The source-bound run identifier is invalid.") from None

        identity = {
            "run_id": run_id,
            "agent_id": run.get("agent_id"),
            "provider_name": run.get("provider_snapshot"),
            "model_name": run.get("model_snapshot"),
            "source_branch": run.get("source_branch"),
            "source_sha": run.get("source_sha"),
            "task_contract_sha256": run.get("task_contract_sha256"),
        }
        for field in ("agent_id", "provider_name", "model_name"):
            value = identity[field]
            if not isinstance(value, str) or not value or len(value) > 160:
                raise AgentArtifactVerificationError(f"The run {field} metadata is invalid.")
        if (
            not isinstance(identity["source_branch"], str)
            or not identity["source_branch"]
            or len(identity["source_branch"]) > 128
            or any(ord(char) < 32 or ord(char) == 127 for char in identity["source_branch"])
        ):
            raise AgentArtifactVerificationError("The run source branch is invalid.")
        if not isinstance(identity["source_sha"], str) or not _SHA_RE.fullmatch(identity["source_sha"]):
            raise AgentArtifactVerificationError("The run source commit is invalid.")
        if (
            not isinstance(identity["task_contract_sha256"], str)
            or not _SHA256_RE.fullmatch(identity["task_contract_sha256"])
        ):
            raise AgentArtifactVerificationError("The run task-contract digest is invalid.")
        return identity  # type: ignore[return-value]

    def verify(self, *, run: Any, message: Any) -> VerifiedAgentArtifact:
        """Verify exactly one task-result artifact against its immutable run snapshot."""
        identity = self._run_identity(run)
        if not isinstance(message, dict) or message.get("message_type") != "task_result":
            raise AgentArtifactVerificationError("The review message is not a task_result envelope.")
        if (
            message.get("sender_agent_id") != identity["agent_id"]
            or message.get("recipient_agent_id") != "reviewer"
            or message.get("correlation_id") != run.get("correlation_id")
            or message.get("status") not in {"recorded", "acknowledged"}
        ):
            raise AgentArtifactVerificationError("The artifact message identity does not match the run.")

        payload = message.get("payload")
        if (
            not isinstance(payload, dict)
            or not isinstance(payload.get("summary"), str)
            or not isinstance(payload.get("artifact_refs"), list)
            or len(payload["artifact_refs"]) != 1
            or not isinstance(payload["artifact_refs"][0], str)
        ):
            raise AgentArtifactVerificationError("Exactly one valid artifact reference is required.")

        reference = payload["artifact_refs"][0]
        match = _REFERENCE_RE.fullmatch(reference)
        if not match or match.group(1) != identity["run_id"]:
            raise AgentArtifactVerificationError("The artifact reference does not identify this run.")
        expected_artifact_sha = match.group(2)

        self._plain_directory(self.artifact_root, label="artifact root")
        run_dir = self.artifact_root / identity["run_id"]
        self._plain_directory(run_dir, label="run artifact")

        manifest_bytes = self._read_regular_file(
            run_dir / _MANIFEST_NAME,
            maximum=_MAX_MANIFEST_BYTES,
            label="provenance manifest",
        )
        artifact_bytes = self._read_regular_file(
            run_dir / _RESULT_NAME,
            maximum=_MAX_ARTIFACT_BYTES,
            label="result artifact",
        )

        try:
            manifest = json.loads(manifest_bytes.decode("utf-8", "strict"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise AgentArtifactVerificationError("The provenance manifest is not valid UTF-8 JSON.") from None
        if not isinstance(manifest, dict) or self._canonical_json(manifest) != manifest_bytes:
            raise AgentArtifactVerificationError("The provenance manifest is not in canonical JSON form.")

        if set(manifest) != {
            "manifest_version",
            "run_id",
            "agent_id",
            "provider_name",
            "model_name",
            "source_branch",
            "source_sha",
            "task_contract_sha256",
            "artifacts",
        }:
            raise AgentArtifactVerificationError("The provenance manifest has unexpected or missing fields.")
        for field in (
            "run_id",
            "agent_id",
            "provider_name",
            "model_name",
            "source_branch",
            "source_sha",
            "task_contract_sha256",
        ):
            if manifest.get(field) != identity[field]:
                raise AgentArtifactVerificationError(f"The manifest {field} does not match the immutable run.")
        if manifest.get("manifest_version") != "agent-artifact-manifest-v1":
            raise AgentArtifactVerificationError("The artifact manifest version is unsupported.")

        artifacts = manifest.get("artifacts")
        if not isinstance(artifacts, list) or len(artifacts) != 1 or not isinstance(artifacts[0], dict):
            raise AgentArtifactVerificationError("The manifest must describe exactly one result artifact.")
        entry = artifacts[0]
        if set(entry) != {"path", "media_type", "size_bytes", "sha256"}:
            raise AgentArtifactVerificationError("The manifest artifact entry has unexpected or missing fields.")
        if entry.get("path") != _RESULT_NAME or entry.get("media_type") != "text/markdown; charset=utf-8":
            raise AgentArtifactVerificationError("The manifest artifact path or media type is not permitted.")
        if (
            isinstance(entry.get("size_bytes"), bool)
            or not isinstance(entry.get("size_bytes"), int)
            or entry["size_bytes"] != len(artifact_bytes)
        ):
            raise AgentArtifactVerificationError("The artifact byte count does not match the manifest.")
        declared_sha = entry.get("sha256")
        if not isinstance(declared_sha, str) or not _SHA256_RE.fullmatch(declared_sha):
            raise AgentArtifactVerificationError("The manifest artifact digest is malformed.")

        actual_sha = hashlib.sha256(artifact_bytes).hexdigest()
        if actual_sha != expected_artifact_sha or actual_sha != declared_sha:
            raise AgentArtifactVerificationError("The artifact SHA-256 does not match its reference and manifest.")
        if b"\x00" in artifact_bytes:
            raise AgentArtifactVerificationError("The result artifact contains binary NUL bytes.")
        try:
            content = artifact_bytes.decode("utf-8", "strict")
        except UnicodeDecodeError:
            raise AgentArtifactVerificationError("The result artifact is not valid UTF-8.") from None
        expected_summary = self._expected_summary_preview(content)
        if not expected_summary or expected_summary != payload["summary"]:
            raise AgentArtifactVerificationError(
                "The task-result summary preview does not exactly match the authenticated artifact content."
            )

        return VerifiedAgentArtifact(
            run_id=identity["run_id"],
            relative_path=f".agent-artifacts/{identity['run_id']}/{_RESULT_NAME}",
            sha256=actual_sha,
            size_bytes=len(artifact_bytes),
            content=content,
            provider_name=identity["provider_name"],
            model_name=identity["model_name"],
        )

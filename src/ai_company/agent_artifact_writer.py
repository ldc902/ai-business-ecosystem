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
_MAX_ARTIFACT_BYTES = 64 * 1024
_RESULT_NAME = "result.md"
_MANIFEST_NAME = "manifest.json"


class AgentArtifactWriterError(RuntimeError):
    """A bounded local artifact write failed without changing repository source files."""


@dataclass(frozen=True, slots=True)
class AgentArtifactReference:
    """Immutable receipt for one persisted local agent result."""

    reference: str
    relative_path: str
    manifest_relative_path: str
    sha256: str
    manifest_sha256: str
    size_bytes: int


class LocalAgentArtifactWriter:
    """Persist one immutable result per run under the fixed .agent-artifacts directory.

    The writer has no caller-selected output filename or subdirectory. The run UUID
    determines the only output directory, and the only permitted files are result.md
    and manifest.json. Files are created exclusively and never overwritten. A retry
    may reuse an existing pair only when both bytes exactly match the expected result
    and source provenance.
    """

    def __init__(self, repository_root: str | Path) -> None:
        try:
            root = Path(repository_root).expanduser().resolve(strict=True)
        except (OSError, RuntimeError):
            raise ValueError("repository_root must be an existing directory.") from None
        if not root.is_dir():
            raise ValueError("repository_root must be an existing directory.")
        artifact_root = root / ".agent-artifacts"
        if artifact_root.is_symlink():
            raise ValueError("The local artifact directory cannot be a symbolic link.")
        self.repository_root = root
        self.artifact_root = artifact_root

    @staticmethod
    def _request_metadata(request: Any) -> dict[str, str]:
        run_id = getattr(request, "run_id", None)
        source_branch = getattr(request, "source_branch", None)
        source_sha = getattr(request, "source_sha", None)
        contract_sha = getattr(request, "task_contract_sha256", None)
        agent_id = getattr(request, "agent_id", None)
        provider_name = getattr(request, "provider_name", None)
        model_name = getattr(request, "model_name", None)
        try:
            if not isinstance(run_id, str) or str(uuid.UUID(run_id)) != run_id:
                raise ValueError
        except (ValueError, AttributeError, TypeError):
            raise AgentArtifactWriterError("The run identifier is not a canonical UUID.") from None
        if (
            not isinstance(source_branch, str)
            or not source_branch
            or len(source_branch) > 128
            or any(ord(char) < 32 or ord(char) == 127 for char in source_branch)
        ):
            raise AgentArtifactWriterError("The source branch metadata is invalid.")
        if not isinstance(source_sha, str) or not _SHA_RE.fullmatch(source_sha):
            raise AgentArtifactWriterError("The source commit metadata is invalid.")
        if not isinstance(contract_sha, str) or not _SHA256_RE.fullmatch(contract_sha):
            raise AgentArtifactWriterError("The task-contract digest is invalid.")
        for value, label, maximum in (
            (agent_id, "agent", 64),
            (provider_name, "provider", 64),
            (model_name, "model", 160),
        ):
            if (
                not isinstance(value, str)
                or not value
                or len(value) > maximum
                or any(ord(char) < 32 or ord(char) == 127 for char in value)
            ):
                raise AgentArtifactWriterError(f"The {label} metadata is invalid.")
        return {
            "run_id": run_id,
            "source_branch": source_branch,
            "source_sha": source_sha,
            "task_contract_sha256": contract_sha,
            "agent_id": agent_id,
            "provider_name": provider_name,
            "model_name": model_name,
        }

    @staticmethod
    def _ensure_plain_directory(path: Path, *, create: bool) -> None:
        if path.is_symlink():
            raise AgentArtifactWriterError("Symbolic-link directories are not valid artifact destinations.")
        if not path.exists() and create:
            try:
                path.mkdir(mode=0o700)
            except FileExistsError:
                pass
            except OSError:
                raise AgentArtifactWriterError("The local artifact directory could not be created safely.") from None
        if path.is_symlink() or not path.is_dir():
            raise AgentArtifactWriterError("The local artifact destination is not a regular directory.")

    @staticmethod
    def _read_regular_file(path: Path) -> bytes:
        if path.is_symlink():
            raise AgentArtifactWriterError("Symbolic-link artifact files are not readable.")
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
        try:
            descriptor = os.open(str(path), flags)
        except OSError:
            raise AgentArtifactWriterError("An existing artifact file could not be read safely.") from None
        try:
            details = os.fstat(descriptor)
            if not stat.S_ISREG(details.st_mode) or details.st_size > _MAX_ARTIFACT_BYTES + 8192:
                raise AgentArtifactWriterError("An existing artifact is not a bounded regular file.")
            with os.fdopen(descriptor, "rb") as stream:
                descriptor = -1
                value = stream.read(_MAX_ARTIFACT_BYTES + 8193)
            if len(value) > _MAX_ARTIFACT_BYTES + 8192:
                raise AgentArtifactWriterError("An existing artifact exceeds the configured byte limit.")
            return value
        finally:
            if descriptor >= 0:
                os.close(descriptor)

    @staticmethod
    def _create_exclusive_file(path: Path, content: bytes) -> None:
        flags = (
            os.O_WRONLY
            | os.O_CREAT
            | os.O_EXCL
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_BINARY", 0)
        )
        try:
            descriptor = os.open(str(path), flags, 0o600)
        except FileExistsError:
            raise AgentArtifactWriterError("An artifact already exists; overwriting is forbidden.") from None
        except OSError:
            raise AgentArtifactWriterError("The artifact file could not be created safely.") from None
        created = True
        try:
            with os.fdopen(descriptor, "wb") as stream:
                descriptor = -1
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
        except OSError:
            if created and path.exists() and not path.is_symlink():
                try:
                    path.unlink()
                except OSError:
                    pass
            raise AgentArtifactWriterError("The artifact file could not be written completely.") from None
        finally:
            if descriptor >= 0:
                os.close(descriptor)

    def _existing_result(
        self,
        run_dir: Path,
        *,
        metadata: dict[str, str],
        artifact_bytes: bytes,
        manifest_bytes: bytes,
    ) -> AgentArtifactReference:
        result_path = run_dir / _RESULT_NAME
        manifest_path = run_dir / _MANIFEST_NAME
        existing_result = self._read_regular_file(result_path)
        existing_manifest = self._read_regular_file(manifest_path)
        if existing_result != artifact_bytes or existing_manifest != manifest_bytes:
            raise AgentArtifactWriterError(
                "A prior artifact for this run does not match the current output and provenance."
            )
        digest = hashlib.sha256(artifact_bytes).hexdigest()
        manifest_digest = hashlib.sha256(manifest_bytes).hexdigest()
        run_id = metadata["run_id"]
        prefix = f".agent-artifacts/{run_id}"
        return AgentArtifactReference(
            reference=f"local-artifact:{run_id}:{digest}",
            relative_path=f"{prefix}/{_RESULT_NAME}",
            manifest_relative_path=f"{prefix}/{_MANIFEST_NAME}",
            sha256=digest,
            manifest_sha256=manifest_digest,
            size_bytes=len(artifact_bytes),
        )

    def write(self, request: Any, text: str) -> AgentArtifactReference:
        """Write a bounded UTF-8 Markdown result and a deterministic provenance manifest."""
        metadata = self._request_metadata(request)
        if not isinstance(text, str) or not text.strip() or "\x00" in text:
            raise AgentArtifactWriterError("The artifact must be non-empty UTF-8 text without NUL bytes.")
        try:
            artifact_bytes = text.encode("utf-8", "strict")
        except UnicodeEncodeError:
            raise AgentArtifactWriterError("The artifact could not be encoded as UTF-8.") from None
        if len(artifact_bytes) > _MAX_ARTIFACT_BYTES:
            raise AgentArtifactWriterError("The artifact exceeds the 64 KiB output limit.")

        digest = hashlib.sha256(artifact_bytes).hexdigest()
        manifest = {
            "manifest_version": "agent-artifact-manifest-v1",
            "run_id": metadata["run_id"],
            "agent_id": metadata["agent_id"],
            "provider_name": metadata["provider_name"],
            "model_name": metadata["model_name"],
            "source_branch": metadata["source_branch"],
            "source_sha": metadata["source_sha"],
            "task_contract_sha256": metadata["task_contract_sha256"],
            "artifacts": [
                {
                    "path": _RESULT_NAME,
                    "media_type": "text/markdown; charset=utf-8",
                    "size_bytes": len(artifact_bytes),
                    "sha256": digest,
                }
            ],
        }
        manifest_bytes = (
            json.dumps(
                manifest,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
                allow_nan=False,
            )
            + "\n"
        ).encode("utf-8")
        if len(manifest_bytes) > 8192:
            raise AgentArtifactWriterError("The provenance manifest exceeds its byte limit.")

        self._ensure_plain_directory(self.artifact_root, create=True)
        run_dir = self.artifact_root / metadata["run_id"]
        if run_dir.exists() or run_dir.is_symlink():
            self._ensure_plain_directory(run_dir, create=False)
            return self._existing_result(
                run_dir,
                metadata=metadata,
                artifact_bytes=artifact_bytes,
                manifest_bytes=manifest_bytes,
            )
        self._ensure_plain_directory(run_dir, create=True)
        result_path = run_dir / _RESULT_NAME
        manifest_path = run_dir / _MANIFEST_NAME
        result_created = False
        try:
            self._create_exclusive_file(result_path, artifact_bytes)
            result_created = True
            self._create_exclusive_file(manifest_path, manifest_bytes)
        except AgentArtifactWriterError:
            # Clean up only the result file created by this invocation.
            if result_created and result_path.exists() and not result_path.is_symlink() and not manifest_path.exists():
                try:
                    result_path.unlink()
                    run_dir.rmdir()
                except OSError:
                    pass
            raise

        return self._existing_result(
            run_dir,
            metadata=metadata,
            artifact_bytes=artifact_bytes,
            manifest_bytes=manifest_bytes,
        )

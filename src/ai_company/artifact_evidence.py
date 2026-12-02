from __future__ import annotations

import hashlib
import os
import stat
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any


MAX_ARTIFACT_BYTES = 16_384


class ArtifactEvidenceError(ValueError):
    """An artifact reference is outside its task scope or cannot be read safely."""


@dataclass(frozen=True, slots=True)
class ReadOnlyArtifactEvidence:
    artifact_ref: str
    sha256: str
    byte_length: int
    text: str


class ReadOnlyArtifactEvidenceReader:
    """Read small UTF-8 files strictly within one configured local workspace.

    This component never writes or executes files. It accepts only exact relative paths
    from a run's immutable path_allowlist, rejects symlinks and traversal, limits bytes,
    and returns a SHA-256 digest of the exact bytes read.
    """

    def __init__(
        self,
        workspace_root: str,
        *,
        max_artifact_bytes: int = MAX_ARTIFACT_BYTES,
    ) -> None:
        if not isinstance(workspace_root, str) or not workspace_root.strip():
            raise ValueError("workspace_root must be a non-empty configured path.")
        if (
            isinstance(max_artifact_bytes, bool)
            or not isinstance(max_artifact_bytes, int)
            or not 1 <= max_artifact_bytes <= 65_536
        ):
            raise ValueError("max_artifact_bytes must be between 1 and 65536.")
        try:
            root = Path(workspace_root).expanduser().resolve(strict=True)
        except (OSError, RuntimeError):
            raise ValueError("Configured artifact workspace cannot be resolved.") from None
        if not root.is_dir():
            raise ValueError("Configured artifact workspace must be a directory.")
        self.workspace_root = root
        self.max_artifact_bytes = max_artifact_bytes

    @staticmethod
    def _validate_reference(artifact_ref: Any) -> str:
        if (
            not isinstance(artifact_ref, str)
            or not artifact_ref
            or len(artifact_ref) > 240
            or "\\" in artifact_ref
            or "\x00" in artifact_ref
        ):
            raise ArtifactEvidenceError("Artifact reference is not a safe relative path.")
        parsed = PurePosixPath(artifact_ref)
        if (
            parsed.is_absolute()
            or not parsed.parts
            or any(part in {"", ".", ".."} for part in parsed.parts)
            or parsed.as_posix() != artifact_ref
            or any(ord(char) < 32 or ord(char) == 127 for char in artifact_ref)
        ):
            raise ArtifactEvidenceError("Artifact reference is not a safe relative path.")
        return artifact_ref

    def read_text(
        self,
        artifact_ref: str,
        *,
        path_allowlist: list[str] | tuple[str, ...],
    ) -> ReadOnlyArtifactEvidence:
        clean_ref = self._validate_reference(artifact_ref)
        if (
            not isinstance(path_allowlist, (list, tuple))
            or clean_ref not in path_allowlist
        ):
            raise ArtifactEvidenceError("Artifact reference is not in the exact task path allowlist.")

        current = self.workspace_root
        try:
            for part in PurePosixPath(clean_ref).parts:
                current = current / part
                if current.is_symlink():
                    raise ArtifactEvidenceError("Symlink artifacts are not readable.")
            resolved = current.resolve(strict=True)
            if not resolved.is_relative_to(self.workspace_root):
                raise ArtifactEvidenceError("Artifact resolves outside the configured workspace.")
            metadata = resolved.stat()
            if not stat.S_ISREG(metadata.st_mode):
                raise ArtifactEvidenceError("Only regular artifact files can be inspected.")
            if metadata.st_size > self.max_artifact_bytes:
                raise ArtifactEvidenceError("Artifact exceeds the configured read-size limit.")

            flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
            descriptor = os.open(resolved, flags)
            try:
                with os.fdopen(descriptor, "rb", closefd=True) as stream:
                    descriptor = -1
                    raw = stream.read(self.max_artifact_bytes + 1)
            finally:
                if descriptor >= 0:
                    os.close(descriptor)
        except ArtifactEvidenceError:
            raise
        except (OSError, RuntimeError, ValueError):
            raise ArtifactEvidenceError("Artifact could not be read within the configured workspace.") from None

        if len(raw) > self.max_artifact_bytes:
            raise ArtifactEvidenceError("Artifact exceeds the configured read-size limit.")
        digest = hashlib.sha256(raw).hexdigest()
        try:
            text = raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            raise ArtifactEvidenceError("Only valid UTF-8 text artifacts are supported.") from None
        if any(
            (ord(char) < 32 and char not in (chr(9), chr(10), chr(13)))
            or ord(char) == 127
            for char in text
        ):
            raise ArtifactEvidenceError("Artifact text contains unsupported control characters.")

        return ReadOnlyArtifactEvidence(
            artifact_ref=clean_ref,
            sha256=digest,
            byte_length=len(raw),
            text=text,
        )

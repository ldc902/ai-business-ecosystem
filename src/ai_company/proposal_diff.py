from __future__ import annotations

import difflib
import hashlib
import os
import re
import subprocess
from pathlib import Path
from typing import Any, Mapping

from .development.contracts import DevelopmentContractError, ProposedFileChange
from .proposal_artifacts import ProposalArtifactError, ProposalArtifactStore


_GIT_SHA = re.compile(r"^[a-f0-9]{40}$")
_MAX_FILE_BYTES = 1_000_000
_MAX_DIFF_BYTES = 65_536


class ProposalDiffError(ValueError):
    """A proposal cannot be safely compared with its exact source revision."""


class ProposalDiffUnavailable(ProposalDiffError):
    """A trusted, exact source checkout is not available for the proposal repository."""


class ProposalDiffBuilder:
    """Build bounded, read-only unified diffs from a verified Git commit.

    Repository paths are supplied by trusted server configuration and keyed by the exact
    repository URL stored with each proposal. No API request can select a filesystem path.
    Git commands only inspect objects; this class never checks out files or writes a patch.
    """

    def __init__(
        self,
        artifact_store: ProposalArtifactStore,
        repository_checkouts: Mapping[str, str | Path],
        *,
        command_timeout_seconds: float = 5.0,
    ) -> None:
        if not isinstance(artifact_store, ProposalArtifactStore):
            raise TypeError("artifact_store must be a ProposalArtifactStore.")
        if not isinstance(repository_checkouts, Mapping):
            raise TypeError("repository_checkouts must be a trusted repository URL mapping.")
        if (
            isinstance(command_timeout_seconds, bool)
            or not isinstance(command_timeout_seconds, (int, float))
            or not 0.1 <= command_timeout_seconds <= 30
        ):
            raise ValueError("command_timeout_seconds must be between 0.1 and 30 seconds.")
        resolved: dict[str, Path] = {}
        for repository_url, path in repository_checkouts.items():
            if not isinstance(repository_url, str) or not repository_url.strip():
                raise ValueError("Repository checkout map contains an invalid URL.")
            checkout = Path(path).expanduser().resolve()
            if not checkout.is_dir():
                raise ValueError("Configured repository checkout must be an existing directory.")
            resolved[repository_url] = checkout
        self._artifact_store = artifact_store
        self._repository_checkouts = resolved
        self._command_timeout_seconds = float(command_timeout_seconds)

    def _git(self, checkout: Path, *arguments: str, allow_missing: bool = False) -> bytes | None:
        # Git honors several environment variables that can redirect repository and
        # object lookup. Do not inherit them from the hosting process; the configured
        # checkout path is the sole repository selector for this read-only operation.
        environment = {
            key: value for key, value in os.environ.items() if not key.startswith("GIT_")
        }
        environment.update(
            {
                "GIT_OPTIONAL_LOCKS": "0",
                "GIT_TERMINAL_PROMPT": "0",
                "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_CONFIG_GLOBAL": os.devnull,
                "GIT_NO_REPLACE_OBJECTS": "1",
                "GIT_PAGER": "cat",
                "LC_ALL": "C",
            }
        )
        try:
            completed = subprocess.run(
                ["git", "-C", str(checkout), *arguments],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=environment,
                timeout=self._command_timeout_seconds,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            raise ProposalDiffUnavailable(
                "The configured read-only source checkout is unavailable."
            ) from None
        if completed.returncode != 0:
            if allow_missing:
                return None
            raise ProposalDiffUnavailable(
                "Git could not verify or read the pinned source revision."
            )
        return completed.stdout

    def _verified_checkout(self, metadata: dict[str, Any]) -> tuple[Path, str]:
        repository_url = metadata.get("repository_url")
        source_sha = metadata.get("source_sha")
        if not isinstance(repository_url, str) or repository_url not in self._repository_checkouts:
            raise ProposalDiffUnavailable(
                "No trusted read-only checkout is configured for this repository."
            )
        if not isinstance(source_sha, str) or not _GIT_SHA.fullmatch(source_sha):
            raise ProposalDiffError("Proposal source revision is invalid.")
        checkout = self._repository_checkouts[repository_url]
        root_bytes = self._git(checkout, "rev-parse", "--show-toplevel")
        if not root_bytes:
            raise ProposalDiffUnavailable("Configured repository checkout is not a Git repository.")
        root = Path(root_bytes.decode("utf-8", errors="strict").strip()).resolve()
        if root != checkout:
            raise ProposalDiffUnavailable(
                "Configured repository path is not the Git worktree root."
            )
        verified = self._git(
            checkout,
            "rev-parse",
            "--verify",
            f"{source_sha}^{{commit}}",
            allow_missing=True,
        )
        if not verified or verified.decode("ascii", errors="strict").strip() != source_sha:
            raise ProposalDiffUnavailable(
                "The exact proposal source commit is unavailable in the configured checkout."
            )
        return checkout, source_sha

    def _source_blob(self, checkout: Path, source_sha: str, path: str, operation: str) -> str:
        try:
            # Treat the validated repository path as a literal pathspec, not a glob or
            # Git pathspec expression.
            entry_output = self._git(
                checkout, "ls-tree", "-z", source_sha, "--", f":(literal){path}"
            )
        except ProposalDiffUnavailable:
            raise
        entries = [item for item in (entry_output or b"").split(b"\x00") if item]
        parsed: list[tuple[str, str, str, str]] = []
        for entry in entries:
            if b"\t" not in entry:
                raise ProposalDiffError("Pinned source tree entry is malformed.")
            header, entry_path = entry.split(b"\t", 1)
            try:
                mode, kind, object_sha = header.decode("ascii").split(" ")
                name = entry_path.decode("utf-8", errors="strict")
            except (UnicodeDecodeError, ValueError):
                raise ProposalDiffError("Pinned source tree entry is malformed.") from None
            if name == path:
                parsed.append((mode, kind, object_sha, name))
        if len(parsed) > 1:
            raise ProposalDiffError("Pinned source path resolved to multiple Git entries.")
        if operation == "create":
            if parsed:
                raise ProposalDiffError(
                    "A proposed create path already exists at the pinned source SHA."
                )
            return ""
        if operation != "modify":
            raise ProposalDiffError("Proposal operation is not supported for diff review.")
        if not parsed:
            raise ProposalDiffError(
                "A proposed modify path does not exist at the pinned source SHA."
            )
        mode, kind, blob_sha, _name = parsed[0]
        if kind != "blob" or mode not in {"100644", "100755"}:
            raise ProposalDiffError(
                "Only regular text files can be compared; symlinks and submodules are blocked."
            )
        size_bytes = self._git(checkout, "cat-file", "-s", blob_sha)
        try:
            source_size = int((size_bytes or b"").decode("ascii").strip())
        except (ValueError, UnicodeDecodeError):
            raise ProposalDiffError("Pinned source blob size is invalid.") from None
        if source_size > _MAX_FILE_BYTES:
            raise ProposalDiffError("Pinned source file exceeds the 1 MB review limit.")
        blob = self._git(checkout, "cat-file", "blob", blob_sha)
        try:
            source_text = (blob or b"").decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            raise ProposalDiffError(
                "Binary or non-UTF-8 source files cannot be previewed."
            ) from None
        if "\x00" in source_text:
            raise ProposalDiffError("Binary source files containing NUL bytes cannot be previewed.")
        return source_text

    @staticmethod
    def _validate_proposal_content(
        manifest: list[dict[str, Any]],
        content_records: list[dict[str, Any]],
    ) -> None:
        if len(manifest) != len(content_records):
            raise ProposalDiffError("Proposal manifest and content records do not match.")
        manifest_by_path = {item.get("path"): item for item in manifest if isinstance(item, dict)}
        if len(manifest_by_path) != len(manifest):
            raise ProposalDiffError("Proposal manifest is corrupt.")
        content_paths: set[str] = set()
        for item in content_records:
            if not isinstance(item, dict):
                raise ProposalDiffError("Proposal content record is corrupt.")
            content = item.get("content")
            path = item.get("path")
            if not isinstance(content, str) or not isinstance(path, str):
                raise ProposalDiffError("Proposal content record is corrupt.")
            has_control_characters = any(
                ord(character) < 32 or ord(character) == 127 for character in path
            )
            if path in content_paths or has_control_characters:
                raise ProposalDiffError(
                    "Proposal paths must be unique and contain no control characters."
                )
            content_paths.add(path)
            try:
                ProposedFileChange(
                    path=path,
                    operation=item.get("operation"),
                    content_sha256=item.get("content_sha256"),
                    content_bytes=item.get("content_bytes"),
                )
            except DevelopmentContractError as exc:
                raise ProposalDiffError(str(exc)) from None
            digest = hashlib.sha256(content.encode("utf-8", errors="strict")).hexdigest()
            byte_count = len(content.encode("utf-8"))
            manifest_item = manifest_by_path.get(path)
            if (
                digest != item.get("content_sha256")
                or byte_count != item.get("content_bytes")
                or manifest_item is None
                or manifest_item.get("content_sha256") != digest
                or manifest_item.get("content_bytes") != byte_count
                or manifest_item.get("operation") != item.get("operation")
            ):
                raise ProposalDiffError("Proposal content does not match its immutable manifest.")

    def build_diff(self, proposal_id: str, *, max_bytes: int = 65_536) -> dict[str, Any]:
        """Build a bounded unified diff against the exact stored source commit, read-only."""
        if (
            isinstance(max_bytes, bool)
            or not isinstance(max_bytes, int)
            or not 1 <= max_bytes <= _MAX_DIFF_BYTES
        ):
            raise ProposalDiffError("max_bytes must be between 1 and 65536.")
        try:
            metadata = self._artifact_store.get_metadata(proposal_id)
            content_records = self._artifact_store._load_content_for_validation(proposal_id)
        except ProposalArtifactError as exc:
            raise ProposalDiffError(str(exc)) from None
        manifest = metadata.get("manifest")
        if not isinstance(manifest, list) or not isinstance(content_records, list):
            raise ProposalDiffError("Proposal manifest or contents are invalid.")
        self._validate_proposal_content(manifest, content_records)
        checkout, source_sha = self._verified_checkout(metadata)

        diffs: list[dict[str, Any]] = []
        returned_bytes = 0
        total_diff_bytes = 0
        truncated = False
        for item in sorted(content_records, key=lambda value: value["path"].casefold()):
            path = item["path"]
            old_text = self._source_blob(checkout, source_sha, path, item["operation"])
            new_text = item["content"]
            patch = "".join(
                difflib.unified_diff(
                    old_text.splitlines(keepends=True),
                    new_text.splitlines(keepends=True),
                    fromfile=f"a/{path}",
                    tofile=f"b/{path}",
                )
            )
            encoded = patch.encode("utf-8")
            total_diff_bytes += len(encoded)
            remaining = max_bytes - returned_bytes
            preview = encoded[:remaining].decode("utf-8", errors="ignore")
            preview_bytes = len(preview.encode("utf-8"))
            returned_bytes += preview_bytes
            file_truncated = preview_bytes < len(encoded)
            truncated = truncated or file_truncated
            diffs.append(
                {
                    "path": path,
                    "operation": item["operation"],
                    "source_content_sha256": (
                        hashlib.sha256(old_text.encode("utf-8")).hexdigest() if old_text else None
                    ),
                    "proposed_content_sha256": item["content_sha256"],
                    "patch": preview,
                    "patch_bytes": len(encoded),
                    "returned_bytes": preview_bytes,
                    "truncated": file_truncated,
                }
            )
        return {
            "proposal_id": metadata["proposal_id"],
            "artifact_sha256": metadata["artifact_sha256"],
            "repository_url": metadata["repository_url"],
            "source_branch": metadata["source_branch"],
            "source_sha": source_sha,
            "max_bytes": max_bytes,
            "total_diff_bytes": total_diff_bytes,
            "returned_bytes": returned_bytes,
            "truncated": truncated,
            "read_only": True,
            "files": diffs,
        }

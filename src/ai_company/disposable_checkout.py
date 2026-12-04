from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import stat
import tarfile
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from time import monotonic
from typing import Any

from .agent_patch_workspace import (
    PatchWorkspaceReference,
    _canonical_json,
    _canonical_uuid,
    _ensure_directory,
    _is_link_or_reparse_point,
    _regular_file_bytes,
    _write_exclusive_file,
)
from .bounded_git import (
    BoundedGitCommandError,
    GitCommandTimeoutError,
    GitOutputLimitError,
    run_bounded_git,
)


_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_MAX_TREE_ENTRIES = 20_000
_MAX_TREE_LIST_BYTES = 16 * 1024 * 1024
_MAX_ARCHIVE_BYTES = 192 * 1024 * 1024
_MAX_FILE_BYTES = 32 * 1024 * 1024
_MAX_TOTAL_BYTES = 128 * 1024 * 1024
_MAX_RECEIPT_BYTES = 8 * 1024 * 1024
_MAX_OPERATION_SECONDS = 180.0
_MAX_GIT_COMMAND_SECONDS = 10.0


class DisposableCheckoutError(RuntimeError):
    """A full disposable checkout could not be reconstructed safely."""


class DisposableCheckoutConflict(DisposableCheckoutError):
    """The source, patch snapshot, or existing checkout conflicts with the request."""


@dataclass(frozen=True, slots=True)
class DisposableCheckoutReference:
    """Metadata-only receipt for a complete, non-executable candidate project checkout."""

    run_id: str
    patch_bundle_id: str
    manifest_proposal_id: str
    source_sha: str
    workspace_path: str
    receipt_sha256: str
    source_file_count: int
    effective_file_count: int
    source_bytes: int
    effective_bytes: int
    patch_file_count: int
    created: bool
    owner_approval_required: bool = True
    execution_authorized: bool = False
    patch_application_enabled: bool = False
    code_executed: bool = False
    source_repository_modified: bool = False

    def to_dict(self) -> dict[str, object]:
        return {
            "run_id": self.run_id,
            "patch_bundle_id": self.patch_bundle_id,
            "manifest_proposal_id": self.manifest_proposal_id,
            "source_sha": self.source_sha,
            "workspace_path": self.workspace_path,
            "receipt_sha256": self.receipt_sha256,
            "source_file_count": self.source_file_count,
            "effective_file_count": self.effective_file_count,
            "source_bytes": self.source_bytes,
            "effective_bytes": self.effective_bytes,
            "patch_file_count": self.patch_file_count,
            "created": self.created,
            "owner_approval_required": self.owner_approval_required,
            "execution_authorized": self.execution_authorized,
            "patch_application_enabled": self.patch_application_enabled,
            "code_executed": self.code_executed,
            "source_repository_modified": self.source_repository_modified,
        }


def _safe_checkout_path(value: object) -> str:
    """Validate a Git path for safe, portable materialization on Windows and POSIX."""
    if (
        not isinstance(value, str)
        or not value
        or len(value) > 512
        or value.startswith("/")
        or "\\" in value
        or "\x00" in value
        or unicodedata.normalize("NFC", value) != value
        or any(ord(char) < 32 or ord(char) == 127 for char in value)
    ):
        raise DisposableCheckoutError("The pinned source contains an invalid repository path.")

    parts = value.split("/")
    if parts[0].casefold() == "receipt.json":
        raise DisposableCheckoutConflict(
            "The source path collides with the reserved checkout receipt namespace."
        )
    if any(part in {"", ".", ".."} for part in parts):
        raise DisposableCheckoutError("The pinned source contains an unsafe repository path.")
    for part in parts:
        if any(char in part for char in '<>:"|?*') or part.endswith((" ", ".")):
            raise DisposableCheckoutError(
                "The pinned source contains a non-portable repository path."
            )
        folded = part.casefold()
        if folded in {
            ".git", ".env", ".ssh", ".aws", ".azure", ".kube", "secrets", "credentials",
            "id_rsa", "id_ed25519", "id_ecdsa", "id_dsa", "authorized_keys",
            "known_hosts", "credentials.json", "service-account.json", "service_account.json",
            "secrets.json", "secrets.yaml", "secrets.yml", "token.json", "token.yaml", "token.yml",
        }:
            raise DisposableCheckoutError(
                "The pinned source contains a reserved credential or Git-control path."
            )
        device = part.split(".", 1)[0].casefold()
        if (
            device in {"con", "prn", "aux", "nul"}
            or re.fullmatch(r"(?:com|lpt)[1-9]", device)
        ):
            raise DisposableCheckoutError(
                "The pinned source contains a reserved Windows device path."
            )
    return value


def _git_blob_sha1(content: bytes) -> str:
    header = b"blob " + str(len(content)).encode("ascii") + b"\x00"
    return hashlib.sha1(header + content).hexdigest()


def _path_directories(paths: set[str]) -> set[str]:
    directories: set[str] = set()
    for path in paths:
        parts = path.split("/")
        for index in range(1, len(parts)):
            directories.add("/".join(parts[:index]))
    return directories


def _path_parent_conflicts(paths: set[str]) -> bool:
    directories = _path_directories(paths)
    return bool(paths & directories)


def _assert_portable_paths(paths: set[str]) -> None:
    """Reject case aliases across both files and implied directory components."""
    canonical: dict[str, str] = {}
    for path in paths:
        parts = path.split("/")
        for index in range(1, len(parts) + 1):
            prefix = "/".join(parts[:index])
            folded = prefix.casefold()
            existing = canonical.get(folded)
            if existing is not None and existing != prefix:
                raise DisposableCheckoutConflict(
                    "The pinned source has case-colliding file or directory paths."
                )
            canonical[folded] = prefix


def _safe_workspace_file_set(root: Path) -> tuple[set[str], set[str]]:
    files: set[str] = set()
    directories: set[str] = set()
    for current, dirnames, filenames in os.walk(root, followlinks=False):
        current_path = Path(current)
        for name in dirnames:
            item = current_path / name
            if _is_link_or_reparse_point(item) or not item.is_dir():
                raise DisposableCheckoutConflict(
                    "A disposable workspace contains a linked or non-directory entry."
                )
            _ensure_directory(item, create=False)
            directories.add(item.relative_to(root).as_posix())
        for name in filenames:
            item = current_path / name
            if _is_link_or_reparse_point(item) or not item.is_file():
                raise DisposableCheckoutConflict(
                    "A disposable workspace contains a linked or non-regular file."
                )
            files.add(item.relative_to(root).as_posix())
    return files, directories


def _assert_disjoint(left: Path, right: Path) -> None:
    if left == right or left in right.parents or right in left.parents:
        raise ValueError("Source, patch-workspace and checkout roots must be disjoint.")


class DisposableProjectCheckoutBuilder:
    """Reconstruct a full pinned source tree and overlay a validated Stage 108 patch.

    The builder reads a Git archive from the exact commit recorded in the Stage 108
    receipt, verifies every archived file against the Git tree object ID, validates all
    sparse before/after patch files again, and writes a complete copy outside the source
    repository. It never creates a .git directory, runs a build/test, invokes a shell,
    contacts a model provider, or enables execution.
    """

    def __init__(
        self,
        repository_root: str | Path,
        patch_workspace_root: str | Path,
        checkout_root: str | Path,
    ) -> None:
        inputs = tuple(Path(item).expanduser() for item in (
            repository_root, patch_workspace_root, checkout_root
        ))
        if any(_is_link_or_reparse_point(item) for item in inputs):
            raise ValueError("Repository and workspace roots cannot be symbolic links.")
        try:
            repository, patch_root, checkout = (
                item.resolve(strict=True) for item in inputs
            )
        except (OSError, RuntimeError):
            raise ValueError("Repository and workspace roots must already exist.") from None
        if not repository.is_dir() or not patch_root.is_dir() or not checkout.is_dir():
            raise ValueError("Repository and workspace roots must be directories.")
        _assert_disjoint(repository, patch_root)
        _assert_disjoint(repository, checkout)
        _assert_disjoint(patch_root, checkout)
        for root in (patch_root, checkout):
            if os.name != "nt":
                try:
                    mode = stat.S_IMODE(root.stat().st_mode)
                except OSError:
                    raise ValueError("Workspace root permissions could not be checked.") from None
                if mode & 0o077:
                    raise ValueError(
                        "On POSIX systems, workspace roots must be private to the current user."
                    )
        self.repository_root = repository
        self.patch_workspace_root = patch_root
        self.checkout_root = checkout

    def _git(
        self,
        args: tuple[str, ...],
        *,
        deadline: float,
        max_output: int,
    ) -> bytes:
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise DisposableCheckoutError("Disposable checkout exceeded its time limit.")
        try:
            result = run_bounded_git(
                self.repository_root,
                args,
                max_output=max_output,
                timeout=min(_MAX_GIT_COMMAND_SECONDS, remaining),
            )
        except GitOutputLimitError:
            raise DisposableCheckoutError("A bounded Git read exceeded its output limit.") from None
        except GitCommandTimeoutError:
            raise DisposableCheckoutError("A bounded Git read exceeded its time limit.") from None
        except BoundedGitCommandError:
            raise DisposableCheckoutError(
                "The pinned Git source could not be read safely."
            ) from None
        if monotonic() >= deadline:
            raise DisposableCheckoutError("Disposable checkout exceeded its time limit.")
        return result

    def _source_tree(
        self, source_sha: str, *, deadline: float
    ) -> dict[str, tuple[str, str]]:
        if not isinstance(source_sha, str) or not _SHA_RE.fullmatch(source_sha):
            raise DisposableCheckoutError("The pinned source commit SHA is invalid.")
        resolved = self._git(
            ("rev-parse", "--verify", f"{source_sha}^{{commit}}"),
            deadline=deadline,
            max_output=64,
        ).decode("ascii", "strict").strip()
        if resolved != source_sha:
            raise DisposableCheckoutError("The pinned source SHA did not resolve exactly.")

        listing = self._git(
            ("ls-tree", "-r", "-z", source_sha),
            deadline=deadline,
            max_output=_MAX_TREE_LIST_BYTES,
        )
        entries: dict[str, tuple[str, str]] = {}
        for record in listing.split(b"\x00"):
            if not record:
                continue
            if len(entries) >= _MAX_TREE_ENTRIES:
                raise DisposableCheckoutError("The source repository exceeds the file-count limit.")
            try:
                metadata, raw_path = record.split(b"\t", 1)
                mode, object_type, object_sha = metadata.decode("ascii", "strict").split(" ")
                path = _safe_checkout_path(raw_path.decode("utf-8", "strict"))
            except (ValueError, UnicodeDecodeError):
                raise DisposableCheckoutError(
                    "The pinned Git tree contains an invalid entry."
                ) from None

            # Git symlinks (120000), submodules (160000/commit), and unusual modes
            # are not followed or copied. The source tree must consist of regular blobs.
            if mode not in {"100644", "100755"} or object_type != "blob":
                raise DisposableCheckoutConflict(
                    "The pinned source contains a symlink, submodule or unsupported Git entry."
                )
            if not _SHA_RE.fullmatch(object_sha):
                raise DisposableCheckoutError("The pinned Git tree contains an invalid object ID.")
            if path in entries:
                raise DisposableCheckoutConflict(
                    "The pinned source contains a duplicate path."
                )
            entries[path] = (mode, object_sha)

        paths = set(entries)
        _assert_portable_paths(paths)
        if not entries or _path_parent_conflicts(paths):
            raise DisposableCheckoutConflict("The pinned source tree is empty or inconsistent.")
        return entries

    def _read_patch_snapshot(
        self, reference: PatchWorkspaceReference
    ) -> tuple[dict[str, bytes], dict[str, dict[str, Any]], dict[str, Any], bytes]:
        if not isinstance(reference, PatchWorkspaceReference):
            raise TypeError("patch_workspace must be a PatchWorkspaceReference.")
        run_id = _canonical_uuid(reference.run_id, "run_id")
        bundle_id = _canonical_uuid(reference.patch_bundle_id, "patch_bundle_id")
        manifest_id = _canonical_uuid(reference.manifest_proposal_id, "manifest_proposal_id")
        if (
            not isinstance(reference.source_sha, str)
            or not _SHA_RE.fullmatch(reference.source_sha)
            or not isinstance(reference.receipt_sha256, str)
            or not _SHA256_RE.fullmatch(reference.receipt_sha256)
            or not isinstance(reference.workspace_path, str)
            or not reference.workspace_path
            or isinstance(reference.file_count, bool)
            or not isinstance(reference.file_count, int)
            or not 1 <= reference.file_count <= 50
            or isinstance(reference.candidate_bytes, bool)
            or not isinstance(reference.candidate_bytes, int)
            or not 0 <= reference.candidate_bytes <= 5_000_000
            or reference.owner_approval_required is not True
            or reference.execution_authorized is not False
            or reference.patch_application_enabled is not False
            or reference.code_executed is not False
            or reference.source_repository_modified is not False
        ):
            raise DisposableCheckoutError(
                "The Stage 108 workspace reference is not non-authorizing."
            )

        expected_workspace = self.patch_workspace_root / run_id / bundle_id
        supplied_workspace = Path(reference.workspace_path).expanduser()
        if _is_link_or_reparse_point(supplied_workspace):
            raise DisposableCheckoutConflict("The Stage 108 workspace cannot be a linked path.")
        try:
            workspace = supplied_workspace.resolve(strict=True)
        except (OSError, RuntimeError):
            raise DisposableCheckoutError("The Stage 108 patch workspace does not exist.") from None
        if workspace != expected_workspace or workspace.parent.parent != self.patch_workspace_root:
            raise DisposableCheckoutConflict(
                "The Stage 108 patch workspace is outside its assigned private root."
            )
        _ensure_directory(workspace, create=False)

        receipt_bytes = _regular_file_bytes(
            workspace / "receipt.json", maximum=64 * 1024
        )
        if hashlib.sha256(receipt_bytes).hexdigest() != reference.receipt_sha256:
            raise DisposableCheckoutConflict(
                "The Stage 108 receipt digest does not match its reference."
            )
        try:
            receipt = json.loads(receipt_bytes.decode("utf-8", "strict"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise DisposableCheckoutError(
                "The Stage 108 receipt is not valid UTF-8 JSON."
            ) from None
        if not isinstance(receipt, dict) or _canonical_json(receipt) + b"\n" != receipt_bytes:
            raise DisposableCheckoutConflict("The Stage 108 receipt is not canonical.")

        required = {
            "schema_version", "workspace_type", "run_id", "patch_bundle_id",
            "manifest_proposal_id", "source_branch", "source_sha",
            "task_contract_sha256", "files", "file_count", "source_bytes",
            "candidate_bytes", "owner_approval_required", "execution_authorized",
            "patch_application_enabled", "code_executed", "source_repository_modified",
        }
        if (
            set(receipt) != required
            or receipt.get("schema_version") != 1
            or receipt.get("workspace_type") != "sparse_patch_review_snapshot"
            or receipt.get("run_id") != run_id
            or receipt.get("patch_bundle_id") != bundle_id
            or receipt.get("manifest_proposal_id") != manifest_id
            or receipt.get("source_sha") != reference.source_sha
            or not isinstance(receipt.get("source_branch"), str)
            or not receipt.get("source_branch")
            or not isinstance(receipt.get("task_contract_sha256"), str)
            or not _SHA256_RE.fullmatch(receipt["task_contract_sha256"])
            or isinstance(receipt.get("source_bytes"), bool)
            or not isinstance(receipt.get("source_bytes"), int)
            or not 0 <= receipt["source_bytes"] <= 5_000_000
            or isinstance(receipt.get("candidate_bytes"), bool)
            or not isinstance(receipt.get("candidate_bytes"), int)
            or not 0 <= receipt["candidate_bytes"] <= 5_000_000
            or receipt.get("owner_approval_required") is not True
            or receipt.get("execution_authorized") is not False
            or receipt.get("patch_application_enabled") is not False
            or receipt.get("code_executed") is not False
            or receipt.get("source_repository_modified") is not False
            or not isinstance(receipt.get("files"), list)
            or not 1 <= len(receipt["files"]) <= 50
            or isinstance(receipt.get("file_count"), bool)
            or not isinstance(receipt.get("file_count"), int)
            or receipt.get("file_count") != len(receipt["files"])
            or reference.file_count != len(receipt["files"])
            or receipt.get("candidate_bytes") != reference.candidate_bytes
        ):
            raise DisposableCheckoutError("The Stage 108 receipt has invalid bindings or flags.")

        payloads: dict[str, bytes] = {}
        records: dict[str, dict[str, Any]] = {}
        expected_files = {"receipt.json"}
        expected_dirs = {"before", "after"}
        candidate_total = 0
        source_total = 0
        folded: set[str] = set()
        for item in receipt["files"]:
            if not isinstance(item, dict) or set(item) != {
                "path", "operation", "before_sha256", "before_bytes",
                "candidate_sha256", "candidate_bytes",
                "before_workspace_path", "candidate_workspace_path",
            }:
                raise DisposableCheckoutError("A Stage 108 file record is malformed.")
            path = _safe_checkout_path(item.get("path"))
            operation = item.get("operation")
            if operation not in {"create", "modify"} or path.casefold() in folded:
                raise DisposableCheckoutConflict(
                    "The Stage 108 patch contains invalid or aliased paths."
                )
            folded.add(path.casefold())
            candidate_path = f"after/{path}"
            if item.get("candidate_workspace_path") != candidate_path:
                raise DisposableCheckoutError(
                    "A Stage 108 candidate path does not match its record."
                )
            candidate_size = item.get("candidate_bytes")
            candidate_sha = item.get("candidate_sha256")
            if (
                isinstance(candidate_size, bool)
                or not isinstance(candidate_size, int)
                or not 0 <= candidate_size <= 1_000_000
                or not isinstance(candidate_sha, str)
                or not _SHA256_RE.fullmatch(candidate_sha)
            ):
                raise DisposableCheckoutError("A Stage 108 candidate size or digest is invalid.")
            candidate = _regular_file_bytes(
                workspace / candidate_path, maximum=1_000_000
            )
            if (
                len(candidate) != candidate_size
                or hashlib.sha256(candidate).hexdigest() != candidate_sha
            ):
                raise DisposableCheckoutConflict(
                    "A Stage 108 candidate file failed digest verification."
                )
            try:
                candidate.decode("utf-8", "strict")
            except UnicodeDecodeError:
                raise DisposableCheckoutError(
                    "A Stage 108 candidate is not strict UTF-8."
                ) from None
            payloads[candidate_path] = candidate
            expected_files.add(candidate_path)
            candidate_total += len(candidate)

            before_sha = item.get("before_sha256")
            before_size = item.get("before_bytes")
            before_path = item.get("before_workspace_path")
            if operation == "modify":
                if (
                    before_path != f"before/{path}"
                    or not isinstance(before_sha, str)
                    or not _SHA256_RE.fullmatch(before_sha)
                    or isinstance(before_size, bool)
                    or not isinstance(before_size, int)
                    or not 0 <= before_size <= _MAX_FILE_BYTES
                ):
                    raise DisposableCheckoutError("A Stage 108 before-file record is invalid.")
                before = _regular_file_bytes(
                    workspace / before_path, maximum=_MAX_FILE_BYTES
                )
                if (
                    len(before) != before_size
                    or hashlib.sha256(before).hexdigest() != before_sha
                ):
                    raise DisposableCheckoutConflict(
                        "A Stage 108 before-file failed digest verification."
                    )
                payloads[before_path] = before
                expected_files.add(before_path)
                source_total += len(before)
            elif (
                before_path is not None
                or before_sha is not None
                or isinstance(before_size, bool)
                or before_size != 0
            ):
                raise DisposableCheckoutError(
                    "A Stage 108 create record unexpectedly has before-bytes."
                )

            parent_parts = path.split("/")[:-1]
            for index in range(1, len(parent_parts) + 1):
                prefix = "/".join(parent_parts[:index])
                expected_dirs.add(f"after/{prefix}")
                if operation == "modify":
                    expected_dirs.add(f"before/{prefix}")
            records[path] = item

        if (
            candidate_total != receipt["candidate_bytes"]
            or source_total != receipt["source_bytes"]
            or candidate_total > 5_000_000
            or source_total > 5_000_000
        ):
            raise DisposableCheckoutError("The Stage 108 patch byte totals are inconsistent.")

        actual_files, actual_dirs = _safe_workspace_file_set(workspace)
        # The Stage 108 materializer always creates before/ and after/, even when one
        # of those trees has no files.
        if actual_files != expected_files or actual_dirs != expected_dirs:
            raise DisposableCheckoutConflict(
                "The Stage 108 workspace has missing or unexpected entries."
            )
        return payloads, records, receipt, receipt_bytes

    def _archive_payloads(
        self, source_sha: str, tree: dict[str, tuple[str, str]], *, deadline: float
    ) -> tuple[dict[str, bytes], dict[str, str], int]:
        archive = self._git(
            ("archive", "--format=tar", source_sha),
            deadline=deadline,
            max_output=_MAX_ARCHIVE_BYTES,
        )
        source_paths = set(tree)
        source_directories = _path_directories(source_paths)
        payloads: dict[str, bytes] = {}
        modes: dict[str, str] = {}
        seen_directories: set[str] = set()
        total = 0
        try:
            with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as stream:
                for member in stream:
                    if member.isdir():
                        raw_name = member.name.rstrip("/")
                        if raw_name in {"", "."}:
                            continue
                        directory = _safe_checkout_path(raw_name)
                        if directory not in source_directories or directory in seen_directories:
                            raise DisposableCheckoutConflict(
                                "The Git archive contains an unexpected or duplicate directory."
                            )
                        seen_directories.add(directory)
                        continue
                    if not member.isfile():
                        raise DisposableCheckoutConflict(
                            "The Git archive contains a link or unsupported archive entry."
                        )
                    path = _safe_checkout_path(member.name)
                    if path in payloads or path not in tree:
                        raise DisposableCheckoutConflict(
                            "The Git archive has an unexpected or duplicate file."
                        )
                    if (
                        isinstance(member.size, bool)
                        or not isinstance(member.size, int)
                        or not 0 <= member.size <= _MAX_FILE_BYTES
                    ):
                        raise DisposableCheckoutError(
                            "A source file exceeds the disposable checkout file-size limit."
                        )
                    source_total = total + member.size
                    if source_total > _MAX_TOTAL_BYTES:
                        raise DisposableCheckoutError(
                            "The source tree exceeds the disposable checkout byte limit."
                        )
                    file_stream = stream.extractfile(member)
                    if file_stream is None:
                        raise DisposableCheckoutError("A Git archive file could not be read.")
                    content = file_stream.read(member.size + 1)
                    if len(content) != member.size:
                        raise DisposableCheckoutError(
                            "A Git archive file has an invalid byte count."
                        )
                    mode, object_sha = tree[path]
                    if _git_blob_sha1(content) != object_sha:
                        raise DisposableCheckoutConflict(
                            "A Git archive file does not match its pinned Git blob object."
                        )
                    if bool(member.mode & 0o111) != (mode == "100755"):
                        raise DisposableCheckoutConflict(
                            "A Git archive file mode does not match the pinned Git tree."
                        )
                    payloads[path] = content
                    modes[path] = mode
                    total = source_total
        except (tarfile.TarError, OSError, ValueError):
            raise DisposableCheckoutError(
                "The pinned Git archive could not be parsed safely."
            ) from None

        if set(payloads) != source_paths:
            raise DisposableCheckoutConflict(
                "The Git archive is incomplete or differs from the pinned source tree."
            )
        return payloads, modes, total

    def _build(
        self,
        reference: PatchWorkspaceReference,
        *,
        deadline: float,
    ) -> tuple[dict[str, bytes], dict[str, Any], int, int]:
        patch_payloads, patch_records, sparse_receipt, sparse_receipt_bytes = (
            self._read_patch_snapshot(reference)
        )
        tree = self._source_tree(reference.source_sha, deadline=deadline)
        source_payloads, modes, source_total = self._archive_payloads(
            reference.source_sha, tree, deadline=deadline
        )
        effective = dict(source_payloads)
        patches: list[dict[str, Any]] = []
        for path, record in sorted(patch_records.items()):
            operation = record["operation"]
            candidate = patch_payloads[f"after/{path}"]
            if operation == "modify":
                if path not in source_payloads:
                    raise DisposableCheckoutConflict(
                        "A modify patch does not target an existing pinned source file."
                    )
                before = patch_payloads[f"before/{path}"]
                if source_payloads[path] != before:
                    raise DisposableCheckoutConflict(
                        "A patch before-file does not match the pinned source commit."
                    )
            elif operation == "create":
                if path in source_payloads or any(
                    item.startswith(path + "/") for item in source_payloads
                ):
                    raise DisposableCheckoutConflict(
                        "A create patch conflicts with a pinned source path."
                    )
                for index in range(1, len(path.split("/"))):
                    parent = "/".join(path.split("/")[:index])
                    if parent in source_payloads:
                        raise DisposableCheckoutConflict(
                            "A create patch has a source-file parent collision."
                        )
            else:
                raise DisposableCheckoutError("Only create and modify patches are supported.")

            effective[path] = candidate
            if operation == "create":
                modes[path] = "100644"
            patches.append(
                {
                    "path": path,
                    "operation": operation,
                    "before_sha256": (
                        hashlib.sha256(patch_payloads[f"before/{path}"]).hexdigest()
                        if operation == "modify"
                        else None
                    ),
                    "candidate_sha256": hashlib.sha256(candidate).hexdigest(),
                    "candidate_bytes": len(candidate),
                }
            )

        _assert_portable_paths(set(effective))
        if _path_parent_conflicts(set(effective)):
            raise DisposableCheckoutConflict(
                "The effective checkout contains a file/directory collision."
            )
        effective_total = sum(len(item) for item in effective.values())
        if effective_total > _MAX_TOTAL_BYTES:
            raise DisposableCheckoutError(
                "The effective patched checkout exceeds the configured byte limit."
            )
        if len(effective) > _MAX_TREE_ENTRIES:
            raise DisposableCheckoutError(
                "The effective patched checkout exceeds the configured file-count limit."
            )

        tree_records: list[dict[str, Any]] = []
        for path in sorted(effective):
            source = source_payloads.get(path)
            content = effective[path]
            mode, object_sha = tree[path] if path in tree else ("100644", None)
            tree_records.append(
                {
                    "path": path,
                    "mode": modes[path],
                    "source_git_blob_sha": object_sha,
                    "source_bytes": len(source) if source is not None else 0,
                    "source_sha256": (
                        hashlib.sha256(source).hexdigest() if source is not None else None
                    ),
                    "effective_bytes": len(content),
                    "effective_sha256": hashlib.sha256(content).hexdigest(),
                }
            )

        receipt = {
            "schema_version": 1,
            "workspace_type": "disposable_full_project_checkout",
            "source_sha": reference.source_sha,
            "run_id": reference.run_id,
            "patch_bundle_id": reference.patch_bundle_id,
            "manifest_proposal_id": reference.manifest_proposal_id,
            "patch_workspace_receipt_sha256": reference.receipt_sha256,
            "source_tree_file_count": len(source_payloads),
            "effective_file_count": len(effective),
            "source_bytes": source_total,
            "effective_bytes": effective_total,
            "patch_file_count": len(patches),
            "files": tree_records,
            "patches": patches,
            "includes_git_directory": False,
            "owner_approval_required": True,
            "execution_authorized": False,
            "patch_application_enabled": False,
            "code_executed": False,
            "source_repository_modified": False,
            "runtime_execution_enabled": False,
        }
        receipt_bytes = _canonical_json(receipt) + b"\n"
        if len(receipt_bytes) > _MAX_RECEIPT_BYTES:
            raise DisposableCheckoutError("The disposable checkout receipt exceeds its size limit.")

        payloads = dict(effective)
        payloads["receipt.json"] = receipt_bytes
        return payloads, receipt, source_total, effective_total

    def _verify_existing(
        self,
        workspace: Path,
        *,
        payloads: dict[str, bytes],
        receipt: dict[str, Any],
        source_total: int,
        effective_total: int,
    ) -> DisposableCheckoutReference:
        _ensure_directory(workspace, create=False)
        actual_files, actual_dirs = _safe_workspace_file_set(workspace)
        expected_files = set(payloads)
        expected_dirs = _path_directories(set(payloads) - {"receipt.json"})
        if actual_files != expected_files or actual_dirs != expected_dirs:
            raise DisposableCheckoutConflict(
                "An existing disposable checkout has missing or unexpected entries."
            )
        for relative_path, expected in payloads.items():
            item_path = workspace / relative_path
            actual = _regular_file_bytes(
                item_path,
                maximum=(
                    max(len(expected), 1)
                    if relative_path != "receipt.json"
                    else _MAX_RECEIPT_BYTES
                ),
            )
            if actual != expected:
                raise DisposableCheckoutConflict(
                    "An existing disposable checkout file does not match the pinned content."
                )
            if os.name != "nt" and relative_path != "receipt.json":
                source_record = next(
                    item for item in receipt["files"] if item["path"] == relative_path
                )
                expected_mode = 0o700 if source_record["mode"] == "100755" else 0o600
                if stat.S_IMODE(item_path.stat().st_mode) != expected_mode:
                    raise DisposableCheckoutConflict(
                        "An existing checkout file mode differs from the pinned tree."
                    )
        receipt_bytes = payloads["receipt.json"]
        return DisposableCheckoutReference(
            run_id=receipt["run_id"],
            patch_bundle_id=receipt["patch_bundle_id"],
            manifest_proposal_id=receipt["manifest_proposal_id"],
            source_sha=receipt["source_sha"],
            workspace_path=str(workspace),
            receipt_sha256=hashlib.sha256(receipt_bytes).hexdigest(),
            source_file_count=receipt["source_tree_file_count"],
            effective_file_count=receipt["effective_file_count"],
            source_bytes=source_total,
            effective_bytes=effective_total,
            patch_file_count=receipt["patch_file_count"],
            created=False,
        )

    def materialize(
        self, patch_workspace: PatchWorkspaceReference
    ) -> DisposableCheckoutReference:
        """Build or verify a complete disposable checkout plus one validated patch."""
        deadline = monotonic() + _MAX_OPERATION_SECONDS
        payloads, receipt, source_total, effective_total = self._build(
            patch_workspace, deadline=deadline
        )
        run_dir = self.checkout_root / receipt["run_id"]
        workspace = run_dir / receipt["patch_bundle_id"]
        if _is_link_or_reparse_point(workspace):
            raise DisposableCheckoutConflict(
                "The disposable checkout destination cannot be linked or redirected."
            )

        run_dir_created = _ensure_directory(run_dir, create=True)
        if workspace.exists():
            try:
                return self._verify_existing(
                    workspace,
                    payloads=payloads,
                    receipt=receipt,
                    source_total=source_total,
                    effective_total=effective_total,
                )
            finally:
                if run_dir_created and run_dir.exists() and not any(run_dir.iterdir()):
                    run_dir.rmdir()

        workspace_created = False
        try:
            workspace_created = _ensure_directory(workspace, create=True)
            if not workspace_created:
                return self._verify_existing(
                    workspace,
                    payloads=payloads,
                    receipt=receipt,
                    source_total=source_total,
                    effective_total=effective_total,
                )
            for relative_path, content in sorted(payloads.items()):
                _write_exclusive_file(workspace, relative_path, content)
                if os.name != "nt" and relative_path != "receipt.json":
                    mode = next(
                        item["mode"] for item in receipt["files"]
                        if item["path"] == relative_path
                    )
                    if mode == "100755":
                        (workspace / relative_path).chmod(0o700)
            return DisposableCheckoutReference(
                run_id=receipt["run_id"],
                patch_bundle_id=receipt["patch_bundle_id"],
                manifest_proposal_id=receipt["manifest_proposal_id"],
                source_sha=receipt["source_sha"],
                workspace_path=str(workspace),
                receipt_sha256=hashlib.sha256(payloads["receipt.json"]).hexdigest(),
                source_file_count=receipt["source_tree_file_count"],
                effective_file_count=receipt["effective_file_count"],
                source_bytes=source_total,
                effective_bytes=effective_total,
                patch_file_count=receipt["patch_file_count"],
                created=True,
            )
        except Exception:
            if (
                workspace_created
                and workspace.exists()
                and not _is_link_or_reparse_point(workspace)
            ):
                try:
                    shutil.rmtree(workspace)
                except OSError:
                    pass
            raise
        finally:
            if run_dir_created and run_dir.exists() and not any(run_dir.iterdir()):
                try:
                    run_dir.rmdir()
                except OSError:
                    pass

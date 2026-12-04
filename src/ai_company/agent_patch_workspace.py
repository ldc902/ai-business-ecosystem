from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import uuid
from dataclasses import dataclass
from pathlib import Path
from time import monotonic
from typing import Any

from .bounded_git import (
    BoundedGitCommandError,
    GitCommandTimeoutError,
    GitOutputLimitError,
    run_bounded_git,
)
from .development.contracts import (
    DevelopmentContractError,
    DevelopmentTask,
    ProposedFileChange,
    validate_patch_manifest,
)


_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_MAX_PATCH_FILES = 50
_MAX_FILE_BYTES = 1_000_000
_MAX_TOTAL_PATCH_BYTES = 5_000_000
_MAX_SOURCE_FILES = 20_000
_MAX_SOURCE_TREE_BYTES = 16 * 1024 * 1024
_MAX_SOURCE_FILE_BYTES = 1_000_000
_MAX_SOURCE_TOTAL_BYTES = 5_000_000
_MAX_RECEIPT_BYTES = 64 * 1024
_MAX_OPERATION_SECONDS = 30.0
_MAX_GIT_COMMAND_SECONDS = 5.0


class PatchWorkspaceError(RuntimeError):
    """A pinned, isolated patch-workspace materialization failed safely."""


class PatchWorkspaceConflict(PatchWorkspaceError):
    """An existing workspace or source tree conflicts with the requested materialization."""


@dataclass(frozen=True, slots=True)
class PatchWorkspaceReference:
    """Metadata-only receipt for a materialized, non-executable patch review workspace."""

    run_id: str
    patch_bundle_id: str
    manifest_proposal_id: str
    source_sha: str
    workspace_path: str
    receipt_sha256: str
    file_count: int
    candidate_bytes: int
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
            "file_count": self.file_count,
            "candidate_bytes": self.candidate_bytes,
            "created": self.created,
            "owner_approval_required": self.owner_approval_required,
            "execution_authorized": self.execution_authorized,
            "patch_application_enabled": self.patch_application_enabled,
            "code_executed": self.code_executed,
            "source_repository_modified": self.source_repository_modified,
        }


def _canonical_json(value: dict[str, Any]) -> bytes:
    try:
        return json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8", "strict")
    except (TypeError, ValueError, UnicodeEncodeError):
        raise PatchWorkspaceError("Workspace metadata could not be encoded safely.") from None


def _canonical_uuid(value: Any, field: str) -> str:
    if not isinstance(value, str):
        raise PatchWorkspaceError(f"The {field} is invalid.")
    try:
        parsed = uuid.UUID(value)
    except (ValueError, AttributeError, TypeError):
        raise PatchWorkspaceError(f"The {field} is invalid.") from None
    if str(parsed) != value:
        raise PatchWorkspaceError(f"The {field} is invalid.")
    return value


def _is_link_or_reparse_point(path: Path) -> bool:
    if path.is_symlink():
        return True
    is_junction = getattr(os.path, "isjunction", None)
    if callable(is_junction) and is_junction(path):
        return True
    try:
        attributes = getattr(path.lstat(), "st_file_attributes", 0)
    except OSError:
        return False
    reparse_attribute = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    return bool(reparse_attribute and attributes & reparse_attribute)


def _regular_file_bytes(path: Path, *, maximum: int) -> bytes:
    if _is_link_or_reparse_point(path):
        raise PatchWorkspaceConflict("A workspace file is a symbolic link.")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    try:
        descriptor = os.open(str(path), flags)
    except OSError:
        raise PatchWorkspaceConflict("A workspace file could not be opened safely.") from None
    try:
        details = os.fstat(descriptor)
        if not stat.S_ISREG(details.st_mode) or details.st_size > maximum:
            raise PatchWorkspaceConflict("A workspace file is not a bounded regular file.")
        with os.fdopen(descriptor, "rb") as stream:
            descriptor = -1
            data = stream.read(maximum + 1)
        if len(data) > maximum:
            raise PatchWorkspaceConflict("A workspace file exceeds its configured byte limit.")
        return data
    finally:
        if descriptor >= 0:
            os.close(descriptor)


def _ensure_directory(path: Path, *, create: bool) -> bool:
    """Ensure a private plain directory; return whether this call created it."""
    if _is_link_or_reparse_point(path):
        raise PatchWorkspaceConflict("Linked or reparse-point workspace directories are forbidden.")
    if not path.exists() and create:
        try:
            path.mkdir(mode=0o700)
            created = True
        except FileExistsError:
            created = False
        except OSError:
            raise PatchWorkspaceError(
                "An isolated workspace directory could not be created."
            ) from None
    else:
        created = False
    if _is_link_or_reparse_point(path) or not path.is_dir():
        raise PatchWorkspaceConflict("A workspace destination is not a regular directory.")
    if os.name != "nt":
        try:
            directory_mode = stat.S_IMODE(path.stat().st_mode)
        except OSError:
            raise PatchWorkspaceError(
                "Workspace directory permissions could not be checked."
            ) from None
        if directory_mode & 0o077:
            raise PatchWorkspaceConflict(
                "Workspace directories must be private to the current user on POSIX systems."
            )
    return created


def _write_exclusive_file(root: Path, relative_path: str, content: bytes) -> None:
    """Write one bounded file beneath a private root without following links or overwriting."""
    parts = relative_path.split("/")
    if (
        not relative_path
        or relative_path.startswith("/")
        or "\\" in relative_path
        or any(part in {"", ".", ".."} for part in parts)
        or any(ord(char) < 32 or ord(char) == 127 for char in relative_path)
    ):
        raise PatchWorkspaceError("A materialized workspace path is invalid.")

    parent = root
    for part in parts[:-1]:
        parent = parent / part
        _ensure_directory(parent, create=True)
        try:
            resolved = parent.resolve(strict=True)
        except (OSError, RuntimeError):
            raise PatchWorkspaceConflict(
                "A workspace parent directory could not be resolved."
            ) from None
        if resolved != parent:
            raise PatchWorkspaceConflict("A workspace path escaped its isolated root.")

    destination = parent / parts[-1]
    if _is_link_or_reparse_point(destination):
        raise PatchWorkspaceConflict("A materialized file cannot be linked or redirected.")
    flags = (
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_BINARY", 0)
    )
    try:
        descriptor = os.open(str(destination), flags, 0o600)
    except FileExistsError:
        raise PatchWorkspaceConflict(
            "A workspace file already exists; overwriting is forbidden."
        ) from None
    except OSError:
        raise PatchWorkspaceError("A materialized file could not be created safely.") from None

    try:
        with os.fdopen(descriptor, "wb") as stream:
            descriptor = -1
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
    except OSError:
        try:
            if destination.exists() and not destination.is_symlink():
                destination.unlink()
        except OSError:
            pass
        raise PatchWorkspaceError("A materialized file could not be written completely.") from None
    finally:
        if descriptor >= 0:
            os.close(descriptor)


class LocalPatchBundleMaterializer:
    """Create a sparse before/after review workspace from one exact Git source commit.

    Only the manifest's touched files are materialized. Source bytes are read from Git
    objects, never from the mutable working tree. The candidate is written outside the
    source repository, under a dedicated workspace root. The class does not execute code,
    run tests, apply changes to the source checkout, invoke a shell, create a PR, or grant
    approval. The workspace is a review snapshot, not a runnable full repository checkout.
    """

    def __init__(
        self,
        repository_root: str | Path,
        workspace_root: str | Path,
        *,
        run_ledger: Any,
        proposal_ledger: Any,
        validator: Any,
    ) -> None:
        repository_input = Path(repository_root).expanduser()
        workspace_input = Path(workspace_root).expanduser()
        if (
            _is_link_or_reparse_point(repository_input)
            or _is_link_or_reparse_point(workspace_input)
        ):
            raise ValueError("Repository and workspace roots cannot be symbolic links.")
        try:
            repository = repository_input.resolve(strict=True)
            workspace = workspace_input.resolve(strict=True)
        except (OSError, RuntimeError):
            raise ValueError("Repository and workspace roots must already exist.") from None
        if not repository.is_dir() or not workspace.is_dir():
            raise ValueError("Repository and workspace roots must be directories.")
        if (
            repository == workspace
            or repository in workspace.parents
            or workspace in repository.parents
        ):
            raise ValueError("The isolated workspace root must not overlap the source repository.")
        if os.name != "nt":
            try:
                workspace_mode = stat.S_IMODE(workspace.stat().st_mode)
            except OSError:
                raise ValueError("workspace_root permissions could not be checked.") from None
            if workspace_mode & 0o077:
                raise ValueError(
                    "On POSIX systems, workspace_root must be private to the current user."
                )
        for dependency, method in (
            (run_ledger, "get_run"),
            (proposal_ledger, "get_patch_bundle"),
            (proposal_ledger, "get_proposal"),
            (validator, "validate_patch_bundle"),
            (validator, "validate"),
        ):
            if not callable(getattr(dependency, method, None)):
                raise TypeError(f"The materializer dependency must provide {method}().")

        self.repository_root = repository
        self.workspace_root = workspace
        self.run_ledger = run_ledger
        self.proposal_ledger = proposal_ledger
        self.validator = validator

    def _git(
        self,
        args: tuple[str, ...],
        *,
        deadline: float,
        max_output: int,
    ) -> bytes:
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise PatchWorkspaceError("Patch materialization exceeded its total time limit.")
        try:
            output = run_bounded_git(
                self.repository_root,
                args,
                max_output=max_output,
                timeout=min(_MAX_GIT_COMMAND_SECONDS, remaining),
            )
        except GitOutputLimitError:
            raise PatchWorkspaceError("A bounded Git read exceeded its output limit.") from None
        except GitCommandTimeoutError:
            raise PatchWorkspaceError("A bounded Git read exceeded its time limit.") from None
        except BoundedGitCommandError:
            raise PatchWorkspaceError("The pinned Git source could not be read safely.") from None
        if monotonic() >= deadline:
            raise PatchWorkspaceError("Patch materialization exceeded its total time limit.")
        return output

    def _source_tree(self, source_sha: str, *, deadline: float) -> dict[str, tuple[str, str, str]]:
        resolved = self._git(
            ("rev-parse", "--verify", f"{source_sha}^{{commit}}"),
            deadline=deadline,
            max_output=64,
        ).decode("ascii", "strict").strip()
        if resolved != source_sha:
            raise PatchWorkspaceError("The pinned source SHA did not resolve to the exact commit.")

        raw_tree = self._git(
            ("ls-tree", "-r", "-z", source_sha),
            deadline=deadline,
            max_output=_MAX_SOURCE_TREE_BYTES,
        )
        entries: dict[str, tuple[str, str, str]] = {}
        for raw_entry in raw_tree.split(b"\0"):
            if not raw_entry:
                continue
            if len(entries) >= _MAX_SOURCE_FILES:
                raise PatchWorkspaceError("The source repository exceeds the tracked-file limit.")
            try:
                metadata, raw_path = raw_entry.split(b"\t", 1)
                mode, object_type, object_sha = metadata.decode("ascii", "strict").split(" ")
                path = raw_path.decode("utf-8", "strict")
            except (ValueError, UnicodeDecodeError):
                raise PatchWorkspaceError(
                    "The pinned Git tree contains an invalid entry."
                ) from None
            if not path or path in entries:
                raise PatchWorkspaceError("The pinned Git tree contains a duplicate path.")
            entries[path] = (mode, object_type, object_sha)

        if not entries:
            raise PatchWorkspaceError("The pinned source commit has no tracked files.")
        return entries

    @staticmethod
    def _validate_task_and_manifest(
        run: dict[str, Any], manifest: dict[str, Any]
    ) -> list[dict[str, Any]]:
        contract = run.get("task_contract")
        role = run.get("agent_role_snapshot")
        proposal = manifest.get("proposal") if isinstance(manifest, dict) else None
        changes = proposal.get("changes") if isinstance(proposal, dict) else None
        criteria = contract.get("acceptance_criteria") if isinstance(contract, dict) else None
        path_allowlist = contract.get("path_allowlist") if isinstance(contract, dict) else None
        if (
            not isinstance(contract, dict)
            or not isinstance(role, str)
            or not isinstance(contract.get("objective"), str)
            or not isinstance(criteria, list)
            or not criteria
            or any(not isinstance(item, str) for item in criteria)
            or not isinstance(path_allowlist, list)
            or not path_allowlist
            or any(not isinstance(item, str) for item in path_allowlist)
            or not isinstance(changes, list)
            or not 1 <= len(changes) <= _MAX_PATCH_FILES
            or any(not isinstance(item, dict) for item in changes)
        ):
            raise PatchWorkspaceError("The immutable task contract or patch manifest is invalid.")

        try:
            task = DevelopmentTask(
                task_id="stage108_materialize",
                role=role,
                objective=contract["objective"],
                acceptance_criteria=tuple(criteria),
                allowed_paths=tuple(path_allowlist),
            )
            proposed = tuple(ProposedFileChange(**item) for item in changes)
            validate_patch_manifest(task, proposed)
        except (KeyError, TypeError, ValueError, DevelopmentContractError):
            raise PatchWorkspaceError(
                "The patch manifest violates its immutable task write scope."
            ) from None
        return changes

    def _validated_inputs(
        self, patch_bundle_id: str
    ) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
        clean_bundle_id = _canonical_uuid(patch_bundle_id, "patch_bundle_id")
        try:
            report = self.validator.validate_patch_bundle(clean_bundle_id)
        except Exception:
            raise PatchWorkspaceError(
                "The encrypted patch bundle could not be validated."
            ) from None

        if (
            getattr(report, "status", None) != "structurally_valid"
            or getattr(report, "patch_bundle_id", None) != clean_bundle_id
            or getattr(report, "owner_approval_required", None) is not True
            or getattr(report, "execution_authorized", None) is not False
            or getattr(report, "patch_application_enabled", None) is not False
        ):
            raise PatchWorkspaceError(
                "The patch bundle is not eligible for review materialization."
            )

        run_id = getattr(report, "run_id", None)
        manifest_id = getattr(report, "manifest_proposal_id", None)
        clean_run_id = _canonical_uuid(run_id, "run_id")
        clean_manifest_id = _canonical_uuid(manifest_id, "manifest_proposal_id")
        try:
            run = self.run_ledger.get_run(clean_run_id)
            stored = self.proposal_ledger.get_patch_bundle(clean_bundle_id)
            manifest = self.proposal_ledger.get_proposal(clean_manifest_id)
        except Exception:
            raise PatchWorkspaceError(
                "The source-bound patch records could not be loaded safely."
            ) from None

        if (
            not isinstance(run, dict)
            or run.get("run_id") != clean_run_id
            or run.get("status") != "awaiting_review"
            or not isinstance(stored, dict)
            or stored.get("patch_bundle_id") != clean_bundle_id
            or stored.get("run_id") != clean_run_id
            or stored.get("manifest_proposal_id") != clean_manifest_id
            or not isinstance(manifest, dict)
            or manifest.get("proposal_id") != clean_manifest_id
            or manifest.get("proposal_type") != "patch_manifest"
            or manifest.get("run_id") != clean_run_id
        ):
            raise PatchWorkspaceError(
                "The patch bundle, manifest and run are not consistently bound."
            )

        if (
            stored.get("agent_id") != run.get("agent_id")
            or manifest.get("agent_id") != run.get("agent_id")
        ):
            raise PatchWorkspaceError(
                "The patch bundle and manifest agent binding does not match the run."
            )
        for field in ("source_branch", "source_sha", "task_contract_sha256"):
            if (
                stored.get(field) != run.get(field)
                or manifest.get(field) != run.get(field)
                or getattr(report, field, None) != run.get(field)
            ):
                raise PatchWorkspaceError(
                    f"The patch workspace source binding does not match {field}."
                )

        if (
            not isinstance(run.get("source_sha"), str)
            or not _SHA_RE.fullmatch(run["source_sha"])
            or not isinstance(run.get("source_branch"), str)
            or not run["source_branch"]
            or len(run["source_branch"]) > 128
            or any(ord(char) < 32 or ord(char) == 127 for char in run["source_branch"])
            or not isinstance(run.get("task_contract_sha256"), str)
            or not _SHA256_RE.fullmatch(run["task_contract_sha256"])
        ):
            raise PatchWorkspaceError("The source-bound run metadata is malformed.")

        bundle = stored.get("patch_bundle")
        if (
            not isinstance(bundle, dict)
            or set(bundle) != {"manifest_proposal_id", "changes"}
            or bundle.get("manifest_proposal_id") != clean_manifest_id
            or not isinstance(bundle.get("changes"), list)
        ):
            raise PatchWorkspaceError("The decrypted patch bundle has an invalid schema.")

        try:
            manifest_report = self.validator.validate(clean_manifest_id)
        except Exception:
            raise PatchWorkspaceError(
                "The referenced patch manifest could not be validated."
            ) from None
        if getattr(manifest_report, "status", None) != "structurally_valid":
            raise PatchWorkspaceError("The referenced patch manifest is not structurally valid.")

        manifest_changes = self._validate_task_and_manifest(run, manifest)
        if len(bundle["changes"]) != len(manifest_changes):
            raise PatchWorkspaceError(
                "The patch bundle does not contain the manifest's exact file set."
            )

        manifest_by_path = {item["path"]: item for item in manifest_changes}
        bundle_by_path: dict[str, dict[str, Any]] = {}
        folded: set[str] = set()
        for item in bundle["changes"]:
            if (
                not isinstance(item, dict)
                or set(item) != {"path", "operation", "content"}
                or not isinstance(item.get("path"), str)
                or not isinstance(item.get("operation"), str)
                or not isinstance(item.get("content"), str)
                or "\x00" in item.get("content", "")
            ):
                raise PatchWorkspaceError("A patch bundle entry is malformed.")
            if item["path"].casefold() in folded:
                raise PatchWorkspaceError("The patch bundle contains case-colliding paths.")
            folded.add(item["path"].casefold())
            bundle_by_path[item["path"]] = item

        if bundle_by_path.keys() != manifest_by_path.keys():
            raise PatchWorkspaceError("The patch bundle paths do not exactly match the manifest.")

        candidate_bytes = 0
        for path, item in bundle_by_path.items():
            expected = manifest_by_path[path]
            if item["operation"] != expected["operation"]:
                raise PatchWorkspaceError("A patch operation does not match its manifest entry.")
            try:
                raw = item["content"].encode("utf-8", "strict")
            except UnicodeEncodeError:
                raise PatchWorkspaceError("Patch content is not strict UTF-8.") from None
            if (
                len(raw) != expected["content_bytes"]
                or hashlib.sha256(raw).hexdigest() != expected["content_sha256"]
                or len(raw) > _MAX_FILE_BYTES
            ):
                raise PatchWorkspaceError(
                    "Patch content does not match its manifest digest or size."
                )
            candidate_bytes += len(raw)
        if candidate_bytes > _MAX_TOTAL_PATCH_BYTES:
            raise PatchWorkspaceError("The patch bundle exceeds the aggregate content limit.")

        return run, stored, manifest, bundle

    def _build_payloads(
        self,
        run: dict[str, Any],
        manifest: dict[str, Any],
        bundle: dict[str, Any],
        patch_bundle_id: str,
        *,
        deadline: float,
    ) -> tuple[dict[str, bytes], dict[str, Any], int]:
        source_tree = self._source_tree(run["source_sha"], deadline=deadline)
        source_directories = {
            "/".join(name.split("/")[:index])
            for name in source_tree
            for index in range(1, len(name.split("/")))
        }
        bundle_by_path = {item["path"]: item for item in bundle["changes"]}
        manifest_changes = manifest["proposal"]["changes"]
        payloads: dict[str, bytes] = {}
        records: list[dict[str, Any]] = []
        source_total = 0
        candidate_total = 0

        for change in manifest_changes:
            path = change["path"]
            operation = change["operation"]
            aliases = [name for name in source_tree if name.casefold() == path.casefold()]
            directory_aliases = [
                name for name in source_directories if name.casefold() == path.casefold()
            ]
            if any(name != path for name in aliases + directory_aliases):
                raise PatchWorkspaceConflict("A source path has a case-insensitive alias.")
            if path in source_directories:
                raise PatchWorkspaceConflict("A proposed file path is already a source directory.")
            for index in range(1, len(path.split("/"))):
                parent = "/".join(path.split("/")[:index])
                parent_aliases = [
                    name for name in source_directories if name.casefold() == parent.casefold()
                ]
                if any(name != parent for name in parent_aliases):
                    raise PatchWorkspaceConflict("A source parent directory has a case alias.")
                if parent in source_tree:
                    raise PatchWorkspaceConflict(
                        "A source file conflicts with a proposed parent directory."
                    )

            existing = source_tree.get(path)
            if operation == "create":
                if existing is not None or any(name.startswith(path + "/") for name in source_tree):
                    raise PatchWorkspaceConflict(
                        "A create operation would overwrite an existing source path."
                    )
                before_bytes = None
            elif operation == "modify":
                if existing is None:
                    raise PatchWorkspaceConflict(
                        "A modify operation requires an existing tracked source file."
                    )
                mode, object_type, object_sha = existing
                if (
                    mode not in {"100644", "100755"}
                    or object_type != "blob"
                    or not _SHA_RE.fullmatch(object_sha)
                ):
                    raise PatchWorkspaceConflict(
                        "Only regular tracked source files can be modified."
                    )
                size_text = self._git(
                    ("cat-file", "-s", object_sha),
                    deadline=deadline,
                    max_output=32,
                ).decode("ascii", "strict").strip()
                try:
                    source_size = int(size_text)
                except ValueError:
                    raise PatchWorkspaceError("Git returned an invalid source blob size.") from None
                if source_size < 0 or source_size > _MAX_SOURCE_FILE_BYTES:
                    raise PatchWorkspaceError(
                        "A source file exceeds the per-file materialization limit."
                    )
                source_total += source_size
                if source_total > _MAX_SOURCE_TOTAL_BYTES:
                    raise PatchWorkspaceError(
                        "Source snapshots exceed the aggregate materialization limit."
                    )
                before_bytes = self._git(
                    ("cat-file", "blob", object_sha),
                    deadline=deadline,
                    max_output=_MAX_SOURCE_FILE_BYTES,
                )
                if len(before_bytes) != source_size or b"\x00" in before_bytes:
                    raise PatchWorkspaceError("A pinned source file is not valid bounded text.")
                try:
                    before_bytes.decode("utf-8", "strict")
                except UnicodeDecodeError:
                    raise PatchWorkspaceError("A pinned source file is not strict UTF-8.") from None
                payloads[f"before/{path}"] = before_bytes
            else:
                raise PatchWorkspaceError("Only create and modify operations are supported.")

            candidate = bundle_by_path[path]["content"].encode("utf-8", "strict")
            candidate_total += len(candidate)
            payloads[f"after/{path}"] = candidate
            records.append(
                {
                    "path": path,
                    "operation": operation,
                    "before_sha256": (
                        hashlib.sha256(before_bytes).hexdigest()
                        if before_bytes is not None
                        else None
                    ),
                    "before_bytes": len(before_bytes) if before_bytes is not None else 0,
                    "candidate_sha256": hashlib.sha256(candidate).hexdigest(),
                    "candidate_bytes": len(candidate),
                    "before_workspace_path": f"before/{path}" if before_bytes is not None else None,
                    "candidate_workspace_path": f"after/{path}",
                }
            )

        receipt = {
            "schema_version": 1,
            "workspace_type": "sparse_patch_review_snapshot",
            "run_id": run["run_id"],
            "patch_bundle_id": patch_bundle_id,
            "manifest_proposal_id": manifest["proposal_id"],
            "source_branch": run["source_branch"],
            "source_sha": run["source_sha"],
            "task_contract_sha256": run["task_contract_sha256"],
            "files": records,
            "file_count": len(records),
            "source_bytes": source_total,
            "candidate_bytes": candidate_total,
            "owner_approval_required": True,
            "execution_authorized": False,
            "patch_application_enabled": False,
            "code_executed": False,
            "source_repository_modified": False,
        }
        receipt_bytes = _canonical_json(receipt) + b"\n"
        if len(receipt_bytes) > _MAX_RECEIPT_BYTES:
            raise PatchWorkspaceError("The workspace receipt exceeds its size limit.")
        return payloads, receipt, candidate_total

    def _verify_existing(
        self,
        workspace: Path,
        *,
        payloads: dict[str, bytes],
        receipt_bytes: bytes,
        run: dict[str, Any],
        stored: dict[str, Any],
        manifest: dict[str, Any],
        candidate_total: int,
    ) -> PatchWorkspaceReference:
        _ensure_directory(workspace, create=False)
        actual_files: set[str] = set()
        actual_directories: set[str] = set()
        for current, directories, filenames in os.walk(workspace, followlinks=False):
            current_path = Path(current)
            for name in directories:
                item = current_path / name
                if _is_link_or_reparse_point(item) or not item.is_dir():
                    raise PatchWorkspaceConflict(
                        "An existing workspace contains a linked directory."
                    )
                _ensure_directory(item, create=False)
                actual_directories.add(item.relative_to(workspace).as_posix())
            for name in filenames:
                item = current_path / name
                if _is_link_or_reparse_point(item) or not item.is_file():
                    raise PatchWorkspaceConflict(
                        "An existing workspace contains a non-regular file."
                    )
                actual_files.add(item.relative_to(workspace).as_posix())

        expected_files = set(payloads) | {"receipt.json"}
        expected_directories = {"before", "after"}
        for relative_path in payloads:
            parent_parts = relative_path.split("/")[:-1]
            for index in range(1, len(parent_parts) + 1):
                expected_directories.add("/".join(parent_parts[:index]))
        if actual_files != expected_files or actual_directories != expected_directories:
            raise PatchWorkspaceConflict("An existing workspace has missing or unexpected files.")
        for relative_path, expected in payloads.items():
            actual = _regular_file_bytes(workspace / relative_path, maximum=max(len(expected), 1))
            if actual != expected:
                raise PatchWorkspaceConflict(
                    "An existing workspace file does not match the pinned content."
                )
        actual_receipt = _regular_file_bytes(workspace / "receipt.json", maximum=_MAX_RECEIPT_BYTES)
        if actual_receipt != receipt_bytes:
            raise PatchWorkspaceConflict(
                "An existing workspace receipt does not match this bundle."
            )

        return PatchWorkspaceReference(
            run_id=run["run_id"],
            patch_bundle_id=stored["patch_bundle_id"],
            manifest_proposal_id=manifest["proposal_id"],
            source_sha=run["source_sha"],
            workspace_path=str(workspace),
            receipt_sha256=hashlib.sha256(receipt_bytes).hexdigest(),
            file_count=sum(1 for name in payloads if name.startswith("after/")),
            candidate_bytes=candidate_total,
            created=False,
        )

    def materialize(self, patch_bundle_id: str) -> PatchWorkspaceReference:
        """Create or verify one immutable sparse before/after review workspace."""
        run, stored, manifest, bundle = self._validated_inputs(patch_bundle_id)
        deadline = monotonic() + _MAX_OPERATION_SECONDS
        payloads, receipt, candidate_total = self._build_payloads(
            run, manifest, bundle, stored["patch_bundle_id"], deadline=deadline
        )
        receipt_bytes = _canonical_json(receipt) + b"\n"
        run_dir = self.workspace_root / run["run_id"]
        workspace = run_dir / stored["patch_bundle_id"]
        if _is_link_or_reparse_point(workspace):
            raise PatchWorkspaceConflict(
                "The target patch workspace cannot be linked or redirected."
            )

        run_dir_created = _ensure_directory(run_dir, create=True)
        if workspace.exists():
            try:
                return self._verify_existing(
                    workspace,
                    payloads=payloads,
                    receipt_bytes=receipt_bytes,
                    run=run,
                    stored=stored,
                    manifest=manifest,
                    candidate_total=candidate_total,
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
                    receipt_bytes=receipt_bytes,
                    run=run,
                    stored=stored,
                    manifest=manifest,
                    candidate_total=candidate_total,
                )
            _ensure_directory(workspace / "before", create=True)
            _ensure_directory(workspace / "after", create=True)
            for relative_path, content in sorted(payloads.items()):
                _write_exclusive_file(workspace, relative_path, content)
            _write_exclusive_file(workspace, "receipt.json", receipt_bytes)
            return PatchWorkspaceReference(
                run_id=run["run_id"],
                patch_bundle_id=stored["patch_bundle_id"],
                manifest_proposal_id=manifest["proposal_id"],
                source_sha=run["source_sha"],
                workspace_path=str(workspace),
                receipt_sha256=hashlib.sha256(receipt_bytes).hexdigest(),
                file_count=len(receipt["files"]),
                candidate_bytes=candidate_total,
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

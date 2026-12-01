from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
from dataclasses import dataclass
from collections.abc import Mapping
from pathlib import Path, PurePosixPath
from typing import Any

from .development.contracts import (
    DevelopmentContractError,
    DevelopmentTask,
    ProposedFileChange,
    validate_patch_manifest,
)
from .portfolio_registry import PortfolioRegistry
from .proposal_artifacts import ProposalArtifactError, ProposalArtifactStore


_GIT_SHA = re.compile(r"^[a-f0-9]{40}$")
_SHA256 = re.compile(r"^[a-f0-9]{64}$")
_SOURCE_ROOTS = ("src/", "tests/", "scripts/")
_SOURCE_EXACT = frozenset({"pyproject.toml"})
_RESERVED_SEGMENTS = frozenset(
    {
        ".git",
        ".github",
        ".venv",
        "venv",
        "node_modules",
        "__pycache__",
        ".pytest_cache",
        ".ruff_cache",
        "build",
        "dist",
        "secrets",
        "credentials",
    }
)
_FORBIDDEN_SUFFIXES = (".pem", ".key", ".p12", ".pfx", ".db", ".sqlite", ".sqlite3")
_FORBIDDEN_EXACT = frozenset(
    {
        ".env",
        ".env.local",
        ".env.production",
        "id_rsa",
        "id_ed25519",
        "id_ecdsa",
        "id_dsa",
        "authorized_keys",
        "known_hosts",
        "credentials.json",
        "service-account.json",
        "service_account.json",
        "secrets.json",
        "token.json",
    }
)
_MAX_FILES = 10_000
_MAX_FILE_BYTES = 10 * 1024 * 1024
_MAX_TOTAL_BYTES = 50 * 1024 * 1024



def _windows_workspace_acl_is_private(path: Path) -> bool:
    """Return true only when a Windows directory DACL grants access to trusted principals.

    Windows does not expose POSIX group/world permission bits through chmod or stat.
    Inspect the actual NTFS DACL instead. Any unknown allow ACE or unsupported ACE type
    fails closed. The owner must be the current process user; SYSTEM and local
    Administrators are allowed because they are OS-level principals.
    """
    if os.name != "nt":
        return False

    import ctypes
    from ctypes import wintypes

    class _SidAndAttributes(ctypes.Structure):
        _fields_ = [("Sid", ctypes.c_void_p), ("Attributes", wintypes.DWORD)]

    class _TokenUser(ctypes.Structure):
        _fields_ = [("User", _SidAndAttributes)]

    class _AclSizeInformation(ctypes.Structure):
        _fields_ = [
            ("AceCount", wintypes.DWORD),
            ("AclBytesInUse", wintypes.DWORD),
            ("AclBytesFree", wintypes.DWORD),
        ]

    class _AceHeader(ctypes.Structure):
        _fields_ = [
            ("AceType", wintypes.BYTE),
            ("AceFlags", wintypes.BYTE),
            ("AceSize", wintypes.WORD),
        ]

    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    advapi32.GetNamedSecurityInfoW.argtypes = [
        wintypes.LPWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(ctypes.c_void_p),
    ]
    advapi32.GetNamedSecurityInfoW.restype = wintypes.DWORD
    advapi32.GetSecurityDescriptorDacl.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(wintypes.BOOL),
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(wintypes.BOOL),
    ]
    advapi32.GetSecurityDescriptorDacl.restype = wintypes.BOOL
    advapi32.GetAclInformation.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        wintypes.DWORD,
    ]
    advapi32.GetAclInformation.restype = wintypes.BOOL
    advapi32.GetAce.argtypes = [
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(ctypes.c_void_p),
    ]
    advapi32.GetAce.restype = wintypes.BOOL
    advapi32.ConvertStringSidToSidW.argtypes = [
        wintypes.LPCWSTR,
        ctypes.POINTER(ctypes.c_void_p),
    ]
    advapi32.ConvertStringSidToSidW.restype = wintypes.BOOL
    advapi32.EqualSid.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    advapi32.EqualSid.restype = wintypes.BOOL
    advapi32.IsValidSid.argtypes = [ctypes.c_void_p]
    advapi32.IsValidSid.restype = wintypes.BOOL
    advapi32.GetLengthSid.argtypes = [ctypes.c_void_p]
    advapi32.GetLengthSid.restype = wintypes.DWORD
    advapi32.OpenProcessToken.argtypes = [
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(ctypes.c_void_p),
    ]
    advapi32.OpenProcessToken.restype = wintypes.BOOL
    advapi32.GetTokenInformation.argtypes = [
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    ]
    advapi32.GetTokenInformation.restype = wintypes.BOOL
    kernel32.GetCurrentProcess.restype = ctypes.c_void_p
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel32.CloseHandle.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p

    security_descriptor = ctypes.c_void_p()
    owner_sid = ctypes.c_void_p()
    dacl = ctypes.c_void_p()
    token = ctypes.c_void_p()
    allocated_sids: list[ctypes.c_void_p] = []

    try:
        # SE_FILE_OBJECT=1; OWNER_SECURITY_INFORMATION | DACL_SECURITY_INFORMATION.
        status = advapi32.GetNamedSecurityInfoW(
            str(path),
            1,
            0x00000001 | 0x00000004,
            ctypes.byref(owner_sid),
            None,
            ctypes.byref(dacl),
            None,
            ctypes.byref(security_descriptor),
        )
        if status != 0 or not security_descriptor.value or not owner_sid.value:
            return False

        dacl_present = wintypes.BOOL()
        dacl_defaulted = wintypes.BOOL()
        if not advapi32.GetSecurityDescriptorDacl(
            security_descriptor,
            ctypes.byref(dacl_present),
            ctypes.byref(dacl),
            ctypes.byref(dacl_defaulted),
        ):
            return False
        # An absent or NULL DACL grants unrestricted access.
        if not dacl_present.value or not dacl.value:
            return False

        if not advapi32.OpenProcessToken(
            kernel32.GetCurrentProcess(), 0x0008, ctypes.byref(token)
        ):
            return False
        required = wintypes.DWORD()
        advapi32.GetTokenInformation(token, 1, None, 0, ctypes.byref(required))
        if required.value <= 0:
            return False
        token_buffer = ctypes.create_string_buffer(required.value)
        if not advapi32.GetTokenInformation(
            token, 1, token_buffer, required.value, ctypes.byref(required)
        ):
            return False
        current_user_sid = ctypes.cast(
            token_buffer, ctypes.POINTER(_TokenUser)
        ).contents.User.Sid
        if not current_user_sid or not advapi32.EqualSid(owner_sid, current_user_sid):
            return False

        trusted_sids = [owner_sid]
        # OWNER RIGHTS (S-1-3-4) is an alias for this object owner. The
        # owner SID was already required to equal the current process user.
        for sid_text in ("S-1-5-18", "S-1-5-32-544", "S-1-3-0", "S-1-3-4"):
            sid_pointer = ctypes.c_void_p()
            if not advapi32.ConvertStringSidToSidW(
                sid_text, ctypes.byref(sid_pointer)
            ):
                return False
            allocated_sids.append(sid_pointer)
            trusted_sids.append(sid_pointer)

        acl_info = _AclSizeInformation()
        if not advapi32.GetAclInformation(
            dacl,
            ctypes.byref(acl_info),
            ctypes.sizeof(acl_info),
            2,  # AclSizeInformation
        ):
            return False

        owner_has_applicable_allow = False
        creator_owner = allocated_sids[2]
        for index in range(acl_info.AceCount):
            ace_pointer = ctypes.c_void_p()
            if not advapi32.GetAce(dacl, index, ctypes.byref(ace_pointer)):
                return False
            header = ctypes.cast(
                ace_pointer, ctypes.POINTER(_AceHeader)
            ).contents
            if header.AceType not in {0, 1} or header.AceSize < 20:
                return False

            ace_address = ace_pointer.value
            ace_sid = ctypes.c_void_p(ace_address + 8)  # ACE_HEADER + ACCESS_MASK.
            if (
                not advapi32.IsValidSid(ace_sid)
                or advapi32.GetLengthSid(ace_sid) > header.AceSize - 8
            ):
                return False
            if header.AceType == 1:  # ACCESS_DENIED_ACE_TYPE can only reduce access.
                continue

            is_trusted = any(
                advapi32.EqualSid(ace_sid, trusted_sid)
                for trusted_sid in trusted_sids
                if trusted_sid
            )
            inherit_only = bool(header.AceFlags & 0x08)
            if not is_trusted:
                return False
            # CREATOR OWNER is safe only on inherit-only ACEs; it grants no access
            # to the current directory itself and resolves to the child owner.
            if advapi32.EqualSid(ace_sid, creator_owner):
                if not inherit_only:
                    return False
                continue
            owner_rights = allocated_sids[3]
            if (
                advapi32.EqualSid(ace_sid, owner_sid)
                or advapi32.EqualSid(ace_sid, owner_rights)
            ) and not inherit_only:
                # Both SIDs identify only the owner of this object. Ownership
                # has already been bound to the current process token above.
                owner_has_applicable_allow = True

        return owner_has_applicable_allow
    except Exception:  # noqa: BLE001 - security inspection must fail closed.
        # Security inspection errors must fail closed on every supported Windows build.
        return False
    finally:
        for sid_pointer in allocated_sids:
            if sid_pointer:
                kernel32.LocalFree(sid_pointer)
        if security_descriptor.value:
            kernel32.LocalFree(security_descriptor)
        if token.value:
            kernel32.CloseHandle(token)


def _workspace_root_is_private(path: Path) -> bool:
    """Check POSIX mode bits or the effective Windows DACL, failing closed."""
    if os.name == "nt":
        return _windows_workspace_acl_is_private(path)
    return (stat.S_IMODE(path.stat().st_mode) & 0o077) == 0


class ProposalSnapshotError(ValueError):
    """An immutable proposal could not be materialized into a safe snapshot."""


class ProposalSnapshotUnavailable(ProposalSnapshotError):
    """The trusted source checkout or pinned Git revision is unavailable."""


@dataclass(frozen=True)
class MaterializedProposalSnapshot:
    """A disposable source snapshot; never copy this directory back to a product repo."""

    workspace: Path
    source_sha: str
    manifest_sha256: str
    artifact_sha256: str
    file_count: int
    total_bytes: int


class ProposalSnapshotMaterializer:
    """Materialize source plus a validated proposal into a fresh private directory.

    Only tracked regular files under src/, tests/, scripts/, and the owner-managed
    pyproject.toml are copied from the exact source Git commit. Git metadata, credentials,
    caches, local databases, virtual environments, and host artifacts are not copied.
    The proposed changes are overlaid only after task, path, byte-count, and hash checks.
    """

    def __init__(
        self,
        artifact_store: ProposalArtifactStore,
        portfolio_registry: PortfolioRegistry,
        repository_checkouts: Mapping[str, str | Path],
        workspace_root: str | Path,
        *,
        command_timeout_seconds: float = 5.0,
    ) -> None:
        if not isinstance(artifact_store, ProposalArtifactStore):
            raise TypeError("artifact_store must be a ProposalArtifactStore.")
        if not isinstance(portfolio_registry, PortfolioRegistry):
            raise TypeError("portfolio_registry must be a PortfolioRegistry.")
        if not isinstance(repository_checkouts, Mapping):
            raise TypeError("repository_checkouts must be a trusted URL-to-checkout mapping.")
        if (
            isinstance(command_timeout_seconds, bool)
            or not isinstance(command_timeout_seconds, (int, float))
            or not 0.1 <= command_timeout_seconds <= 30
        ):
            raise ValueError("command_timeout_seconds must be between 0.1 and 30 seconds.")

        resolved_checkouts: dict[str, Path] = {}
        for repository_url, checkout_path in repository_checkouts.items():
            if not isinstance(repository_url, str) or not repository_url.strip():
                raise ValueError("Repository checkout map contains an invalid URL.")
            candidate = Path(checkout_path).expanduser()
            if not candidate.is_absolute() or candidate.is_symlink() or not candidate.is_dir():
                raise ValueError("Trusted source checkouts must be existing absolute non-symlink directories.")
            resolved = candidate.resolve(strict=True)
            resolved_checkouts[repository_url] = resolved

        raw_root = Path(workspace_root).expanduser()
        if not raw_root.is_absolute() or raw_root.is_symlink() or not raw_root.is_dir():
            raise ValueError("workspace_root must be an existing absolute non-symlink directory.")
        resolved_root = raw_root.resolve(strict=True)
        if resolved_root == Path("/"):
            raise ValueError("workspace_root must not be a filesystem root.")
        for checkout in resolved_checkouts.values():
            if resolved_root == checkout or resolved_root in checkout.parents or checkout in resolved_root.parents:
                raise ValueError("workspace_root must be outside every trusted source checkout.")
        if not _workspace_root_is_private(resolved_root):
            raise ValueError("workspace_root must be private (no group/world permissions).")

        self._artifact_store = artifact_store
        self._portfolio_registry = portfolio_registry
        self._repository_checkouts = resolved_checkouts
        self._workspace_root = resolved_root
        self._command_timeout_seconds = float(command_timeout_seconds)

    def _git(self, checkout: Path, *arguments: str, allow_missing: bool = False) -> bytes | None:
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
                capture_output=True,
                env=environment,
                timeout=self._command_timeout_seconds,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            raise ProposalSnapshotUnavailable("Trusted source Git checkout is unavailable.") from None
        if completed.returncode != 0:
            if allow_missing:
                return None
            raise ProposalSnapshotUnavailable("Git could not read the pinned proposal source revision.")
        return completed.stdout

    def _verify_source(self, metadata: dict[str, Any]) -> tuple[Path, str]:
        repository_url = metadata.get("repository_url")
        source_sha = metadata.get("source_sha")
        if not isinstance(repository_url, str) or repository_url not in self._repository_checkouts:
            raise ProposalSnapshotUnavailable("No trusted source checkout is configured for this proposal repository.")
        if not isinstance(source_sha, str) or not _GIT_SHA.fullmatch(source_sha):
            raise ProposalSnapshotError("Proposal source SHA is invalid.")
        checkout = self._repository_checkouts[repository_url]
        root_output = self._git(checkout, "rev-parse", "--show-toplevel")
        try:
            git_root = Path((root_output or b"").decode("utf-8", errors="strict").strip()).resolve()
        except UnicodeDecodeError:
            raise ProposalSnapshotUnavailable("Configured Git checkout root is invalid.") from None
        if git_root != checkout:
            raise ProposalSnapshotUnavailable("Configured source path is not the Git worktree root.")
        verified = self._git(
            checkout,
            "rev-parse",
            "--verify",
            f"{source_sha}^{{commit}}",
            allow_missing=True,
        )
        if not verified or verified.decode("ascii", errors="strict").strip() != source_sha:
            raise ProposalSnapshotUnavailable("The exact proposal source commit is unavailable.")

        product = self._portfolio_registry.get_product(metadata["product_id"])
        work_item = self._portfolio_registry.get_work_item(metadata["work_item_id"])
        if product is None or work_item is None:
            raise ProposalSnapshotError("Proposal portfolio binding is unavailable.")
        if (
            product["repository_url"] != repository_url
            or product["branch"] != metadata.get("source_branch")
            or product["head_sha"] != source_sha
            or work_item["product_id"] != metadata["product_id"]
        ):
            raise ProposalSnapshotError("Proposal no longer matches the registered product source snapshot.")
        return checkout, source_sha

    @staticmethod
    def _allowed_source_path(path: str) -> bool:
        return path in _SOURCE_EXACT or any(path.startswith(prefix) for prefix in _SOURCE_ROOTS)

    @staticmethod
    def _validate_source_path(path: str) -> None:
        if not isinstance(path, str) or not path or len(path) > 1024:
            raise ProposalSnapshotError("Source tree contains an invalid repository path.")
        if "\\" in path or "\x00" in path or path.startswith("/"):
            raise ProposalSnapshotError("Source tree paths must be relative POSIX paths.")
        parts = PurePosixPath(path).parts
        if not parts or any(part in {"", ".", ".."} for part in parts):
            raise ProposalSnapshotError("Source tree contains a traversal path.")
        windows_reserved = {"CON", "PRN", "AUX", "NUL"} | {
            f"{prefix}{index}" for prefix in ("COM", "LPT") for index in range(1, 10)
        }
        for part in parts:
            if (
                part.endswith((" ", "."))
                or any(ord(character) < 32 or ord(character) == 127 for character in part)
                or any(character in '<>:\"|?*' for character in part)
                or part.split(".", 1)[0].upper() in windows_reserved
            ):
                raise ProposalSnapshotError("Source tree contains a non-portable path component.")
        lowered = [part.casefold() for part in parts]
        if any(part in _RESERVED_SEGMENTS for part in lowered):
            raise ProposalSnapshotError("Source tree contains a reserved or generated directory.")
        if any(part in _FORBIDDEN_EXACT or part.startswith(".env.") for part in lowered):
            raise ProposalSnapshotError("Source tree contains an environment or secret file.")
        if any(part.endswith(_FORBIDDEN_SUFFIXES) for part in lowered):
            raise ProposalSnapshotError("Source tree contains a credential or local database file.")
        if not ProposalSnapshotMaterializer._allowed_source_path(path):
            raise ProposalSnapshotError("Source tree path is outside the fixed validation snapshot allowlist.")

    def _source_entries(self, checkout: Path, source_sha: str) -> dict[str, tuple[str, str, int]]:
        output = self._git(
            checkout,
            "ls-tree",
            "-r",
            "-z",
            "--full-tree",
            source_sha,
            "--",
            "src",
            "tests",
            "scripts",
            "pyproject.toml",
        )
        entries: dict[str, tuple[str, str, int]] = {}
        folded_paths: set[str] = set()
        total_bytes = 0
        raw_entries = [item for item in (output or b"").split(b"\x00") if item]
        if len(raw_entries) > _MAX_FILES:
            raise ProposalSnapshotError("Source snapshot exceeds the maximum tracked file count.")
        for raw_entry in raw_entries:
            if b"\t" not in raw_entry:
                raise ProposalSnapshotError("Pinned source tree entry is malformed.")
            header, raw_path = raw_entry.split(b"\t", 1)
            try:
                mode, kind, object_sha = header.decode("ascii").split(" ")
                path = raw_path.decode("utf-8", errors="strict")
            except (UnicodeDecodeError, ValueError):
                raise ProposalSnapshotError("Pinned source tree contains a non-UTF-8 or malformed path.") from None
            self._validate_source_path(path)
            folded = path.casefold()
            if folded in folded_paths:
                raise ProposalSnapshotError("Pinned source tree contains case-colliding paths.")
            folded_paths.add(folded)
            if kind != "blob" or mode not in {"100644", "100755"}:
                raise ProposalSnapshotError("Symlinks, submodules, and non-regular source entries are blocked.")
            size_output = self._git(checkout, "cat-file", "-s", object_sha)
            try:
                size = int((size_output or b"").decode("ascii").strip())
            except (ValueError, UnicodeDecodeError):
                raise ProposalSnapshotError("Pinned source blob size is invalid.") from None
            if size > _MAX_FILE_BYTES:
                raise ProposalSnapshotError("Pinned source file exceeds the 10 MB snapshot limit.")
            total_bytes += size
            if total_bytes > _MAX_TOTAL_BYTES:
                raise ProposalSnapshotError("Pinned source snapshot exceeds the 50 MB total limit.")
            entries[path] = (mode, object_sha, size)
        return entries

    @staticmethod
    def _manifest_digest(manifest: list[dict[str, Any]]) -> str:
        canonical = json.dumps(
            manifest,
            ensure_ascii=True,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
        return hashlib.sha256(canonical).hexdigest()

    @staticmethod
    def _write_file(root: Path, relative_path: str, content: bytes, mode: int) -> None:
        target = root.joinpath(*PurePosixPath(relative_path).parts)
        current = root
        for part in PurePosixPath(relative_path).parts[:-1]:
            current = current / part
            try:
                current.mkdir(mode=0o700)
            except FileExistsError:
                if current.is_symlink() or not current.is_dir():
                    raise ProposalSnapshotError("Snapshot parent path is not a safe directory.") from None
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        flags |= getattr(os, "O_NOFOLLOW", 0)
        try:
            descriptor = os.open(target, flags, 0o600)
            with os.fdopen(descriptor, "wb") as file_handle:
                file_handle.write(content)
            os.chmod(target, mode & 0o755)
        except FileExistsError:
            raise ProposalSnapshotError("Snapshot file path already exists or collides with another path.") from None
        except OSError:
            raise ProposalSnapshotError("Unable to write a safe proposal snapshot file.") from None

    def _validate_artifact(
        self,
        metadata: dict[str, Any],
        work_item: dict[str, Any],
        content_records: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        manifest = metadata.get("manifest")
        if not isinstance(manifest, list) or not isinstance(content_records, list):
            raise ProposalSnapshotError("Proposal manifest or content is corrupt.")
        manifest_by_path = {
            item.get("path"): item for item in manifest if isinstance(item, dict)
        }
        if len(manifest_by_path) != len(manifest) or len(manifest) != len(content_records):
            raise ProposalSnapshotError("Proposal manifest and content records do not match.")
        try:
            task = DevelopmentTask(
                task_id=metadata["task_id"],
                role=metadata["role"],
                objective=work_item["objective"],
                acceptance_criteria=tuple(work_item["acceptance_criteria"]),
                allowed_paths=tuple(work_item["path_allowlist"]),
            )
            changes: list[ProposedFileChange] = []
            for item in content_records:
                content = item.get("content")
                path = item.get("path")
                if not isinstance(content, str) or not isinstance(path, str):
                    raise ProposalSnapshotError("Proposal content record is malformed.")
                encoded = content.encode("utf-8", errors="strict")
                digest = hashlib.sha256(encoded).hexdigest()
                byte_count = len(encoded)
                record = manifest_by_path.get(path)
                if (
                    record is None
                    or item.get("content_sha256") != digest
                    or item.get("content_bytes") != byte_count
                    or record.get("content_sha256") != digest
                    or record.get("content_bytes") != byte_count
                    or record.get("operation") != item.get("operation")
                ):
                    raise ProposalSnapshotError("Proposal content failed its manifest integrity check.")
                changes.append(
                    ProposedFileChange(
                        path=path,
                        operation=item.get("operation"),
                        content_sha256=digest,
                        content_bytes=byte_count,
                    )
                )
            validate_patch_manifest(task, tuple(changes))
        except (KeyError, TypeError, UnicodeEncodeError, DevelopmentContractError) as exc:
            raise ProposalSnapshotError(str(exc) or "Proposal task or manifest is invalid.") from None
        return [
            {
                "path": item["path"],
                "operation": item["operation"],
                "content_sha256": item["content_sha256"],
                "content_bytes": item["content_bytes"],
            }
            for item in sorted(content_records, key=lambda value: value["path"].casefold())
        ]

    def validation_identity(self, proposal_id: str) -> dict[str, str]:
        """Read immutable proposal identity before allocating any disposable snapshot."""
        try:
            metadata = self._artifact_store.get_metadata(proposal_id)
        except ProposalArtifactError as exc:
            raise ProposalSnapshotError(str(exc)) from None
        manifest = metadata.get("manifest")
        if not isinstance(manifest, list):
            raise ProposalSnapshotError("Proposal manifest is corrupt.")
        try:
            manifest_sha256 = self._manifest_digest(manifest)
        except (TypeError, ValueError):
            raise ProposalSnapshotError("Proposal manifest cannot be fingerprinted.") from None
        return {
            "proposal_id": proposal_id,
            "artifact_sha256": metadata["artifact_sha256"],
            "source_sha": metadata["source_sha"],
            "manifest_sha256": manifest_sha256,
        }

    def materialize(self, proposal_id: str) -> MaterializedProposalSnapshot:
        try:
            metadata = self._artifact_store.get_metadata(proposal_id)
            content_records = self._artifact_store._load_content_for_validation(proposal_id)
        except ProposalArtifactError as exc:
            raise ProposalSnapshotError(str(exc)) from None
        work_item = self._portfolio_registry.get_work_item(metadata["work_item_id"])
        if work_item is None:
            raise ProposalSnapshotError("Proposal work item is unavailable.")
        manifest = self._validate_artifact(metadata, work_item, content_records)
        manifest_sha = self._manifest_digest(manifest)
        checkout, source_sha = self._verify_source(metadata)
        source_entries = self._source_entries(checkout, source_sha)

        # Check create/modify semantics against the exact pinned source tree before
        # creating any workspace files.
        proposed_paths = [change["path"] for change in content_records]
        for path in proposed_paths:
            self._validate_source_path(path)
            if any(path.startswith(parent + "/") for parent in source_entries):
                raise ProposalSnapshotError("A proposed path is nested beneath a source file.")
            if any(existing.startswith(path + "/") for existing in source_entries):
                raise ProposalSnapshotError("A proposed file path conflicts with a source directory.")
            if any(other.startswith(path + "/") or path.startswith(other + "/") for other in proposed_paths if other != path):
                raise ProposalSnapshotError("Proposal paths contain a file/directory prefix collision.")

        for change in content_records:
            path = change["path"]
            operation = change["operation"]
            exists = path in source_entries
            if operation == "create" and exists:
                raise ProposalSnapshotError("A proposed create path already exists at the pinned source SHA.")
            if operation == "modify" and not exists:
                raise ProposalSnapshotError("A proposed modify path does not exist at the pinned source SHA.")
            if operation == "modify":
                mode, object_sha, source_size = source_entries[path]
                if mode not in {"100644", "100755"} or source_size > 1_000_000:
                    raise ProposalSnapshotError("Only regular source text files up to 1 MB may be modified.")
                source_blob = self._git(checkout, "cat-file", "blob", object_sha)
                try:
                    source_text = (source_blob or b"").decode("utf-8", errors="strict")
                except UnicodeDecodeError:
                    raise ProposalSnapshotError("Binary or non-UTF-8 source files cannot be modified.") from None
                if "\x00" in source_text:
                    raise ProposalSnapshotError("Source files containing NUL bytes cannot be modified.")

        workspace = Path(tempfile.mkdtemp(prefix="proposal-snapshot-", dir=self._workspace_root))
        os.chmod(workspace, 0o700)
        try:
            total_bytes = 0
            file_count = 0
            proposed_by_path = {change["path"]: change for change in content_records}
            for path, (mode, object_sha, size) in sorted(source_entries.items()):
                if path in proposed_by_path:
                    # A modify operation replaces the pinned source bytes in the
                    # disposable workspace; the original Git object remains untouched.
                    continue
                blob = self._git(checkout, "cat-file", "blob", object_sha)
                if blob is None or len(blob) != size:
                    raise ProposalSnapshotError("Pinned source blob changed or failed its size check.")
                self._write_file(workspace, path, blob, 0o755 if mode == "100755" else 0o644)
                total_bytes += size
                file_count += 1
            for change in content_records:
                encoded = change["content"].encode("utf-8", errors="strict")
                original_mode = source_entries.get(change["path"], ("100644", "", 0))[0]
                output_mode = 0o755 if original_mode == "100755" else 0o644
                self._write_file(workspace, change["path"], encoded, output_mode)
                total_bytes += len(encoded)
                if change["operation"] == "create":
                    file_count += 1
                if total_bytes > _MAX_TOTAL_BYTES:
                    raise ProposalSnapshotError("Materialized snapshot exceeds the 50 MB total limit.")
            self._freeze_snapshot(workspace)
            return MaterializedProposalSnapshot(
                workspace=workspace,
                source_sha=source_sha,
                manifest_sha256=manifest_sha,
                artifact_sha256=metadata["artifact_sha256"],
                file_count=file_count,
                total_bytes=total_bytes,
            )
        except Exception:
            self._remove_snapshot_tree(workspace)
            raise

    @staticmethod
    def _freeze_snapshot(workspace: Path) -> None:
        """Make the snapshot readable/traversable by the configured non-root container UID."""
        for current_root, directories, files in os.walk(workspace, topdown=False, followlinks=False):
            current = Path(current_root)
            for filename in files:
                target = current / filename
                if target.is_symlink():
                    raise ProposalSnapshotError("Snapshot unexpectedly contains a symlink.")
                current_mode = stat.S_IMODE(target.stat().st_mode)
                os.chmod(target, current_mode & ~0o222)
            for directory in directories:
                target = current / directory
                if target.is_symlink():
                    raise ProposalSnapshotError("Snapshot unexpectedly contains a symlink directory.")
                os.chmod(target, 0o555)
        os.chmod(workspace, 0o555)

    @staticmethod
    def _remove_snapshot_tree(workspace: Path) -> None:
        if not workspace.exists() or workspace.is_symlink():
            return
        for current_root, directories, files in os.walk(workspace, topdown=True, followlinks=False):
            current = Path(current_root)
            if os.name == "nt":
                # Windows maps chmod's write bit to the DOS read-only attribute.
                # A frozen snapshot's files cannot be unlinked until that attribute
                # is cleared; POSIX only needs writable parent directories.
                for filename in files:
                    target = current / filename
                    if not target.is_symlink():
                        os.chmod(target, stat.S_IREAD | stat.S_IWRITE)
                for directory in directories:
                    target = current / directory
                    if not target.is_symlink():
                        os.chmod(target, stat.S_IREAD | stat.S_IWRITE | stat.S_IEXEC)
                os.chmod(current, stat.S_IREAD | stat.S_IWRITE | stat.S_IEXEC)
            else:
                os.chmod(current, 0o700)
                for directory in directories:
                    target = current / directory
                    if not target.is_symlink():
                        os.chmod(target, 0o700)
        shutil.rmtree(workspace)

    def cleanup(self, snapshot: MaterializedProposalSnapshot) -> None:
        if not isinstance(snapshot, MaterializedProposalSnapshot):
            raise TypeError("snapshot must be a MaterializedProposalSnapshot.")
        workspace = snapshot.workspace
        if not isinstance(workspace, Path) or workspace.is_symlink():
            raise ProposalSnapshotError("Snapshot workspace reference is invalid.")
        resolved = workspace.resolve(strict=False)
        if resolved.parent != self._workspace_root or not resolved.name.startswith("proposal-snapshot-"):
            raise ProposalSnapshotError("Refusing to remove a path outside the private snapshot root.")
        self._remove_snapshot_tree(resolved)

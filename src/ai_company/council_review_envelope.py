from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Literal


_GIT_OID_RE = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_REPOSITORY_RE = re.compile(r"^[A-Za-z0-9_.-]{1,39}/[A-Za-z0-9_.-]{1,100}$")
_REF_RE = re.compile(r"^[^\x00-\x20\x7f~^:?*\\\[]{1,255}$")
_RFC3339_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})$"
)
_CHANGE_TYPES = frozenset({"added", "modified", "deleted", "renamed"})
_CLASSIFICATIONS = frozenset({"text", "binary", "symlink", "lfs", "submodule"})
_MAX_FILES = 500
_MAX_TOTAL_BLOB_BYTES = 50 * 1024 * 1024
_MAX_CANONICAL_JSON_BYTES = 8 * 1024 * 1024
_MAX_PATH_UTF8_BYTES = 4096
_WINDOWS_RESERVED = frozenset(
    {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
)


class CouncilReviewEnvelopeError(ValueError):
    """A council review envelope or source diff manifest is malformed or unsafe."""


def _fail(message: str) -> None:
    raise CouncilReviewEnvelopeError(message)


def _json_value(value: Any, *, path: str = "$") -> None:
    """Reject non-JSON values and non-string mapping keys before canonical encoding."""
    if value is None or isinstance(value, (str, bool, int)):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            _fail(f"{path} contains a non-finite number.")
        return
    if isinstance(value, Mapping):
        for key, item in value.items():
            if not isinstance(key, str):
                _fail(f"{path} contains a non-string object key.")
            _json_value(item, path=f"{path}.{key}")
        return
    if isinstance(value, list):
        for index, item in enumerate(value):
            _json_value(item, path=f"{path}[{index}]")
        return
    _fail(f"{path} contains a value that is not JSON-compatible.")


def canonical_json_bytes(value: Any) -> bytes:
    """Encode bounded strict canonical UTF-8 JSON with sorted keys and no newline."""
    try:
        _json_value(value)
        encoded = json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8", "strict")
    except CouncilReviewEnvelopeError:
        raise
    except (TypeError, ValueError, UnicodeEncodeError, RecursionError):
        raise CouncilReviewEnvelopeError("The value cannot be represented as canonical JSON.") from None
    if len(encoded) > _MAX_CANONICAL_JSON_BYTES:
        _fail("Canonical JSON exceeds the configured byte limit.")
    return encoded


def _reject_duplicate_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            _fail("Canonical JSON contains a duplicate object key.")
        result[key] = value
    return result


def parse_canonical_json(payload: bytes) -> Any:
    """Parse JSON only when its original bytes are already in the canonical form."""
    if not isinstance(payload, bytes) or not payload:
        _fail("Canonical JSON payload must be non-empty bytes.")
    if len(payload) > _MAX_CANONICAL_JSON_BYTES:
        _fail("Canonical JSON payload exceeds the configured byte limit.")
    try:
        text = payload.decode("utf-8", "strict")
        value = json.loads(
            text,
            object_pairs_hook=_reject_duplicate_pairs,
            parse_constant=lambda _value: _fail("Canonical JSON contains a non-finite number."),
        )
    except CouncilReviewEnvelopeError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError, RecursionError):
        raise CouncilReviewEnvelopeError("Payload is not valid UTF-8 JSON.") from None
    if canonical_json_bytes(value) != payload:
        _fail("JSON payload is valid but is not in canonical byte form.")
    return value


def _sha256(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        _fail(f"{field} must be a lowercase SHA-256 digest.")
    return value


def _git_oid(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _GIT_OID_RE.fullmatch(value):
        _fail(f"{field} must be a lowercase Git object ID.")
    return value


def _positive_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        _fail(f"{field} must be a positive integer.")
    return value


def _non_negative_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        _fail(f"{field} must be a non-negative integer.")
    return value


def _text(value: Any, field: str, *, maximum: int = 512) -> str:
    if (
        not isinstance(value, str)
        or not value
        or value != value.strip()
        or len(value) > maximum
        or any(unicodedata.category(char) in {"Cc", "Cs"} for char in value)
    ):
        _fail(f"{field} must be non-empty bounded text without control characters.")
    return value


def normalize_repository_path(value: Any) -> str:
    """Validate and NFC-normalize one unambiguous repository-relative POSIX path."""
    if not isinstance(value, str) or not value or value.startswith("/") or "\\" in value:
        _fail("Repository paths must be non-empty relative POSIX paths.")
    normalized = unicodedata.normalize("NFC", value)
    try:
        path_size = len(normalized.encode("utf-8", "strict"))
    except UnicodeEncodeError:
        _fail("Repository paths must be valid UTF-8.")
    if path_size > _MAX_PATH_UTF8_BYTES:
        _fail("Repository path exceeds the configured UTF-8 byte limit.")
    if ":" in normalized:
        _fail("Repository paths cannot contain drive or alternate-stream separators.")
    if normalized.startswith("/") or normalized.endswith("/"):
        _fail("Repository paths cannot be absolute or end with a separator.")
    parts = normalized.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        _fail("Repository paths cannot contain empty, dot or parent components.")
    for part in parts:
        if part.endswith((".", " ")):
            _fail("Repository path components cannot end with a dot or space.")
        if any(
            unicodedata.category(char) in {"Cc", "Cf", "Cs"}
            or char in '<>:"|?*'
            for char in part
        ):
            _fail("Repository paths cannot contain control, format or Windows-invalid characters.")
        stem = part.split(".", 1)[0].upper()
        if stem in _WINDOWS_RESERVED or stem in {"COM¹", "COM²", "COM³", "LPT¹", "LPT²", "LPT³"}:
            _fail("Repository path contains a reserved cross-platform filename.")
    return normalized


def _valid_git_ref(value: str) -> bool:
    if not _REF_RE.fullmatch(value) or value == "@" or ".." in value or "@{" in value:
        return False
    if value.startswith("/") or value.endswith(("/", ".")) or "//" in value:
        return False
    for component in value.split("/"):
        if component.startswith(".") or component.endswith(".lock"):
            return False
    return True


def _utc_timestamp(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _RFC3339_RE.fullmatch(value):
        _fail(f"{field} must be a strict RFC 3339 timestamp.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (ValueError, TypeError):
        _fail(f"{field} must be an RFC 3339 timestamp.")
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        _fail(f"{field} must include a UTC offset.")
    normalized = parsed.astimezone(timezone.utc)
    return normalized.isoformat(timespec="microseconds").replace("+00:00", "Z")


@dataclass(frozen=True, slots=True)
class GitTreeObject:
    """An immutable tree-entry identity, including content digest when it is a blob."""

    mode: str
    object_type: Literal["blob", "commit"]
    object_id: str
    classification: Literal["text", "binary", "symlink", "lfs", "submodule"]
    size_bytes: int | None
    blob_sha256: str | None
    lfs_oid_sha256: str | None = None
    lfs_size_bytes: int | None = None

    def __post_init__(self) -> None:
        _git_oid(self.object_id, "Git object ID")
        if self.mode not in {"100644", "100755", "120000", "160000"}:
            _fail("Unsupported Git tree mode.")
        if self.classification not in _CLASSIFICATIONS:
            _fail("Unsupported file classification.")

        if self.mode == "160000":
            if (
                self.object_type != "commit"
                or self.classification != "submodule"
                or self.size_bytes is not None
                or self.blob_sha256 is not None
                or self.lfs_oid_sha256 is not None
                or self.lfs_size_bytes is not None
            ):
                _fail("Submodule entries must bind a commit ID and no blob metadata.")
            return

        if self.object_type != "blob" or self.classification == "submodule":
            _fail("Non-submodule tree entries must be blob objects.")
        _non_negative_int(self.size_bytes, "Blob size")
        _sha256(self.blob_sha256, "Blob SHA-256")

        if self.mode == "120000" and self.classification != "symlink":
            _fail("Git symlink mode must use the symlink classification.")
        if self.mode in {"100644", "100755"} and self.classification == "symlink":
            _fail("Symlink classification requires Git symlink mode.")
        if self.classification == "lfs":
            _sha256(self.lfs_oid_sha256, "LFS object SHA-256")
            _non_negative_int(self.lfs_size_bytes, "LFS object size")
        elif self.lfs_oid_sha256 is not None or self.lfs_size_bytes is not None:
            _fail("LFS metadata is allowed only for LFS pointer blobs.")

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "object_type": self.object_type,
            "object_id": self.object_id,
            "classification": self.classification,
            "size_bytes": self.size_bytes,
            "blob_sha256": self.blob_sha256,
            "lfs_oid_sha256": self.lfs_oid_sha256,
            "lfs_size_bytes": self.lfs_size_bytes,
        }


@dataclass(frozen=True, slots=True)
class DiffFile:
    """One file transition between the exact base and head Git trees."""

    path: str
    change_type: Literal["added", "modified", "deleted", "renamed"]
    base: GitTreeObject | None
    head: GitTreeObject | None
    previous_path: str | None = None
    patch_sha256: str | None = None

    def __post_init__(self) -> None:
        normalized_path = normalize_repository_path(self.path)
        object.__setattr__(self, "path", normalized_path)
        if self.change_type not in _CHANGE_TYPES:
            _fail("Unsupported changed-file operation.")
        if self.change_type == "added":
            valid = self.base is None and self.head is not None and self.previous_path is None
        elif self.change_type == "modified":
            valid = self.base is not None and self.head is not None and self.previous_path is None
        elif self.change_type == "deleted":
            valid = self.base is not None and self.head is None and self.previous_path is None
        else:
            valid = self.base is not None and self.head is not None and self.previous_path is not None
        if not valid:
            _fail("Changed-file status does not match its base/head tree entries.")
        if self.previous_path is not None:
            previous = normalize_repository_path(self.previous_path)
            if previous == normalized_path:
                _fail("A rename must have distinct source and destination paths.")
            object.__setattr__(self, "previous_path", previous)
        if self.patch_sha256 is not None:
            _sha256(self.patch_sha256, "Patch SHA-256")
        if any(
            tree_object is not None and tree_object.classification == "text"
            for tree_object in (self.base, self.head)
        ) and self.patch_sha256 is None:
            _fail("Textual changed files require a deterministic patch digest.")

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "previous_path": self.previous_path,
            "change_type": self.change_type,
            "base": self.base.to_dict() if self.base is not None else None,
            "head": self.head.to_dict() if self.head is not None else None,
            "patch_sha256": self.patch_sha256,
        }


@dataclass(frozen=True, slots=True)
class DiffManifest:
    """Canonical immutable diff-manifest bytes and their content digest."""

    base_sha: str
    head_sha: str
    canonical_bytes: bytes
    sha256: str
    file_count: int
    total_blob_bytes: int


def build_diff_manifest(
    files: Sequence[DiffFile],
    *,
    base_sha: str,
    head_sha: str,
    max_files: int = _MAX_FILES,
    max_total_blob_bytes: int = _MAX_TOTAL_BLOB_BYTES,
) -> DiffManifest:
    """Build a bounded manifest from already-resolved exact base/head tree objects.

    This pure function does not retrieve GitHub data. Its caller must obtain every
    entry by immutable tree/blob object ID at the envelope's exact base and head SHAs.
    """
    _git_oid(base_sha, "Diff manifest base SHA")
    _git_oid(head_sha, "Diff manifest head SHA")
    if base_sha == head_sha:
        _fail("Diff manifest base and head SHAs must be different.")
    if isinstance(files, (str, bytes)) or not isinstance(files, Sequence):
        _fail("Diff manifest files must be a sequence.")
    if isinstance(max_files, bool) or not isinstance(max_files, int) or max_files < 1:
        _fail("max_files must be a positive integer.")
    if (
        isinstance(max_total_blob_bytes, bool)
        or not isinstance(max_total_blob_bytes, int)
        or max_total_blob_bytes < 0
    ):
        _fail("max_total_blob_bytes must be a non-negative integer.")
    if not files or len(files) > min(max_files, _MAX_FILES):
        _fail("Diff manifest file count is outside the configured bounds.")
    if not all(isinstance(item, DiffFile) for item in files):
        _fail("Diff manifest entries must be validated DiffFile objects.")

    referenced_paths: dict[str, str] = {}
    destinations: set[str] = set()
    for item in files:
        for path_value in (item.path, item.previous_path):
            if path_value is None:
                continue
            collision_key = path_value.casefold()
            previous_spelling = referenced_paths.get(collision_key)
            if previous_spelling is not None:
                if previous_spelling != path_value:
                    _fail("Diff manifest contains a Unicode/case-normalization path collision.")
                _fail("Diff manifest references the same path more than once.")
            referenced_paths[collision_key] = path_value
        if item.path in destinations:
            _fail("Diff manifest contains duplicate destination paths.")
        destinations.add(item.path)

    unique_blobs: dict[str, tuple[int, str, str, str | None, int | None]] = {}
    unique_lfs_objects: dict[str, int] = {}
    for item in files:
        for tree_object in (item.base, item.head):
            if tree_object is None or tree_object.object_type != "blob":
                continue
            assert tree_object.size_bytes is not None
            assert tree_object.blob_sha256 is not None
            current = (
                tree_object.size_bytes,
                tree_object.blob_sha256,
                tree_object.classification,
                tree_object.lfs_oid_sha256,
                tree_object.lfs_size_bytes,
            )
            previous = unique_blobs.get(tree_object.object_id)
            if previous is not None and previous != current:
                _fail("The same Git blob object ID has conflicting content metadata.")
            unique_blobs[tree_object.object_id] = current
            if tree_object.classification == "lfs":
                assert tree_object.lfs_oid_sha256 is not None
                assert tree_object.lfs_size_bytes is not None
                prior_lfs_size = unique_lfs_objects.get(tree_object.lfs_oid_sha256)
                if prior_lfs_size is not None and prior_lfs_size != tree_object.lfs_size_bytes:
                    _fail("The same LFS object ID has conflicting size metadata.")
                unique_lfs_objects[tree_object.lfs_oid_sha256] = tree_object.lfs_size_bytes
    total_blob_bytes = sum(item[0] for item in unique_blobs.values()) + sum(
        unique_lfs_objects.values()
    )
    if total_blob_bytes > max_total_blob_bytes:
        _fail("Diff manifest exceeds the total unique blob-byte limit.")

    ordered = sorted(files, key=lambda item: item.path.encode("utf-8"))
    document = {
        "schema_version": 1,
        "source": {"base_sha": base_sha, "head_sha": head_sha},
        "files": [item.to_dict() for item in ordered],
        "file_count": len(ordered),
        "total_blob_bytes": total_blob_bytes,
    }
    encoded = canonical_json_bytes(document)
    return DiffManifest(
        base_sha=base_sha,
        head_sha=head_sha,
        canonical_bytes=encoded,
        sha256=hashlib.sha256(encoded).hexdigest(),
        file_count=len(ordered),
        total_blob_bytes=total_blob_bytes,
    )


@dataclass(frozen=True, slots=True)
class CouncilReviewEnvelope:
    """Validated, immutable source identity for one Stage 98 PR review round."""

    round_id: str
    repository_node_id: str
    repository_full_name: str
    repository_url: str
    pull_request_number: int
    pull_request_url: str
    pull_request_state: Literal["open"]
    pull_request_is_draft: bool
    pull_request_author_node_id: str
    pull_request_author_login: str
    base_ref: str
    base_sha: str
    head_ref: str
    head_sha: str
    merge_base_sha: str
    head_repository_node_id: str
    head_repository_full_name: str
    head_repository_url: str
    diff_manifest_sha256: str
    diff_manifest_base_sha: str
    diff_manifest_head_sha: str
    diff_manifest_schema_version: int
    diff_file_count: int
    diff_total_blob_bytes: int
    check_inventory_sha256: str
    required_ci_run_ids: tuple[int, ...]
    required_codeql_run_ids: tuple[int, ...]
    created_at: str
    expires_at: str
    verified_at: str

    def __post_init__(self) -> None:
        try:
            parsed_uuid = uuid.UUID(self.round_id)
        except (ValueError, TypeError, AttributeError):
            _fail("round_id must be a canonical UUID.")
        if str(parsed_uuid) != self.round_id:
            _fail("round_id must be a canonical UUID.")
        _text(self.repository_node_id, "repository_node_id", maximum=128)
        _text(self.repository_full_name, "repository_full_name", maximum=140)
        if not _REPOSITORY_RE.fullmatch(self.repository_full_name):
            _fail("repository_full_name is malformed.")
        expected_repo_url = f"https://github.com/{self.repository_full_name}"
        if self.repository_url != expected_repo_url:
            _fail("repository_url does not match the registered GitHub repository.")
        _positive_int(self.pull_request_number, "pull_request_number")
        _text(self.pull_request_url, "pull_request_url", maximum=512)
        expected_pr_url = f"{expected_repo_url}/pull/{self.pull_request_number}"
        if self.pull_request_url != expected_pr_url:
            _fail("pull_request_url does not match the repository and PR number.")
        if self.pull_request_state != "open":
            _fail("Only an open pull request can be placed in a review envelope.")
        if not isinstance(self.pull_request_is_draft, bool):
            _fail("pull_request_is_draft must be a boolean.")
        _text(self.pull_request_author_node_id, "pull_request_author_node_id", maximum=128)
        _text(self.pull_request_author_login, "pull_request_author_login", maximum=39)
        if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?", self.pull_request_author_login):
            _fail("pull_request_author_login must be a GitHub login.")
        _text(self.base_ref, "base_ref", maximum=255)
        _text(self.head_ref, "head_ref", maximum=255)
        if not _valid_git_ref(self.base_ref) or not _valid_git_ref(self.head_ref):
            _fail("Source refs do not satisfy Git check-ref-format rules.")
        _git_oid(self.base_sha, "base_sha")
        _git_oid(self.head_sha, "head_sha")
        _git_oid(self.merge_base_sha, "merge_base_sha")
        _text(self.head_repository_node_id, "head_repository_node_id", maximum=128)
        _text(self.head_repository_full_name, "head_repository_full_name", maximum=140)
        if not _REPOSITORY_RE.fullmatch(self.head_repository_full_name):
            _fail("head_repository_full_name is malformed.")
        if (
            self.head_repository_node_id != self.repository_node_id
            or self.head_repository_full_name != self.repository_full_name
            or self.head_repository_url != self.repository_url
        ):
            _fail("Pull-request source repository must match the registered target repository; forks are blocked.")
        _sha256(self.diff_manifest_sha256, "diff_manifest_sha256")
        _git_oid(self.diff_manifest_base_sha, "diff_manifest_base_sha")
        _git_oid(self.diff_manifest_head_sha, "diff_manifest_head_sha")
        if (
            self.diff_manifest_base_sha != self.base_sha
            or self.diff_manifest_head_sha != self.head_sha
        ):
            _fail("Diff manifest base/head SHAs must match the envelope source SHAs.")
        if (
            isinstance(self.diff_manifest_schema_version, bool)
            or self.diff_manifest_schema_version != 1
        ):
            _fail("Unsupported diff manifest schema version.")
        _positive_int(self.diff_file_count, "diff_file_count")
        if self.diff_file_count > _MAX_FILES:
            _fail("Envelope diff file count exceeds the configured maximum.")
        _non_negative_int(self.diff_total_blob_bytes, "diff_total_blob_bytes")
        if self.diff_total_blob_bytes > _MAX_TOTAL_BLOB_BYTES:
            _fail("Envelope diff byte count exceeds the configured maximum.")
        _sha256(self.check_inventory_sha256, "check_inventory_sha256")
        for field, value in (
            ("required_ci_run_ids", self.required_ci_run_ids),
            ("required_codeql_run_ids", self.required_codeql_run_ids),
        ):
            if isinstance(value, (str, bytes)) or not isinstance(value, Sequence) or not value:
                _fail(f"{field} must be a non-empty sequence.")
            normalized = tuple(_positive_int(item, field) for item in value)
            if len(set(normalized)) != len(normalized):
                _fail(f"{field} cannot contain duplicate run IDs.")
            object.__setattr__(self, field, tuple(sorted(normalized)))
        created = _utc_timestamp(self.created_at, "created_at")
        expires = _utc_timestamp(self.expires_at, "expires_at")
        verified = _utc_timestamp(self.verified_at, "verified_at")
        if datetime.fromisoformat(expires.replace("Z", "+00:00")) <= datetime.fromisoformat(
            created.replace("Z", "+00:00")
        ):
            _fail("expires_at must be later than created_at.")
        object.__setattr__(self, "created_at", created)
        object.__setattr__(self, "expires_at", expires)
        object.__setattr__(self, "verified_at", verified)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "protocol_version": "council-pr-review/1",
            "round_id": self.round_id,
            "repository": {
                "node_id": self.repository_node_id,
                "full_name": self.repository_full_name,
                "html_url": self.repository_url,
            },
            "pull_request": {
                "number": self.pull_request_number,
                "html_url": self.pull_request_url,
                "state": self.pull_request_state,
                "is_draft": self.pull_request_is_draft,
                "author_node_id": self.pull_request_author_node_id,
                "author_login": self.pull_request_author_login,
            },
            "source": {
                "base_ref": self.base_ref,
                "base_sha": self.base_sha,
                "head_ref": self.head_ref,
                "head_sha": self.head_sha,
                "merge_base_sha": self.merge_base_sha,
                "head_repository_node_id": self.head_repository_node_id,
                "head_repository_full_name": self.head_repository_full_name,
                "head_repository_url": self.head_repository_url,
            },
            "diff": {
                "manifest_base_sha": self.diff_manifest_base_sha,
                "manifest_head_sha": self.diff_manifest_head_sha,
                "manifest_schema_version": self.diff_manifest_schema_version,
                "file_count": self.diff_file_count,
                "total_blob_bytes": self.diff_total_blob_bytes,
                "manifest_sha256": self.diff_manifest_sha256,
            },
            "checks": {
                "inventory_sha256": self.check_inventory_sha256,
                "required_ci_run_ids": list(self.required_ci_run_ids),
                "required_codeql_run_ids": list(self.required_codeql_run_ids),
            },
            "created_at": self.created_at,
            "expires_at": self.expires_at,
            "verified_at": self.verified_at,
        }

    @property
    def canonical_bytes(self) -> bytes:
        return canonical_json_bytes(self.to_dict())

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.canonical_bytes).hexdigest()


def envelope_from_dict(value: Any) -> CouncilReviewEnvelope:
    """Strictly construct an envelope from the exact version-1 wire schema."""
    if not isinstance(value, Mapping):
        _fail("Council review envelope must be a JSON object.")
    expected_root = {
        "schema_version", "protocol_version", "round_id", "repository", "pull_request",
        "source", "diff", "checks", "created_at", "expires_at", "verified_at",
    }
    if (
        set(value) != expected_root
        or isinstance(value.get("schema_version"), bool)
        or value.get("schema_version") != 1
    ):
        _fail("Council review envelope has missing, unknown or unsupported root fields.")
    if value.get("protocol_version") != "council-pr-review/1":
        _fail("Unsupported council review protocol version.")
    nested_fields = {
        "repository": {"node_id", "full_name", "html_url"},
        "pull_request": {
            "number", "html_url", "state", "is_draft", "author_node_id", "author_login"
        },
        "source": {
            "base_ref", "base_sha", "head_ref", "head_sha", "merge_base_sha",
            "head_repository_node_id", "head_repository_full_name", "head_repository_url",
        },
        "diff": {
            "manifest_base_sha", "manifest_head_sha", "manifest_schema_version",
            "file_count", "total_blob_bytes", "manifest_sha256",
        },
        "checks": {"inventory_sha256", "required_ci_run_ids", "required_codeql_run_ids"},
    }
    for field, expected in nested_fields.items():
        nested = value.get(field)
        if not isinstance(nested, Mapping) or set(nested) != expected:
            _fail(f"Council review envelope {field} object has missing or unknown fields.")
    repository = value["repository"]
    pull_request = value["pull_request"]
    source = value["source"]
    diff = value["diff"]
    checks = value["checks"]
    return CouncilReviewEnvelope(
        round_id=value["round_id"],
        repository_node_id=repository["node_id"],
        repository_full_name=repository["full_name"],
        repository_url=repository["html_url"],
        pull_request_number=pull_request["number"],
        pull_request_url=pull_request["html_url"],
        pull_request_state=pull_request["state"],
        pull_request_is_draft=pull_request["is_draft"],
        pull_request_author_node_id=pull_request["author_node_id"],
        pull_request_author_login=pull_request["author_login"],
        base_ref=source["base_ref"],
        base_sha=source["base_sha"],
        head_ref=source["head_ref"],
        head_sha=source["head_sha"],
        merge_base_sha=source["merge_base_sha"],
        head_repository_node_id=source["head_repository_node_id"],
        head_repository_full_name=source["head_repository_full_name"],
        head_repository_url=source["head_repository_url"],
        diff_manifest_sha256=diff["manifest_sha256"],
        diff_manifest_base_sha=diff["manifest_base_sha"],
        diff_manifest_head_sha=diff["manifest_head_sha"],
        diff_manifest_schema_version=diff["manifest_schema_version"],
        diff_file_count=diff["file_count"],
        diff_total_blob_bytes=diff["total_blob_bytes"],
        check_inventory_sha256=checks["inventory_sha256"],
        required_ci_run_ids=checks["required_ci_run_ids"],
        required_codeql_run_ids=checks["required_codeql_run_ids"],
        created_at=value["created_at"],
        expires_at=value["expires_at"],
        verified_at=value["verified_at"],
    )

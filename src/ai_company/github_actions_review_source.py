from __future__ import annotations

import base64
import difflib
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Mapping
from urllib.parse import quote

import httpx

from .council_review_envelope import (
    CouncilReviewEnvelope,
    DiffFile,
    DiffManifest,
    GitTreeObject,
    build_diff_manifest,
    canonical_json_bytes,
    normalize_repository_path,
)

_API_BASE = "https://api.github.com"
_API_VERSION = "2022-11-28"
_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_LFS_POINTER_RE = re.compile(
    rb"version https://git-lfs\.github\.com/spec/v1\n"
    rb"oid sha256:([0-9a-f]{64})\n"
    rb"size ([0-9]+)\n?"
)
_MAX_JSON_BYTES = 8 * 1024 * 1024
_MAX_BLOB_JSON_BYTES = 14 * 1024 * 1024
_MAX_BLOB_BYTES = 10 * 1024 * 1024
_MAX_TREE_ENTRIES = 100_000
_MAX_CHANGED_FILES = 500
_MAX_TOTAL_BLOB_BYTES = 50 * 1024 * 1024


class GitHubSourceEvidenceError(ValueError):
    """GitHub's current PR or immutable source objects do not match the review envelope."""


class GitHubSourceEvidenceUnavailable(RuntimeError):
    """Required GitHub source evidence is inaccessible, incomplete or rate-limited."""


def _fail(message: str) -> None:
    raise GitHubSourceEvidenceError(message)


def _strict_json(raw: bytes, *, label: str, maximum: int) -> Any:
    if not isinstance(raw, bytes) or not raw or len(raw) > maximum:
        raise GitHubSourceEvidenceUnavailable(
            f"{label} is empty or exceeds its configured response limit."
        )

    def reject_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                _fail(f"{label} contains duplicate JSON keys.")
            result[key] = value
        return result

    try:
        return json.loads(
            raw.decode("utf-8", "strict"),
            object_pairs_hook=reject_duplicates,
            parse_constant=lambda _value: _fail(f"{label} contains a non-finite number."),
        )
    except GitHubSourceEvidenceError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError, RecursionError):
        raise GitHubSourceEvidenceUnavailable(f"{label} is not valid UTF-8 JSON.") from None


def _text(value: Any, field: str, *, maximum: int = 512) -> str:
    if (
        not isinstance(value, str)
        or not value
        or value != value.strip()
        or len(value) > maximum
        or any(ord(char) < 32 or ord(char) == 127 for char in value)
    ):
        _fail(f"{field} is malformed.")
    return value


def _positive_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        _fail(f"{field} must be a positive integer.")
    return value


def _git_sha(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _SHA_RE.fullmatch(value):
        _fail(f"{field} must be a full lowercase Git SHA-1 object ID.")
    return value


def _repo_object(
    value: Any,
    *,
    field: str,
    full_name: str,
    repository_id: str,
    node_id: str,
) -> None:
    if not isinstance(value, Mapping):
        _fail(f"{field} repository object is missing.")
    if _text(value.get("full_name"), f"{field}.full_name", maximum=140).casefold() != full_name.casefold():
        _fail(f"{field} repository name does not match the registered repository.")
    repo_id = value.get("id")
    if isinstance(repo_id, bool) or str(repo_id) != repository_id:
        _fail(f"{field} repository ID does not match the registered repository.")
    if value.get("node_id") != node_id:
        _fail(f"{field} repository node ID does not match the review envelope.")


def _path_key(path: str) -> str:
    return path.casefold()


def _entry_sha(value: Any, field: str) -> str:
    return _git_sha(value, field)


@dataclass(frozen=True, slots=True)
class VerifiedSourcePatch:
    """Exact UTF-8 unified patch derived from immutable base/head Git blobs.

    Non-text transitions retain their immutable metadata but deliberately have no
    rendered patch. A later reviewer-task builder must reject such transitions
    rather than silently omit content the model cannot inspect.
    """

    diff_file: DiffFile
    patch_text: str | None

    def __post_init__(self) -> None:
        if not isinstance(self.diff_file, DiffFile):
            _fail("Verified source patches require a validated DiffFile.")
        has_text_object = any(
            item is not None and item.classification == "text"
            for item in (self.diff_file.base, self.diff_file.head)
        )
        if has_text_object:
            if not isinstance(self.patch_text, str):
                _fail("Text source transitions require their exact UTF-8 unified patch.")
            try:
                raw = self.patch_text.encode("utf-8", "strict")
            except UnicodeEncodeError:
                _fail("Unified source patch is not valid UTF-8.")
            if (
                self.diff_file.patch_sha256 is None
                or hashlib.sha256(raw).hexdigest() != self.diff_file.patch_sha256
            ):
                _fail("Unified source patch bytes do not match the immutable diff-manifest digest.")
        elif self.patch_text is not None or self.diff_file.patch_sha256 is not None:
            _fail("Non-text source transitions cannot carry a textual patch.")


@dataclass(frozen=True, slots=True)
class VerifiedGitHubSourceEvidence:
    """Exact open-PR identity, canonical diff manifest and derived patch content."""

    repository_full_name: str
    repository_id: str
    pull_request_number: int
    base_ref: str
    base_sha: str
    base_tree_sha: str
    head_ref: str
    head_sha: str
    head_tree_sha: str
    merge_base_sha: str
    diff_manifest: DiffManifest
    verified_at: str
    evidence_sha256: str
    review_patches: tuple[VerifiedSourcePatch, ...] = ()

class GitHubReviewSourceVerifier:
    """Read-only verifier for exact PR identity, merge-base and immutable Git trees.

    This component verifies source bytes and tree transitions only. It does not verify
    CI/CodeQL, deployments, repository rulesets, model execution or reviewer receipts;
    those are independent evidence gates and must not be inferred from this result.
    Fork PRs, truncated trees, unresolved blobs, unsupported tree modes, stale SHAs,
    malformed API responses and size-limit violations fail closed.
    """

    def __init__(
        self,
        *,
        repository_full_name: str,
        repository_id: str | int,
        repository_node_id: str,
        timeout_seconds: float = 8.0,
        transport: httpx.BaseTransport | None = None,
        max_changed_files: int = _MAX_CHANGED_FILES,
        max_total_blob_bytes: int = _MAX_TOTAL_BLOB_BYTES,
    ) -> None:
        if (
            not isinstance(repository_full_name, str)
            or not re.fullmatch(r"[A-Za-z0-9_.-]{1,39}/[A-Za-z0-9_.-]{1,100}", repository_full_name)
        ):
            raise ValueError("repository_full_name must be a GitHub owner/repository slug.")
        if isinstance(repository_id, bool) or not str(repository_id).isdigit() or int(repository_id) < 1:
            raise ValueError("repository_id must be a positive GitHub repository ID.")
        if not isinstance(repository_node_id, str) or not repository_node_id.strip():
            raise ValueError("repository_node_id must be non-empty.")
        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not 1.0 <= float(timeout_seconds) <= 30.0
        ):
            raise ValueError("timeout_seconds must be between 1 and 30 seconds.")
        if isinstance(max_changed_files, bool) or not isinstance(max_changed_files, int) or not 1 <= max_changed_files <= _MAX_CHANGED_FILES:
            raise ValueError("max_changed_files must be between 1 and 500.")
        if isinstance(max_total_blob_bytes, bool) or not isinstance(max_total_blob_bytes, int) or not 0 <= max_total_blob_bytes <= _MAX_TOTAL_BLOB_BYTES:
            raise ValueError("max_total_blob_bytes must be between 0 and 50 MiB.")
        self.repository_full_name = repository_full_name
        self.repository_id = str(repository_id)
        self.repository_node_id = repository_node_id
        self.timeout_seconds = float(timeout_seconds)
        self._transport = transport
        self.max_changed_files = max_changed_files
        self.max_total_blob_bytes = max_total_blob_bytes

    def _get_json(
        self,
        client: httpx.Client,
        endpoint: str,
        *,
        label: str,
        maximum: int = _MAX_JSON_BYTES,
    ) -> Any:
        try:
            response = client.get(f"{_API_BASE}{endpoint}")
        except (httpx.HTTPError, OSError, ValueError):
            raise GitHubSourceEvidenceUnavailable(
                f"{label} could not be retrieved from GitHub."
            ) from None
        if response.status_code in {403, 404, 409, 422, 429, 500, 502, 503, 504}:
            raise GitHubSourceEvidenceUnavailable(
                f"{label} is unavailable, inaccessible, incomplete or rate-limited."
            )
        if response.status_code != 200:
            raise GitHubSourceEvidenceUnavailable(
                f"{label} returned an unexpected HTTP status."
            )
        return _strict_json(response.content, label=label, maximum=maximum)

    def _get_pr(
        self, client: httpx.Client, envelope: CouncilReviewEnvelope
    ) -> None:
        pr = self._get_json(
            client,
            f"/repos/{self.repository_full_name}/pulls/{envelope.pull_request_number}",
            label="GitHub pull request",
        )
        if not isinstance(pr, Mapping):
            _fail("GitHub pull request response must be an object.")
        if _positive_int(pr.get("number"), "pull request number") != envelope.pull_request_number:
            _fail("GitHub returned a different pull request number.")
        if pr.get("state") != "open":
            _fail("Only an open pull request can receive a review assignment.")
        if pr.get("draft") is not envelope.pull_request_is_draft:
            _fail("Pull-request draft state changed after the review envelope was created.")
        if pr.get("html_url") != envelope.pull_request_url:
            _fail("Pull-request URL does not match the immutable review envelope.")

        author = pr.get("user")
        if not isinstance(author, Mapping):
            _fail("Pull-request author identity is missing.")
        if author.get("node_id") != envelope.pull_request_author_node_id:
            _fail("Pull-request author node ID changed.")
        if author.get("login") != envelope.pull_request_author_login:
            _fail("Pull-request author login changed.")

        base = pr.get("base")
        head = pr.get("head")
        if not isinstance(base, Mapping) or not isinstance(head, Mapping):
            _fail("Pull-request base or head identity is missing.")
        if base.get("ref") != envelope.base_ref or head.get("ref") != envelope.head_ref:
            _fail("Pull-request base or head ref changed.")
        if _git_sha(base.get("sha"), "pull request base SHA") != envelope.base_sha:
            _fail("Pull-request base SHA changed.")
        if _git_sha(head.get("sha"), "pull request head SHA") != envelope.head_sha:
            _fail("Pull-request head SHA changed.")

        _repo_object(
            base.get("repo"),
            field="pull request base",
            full_name=self.repository_full_name,
            repository_id=self.repository_id,
            node_id=self.repository_node_id,
        )
        _repo_object(
            head.get("repo"),
            field="pull request head",
            full_name=envelope.head_repository_full_name,
            repository_id=self.repository_id,
            node_id=envelope.head_repository_node_id,
        )
        if (
            envelope.repository_full_name.casefold() != self.repository_full_name.casefold()
            or envelope.repository_node_id != self.repository_node_id
            or envelope.head_repository_full_name.casefold() != self.repository_full_name.casefold()
            or envelope.head_repository_node_id != self.repository_node_id
        ):
            _fail("The review envelope does not identify the configured same-repository source.")

    def _commit_tree_sha(
        self, client: httpx.Client, commit_sha: str, *, label: str
    ) -> str:
        commit = self._get_json(
            client,
            f"/repos/{self.repository_full_name}/git/commits/{commit_sha}",
            label=f"{label} commit",
        )
        if not isinstance(commit, Mapping) or _git_sha(commit.get("sha"), f"{label} commit SHA") != commit_sha:
            _fail(f"{label} commit response does not match the requested immutable SHA.")
        tree = commit.get("tree")
        if not isinstance(tree, Mapping):
            _fail(f"{label} commit has no Git tree identity.")
        return _git_sha(tree.get("sha"), f"{label} tree SHA")

    def _tree_entries(
        self, client: httpx.Client, tree_sha: str, *, label: str
    ) -> dict[str, Mapping[str, Any]]:
        tree = self._get_json(
            client,
            f"/repos/{self.repository_full_name}/git/trees/{tree_sha}?recursive=1",
            label=f"{label} recursive Git tree",
            maximum=_MAX_JSON_BYTES,
        )
        if not isinstance(tree, Mapping) or _git_sha(tree.get("sha"), f"{label} returned tree SHA") != tree_sha:
            _fail(f"{label} Git tree response does not match the requested tree object.")
        if tree.get("truncated") is not False:
            raise GitHubSourceEvidenceUnavailable(
                f"{label} Git tree is truncated or does not explicitly prove completeness."
            )
        entries = tree.get("tree")
        if not isinstance(entries, list) or len(entries) > _MAX_TREE_ENTRIES:
            raise GitHubSourceEvidenceUnavailable(
                f"{label} Git tree is missing or exceeds the entry-count limit."
            )
        result: dict[str, Mapping[str, Any]] = {}
        normalized_paths: dict[str, str] = {}
        for entry in entries:
            if not isinstance(entry, Mapping):
                _fail(f"{label} Git tree contains a malformed entry.")
            path = normalize_repository_path(entry.get("path"))
            collision = _path_key(path)
            previous = normalized_paths.get(collision)
            if previous is not None:
                _fail(f"{label} Git tree contains duplicate or case-colliding paths.")
            normalized_paths[collision] = path
            mode = entry.get("mode")
            object_type = entry.get("type")
            if object_type == "tree" and mode == "040000":
                _entry_sha(entry.get("sha"), f"{label} directory tree SHA")
                continue
            if object_type not in {"blob", "commit"}:
                _fail(f"{label} Git tree contains an unsupported object type.")
            if object_type == "commit":
                if mode != "160000":
                    _fail(f"{label} Git tree has a commit object outside submodule mode.")
                _entry_sha(entry.get("sha"), f"{label} submodule commit SHA")
                if "size" in entry and entry.get("size") is not None:
                    _fail(f"{label} submodule entry unexpectedly contains a blob size.")
            else:
                if mode not in {"100644", "100755", "120000"}:
                    _fail(f"{label} Git tree contains an unsupported blob mode.")
                size = entry.get("size")
                if isinstance(size, bool) or not isinstance(size, int) or size < 0:
                    _fail(f"{label} blob size is missing or malformed.")
                _entry_sha(entry.get("sha"), f"{label} blob SHA")
            result[path] = entry
        return result

    def _blob_bytes(
        self, client: httpx.Client, object_id: str, *, cache: dict[str, bytes]
    ) -> bytes:
        cached = cache.get(object_id)
        if cached is not None:
            return cached
        blob = self._get_json(
            client,
            f"/repos/{self.repository_full_name}/git/blobs/{object_id}",
            label="Git blob",
            maximum=_MAX_BLOB_JSON_BYTES,
        )
        if not isinstance(blob, Mapping) or blob.get("encoding") != "base64":
            _fail("GitHub did not return the blob in base64 encoding.")
        encoded = blob.get("content")
        if not isinstance(encoded, str) or not encoded.strip():
            _fail("GitHub returned an empty or malformed Git blob.")
        try:
            raw = base64.b64decode("".join(encoded.split()), validate=True)
        except (ValueError, TypeError):
            _fail("GitHub returned invalid base64 blob content.")
        if len(raw) > _MAX_BLOB_BYTES:
            raise GitHubSourceEvidenceUnavailable("A changed Git blob exceeds the per-blob byte limit.")
        git_blob_sha = hashlib.sha1(
            b"blob " + str(len(raw)).encode("ascii") + b"\x00" + raw
        ).hexdigest()
        if git_blob_sha != object_id:
            _fail("Retrieved blob bytes do not hash to the immutable Git blob object ID.")
        cache[object_id] = raw
        return raw

    def _tree_object(
        self,
        client: httpx.Client,
        entry: Mapping[str, Any],
        *,
        cache: dict[str, bytes],
    ) -> tuple[GitTreeObject, bytes | None]:
        mode = entry["mode"]
        object_type = entry["type"]
        object_id = entry["sha"]
        if object_type == "commit":
            return (
                GitTreeObject(
                    mode="160000",
                    object_type="commit",
                    object_id=object_id,
                    classification="submodule",
                    size_bytes=None,
                    blob_sha256=None,
                ),
                None,
            )

        raw = self._blob_bytes(client, object_id, cache=cache)
        if len(raw) != entry["size"]:
            _fail("Retrieved Git blob length does not match its immutable tree-entry size.")
        blob_digest = hashlib.sha256(raw).hexdigest()
        lfs = _LFS_POINTER_RE.fullmatch(raw) if mode != "120000" else None
        if lfs is not None:
            lfs_oid = lfs.group(1).decode("ascii")
            lfs_size = int(lfs.group(2))
            if lfs_size < 0 or lfs_size > self.max_total_blob_bytes:
                raise GitHubSourceEvidenceUnavailable("Git LFS pointer size exceeds the configured limit.")
            classification = "lfs"
        elif mode == "120000":
            classification = "symlink"
            lfs_oid = None
            lfs_size = None
        else:
            try:
                raw.decode("utf-8", "strict")
                classification = "binary" if b"\x00" in raw else "text"
            except UnicodeDecodeError:
                classification = "binary"
            lfs_oid = None
            lfs_size = None
        return (
            GitTreeObject(
                mode=mode,
                object_type="blob",
                object_id=object_id,
                classification=classification,
                size_bytes=len(raw),
                blob_sha256=blob_digest,
                lfs_oid_sha256=lfs_oid,
                lfs_size_bytes=lfs_size,
            ),
            raw,
        )

    @staticmethod
    def _patch_bytes(
        *,
        path: str,
        previous_path: str | None,
        base: bytes | None,
        head: bytes | None,
    ) -> bytes | None:
        text_objects = [value for value in (base, head) if value is not None]
        if not text_objects:
            return None
        try:
            old_text = base.decode("utf-8", "strict") if base is not None else ""
            new_text = head.decode("utf-8", "strict") if head is not None else ""
        except UnicodeDecodeError:
            return None
        old_lines = old_text.splitlines(keepends=True)
        new_lines = new_text.splitlines(keepends=True)
        old_name = previous_path or path if base is not None else "/dev/null"
        new_name = path if head is not None else "/dev/null"
        return "".join(
            difflib.unified_diff(
                old_lines,
                new_lines,
                fromfile=old_name,
                tofile=new_name,
                lineterm="\n",
            )
        ).encode("utf-8", "strict")

    @staticmethod
    def _patch_digest(
        *,
        path: str,
        previous_path: str | None,
        base: bytes | None,
        head: bytes | None,
    ) -> str | None:
        patch = GitHubReviewSourceVerifier._patch_bytes(
            path=path,
            previous_path=previous_path,
            base=base,
            head=head,
        )
        return hashlib.sha256(patch).hexdigest() if patch is not None else None


    def _manifest(
        self,
        client: httpx.Client,
        base_entries: Mapping[str, Mapping[str, Any]],
        head_entries: Mapping[str, Mapping[str, Any]],
        *,
        base_sha: str,
        head_sha: str,
    ) -> DiffManifest:
        manifest, _patches = self._manifest_and_review_patches(
            client,
            base_entries,
            head_entries,
            base_sha=base_sha,
            head_sha=head_sha,
        )
        return manifest

    def _manifest_and_review_patches(
        self,
        client: httpx.Client,
        base_entries: Mapping[str, Mapping[str, Any]],
        head_entries: Mapping[str, Mapping[str, Any]],
        *,
        base_sha: str,
        head_sha: str,
    ) -> tuple[DiffManifest, tuple[VerifiedSourcePatch, ...]]:
        paths = sorted(set(base_entries) | set(head_entries), key=lambda value: value.encode("utf-8"))
        added: list[str] = []
        deleted: list[str] = []
        modified: list[str] = []
        for path in paths:
            before = base_entries.get(path)
            after = head_entries.get(path)
            if before is None:
                added.append(path)
            elif after is None:
                deleted.append(path)
            elif any(before.get(key) != after.get(key) for key in ("mode", "type", "sha", "size")):
                modified.append(path)

        # Infer only exact-object renames. Similarity-based rename heuristics are
        # intentionally avoided because they are not a stable Git-tree identity.
        deleted_by_object: dict[tuple[str, str, str], list[str]] = {}
        added_by_object: dict[tuple[str, str, str], list[str]] = {}
        for path in deleted:
            item = base_entries[path]
            deleted_by_object.setdefault((item["mode"], item["type"], item["sha"]), []).append(path)
        for path in added:
            item = head_entries[path]
            added_by_object.setdefault((item["mode"], item["type"], item["sha"]), []).append(path)

        rename_pairs: list[tuple[str, str]] = []
        for object_key, old_paths in deleted_by_object.items():
            new_paths = added_by_object.get(object_key, [])
            if len(old_paths) == 1 and len(new_paths) == 1:
                rename_pairs.append((old_paths[0], new_paths[0]))
        renamed_old = {old for old, _new in rename_pairs}
        renamed_new = {new for _old, new in rename_pairs}

        blob_cache: dict[str, bytes] = {}
        objects_cache: dict[tuple[str, str, str], tuple[GitTreeObject, bytes | None]] = {}

        def object_for(entry: Mapping[str, Any] | None) -> tuple[GitTreeObject, bytes | None] | None:
            if entry is None:
                return None
            key = (entry["sha"], entry["mode"], entry["type"])
            if key not in objects_cache:
                objects_cache[key] = self._tree_object(client, entry, cache=blob_cache)
            return objects_cache[key]

        files: list[DiffFile] = []
        review_patches: list[VerifiedSourcePatch] = []
        transitions: list[tuple[str, str, str | None]] = [
            ("renamed", new, old) for old, new in rename_pairs
        ]
        transitions.extend(("added", path, None) for path in added if path not in renamed_new)
        transitions.extend(("deleted", path, None) for path in deleted if path not in renamed_old)
        transitions.extend(("modified", path, None) for path in modified)

        for change_type, path, previous_path in transitions:
            before_entry = base_entries.get(previous_path or path)
            after_entry = head_entries.get(path)
            before_pair = object_for(before_entry)
            after_pair = object_for(after_entry)
            before_obj = before_pair[0] if before_pair is not None else None
            after_obj = after_pair[0] if after_pair is not None else None
            before_bytes = before_pair[1] if before_pair is not None else None
            after_bytes = after_pair[1] if after_pair is not None else None
            patch_bytes = None
            if any(
                item is not None and item.classification == "text"
                for item in (before_obj, after_obj)
            ):
                patch_bytes = self._patch_bytes(
                    path=path,
                    previous_path=previous_path,
                    base=before_bytes if before_obj is not None and before_obj.classification == "text" else None,
                    head=after_bytes if after_obj is not None and after_obj.classification == "text" else None,
                )
            patch_sha = hashlib.sha256(patch_bytes).hexdigest() if patch_bytes is not None else None
            diff_file = DiffFile(
                path=path,
                change_type=change_type,  # type: ignore[arg-type]
                base=before_obj,
                head=after_obj,
                previous_path=previous_path,
                patch_sha256=patch_sha,
            )
            files.append(diff_file)
            review_patches.append(
                VerifiedSourcePatch(
                    diff_file=diff_file,
                    patch_text=patch_bytes.decode("utf-8", "strict") if patch_bytes is not None else None,
                )
            )

        if not files:
            raise GitHubSourceEvidenceUnavailable("The pull request has no changed-file transitions.")
        manifest = build_diff_manifest(
            files,
            base_sha=base_sha,
            head_sha=head_sha,
            max_files=self.max_changed_files,
            max_total_blob_bytes=self.max_total_blob_bytes,
        )
        ordered_patches = tuple(
            sorted(review_patches, key=lambda item: item.diff_file.path.encode("utf-8"))
        )
        return manifest, ordered_patches

    def verify(
        self,
        envelope: CouncilReviewEnvelope,
        *,
        verified_at: str | None = None,
        authorization_token: str | None = None,
    ) -> VerifiedGitHubSourceEvidence:
        if not isinstance(envelope, CouncilReviewEnvelope):
            raise TypeError("envelope must be a validated CouncilReviewEnvelope.")
        if (
            envelope.repository_full_name.casefold() != self.repository_full_name.casefold()
            or envelope.repository_node_id != self.repository_node_id
            or envelope.head_repository_full_name.casefold() != self.repository_full_name.casefold()
            or envelope.head_repository_node_id != self.repository_node_id
        ):
            _fail("Review envelope repository identity does not match this verifier.")
        if (
            envelope.diff_manifest_base_sha != envelope.base_sha
            or envelope.diff_manifest_head_sha != envelope.head_sha
        ):
            _fail("Review envelope manifest source SHAs do not match its PR source.")
        if authorization_token is not None and (
            not isinstance(authorization_token, str)
            or not authorization_token
            or len(authorization_token) > 8192
            or not authorization_token.isascii()
            or any(char.isspace() for char in authorization_token)
        ):
            raise ValueError("authorization_token must be a bounded opaque GitHub read token.")
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": _API_VERSION,
            "User-Agent": "ai-business-ecosystem-review-source-verifier",
        }
        if authorization_token is not None:
            headers["Authorization"] = f"Bearer {authorization_token}"

        try:
            with httpx.Client(
                timeout=self.timeout_seconds,
                follow_redirects=False,
                trust_env=False,
                transport=self._transport,
                headers=headers,
            ) as client:
                self._get_pr(client, envelope)
                compare = self._get_json(
                    client,
                    f"/repos/{self.repository_full_name}/compare/{envelope.base_sha}...{envelope.head_sha}",
                    label="GitHub base/head comparison",
                )
                if not isinstance(compare, Mapping):
                    _fail("GitHub comparison response must be an object.")
                if compare.get("base_commit", {}).get("sha") != envelope.base_sha:
                    _fail("GitHub comparison did not use the exact base SHA.")
                if compare.get("head_commit", {}).get("sha") != envelope.head_sha:
                    _fail("GitHub comparison did not use the exact head SHA.")
                merge_base = compare.get("merge_base_commit")
                if not isinstance(merge_base, Mapping):
                    _fail("GitHub comparison did not return an immutable merge-base commit.")
                merge_base_sha = _git_sha(merge_base.get("sha"), "merge-base SHA")
                if merge_base_sha != envelope.merge_base_sha:
                    _fail("Pull-request merge base changed after the review envelope was created.")

                base_tree_sha = self._commit_tree_sha(
                    client, envelope.base_sha, label="base"
                )
                head_tree_sha = self._commit_tree_sha(
                    client, envelope.head_sha, label="head"
                )
                base_entries = self._tree_entries(
                    client, base_tree_sha, label="base"
                )
                head_entries = self._tree_entries(
                    client, head_tree_sha, label="head"
                )
                manifest, review_patches = self._manifest_and_review_patches(
                    client,
                    base_entries,
                    head_entries,
                    base_sha=envelope.base_sha,
                    head_sha=envelope.head_sha,
                )
        except GitHubSourceEvidenceError:
            raise
        except GitHubSourceEvidenceUnavailable:
            raise
        except (KeyError, TypeError, ValueError, OverflowError, RecursionError):
            raise GitHubSourceEvidenceError(
                "GitHub source evidence was malformed or internally inconsistent."
            ) from None

        if (
            manifest.sha256 != envelope.diff_manifest_sha256
            or manifest.file_count != envelope.diff_file_count
            or manifest.total_blob_bytes != envelope.diff_total_blob_bytes
        ):
            _fail("Retrieved immutable Git trees do not reproduce the envelope's canonical diff manifest.")

        timestamp = verified_at or datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")
        try:
            parsed_timestamp = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        except (TypeError, ValueError):
            _fail("verified_at must be an RFC 3339 timestamp.")
        if parsed_timestamp.tzinfo is None or parsed_timestamp.utcoffset() is None:
            _fail("verified_at must include a UTC offset.")
        timestamp = parsed_timestamp.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")
        evidence_document = {
            "schema_version": 1,
            "repository_full_name": self.repository_full_name,
            "repository_id": self.repository_id,
            "pull_request_number": envelope.pull_request_number,
            "base_ref": envelope.base_ref,
            "base_sha": envelope.base_sha,
            "base_tree_sha": base_tree_sha,
            "head_ref": envelope.head_ref,
            "head_sha": envelope.head_sha,
            "head_tree_sha": head_tree_sha,
            "merge_base_sha": merge_base_sha,
            "diff_manifest_sha256": manifest.sha256,
            "diff_file_count": manifest.file_count,
            "diff_total_blob_bytes": manifest.total_blob_bytes,
            "verified_at": timestamp,
        }
        evidence_sha256 = hashlib.sha256(canonical_json_bytes(evidence_document)).hexdigest()
        return VerifiedGitHubSourceEvidence(
            repository_full_name=self.repository_full_name,
            repository_id=self.repository_id,
            pull_request_number=envelope.pull_request_number,
            base_ref=envelope.base_ref,
            base_sha=envelope.base_sha,
            base_tree_sha=base_tree_sha,
            head_ref=envelope.head_ref,
            head_sha=envelope.head_sha,
            head_tree_sha=head_tree_sha,
            merge_base_sha=merge_base_sha,
            diff_manifest=manifest,
            verified_at=timestamp,
            evidence_sha256=evidence_sha256,
            review_patches=review_patches,
        )

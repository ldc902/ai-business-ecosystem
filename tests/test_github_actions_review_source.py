from __future__ import annotations

import base64
import difflib
import hashlib
from collections.abc import Mapping
from copy import deepcopy

import httpx
import pytest

from ai_company.council_review_envelope import (
    CouncilReviewEnvelope,
    DiffFile,
    GitTreeObject,
    build_diff_manifest,
)
from ai_company.github_actions_review_source import (
    GitHubReviewSourceVerifier,
    GitHubSourceEvidenceError,
    GitHubSourceEvidenceUnavailable,
)

REPOSITORY = "ldc902/ai-business-ecosystem"
REPOSITORY_ID = "1474456259"
REPOSITORY_NODE_ID = "R_kgDOV-Jqww"
PR_NUMBER = 208
BASE_SHA = "a" * 40
HEAD_SHA = "b" * 40
MERGE_BASE_SHA = "c" * 40
BASE_TREE_SHA = "d" * 40
HEAD_TREE_SHA = "e" * 40
AUTHOR_NODE_ID = "U_kgDOEajECg"
AUTHOR_LOGIN = "ldc902"
BASE_REF = "main"
HEAD_REF = "feat/stage-98-council-bootstrap-2026-12-06"

OLD_TEXT = b"old\n"
NEW_TEXT = b"new\n"
DELETED_BINARY = b"\x00old"
RENAMED_TEXT = b"same\n"
ADDED_TEXT = b"added\n"


def git_blob_sha(raw: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\x00" + raw).hexdigest()


BLOBS = {
    git_blob_sha(OLD_TEXT): OLD_TEXT,
    git_blob_sha(NEW_TEXT): NEW_TEXT,
    git_blob_sha(DELETED_BINARY): DELETED_BINARY,
    git_blob_sha(RENAMED_TEXT): RENAMED_TEXT,
    git_blob_sha(ADDED_TEXT): ADDED_TEXT,
}


def sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def tree_object(raw: bytes, *, mode: str = "100644") -> GitTreeObject:
    if mode == "120000":
        classification = "symlink"
    elif b"\x00" in raw:
        classification = "binary"
    else:
        classification = "text"
    return GitTreeObject(
        mode=mode,
        object_type="blob",
        object_id=git_blob_sha(raw),
        classification=classification,
        size_bytes=len(raw),
        blob_sha256=sha256(raw),
    )


def patch_digest(path: str, old: bytes | None, new: bytes | None) -> str:
    old_text = old.decode("utf-8") if old is not None else ""
    new_text = new.decode("utf-8") if new is not None else ""
    patch = "".join(
        difflib.unified_diff(
            old_text.splitlines(keepends=True),
            new_text.splitlines(keepends=True),
            fromfile=path if old is not None else "/dev/null",
            tofile=path if new is not None else "/dev/null",
            lineterm="\n",
        )
    ).encode("utf-8")
    return sha256(patch)


def expected_manifest():
    old = tree_object(OLD_TEXT)
    new = tree_object(NEW_TEXT)
    deleted = tree_object(DELETED_BINARY)
    renamed = tree_object(RENAMED_TEXT)
    added = tree_object(ADDED_TEXT)
    return build_diff_manifest(
        [
            DiffFile(
                path="src/a.txt",
                change_type="modified",
                base=old,
                head=new,
                patch_sha256=patch_digest("src/a.txt", OLD_TEXT, NEW_TEXT),
            ),
            DiffFile(
                path="src/gone.bin",
                change_type="deleted",
                base=deleted,
                head=None,
            ),
            DiffFile(
                path="src/moved.txt",
                change_type="renamed",
                base=renamed,
                head=renamed,
                previous_path="src/rename.txt",
                patch_sha256=patch_digest("src/moved.txt", RENAMED_TEXT, RENAMED_TEXT),
            ),
            DiffFile(
                path="src/new.txt",
                change_type="added",
                base=None,
                head=added,
                patch_sha256=patch_digest("src/new.txt", None, ADDED_TEXT),
            ),
        ],
        base_sha=BASE_SHA,
        head_sha=HEAD_SHA,
    )


def envelope(**changes) -> CouncilReviewEnvelope:
    manifest = expected_manifest()
    data = {
        "round_id": "5f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82",
        "repository_node_id": REPOSITORY_NODE_ID,
        "repository_full_name": REPOSITORY,
        "repository_url": f"https://github.com/{REPOSITORY}",
        "pull_request_number": PR_NUMBER,
        "pull_request_url": f"https://github.com/{REPOSITORY}/pull/{PR_NUMBER}",
        "pull_request_state": "open",
        "pull_request_is_draft": True,
        "pull_request_author_node_id": AUTHOR_NODE_ID,
        "pull_request_author_login": AUTHOR_LOGIN,
        "base_ref": BASE_REF,
        "base_sha": BASE_SHA,
        "head_ref": HEAD_REF,
        "head_sha": HEAD_SHA,
        "merge_base_sha": MERGE_BASE_SHA,
        "head_repository_node_id": REPOSITORY_NODE_ID,
        "head_repository_full_name": REPOSITORY,
        "head_repository_url": f"https://github.com/{REPOSITORY}",
        "diff_manifest_sha256": manifest.sha256,
        "diff_manifest_base_sha": BASE_SHA,
        "diff_manifest_head_sha": HEAD_SHA,
        "diff_manifest_schema_version": 1,
        "diff_file_count": manifest.file_count,
        "diff_total_blob_bytes": manifest.total_blob_bytes,
        "check_inventory_sha256": "f" * 64,
        "required_ci_run_ids": (123456,),
        "required_codeql_run_ids": (123457,),
        "created_at": "2026-12-06T00:00:00Z",
        "expires_at": "2099-01-01T00:00:00Z",
        "verified_at": "2026-12-06T00:00:01Z",
    }
    data.update(changes)
    return CouncilReviewEnvelope(**data)


def tree_entry(path: str, raw: bytes, *, mode: str = "100644") -> dict:
    return {
        "path": path,
        "mode": mode,
        "type": "blob",
        "sha": git_blob_sha(raw),
        "size": len(raw),
    }


def fixture_data():
    repo = {
        "id": int(REPOSITORY_ID),
        "node_id": REPOSITORY_NODE_ID,
        "full_name": REPOSITORY,
    }
    pr = {
        "number": PR_NUMBER,
        "state": "open",
        "draft": True,
        "html_url": f"https://github.com/{REPOSITORY}/pull/{PR_NUMBER}",
        "user": {"node_id": AUTHOR_NODE_ID, "login": AUTHOR_LOGIN},
        "base": {"ref": BASE_REF, "sha": BASE_SHA, "repo": deepcopy(repo)},
        "head": {"ref": HEAD_REF, "sha": HEAD_SHA, "repo": deepcopy(repo)},
    }
    base_tree = {
        "sha": BASE_TREE_SHA,
        "truncated": False,
        "tree": [
            {"path": "src", "mode": "040000", "type": "tree", "sha": "1" * 40},
            tree_entry("src/a.txt", OLD_TEXT),
            tree_entry("src/gone.bin", DELETED_BINARY),
            tree_entry("src/rename.txt", RENAMED_TEXT),
        ],
    }
    head_tree = {
        "sha": HEAD_TREE_SHA,
        "truncated": False,
        "tree": [
            {"path": "src", "mode": "040000", "type": "tree", "sha": "2" * 40},
            tree_entry("src/a.txt", NEW_TEXT),
            tree_entry("src/moved.txt", RENAMED_TEXT),
            tree_entry("src/new.txt", ADDED_TEXT),
        ],
    }
    commits = {
        BASE_SHA: {"sha": BASE_SHA, "tree": {"sha": BASE_TREE_SHA}},
        HEAD_SHA: {"sha": HEAD_SHA, "tree": {"sha": HEAD_TREE_SHA}},
    }
    compare = {
        "base_commit": {"sha": BASE_SHA},
        "head_commit": {"sha": HEAD_SHA},
        "merge_base_commit": {"sha": MERGE_BASE_SHA},
    }
    return {"repo": repo, "pr": pr, "trees": {BASE_TREE_SHA: base_tree, HEAD_TREE_SHA: head_tree}, "commits": commits, "compare": compare}


def verifier(data: Mapping, *, mutate=None, error_status: int | None = None):
    state = deepcopy(data)

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if mutate is not None:
            mutate(request, state)
        if error_status is not None and path.endswith("/git/blobs/" + git_blob_sha(OLD_TEXT)):
            return httpx.Response(error_status)
        if path.endswith(f"/pulls/{PR_NUMBER}"):
            return httpx.Response(200, json=state["pr"])
        if "/compare/" in path:
            return httpx.Response(200, json=state["compare"])
        if "/git/commits/" in path:
            commit_sha = path.rsplit("/", 1)[-1]
            value = state["commits"].get(commit_sha)
            return httpx.Response(200, json=value) if value else httpx.Response(404)
        if "/git/trees/" in path:
            tree_sha = path.rsplit("/", 1)[-1]
            value = state["trees"].get(tree_sha)
            return httpx.Response(200, json=value) if value else httpx.Response(404)
        if "/git/blobs/" in path:
            blob_sha = path.rsplit("/", 1)[-1]
            raw = BLOBS.get(blob_sha)
            if raw is None:
                return httpx.Response(404)
            encoded = base64.b64encode(raw).decode("ascii")
            return httpx.Response(200, json={"encoding": "base64", "content": encoded})
        return httpx.Response(404)

    return GitHubReviewSourceVerifier(
        repository_full_name=REPOSITORY,
        repository_id=REPOSITORY_ID,
        repository_node_id=REPOSITORY_NODE_ID,
        transport=httpx.MockTransport(handler),
    )


def test_verifies_exact_pr_merge_base_trees_and_canonical_diff_manifest():
    evidence = verifier(fixture_data()).verify(
        envelope(), verified_at="2026-12-06T01:00:00Z"
    )
    expected = expected_manifest()
    assert evidence.pull_request_number == PR_NUMBER
    assert evidence.base_sha == BASE_SHA
    assert evidence.head_sha == HEAD_SHA
    assert evidence.merge_base_sha == MERGE_BASE_SHA
    assert evidence.diff_manifest.sha256 == expected.sha256
    assert evidence.diff_manifest.canonical_bytes == expected.canonical_bytes
    assert evidence.diff_manifest.file_count == 4
    assert evidence.diff_manifest.total_blob_bytes == 23
    assert len(evidence.evidence_sha256) == 64
    patches = {item.diff_file.path: item for item in evidence.review_patches}
    assert set(patches) == {"src/a.txt", "src/gone.bin", "src/moved.txt", "src/new.txt"}
    assert patches["src/a.txt"].patch_text == (
        "--- src/a.txt\n+++ src/a.txt\n@@ -1 +1 @@\n-old\n+new\n"
    )
    assert patches["src/new.txt"].patch_text == (
        "--- /dev/null\n+++ src/new.txt\n@@ -0,0 +1 @@\n+added\n"
    )
    assert patches["src/moved.txt"].patch_text == ""
    assert patches["src/gone.bin"].patch_text is None
    assert patches["src/gone.bin"].diff_file.base.classification == "binary"
    for item in evidence.review_patches:
        if item.patch_text is not None:
            assert hashlib.sha256(item.patch_text.encode("utf-8")).hexdigest() == item.diff_file.patch_sha256


@pytest.mark.parametrize(
    "mutation",
    [
        lambda d: d["pr"].update(state="closed"),
        lambda d: d["pr"].update(draft=False),
        lambda d: d["pr"]["head"].update(sha="9" * 40),
        lambda d: d["pr"]["base"].update(ref="release"),
        lambda d: d["pr"]["user"].update(node_id="U_attacker"),
        lambda d: d["pr"]["head"].update(
            repo={"id": 1, "node_id": "R_attacker", "full_name": "attacker/fork"}
        ),
        lambda d: d["compare"]["merge_base_commit"].update(sha="8" * 40),
    ],
)
def test_stale_or_untrusted_pr_identity_fails_closed(mutation):
    data = fixture_data()
    mutation(data)
    with pytest.raises(GitHubSourceEvidenceError):
        verifier(data).verify(envelope())


def test_truncated_tree_is_unavailable_not_partially_accepted():
    data = fixture_data()
    data["trees"][HEAD_TREE_SHA]["truncated"] = True
    with pytest.raises(GitHubSourceEvidenceUnavailable):
        verifier(data).verify(envelope())


def test_blob_bytes_must_hash_to_the_returned_immutable_git_object_id():
    data = fixture_data()
    original = verifier(data)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith(f"/pulls/{PR_NUMBER}"):
            return httpx.Response(200, json=data["pr"])
        if "/compare/" in request.url.path:
            return httpx.Response(200, json=data["compare"])
        if "/git/commits/" in request.url.path:
            return httpx.Response(200, json=data["commits"][request.url.path.rsplit("/", 1)[-1]])
        if "/git/trees/" in request.url.path:
            return httpx.Response(200, json=data["trees"][request.url.path.rsplit("/", 1)[-1]])
        if "/git/blobs/" in request.url.path:
            blob_sha = request.url.path.rsplit("/", 1)[-1]
            raw = BLOBS.get(blob_sha)
            if raw is None:
                return httpx.Response(404)
            if blob_sha == git_blob_sha(OLD_TEXT):
                raw = b"tampered\n"
            return httpx.Response(200, json={"encoding": "base64", "content": base64.b64encode(raw).decode("ascii")})
        return httpx.Response(404)

    bad_verifier = GitHubReviewSourceVerifier(
        repository_full_name=REPOSITORY,
        repository_id=REPOSITORY_ID,
        repository_node_id=REPOSITORY_NODE_ID,
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(GitHubSourceEvidenceError):
        bad_verifier.verify(envelope())


@pytest.mark.parametrize("status_code", [403, 404, 429, 500, 502, 503, 504])
def test_unavailable_blob_or_github_api_fails_closed(status_code):
    with pytest.raises(GitHubSourceEvidenceUnavailable):
        verifier(fixture_data(), error_status=status_code).verify(envelope())


def test_incomplete_or_excessive_response_metadata_is_rejected():
    data = fixture_data()
    data["trees"][HEAD_TREE_SHA]["tree"].append(
        tree_entry("SRC/a.txt", b"case collision")
    )
    with pytest.raises(GitHubSourceEvidenceError):
        verifier(data).verify(envelope())


def test_envelope_manifest_digest_and_size_are_checked():
    expected = expected_manifest()
    bad = envelope(diff_manifest_sha256="0" * 64)
    with pytest.raises(GitHubSourceEvidenceError):
        verifier(fixture_data()).verify(bad)
    bad_size = envelope(diff_total_blob_bytes=expected.total_blob_bytes + 1)
    with pytest.raises(GitHubSourceEvidenceError):
        verifier(fixture_data()).verify(bad_size)


def test_ambiguous_repository_identity_is_rejected_before_github_calls():
    check = GitHubReviewSourceVerifier(
        repository_full_name=REPOSITORY,
        repository_id=REPOSITORY_ID,
        repository_node_id="R_wrong",
        transport=httpx.MockTransport(lambda _request: httpx.Response(404)),
    )
    with pytest.raises(GitHubSourceEvidenceError):
        check.verify(envelope())


def test_http_failure_does_not_produce_partial_source_evidence():
    data = fixture_data()
    state = deepcopy(data)

    def fail_tree(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith(f"/pulls/{PR_NUMBER}"):
            return httpx.Response(200, json=state["pr"])
        if "/compare/" in request.url.path:
            return httpx.Response(200, json=state["compare"])
        if "/git/commits/" in request.url.path:
            return httpx.Response(200, json=state["commits"][request.url.path.rsplit("/", 1)[-1]])
        if "/git/trees/" in request.url.path:
            return httpx.Response(503)
        return httpx.Response(404)

    check = GitHubReviewSourceVerifier(
        repository_full_name=REPOSITORY,
        repository_id=REPOSITORY_ID,
        repository_node_id=REPOSITORY_NODE_ID,
        transport=httpx.MockTransport(fail_tree),
    )
    with pytest.raises(GitHubSourceEvidenceUnavailable):
        check.verify(envelope())

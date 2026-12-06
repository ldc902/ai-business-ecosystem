from __future__ import annotations

import hashlib
import unicodedata

import pytest

from ai_company.council_review_envelope import (
    CouncilReviewEnvelope,
    CouncilReviewEnvelopeError,
    DiffFile,
    GitTreeObject,
    build_diff_manifest,
    canonical_json_bytes,
    envelope_from_dict,
    normalize_repository_path,
    parse_canonical_json,
)


BASE_SHA = "a" * 40
HEAD_SHA = "b" * 40


def digest(char: str) -> str:
    return hashlib.sha256(char.encode("ascii")).hexdigest()


def blob(
    object_id: str,
    *,
    size: int = 10,
    classification: str = "text",
    mode: str = "100644",
    lfs_oid: str | None = None,
    lfs_size: int | None = None,
) -> GitTreeObject:
    return GitTreeObject(
        mode=mode,
        object_type="blob",
        object_id=object_id,
        classification=classification,
        size_bytes=size,
        blob_sha256=digest("a"),
        lfs_oid_sha256=lfs_oid,
        lfs_size_bytes=lfs_size,
    )


def make_envelope(**changes) -> CouncilReviewEnvelope:
    fields = {
        "round_id": "5f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82",
        "repository_node_id": "R_kgDOV-Jqww",
        "repository_full_name": "ldc902/ai-business-ecosystem",
        "repository_url": "https://github.com/ldc902/ai-business-ecosystem",
        "pull_request_number": 208,
        "pull_request_url": "https://github.com/ldc902/ai-business-ecosystem/pull/208",
        "pull_request_state": "open",
        "pull_request_is_draft": True,
        "pull_request_author_node_id": "U_kgDOEajECg",
        "pull_request_author_login": "ldc902",
        "base_ref": "main",
        "base_sha": BASE_SHA,
        "head_ref": "feat/council",
        "head_sha": HEAD_SHA,
        "merge_base_sha": BASE_SHA,
        "head_repository_node_id": "R_kgDOV-Jqww",
        "head_repository_full_name": "ldc902/ai-business-ecosystem",
        "head_repository_url": "https://github.com/ldc902/ai-business-ecosystem",
        "diff_manifest_sha256": digest("d"),
        "diff_manifest_base_sha": BASE_SHA,
        "diff_manifest_head_sha": HEAD_SHA,
        "diff_manifest_schema_version": 1,
        "diff_file_count": 2,
        "diff_total_blob_bytes": 20,
        "check_inventory_sha256": digest("e"),
        "required_ci_run_ids": (100, 101),
        "required_codeql_run_ids": (200,),
        "created_at": "2026-12-06T00:00:00Z",
        "expires_at": "2026-12-06T01:00:00Z",
        "verified_at": "2026-12-06T00:00:01+00:00",
    }
    fields.update(changes)
    return CouncilReviewEnvelope(**fields)


def make_manifest(files, **kwargs):
    return build_diff_manifest(files, base_sha=BASE_SHA, head_sha=HEAD_SHA, **kwargs)


def test_canonical_json_is_sorted_compact_utf8_and_has_no_newline():
    encoded = canonical_json_bytes({"z": "café", "a": [1, True, None]})
    assert encoded == '{"a":[1,true,null],"z":"café"}'.encode("utf-8")
    assert not encoded.endswith(b"\n")
    assert parse_canonical_json(encoded) == {"a": [1, True, None], "z": "café"}


@pytest.mark.parametrize(
    "value",
    [
        {"value": float("nan")},
        {"value": float("inf")},
        {1: "non-string key"},
        {"value": object()},
        {"value": (1, 2)},
    ],
)
def test_canonical_json_rejects_values_outside_strict_json(value):
    with pytest.raises(CouncilReviewEnvelopeError):
        canonical_json_bytes(value)


@pytest.mark.parametrize(
    "payload",
    [
        b'{"a":1,"a":2}',
        b'{"b":1, "a":2}',
        b'{"a": 1}',
        b'{"a":NaN}',
        b"\xff",
        b"",
        b'{"a":1}\n',
    ],
)
def test_parser_rejects_duplicate_invalid_or_noncanonical_json(payload):
    with pytest.raises(CouncilReviewEnvelopeError):
        parse_canonical_json(payload)


def test_repository_path_normalizes_unicode_and_rejects_unsafe_paths():
    decomposed = "caf\u0065\u0301/menu.py"
    assert normalize_repository_path(decomposed) == unicodedata.normalize("NFC", decomposed)
    for path in (
        "",
        "/etc/passwd",
        "../secret",
        "src/../secret",
        "src//module.py",
        "src/./module.py",
        r"src\module.py",
        "src/module.py/",
        "src/trailing./x",
        "src/trailing /x",
        "src/NUL.txt",
        "src/drive:C/x.py",
        "src/name?.py",
        "src/format\u200bchar.py",
        "src/\x00evil.py",
    ):
        with pytest.raises(CouncilReviewEnvelopeError):
            normalize_repository_path(path)


def test_tree_object_validates_git_mode_object_type_and_digest():
    assert blob("1" * 40).object_id == "1" * 40
    with pytest.raises(CouncilReviewEnvelopeError):
        GitTreeObject(
            mode="160000",
            object_type="blob",
            object_id="2" * 40,
            classification="submodule",
            size_bytes=1,
            blob_sha256=digest("x"),
        )
    with pytest.raises(CouncilReviewEnvelopeError):
        blob("not-an-object-id")
    with pytest.raises(CouncilReviewEnvelopeError):
        blob("1" * 40, classification="text", mode="120000")
    with pytest.raises(CouncilReviewEnvelopeError):
        blob("1" * 40, classification="binary", lfs_oid=digest("l"), lfs_size=20)


def test_lfs_pointer_binds_both_pointer_blob_and_external_object():
    item = GitTreeObject(
        mode="100644",
        object_type="blob",
        object_id="3" * 40,
        classification="lfs",
        size_bytes=132,
        blob_sha256=digest("p"),
        lfs_oid_sha256=digest("l"),
        lfs_size_bytes=4096,
    )
    assert item.to_dict()["lfs_size_bytes"] == 4096


def test_submodule_binds_gitlink_commit_without_blob_metadata():
    item = GitTreeObject(
        mode="160000",
        object_type="commit",
        object_id="4" * 40,
        classification="submodule",
        size_bytes=None,
        blob_sha256=None,
    )
    assert item.to_dict()["object_type"] == "commit"

def test_lfs_total_byte_bound_includes_pointer_and_referenced_object_once():
    lfs = GitTreeObject(
        mode="100644",
        object_type="blob",
        object_id="9" * 40,
        classification="lfs",
        size_bytes=132,
        blob_sha256=digest("p"),
        lfs_oid_sha256=digest("l"),
        lfs_size_bytes=4096,
    )
    item = DiffFile(path="asset.bin", change_type="added", base=None, head=lfs)
    result = make_manifest([item])
    assert result.total_blob_bytes == 132 + 4096


def test_manifest_rejects_repeated_source_path_references():
    with pytest.raises(CouncilReviewEnvelopeError):
        make_manifest(
            [
                DiffFile(path="old.py", change_type="deleted", base=blob("a" * 40), head=None, patch_sha256=digest("x")),
                DiffFile(path="new.py", change_type="renamed", previous_path="old.py", base=blob("b" * 40), head=blob("c" * 40), patch_sha256=digest("y")),
            ]
        )


def test_deleted_text_file_requires_patch_digest():
    with pytest.raises(CouncilReviewEnvelopeError):
        DiffFile(path="gone.py", change_type="deleted", base=blob("d" * 40), head=None)
    deleted = DiffFile(
        path="gone.py",
        change_type="deleted",
        base=blob("e" * 40),
        head=None,
        patch_sha256=digest("z"),
    )
    assert deleted.change_type == "deleted"


def test_diff_manifest_is_sorted_canonical_and_deduplicates_blob_bytes():
    same = blob("1" * 40, size=10)
    items = [
        DiffFile(path="z.py", change_type="modified", base=same, head=same, patch_sha256=digest("z")),
        DiffFile(
            path="a.py",
            change_type="added",
            base=None,
            head=blob("2" * 40, size=20),
            patch_sha256=digest("a"),
        ),
    ]
    result = make_manifest(items)
    document = parse_canonical_json(result.canonical_bytes)
    assert [entry["path"] for entry in document["files"]] == ["a.py", "z.py"]
    assert result.file_count == 2
    assert result.total_blob_bytes == 30
    assert result.base_sha == BASE_SHA
    assert result.head_sha == HEAD_SHA
    assert document["source"] == {"base_sha": BASE_SHA, "head_sha": HEAD_SHA}
    assert result.sha256 == hashlib.sha256(result.canonical_bytes).hexdigest()
    another_revision = build_diff_manifest(
        items, base_sha=BASE_SHA, head_sha="c" * 40
    )
    assert another_revision.sha256 != result.sha256


@pytest.mark.parametrize(
    "change_type,base,head,previous_path",
    [
        ("added", blob("1" * 40), blob("2" * 40), None),
        ("modified", None, blob("2" * 40), None),
        ("deleted", None, None, None),
        ("renamed", blob("1" * 40), blob("2" * 40), None),
        ("renamed", blob("1" * 40), blob("2" * 40), "same.py"),
        ("modified", blob("1" * 40), blob("2" * 40), "old.py"),
    ],
)
def test_diff_file_rejects_inconsistent_status_shape(change_type, base, head, previous_path):
    with pytest.raises(CouncilReviewEnvelopeError):
        DiffFile(
            path="same.py",
            change_type=change_type,
            base=base,
            head=head,
            previous_path=previous_path,
            patch_sha256=digest("p") if head and head.classification == "text" else None,
        )


def test_rename_records_both_source_and_destination_paths():
    rename = DiffFile(
        path="new.py",
        previous_path="old.py",
        change_type="renamed",
        base=blob("1" * 40),
        head=blob("2" * 40),
        patch_sha256=digest("p"),
    )
    result = make_manifest([rename])
    record = parse_canonical_json(result.canonical_bytes)["files"][0]
    assert record["previous_path"] == "old.py"
    assert record["path"] == "new.py"


def test_manifest_rejects_casefold_and_unicode_normalization_collisions():
    with pytest.raises(CouncilReviewEnvelopeError):
        make_manifest(
            [
                DiffFile(path="Readme.md", change_type="added", base=None, head=blob("1" * 40), patch_sha256=digest("a")),
                DiffFile(path="README.md", change_type="added", base=None, head=blob("2" * 40), patch_sha256=digest("b")),
            ]
        )
    nfc = unicodedata.normalize("NFC", "cafe\u0301.txt")
    nfd = unicodedata.normalize("NFD", nfc)
    with pytest.raises(CouncilReviewEnvelopeError):
        make_manifest(
            [
                DiffFile(path=nfc, change_type="added", base=None, head=blob("3" * 40), patch_sha256=digest("a")),
                DiffFile(path=nfd, change_type="added", base=None, head=blob("4" * 40), patch_sha256=digest("b")),
            ]
        )


def test_manifest_rejects_same_blob_id_with_conflicting_metadata():
    with pytest.raises(CouncilReviewEnvelopeError):
        make_manifest(
            [
                DiffFile(path="one.bin", change_type="added", base=None, head=blob("5" * 40, size=10, classification="binary")),
                DiffFile(path="two.bin", change_type="added", base=None, head=blob("5" * 40, size=11, classification="binary")),
            ]
        )


def test_manifest_file_and_byte_limits_fail_closed():
    item = DiffFile(path="large.bin", change_type="added", base=None, head=blob("6" * 40, size=100, classification="binary"))
    with pytest.raises(CouncilReviewEnvelopeError):
        make_manifest([item], max_files=0)
    with pytest.raises(CouncilReviewEnvelopeError):
        make_manifest([item], max_total_blob_bytes=99)
    with pytest.raises(CouncilReviewEnvelopeError):
        make_manifest([])


def test_text_files_require_a_patch_digest_but_binary_files_may_omit_one():
    with pytest.raises(CouncilReviewEnvelopeError):
        DiffFile(path="source.py", change_type="added", base=None, head=blob("7" * 40))
    binary = DiffFile(
        path="image.bin",
        change_type="added",
        base=None,
        head=blob("8" * 40, classification="binary"),
    )
    assert binary.patch_sha256 is None


def test_envelope_is_canonical_round_trippable_and_hash_bound():
    envelope = make_envelope(required_ci_run_ids=(101, 100))
    assert envelope.required_ci_run_ids == (100, 101)
    decoded = parse_canonical_json(envelope.canonical_bytes)
    recovered = envelope_from_dict(decoded)
    assert recovered == envelope
    assert recovered.sha256 == envelope.sha256


@pytest.mark.parametrize(
    "field,value",
    [
        ("repository_url", "https://evil.example/ldc902/ai-business-ecosystem"),
        ("pull_request_url", "https://github.com/other/repo/pull/208"),
        ("pull_request_author_login", ""),
        ("head_repository_full_name", "attacker/fork"),
        ("head_repository_url", "https://github.com/attacker/fork"),
        ("pull_request_state", "closed"),
        ("base_sha", "A" * 40),
        ("head_sha", "not-a-sha"),
        ("merge_base_sha", "a" * 39),
        ("diff_manifest_sha256", "x" * 64),
        ("diff_file_count", 0),
        ("diff_total_blob_bytes", -1),
        ("check_inventory_sha256", "f" * 63),
        ("required_ci_run_ids", (1, 1)),
        ("required_codeql_run_ids", ()),
        ("created_at", "2026-12-06T00:00:00"),
        ("expires_at", "2026-12-05T23:59:59Z"),
        ("verified_at", "2026-12-06 00:00:01Z"),
        ("created_at", "2026-12-06t00:00:00Z"),
        ("expires_at", "2026-12-06T00:00:00.1234567Z"),
    ],
)
def test_envelope_rejects_invalid_source_identity_and_evidence(field, value):
    with pytest.raises(CouncilReviewEnvelopeError):
        make_envelope(**{field: value})


def test_envelope_rejects_boolean_run_ids_and_boolean_integer_fields():
    with pytest.raises(CouncilReviewEnvelopeError):
        make_envelope(required_ci_run_ids=(True,))
    with pytest.raises(CouncilReviewEnvelopeError):
        make_envelope(pull_request_number=True)


def test_envelope_normalizes_timestamps_to_utc_and_z_suffix():
    envelope = make_envelope(
        created_at="2026-12-06T07:00:00+07:00",
        expires_at="2026-12-06T08:00:00+07:00",
        verified_at="2026-12-06T07:00:01+07:00",
    )
    assert envelope.created_at == "2026-12-06T00:00:00.000000Z"
    assert envelope.expires_at == "2026-12-06T01:00:00.000000Z"


def test_envelope_wire_parser_rejects_unknown_and_missing_fields():
    document = make_envelope().to_dict()
    document["unexpected"] = True
    with pytest.raises(CouncilReviewEnvelopeError):
        envelope_from_dict(document)
    document = make_envelope().to_dict()
    del document["checks"]["required_ci_run_ids"]
    with pytest.raises(CouncilReviewEnvelopeError):
        envelope_from_dict(document)

def test_envelope_wire_parser_rejects_boolean_schema_version():
    document = make_envelope().to_dict()
    document["schema_version"] = True
    with pytest.raises(CouncilReviewEnvelopeError):
        envelope_from_dict(document)
    document = make_envelope().to_dict()
    document["diff"]["manifest_schema_version"] = True
    with pytest.raises(CouncilReviewEnvelopeError):
        envelope_from_dict(document)


def test_envelope_rejects_git_invalid_source_refs_and_oversized_diff():
    for invalid_ref in (
        "feature branch", "feature..branch", "feature@{1}", "/leading",
        "trailing/", "refs//heads/main", "refs/.hidden/name",
        "refs/heads/topic.lock", "refs/heads/name?",
    ):
        with pytest.raises(CouncilReviewEnvelopeError):
            make_envelope(head_ref=invalid_ref)
    with pytest.raises(CouncilReviewEnvelopeError):
        make_envelope(diff_file_count=501)
    with pytest.raises(CouncilReviewEnvelopeError):
        make_envelope(diff_total_blob_bytes=50 * 1024 * 1024 + 1)


def test_manifest_requires_distinct_valid_source_shas():
    items = [
        DiffFile(
            path="a.bin",
            change_type="added",
            base=None,
            head=blob("f" * 40, classification="binary"),
        )
    ]
    for base_sha, head_sha in (
        ("bad", HEAD_SHA),
        (BASE_SHA, "BAD"),
        (BASE_SHA, BASE_SHA),
    ):
        with pytest.raises(CouncilReviewEnvelopeError):
            build_diff_manifest(items, base_sha=base_sha, head_sha=head_sha)




def test_envelope_rejects_diff_manifest_bound_to_another_source_revision():
    with pytest.raises(CouncilReviewEnvelopeError):
        make_envelope(diff_manifest_head_sha="c" * 40)
    with pytest.raises(CouncilReviewEnvelopeError):
        make_envelope(diff_manifest_base_sha="d" * 40)


def test_envelope_wire_schema_carries_author_and_head_repository_identity():
    document = make_envelope().to_dict()
    assert document["pull_request"]["author_node_id"] == "U_kgDOEajECg"
    assert document["pull_request"]["author_login"] == "ldc902"
    assert document["source"]["head_repository_full_name"] == "ldc902/ai-business-ecosystem"
    assert document["diff"]["manifest_base_sha"] == BASE_SHA
    assert document["diff"]["manifest_head_sha"] == HEAD_SHA




def test_repository_path_and_canonical_json_have_hard_resource_bounds():
    with pytest.raises(CouncilReviewEnvelopeError):
        normalize_repository_path("a" * 4097)
    with pytest.raises(CouncilReviewEnvelopeError):
        canonical_json_bytes("x" * (8 * 1024 * 1024 + 1))
    with pytest.raises(CouncilReviewEnvelopeError):
        parse_canonical_json(b"x" * (8 * 1024 * 1024 + 1))


def test_author_login_rejects_leading_and_trailing_hyphens():
    for login in ("-owner", "owner-", "bad login"):
        with pytest.raises(CouncilReviewEnvelopeError):
            make_envelope(pull_request_author_login=login)


def test_envelope_ids_and_refs_are_bound_to_registered_repository_and_pr():
    with pytest.raises(CouncilReviewEnvelopeError):
        make_envelope(pull_request_number=209)
    with pytest.raises(CouncilReviewEnvelopeError):
        make_envelope(repository_full_name="bad repository/name")

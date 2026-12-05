from __future__ import annotations

import base64
import hashlib
import json

import pytest

from ai_company.verifier_trust_bundle import (
    TRUST_BUNDLE_SCHEMA,
    TRUSTED_RESULT_PURPOSE,
    TrustAnchorTransitionError,
    TrustBundleError,
    parse_verifier_trust_bundle,
    validate_trust_anchor_state_transition,
)


def _b64(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _document(
    *,
    state: str = "active",
    environment: str = "test",
    key_id: str = "verifier-key-v1",
    public_key: bytes = bytes(range(32)),
    retirement_cutoff: str | None = None,
) -> dict[str, object]:
    return {
        "schema": TRUST_BUNDLE_SCHEMA,
        "generation": 1,
        "environment": environment,
        "authority_id": "owner-policy-authority",
        "authority_key_id": "owner-root-v1",
        "issued_at": "2026-12-05T00:00:00Z",
        "expires_at": "2027-01-05T00:00:00Z",
        "records": [
            {
                "verifier_id": "attestation-verifier",
                "key_id": key_id,
                "algorithm": "Ed25519",
                "public_key": _b64(public_key),
                "fingerprint_sha256": hashlib.sha256(public_key).hexdigest(),
                "purpose": TRUSTED_RESULT_PURPOSE,
                "environment": environment,
                "not_before": "2026-12-05T00:00:00Z",
                "not_after": "2027-01-01T00:00:00Z",
                "state": state,
                "retirement_cutoff": retirement_cutoff,
                "approval_reference": "owner-approval-ref-001",
            }
        ],
        "signature": {
            "algorithm": "Ed25519",
            "value": _b64(bytes(64)),
        },
    }


def _serialize(document: dict[str, object]) -> bytes:
    return json.dumps(
        document,
        ensure_ascii=True,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("ascii")


def _parse(document: dict[str, object]):
    return parse_verifier_trust_bundle(_serialize(document))


def test_parses_canonical_bundle_but_does_not_authenticate_its_signature() -> None:
    document = _document()

    parsed = _parse(document)

    assert parsed.schema == TRUST_BUNDLE_SCHEMA
    assert parsed.generation == 1
    assert parsed.environment == "test"
    assert parsed.records[0].public_key == bytes(range(32))
    assert parsed.records[0].state == "active"
    assert parsed.signature.decoded_bytes == bytes(64)
    assert parsed.signed_payload == (
        b"AI-COMPANY-VERIFIER-TRUST-BUNDLE-V1"
        + bytes([0])
        + _serialize({
            key: value for key, value in document.items() if key != "signature"
        })
    )
    assert parsed.cryptographically_authenticated is False


def test_rejects_noncanonical_document_bytes() -> None:
    raw = _serialize(_document())
    with pytest.raises(TrustBundleError, match="canonical JSON"):
        parse_verifier_trust_bundle(b" " + raw)


def test_rejects_duplicate_json_object_keys() -> None:
    raw = _serialize(_document())
    duplicate = raw.replace(
        b'"generation":1',
        b'"generation":1,"generation":1',
        1,
    )
    with pytest.raises(TrustBundleError, match="duplicate"):
        parse_verifier_trust_bundle(duplicate)


@pytest.mark.parametrize(
    "mutation",
    [
        lambda doc: doc.pop("authority_id"),
        lambda doc: doc.__setitem__("unexpected", "field"),
        lambda doc: doc["records"][0].pop("purpose"),
        lambda doc: doc["signature"].__setitem__("extra", "field"),
    ],
)
def test_rejects_missing_or_unknown_fields(mutation) -> None:
    document = _document()
    mutation(document)
    with pytest.raises(TrustBundleError, match="fields"):
        _parse(document)


@pytest.mark.parametrize("generation", [0, -1, True, "1"])
def test_rejects_invalid_bundle_generation(generation: object) -> None:
    document = _document()
    document["generation"] = generation
    with pytest.raises(TrustBundleError, match="positive integer"):
        _parse(document)


@pytest.mark.parametrize(
    ("timestamp", "field"),
    [
        ("2026-12-05T00:00:00+00:00", "issued_at"),
        ("2026-02-30T00:00:00Z", "issued_at"),
        ("2026-12-05T00:00:00Z", "expires_at"),
    ],
)
def test_rejects_invalid_or_nonincreasing_bundle_timestamps(
    timestamp: str,
    field: str,
) -> None:
    document = _document()
    if field == "issued_at":
        document["issued_at"] = timestamp
    else:
        document["expires_at"] = timestamp
    if field == "expires_at" and timestamp == "2026-12-05T00:00:00Z":
        document["issued_at"] = "2026-12-05T00:00:00Z"
    with pytest.raises(TrustBundleError):
        _parse(document)


@pytest.mark.parametrize("public_key", [b"", b"x" * 31, b"x" * 33])
def test_rejects_invalid_public_key_length(public_key: bytes) -> None:
    with pytest.raises(TrustBundleError, match="public_key"):
        _parse(_document(public_key=public_key))


def test_rejects_public_key_fingerprint_mismatch() -> None:
    document = _document()
    document["records"][0]["fingerprint_sha256"] = "0" * 64
    with pytest.raises(TrustBundleError, match="fingerprint"):
        _parse(document)


@pytest.mark.parametrize("environment", ["Production", "test-env!", "prod/blue"])
def test_rejects_noncanonical_environment(environment: str) -> None:
    with pytest.raises(TrustBundleError, match="environment"):
        _parse(_document(environment=environment))


def test_rejects_record_environment_mismatch() -> None:
    document = _document()
    document["records"][0]["environment"] = "production"
    with pytest.raises(TrustBundleError, match="does not match"):
        _parse(document)


def test_rejects_duplicate_key_identifiers() -> None:
    document = _document()
    duplicate = dict(document["records"][0])
    duplicate["verifier_id"] = "another-verifier"
    duplicate["key_id"] = document["records"][0]["key_id"]
    document["records"].append(duplicate)
    with pytest.raises(TrustBundleError, match="duplicate key"):
        _parse(document)


def test_rejects_duplicate_public_key_fingerprints() -> None:
    document = _document()
    duplicate = dict(document["records"][0])
    duplicate["verifier_id"] = "another-verifier"
    duplicate["key_id"] = "verifier-key-v2"
    document["records"].append(duplicate)
    with pytest.raises(TrustBundleError, match="fingerprint"):
        _parse(document)


@pytest.mark.parametrize(
    ("state", "cutoff"),
    [
        ("retiring", None),
        ("active", "2026-12-20T00:00:00Z"),
        ("retiring", "2027-01-02T00:00:00Z"),
        ("unknown", None),
    ],
)
def test_rejects_invalid_retirement_state_metadata(
    state: str,
    cutoff: str | None,
) -> None:
    with pytest.raises(TrustBundleError):
        _parse(_document(state=state, retirement_cutoff=cutoff))


def test_accepts_retiring_key_with_bounded_cutoff() -> None:
    parsed = _parse(_document(
        state="retiring",
        retirement_cutoff="2026-12-20T00:00:00Z",
    ))
    assert parsed.records[0].retirement_cutoff == "2026-12-20T00:00:00Z"


_LIFECYCLE_STATES = ("pending", "active", "retiring", "retired", "revoked")
_ALLOWED_LIFECYCLE_TRANSITIONS = {
    "pending": frozenset({"active", "revoked"}),
    "active": frozenset({"retiring", "revoked"}),
    "retiring": frozenset({"retired", "revoked"}),
    "retired": frozenset(),
    "revoked": frozenset(),
}


@pytest.mark.parametrize(
    ("current", "next_state"),
    [
        (current, next_state)
        for current in _LIFECYCLE_STATES
        for next_state in _LIFECYCLE_STATES
    ],
)
def test_lifecycle_transition_matrix_is_exact(
    current: str,
    next_state: str,
) -> None:
    if next_state in _ALLOWED_LIFECYCLE_TRANSITIONS[current]:
        validate_trust_anchor_state_transition(current, next_state)
    else:
        with pytest.raises(TrustAnchorTransitionError):
            validate_trust_anchor_state_transition(current, next_state)


@pytest.mark.parametrize(
    ("current", "next_state"),
    [
        ([], "active"),
        ("active", []),
        (None, "active"),
        ("active", None),
    ],
)
def test_rejects_non_string_lifecycle_state_values(
    current: object,
    next_state: object,
) -> None:
    with pytest.raises(TrustAnchorTransitionError):
        validate_trust_anchor_state_transition(
            current,  # type: ignore[arg-type]
            next_state,  # type: ignore[arg-type]
        )


@pytest.mark.parametrize(
    ("current", "next_state"),
    [
        ("unknown", "active"),
        ("active", "unknown"),
        ("", "active"),
        ("active", ""),
    ],
)
def test_rejects_unsupported_string_lifecycle_state_values(
    current: str,
    next_state: str,
) -> None:
    with pytest.raises(TrustAnchorTransitionError):
        validate_trust_anchor_state_transition(current, next_state)


@pytest.mark.parametrize(
    "raw",
    [b"", b"x" * 65_537, b"\xff", b"[]"],
    ids=["empty", "oversized_document", "invalid_utf8", "non_object_root"],
)
def test_rejects_invalid_root_or_document_size(raw: bytes) -> None:
    with pytest.raises(TrustBundleError):
        parse_verifier_trust_bundle(raw)


def test_rejects_invalid_signature_algorithm_and_length() -> None:
    document = _document()
    document["signature"]["algorithm"] = "RSA"
    with pytest.raises(TrustBundleError, match="algorithm"):
        _parse(document)

    document = _document()
    document["signature"]["value"] = _b64(bytes(63))
    with pytest.raises(TrustBundleError, match="signature"):
        _parse(document)


def test_rejects_noncanonical_base64url() -> None:
    document = _document()
    document["records"][0]["public_key"] += "="
    with pytest.raises(TrustBundleError, match="base64url"):
        _parse(document)

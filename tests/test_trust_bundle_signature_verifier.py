from __future__ import annotations

import base64
import hashlib
import json
from dataclasses import replace

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from ai_company.trust_bundle_signature_verifier import (
    TrustBundleSignatureVerificationError,
    verify_trust_bundle_signature,
)
from ai_company.verifier_trust_bundle import (
    TRUST_BUNDLE_SCHEMA,
    TRUSTED_RESULT_PURPOSE,
    ParsedVerifierTrustBundle,
    parse_verifier_trust_bundle,
)


def _b64(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _serialize(document: dict[str, object]) -> bytes:
    return json.dumps(
        document,
        ensure_ascii=True,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("ascii")


def _signed_bundle() -> tuple[ParsedVerifierTrustBundle, bytes]:
    private_key = Ed25519PrivateKey.generate()
    public_key = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    record_key = bytes(range(32))
    document: dict[str, object] = {
        "schema": TRUST_BUNDLE_SCHEMA,
        "generation": 7,
        "environment": "test",
        "authority_id": "owner-policy-authority",
        "authority_key_id": "owner-root-v1",
        "issued_at": "2026-12-05T00:00:00Z",
        "expires_at": "2027-01-05T00:00:00Z",
        "records": [
            {
                "verifier_id": "attestation-verifier",
                "key_id": "verifier-key-v1",
                "algorithm": "Ed25519",
                "public_key": _b64(record_key),
                "fingerprint_sha256": hashlib.sha256(record_key).hexdigest(),
                "purpose": TRUSTED_RESULT_PURPOSE,
                "environment": "test",
                "not_before": "2026-12-05T00:00:00Z",
                "not_after": "2027-01-01T00:00:00Z",
                "state": "active",
                "retirement_cutoff": None,
                "approval_reference": "owner-approval-ref-001",
            }
        ],
        "signature": {"algorithm": "Ed25519", "value": _b64(bytes(64))},
    }
    unsigned_bundle = parse_verifier_trust_bundle(_serialize(document))
    document["signature"] = {
        "algorithm": "Ed25519",
        "value": _b64(private_key.sign(unsigned_bundle.signed_payload)),
    }
    return parse_verifier_trust_bundle(_serialize(document)), public_key


def _with_signature(
    bundle: ParsedVerifierTrustBundle,
    signature: bytes,
) -> ParsedVerifierTrustBundle:
    context = b"AI-COMPANY-VERIFIER-TRUST-BUNDLE-V1" + bytes([0])
    unsigned = json.loads(bundle.signed_payload[len(context):].decode("ascii"))
    document = dict(unsigned)
    document["signature"] = {"algorithm": "Ed25519", "value": _b64(signature)}
    return parse_verifier_trust_bundle(_serialize(document))


def test_verifies_bundle_with_the_exact_caller_pinned_key() -> None:
    bundle, public_key = _signed_bundle()

    verified = verify_trust_bundle_signature(
        bundle=bundle,
        trusted_authority_id="owner-policy-authority",
        trusted_authority_key_id="owner-root-v1",
        trusted_ed25519_public_key=public_key,
    )

    assert verified.authority_id == "owner-policy-authority"
    assert verified.authority_key_id == "owner-root-v1"
    assert verified.generation == 7
    assert verified.environment == "test"
    assert verified.document_sha256 == bundle.document_sha256
    assert verified.signed_payload_sha256 == hashlib.sha256(
        bundle.signed_payload
    ).hexdigest()
    assert verified.signature_sha256 == hashlib.sha256(
        bundle.signature.decoded_bytes
    ).hexdigest()


@pytest.mark.parametrize(
    ("authority_id", "key_id"),
    [
        ("another-authority", "owner-root-v1"),
        ("owner-policy-authority", "another-root"),
    ],
    ids=["wrong-authority", "wrong-root-key-id"],
)
def test_rejects_authority_identity_mismatch(
    authority_id: str,
    key_id: str,
) -> None:
    bundle, public_key = _signed_bundle()

    with pytest.raises(TrustBundleSignatureVerificationError, match="identity"):
        verify_trust_bundle_signature(
            bundle=bundle,
            trusted_authority_id=authority_id,
            trusted_authority_key_id=key_id,
            trusted_ed25519_public_key=public_key,
        )


@pytest.mark.parametrize("public_key", [b"", b"x" * 31, b"x" * 33])
def test_rejects_invalid_pinned_public_key_length(public_key: bytes) -> None:
    bundle, _ = _signed_bundle()

    with pytest.raises(TrustBundleSignatureVerificationError, match="32 raw bytes"):
        verify_trust_bundle_signature(
            bundle=bundle,
            trusted_authority_id="owner-policy-authority",
            trusted_authority_key_id="owner-root-v1",
            trusted_ed25519_public_key=public_key,
        )


def test_rejects_a_signature_from_another_key() -> None:
    bundle, _ = _signed_bundle()
    another_key = Ed25519PrivateKey.generate().public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )

    with pytest.raises(TrustBundleSignatureVerificationError, match="does not verify"):
        verify_trust_bundle_signature(
            bundle=bundle,
            trusted_authority_id="owner-policy-authority",
            trusted_authority_key_id="owner-root-v1",
            trusted_ed25519_public_key=another_key,
        )


def test_rejects_modified_but_canonical_signature_bytes() -> None:
    bundle, public_key = _signed_bundle()
    changed = bytes([bundle.signature.decoded_bytes[0] ^ 1])
    changed += bundle.signature.decoded_bytes[1:]
    modified = _with_signature(bundle, changed)

    with pytest.raises(TrustBundleSignatureVerificationError, match="does not verify"):
        verify_trust_bundle_signature(
            bundle=modified,
            trusted_authority_id="owner-policy-authority",
            trusted_authority_key_id="owner-root-v1",
            trusted_ed25519_public_key=public_key,
        )


def test_rejects_detached_parsed_fields() -> None:
    bundle, public_key = _signed_bundle()
    modified = replace(bundle, generation=bundle.generation + 1)

    with pytest.raises(TrustBundleSignatureVerificationError, match="do not match"):
        verify_trust_bundle_signature(
            bundle=modified,
            trusted_authority_id="owner-policy-authority",
            trusted_authority_key_id="owner-root-v1",
            trusted_ed25519_public_key=public_key,
        )


def test_rejects_modified_domain_separated_payload() -> None:
    bundle, public_key = _signed_bundle()
    modified = replace(bundle, signed_payload=b"untrusted-context" + bundle.signed_payload)

    with pytest.raises(TrustBundleSignatureVerificationError, match="do not match"):
        verify_trust_bundle_signature(
            bundle=modified,
            trusted_authority_id="owner-policy-authority",
            trusted_authority_key_id="owner-root-v1",
            trusted_ed25519_public_key=public_key,
        )


@pytest.mark.parametrize(
    "authority_id",
    ["", "contains spaces", "../root", "x" * 97],
)
def test_rejects_noncanonical_trusted_authority_identifier(
    authority_id: str,
) -> None:
    bundle, public_key = _signed_bundle()

    with pytest.raises(TrustBundleSignatureVerificationError, match="identifier"):
        verify_trust_bundle_signature(
            bundle=bundle,
            trusted_authority_id=authority_id,
            trusted_authority_key_id="owner-root-v1",
            trusted_ed25519_public_key=public_key,
        )


def test_rejects_unparsed_bundle_input() -> None:
    with pytest.raises(TypeError, match="ParsedVerifierTrustBundle"):
        verify_trust_bundle_signature(
            bundle=object(),  # type: ignore[arg-type]
            trusted_authority_id="owner-policy-authority",
            trusted_authority_key_id="owner-root-v1",
            trusted_ed25519_public_key=bytes(32),
        )

from __future__ import annotations

import base64
import hashlib
import json
from dataclasses import replace

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from ai_company.host_attestation_contract import (
    ParsedHostAttestationResult,
    REQUIRED_HOST_CLAIMS,
    RESULT_SCHEMA,
    VerifierSignature,
    parse_host_attestation_result,
)
from ai_company.host_attestation_signature_verifier import (
    HostAttestationSignatureVerificationError,
    verify_attestation_result_signature,
)


_VERIFIER_ID = "owner-pinned-verifier"
_KEY_ID = "verifier-ed25519-2026-01"


def _keypair() -> tuple[Ed25519PrivateKey, bytes]:
    private_key = Ed25519PrivateKey.generate()
    public_key = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return private_key, public_key


def _signed_result(
    private_key: Ed25519PrivateKey,
    *,
    verifier_id: str = _VERIFIER_ID,
    verifier_key_id: str = _KEY_ID,
) -> ParsedHostAttestationResult:
    claims = []
    for index, claim_key in enumerate(REQUIRED_HOST_CLAIMS, start=1):
        evidence_sha = hashlib.sha256(
            f"evidence:{claim_key}".encode("utf-8")
        ).hexdigest()
        claims.append({
            "key": claim_key,
            "status": "pass",
            "evidence_sha256s": [evidence_sha],
            "rule_id": f"rule-{index}",
            "reference_values_sha256": hashlib.sha256(
                f"reference:{claim_key}".encode("utf-8")
            ).hexdigest(),
        })

    unsigned = {
        "schema": RESULT_SCHEMA,
        "verifier_id": verifier_id,
        "verifier_key_id": verifier_key_id,
        "host_id": "host-01",
        "challenge_id": "12345678-1234-4234-8234-123456789abc",
        "nonce_sha256": hashlib.sha256(b"nonce").hexdigest(),
        "manifest_sha256": hashlib.sha256(b"manifest").hexdigest(),
        "policy_sha256": hashlib.sha256(b"policy").hexdigest(),
        "decision": "approved",
        "issued_at": "2026-12-05T00:00:00Z",
        "expires_at": "2026-12-05T00:05:00Z",
        "claims": claims,
    }
    payload = json.dumps(
        unsigned,
        ensure_ascii=True,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("ascii")
    signature_bytes = private_key.sign(payload)
    signature_value = base64.urlsafe_b64encode(signature_bytes).decode("ascii").rstrip("=")
    document = dict(unsigned)
    document["signature"] = {
        "algorithm": "Ed25519",
        "value": signature_value,
    }
    raw = json.dumps(
        document,
        ensure_ascii=True,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("ascii")
    return parse_host_attestation_result(raw)


def _verify(
    result: ParsedHostAttestationResult,
    public_key: bytes,
):
    return verify_attestation_result_signature(
        result=result,
        trusted_verifier_id=_VERIFIER_ID,
        trusted_verifier_key_id=_KEY_ID,
        trusted_ed25519_public_key=public_key,
    )


def test_verifies_signature_with_explicitly_pinned_ed25519_key() -> None:
    private_key, public_key = _keypair()
    result = _signed_result(private_key)

    verified = _verify(result, public_key)

    assert verified.verifier_id == _VERIFIER_ID
    assert verified.verifier_key_id == _KEY_ID
    assert verified.host_id == "host-01"
    assert verified.decision == "approved"
    assert verified.signed_payload_sha256
    assert verified.signature_sha256


def test_rejects_signature_from_an_untrusted_public_key() -> None:
    signing_key, _signing_public = _keypair()
    _other_private, other_public = _keypair()
    result = _signed_result(signing_key)

    with pytest.raises(HostAttestationSignatureVerificationError, match="does not verify"):
        _verify(result, other_public)


def test_rejects_changed_signature_bytes() -> None:
    private_key, public_key = _keypair()
    result = _signed_result(private_key)
    changed_signature = b"x" * 64
    changed_value = base64.urlsafe_b64encode(changed_signature).decode("ascii").rstrip("=")
    invalid = replace(
        result,
        signature=VerifierSignature("Ed25519", changed_value, changed_signature),
    )

    with pytest.raises(HostAttestationSignatureVerificationError, match="does not verify"):
        _verify(invalid, public_key)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("verifier_id", "different-verifier"),
        ("verifier_key_id", "different-key"),
    ],
)
def test_rejects_result_identity_not_matching_trust_anchor(
    field: str,
    value: str,
) -> None:
    private_key, public_key = _keypair()
    result = _signed_result(private_key)
    mismatched = replace(result, **{field: value})

    with pytest.raises(HostAttestationSignatureVerificationError, match="identity"):
        _verify(mismatched, public_key)


def test_rejects_result_fields_detached_from_the_signed_payload() -> None:
    private_key, public_key = _keypair()
    result = _signed_result(private_key)
    detached = replace(result, decision="rejected")

    with pytest.raises(HostAttestationSignatureVerificationError, match="not exactly reflected"):
        _verify(detached, public_key)


def test_rejects_noncanonical_signed_payload_bytes() -> None:
    private_key, public_key = _keypair()
    result = _signed_result(private_key)
    noncanonical_payload = b" " + result.signed_payload
    signature_bytes = private_key.sign(noncanonical_payload)
    signature_value = base64.urlsafe_b64encode(signature_bytes).decode("ascii").rstrip("=")
    noncanonical = replace(
        result,
        signed_payload=noncanonical_payload,
        signature=VerifierSignature("Ed25519", signature_value, signature_bytes),
    )

    with pytest.raises(HostAttestationSignatureVerificationError, match="not exactly reflected"):
        _verify(noncanonical, public_key)


def test_rejects_duplicate_keys_in_signed_payload() -> None:
    private_key, public_key = _keypair()
    result = _signed_result(private_key)
    duplicate_payload = result.signed_payload.replace(
        b'"decision":"approved"',
        b'"decision":"approved","decision":"approved"',
        1,
    )
    signature_bytes = private_key.sign(duplicate_payload)
    signature_value = base64.urlsafe_b64encode(signature_bytes).decode("ascii").rstrip("=")
    duplicate = replace(
        result,
        signed_payload=duplicate_payload,
        signature=VerifierSignature("Ed25519", signature_value, signature_bytes),
    )

    with pytest.raises(HostAttestationSignatureVerificationError, match="not exactly reflected"):
        _verify(duplicate, public_key)


@pytest.mark.parametrize("public_key", [b"", b"x" * 31, b"x" * 33])
def test_rejects_invalid_raw_public_key_length(public_key: bytes) -> None:
    private_key, _trusted_public_key = _keypair()
    result = _signed_result(private_key)

    with pytest.raises(HostAttestationSignatureVerificationError, match="32 raw bytes"):
        _verify(result, public_key)


def test_rejects_unsupported_signature_algorithm() -> None:
    private_key, public_key = _keypair()
    result = _signed_result(private_key)
    invalid = replace(
        result,
        signature=replace(result.signature, algorithm="RSA"),
    )

    with pytest.raises(HostAttestationSignatureVerificationError, match="Ed25519"):
        _verify(invalid, public_key)


def test_rejects_signature_value_and_decoded_bytes_mismatch() -> None:
    private_key, public_key = _keypair()
    result = _signed_result(private_key)
    replacement = "A" if result.signature.value[0] != "A" else "B"
    altered = replace(result.signature, value=replacement + result.signature.value[1:])
    invalid = replace(result, signature=altered)

    with pytest.raises(HostAttestationSignatureVerificationError, match="inconsistent"):
        _verify(invalid, public_key)


def test_rejects_oversized_signed_payload_before_crypto_verification() -> None:
    private_key, public_key = _keypair()
    result = _signed_result(private_key)
    oversized = replace(result, signed_payload=b"x" * 32_769)

    with pytest.raises(HostAttestationSignatureVerificationError, match="size"):
        _verify(oversized, public_key)


def test_rejects_invalid_trust_anchor_identifier() -> None:
    private_key, public_key = _keypair()
    result = _signed_result(private_key)

    with pytest.raises(HostAttestationSignatureVerificationError, match="identifier"):
        verify_attestation_result_signature(
            result=result,
            trusted_verifier_id=" ",
            trusted_verifier_key_id=_KEY_ID,
            trusted_ed25519_public_key=public_key,
        )


def test_rejects_non_parsed_result_input() -> None:
    _private_key, public_key = _keypair()

    with pytest.raises(TypeError, match="ParsedHostAttestationResult"):
        verify_attestation_result_signature(
            result=object(),  # type: ignore[arg-type]
            trusted_verifier_id=_VERIFIER_ID,
            trusted_verifier_key_id=_KEY_ID,
            trusted_ed25519_public_key=public_key,
        )

from __future__ import annotations

import base64
from dataclasses import replace

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from ai_company.host_attestation_contract import (
    ParsedHostAttestationResult,
    VerifierSignature,
)
from ai_company.host_attestation_signature_verifier import (
    HostAttestationSignatureVerificationError,
    verify_attestation_result_signature,
)


_VERIFIER_ID = "owner-pinned-verifier"
_KEY_ID = "verifier-ed25519-2026-01"
_PAYLOAD = b'{"decision":"approved","host_id":"host-01","schema":"result.v1"}'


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
    payload: bytes = _PAYLOAD,
    verifier_id: str = _VERIFIER_ID,
    verifier_key_id: str = _KEY_ID,
) -> ParsedHostAttestationResult:
    signature_bytes = private_key.sign(payload)
    signature_value = base64.urlsafe_b64encode(signature_bytes).decode("ascii").rstrip("=")
    return ParsedHostAttestationResult(
        verifier_id=verifier_id,
        verifier_key_id=verifier_key_id,
        host_id="host-01",
        challenge_id="12345678-1234-4234-8234-123456789abc",
        nonce_sha256="a" * 64,
        manifest_sha256="b" * 64,
        policy_sha256="c" * 64,
        decision="approved",
        issued_at="2026-12-05T00:00:00Z",
        expires_at="2026-12-05T00:05:00Z",
        claims=(),
        signature=VerifierSignature("Ed25519", signature_value, signature_bytes),
        signed_payload=payload,
    )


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


def test_rejects_payload_tampering() -> None:
    private_key, public_key = _keypair()
    result = _signed_result(private_key)
    tampered = replace(result, signed_payload=result.signed_payload + b" ")

    with pytest.raises(HostAttestationSignatureVerificationError, match="does not verify"):
        _verify(tampered, public_key)


def test_rejects_signature_from_an_untrusted_public_key() -> None:
    signing_key, _signing_public = _keypair()
    _other_private, other_public = _keypair()
    result = _signed_result(signing_key)

    with pytest.raises(HostAttestationSignatureVerificationError, match="does not verify"):
        _verify(result, other_public)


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
    altered = replace(result.signature, value="A" + result.signature.value[1:])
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

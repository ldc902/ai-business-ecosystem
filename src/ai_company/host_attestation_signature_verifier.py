from __future__ import annotations

import base64
import hashlib
import json
import re
from dataclasses import dataclass

from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .host_attestation_contract import (
    ParsedHostAttestationResult,
    VerifierSignature,
    parse_host_attestation_result,
)


_MAX_SIGNED_PAYLOAD_BYTES = 32_768
_PUBLIC_KEY_BYTES = 32
_SIGNATURE_BYTES = 64
_IDENTIFIER_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._:-]{0,95}$")


class HostAttestationSignatureVerificationError(ValueError):
    """A parsed result does not verify against the explicitly supplied trust anchor."""


@dataclass(frozen=True, slots=True)
class VerifiedAttestationResultSignature:
    """Proof that one result signature matched one caller-supplied Ed25519 trust anchor.

    This record says nothing about the truth of the claims, TPM evidence, verifier
    enrollment/revocation, challenge authenticity, or host admission.
    """

    verifier_id: str
    verifier_key_id: str
    host_id: str
    challenge_id: str
    decision: str
    signed_payload_sha256: str
    signature_sha256: str


def _trusted_identifier(value: str, field: str) -> str:
    if not isinstance(value, str) or not _IDENTIFIER_RE.fullmatch(value):
        raise HostAttestationSignatureVerificationError(
            f"{field} must be a non-empty canonical identifier."
        )
    return value


def _matches_signed_payload(
    result: ParsedHostAttestationResult,
    signature: VerifierSignature,
    payload: bytes,
) -> bool:
    """Reparse the signed bytes plus signature to prevent detached field substitution."""
    try:
        unsigned_document = json.loads(payload.decode("ascii"))
        if not isinstance(unsigned_document, dict) or "signature" in unsigned_document:
            return False
        canonical_unsigned = json.dumps(
            unsigned_document,
            ensure_ascii=True,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("ascii")
        if canonical_unsigned != payload:
            return False
        complete_document = dict(unsigned_document)
        complete_document["signature"] = {
            "algorithm": signature.algorithm,
            "value": signature.value,
        }
        serialized = json.dumps(
            complete_document,
            ensure_ascii=True,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("ascii")
        reconstructed = parse_host_attestation_result(serialized)
    except (UnicodeError, ValueError, TypeError, RecursionError):
        return False
    return reconstructed == result


def verify_attestation_result_signature(
    *,
    result: ParsedHostAttestationResult,
    trusted_verifier_id: str,
    trusted_verifier_key_id: str,
    trusted_ed25519_public_key: bytes,
) -> VerifiedAttestationResultSignature:
    """Verify an Ed25519 result signature against an explicitly pinned public key.

    The trust anchor is supplied by the caller and is never selected from the result.
    This function performs signature verification only. It does not authenticate the
    challenge, validate certificates or TPM evidence, check revocation/reference values,
    appraise claims, compare wall-clock expiry, or authorize any execution.
    """
    if not isinstance(result, ParsedHostAttestationResult):
        raise TypeError("result must be a ParsedHostAttestationResult.")

    expected_verifier_id = _trusted_identifier(trusted_verifier_id, "trusted_verifier_id")
    expected_key_id = _trusted_identifier(
        trusted_verifier_key_id,
        "trusted_verifier_key_id",
    )
    if (
        result.verifier_id != expected_verifier_id
        or result.verifier_key_id != expected_key_id
    ):
        raise HostAttestationSignatureVerificationError(
            "Result verifier identity does not match the configured trust anchor."
        )

    if (
        not isinstance(trusted_ed25519_public_key, bytes)
        or len(trusted_ed25519_public_key) != _PUBLIC_KEY_BYTES
    ):
        raise HostAttestationSignatureVerificationError(
            "The configured Ed25519 public key must contain exactly 32 raw bytes."
        )

    payload = result.signed_payload
    if (
        not isinstance(payload, bytes)
        or not 1 <= len(payload) <= _MAX_SIGNED_PAYLOAD_BYTES
    ):
        raise HostAttestationSignatureVerificationError(
            "The canonical signed payload is outside the permitted size."
        )

    signature = result.signature
    if (
        not isinstance(signature, VerifierSignature)
        or signature.algorithm != "Ed25519"
        or not isinstance(signature.decoded_bytes, bytes)
        or len(signature.decoded_bytes) != _SIGNATURE_BYTES
    ):
        raise HostAttestationSignatureVerificationError(
            "The result does not contain a correctly sized Ed25519 signature."
        )
    if not isinstance(signature.value, str):
        raise HostAttestationSignatureVerificationError(
            "The result signature encoding is invalid."
        )
    try:
        encoded_signature = base64.urlsafe_b64decode(signature.value + "==")
    except (ValueError, TypeError):
        raise HostAttestationSignatureVerificationError(
            "The result signature encoding is invalid."
        ) from None
    canonical_signature = (
        base64.urlsafe_b64encode(encoded_signature).decode("ascii").rstrip("=")
    )
    if (
        len(encoded_signature) != _SIGNATURE_BYTES
        or canonical_signature != signature.value
        or encoded_signature != signature.decoded_bytes
    ):
        raise HostAttestationSignatureVerificationError(
            "The result signature encoding is not canonical or is internally inconsistent."
        )

    if not _matches_signed_payload(result, signature, payload):
        raise HostAttestationSignatureVerificationError(
            "Parsed result fields are not exactly reflected by the canonical signed payload."
        )

    try:
        public_key = Ed25519PublicKey.from_public_bytes(trusted_ed25519_public_key)
        public_key.verify(signature.decoded_bytes, payload)
    except (InvalidSignature, UnsupportedAlgorithm, ValueError):
        raise HostAttestationSignatureVerificationError(
            "The result signature does not verify against the configured trust anchor."
        ) from None

    return VerifiedAttestationResultSignature(
        verifier_id=result.verifier_id,
        verifier_key_id=result.verifier_key_id,
        host_id=result.host_id,
        challenge_id=result.challenge_id,
        decision=result.decision,
        signed_payload_sha256=hashlib.sha256(payload).hexdigest(),
        signature_sha256=hashlib.sha256(signature.decoded_bytes).hexdigest(),
    )

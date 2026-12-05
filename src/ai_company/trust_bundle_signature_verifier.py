from __future__ import annotations

import base64
import hashlib
import json
import re
from dataclasses import dataclass

from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .verifier_trust_bundle import (
    ParsedTrustBundleSignature,
    ParsedVerifierTrustBundle,
    parse_verifier_trust_bundle,
)


_SIGNATURE_CONTEXT = b"AI-COMPANY-VERIFIER-TRUST-BUNDLE-V1" + bytes([0])
_MAX_SIGNED_PAYLOAD_BYTES = 65_536 + len(_SIGNATURE_CONTEXT)
_PUBLIC_KEY_BYTES = 32
_SIGNATURE_BYTES = 64
_IDENTIFIER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,95}$")
_BASE64URL_RE = re.compile(r"^[A-Za-z0-9_-]+$")


class TrustBundleSignatureVerificationError(ValueError):
    """A trust bundle does not verify against the caller-supplied pinned key."""


@dataclass(frozen=True, slots=True)
class VerifiedTrustBundleSignature:
    """Proof that one caller-pinned Ed25519 key signed this exact trust bundle.

    This result does not prove that the caller's key is an owner-authorized root.
    It does not establish anti-rollback, key enrollment, trusted time, host
    admission, or permission to execute code.
    """

    authority_id: str
    authority_key_id: str
    generation: int
    environment: str
    document_sha256: str
    signed_payload_sha256: str
    signature_sha256: str


def _trusted_identifier(value: str, field: str) -> str:
    if not isinstance(value, str) or not _IDENTIFIER_RE.fullmatch(value):
        raise TrustBundleSignatureVerificationError(
            f"{field} must be a canonical non-empty identifier."
        )
    return value


def _matches_canonical_payload(
    bundle: ParsedVerifierTrustBundle,
    signature: ParsedTrustBundleSignature,
) -> bool:
    """Bind parsed fields and signature to the exact domain-separated payload."""
    payload = bundle.signed_payload
    if (
        not isinstance(payload, bytes)
        or not len(_SIGNATURE_CONTEXT) < len(payload) <= _MAX_SIGNED_PAYLOAD_BYTES
        or not payload.startswith(_SIGNATURE_CONTEXT)
    ):
        return False

    unsigned_bytes = payload[len(_SIGNATURE_CONTEXT):]
    try:
        unsigned_document = json.loads(unsigned_bytes.decode("ascii"))
        if not isinstance(unsigned_document, dict) or "signature" in unsigned_document:
            return False
        canonical_unsigned = json.dumps(
            unsigned_document,
            ensure_ascii=True,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("ascii")
        if canonical_unsigned != unsigned_bytes:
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
        reconstructed = parse_verifier_trust_bundle(serialized)
    except (UnicodeError, ValueError, TypeError, RecursionError):
        return False
    return reconstructed == bundle


def verify_trust_bundle_signature(
    *,
    bundle: ParsedVerifierTrustBundle,
    trusted_authority_id: str,
    trusted_authority_key_id: str,
    trusted_ed25519_public_key: bytes,
) -> VerifiedTrustBundleSignature:
    """Verify a bundle signature using one explicitly supplied pinned Ed25519 key.

    The key is never selected from the bundle or a result field. The caller must
    obtain it from an independently authenticated and protected configuration
    source. This function verifies signature bytes only; it does not authenticate
    that configuration source or authorize any key contained in the bundle.
    """
    if not isinstance(bundle, ParsedVerifierTrustBundle):
        raise TypeError("bundle must be a ParsedVerifierTrustBundle.")

    expected_authority_id = _trusted_identifier(
        trusted_authority_id,
        "trusted_authority_id",
    )
    expected_key_id = _trusted_identifier(
        trusted_authority_key_id,
        "trusted_authority_key_id",
    )
    if (
        bundle.authority_id != expected_authority_id
        or bundle.authority_key_id != expected_key_id
    ):
        raise TrustBundleSignatureVerificationError(
            "Trust-bundle authority identity does not match the pinned configuration."
        )

    if (
        not isinstance(trusted_ed25519_public_key, bytes)
        or len(trusted_ed25519_public_key) != _PUBLIC_KEY_BYTES
    ):
        raise TrustBundleSignatureVerificationError(
            "The pinned Ed25519 public key must contain exactly 32 raw bytes."
        )

    signature = bundle.signature
    if (
        not isinstance(signature, ParsedTrustBundleSignature)
        or signature.algorithm != "Ed25519"
        or not isinstance(signature.value, str)
        or not _BASE64URL_RE.fullmatch(signature.value)
        or not isinstance(signature.decoded_bytes, bytes)
        or len(signature.decoded_bytes) != _SIGNATURE_BYTES
    ):
        raise TrustBundleSignatureVerificationError(
            "The trust bundle does not contain a valid Ed25519 signature encoding."
        )
    try:
        decoded_signature = base64.urlsafe_b64decode(
            signature.value + "=" * (-len(signature.value) % 4)
        )
    except (ValueError, TypeError):
        raise TrustBundleSignatureVerificationError(
            "The trust-bundle signature encoding is invalid."
        ) from None
    canonical_signature = (
        base64.urlsafe_b64encode(decoded_signature).decode("ascii").rstrip("=")
    )
    if (
        len(decoded_signature) != _SIGNATURE_BYTES
        or canonical_signature != signature.value
        or decoded_signature != signature.decoded_bytes
    ):
        raise TrustBundleSignatureVerificationError(
            "The trust-bundle signature is noncanonical or internally inconsistent."
        )

    if not _matches_canonical_payload(bundle, signature):
        raise TrustBundleSignatureVerificationError(
            "Parsed trust-bundle fields do not match its canonical signed payload."
        )

    try:
        public_key = Ed25519PublicKey.from_public_bytes(trusted_ed25519_public_key)
        public_key.verify(signature.decoded_bytes, bundle.signed_payload)
    except (InvalidSignature, UnsupportedAlgorithm, ValueError):
        raise TrustBundleSignatureVerificationError(
            "The trust-bundle signature does not verify against the pinned key."
        ) from None

    return VerifiedTrustBundleSignature(
        authority_id=bundle.authority_id,
        authority_key_id=bundle.authority_key_id,
        generation=bundle.generation,
        environment=bundle.environment,
        document_sha256=bundle.document_sha256,
        signed_payload_sha256=hashlib.sha256(bundle.signed_payload).hexdigest(),
        signature_sha256=hashlib.sha256(signature.decoded_bytes).hexdigest(),
    )

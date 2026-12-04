from __future__ import annotations

import base64
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime


TRUST_BUNDLE_SCHEMA = "ai-company.verifier-trust-bundle.v1"
TRUSTED_RESULT_PURPOSE = "attestation_result_signing"
_TRUST_BUNDLE_SIGNATURE_CONTEXT = b"AI-COMPANY-VERIFIER-TRUST-BUNDLE-V1" + bytes([0])
_MAX_DOCUMENT_BYTES = 65_536
_MAX_RECORDS = 128
_MAX_NODES = 4_096
_MAX_DEPTH = 16
_MAX_STRING_LENGTH = 8_192
_PUBLIC_KEY_BYTES = 32
_SIGNATURE_BYTES = 64

_IDENTIFIER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,95}$")
_ENVIRONMENT_RE = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")
_SHA256_RE = re.compile(r"^[a-f0-9]{64}$")
_UTC_TIMESTAMP_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
_BASE64URL_RE = re.compile(r"^[A-Za-z0-9_-]+$")

_KEY_STATES = frozenset({"pending", "active", "retiring", "retired", "revoked"})
_ALLOWED_TRANSITIONS = {
    "pending": frozenset({"active", "revoked"}),
    "active": frozenset({"retiring", "revoked"}),
    "retiring": frozenset({"retired", "revoked"}),
    "retired": frozenset(),
    "revoked": frozenset(),
}

_BUNDLE_FIELDS = frozenset({
    "schema",
    "generation",
    "environment",
    "authority_id",
    "authority_key_id",
    "issued_at",
    "expires_at",
    "records",
    "signature",
})
_RECORD_FIELDS = frozenset({
    "verifier_id",
    "key_id",
    "algorithm",
    "public_key",
    "fingerprint_sha256",
    "purpose",
    "environment",
    "not_before",
    "not_after",
    "state",
    "retirement_cutoff",
    "approval_reference",
})
_SIGNATURE_FIELDS = frozenset({"algorithm", "value"})


class TrustBundleError(ValueError):
    """A trust bundle is malformed, ambiguous or outside its bounded schema."""


class TrustAnchorTransitionError(ValueError):
    """A trust-anchor lifecycle transition is not permitted."""


@dataclass(frozen=True, slots=True)
class ParsedTrustAnchorRecord:
    verifier_id: str
    key_id: str
    algorithm: str
    public_key: bytes
    fingerprint_sha256: str
    purpose: str
    environment: str
    not_before: str
    not_after: str
    state: str
    retirement_cutoff: str | None
    approval_reference: str


@dataclass(frozen=True, slots=True)
class ParsedTrustBundleSignature:
    algorithm: str
    value: str
    decoded_bytes: bytes


@dataclass(frozen=True, slots=True)
class ParsedVerifierTrustBundle:
    generation: int
    environment: str
    authority_id: str
    authority_key_id: str
    issued_at: str
    expires_at: str
    records: tuple[ParsedTrustAnchorRecord, ...]
    signature: ParsedTrustBundleSignature
    signed_payload: bytes
    document_sha256: str

    @property
    def schema(self) -> str:
        return TRUST_BUNDLE_SCHEMA

    @property
    def cryptographically_authenticated(self) -> bool:
        """Structural parsing never authenticates the bundle-signing authority."""
        return False


def _reject_duplicate_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    output: dict[str, object] = {}
    for key, value in pairs:
        if key in output:
            raise TrustBundleError("Trust bundle contains a duplicate JSON object key.")
        output[key] = value
    return output


def _reject_constant(_value: str) -> None:
    raise TrustBundleError("Trust bundle contains a non-finite JSON number.")


def _inspect_tree(value: object, *, depth: int = 0, counter: list[int] | None = None) -> None:
    if counter is None:
        counter = [0]
    counter[0] += 1
    if counter[0] > _MAX_NODES or depth > _MAX_DEPTH:
        raise TrustBundleError("Trust bundle exceeds structural complexity limits.")
    if isinstance(value, dict):
        if len(value) > _MAX_RECORDS + 16:
            raise TrustBundleError("Trust bundle object contains too many fields.")
        for key, nested in value.items():
            if not isinstance(key, str) or len(key) > 128:
                raise TrustBundleError("Trust bundle contains an invalid object key.")
            _inspect_tree(nested, depth=depth + 1, counter=counter)
    elif isinstance(value, list):
        if len(value) > _MAX_RECORDS:
            raise TrustBundleError("Trust bundle array contains too many entries.")
        for nested in value:
            _inspect_tree(nested, depth=depth + 1, counter=counter)
    elif isinstance(value, str):
        if len(value) > _MAX_STRING_LENGTH:
            raise TrustBundleError("Trust bundle contains an overlong string.")
    elif value is None or isinstance(value, (bool, int, float)):
        return
    else:
        raise TrustBundleError("Trust bundle contains an unsupported JSON value.")


def _load_document(raw: str | bytes) -> tuple[dict[str, object], bytes]:
    if isinstance(raw, bytes):
        if not 1 <= len(raw) <= _MAX_DOCUMENT_BYTES:
            raise TrustBundleError("Trust bundle document is outside the byte limit.")
        try:
            text = raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            raise TrustBundleError("Trust bundle must be valid UTF-8.") from None
        encoded = raw
    elif isinstance(raw, str):
        try:
            encoded = raw.encode("utf-8", errors="strict")
        except UnicodeEncodeError:
            raise TrustBundleError("Trust bundle contains invalid Unicode.") from None
        if not 1 <= len(encoded) <= _MAX_DOCUMENT_BYTES:
            raise TrustBundleError("Trust bundle document is outside the byte limit.")
        text = raw
    else:
        raise TypeError("Trust bundle must be UTF-8 text or bytes.")

    try:
        document = json.loads(
            text,
            object_pairs_hook=_reject_duplicate_pairs,
            parse_constant=_reject_constant,
        )
    except TrustBundleError:
        raise
    except (json.JSONDecodeError, ValueError, RecursionError):
        raise TrustBundleError("Trust bundle is not valid bounded JSON.") from None
    if not isinstance(document, dict):
        raise TrustBundleError("Trust bundle root must be a JSON object.")
    _inspect_tree(document)
    return document, encoded


def _exact_fields(
    value: object,
    expected: frozenset[str],
    field: str,
) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != expected:
        raise TrustBundleError(f"{field} has missing or unsupported fields.")
    return value


def _identifier(value: object, field: str) -> str:
    if not isinstance(value, str) or not _IDENTIFIER_RE.fullmatch(value):
        raise TrustBundleError(f"{field} must be a canonical identifier.")
    return value


def _environment(value: object, field: str) -> str:
    if not isinstance(value, str) or not _ENVIRONMENT_RE.fullmatch(value):
        raise TrustBundleError(f"{field} must be a canonical environment identifier.")
    return value


def _timestamp(value: object, field: str) -> str:
    if not isinstance(value, str) or not _UTC_TIMESTAMP_RE.fullmatch(value):
        raise TrustBundleError(f"{field} must use whole-second UTC RFC 3339 notation.")
    try:
        datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        raise TrustBundleError(f"{field} is not a valid UTC calendar timestamp.") from None
    return value


def _decode_base64url(
    value: object,
    *,
    expected_bytes: int,
    field: str,
) -> tuple[str, bytes]:
    if (
        not isinstance(value, str)
        or not value
        or not _BASE64URL_RE.fullmatch(value)
    ):
        raise TrustBundleError(f"{field} must be unpadded base64url.")
    try:
        decoded = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    except (ValueError, TypeError):
        raise TrustBundleError(f"{field} is not valid base64url.") from None
    canonical = base64.urlsafe_b64encode(decoded).decode("ascii").rstrip("=")
    if len(decoded) != expected_bytes or canonical != value:
        raise TrustBundleError(f"{field} has an invalid length or noncanonical encoding.")
    return value, decoded


def _parse_record(
    raw_record: object,
    *,
    bundle_environment: str,
) -> ParsedTrustAnchorRecord:
    item = _exact_fields(raw_record, _RECORD_FIELDS, "trust-anchor record")
    verifier_id = _identifier(item["verifier_id"], "verifier_id")
    key_id = _identifier(item["key_id"], "key_id")
    if item["algorithm"] != "Ed25519":
        raise TrustBundleError("Trust-anchor algorithm must be Ed25519.")
    _encoded_key, public_key = _decode_base64url(
        item["public_key"],
        expected_bytes=_PUBLIC_KEY_BYTES,
        field="public_key",
    )
    fingerprint = item["fingerprint_sha256"]
    actual_fingerprint = hashlib.sha256(public_key).hexdigest()
    if (
        not isinstance(fingerprint, str)
        or not _SHA256_RE.fullmatch(fingerprint)
        or fingerprint != actual_fingerprint
    ):
        raise TrustBundleError("Trust-anchor public-key fingerprint does not match.")
    if item["purpose"] != TRUSTED_RESULT_PURPOSE:
        raise TrustBundleError("Trust-anchor purpose is not permitted.")
    environment = _environment(item["environment"], "record.environment")
    if environment != bundle_environment:
        raise TrustBundleError("Trust-anchor environment does not match its bundle.")
    not_before = _timestamp(item["not_before"], "not_before")
    not_after = _timestamp(item["not_after"], "not_after")
    if not_before >= not_after:
        raise TrustBundleError("Trust-anchor validity window must be increasing.")
    state = item["state"]
    if not isinstance(state, str) or state not in _KEY_STATES:
        raise TrustBundleError("Trust-anchor state is unsupported.")
    cutoff_value = item["retirement_cutoff"]
    cutoff = None
    if state == "retiring":
        cutoff = _timestamp(cutoff_value, "retirement_cutoff")
        if not not_before <= cutoff <= not_after:
            raise TrustBundleError("Retirement cutoff must be inside the key validity window.")
    elif cutoff_value is not None:
        raise TrustBundleError("retirement_cutoff is only valid for a retiring key.")
    approval_reference = item["approval_reference"]
    if (
        not isinstance(approval_reference, str)
        or not approval_reference.strip()
        or len(approval_reference) > 256
        or any(ord(char) < 32 or ord(char) == 127 for char in approval_reference)
    ):
        raise TrustBundleError("approval_reference must be a bounded non-empty reference.")
    return ParsedTrustAnchorRecord(
        verifier_id=verifier_id,
        key_id=key_id,
        algorithm="Ed25519",
        public_key=public_key,
        fingerprint_sha256=fingerprint,
        purpose=TRUSTED_RESULT_PURPOSE,
        environment=environment,
        not_before=not_before,
        not_after=not_after,
        state=state,
        retirement_cutoff=cutoff,
        approval_reference=approval_reference,
    )


def parse_verifier_trust_bundle(raw: str | bytes) -> ParsedVerifierTrustBundle:
    """Parse a canonical trust bundle without authenticating its signing authority.

    The signature bytes and canonical signed payload are exposed for a future,
    separately configured trust-root verifier. This parser never establishes trust.
    """
    document, encoded_document = _load_document(raw)
    item = _exact_fields(document, _BUNDLE_FIELDS, "trust bundle")
    if item["schema"] != TRUST_BUNDLE_SCHEMA:
        raise TrustBundleError("Trust bundle schema is unsupported.")
    generation = item["generation"]
    if isinstance(generation, bool) or not isinstance(generation, int) or generation < 1:
        raise TrustBundleError("Trust bundle generation must be a positive integer.")
    environment = _environment(item["environment"], "environment")
    authority_id = _identifier(item["authority_id"], "authority_id")
    authority_key_id = _identifier(item["authority_key_id"], "authority_key_id")
    issued_at = _timestamp(item["issued_at"], "issued_at")
    expires_at = _timestamp(item["expires_at"], "expires_at")
    if issued_at >= expires_at:
        raise TrustBundleError("Trust bundle validity window must be increasing.")

    raw_records = item["records"]
    if not isinstance(raw_records, list) or not 1 <= len(raw_records) <= _MAX_RECORDS:
        raise TrustBundleError("Trust bundle must contain 1-128 key records.")
    records = tuple(
        _parse_record(record, bundle_environment=environment)
        for record in raw_records
    )
    key_ids = [record.key_id for record in records]
    fingerprints = [record.fingerprint_sha256 for record in records]
    if len(key_ids) != len(set(key_ids)):
        raise TrustBundleError("Trust bundle contains duplicate key identifiers.")
    if len(fingerprints) != len(set(fingerprints)):
        raise TrustBundleError("Trust bundle reuses a public-key fingerprint.")

    raw_signature = _exact_fields(item["signature"], _SIGNATURE_FIELDS, "signature")
    if raw_signature["algorithm"] != "Ed25519":
        raise TrustBundleError("Trust-bundle signature algorithm must be Ed25519.")
    signature_value, signature_bytes = _decode_base64url(
        raw_signature["value"],
        expected_bytes=_SIGNATURE_BYTES,
        field="signature.value",
    )

    canonical_document = json.dumps(
        document,
        ensure_ascii=True,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("ascii")
    if canonical_document != encoded_document:
        raise TrustBundleError("Trust bundle document bytes are not canonical JSON.")
    unsigned_document = dict(document)
    del unsigned_document["signature"]
    signed_payload = _TRUST_BUNDLE_SIGNATURE_CONTEXT + json.dumps(
        unsigned_document,
        ensure_ascii=True,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("ascii")

    return ParsedVerifierTrustBundle(
        generation=generation,
        environment=environment,
        authority_id=authority_id,
        authority_key_id=authority_key_id,
        issued_at=issued_at,
        expires_at=expires_at,
        records=records,
        signature=ParsedTrustBundleSignature(
            algorithm="Ed25519",
            value=signature_value,
            decoded_bytes=signature_bytes,
        ),
        signed_payload=signed_payload,
        document_sha256=hashlib.sha256(encoded_document).hexdigest(),
    )


def validate_trust_anchor_state_transition(current_state: str, next_state: str) -> None:
    """Validate one immutable-record lifecycle transition without persisting it."""
    if (
        not isinstance(current_state, str)
        or current_state not in _KEY_STATES
        or not isinstance(next_state, str)
        or next_state not in _KEY_STATES
    ):
        raise TrustAnchorTransitionError("Trust-anchor lifecycle state is unsupported.")
    if next_state not in _ALLOWED_TRANSITIONS[current_state]:
        raise TrustAnchorTransitionError(
            f"Trust-anchor transition from {current_state} to {next_state} is not allowed."
        )

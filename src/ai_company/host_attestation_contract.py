from __future__ import annotations

import base64
import binascii
import hashlib
import json
import math
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any


CHALLENGE_SCHEMA = "ai-business-ecosystem.host-attestation.challenge.v1"
EVIDENCE_SCHEMA = "ai-business-ecosystem.host-attestation.evidence.v1"
RESULT_SCHEMA = "ai-business-ecosystem.host-attestation.result.v1"

REQUIRED_HOST_CLAIMS = (
    "firecracker_jailer_pair",
    "per_vm_identity_policy",
    "default_firecracker_seccomp_policy",
    "kernel_microcode_patch_status",
    "deny_by_default_network_egress",
    "immutable_guest_image",
    "storage_input_output_boundary",
    "bounded_resource_policy",
    "monitoring_and_kill_watchdog",
)

CLAIM_ARTIFACT_REQUIREMENTS = {
    "firecracker_jailer_pair": frozenset(
        {"host_binary_measurement", "launch_profile_measurement"}
    ),
    "per_vm_identity_policy": frozenset({"per_vm_identity_probe"}),
    "default_firecracker_seccomp_policy": frozenset(
        {"seccomp_runtime_probe", "launch_profile_measurement"}
    ),
    "kernel_microcode_patch_status": frozenset({"kernel_patch_inventory"}),
    "deny_by_default_network_egress": frozenset(
        {"network_policy_snapshot", "network_egress_probe"}
    ),
    "immutable_guest_image": frozenset(
        {"guest_image_measurement", "launch_profile_measurement"}
    ),
    "storage_input_output_boundary": frozenset({"storage_boundary_probe"}),
    "bounded_resource_policy": frozenset({"resource_limit_probe"}),
    "monitoring_and_kill_watchdog": frozenset({"watchdog_probe"}),
}

ARTIFACT_KINDS = frozenset(
    {
        "tpm_quote",
        "tpm_event_log",
        "tpm_ak_certificate_chain",
        "host_binary_measurement",
        "launch_profile_measurement",
        "per_vm_identity_probe",
        "seccomp_runtime_probe",
        "kernel_patch_inventory",
        "network_policy_snapshot",
        "network_egress_probe",
        "guest_image_measurement",
        "storage_boundary_probe",
        "resource_limit_probe",
        "watchdog_probe",
    }
)

_MAX_CHALLENGE_BYTES = 8_192
_MAX_EVIDENCE_BYTES = 65_536
_MAX_RESULT_BYTES = 32_768
_MAX_JSON_DEPTH = 12
_MAX_JSON_NODES = 2_048
_MAX_ARTIFACTS = 48
_MAX_ARTIFACT_BYTES = 32_000_000
_MAX_TOTAL_ARTIFACT_BYTES = 128_000_000
_MAX_ARTIFACTS_PER_CLAIM = 12
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)
_IDENTIFIER_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._:-]{0,95}$")
_TIMESTAMP_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z$"
)
_NONCE_RE = re.compile(r"^[A-Za-z0-9_-]{43}$")
_SIGNATURE_RE = re.compile(r"^[A-Za-z0-9_-]{86}$")


class HostAttestationContractError(ValueError):
    """A challenge, evidence envelope or appraisal result violates the v1 contract."""


@dataclass(frozen=True, slots=True)
class HostAttestationChallenge:
    challenge_id: str
    host_id: str
    nonce: str
    policy_sha256: str
    issued_at: str
    expires_at: str
    verifier_id: str
    required_claims: tuple[str, ...]

    @property
    def nonce_sha256(self) -> str:
        return hashlib.sha256(_decode_nonce(self.nonce)).hexdigest()


@dataclass(frozen=True, slots=True)
class ArtifactReference:
    artifact_id: str
    kind: str
    sha256: str
    byte_length: int


@dataclass(frozen=True, slots=True)
class ClaimEvidenceReference:
    claim_key: str
    artifact_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class TpmEvidenceReferences:
    quote_artifact_id: str
    event_log_artifact_id: str
    ak_chain_artifact_id: str


@dataclass(frozen=True, slots=True)
class HostAttestationEvidenceEnvelope:
    host_id: str
    challenge_id: str
    nonce: str
    policy_sha256: str
    manifest_sha256: str
    tpm_evidence: TpmEvidenceReferences
    claims: tuple[ClaimEvidenceReference, ...]
    artifacts: tuple[ArtifactReference, ...]

    @property
    def artifact_map(self) -> dict[str, ArtifactReference]:
        return {artifact.artifact_id: artifact for artifact in self.artifacts}

    @property
    def claim_map(self) -> dict[str, ClaimEvidenceReference]:
        return {claim.claim_key: claim for claim in self.claims}


@dataclass(frozen=True, slots=True)
class AppraisedClaim:
    claim_key: str
    status: str
    evidence_sha256s: tuple[str, ...]
    rule_id: str
    reference_values_sha256: str


@dataclass(frozen=True, slots=True)
class VerifierSignature:
    algorithm: str
    value: str
    decoded_bytes: bytes


@dataclass(frozen=True, slots=True)
class ParsedHostAttestationResult:
    verifier_id: str
    verifier_key_id: str
    host_id: str
    challenge_id: str
    nonce_sha256: str
    manifest_sha256: str
    policy_sha256: str
    decision: str
    issued_at: str
    expires_at: str
    claims: tuple[AppraisedClaim, ...]
    signature: VerifierSignature
    signed_payload: bytes

    @property
    def cryptographically_verified(self) -> bool:
        """Parsing never verifies signatures; this property is intentionally always false."""
        return False


def _reject_duplicate_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise HostAttestationContractError("JSON contains a duplicate object key.")
        result[key] = value
    return result


def _reject_constant(_value: str) -> None:
    raise HostAttestationContractError("JSON contains a non-standard numeric constant.")


def _inspect_tree(value: Any, *, depth: int = 0, counter: list[int] | None = None) -> None:
    if counter is None:
        counter = [0]
    counter[0] += 1
    if counter[0] > _MAX_JSON_NODES or depth > _MAX_JSON_DEPTH:
        raise HostAttestationContractError(
            "JSON structure exceeds the configured complexity limit."
        )
    if isinstance(value, dict):
        for key, child in value.items():
            if not isinstance(key, str) or len(key) > 128:
                raise HostAttestationContractError("JSON object key is invalid or too long.")
            _inspect_tree(child, depth=depth + 1, counter=counter)
    elif isinstance(value, list):
        for child in value:
            _inspect_tree(child, depth=depth + 1, counter=counter)
    elif isinstance(value, str) and len(value) > 4_096:
        raise HostAttestationContractError("JSON string exceeds the configured length limit.")
    elif isinstance(value, float) and not math.isfinite(value):
        raise HostAttestationContractError("JSON contains a non-finite number.")
    elif value is not None and not isinstance(value, (str, int, float, bool)):
        raise HostAttestationContractError("JSON contains an unsupported value.")


def _load_json(raw: str | bytes, *, maximum_bytes: int) -> dict[str, Any]:
    if isinstance(raw, bytes):
        if len(raw) > maximum_bytes:
            raise HostAttestationContractError("Attestation document exceeds the byte limit.")
        try:
            text = raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            raise HostAttestationContractError("Attestation document must be UTF-8.") from None
    elif isinstance(raw, str):
        try:
            encoded = raw.encode("utf-8", errors="strict")
        except UnicodeEncodeError:
            raise HostAttestationContractError(
                "Attestation document contains invalid Unicode."
            ) from None
        if len(encoded) > maximum_bytes:
            raise HostAttestationContractError("Attestation document exceeds the byte limit.")
        text = raw
    else:
        raise TypeError("Attestation document must be UTF-8 text or bytes.")

    try:
        payload = json.loads(
            text,
            object_pairs_hook=_reject_duplicate_pairs,
            parse_constant=_reject_constant,
        )
    except HostAttestationContractError:
        raise
    except (json.JSONDecodeError, ValueError, RecursionError):
        raise HostAttestationContractError("Attestation document is not valid JSON.") from None
    if not isinstance(payload, dict):
        raise HostAttestationContractError("Attestation document root must be a JSON object.")
    _inspect_tree(payload)
    return payload


def _require_keys(
    payload: Any,
    *,
    required: set[str],
    optional: set[str] | None = None,
) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise HostAttestationContractError("A required JSON object is missing.")
    allowed = required | (optional or set())
    if set(payload) - allowed or required - set(payload):
        raise HostAttestationContractError("JSON object has missing or unsupported fields.")
    return payload


def _text(value: Any, field: str, pattern: re.Pattern[str] | None = None) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise HostAttestationContractError(f"{field} must be a non-empty trimmed string.")
    if pattern is not None and not pattern.fullmatch(value):
        raise HostAttestationContractError(f"{field} has an invalid format.")
    return value


def _sha256(value: Any, field: str) -> str:
    return _text(value, field, _SHA256_RE)


def _uuid(value: Any, field: str) -> str:
    return _text(value, field, _UUID_RE)


def _timestamp(value: Any, field: str) -> datetime:
    text = _text(value, field, _TIMESTAMP_RE)
    try:
        parsed = datetime.fromisoformat(text[:-1] + "+00:00")
    except ValueError:
        raise HostAttestationContractError(f"{field} is not a valid UTC timestamp.") from None
    return parsed


def _decode_nonce(value: str) -> bytes:
    if not _NONCE_RE.fullmatch(value):
        raise HostAttestationContractError(
            "nonce must be an unpadded base64url encoding of 32 bytes."
        )
    try:
        decoded = base64.urlsafe_b64decode(value + "=")
    except (ValueError, binascii.Error):
        raise HostAttestationContractError("nonce is not valid base64url.") from None
    if len(decoded) != 32 or base64.urlsafe_b64encode(decoded).decode("ascii").rstrip("=") != value:
        raise HostAttestationContractError("nonce is not a canonical 32-byte base64url value.")
    return decoded


def _decode_signature(value: Any) -> bytes:
    text = _text(value, "signature", _SIGNATURE_RE)
    try:
        decoded = base64.urlsafe_b64decode(text + "==")
    except (ValueError, binascii.Error):
        raise HostAttestationContractError("signature is not valid base64url.") from None
    if (
        len(decoded) != 64
        or base64.urlsafe_b64encode(decoded).decode("ascii").rstrip("=") != text
    ):
        raise HostAttestationContractError("signature must encode exactly 64 canonical bytes.")
    return decoded


def _canonical_json(value: dict[str, Any]) -> bytes:
    try:
        return json.dumps(
            value,
            ensure_ascii=True,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("ascii")
    except (TypeError, ValueError, UnicodeError):
        raise HostAttestationContractError(
            "Attestation object cannot be canonically encoded."
        ) from None


def _same_claim_order(values: Any) -> tuple[str, ...]:
    if not isinstance(values, list) or tuple(values) != REQUIRED_HOST_CLAIMS:
        raise HostAttestationContractError(
            "All mandatory host claims must appear exactly once in policy order."
        )
    return REQUIRED_HOST_CLAIMS


def parse_host_attestation_challenge(
    raw: str | bytes,
) -> HostAttestationChallenge:
    """Parse a bounded challenge. This does not authenticate its verifier signature."""
    payload = _load_json(raw, maximum_bytes=_MAX_CHALLENGE_BYTES)
    _require_keys(
        payload,
        required={
            "schema",
            "challenge_id",
            "host_id",
            "nonce",
            "policy_sha256",
            "issued_at",
            "expires_at",
            "verifier_id",
            "required_claims",
        },
    )
    if payload["schema"] != CHALLENGE_SCHEMA:
        raise HostAttestationContractError("Unsupported host-attestation challenge schema.")
    challenge_id = _uuid(payload["challenge_id"], "challenge_id")
    host_id = _text(payload["host_id"], "host_id", _IDENTIFIER_RE)
    nonce = _text(payload["nonce"], "nonce", _NONCE_RE)
    _decode_nonce(nonce)
    policy_sha = _sha256(payload["policy_sha256"], "policy_sha256")
    issued_at = _text(payload["issued_at"], "issued_at", _TIMESTAMP_RE)
    expires_at = _text(payload["expires_at"], "expires_at", _TIMESTAMP_RE)
    if _timestamp(expires_at, "expires_at") <= _timestamp(issued_at, "issued_at"):
        raise HostAttestationContractError("Challenge expiry must be later than its issue time.")
    verifier_id = _text(payload["verifier_id"], "verifier_id", _IDENTIFIER_RE)
    required_claims = _same_claim_order(payload["required_claims"])
    return HostAttestationChallenge(
        challenge_id=challenge_id,
        host_id=host_id,
        nonce=nonce,
        policy_sha256=policy_sha,
        issued_at=issued_at,
        expires_at=expires_at,
        verifier_id=verifier_id,
        required_claims=required_claims,
    )


def _manifest_payload(payload: dict[str, Any]) -> dict[str, Any]:
    _require_keys(
        payload,
        required={
            "schema",
            "host_id",
            "challenge_id",
            "nonce",
            "policy_sha256",
            "manifest_sha256",
            "tpm_evidence",
            "claims",
            "artifacts",
        },
    )
    return {
        "schema": payload["schema"],
        "host_id": payload["host_id"],
        "challenge_id": payload["challenge_id"],
        "nonce": payload["nonce"],
        "policy_sha256": payload["policy_sha256"],
        "tpm_evidence": payload["tpm_evidence"],
        "claims": payload["claims"],
        "artifacts": payload["artifacts"],
    }


def calculate_manifest_sha256(payload: dict[str, Any]) -> str:
    """Calculate the v1 manifest digest over its canonical, signature-free payload."""
    return hashlib.sha256(_canonical_json(_manifest_payload(payload))).hexdigest()


def parse_host_attestation_evidence(
    raw: str | bytes,
    *,
    challenge: HostAttestationChallenge,
) -> HostAttestationEvidenceEnvelope:
    """Parse and bind evidence metadata to a challenge; no TPM bytes or signatures are verified."""
    payload = _load_json(raw, maximum_bytes=_MAX_EVIDENCE_BYTES)
    _require_keys(
        payload,
        required={
            "schema",
            "host_id",
            "challenge_id",
            "nonce",
            "policy_sha256",
            "manifest_sha256",
            "tpm_evidence",
            "claims",
            "artifacts",
        },
    )
    if payload["schema"] != EVIDENCE_SCHEMA:
        raise HostAttestationContractError("Unsupported host-attestation evidence schema.")

    host_id = _text(payload["host_id"], "host_id", _IDENTIFIER_RE)
    challenge_id = _uuid(payload["challenge_id"], "challenge_id")
    nonce = _text(payload["nonce"], "nonce", _NONCE_RE)
    _decode_nonce(nonce)
    policy_sha = _sha256(payload["policy_sha256"], "policy_sha256")
    manifest_sha = _sha256(payload["manifest_sha256"], "manifest_sha256")
    if (
        host_id != challenge.host_id
        or challenge_id != challenge.challenge_id
        or nonce != challenge.nonce
        or policy_sha != challenge.policy_sha256
    ):
        raise HostAttestationContractError("Evidence does not match the verifier-issued challenge.")
    if calculate_manifest_sha256(payload) != manifest_sha:
        raise HostAttestationContractError(
            "Evidence manifest digest does not match its canonical payload."
        )

    tpm_obj = _require_keys(
        payload["tpm_evidence"],
        required={"quote_artifact_id", "event_log_artifact_id", "ak_chain_artifact_id"},
    )
    tpm_refs = TpmEvidenceReferences(
        quote_artifact_id=_uuid(tpm_obj["quote_artifact_id"], "quote_artifact_id"),
        event_log_artifact_id=_uuid(tpm_obj["event_log_artifact_id"], "event_log_artifact_id"),
        ak_chain_artifact_id=_uuid(tpm_obj["ak_chain_artifact_id"], "ak_chain_artifact_id"),
    )
    if len({
        tpm_refs.quote_artifact_id,
        tpm_refs.event_log_artifact_id,
        tpm_refs.ak_chain_artifact_id,
    }) != 3:
        raise HostAttestationContractError(
            "TPM quote, event log and AK chain must be distinct artifacts."
        )

    artifacts_value = payload["artifacts"]
    if not isinstance(artifacts_value, list) or not 3 <= len(artifacts_value) <= _MAX_ARTIFACTS:
        raise HostAttestationContractError("Artifact references are outside the allowed count.")
    artifacts: list[ArtifactReference] = []
    artifact_map: dict[str, ArtifactReference] = {}
    total_bytes = 0
    for item in artifacts_value:
        item = _require_keys(
            item,
            required={"artifact_id", "kind", "sha256", "byte_length"},
        )
        artifact_id = _uuid(item["artifact_id"], "artifact_id")
        kind = _text(item["kind"], "artifact kind", _IDENTIFIER_RE)
        if kind not in ARTIFACT_KINDS:
            raise HostAttestationContractError(
                "Artifact kind is not supported by this schema version."
            )
        digest = _sha256(item["sha256"], "artifact sha256")
        size = item["byte_length"]
        if (
            isinstance(size, bool)
            or not isinstance(size, int)
            or not 1 <= size <= _MAX_ARTIFACT_BYTES
        ):
            raise HostAttestationContractError("Artifact byte_length is outside the allowed range.")
        total_bytes += size
        if total_bytes > _MAX_TOTAL_ARTIFACT_BYTES:
            raise HostAttestationContractError(
                "Total referenced artifact size exceeds the policy limit."
            )
        if artifact_id in artifact_map:
            raise HostAttestationContractError("Artifact IDs must be unique.")
        reference = ArtifactReference(artifact_id, kind, digest, size)
        artifact_map[artifact_id] = reference
        artifacts.append(reference)

    required_tpm_kinds = {
        tpm_refs.quote_artifact_id: "tpm_quote",
        tpm_refs.event_log_artifact_id: "tpm_event_log",
        tpm_refs.ak_chain_artifact_id: "tpm_ak_certificate_chain",
    }
    for artifact_id, expected_kind in required_tpm_kinds.items():
        if artifact_id not in artifact_map or artifact_map[artifact_id].kind != expected_kind:
            raise HostAttestationContractError(
                "TPM evidence reference is missing or has the wrong artifact kind."
            )

    claims_value = payload["claims"]
    if not isinstance(claims_value, list) or len(claims_value) != len(REQUIRED_HOST_CLAIMS):
        raise HostAttestationContractError(
            "Evidence must describe every mandatory host claim exactly once."
        )
    claims: list[ClaimEvidenceReference] = []
    claim_map: dict[str, ClaimEvidenceReference] = {}
    referenced_artifact_ids = set(required_tpm_kinds)
    for item in claims_value:
        item = _require_keys(item, required={"key", "artifact_ids"})
        key = _text(item["key"], "claim key", _IDENTIFIER_RE)
        if key not in CLAIM_ARTIFACT_REQUIREMENTS or key in claim_map:
            raise HostAttestationContractError("Claim key is unknown or duplicated.")
        ids_value = item["artifact_ids"]
        if (
            not isinstance(ids_value, list)
            or not 1 <= len(ids_value) <= _MAX_ARTIFACTS_PER_CLAIM
        ):
            raise HostAttestationContractError(
                "Each claim must reference a bounded non-empty artifact list."
            )
        ids = tuple(_uuid(value, "claim artifact_id") for value in ids_value)
        if len(set(ids)) != len(ids):
            raise HostAttestationContractError("A claim cannot repeat an artifact reference.")
        if any(value not in artifact_map for value in ids):
            raise HostAttestationContractError("A claim references an unknown artifact.")
        kinds = {artifact_map[value].kind for value in ids}
        if not CLAIM_ARTIFACT_REQUIREMENTS[key].issubset(kinds):
            raise HostAttestationContractError(
                "Claim evidence is missing a required evidence kind."
            )
        referenced_artifact_ids.update(ids)
        claim_map[key] = ClaimEvidenceReference(key, ids)
        claims.append(claim_map[key])

    if set(claim_map) != set(REQUIRED_HOST_CLAIMS):
        raise HostAttestationContractError("One or more mandatory host claims are missing.")
    if referenced_artifact_ids != set(artifact_map):
        raise HostAttestationContractError(
            "Envelope contains an artifact that no claim or TPM field references."
        )

    return HostAttestationEvidenceEnvelope(
        host_id=host_id,
        challenge_id=challenge_id,
        nonce=nonce,
        policy_sha256=policy_sha,
        manifest_sha256=manifest_sha,
        tpm_evidence=tpm_refs,
        claims=tuple(claims),
        artifacts=tuple(artifacts),
    )


def parse_host_attestation_result(raw: str | bytes) -> ParsedHostAttestationResult:
    """Parse result structure; never verify signatures or authorize a host."""
    payload = _load_json(raw, maximum_bytes=_MAX_RESULT_BYTES)
    _require_keys(
        payload,
        required={
            "schema",
            "verifier_id",
            "verifier_key_id",
            "host_id",
            "challenge_id",
            "nonce_sha256",
            "manifest_sha256",
            "policy_sha256",
            "decision",
            "issued_at",
            "expires_at",
            "claims",
            "signature",
        },
    )
    if payload["schema"] != RESULT_SCHEMA:
        raise HostAttestationContractError("Unsupported host-attestation result schema.")
    verifier_id = _text(payload["verifier_id"], "verifier_id", _IDENTIFIER_RE)
    verifier_key_id = _text(payload["verifier_key_id"], "verifier_key_id", _IDENTIFIER_RE)
    host_id = _text(payload["host_id"], "host_id", _IDENTIFIER_RE)
    challenge_id = _uuid(payload["challenge_id"], "challenge_id")
    nonce_sha = _sha256(payload["nonce_sha256"], "nonce_sha256")
    manifest_sha = _sha256(payload["manifest_sha256"], "manifest_sha256")
    policy_sha = _sha256(payload["policy_sha256"], "policy_sha256")
    decision = _text(payload["decision"], "decision")
    if decision not in {"approved", "rejected", "indeterminate"}:
        raise HostAttestationContractError("Verifier decision is not supported.")
    issued_at = _text(payload["issued_at"], "issued_at", _TIMESTAMP_RE)
    expires_at = _text(payload["expires_at"], "expires_at", _TIMESTAMP_RE)
    if _timestamp(expires_at, "expires_at") <= _timestamp(issued_at, "issued_at"):
        raise HostAttestationContractError("Attestation result expiry must follow its issue time.")

    claims_value = payload["claims"]
    if not isinstance(claims_value, list) or len(claims_value) != len(REQUIRED_HOST_CLAIMS):
        raise HostAttestationContractError(
            "Verifier result must assess every mandatory host claim."
        )
    claims: list[AppraisedClaim] = []
    seen: set[str] = set()
    for item in claims_value:
        item = _require_keys(
            item,
            required={
                "key",
                "status",
                "evidence_sha256s",
                "rule_id",
                "reference_values_sha256",
            },
        )
        key = _text(item["key"], "claim key", _IDENTIFIER_RE)
        status = _text(item["status"], "claim status")
        if key not in REQUIRED_HOST_CLAIMS or key in seen:
            raise HostAttestationContractError("Verifier claim key is unknown or duplicated.")
        if status not in {"pass", "fail", "unknown"}:
            raise HostAttestationContractError("Verifier claim status is not supported.")
        hashes_value = item["evidence_sha256s"]
        if (
            not isinstance(hashes_value, list)
            or not 1 <= len(hashes_value) <= _MAX_ARTIFACTS_PER_CLAIM
        ):
            raise HostAttestationContractError(
                "Claim evidence digests are outside the allowed count."
            )
        hashes = tuple(_sha256(value, "claim evidence digest") for value in hashes_value)
        if len(set(hashes)) != len(hashes):
            raise HostAttestationContractError("Claim evidence digests must be unique.")
        rule_id = _text(item["rule_id"], "rule_id", _IDENTIFIER_RE)
        reference_sha = _sha256(item["reference_values_sha256"], "reference_values_sha256")
        claims.append(AppraisedClaim(key, status, hashes, rule_id, reference_sha))
        seen.add(key)

    if seen != set(REQUIRED_HOST_CLAIMS):
        raise HostAttestationContractError("Verifier result is missing a mandatory host claim.")
    statuses = {claim.status for claim in claims}
    expected_decision = (
        "rejected" if "fail" in statuses
        else "indeterminate" if "unknown" in statuses
        else "approved"
    )
    if decision != expected_decision:
        raise HostAttestationContractError(
            "Overall decision conflicts with the mandatory claim statuses."
        )

    signature_obj = _require_keys(
        payload["signature"],
        required={"algorithm", "value"},
    )
    algorithm = _text(signature_obj["algorithm"], "signature algorithm")
    if algorithm != "Ed25519":
        raise HostAttestationContractError(
            "Only the configured Ed25519 result signature is permitted."
        )
    signature_value = _text(signature_obj["value"], "signature", _SIGNATURE_RE)
    signature_bytes = _decode_signature(signature_value)
    signed_payload = _canonical_json(
        {key: value for key, value in payload.items() if key != "signature"}
    )

    return ParsedHostAttestationResult(
        verifier_id=verifier_id,
        verifier_key_id=verifier_key_id,
        host_id=host_id,
        challenge_id=challenge_id,
        nonce_sha256=nonce_sha,
        manifest_sha256=manifest_sha,
        policy_sha256=policy_sha,
        decision=decision,
        issued_at=issued_at,
        expires_at=expires_at,
        claims=tuple(claims),
        signature=VerifierSignature(algorithm, signature_value, signature_bytes),
        signed_payload=signed_payload,
    )


def validate_attestation_binding(
    *,
    challenge: HostAttestationChallenge,
    evidence: HostAttestationEvidenceEnvelope,
    result: ParsedHostAttestationResult,
) -> None:
    """Check cross-document identity/digest binding only; this is not cryptographic verification."""
    if (
        evidence.host_id != challenge.host_id
        or evidence.challenge_id != challenge.challenge_id
        or evidence.nonce != challenge.nonce
        or evidence.policy_sha256 != challenge.policy_sha256
    ):
        raise HostAttestationContractError("Evidence is not bound to the supplied challenge.")
    if (
        result.host_id != challenge.host_id
        or result.challenge_id != challenge.challenge_id
        or result.nonce_sha256 != challenge.nonce_sha256
        or result.policy_sha256 != challenge.policy_sha256
        or result.manifest_sha256 != evidence.manifest_sha256
        or result.verifier_id != challenge.verifier_id
    ):
        raise HostAttestationContractError(
            "Verifier result is not bound to the exact host challenge and manifest."
        )
    result_issued = _timestamp(result.issued_at, "result issued_at")
    result_expires = _timestamp(result.expires_at, "result expires_at")
    challenge_issued = _timestamp(challenge.issued_at, "challenge issued_at")
    challenge_expires = _timestamp(challenge.expires_at, "challenge expires_at")
    if not challenge_issued <= result_issued <= challenge_expires:
        raise HostAttestationContractError(
            "Verifier result was issued outside the challenge validity window."
        )
    if result_expires > challenge_expires:
        raise HostAttestationContractError(
            "Verifier result expiry exceeds the challenge validity window."
        )

    artifacts = evidence.artifact_map
    claims = evidence.claim_map
    for appraisal in result.claims:
        evidence_claim = claims[appraisal.claim_key]
        expected_hashes = {
            artifacts[artifact_id].sha256 for artifact_id in evidence_claim.artifact_ids
        }
        if set(appraisal.evidence_sha256s) != expected_hashes:
            raise HostAttestationContractError(
                "Verifier claim evidence digests do not match the submitted evidence."
            )

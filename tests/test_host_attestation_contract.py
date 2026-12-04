from __future__ import annotations

import base64
import hashlib
import json
import uuid

import pytest

from ai_company.host_attestation_contract import (
    CLAIM_ARTIFACT_REQUIREMENTS,
    EVIDENCE_SCHEMA,
    REQUIRED_HOST_CLAIMS,
    RESULT_SCHEMA,
    calculate_manifest_sha256,
    parse_host_attestation_challenge,
    parse_host_attestation_evidence,
    parse_host_attestation_result,
    validate_attestation_binding,
    HostAttestationContractError,
)


def _uuid(number: int) -> str:
    return str(uuid.UUID(int=number, version=4))


def _nonce() -> str:
    return base64.urlsafe_b64encode(bytes(range(32))).decode("ascii").rstrip("=")


def _challenge_payload() -> dict[str, object]:
    return {
        "schema": "ai-business-ecosystem.host-attestation.challenge.v1",
        "challenge_id": _uuid(100),
        "host_id": "host-prod-01",
        "nonce": _nonce(),
        "policy_sha256": hashlib.sha256(b"policy-v1").hexdigest(),
        "issued_at": "2026-12-05T00:00:00Z",
        "expires_at": "2026-12-05T00:05:00Z",
        "verifier_id": "host-verifier",
        "required_claims": list(REQUIRED_HOST_CLAIMS),
    }


def _challenge():
    return parse_host_attestation_challenge(json.dumps(_challenge_payload()))


def _evidence_payload(challenge=None) -> dict[str, object]:
    challenge = challenge or _challenge()
    artifact_ids: dict[str, str] = {}
    artifacts: list[dict[str, object]] = []
    kinds = [
        "tpm_quote",
        "tpm_event_log",
        "tpm_ak_certificate_chain",
    ]
    required_kinds = {
        kind
        for requirements in CLAIM_ARTIFACT_REQUIREMENTS.values()
        for kind in requirements
    }
    kinds.extend(sorted(required_kinds))

    for index, kind in enumerate(kinds, start=1):
        artifact_id = _uuid(index)
        artifact_ids[kind] = artifact_id
        artifacts.append(
            {
                "artifact_id": artifact_id,
                "kind": kind,
                "sha256": hashlib.sha256(kind.encode("ascii")).hexdigest(),
                "byte_length": 128,
            }
        )

    claims = []
    for key in REQUIRED_HOST_CLAIMS:
        claims.append(
            {
                "key": key,
                "artifact_ids": [
                    artifact_ids[kind]
                    for kind in sorted(CLAIM_ARTIFACT_REQUIREMENTS[key])
                ],
            }
        )

    payload: dict[str, object] = {
        "schema": EVIDENCE_SCHEMA,
        "host_id": challenge.host_id,
        "challenge_id": challenge.challenge_id,
        "nonce": challenge.nonce,
        "policy_sha256": challenge.policy_sha256,
        "manifest_sha256": "0" * 64,
        "tpm_evidence": {
            "quote_artifact_id": artifact_ids["tpm_quote"],
            "event_log_artifact_id": artifact_ids["tpm_event_log"],
            "ak_chain_artifact_id": artifact_ids["tpm_ak_certificate_chain"],
        },
        "claims": claims,
        "artifacts": artifacts,
    }
    payload["manifest_sha256"] = calculate_manifest_sha256(payload)
    return payload


def _evidence(challenge=None):
    challenge = challenge or _challenge()
    payload = _evidence_payload(challenge)
    return parse_host_attestation_evidence(json.dumps(payload), challenge=challenge)


def _result_payload(evidence, *, status: str = "pass") -> dict[str, object]:
    artifact_map = evidence.artifact_map
    claims = []
    for claim in evidence.claims:
        claims.append(
            {
                "key": claim.claim_key,
                "status": status,
                "evidence_sha256s": [
                    artifact_map[artifact_id].sha256 for artifact_id in claim.artifact_ids
                ],
                "rule_id": "baseline:" + claim.claim_key,
                "reference_values_sha256": hashlib.sha256(b"reference-v1").hexdigest(),
            }
        )
    decision = {
        "pass": "approved",
        "fail": "rejected",
        "unknown": "indeterminate",
    }[status]
    return {
        "schema": RESULT_SCHEMA,
        "verifier_id": "host-verifier",
        "verifier_key_id": "verifier-key-01",
        "host_id": evidence.host_id,
        "challenge_id": evidence.challenge_id,
        "nonce_sha256": hashlib.sha256(bytes(range(32))).hexdigest(),
        "manifest_sha256": evidence.manifest_sha256,
        "policy_sha256": evidence.policy_sha256,
        "decision": decision,
        "issued_at": "2026-12-05T00:01:00Z",
        "expires_at": "2026-12-05T00:02:00Z",
        "claims": claims,
        "signature": {
            "algorithm": "Ed25519",
            "value": base64.urlsafe_b64encode(b"S" * 64).decode("ascii").rstrip("="),
        },
    }


def test_parses_challenge_and_hashes_canonical_nonce() -> None:
    challenge = _challenge()

    assert challenge.host_id == "host-prod-01"
    assert challenge.required_claims == REQUIRED_HOST_CLAIMS
    assert challenge.nonce_sha256 == hashlib.sha256(bytes(range(32))).hexdigest()


def test_rejects_duplicate_json_keys() -> None:
    with pytest.raises(HostAttestationContractError, match="duplicate"):
        parse_host_attestation_challenge(
            '{"schema":"first","schema":"second"}'
        )


def test_rejects_oversized_challenge() -> None:
    with pytest.raises(HostAttestationContractError, match="byte limit"):
        parse_host_attestation_challenge(b" " * 8_193)


def test_rejects_noncanonical_or_short_nonce() -> None:
    payload = _challenge_payload()
    payload["nonce"] = base64.urlsafe_b64encode(b"short").decode("ascii").rstrip("=")

    with pytest.raises(HostAttestationContractError, match="nonce"):
        parse_host_attestation_challenge(json.dumps(payload))


def test_rejects_expiry_before_issue_time() -> None:
    payload = _challenge_payload()
    payload["expires_at"] = "2026-12-04T23:59:59Z"

    with pytest.raises(HostAttestationContractError, match="expiry"):
        parse_host_attestation_challenge(json.dumps(payload))


def test_accepts_fractional_utc_timestamp() -> None:
    payload = _challenge_payload()
    payload["issued_at"] = "2026-12-05T00:00:00.123456Z"
    payload["expires_at"] = "2026-12-05T00:05:00.654321Z"

    challenge = parse_host_attestation_challenge(json.dumps(payload))

    assert challenge.issued_at == payload["issued_at"]
    assert challenge.expires_at == payload["expires_at"]


def test_rejects_impossible_calendar_timestamp() -> None:
    payload = _challenge_payload()
    payload["issued_at"] = "2026-02-30T00:00:00Z"
    payload["expires_at"] = "2026-03-01T00:00:00Z"

    with pytest.raises(HostAttestationContractError, match="valid UTC timestamp"):
        parse_host_attestation_challenge(json.dumps(payload))


def test_rejects_non_utc_timestamp_offset() -> None:
    payload = _challenge_payload()
    payload["issued_at"] = "2026-12-05T00:00:00+00:00"

    with pytest.raises(HostAttestationContractError, match="format"):
        parse_host_attestation_challenge(json.dumps(payload))


def test_rejects_unknown_or_reordered_mandatory_claims() -> None:
    payload = _challenge_payload()
    payload["required_claims"] = list(reversed(REQUIRED_HOST_CLAIMS))

    with pytest.raises(HostAttestationContractError, match="policy order"):
        parse_host_attestation_challenge(json.dumps(payload))


def test_rejects_excessive_json_nesting() -> None:
    payload = _challenge_payload()
    nested: object = "too deep"
    for _ in range(20):
        nested = [nested]
    payload["extra"] = nested

    with pytest.raises(HostAttestationContractError, match="complexity"):
        parse_host_attestation_challenge(json.dumps(payload))


def test_rejects_non_finite_json_numbers() -> None:
    raw = json.dumps(_challenge_payload())
    raw = raw.replace(
        '"verifier_id"',
        '"overflow":1e500,"verifier_id"',
        1,
    )

    with pytest.raises(HostAttestationContractError, match="non-finite"):
        parse_host_attestation_challenge(raw)


def test_parses_evidence_and_binds_all_required_host_claims() -> None:
    challenge = _challenge()
    payload = _evidence_payload(challenge)
    evidence = parse_host_attestation_evidence(json.dumps(payload), challenge=challenge)

    assert set(evidence.claim_map) == set(REQUIRED_HOST_CLAIMS)
    assert len(evidence.artifacts) >= 14
    assert evidence.manifest_sha256 == payload["manifest_sha256"]


@pytest.mark.parametrize("field", ["host_id", "challenge_id", "nonce", "policy_sha256"])
def test_rejects_evidence_not_bound_to_challenge(field: str) -> None:
    challenge = _challenge()
    payload = _evidence_payload(challenge)
    if field == "host_id":
        payload[field] = "host-other"
    elif field == "challenge_id":
        payload[field] = _uuid(999)
    elif field == "nonce":
        payload[field] = base64.urlsafe_b64encode(b"N" * 32).decode("ascii").rstrip("=")
    else:
        payload[field] = hashlib.sha256(b"other policy").hexdigest()
    payload["manifest_sha256"] = calculate_manifest_sha256(payload)

    with pytest.raises(HostAttestationContractError, match="challenge"):
        parse_host_attestation_evidence(json.dumps(payload), challenge=challenge)


def test_rejects_evidence_manifest_digest_mismatch() -> None:
    challenge = _challenge()
    payload = _evidence_payload(challenge)
    claims = payload["claims"]
    assert isinstance(claims, list)
    claims[0]["artifact_ids"][0] = _uuid(999)

    with pytest.raises(HostAttestationContractError, match="manifest digest"):
        parse_host_attestation_evidence(json.dumps(payload), challenge=challenge)


def test_rejects_duplicate_artifact_ids() -> None:
    challenge = _challenge()
    payload = _evidence_payload(challenge)
    artifacts = payload["artifacts"]
    assert isinstance(artifacts, list)
    artifacts[1]["artifact_id"] = artifacts[0]["artifact_id"]
    payload["manifest_sha256"] = calculate_manifest_sha256(payload)

    with pytest.raises(HostAttestationContractError, match="unique"):
        parse_host_attestation_evidence(json.dumps(payload), challenge=challenge)


def test_rejects_claim_missing_required_evidence_kind() -> None:
    challenge = _challenge()
    payload = _evidence_payload(challenge)
    artifacts = payload["artifacts"]
    assert isinstance(artifacts, list)
    for item in artifacts:
        if item["kind"] == "network_egress_probe":
            item["kind"] = "network_policy_snapshot"
            break
    payload["manifest_sha256"] = calculate_manifest_sha256(payload)

    with pytest.raises(HostAttestationContractError, match="required evidence kind"):
        parse_host_attestation_evidence(json.dumps(payload), challenge=challenge)


def test_rejects_self_asserted_claim_status_in_evidence() -> None:
    challenge = _challenge()
    payload = _evidence_payload(challenge)
    claims = payload["claims"]
    assert isinstance(claims, list)
    claims[0]["status"] = "pass"
    payload["manifest_sha256"] = calculate_manifest_sha256(payload)

    with pytest.raises(HostAttestationContractError, match="unsupported fields"):
        parse_host_attestation_evidence(json.dumps(payload), challenge=challenge)


def test_rejects_unreferenced_artifacts() -> None:
    challenge = _challenge()
    payload = _evidence_payload(challenge)
    artifacts = payload["artifacts"]
    assert isinstance(artifacts, list)
    artifacts.append(
        {
            "artifact_id": _uuid(500),
            "kind": "host_binary_measurement",
            "sha256": hashlib.sha256(b"orphan").hexdigest(),
            "byte_length": 32,
        }
    )
    payload["manifest_sha256"] = calculate_manifest_sha256(payload)

    with pytest.raises(HostAttestationContractError, match="no claim or TPM"):
        parse_host_attestation_evidence(json.dumps(payload), challenge=challenge)


def test_rejects_total_artifact_bytes_over_limit() -> None:
    challenge = _challenge()
    payload = _evidence_payload(challenge)
    artifacts = payload["artifacts"]
    assert isinstance(artifacts, list)
    for item in artifacts[:5]:
        item["byte_length"] = 30_000_000
    payload["manifest_sha256"] = calculate_manifest_sha256(payload)

    with pytest.raises(HostAttestationContractError, match="Total referenced"):
        parse_host_attestation_evidence(json.dumps(payload), challenge=challenge)


def test_parses_result_but_never_claims_signature_verified() -> None:
    challenge = _challenge()
    evidence = _evidence(challenge)
    payload = _result_payload(evidence)
    result = parse_host_attestation_result(json.dumps(payload))

    assert result.decision == "approved"
    assert result.cryptographically_verified is False
    assert len(result.signature.decoded_bytes) == 64
    assert result.signed_payload


def test_rejects_signature_wrong_algorithm_or_length() -> None:
    evidence = _evidence()
    payload = _result_payload(evidence)
    payload["signature"]["algorithm"] = "RS256"

    with pytest.raises(HostAttestationContractError, match="Ed25519"):
        parse_host_attestation_result(json.dumps(payload))

    payload = _result_payload(evidence)
    payload["signature"]["value"] = "short"
    with pytest.raises(HostAttestationContractError, match="signature"):
        parse_host_attestation_result(json.dumps(payload))


def test_rejects_overall_decision_conflicting_with_claim_status() -> None:
    evidence = _evidence()
    payload = _result_payload(evidence, status="unknown")
    payload["decision"] = "approved"

    with pytest.raises(HostAttestationContractError, match="conflicts"):
        parse_host_attestation_result(json.dumps(payload))


def test_unknown_claims_must_produce_indeterminate_decision() -> None:
    evidence = _evidence()
    payload = _result_payload(evidence, status="unknown")
    result = parse_host_attestation_result(json.dumps(payload))

    assert result.decision == "indeterminate"


def test_validates_host_challenge_manifest_and_claim_digest_binding() -> None:
    challenge = _challenge()
    evidence = _evidence(challenge)
    result = parse_host_attestation_result(json.dumps(_result_payload(evidence)))

    validate_attestation_binding(
        challenge=challenge,
        evidence=evidence,
        result=result,
    )


def test_rejects_result_expiring_after_challenge() -> None:
    challenge = _challenge()
    evidence = _evidence(challenge)
    payload = _result_payload(evidence)
    payload["expires_at"] = "2026-12-05T00:06:00Z"
    result = parse_host_attestation_result(json.dumps(payload))

    with pytest.raises(HostAttestationContractError, match="expiry exceeds"):
        validate_attestation_binding(
            challenge=challenge,
            evidence=evidence,
            result=result,
        )


def test_accepts_result_expiry_equal_to_challenge_deadline() -> None:
    challenge = _challenge()
    evidence = _evidence(challenge)
    payload = _result_payload(evidence)
    payload["expires_at"] = challenge.expires_at
    result = parse_host_attestation_result(json.dumps(payload))

    validate_attestation_binding(
        challenge=challenge,
        evidence=evidence,
        result=result,
    )


def test_rejects_result_from_unexpected_verifier() -> None:
    challenge = _challenge()
    evidence = _evidence(challenge)
    payload = _result_payload(evidence)
    payload["verifier_id"] = "untrusted-verifier"
    result = parse_host_attestation_result(json.dumps(payload))

    with pytest.raises(HostAttestationContractError, match="not bound"):
        validate_attestation_binding(
            challenge=challenge,
            evidence=evidence,
            result=result,
        )


def test_rejects_result_issued_outside_challenge_window() -> None:
    challenge = _challenge()
    evidence = _evidence(challenge)
    payload = _result_payload(evidence)
    payload["issued_at"] = "2026-12-05T00:06:00Z"
    payload["expires_at"] = "2026-12-05T00:07:00Z"
    result = parse_host_attestation_result(json.dumps(payload))

    with pytest.raises(HostAttestationContractError, match="challenge validity"):
        validate_attestation_binding(
            challenge=challenge,
            evidence=evidence,
            result=result,
        )


def test_rejects_result_bound_to_another_host_or_manifest() -> None:
    challenge = _challenge()
    evidence = _evidence(challenge)
    payload = _result_payload(evidence)
    payload["host_id"] = "host-other"
    result = parse_host_attestation_result(json.dumps(payload))

    with pytest.raises(HostAttestationContractError, match="not bound"):
        validate_attestation_binding(
            challenge=challenge,
            evidence=evidence,
            result=result,
        )


def test_rejects_result_with_claim_digest_not_in_evidence() -> None:
    challenge = _challenge()
    evidence = _evidence(challenge)
    payload = _result_payload(evidence)
    payload["claims"][0]["evidence_sha256s"][0] = hashlib.sha256(b"unrelated").hexdigest()
    result = parse_host_attestation_result(json.dumps(payload))

    with pytest.raises(HostAttestationContractError, match="digests"):
        validate_attestation_binding(
            challenge=challenge,
            evidence=evidence,
            result=result,
        )

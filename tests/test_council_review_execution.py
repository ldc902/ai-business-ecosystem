from __future__ import annotations

import hashlib
import json
import tempfile
import uuid
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from ai_company.council_review_execution import (
    CouncilExecutionReceiptError,
    CouncilExecutionReceiptSignatureStore,
    CouncilExecutionReceiptSigner,
    CouncilExecutionReceiptVerifier,
)
from ai_company.council_review_ledger import CouncilReviewLedger
from ai_company.openai_responses_adapter import ProviderExecutionReceipt
from ai_company.provider_dispatch import ProviderDispatchPolicyLedger


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _utc(value: datetime) -> str:
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")


class _Ledger(CouncilReviewLedger):
    def __init__(self, assignment: dict, review_round: dict) -> None:
        self.assignment = assignment
        self.review_round = review_round
        self.receipts: dict[str, dict] = {}

    def get_assignment(self, assignment_id: str) -> dict:
        assert assignment_id == self.assignment["assignment_id"]
        return dict(self.assignment)

    def get_round(self, round_id: str) -> dict:
        assert round_id == self.review_round["round_id"]
        return dict(self.review_round)

    def get_receipt(self, receipt_id: str) -> dict:
        if receipt_id not in self.receipts:
            from ai_company.council_review_ledger import CouncilReviewNotFound
            raise CouncilReviewNotFound("missing")
        return dict(self.receipts[receipt_id])

    def record_execution_receipt(self, receipt, *, recorded_by: str) -> dict:
        self.receipts[receipt.receipt_id] = {
            "receipt_id": receipt.receipt_id,
            "round_id": receipt.round_id,
            "assignment_id": receipt.assignment_id,
            "envelope_sha256": receipt.envelope_sha256,
            "task_input_sha256": receipt.task_input_sha256,
            "provider_id": receipt.provider_id,
            "model_id": receipt.model_id,
            "adapter_version": receipt.adapter_version,
            "receipt_sha256": receipt.receipt_sha256,
            "output_sha256": receipt.output_sha256,
            "runtime_sha256": receipt.runtime_sha256,
            "issued_at": receipt.issued_at,
            "verification_status": None,
        }

    def record_receipt_verification(self, receipt_id: str, **kwargs) -> dict:
        self.receipts[receipt_id].update({
            "verification_status": kwargs["verification_status"],
            "verifier_version": kwargs["verifier_version"],
            "verification_evidence_sha256": kwargs["evidence_sha256"],
            "verified_by": kwargs["verified_by"],
            "verified_at": kwargs.get("verified_at") or _utc(_now()),
        })

class _Policies(ProviderDispatchPolicyLedger):
    def __init__(self, reservation: dict) -> None:
        self.reservation = reservation

    def get_reservation(self, reservation_id: str) -> dict:
        assert reservation_id == self.reservation["reservation_id"]
        return dict(self.reservation)

    def has_valid_pricing_binding(self, reservation_id: str) -> bool:
        return reservation_id == self.reservation["reservation_id"]


def _fixtures(tmp_path):
    now = _now()
    round_id = str(uuid.uuid4())
    assignment_id = str(uuid.uuid4())
    run_id = str(uuid.uuid4())
    correlation_id = str(uuid.uuid4())
    reservation_id = str(uuid.uuid4())
    envelope_sha = hashlib.sha256(b"envelope").hexdigest()
    task_contract_sha = hashlib.sha256(b"task-contract").hexdigest()
    task_input_sha = hashlib.sha256(b"task-packet").hexdigest()
    model_input_sha = hashlib.sha256(b"model-input").hexdigest()
    head_sha = "a" * 40
    assignment = {
        "assignment_id": assignment_id,
        "round_id": round_id,
        "role": "architect",
        "agent_id": "architect",
        "credential_id": "credential-architect-1",
        "run_id": run_id,
        "correlation_id": correlation_id,
        "registry_version": 3,
        "provider_id": "openai",
        "model_id": "gpt-4o-mini",
        "adapter_version": "openai-adapter-v1",
        "task_contract_sha256": task_contract_sha,
        "task_input_sha256": task_input_sha,
        "assigned_at": _utc(now - timedelta(minutes=2)),
        "expires_at": _utc(now + timedelta(minutes=20)),
    }
    review_round = {
        "round_id": round_id,
        "envelope_sha256": envelope_sha,
        "envelope": {"source": {"head_sha": head_sha}},
    }
    execution = ProviderExecutionReceipt(
        reservation_id=reservation_id,
        provider_name="openai",
        model_name="gpt-4o-mini",
        response_id="resp_123456789",
        output_text="private model output must not be persisted",
        input_tokens=20,
        output_tokens=10,
        cached_input_tokens=2,
        cache_write_30m_tokens=0,
        cache_write_12h_tokens=0,
        actual_cost_vnd_minor=42,
        budget_status="settled",
        metering_pending=False,
    )
    reservation = {
        "reservation_id": reservation_id,
        "status": "settled",
        "provider_attempt_started": True,
        "credential_issued": True,
        "data_classification": "public_business_information",
        "requested_input_tokens": 100,
        "requested_output_tokens": 100,
        "estimated_cost_vnd_minor": 100,
        "provider_name": "openai",
        "model_name": "gpt-4o-mini",
        "agent_id": "architect",
        "run_id": run_id,
        "correlation_id": correlation_id,
        "agent_registry_version": 3,
        "agent_role": "architect",
        "adapter_version": "openai-adapter-v1",
        "source_sha": head_sha,
        "task_contract_sha256": task_contract_sha,
        "model_input_sha256": model_input_sha,
        "provider_response_id": execution.response_id,
        "actual_input_tokens": 20,
        "actual_output_tokens": 10,
        "actual_cost_vnd_minor": 42,
        "provider_usage_input_tokens": 20,
        "provider_usage_output_tokens": 10,
        "provider_usage_cached_input_tokens": 2,
        "provider_usage_cache_write_30m_tokens": 0,
        "provider_usage_cache_write_12h_tokens": 0,
    }
    ledger = _Ledger(assignment, review_round)
    policies = _Policies(reservation)
    store = CouncilExecutionReceiptSignatureStore(str(tmp_path / "receipt-signatures.sqlite3"))
    private_key = Ed25519PrivateKey.generate()
    signer = CouncilExecutionReceiptSigner(key_id="test-key-1", private_key=private_key)
    verifier = CouncilExecutionReceiptVerifier(
        ledger=ledger,
        policies=policies,
        signature_store=store,
        public_keys={"test-key-1": private_key.public_key()},
    )
    return ledger, policies, store, signer, verifier, assignment, execution


def test_signed_provider_receipt_verifies_and_is_durably_recorded(tmp_path):
    ledger, policies, store, signer, verifier, assignment, execution = _fixtures(tmp_path)
    signed = signer.issue(
        ledger=ledger,
        policies=policies,
        assignment_id=assignment["assignment_id"],
        execution=execution,
    )

    result = verifier.verify_and_record(signed)

    assert result["verification_status"] == "verified"
    assert result["provider_id"] == "openai"
    assert result["output_sha256"] == hashlib.sha256(execution.output_text.encode()).hexdigest()
    stored = store.get(result["receipt_id"])
    assert stored is not None
    assert stored["evidence_sha256"] == signed.evidence_sha256
    assert execution.output_text not in stored["signed_document_json"]


def test_signed_receipt_verification_is_idempotent_for_the_same_evidence(tmp_path):
    ledger, policies, store, signer, verifier, assignment, execution = _fixtures(tmp_path)
    signed = signer.issue(
        ledger=ledger,
        policies=policies,
        assignment_id=assignment["assignment_id"],
        execution=execution,
    )

    first = verifier.verify_and_record(signed)
    second = verifier.verify_and_record(signed)

    assert first["receipt_id"] == second["receipt_id"]
    assert second["verification_status"] == "verified"


def test_tampered_signature_is_rejected_before_persistence(tmp_path):
    ledger, policies, store, signer, verifier, assignment, execution = _fixtures(tmp_path)
    signed = signer.issue(
        ledger=ledger,
        policies=policies,
        assignment_id=assignment["assignment_id"],
        execution=execution,
    )
    tampered = replace(signed, signature="A" * 86)

    with pytest.raises(CouncilExecutionReceiptError, match="signature is invalid"):
        verifier.verify_and_record(tampered)

    assert store.get(signed.payload["receipt_id"]) is None
    assert ledger.receipts == {}


def test_receipt_is_rejected_when_the_settled_reservation_changes(tmp_path):
    ledger, policies, store, signer, verifier, assignment, execution = _fixtures(tmp_path)
    signed = signer.issue(
        ledger=ledger,
        policies=policies,
        assignment_id=assignment["assignment_id"],
        execution=execution,
    )
    policies.reservation["actual_cost_vnd_minor"] = 43

    with pytest.raises(CouncilExecutionReceiptError, match="reservation mismatch"):
        verifier.verify_and_record(signed)

    assert ledger.receipts == {}


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("credential_issued", False, "one-time credentialed provider attempt"),
        ("provider_attempt_started", False, "one-time credentialed provider attempt"),
        ("data_classification", "confidential", "one-time credentialed provider attempt"),
        ("requested_output_tokens", 9, "exceeded the immutable owner-approved reservation ceilings"),
        ("estimated_cost_vnd_minor", 41, "exceeded the immutable owner-approved reservation ceilings"),
    ],
)
def test_verifier_rechecks_provider_attempt_and_approved_ceilings(
    tmp_path, field, value, message
):
    ledger, policies, store, signer, verifier, assignment, execution = _fixtures(tmp_path)
    signed = signer.issue(
        ledger=ledger,
        policies=policies,
        assignment_id=assignment["assignment_id"],
        execution=execution,
    )
    policies.reservation[field] = value

    with pytest.raises(CouncilExecutionReceiptError, match=message):
        verifier.verify_and_record(signed)

    assert ledger.receipts == {}
    assert store.get(signed.payload["receipt_id"]) is None


def test_receipt_is_rejected_after_assignment_binding_changes(tmp_path):
    ledger, policies, store, signer, verifier, assignment, execution = _fixtures(tmp_path)
    signed = signer.issue(
        ledger=ledger,
        policies=policies,
        assignment_id=assignment["assignment_id"],
        execution=execution,
    )
    ledger.assignment["task_input_sha256"] = hashlib.sha256(b"changed packet").hexdigest()

    with pytest.raises(CouncilExecutionReceiptError, match="immutable assignment"):
        verifier.verify_and_record(signed)


def test_signer_rejects_unsettled_or_unpriced_provider_execution(tmp_path):
    ledger, policies, store, signer, verifier, assignment, execution = _fixtures(tmp_path)
    unsettled = replace(execution, budget_status="reserved", metering_pending=True)

    with pytest.raises(CouncilExecutionReceiptError, match="fully metered and settled"):
        signer.issue(
            ledger=ledger,
            policies=policies,
            assignment_id=assignment["assignment_id"],
            execution=unsettled,
        )

    policies.has_valid_pricing_binding = lambda _reservation_id: False
    with pytest.raises(CouncilExecutionReceiptError, match="Owner-confirmed immutable provider pricing"):
        signer.issue(
            ledger=ledger,
            policies=policies,
            assignment_id=assignment["assignment_id"],
            execution=execution,
        )


def test_wrong_signing_key_is_rejected(tmp_path):
    ledger, policies, store, signer, verifier, assignment, execution = _fixtures(tmp_path)
    signed = signer.issue(
        ledger=ledger,
        policies=policies,
        assignment_id=assignment["assignment_id"],
        execution=execution,
    )
    other = Ed25519PrivateKey.generate()
    wrong_verifier = CouncilExecutionReceiptVerifier(
        ledger=ledger,
        policies=policies,
        signature_store=store,
        public_keys={"test-key-1": other.public_key()},
    )

    with pytest.raises(CouncilExecutionReceiptError, match="signature is invalid"):
        wrong_verifier.verify_and_record(signed)


def test_signed_receipt_parser_rejects_unknown_or_missing_fields(tmp_path):
    ledger, policies, store, signer, verifier, assignment, execution = _fixtures(tmp_path)
    signed = signer.issue(
        ledger=ledger,
        policies=policies,
        assignment_id=assignment["assignment_id"],
        execution=execution,
    )
    document = signed.to_dict()
    document["unexpected"] = "not allowed"

    from ai_company.council_review_execution import SignedCouncilExecutionReceipt
    with pytest.raises(CouncilExecutionReceiptError, match="unsupported shape"):
        SignedCouncilExecutionReceipt.from_dict(document)

from __future__ import annotations

import base64
import hashlib
import json
import re
import sqlite3
import uuid
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from .council_review_ledger import (
    CouncilExecutionReceipt,
    CouncilReviewConflict,
    CouncilReviewLedger,
    CouncilReviewLedgerError,
    CouncilReviewNotFound,
)
from .openai_responses_adapter import ProviderExecutionReceipt
from .provider_dispatch import ProviderDispatchPolicyError, ProviderDispatchPolicyLedger


_RECEIPT_NAMESPACE = uuid.UUID("d4b7a9a2-b6e1-4a18-9d10-22c4e89c4b17")
_KEY_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)
_RESPONSE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{7,199}$")
_MAX_SIGNED_RECEIPT_BYTES = 16_384
_VERIFIER_VERSION = "council-ed25519-receipt-v1"


class CouncilExecutionReceiptError(ValueError):
    """A provider execution receipt is malformed, untrusted or out of scope."""


def _canonical(value: Mapping[str, Any]) -> bytes:
    try:
        encoded = json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8", "strict")
    except (TypeError, ValueError, UnicodeEncodeError):
        raise CouncilExecutionReceiptError("Receipt content is not canonical JSON data.") from None
    if len(encoded) > _MAX_SIGNED_RECEIPT_BYTES:
        raise CouncilExecutionReceiptError("Signed execution receipt exceeds its byte limit.")
    return encoded


def _digest(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        raise CouncilExecutionReceiptError(f"{field} must be a lowercase SHA-256 digest.")
    return value


def _uuid(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _UUID_RE.fullmatch(value):
        raise CouncilExecutionReceiptError(f"{field} must be a canonical UUID.")
    return value


def _timestamp(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value or len(value) > 40:
        raise CouncilExecutionReceiptError(f"{field} must be a bounded UTC timestamp.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise CouncilExecutionReceiptError(f"{field} must be a valid UTC timestamp.") from None
    if parsed.tzinfo is None or parsed.utcoffset() is None or parsed.utcoffset().total_seconds() != 0:
        raise CouncilExecutionReceiptError(f"{field} must use UTC.")
    return parsed.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _url_b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _url_b64decode(value: Any) -> bytes:
    if not isinstance(value, str) or not re.fullmatch(r"^[A-Za-z0-9_-]{86}$", value):
        raise CouncilExecutionReceiptError("Ed25519 signature encoding is malformed.")
    try:
        decoded = base64.urlsafe_b64decode(value + "==")
    except (ValueError, base64.binascii.Error):
        raise CouncilExecutionReceiptError("Ed25519 signature encoding is malformed.") from None
    if len(decoded) != 64:
        raise CouncilExecutionReceiptError("Ed25519 signature must contain exactly 64 bytes.")
    return decoded


@dataclass(frozen=True, slots=True)
class SignedCouncilExecutionReceipt:
    """Canonical signed metadata for one settled provider execution; never contains model output."""

    key_id: str
    payload_json: str
    signature: str

    def __post_init__(self) -> None:
        if not isinstance(self.key_id, str) or not _KEY_ID_RE.fullmatch(self.key_id):
            raise CouncilExecutionReceiptError("Receipt signing key ID is malformed.")
        if not isinstance(self.payload_json, str):
            raise CouncilExecutionReceiptError("Receipt payload must be canonical JSON text.")
        raw = self.payload_json.encode("utf-8", "strict")
        if not raw or len(raw) > _MAX_SIGNED_RECEIPT_BYTES:
            raise CouncilExecutionReceiptError("Receipt payload is empty or oversized.")
        try:
            payload = json.loads(raw.decode("utf-8", "strict"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise CouncilExecutionReceiptError("Receipt payload is not valid UTF-8 JSON.") from None
        if not isinstance(payload, dict) or _canonical(payload) != raw:
            raise CouncilExecutionReceiptError("Receipt payload is not canonical JSON.")
        _url_b64decode(self.signature)

    @property
    def payload(self) -> dict[str, Any]:
        return json.loads(self.payload_json)

    def signed_document(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "key_id": self.key_id,
            "payload": self.payload,
            "signature": self.signature,
        }

    @property
    def evidence_sha256(self) -> str:
        return hashlib.sha256(_canonical(self.signed_document())).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        return self.signed_document()

    @classmethod
    def from_dict(cls, value: Any) -> SignedCouncilExecutionReceipt:
        if not isinstance(value, dict) or set(value) != {"schema_version", "key_id", "payload", "signature"}:
            raise CouncilExecutionReceiptError("Signed receipt envelope has an unsupported shape.")
        if value.get("schema_version") != 1 or not isinstance(value.get("payload"), dict):
            raise CouncilExecutionReceiptError("Signed receipt envelope version or payload is invalid.")
        payload_json = _canonical(value["payload"]).decode("utf-8")
        return cls(
            key_id=value["key_id"],
            payload_json=payload_json,
            signature=value["signature"],
        )


def _assignment_bindings(
    *,
    assignment: Mapping[str, Any],
    review_round: Mapping[str, Any],
    reservation: Mapping[str, Any],
) -> None:
    envelope = review_round.get("envelope")
    if not isinstance(envelope, dict):
        raise CouncilExecutionReceiptError("The stored review envelope is unavailable.")
    source = envelope.get("source")
    if not isinstance(source, dict):
        raise CouncilExecutionReceiptError("The stored review source binding is malformed.")

    pairs = (
        ("round_id", assignment.get("round_id"), review_round.get("round_id")),
        ("agent_id", assignment.get("agent_id"), reservation.get("agent_id")),
        ("run_id", assignment.get("run_id"), reservation.get("run_id")),
        ("correlation_id", assignment.get("correlation_id"), reservation.get("correlation_id")),
        ("registry_version", assignment.get("registry_version"), reservation.get("agent_registry_version")),
        ("provider_id", assignment.get("provider_id"), reservation.get("provider_name")),
        ("model_id", assignment.get("model_id"), reservation.get("model_name")),
        ("adapter_version", assignment.get("adapter_version"), reservation.get("adapter_version")),
        ("task_contract_sha256", assignment.get("task_contract_sha256"), reservation.get("task_contract_sha256")),
        ("head_sha", source.get("head_sha"), reservation.get("source_sha")),
    )
    for name, expected, actual in pairs:
        if expected != actual:
            raise CouncilExecutionReceiptError(f"Execution reservation does not match assignment field {name}.")
    if assignment.get("round_id") != review_round.get("round_id"):
        raise CouncilExecutionReceiptError("Assignment belongs to a different review round.")
    if assignment.get("task_input_sha256") is None:
        raise CouncilExecutionReceiptError("Assignment has no immutable task-input digest.")
    if assignment.get("role") not in {"architect", "reviewer", "test_engineer"}:
        raise CouncilExecutionReceiptError("Execution assignment is not a mandatory technical role.")
    if assignment.get("agent_id") != assignment.get("role"):
        raise CouncilExecutionReceiptError("Reviewer identity is not the role-specific built-in identity.")


def _build_payload(
    *,
    assignment: Mapping[str, Any],
    review_round: Mapping[str, Any],
    reservation: Mapping[str, Any],
    execution: ProviderExecutionReceipt,
    runtime_sha256: str | None,
    issued_at: str,
) -> dict[str, Any]:
    _assignment_bindings(
        assignment=assignment,
        review_round=review_round,
        reservation=reservation,
    )
    if reservation.get("status") != "settled":
        raise CouncilExecutionReceiptError("Only a fully settled provider reservation can prove reviewer execution.")
    if execution.budget_status != "settled" or execution.metering_pending is not False:
        raise CouncilExecutionReceiptError("Provider execution receipt is not fully metered and settled.")
    if execution.reservation_id != reservation.get("reservation_id"):
        raise CouncilExecutionReceiptError("Provider result belongs to a different reservation.")
    if (
        execution.provider_name != reservation.get("provider_name")
        or execution.model_name != reservation.get("model_name")
        or execution.response_id != reservation.get("provider_response_id")
    ):
        raise CouncilExecutionReceiptError("Provider response identity does not match the reservation.")
    if (
        reservation.get("actual_input_tokens") != execution.input_tokens
        or reservation.get("actual_output_tokens") != execution.output_tokens
        or reservation.get("actual_cost_vnd_minor") != execution.actual_cost_vnd_minor
    ):
        raise CouncilExecutionReceiptError("Settled usage does not match the provider response.")
    if (
        reservation.get("provider_usage_input_tokens") != execution.input_tokens
        or reservation.get("provider_usage_output_tokens") != execution.output_tokens
        or reservation.get("provider_usage_cached_input_tokens") != execution.cached_input_tokens
        or reservation.get("provider_usage_cache_write_30m_tokens") != execution.cache_write_30m_tokens
        or reservation.get("provider_usage_cache_write_12h_tokens") != execution.cache_write_12h_tokens
    ):
        raise CouncilExecutionReceiptError("Immutable provider usage metadata does not match the reservation.")
    if not isinstance(execution.output_text, str) or not execution.output_text or len(execution.output_text.encode("utf-8")) > 64_000:
        raise CouncilExecutionReceiptError("Provider output is empty or exceeds the bounded result size.")
    if isinstance(execution.input_tokens, bool) or not isinstance(execution.input_tokens, int) or execution.input_tokens < 0:
        raise CouncilExecutionReceiptError("Provider input token usage is invalid.")
    usage_limits = {
        "input_tokens": (execution.input_tokens, 1_000_000),
        "output_tokens": (execution.output_tokens, 16_384),
        "cached_input_tokens": (execution.cached_input_tokens, 1_000_000),
        "cache_write_30m_tokens": (execution.cache_write_30m_tokens, 1_000_000),
        "cache_write_12h_tokens": (execution.cache_write_12h_tokens, 1_000_000),
    }
    for name, (value, maximum) in usage_limits.items():
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= maximum:
            raise CouncilExecutionReceiptError(f"Provider {name} usage is invalid.")
    if (
        execution.cached_input_tokens
        + execution.cache_write_30m_tokens
        + execution.cache_write_12h_tokens
        > execution.input_tokens
    ):
        raise CouncilExecutionReceiptError("Cached and cache-write token usage exceeds total input tokens.")
    if isinstance(execution.actual_cost_vnd_minor, bool) or not isinstance(execution.actual_cost_vnd_minor, int) or execution.actual_cost_vnd_minor < 0:
        raise CouncilExecutionReceiptError("Settled provider cost is invalid.")
    if (
        reservation.get("provider_attempt_started") is not True
        or reservation.get("credential_issued") is not True
        or reservation.get("data_classification") != "public_business_information"
    ):
        raise CouncilExecutionReceiptError(
            "The settled reservation does not prove a one-time credentialed provider attempt on public data."
        )
    if (
        execution.input_tokens > reservation.get("requested_input_tokens", -1)
        or execution.output_tokens > reservation.get("requested_output_tokens", -1)
        or execution.actual_cost_vnd_minor > reservation.get("estimated_cost_vnd_minor", -1)
    ):
        raise CouncilExecutionReceiptError("Actual provider usage or cost exceeded the owner-approved reservation.")
    if runtime_sha256 is not None:
        _digest(runtime_sha256, "runtime_sha256")
    if reservation.get("provider_name") == "ollama_local":
        raise CouncilExecutionReceiptError("Local inference requires its separate runtime-attestation path.")
    _uuid(reservation.get("reservation_id"), "reservation_id")
    issued = _timestamp(issued_at, "issued_at")
    now = datetime.now(timezone.utc)
    issued_dt = datetime.fromisoformat(issued.replace("Z", "+00:00"))
    assigned_dt = datetime.fromisoformat(assignment["assigned_at"].replace("Z", "+00:00"))
    expires_dt = datetime.fromisoformat(assignment["expires_at"].replace("Z", "+00:00"))
    if issued_dt < assigned_dt or issued_dt >= expires_dt or issued_dt > now:
        raise CouncilExecutionReceiptError("Receipt timestamp is outside the active assignment window.")

    receipt_seed = "|".join(
        (
            assignment["round_id"],
            assignment["assignment_id"],
            reservation["reservation_id"],
            execution.response_id,
        )
    )
    receipt_id = str(uuid.uuid5(_RECEIPT_NAMESPACE, receipt_seed))
    output_sha256 = hashlib.sha256(execution.output_text.encode("utf-8")).hexdigest()
    return {
        "schema_version": 1,
        "receipt_id": receipt_id,
        "round_id": assignment["round_id"],
        "assignment_id": assignment["assignment_id"],
        "envelope_sha256": review_round["envelope_sha256"],
        "task_input_sha256": assignment["task_input_sha256"],
        "task_contract_sha256": assignment["task_contract_sha256"],
        "model_input_sha256": reservation["model_input_sha256"],
        "provider_id": assignment["provider_id"],
        "model_id": assignment["model_id"],
        "adapter_version": assignment["adapter_version"],
        "agent_id": assignment["agent_id"],
        "credential_id": assignment["credential_id"],
        "role": assignment["role"],
        "run_id": assignment["run_id"],
        "correlation_id": assignment["correlation_id"],
        "registry_version": assignment["registry_version"],
        "source_sha": reservation["source_sha"],
        "reservation_id": reservation["reservation_id"],
        "provider_response_id": execution.response_id,
        "output_sha256": output_sha256,
        "runtime_sha256": runtime_sha256,
        "input_tokens": execution.input_tokens,
        "output_tokens": execution.output_tokens,
        "cached_input_tokens": execution.cached_input_tokens,
        "cache_write_30m_tokens": execution.cache_write_30m_tokens,
        "cache_write_12h_tokens": execution.cache_write_12h_tokens,
        "actual_cost_vnd_minor": execution.actual_cost_vnd_minor,
        "currency": "VND",
        "budget_status": "settled",
        "issued_at": issued,
    }


class CouncilExecutionReceiptSigner:
    """Sign exact provider execution evidence using an injected Ed25519 private key."""

    def __init__(self, *, key_id: str, private_key: Ed25519PrivateKey) -> None:
        if not isinstance(key_id, str) or not _KEY_ID_RE.fullmatch(key_id):
            raise ValueError("key_id must be a safe immutable signing-key identifier.")
        if not isinstance(private_key, Ed25519PrivateKey):
            raise TypeError("private_key must be an Ed25519PrivateKey supplied by a trusted signer.")
        self.key_id = key_id
        self._private_key = private_key

    def issue(
        self,
        *,
        ledger: CouncilReviewLedger,
        policies: ProviderDispatchPolicyLedger,
        assignment_id: str,
        execution: ProviderExecutionReceipt,
        runtime_sha256: str | None = None,
        issued_at: str | None = None,
    ) -> SignedCouncilExecutionReceipt:
        if not isinstance(ledger, CouncilReviewLedger):
            raise TypeError("ledger must be a CouncilReviewLedger.")
        if not isinstance(policies, ProviderDispatchPolicyLedger):
            raise TypeError("policies must be a ProviderDispatchPolicyLedger.")
        if not isinstance(execution, ProviderExecutionReceipt):
            raise TypeError("execution must be a ProviderExecutionReceipt.")
        assignment = ledger.get_assignment(assignment_id)
        review_round = ledger.get_round(assignment["round_id"])
        reservation = policies.get_reservation(execution.reservation_id)
        if reservation is None:
            raise CouncilExecutionReceiptError("Settled provider reservation was not found.")
        try:
            pricing_valid = policies.has_valid_pricing_binding(execution.reservation_id)
        except ProviderDispatchPolicyError:
            pricing_valid = False
        if not pricing_valid:
            raise CouncilExecutionReceiptError("Owner-confirmed immutable provider pricing is unavailable.")
        payload = _build_payload(
            assignment=assignment,
            review_round=review_round,
            reservation=reservation,
            execution=execution,
            runtime_sha256=runtime_sha256,
            issued_at=issued_at or datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z"),
        )
        raw = _canonical(payload)
        signature = self._private_key.sign(raw)
        return SignedCouncilExecutionReceipt(
            key_id=self.key_id,
            payload_json=raw.decode("utf-8"),
            signature=_url_b64encode(signature),
        )


class CouncilExecutionReceiptSignatureStore:
    """Append-only persistence for the signed envelope; raw model output is never stored."""

    def __init__(self, database_path: str) -> None:
        if not isinstance(database_path, str) or not database_path.strip():
            raise ValueError("database_path must be a non-empty path.")
        self.database_path = database_path
        Path(database_path).parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS council_execution_receipt_signatures (
                    receipt_id TEXT PRIMARY KEY,
                    key_id TEXT NOT NULL,
                    evidence_sha256 TEXT NOT NULL CHECK(length(evidence_sha256)=64),
                    signed_document_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TRIGGER IF NOT EXISTS council_execution_receipt_signatures_no_update
                BEFORE UPDATE ON council_execution_receipt_signatures
                BEGIN SELECT RAISE(ABORT, 'signed execution receipts are append-only'); END;
                CREATE TRIGGER IF NOT EXISTS council_execution_receipt_signatures_no_delete
                BEFORE DELETE ON council_execution_receipt_signatures
                BEGIN SELECT RAISE(ABORT, 'signed execution receipts are append-only'); END;
                """
            )

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10.0, isolation_level=None)
        connection.row_factory = sqlite3.Row
        return connection

    def record(self, receipt: SignedCouncilExecutionReceipt) -> dict[str, Any]:
        if not isinstance(receipt, SignedCouncilExecutionReceipt):
            raise TypeError("receipt must be a SignedCouncilExecutionReceipt.")
        receipt_id = receipt.payload.get("receipt_id")
        _uuid(receipt_id, "receipt_id")
        document_json = _canonical(receipt.signed_document()).decode("utf-8")
        now = datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")
        with closing(self._connect()) as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM council_execution_receipt_signatures WHERE receipt_id=?",
                (receipt_id,),
            ).fetchone()
            if row is not None:
                if (
                    row["key_id"] != receipt.key_id
                    or row["evidence_sha256"] != receipt.evidence_sha256
                    or row["signed_document_json"] != document_json
                ):
                    raise CouncilExecutionReceiptError("A receipt ID cannot be rebound to different signed evidence.")
                connection.commit()
                return dict(row)
            connection.execute(
                """
                INSERT INTO council_execution_receipt_signatures(
                    receipt_id, key_id, evidence_sha256, signed_document_json, created_at
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (receipt_id, receipt.key_id, receipt.evidence_sha256, document_json, now),
            )
            row = connection.execute(
                "SELECT * FROM council_execution_receipt_signatures WHERE receipt_id=?",
                (receipt_id,),
            ).fetchone()
            connection.commit()
        return dict(row)

    def get(self, receipt_id: str) -> dict[str, Any] | None:
        _uuid(receipt_id, "receipt_id")
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT * FROM council_execution_receipt_signatures WHERE receipt_id=?",
                (receipt_id,),
            ).fetchone()
        return None if row is None else dict(row)


class CouncilExecutionReceiptVerifier:
    """Verify signatures and live settled-usage bindings before a ledger vote can use a receipt."""

    def __init__(
        self,
        *,
        ledger: CouncilReviewLedger,
        policies: ProviderDispatchPolicyLedger,
        signature_store: CouncilExecutionReceiptSignatureStore,
        public_keys: Mapping[str, Ed25519PublicKey],
    ) -> None:
        if not isinstance(ledger, CouncilReviewLedger):
            raise TypeError("ledger must be a CouncilReviewLedger.")
        if not isinstance(policies, ProviderDispatchPolicyLedger):
            raise TypeError("policies must be a ProviderDispatchPolicyLedger.")
        if not isinstance(signature_store, CouncilExecutionReceiptSignatureStore):
            raise TypeError("signature_store must be a CouncilExecutionReceiptSignatureStore.")
        if not isinstance(public_keys, Mapping) or not public_keys:
            raise ValueError("public_keys must be a non-empty trusted key mapping.")
        checked: dict[str, Ed25519PublicKey] = {}
        for key_id, key in public_keys.items():
            if not isinstance(key_id, str) or not _KEY_ID_RE.fullmatch(key_id):
                raise ValueError("public key mapping contains an invalid key ID.")
            if not isinstance(key, Ed25519PublicKey):
                raise TypeError("Every trusted receipt public key must be an Ed25519PublicKey.")
            checked[key_id] = key
        self.ledger = ledger
        self.policies = policies
        self.signature_store = signature_store
        self.public_keys = checked

    def verify_and_record(
        self,
        signed: SignedCouncilExecutionReceipt,
        *,
        verified_by: str = "council-receipt-verifier",
    ) -> dict[str, Any]:
        if not isinstance(signed, SignedCouncilExecutionReceipt):
            raise TypeError("signed must be a SignedCouncilExecutionReceipt.")
        if not isinstance(verified_by, str) or not re.fullmatch(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$", verified_by):
            raise CouncilExecutionReceiptError("verified_by must be a safe audit actor.")
        key = self.public_keys.get(signed.key_id)
        if key is None:
            raise CouncilExecutionReceiptError("Receipt signing key is not trusted.")
        raw = signed.payload_json.encode("utf-8")
        try:
            key.verify(_url_b64decode(signed.signature), raw)
        except InvalidSignature:
            raise CouncilExecutionReceiptError("Ed25519 receipt signature is invalid.") from None

        payload = signed.payload
        expected_fields = {
            "schema_version", "receipt_id", "round_id", "assignment_id", "envelope_sha256",
            "task_input_sha256", "task_contract_sha256", "model_input_sha256", "provider_id",
            "model_id", "adapter_version", "agent_id", "credential_id", "role", "run_id",
            "correlation_id", "registry_version", "source_sha", "reservation_id",
            "provider_response_id", "output_sha256", "runtime_sha256", "input_tokens",
            "output_tokens", "cached_input_tokens", "cache_write_30m_tokens",
            "cache_write_12h_tokens", "actual_cost_vnd_minor", "currency", "budget_status",
            "issued_at",
        }
        if set(payload) != expected_fields or payload.get("schema_version") != 1:
            raise CouncilExecutionReceiptError("Signed receipt payload has an unsupported schema.")
        _uuid(payload["round_id"], "round_id")
        _uuid(payload["assignment_id"], "assignment_id")
        _uuid(payload["run_id"], "run_id")
        _uuid(payload["correlation_id"], "correlation_id")
        _uuid(payload["reservation_id"], "reservation_id")
        _uuid(payload["receipt_id"], "receipt_id")
        for name in ("envelope_sha256", "task_input_sha256", "task_contract_sha256", "model_input_sha256", "output_sha256"):
            _digest(payload[name], name)
        _timestamp(payload["issued_at"], "issued_at")
        if payload["currency"] != "VND" or payload["budget_status"] != "settled":
            raise CouncilExecutionReceiptError("Receipt must prove a settled VND provider execution.")
        if not _RESPONSE_ID_RE.fullmatch(str(payload["provider_response_id"])):
            raise CouncilExecutionReceiptError("Provider response ID is malformed.")
        assignment = self.ledger.get_assignment(payload["assignment_id"])
        review_round = self.ledger.get_round(payload["round_id"])
        if (
            assignment.get("round_id") != payload["round_id"]
            or review_round.get("round_id") != payload["round_id"]
            or review_round.get("envelope_sha256") != payload["envelope_sha256"]
            or assignment.get("task_input_sha256") != payload["task_input_sha256"]
            or assignment.get("task_contract_sha256") != payload["task_contract_sha256"]
            or assignment.get("agent_id") != payload["agent_id"]
            or assignment.get("credential_id") != payload["credential_id"]
            or assignment.get("role") != payload["role"]
            or assignment.get("run_id") != payload["run_id"]
            or assignment.get("correlation_id") != payload["correlation_id"]
            or assignment.get("registry_version") != payload["registry_version"]
            or assignment.get("provider_id") != payload["provider_id"]
            or assignment.get("model_id") != payload["model_id"]
            or assignment.get("adapter_version") != payload["adapter_version"]
        ):
            raise CouncilExecutionReceiptError("Signed execution receipt does not match its immutable assignment.")
        envelope = review_round.get("envelope")
        source = envelope.get("source") if isinstance(envelope, dict) else None
        if not isinstance(source, dict) or source.get("head_sha") != payload["source_sha"]:
            raise CouncilExecutionReceiptError("Signed execution receipt is not bound to the reviewed source SHA.")
        reservation = self.policies.get_reservation(payload["reservation_id"])
        if reservation is None or reservation.get("status") != "settled":
            raise CouncilExecutionReceiptError("The signed receipt has no settled provider reservation.")
        if (
            reservation.get("provider_attempt_started") is not True
            or reservation.get("credential_issued") is not True
            or reservation.get("data_classification") != "public_business_information"
        ):
            raise CouncilExecutionReceiptError(
                "The settled reservation does not prove a one-time credentialed provider attempt on public data."
            )
        requested_input = reservation.get("requested_input_tokens")
        requested_output = reservation.get("requested_output_tokens")
        estimated_cost = reservation.get("estimated_cost_vnd_minor")
        if (
            isinstance(requested_input, bool) or not isinstance(requested_input, int)
            or isinstance(requested_output, bool) or not isinstance(requested_output, int)
            or isinstance(estimated_cost, bool) or not isinstance(estimated_cost, int)
            or payload["input_tokens"] > requested_input
            or payload["output_tokens"] > requested_output
            or payload["actual_cost_vnd_minor"] > estimated_cost
        ):
            raise CouncilExecutionReceiptError(
                "Signed receipt usage or cost exceeded the immutable owner-approved reservation ceilings."
            )
        try:
            pricing_valid = self.policies.has_valid_pricing_binding(payload["reservation_id"])
        except ProviderDispatchPolicyError:
            pricing_valid = False
        if not pricing_valid:
            raise CouncilExecutionReceiptError("The reservation no longer has a valid owner-confirmed price binding.")
        reservation_fields = {
            "run_id": payload["run_id"],
            "correlation_id": payload["correlation_id"],
            "agent_id": payload["agent_id"],
            "agent_registry_version": payload["registry_version"],
            "agent_role": payload["role"],
            "provider_name": payload["provider_id"],
            "model_name": payload["model_id"],
            "adapter_version": payload["adapter_version"],
            "source_sha": payload["source_sha"],
            "task_contract_sha256": payload["task_contract_sha256"],
            "model_input_sha256": payload["model_input_sha256"],
            "provider_response_id": payload["provider_response_id"],
            "actual_input_tokens": payload["input_tokens"],
            "actual_output_tokens": payload["output_tokens"],
            "actual_cost_vnd_minor": payload["actual_cost_vnd_minor"],
            "provider_usage_input_tokens": payload["input_tokens"],
            "provider_usage_output_tokens": payload["output_tokens"],
            "provider_usage_cached_input_tokens": payload["cached_input_tokens"],
            "provider_usage_cache_write_30m_tokens": payload["cache_write_30m_tokens"],
            "provider_usage_cache_write_12h_tokens": payload["cache_write_12h_tokens"],
        }
        for name, expected in reservation_fields.items():
            if reservation.get(name) != expected:
                raise CouncilExecutionReceiptError(f"Settled provider reservation mismatch: {name}.")
        now = datetime.now(timezone.utc)
        assigned_at = datetime.fromisoformat(assignment["assigned_at"].replace("Z", "+00:00"))
        expires_at = datetime.fromisoformat(assignment["expires_at"].replace("Z", "+00:00"))
        issued_at = datetime.fromisoformat(payload["issued_at"].replace("Z", "+00:00"))
        if issued_at < assigned_at or issued_at >= expires_at or issued_at > now:
            raise CouncilExecutionReceiptError("Signed receipt is outside the current assignment window.")
        if payload["runtime_sha256"] is not None:
            _digest(payload["runtime_sha256"], "runtime_sha256")
        if payload["provider_id"] == "ollama_local":
            raise CouncilExecutionReceiptError("Local model receipts require the separate runtime verifier.")
        receipt = CouncilExecutionReceipt(
            receipt_id=payload["receipt_id"],
            assignment_id=payload["assignment_id"],
            round_id=payload["round_id"],
            envelope_sha256=payload["envelope_sha256"],
            task_input_sha256=payload["task_input_sha256"],
            provider_id=payload["provider_id"],
            model_id=payload["model_id"],
            adapter_version=payload["adapter_version"],
            receipt_sha256=signed.evidence_sha256,
            output_sha256=payload["output_sha256"],
            runtime_sha256=payload["runtime_sha256"],
            issued_at=payload["issued_at"],
        )

        # Persist the signed bytes before the derived verification status. If interrupted,
        # the orphan signed document is inert and the verifier can safely resume the same
        # deterministic receipt ID; it never creates a vote or bypasses the ledger's checks.
        self.signature_store.record(signed)
        try:
            existing = self.ledger.get_receipt(receipt.receipt_id)
        except CouncilReviewNotFound:
            existing = None
        if existing is None:
            self.ledger.record_execution_receipt(receipt, recorded_by=verified_by)
            existing = self.ledger.get_receipt(receipt.receipt_id)
        elif any(existing.get(k) != v for k, v in {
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
        }.items()):
            raise CouncilExecutionReceiptError("An existing receipt ID is bound to different evidence.")
        if existing.get("verification_status") == "rejected":
            raise CouncilExecutionReceiptError("A previously rejected receipt cannot be re-verified.")
        if existing.get("verification_status") is None:
            self.ledger.record_receipt_verification(
                receipt.receipt_id,
                verification_status="verified",
                verifier_version=_VERIFIER_VERSION,
                evidence_sha256=signed.evidence_sha256,
                verified_by=verified_by,
            )
        result = self.ledger.get_receipt(receipt.receipt_id)
        if (
            result.get("verification_status") != "verified"
            or result.get("verification_evidence_sha256") != signed.evidence_sha256
        ):
            raise CouncilExecutionReceiptError("Receipt verification did not persist consistently.")
        return result

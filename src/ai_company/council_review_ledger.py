from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import uuid
from collections.abc import Mapping, Sequence
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Iterator, Literal

from .agent_catalog import AGENT_IDS
from .config import ensure_database_directory
from .council_review_envelope import (
    CouncilReviewEnvelope,
    CouncilReviewEnvelopeError,
    canonical_json_bytes,
    normalize_repository_path,
)
from .github_actions_oidc import VerifiedReviewerWorkflowIdentity
from .github_actions_reviewer_run import VerifiedReviewerRunPRBinding
from .council_review_evidence import CouncilReviewEvidenceError, VerifiedCouncilReviewEvidence


_REVIEW_ROLES = frozenset({"architect", "reviewer", "test_engineer"})
_READ_ONLY_SCOPES = frozenset(
    {
        "pull_requests:read",
        "contents:read",
        "checks:read",
        "actions:read",
        "code_scanning:read",
        "deployments:read",
        "commit_statuses:read",
    }
)
_REQUIRED_REVIEW_SCOPES = frozenset(
    {
        "pull_requests:read",
        "contents:read",
        "checks:read",
        "actions:read",
        "code_scanning:read",
        "deployments:read",
    }
)
_VOTE_OUTCOMES = frozenset({"approve", "changes_requested", "blocked"})
_FINDING_SEVERITIES = frozenset({"info", "low", "medium", "high", "critical"})
_INVALIDATION_REASONS = frozenset(
    {
        "source_changed",
        "checks_changed",
        "policy_changed",
        "deployment_changed",
        "reviewer_revoked",
        "execution_receipt_invalidated",
        "administrative",
    }
)
_UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_IDENTIFIER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,191}$")
_ACTOR_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_PROVIDER_RE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_MODEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$")
_ADAPTER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$")
_TIMESTAMP_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})$"
)
_OIDC_RUN_NAMESPACE = uuid.UUID("7b1d74d8-e1f8-4c3d-83b8-1b91fc4d9f18")
_OIDC_CORRELATION_NAMESPACE = uuid.UUID("31b330a5-1e5e-4c0e-84dc-7c30a31e6b8d")
_DECISION_NAMESPACE = uuid.UUID("b41d1e9a-7e54-4f42-83a1-fd5f9c5a3d91")
_MAX_FINAL_DECISION_EVIDENCE_AGE_SECONDS = 300
_MAX_FINDINGS = 50
_MAX_FINDING_TITLE = 200
_MAX_FINDING_DESCRIPTION = 2_000
_MAX_ARTIFACTS = 100
_MAX_EVENT_BYTES = 64 * 1024
_MAX_FINDINGS_BYTES = 64 * 1024


class CouncilReviewLedgerError(RuntimeError):
    """A source-bound council ledger operation failed validation or persistence."""


class CouncilReviewNotFound(CouncilReviewLedgerError):
    """A council review round, assignment or receipt does not exist."""


class CouncilReviewConflict(CouncilReviewLedgerError):
    """An immutable council identity or one-time record already exists."""


class CouncilReviewForbidden(CouncilReviewLedgerError):
    """An authenticated reviewer does not match the immutable assignment."""


def _fail(message: str) -> None:
    raise CouncilReviewLedgerError(message)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _timestamp(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _TIMESTAMP_RE.fullmatch(value):
        _fail(f"{field} must be a strict RFC 3339 timestamp.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (ValueError, TypeError):
        _fail(f"{field} is not a valid timestamp.")
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        _fail(f"{field} must include a UTC offset.")
    return parsed.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _uuid(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _UUID_RE.fullmatch(value):
        _fail(f"{field} must be a canonical lowercase UUID.")
    try:
        if str(uuid.UUID(value)) != value:
            raise ValueError
    except (ValueError, TypeError, AttributeError):
        _fail(f"{field} must be a canonical lowercase UUID.")
    return value


def _sha256(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        _fail(f"{field} must be a lowercase SHA-256 digest.")
    return value


def _text(value: Any, field: str, *, maximum: int = 512) -> str:
    if (
        not isinstance(value, str)
        or not value
        or value != value.strip()
        or len(value) > maximum
        or any(ord(char) < 32 or ord(char) == 127 for char in value)
    ):
        _fail(f"{field} must be bounded, non-empty text without control characters.")
    return value


def _positive_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        _fail(f"{field} must be a positive integer.")
    return value


def _canonical_json(value: Any, field: str, *, maximum: int) -> tuple[str, str]:
    try:
        encoded = canonical_json_bytes(value)
    except CouncilReviewEnvelopeError as exc:
        raise CouncilReviewLedgerError(f"{field} is not canonical JSON: {exc}") from None
    if len(encoded) > maximum:
        _fail(f"{field} exceeds its configured byte limit.")
    return encoded.decode("utf-8"), hashlib.sha256(encoded).hexdigest()


@dataclass(frozen=True, slots=True)
class AuthenticatedReviewerContext:
    """Server-derived identity after credential and registry authentication."""

    agent_id: str
    role: str
    credential_id: str
    run_id: str
    correlation_id: str
    registry_version: int
    provider_id: str
    model_id: str
    adapter_version: str

    def __post_init__(self) -> None:
        if (
            not isinstance(self.agent_id, str)
            or self.agent_id not in AGENT_IDS
            or self.agent_id not in _REVIEW_ROLES
        ):
            _fail("Authenticated reviewer is not a mandatory technical council identity.")
        if not isinstance(self.role, str) or self.role not in _REVIEW_ROLES or self.agent_id != self.role:
            _fail("Authenticated reviewer identity and mandatory role do not match.")
        if not isinstance(self.credential_id, str) or not _IDENTIFIER_RE.fullmatch(self.credential_id):
            _fail("credential_id is malformed.")
        _uuid(self.run_id, "run_id")
        _uuid(self.correlation_id, "correlation_id")
        _positive_int(self.registry_version, "registry_version")
        if not isinstance(self.provider_id, str) or not _PROVIDER_RE.fullmatch(self.provider_id):
            _fail("provider_id is malformed.")
        if not isinstance(self.model_id, str) or not _MODEL_RE.fullmatch(self.model_id):
            _fail("model_id is malformed.")
        if not isinstance(self.adapter_version, str) or not _ADAPTER_RE.fullmatch(self.adapter_version):
            _fail("adapter_version is malformed.")


@dataclass(frozen=True, slots=True)
class CouncilReviewAssignment:
    """Immutable server-created binding between a round and one reviewer execution."""

    assignment_id: str
    round_id: str
    role: str
    agent_id: str
    credential_id: str
    run_id: str
    correlation_id: str
    registry_version: int
    provider_id: str
    model_id: str
    adapter_version: str
    task_contract_sha256: str
    task_input_sha256: str
    read_only_scopes: tuple[str, ...]
    assigned_at: str
    expires_at: str

    def __post_init__(self) -> None:
        _uuid(self.assignment_id, "assignment_id")
        _uuid(self.round_id, "round_id")
        if (
            not isinstance(self.role, str)
            or not isinstance(self.agent_id, str)
            or self.role not in _REVIEW_ROLES
            or self.agent_id != self.role
            or self.agent_id not in AGENT_IDS
        ):
            _fail("Assignment must map one distinct built-in reviewer identity to its mandatory role.")
        if not isinstance(self.credential_id, str) or not _IDENTIFIER_RE.fullmatch(self.credential_id):
            _fail("credential_id is malformed.")
        _uuid(self.run_id, "run_id")
        _uuid(self.correlation_id, "correlation_id")
        _positive_int(self.registry_version, "registry_version")
        if not isinstance(self.provider_id, str) or not _PROVIDER_RE.fullmatch(self.provider_id):
            _fail("provider_id is malformed.")
        if not isinstance(self.model_id, str) or not _MODEL_RE.fullmatch(self.model_id):
            _fail("model_id is malformed.")
        if not isinstance(self.adapter_version, str) or not _ADAPTER_RE.fullmatch(self.adapter_version):
            _fail("adapter_version is malformed.")
        _sha256(self.task_contract_sha256, "task_contract_sha256")
        _sha256(self.task_input_sha256, "task_input_sha256")
        if (
            isinstance(self.read_only_scopes, (str, bytes))
            or not isinstance(self.read_only_scopes, Sequence)
            or not self.read_only_scopes
        ):
            _fail("read_only_scopes must be a non-empty sequence.")
        scopes = tuple(self.read_only_scopes)
        if any(not isinstance(scope, str) or scope not in _READ_ONLY_SCOPES for scope in scopes):
            _fail("Assignment contains a scope outside the explicit read-only allowlist.")
        if len(scopes) != len(set(scopes)):
            _fail("read_only_scopes cannot contain duplicates.")
        if not _REQUIRED_REVIEW_SCOPES.issubset(scopes):
            _fail("Assignment is missing mandatory source, PR, CI, CodeQL or deployment read scopes.")
        object.__setattr__(self, "read_only_scopes", tuple(sorted(scopes)))
        assigned = _timestamp(self.assigned_at, "assigned_at")
        expires = _timestamp(self.expires_at, "expires_at")
        if datetime.fromisoformat(expires.replace("Z", "+00:00")) <= datetime.fromisoformat(
            assigned.replace("Z", "+00:00")
        ):
            _fail("Assignment expiry must be later than assignment time.")
        object.__setattr__(self, "assigned_at", assigned)
        object.__setattr__(self, "expires_at", expires)

    def to_dict(self) -> dict[str, Any]:
        return {
            "assignment_id": self.assignment_id,
            "round_id": self.round_id,
            "role": self.role,
            "agent_id": self.agent_id,
            "credential_id": self.credential_id,
            "run_id": self.run_id,
            "correlation_id": self.correlation_id,
            "registry_version": self.registry_version,
            "provider_id": self.provider_id,
            "model_id": self.model_id,
            "adapter_version": self.adapter_version,
            "task_contract_sha256": self.task_contract_sha256,
            "task_input_sha256": self.task_input_sha256,
            "read_only_scopes": list(self.read_only_scopes),
            "assigned_at": self.assigned_at,
            "expires_at": self.expires_at,
        }


@dataclass(frozen=True, slots=True)
class CouncilExecutionReceipt:
    """Immutable receipt metadata; it is not trusted until separately verified."""

    receipt_id: str
    assignment_id: str
    round_id: str
    envelope_sha256: str
    task_input_sha256: str
    provider_id: str
    model_id: str
    adapter_version: str
    receipt_sha256: str
    output_sha256: str
    runtime_sha256: str | None
    issued_at: str

    def __post_init__(self) -> None:
        if not isinstance(self.receipt_id, str) or not _IDENTIFIER_RE.fullmatch(self.receipt_id):
            _fail("receipt_id is malformed.")
        _uuid(self.assignment_id, "assignment_id")
        _uuid(self.round_id, "round_id")
        for field, value in (
            ("envelope_sha256", self.envelope_sha256),
            ("task_input_sha256", self.task_input_sha256),
            ("receipt_sha256", self.receipt_sha256),
            ("output_sha256", self.output_sha256),
        ):
            _sha256(value, field)
        if not isinstance(self.provider_id, str) or not _PROVIDER_RE.fullmatch(self.provider_id):
            _fail("provider_id is malformed.")
        if not isinstance(self.model_id, str) or not _MODEL_RE.fullmatch(self.model_id):
            _fail("model_id is malformed.")
        if not isinstance(self.adapter_version, str) or not _ADAPTER_RE.fullmatch(self.adapter_version):
            _fail("adapter_version is malformed.")
        if self.runtime_sha256 is not None:
            _sha256(self.runtime_sha256, "runtime_sha256")
        if self.provider_id == "ollama_local" and self.runtime_sha256 is None:
            _fail("Local inference receipts must bind a runtime digest.")
        object.__setattr__(self, "issued_at", _timestamp(self.issued_at, "issued_at"))


@dataclass(frozen=True, slots=True)
class CouncilFinding:
    """Bounded, structured reviewer finding; raw prompts and model output are excluded."""

    finding_id: str
    severity: str
    title: str
    description: str
    path: str | None = None
    line_start: int | None = None
    line_end: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.finding_id, str) or not _IDENTIFIER_RE.fullmatch(self.finding_id):
            _fail("finding_id is malformed.")
        if not isinstance(self.severity, str) or self.severity not in _FINDING_SEVERITIES:
            _fail("Finding severity is unsupported.")
        _text(self.title, "finding title", maximum=_MAX_FINDING_TITLE)
        _text(self.description, "finding description", maximum=_MAX_FINDING_DESCRIPTION)
        if self.path is not None:
            try:
                normalized = normalize_repository_path(self.path)
            except CouncilReviewEnvelopeError as exc:
                raise CouncilReviewLedgerError(f"Finding path is unsafe: {exc}") from None
            object.__setattr__(self, "path", normalized)
        if self.line_start is not None:
            _positive_int(self.line_start, "line_start")
        if self.line_end is not None:
            _positive_int(self.line_end, "line_end")
        if (
            self.line_start is not None
            and self.line_end is not None
            and self.line_end < self.line_start
        ):
            _fail("Finding line_end cannot precede line_start.")

    def to_dict(self) -> dict[str, Any]:
        return {
            "finding_id": self.finding_id,
            "severity": self.severity,
            "title": self.title,
            "description": self.description,
            "path": self.path,
            "line_start": self.line_start,
            "line_end": self.line_end,
        }


class CouncilReviewLedger:
    """Append-only persistence for exact-source rounds, assignments, receipts and votes.

    This layer stores immutable facts only. It is deliberately not a GitHub evidence
    verifier, cryptographic receipt verifier, quorum evaluator or merge authority.
    Receipt verification records must be written only by the future trusted verifier
    service; a ledger record never proves that a model actually executed.
    """

    def __init__(self, database_path: str) -> None:
        if not isinstance(database_path, str) or not database_path.strip():
            raise ValueError("database_path must be a non-empty string.")
        self.database_path = database_path
        ensure_database_directory(database_path)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self.database_path,
            timeout=10.0,
            isolation_level=None,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _initialize(self) -> None:
        with closing(self._connect()) as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS council_review_rounds (
                    round_id TEXT PRIMARY KEY,
                    envelope_json TEXT NOT NULL,
                    envelope_sha256 TEXT NOT NULL CHECK(length(envelope_sha256)=64),
                    repository_node_id TEXT NOT NULL,
                    repository_full_name TEXT NOT NULL,
                    pull_request_number INTEGER NOT NULL CHECK(pull_request_number > 0),
                    base_sha TEXT NOT NULL,
                    head_sha TEXT NOT NULL,
                    check_inventory_sha256 TEXT NOT NULL CHECK(length(check_inventory_sha256)=64),
                    policy_version TEXT NOT NULL,
                    created_by TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS council_review_assignments (
                    assignment_id TEXT PRIMARY KEY,
                    round_id TEXT NOT NULL REFERENCES council_review_rounds(round_id) ON DELETE RESTRICT,
                    role TEXT NOT NULL CHECK(role IN ('architect','reviewer','test_engineer')),
                    agent_id TEXT NOT NULL,
                    credential_id TEXT NOT NULL,
                    run_id TEXT NOT NULL UNIQUE,
                    correlation_id TEXT NOT NULL UNIQUE,
                    registry_version INTEGER NOT NULL CHECK(registry_version > 0),
                    provider_id TEXT NOT NULL,
                    model_id TEXT NOT NULL,
                    adapter_version TEXT NOT NULL,
                    task_contract_sha256 TEXT NOT NULL CHECK(length(task_contract_sha256)=64),
                    task_input_sha256 TEXT NOT NULL CHECK(length(task_input_sha256)=64),
                    read_only_scopes_json TEXT NOT NULL,
                    assigned_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    UNIQUE(round_id, role),
                    UNIQUE(round_id, agent_id),
                    UNIQUE(round_id, credential_id),
                    CHECK(agent_id = role)
                );

                CREATE TABLE IF NOT EXISTS council_review_receipts (
                    receipt_id TEXT PRIMARY KEY,
                    round_id TEXT NOT NULL REFERENCES council_review_rounds(round_id) ON DELETE RESTRICT,
                    assignment_id TEXT NOT NULL UNIQUE
                        REFERENCES council_review_assignments(assignment_id) ON DELETE RESTRICT,
                    envelope_sha256 TEXT NOT NULL CHECK(length(envelope_sha256)=64),
                    task_input_sha256 TEXT NOT NULL CHECK(length(task_input_sha256)=64),
                    provider_id TEXT NOT NULL,
                    model_id TEXT NOT NULL,
                    adapter_version TEXT NOT NULL,
                    receipt_sha256 TEXT NOT NULL CHECK(length(receipt_sha256)=64),
                    output_sha256 TEXT NOT NULL CHECK(length(output_sha256)=64),
                    runtime_sha256 TEXT,
                    issued_at TEXT NOT NULL,
                    CHECK(runtime_sha256 IS NULL OR length(runtime_sha256)=64)
                );

                CREATE TABLE IF NOT EXISTS council_review_receipt_verifications (
                    verification_id TEXT PRIMARY KEY,
                    receipt_id TEXT NOT NULL UNIQUE
                        REFERENCES council_review_receipts(receipt_id) ON DELETE RESTRICT,
                    verification_status TEXT NOT NULL
                        CHECK(verification_status IN ('verified','rejected')),
                    verifier_version TEXT NOT NULL,
                    evidence_sha256 TEXT NOT NULL CHECK(length(evidence_sha256)=64),
                    verified_by TEXT NOT NULL,
                    verified_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS council_review_votes (
                    vote_id TEXT PRIMARY KEY,
                    round_id TEXT NOT NULL REFERENCES council_review_rounds(round_id) ON DELETE RESTRICT,
                    assignment_id TEXT NOT NULL UNIQUE
                        REFERENCES council_review_assignments(assignment_id) ON DELETE RESTRICT,
                    envelope_sha256 TEXT NOT NULL CHECK(length(envelope_sha256)=64),
                    agent_id TEXT NOT NULL,
                    credential_id TEXT NOT NULL,
                    role TEXT NOT NULL CHECK(role IN ('architect','reviewer','test_engineer')),
                    run_id TEXT NOT NULL UNIQUE,
                    registry_version INTEGER NOT NULL CHECK(registry_version > 0),
                    outcome TEXT NOT NULL CHECK(outcome IN ('approve','changes_requested','blocked')),
                    findings_json TEXT NOT NULL,
                    findings_sha256 TEXT NOT NULL CHECK(length(findings_sha256)=64),
                    artifact_sha256s_json TEXT NOT NULL,
                    receipt_id TEXT NOT NULL UNIQUE
                        REFERENCES council_review_receipts(receipt_id) ON DELETE RESTRICT,
                    created_at TEXT NOT NULL,
                    UNIQUE(round_id, agent_id),
                    UNIQUE(round_id, credential_id),
                    CHECK(agent_id = role)
                );

                CREATE TABLE IF NOT EXISTS council_review_decisions (
                    decision_id TEXT PRIMARY KEY,
                    round_id TEXT NOT NULL UNIQUE REFERENCES council_review_rounds(round_id) ON DELETE RESTRICT,
                    envelope_sha256 TEXT NOT NULL CHECK(length(envelope_sha256)=64),
                    policy_version TEXT NOT NULL,
                    decision TEXT NOT NULL CHECK(
                        decision IN ('approved_for_merge_consideration','changes_requested','blocked','stale')
                    ),
                    reasons_json TEXT NOT NULL,
                    evidence_sha256 TEXT NOT NULL CHECK(length(evidence_sha256)=64),
                    decided_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS council_review_events (
                    event_id TEXT PRIMARY KEY,
                    round_id TEXT NOT NULL REFERENCES council_review_rounds(round_id) ON DELETE RESTRICT,
                    sequence INTEGER NOT NULL CHECK(sequence >= 1),
                    event_type TEXT NOT NULL CHECK(event_type IN (
                        'round_created',
                        'assignment_created',
                        'execution_receipt_recorded',
                        'execution_receipt_verified',
                        'execution_receipt_rejected',
                        'vote_recorded',
                        'reviewer_oidc_identity_consumed',
                        'round_invalidated',
                        'round_decision_recorded'
                    )),
                    actor TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    payload_sha256 TEXT NOT NULL CHECK(length(payload_sha256)=64),
                    created_at TEXT NOT NULL,
                    UNIQUE(round_id, sequence)
                );

                -- GitHub Actions OIDC token IDs are globally single-use across all rounds.
                -- Only their SHA-256 digest and verified claim/run bindings are persisted.
                CREATE TABLE IF NOT EXISTS council_review_oidc_jti_uses (
                    token_jti_sha256 TEXT PRIMARY KEY CHECK(length(token_jti_sha256)=64),
                    round_id TEXT NOT NULL REFERENCES council_review_rounds(round_id) ON DELETE RESTRICT,
                    assignment_id TEXT NOT NULL UNIQUE
                        REFERENCES council_review_assignments(assignment_id) ON DELETE RESTRICT,
                    role TEXT NOT NULL CHECK(role IN ('architect','reviewer','test_engineer')),
                    agent_id TEXT NOT NULL,
                    credential_id TEXT NOT NULL UNIQUE,
                    run_id TEXT NOT NULL UNIQUE,
                    workflow_run_id INTEGER NOT NULL CHECK(workflow_run_id > 0),
                    workflow_run_attempt INTEGER NOT NULL CHECK(workflow_run_attempt > 0),
                    repository_full_name TEXT NOT NULL,
                    repository_id TEXT NOT NULL,
                    pull_request_number INTEGER NOT NULL CHECK(pull_request_number > 0),
                    base_ref TEXT NOT NULL,
                    base_sha TEXT NOT NULL,
                    head_ref TEXT NOT NULL,
                    head_sha TEXT NOT NULL,
                    caller_sha TEXT NOT NULL,
                    workflow_sha TEXT NOT NULL,
                    caller_workflow_ref TEXT NOT NULL,
                    job_workflow_ref TEXT NOT NULL,
                    claims_sha256 TEXT NOT NULL CHECK(length(claims_sha256)=64),
                    run_evidence_sha256 TEXT NOT NULL CHECK(length(run_evidence_sha256)=64),
                    source_evidence_sha256 TEXT NOT NULL CHECK(length(source_evidence_sha256)=64),
                    check_inventory_sha256 TEXT NOT NULL CHECK(length(check_inventory_sha256)=64),
                    policy_evidence_sha256 TEXT NOT NULL CHECK(length(policy_evidence_sha256)=64),
                    admission_evidence_sha256 TEXT NOT NULL CHECK(length(admission_evidence_sha256)=64),
                    ci_run_id INTEGER NOT NULL CHECK(ci_run_id > 0),
                    ci_run_attempt INTEGER NOT NULL CHECK(ci_run_attempt > 0),
                    codeql_run_id INTEGER NOT NULL CHECK(codeql_run_id > 0),
                    codeql_run_attempt INTEGER NOT NULL CHECK(codeql_run_attempt > 0),
                    ruleset_id INTEGER NOT NULL CHECK(ruleset_id > 0),
                    ruleset_updated_at TEXT NOT NULL,
                    deployment_inventory_complete INTEGER NOT NULL CHECK(deployment_inventory_complete=1),
                    candidate_head_deployment_ids_json TEXT NOT NULL,
                    source_verified_at TEXT NOT NULL,
                    checks_verified_at TEXT NOT NULL,
                    policy_verified_at TEXT NOT NULL,
                    evidence_verified_at TEXT NOT NULL,
                    verified_at TEXT NOT NULL,
                    run_verified_at TEXT NOT NULL,
                    consumed_at TEXT NOT NULL,
                    consumed_by TEXT NOT NULL,
                    UNIQUE(workflow_run_id, workflow_run_attempt, role),
                    CHECK(agent_id = role),
                    CHECK(credential_id = 'gha-' || run_id)
                );

                CREATE INDEX IF NOT EXISTS council_review_oidc_jti_round_idx
                    ON council_review_oidc_jti_uses(round_id, role);

                CREATE INDEX IF NOT EXISTS council_review_assignments_round_idx
                    ON council_review_assignments(round_id, role);
                CREATE INDEX IF NOT EXISTS council_review_votes_round_idx
                    ON council_review_votes(round_id, created_at);
                CREATE INDEX IF NOT EXISTS council_review_events_round_idx
                    ON council_review_events(round_id, sequence);

                CREATE TRIGGER IF NOT EXISTS council_review_rounds_no_update
                BEFORE UPDATE ON council_review_rounds
                BEGIN
                    SELECT RAISE(ABORT, 'council review rounds are immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS council_review_rounds_no_delete
                BEFORE DELETE ON council_review_rounds
                BEGIN
                    SELECT RAISE(ABORT, 'council review rounds cannot be deleted');
                END;

                CREATE TRIGGER IF NOT EXISTS council_review_assignments_no_update
                BEFORE UPDATE ON council_review_assignments
                BEGIN
                    SELECT RAISE(ABORT, 'council review assignments are immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS council_review_assignments_no_delete
                BEFORE DELETE ON council_review_assignments
                BEGIN
                    SELECT RAISE(ABORT, 'council review assignments cannot be deleted');
                END;

                CREATE TRIGGER IF NOT EXISTS council_review_receipts_no_update
                BEFORE UPDATE ON council_review_receipts
                BEGIN
                    SELECT RAISE(ABORT, 'council review receipts are immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS council_review_receipts_no_delete
                BEFORE DELETE ON council_review_receipts
                BEGIN
                    SELECT RAISE(ABORT, 'council review receipts cannot be deleted');
                END;

                CREATE TRIGGER IF NOT EXISTS council_review_receipt_verifications_no_update
                BEFORE UPDATE ON council_review_receipt_verifications
                BEGIN
                    SELECT RAISE(ABORT, 'receipt verification records are immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS council_review_receipt_verifications_no_delete
                BEFORE DELETE ON council_review_receipt_verifications
                BEGIN
                    SELECT RAISE(ABORT, 'receipt verification records cannot be deleted');
                END;

                CREATE TRIGGER IF NOT EXISTS council_review_votes_no_update
                BEFORE UPDATE ON council_review_votes
                BEGIN
                    SELECT RAISE(ABORT, 'council review votes are immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS council_review_votes_no_delete
                BEFORE DELETE ON council_review_votes
                BEGIN
                    SELECT RAISE(ABORT, 'council review votes cannot be deleted');
                END;

                CREATE TRIGGER IF NOT EXISTS council_review_decisions_no_update
                BEFORE UPDATE ON council_review_decisions
                BEGIN
                    SELECT RAISE(ABORT, 'council review decisions are immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS council_review_decisions_no_delete
                BEFORE DELETE ON council_review_decisions
                BEGIN
                    SELECT RAISE(ABORT, 'council review decisions cannot be deleted');
                END;

                CREATE TRIGGER IF NOT EXISTS council_review_events_no_update
                BEFORE UPDATE ON council_review_events
                BEGIN
                    SELECT RAISE(ABORT, 'council review events are append-only');
                END;
                CREATE TRIGGER IF NOT EXISTS council_review_events_no_delete
                BEFORE DELETE ON council_review_events
                BEGIN
                    SELECT RAISE(ABORT, 'council review events are append-only');
                END;

                CREATE TRIGGER IF NOT EXISTS council_review_oidc_jti_uses_no_update
                BEFORE UPDATE ON council_review_oidc_jti_uses
                BEGIN
                    SELECT RAISE(ABORT, 'OIDC JTI consumption records are immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS council_review_oidc_jti_uses_no_delete
                BEFORE DELETE ON council_review_oidc_jti_uses
                BEGIN
                    SELECT RAISE(ABORT, 'OIDC JTI consumption records cannot be deleted');
                END;
                """
            )

    @staticmethod
    def _append_event(
        connection: sqlite3.Connection,
        *,
        round_id: str,
        event_type: str,
        actor: str,
        payload: Mapping[str, Any],
        created_at: str,
    ) -> None:
        if not isinstance(actor, str) or not _ACTOR_RE.fullmatch(actor):
            _fail("Event actor is malformed.")
        payload_json, payload_sha256 = _canonical_json(
            dict(payload), "event payload", maximum=_MAX_EVENT_BYTES
        )
        sequence = connection.execute(
            "SELECT COALESCE(MAX(sequence), 0) + 1 AS next_sequence "
            "FROM council_review_events WHERE round_id=?",
            (round_id,),
        ).fetchone()["next_sequence"]
        connection.execute(
            """
            INSERT INTO council_review_events(
                event_id, round_id, sequence, event_type, actor,
                payload_json, payload_sha256, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid.uuid4()), round_id, sequence, event_type, actor,
                payload_json, payload_sha256, created_at,
            ),
        )

    @staticmethod
    def _round_row(connection: sqlite3.Connection, round_id: str) -> sqlite3.Row:
        row = connection.execute(
            "SELECT * FROM council_review_rounds WHERE round_id=?",
            (round_id,),
        ).fetchone()
        if row is None:
            raise CouncilReviewNotFound("Council review round does not exist.")
        return row

    @staticmethod
    def _ensure_active(connection: sqlite3.Connection, round_row: sqlite3.Row, now: str) -> None:
        invalidated = connection.execute(
            """
            SELECT 1 FROM council_review_events
            WHERE round_id=? AND event_type='round_invalidated' LIMIT 1
            """,
            (round_row["round_id"],),
        ).fetchone()
        if invalidated is not None:
            raise CouncilReviewConflict("Council review round is already invalidated.")
        if datetime.fromisoformat(now.replace("Z", "+00:00")) >= datetime.fromisoformat(
            round_row["expires_at"].replace("Z", "+00:00")
        ):
            raise CouncilReviewConflict("Council review round has expired.")
        decision = connection.execute(
            "SELECT 1 FROM council_review_decisions WHERE round_id=?",
            (round_row["round_id"],),
        ).fetchone()
        if decision is not None:
            raise CouncilReviewConflict("Council review round already has an immutable decision.")

    def create_round(
        self,
        envelope: CouncilReviewEnvelope,
        *,
        policy_version: str,
        created_by: str,
    ) -> dict[str, Any]:
        if not isinstance(envelope, CouncilReviewEnvelope):
            _fail("A validated CouncilReviewEnvelope is required.")
        _text(policy_version, "policy_version", maximum=64)
        if not isinstance(created_by, str) or not _ACTOR_RE.fullmatch(created_by):
            _fail("created_by is malformed.")
        envelope_json = envelope.canonical_bytes.decode("utf-8")
        envelope_sha256 = envelope.sha256
        with self._transaction() as connection:
            try:
                connection.execute(
                    """
                    INSERT INTO council_review_rounds(
                        round_id, envelope_json, envelope_sha256, repository_node_id,
                        repository_full_name, pull_request_number, base_sha, head_sha,
                        check_inventory_sha256, policy_version, created_by, created_at, expires_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        envelope.round_id, envelope_json, envelope_sha256,
                        envelope.repository_node_id, envelope.repository_full_name,
                        envelope.pull_request_number, envelope.base_sha, envelope.head_sha,
                        envelope.check_inventory_sha256, policy_version, created_by,
                        envelope.created_at, envelope.expires_at,
                    ),
                )
            except sqlite3.IntegrityError:
                raise CouncilReviewConflict("Round ID already exists; create a new immutable round.") from None
            self._append_event(
                connection,
                round_id=envelope.round_id,
                event_type="round_created",
                actor=created_by,
                payload={
                    "envelope_sha256": envelope_sha256,
                    "policy_version": policy_version,
                    "repository": envelope.repository_full_name,
                    "pull_request_number": envelope.pull_request_number,
                    "base_sha": envelope.base_sha,
                    "head_sha": envelope.head_sha,
                },
                created_at=envelope.created_at,
            )
        return self.get_round(envelope.round_id)

    def create_assignment(
        self,
        assignment: CouncilReviewAssignment,
        *,
        created_by: str,
    ) -> dict[str, Any]:
        if not isinstance(assignment, CouncilReviewAssignment):
            _fail("A validated CouncilReviewAssignment is required.")
        if not isinstance(created_by, str) or not _ACTOR_RE.fullmatch(created_by):
            _fail("created_by is malformed.")
        with self._transaction() as connection:
            round_row = self._round_row(connection, assignment.round_id)
            now = _now()
            self._ensure_active(connection, round_row, now)
            if datetime.fromisoformat(assignment.assigned_at.replace("Z", "+00:00")) < datetime.fromisoformat(
                round_row["created_at"].replace("Z", "+00:00")
            ) or datetime.fromisoformat(assignment.assigned_at.replace("Z", "+00:00")) > datetime.fromisoformat(
                now.replace("Z", "+00:00")
            ):
                raise CouncilReviewConflict("Assignment timestamp must fall between round creation and now.")
            if datetime.fromisoformat(assignment.expires_at.replace("Z", "+00:00")) > datetime.fromisoformat(
                round_row["expires_at"].replace("Z", "+00:00")
            ):
                _fail("Assignment cannot outlive its review round.")
            try:
                connection.execute(
                    """
                    INSERT INTO council_review_assignments(
                        assignment_id, round_id, role, agent_id, credential_id, run_id, correlation_id,
                        registry_version, provider_id, model_id, adapter_version,
                        task_contract_sha256, task_input_sha256, read_only_scopes_json,
                        assigned_at, expires_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        assignment.assignment_id, assignment.round_id, assignment.role,
                        assignment.agent_id, assignment.credential_id, assignment.run_id,
                        assignment.correlation_id,
                        assignment.registry_version, assignment.provider_id, assignment.model_id,
                        assignment.adapter_version, assignment.task_contract_sha256,
                        assignment.task_input_sha256,
                        canonical_json_bytes(list(assignment.read_only_scopes)).decode("utf-8"),
                        assignment.assigned_at, assignment.expires_at,
                    ),
                )
            except sqlite3.IntegrityError:
                raise CouncilReviewConflict(
                    "Reviewer role, identity, run, correlation or assignment already exists in an immutable round."
                ) from None
            self._append_event(
                connection,
                round_id=assignment.round_id,
                event_type="assignment_created",
                actor=created_by,
                payload={
                    "assignment_id": assignment.assignment_id,
                    "role": assignment.role,
                    "agent_id": assignment.agent_id,
                    "run_id": assignment.run_id,
                    "registry_version": assignment.registry_version,
                    "provider_id": assignment.provider_id,
                    "model_id": assignment.model_id,
                    "adapter_version": assignment.adapter_version,
                    "task_contract_sha256": assignment.task_contract_sha256,
                    "task_input_sha256": assignment.task_input_sha256,
                    "read_only_scopes": list(assignment.read_only_scopes),
                },
                created_at=assignment.assigned_at,
            )
        return self.get_assignment(assignment.assignment_id)

    def consume_reviewer_oidc_identity(
        self,
        identity: VerifiedReviewerWorkflowIdentity,
        run_binding: VerifiedReviewerRunPRBinding,
        envelope: CouncilReviewEnvelope,
        evidence: VerifiedCouncilReviewEvidence,
        *,
        assignment_id: str,
        consumed_by: str,
        consumed_at: str | None = None,
    ) -> dict[str, Any]:
        """Consume one verified reviewer JTI globally after exact run/PR binding.

        This method is a durable replay barrier, not an OIDC verifier or a vote.
        Callers must first verify the JWT signature/workflow identity, GitHub Actions
        run association and current PR/source/check/policy/deployment evidence. Only
        the opaque JTI digest and bounded identity/evidence metadata are persisted.
        """
        if not isinstance(identity, VerifiedReviewerWorkflowIdentity):
            raise CouncilReviewForbidden("A verified GitHub Actions OIDC identity is required.")
        if not isinstance(run_binding, VerifiedReviewerRunPRBinding):
            raise CouncilReviewForbidden("A verified GitHub Actions run/PR binding is required.")
        if not isinstance(envelope, CouncilReviewEnvelope):
            _fail("A validated CouncilReviewEnvelope is required.")
        if not isinstance(evidence, VerifiedCouncilReviewEvidence):
            raise CouncilReviewForbidden("Fresh verified source, CI/CodeQL and policy evidence is required.")
        try:
            evidence.assert_matches(envelope)
        except CouncilReviewEvidenceError:
            raise CouncilReviewForbidden("Verified council evidence does not match this immutable review envelope.") from None
        _uuid(assignment_id, "assignment_id")
        if not isinstance(consumed_by, str) or not _ACTOR_RE.fullmatch(consumed_by):
            _fail("consumed_by is malformed.")

        _sha256(identity.token_jti_sha256, "token_jti_sha256")
        _sha256(identity.claims_sha256, "claims_sha256")
        _sha256(run_binding.evidence_sha256, "run evidence SHA-256")
        _sha256(evidence.source_evidence_sha256, "source evidence SHA-256")
        _sha256(evidence.check_inventory_sha256, "check inventory SHA-256")
        _sha256(evidence.policy_evidence_sha256, "policy evidence SHA-256")
        _sha256(evidence.sha256, "combined admission evidence SHA-256")
        for field, value in (
            ("identity.role", identity.role),
            ("identity.agent_id", identity.agent_id),
            ("identity.credential_id", identity.credential_id),
            ("identity.repository_full_name", identity.repository_full_name),
            ("identity.base_ref", identity.base_ref),
            ("identity.head_ref", identity.head_ref),
            ("identity.ref", identity.ref),
            ("identity.caller_workflow_ref", identity.caller_workflow_ref),
            ("identity.job_workflow_ref", identity.job_workflow_ref),
            ("run_binding.repository_full_name", run_binding.repository_full_name),
            ("run_binding.source_repository_full_name", run_binding.source_repository_full_name),
            ("run_binding.workflow_path", run_binding.workflow_path),
            ("run_binding.workflow_name", run_binding.workflow_name),
            ("run_binding.event", run_binding.event),
            ("run_binding.status", run_binding.status),
            ("run_binding.base_ref", run_binding.base_ref),
            ("run_binding.head_ref", run_binding.head_ref),
        ):
            _text(value, field, maximum=512)
        _positive_int(identity.pull_request_number, "identity.pull_request_number")
        _positive_int(identity.workflow_run_id, "identity.workflow_run_id")
        _positive_int(identity.workflow_run_attempt, "identity.workflow_run_attempt")
        _positive_int(run_binding.pull_request_number, "run_binding.pull_request_number")
        _positive_int(run_binding.workflow_run_id, "run_binding.workflow_run_id")
        _positive_int(run_binding.workflow_run_attempt, "run_binding.workflow_run_attempt")
        _positive_int(run_binding.workflow_id, "run_binding.workflow_id")
        if identity.credential_id != f"gha-{identity.run_id}":
            raise CouncilReviewForbidden("OIDC credential ID is not derived from the verified run identity.")
        expected_run_id = str(
            uuid.uuid5(
                _OIDC_RUN_NAMESPACE,
                f"{identity.repository_id}:{identity.workflow_run_id}:{identity.workflow_run_attempt}:{identity.role}",
            )
        )
        expected_correlation_id = str(
            uuid.uuid5(
                _OIDC_CORRELATION_NAMESPACE,
                f"{identity.repository_id}:{identity.workflow_run_id}:{identity.workflow_run_attempt}:{identity.role}",
            )
        )
        if identity.run_id != expected_run_id or identity.correlation_id != expected_correlation_id:
            raise CouncilReviewForbidden("OIDC run/correlation IDs do not match their deterministic verifier derivation.")
        if (
            not isinstance(identity.repository_id, str)
            or not identity.repository_id.isascii()
            or not identity.repository_id.isdigit()
            or int(identity.repository_id) < 1
            or not isinstance(identity.repository_owner_id, str)
            or not identity.repository_owner_id.isascii()
            or not identity.repository_owner_id.isdigit()
            or int(identity.repository_owner_id) < 1
        ):
            _fail("OIDC repository or owner ID is malformed.")
        for field, value in (
            ("caller_sha", identity.caller_sha),
            ("workflow_sha", identity.workflow_sha),
            ("base_sha", run_binding.base_sha),
            ("head_sha", run_binding.head_sha),
        ):
            if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{40}", value):
                _fail(f"{field} must be a full lowercase Git SHA-1 object ID.")
        _uuid(identity.run_id, "identity run_id")
        _uuid(identity.correlation_id, "identity correlation_id")
        role = identity.role
        if role not in _REVIEW_ROLES or identity.agent_id != role:
            raise CouncilReviewForbidden("OIDC identity does not identify one mandatory reviewer role.")
        if identity.ref != f"refs/pull/{identity.pull_request_number}/merge":
            raise CouncilReviewForbidden("OIDC identity ref is not the exact pull-request merge ref.")
        expected_caller_ref = (
            f"{identity.repository_full_name}/.github/workflows/council-review-dispatch.yml@{identity.ref}"
        )
        if identity.caller_workflow_ref != expected_caller_ref:
            raise CouncilReviewForbidden("OIDC identity did not originate from the pinned review dispatcher.")
        expected_job_prefix = (
            f"{identity.repository_full_name}/.github/workflows/council-review-{role}.yml@"
        )
        if not isinstance(identity.job_workflow_ref, str) or not identity.job_workflow_ref.startswith(expected_job_prefix):
            raise CouncilReviewForbidden("OIDC identity did not originate from the role-specific reusable workflow.")
        job_workflow_sha = identity.job_workflow_ref.rsplit("@", 1)[-1]
        if not re.fullmatch(r"[0-9a-f]{40}", job_workflow_sha):
            _fail("OIDC reusable workflow ref must end in a full lowercase commit SHA.")

        if (
            identity.repository_full_name.casefold() != envelope.repository_full_name.casefold()
            or identity.pull_request_number != envelope.pull_request_number
            or identity.base_ref != envelope.base_ref
            or identity.head_ref != envelope.head_ref
        ):
            raise CouncilReviewForbidden("OIDC identity is not bound to this immutable review envelope.")
        if (
            run_binding.repository_full_name.casefold() != envelope.repository_full_name.casefold()
            or run_binding.repository_id != identity.repository_id
            or run_binding.pull_request_number != envelope.pull_request_number
            or run_binding.workflow_run_id != identity.workflow_run_id
            or run_binding.workflow_run_attempt != identity.workflow_run_attempt
            or run_binding.event != "pull_request"
            or run_binding.status != "in_progress"
            or run_binding.workflow_path != ".github/workflows/council-review-dispatch.yml"
            or run_binding.workflow_name != "Council Review Dispatcher"
            or run_binding.caller_sha != identity.caller_sha
            or run_binding.base_ref != envelope.base_ref
            or run_binding.base_sha != envelope.base_sha
            or run_binding.head_ref != envelope.head_ref
            or run_binding.head_sha != envelope.head_sha
            or run_binding.source_repository_full_name.casefold() != envelope.repository_full_name.casefold()
            or run_binding.source_repository_id != identity.repository_id
            or run_binding.envelope_sha256 != envelope.sha256
        ):
            raise CouncilReviewForbidden("Verified Actions run binding is stale or does not match this review envelope.")

        identity_verified_at = _timestamp(identity.verified_at, "identity.verified_at")
        run_verified_at = _timestamp(run_binding.verified_at, "run_binding.verified_at")
        source_verified_at = _timestamp(evidence.source_verified_at, "source_verified_at")
        checks_verified_at = _timestamp(evidence.checks_verified_at, "checks_verified_at")
        policy_verified_at = _timestamp(evidence.policy_verified_at, "policy_verified_at")
        evidence_verified_at = _timestamp(evidence.verified_at, "evidence.verified_at")
        at = _timestamp(consumed_at or _now(), "consumed_at")
        now = _now()
        identity_time = datetime.fromisoformat(identity_verified_at.replace("Z", "+00:00"))
        run_time = datetime.fromisoformat(run_verified_at.replace("Z", "+00:00"))
        source_time = datetime.fromisoformat(source_verified_at.replace("Z", "+00:00"))
        checks_time = datetime.fromisoformat(checks_verified_at.replace("Z", "+00:00"))
        policy_time = datetime.fromisoformat(policy_verified_at.replace("Z", "+00:00"))
        evidence_time = datetime.fromisoformat(evidence_verified_at.replace("Z", "+00:00"))
        consumed_time = datetime.fromisoformat(at.replace("Z", "+00:00"))
        now_time = datetime.fromisoformat(now.replace("Z", "+00:00"))
        if (
            identity_time > consumed_time
            or run_time > consumed_time
            or source_time > evidence_time
            or checks_time > evidence_time
            or policy_time > evidence_time
            or evidence_time > consumed_time
            or consumed_time > now_time
        ):
            raise CouncilReviewConflict("OIDC, run and current source/check/policy evidence timestamps are out of order.")
        if (now_time - identity_time).total_seconds() > 600:
            raise CouncilReviewConflict("Verified OIDC identity is too old to consume.")
        if (now_time - run_time).total_seconds() > 300:
            raise CouncilReviewConflict("Verified GitHub reviewer run binding is older than the five-minute admission window.")
        if (now_time - evidence_time).total_seconds() > 300:
            raise CouncilReviewConflict("Verified source/check/policy evidence is older than the five-minute admission window.")
        if any(
            (evidence_time - observed).total_seconds() > 300
            for observed in (source_time, checks_time, policy_time)
        ):
            raise CouncilReviewConflict("One of the source/check/policy evidence components is stale.")
        if (
            evidence.repository_id != identity.repository_id
            or evidence.repository_full_name.casefold() != identity.repository_full_name.casefold()
        ):
            raise CouncilReviewForbidden("Verified source/check/policy evidence repository identity does not match the OIDC identity.")

        with self._transaction() as connection:
            round_row = self._round_row(connection, envelope.round_id)
            self._ensure_active(connection, round_row, now)
            if (
                round_row["envelope_sha256"] != envelope.sha256
                or round_row["repository_full_name"].casefold() != envelope.repository_full_name.casefold()
                or round_row["pull_request_number"] != envelope.pull_request_number
                or round_row["base_sha"] != envelope.base_sha
                or round_row["head_sha"] != envelope.head_sha
            ):
                raise CouncilReviewForbidden("Review envelope no longer matches its immutable ledger round.")
            assignment = connection.execute(
                "SELECT * FROM council_review_assignments WHERE assignment_id=? AND round_id=?",
                (assignment_id, envelope.round_id),
            ).fetchone()
            if assignment is None:
                raise CouncilReviewNotFound("OIDC reviewer assignment does not exist in this round.")

            # The registry and council ledger share this SQLite database. Because this
            # transaction already holds BEGIN IMMEDIATE, owner registry writes cannot
            # race the enabled-profile check and the durable JTI consumption below.
            registry_table = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='agent_registry'"
            ).fetchone()
            if registry_table is None:
                raise CouncilReviewForbidden(
                    "The owner-managed reviewer registry is unavailable in the council ledger database."
                )
            registry_profile = connection.execute(
                """
                SELECT agent_id, role, provider, model, adapter_version, status, version
                FROM agent_registry
                WHERE agent_id=?
                """,
                (assignment["agent_id"],),
            ).fetchone()
            if (
                registry_profile is None
                or registry_profile["status"] != "enabled"
                or registry_profile["agent_id"] != assignment["agent_id"]
                or registry_profile["role"] != assignment["role"]
                or registry_profile["provider"] != assignment["provider_id"]
                or registry_profile["model"] != assignment["model_id"]
                or registry_profile["adapter_version"] != assignment["adapter_version"]
                or registry_profile["version"] != assignment["registry_version"]
            ):
                raise CouncilReviewForbidden(
                    "Current enabled reviewer registry state does not match the immutable assignment."
                )

            if (
                identity.agent_id != assignment["agent_id"]
                or identity.role != assignment["role"]
                or identity.credential_id != assignment["credential_id"]
                or identity.run_id != assignment["run_id"]
                or identity.correlation_id != assignment["correlation_id"]
            ):
                raise CouncilReviewForbidden("OIDC identity/run/credential does not match the immutable assignment.")
            assigned_at = datetime.fromisoformat(assignment["assigned_at"].replace("Z", "+00:00"))
            expires_at = datetime.fromisoformat(assignment["expires_at"].replace("Z", "+00:00"))
            round_expires_at = datetime.fromisoformat(round_row["expires_at"].replace("Z", "+00:00"))
            if (
                identity_time < assigned_at
                or run_time < assigned_at
                or consumed_time < assigned_at
                or identity_time >= expires_at
                or run_time >= expires_at
                or consumed_time >= expires_at
                or consumed_time >= round_expires_at
            ):
                raise CouncilReviewConflict("OIDC identity consumption is outside the assignment/round window.")

            try:
                connection.execute(
                    """
                    INSERT INTO council_review_oidc_jti_uses(
                        token_jti_sha256, round_id, assignment_id, role, agent_id,
                        credential_id, run_id, workflow_run_id, workflow_run_attempt,
                        repository_full_name, repository_id, pull_request_number,
                        base_ref, base_sha, head_ref, head_sha, caller_sha, workflow_sha,
                        caller_workflow_ref, job_workflow_ref, claims_sha256,
                        run_evidence_sha256, source_evidence_sha256, check_inventory_sha256,
                        policy_evidence_sha256, admission_evidence_sha256, ci_run_id, ci_run_attempt,
                        codeql_run_id, codeql_run_attempt, ruleset_id, ruleset_updated_at,
                        deployment_inventory_complete, candidate_head_deployment_ids_json,
                        source_verified_at, checks_verified_at, policy_verified_at, evidence_verified_at,
                        verified_at, run_verified_at, consumed_at, consumed_by
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        identity.token_jti_sha256, envelope.round_id, assignment_id, role,
                        identity.agent_id, identity.credential_id, identity.run_id,
                        identity.workflow_run_id, identity.workflow_run_attempt,
                        identity.repository_full_name, identity.repository_id,
                        identity.pull_request_number, identity.base_ref, envelope.base_sha,
                        identity.head_ref, envelope.head_sha, identity.caller_sha,
                        identity.workflow_sha, identity.caller_workflow_ref,
                        identity.job_workflow_ref, identity.claims_sha256,
                        run_binding.evidence_sha256, evidence.source_evidence_sha256,
                        evidence.check_inventory_sha256, evidence.policy_evidence_sha256,
                        evidence.sha256, evidence.ci_run_id, evidence.ci_run_attempt,
                        evidence.codeql_run_id, evidence.codeql_run_attempt,
                        evidence.ruleset_id, evidence.ruleset_updated_at,
                        1, canonical_json_bytes(list(evidence.candidate_head_deployment_ids)).decode("utf-8"),
                        source_verified_at, checks_verified_at, policy_verified_at, evidence_verified_at,
                        identity_verified_at, run_verified_at, at, consumed_by,
                    ),
                )
            except sqlite3.IntegrityError:
                raise CouncilReviewConflict("OIDC JTI, reviewer assignment or workflow run was already consumed.") from None
            row = connection.execute(
                "SELECT * FROM council_review_oidc_jti_uses WHERE token_jti_sha256=?",
                (identity.token_jti_sha256,),
            ).fetchone()
            if row is None:
                raise CouncilReviewLedgerError("Consumed OIDC JTI record was not persisted.")
            self._append_event(
                connection,
                round_id=envelope.round_id,
                event_type="reviewer_oidc_identity_consumed",
                actor=consumed_by,
                payload={
                    "token_jti_sha256": identity.token_jti_sha256,
                    "assignment_id": assignment_id,
                    "role": identity.role,
                    "agent_id": identity.agent_id,
                    "credential_id": identity.credential_id,
                    "workflow_run_id": identity.workflow_run_id,
                    "workflow_run_attempt": identity.workflow_run_attempt,
                    "claims_sha256": identity.claims_sha256,
                    "run_evidence_sha256": run_binding.evidence_sha256,
                    "source_evidence_sha256": evidence.source_evidence_sha256,
                    "check_inventory_sha256": evidence.check_inventory_sha256,
                    "policy_evidence_sha256": evidence.policy_evidence_sha256,
                    "admission_evidence_sha256": evidence.sha256,
                    "ci_run_id": evidence.ci_run_id,
                    "ci_run_attempt": evidence.ci_run_attempt,
                    "codeql_run_id": evidence.codeql_run_id,
                    "codeql_run_attempt": evidence.codeql_run_attempt,
                    "ruleset_id": evidence.ruleset_id,
                    "deployment_inventory_complete": evidence.deployment_inventory_complete,
                    "candidate_head_deployment_ids": list(evidence.candidate_head_deployment_ids),
                    "envelope_sha256": envelope.sha256,
                },
                created_at=at,
            )
            return dict(row)

    def get_consumed_reviewer_oidc_identity(self, token_jti_sha256: str) -> dict[str, Any]:
        """Read the immutable admission record for a previously consumed OIDC token."""
        _sha256(token_jti_sha256, "token_jti_sha256")
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT * FROM council_review_oidc_jti_uses WHERE token_jti_sha256=?",
                (token_jti_sha256,),
            ).fetchone()
        if row is None:
            raise CouncilReviewNotFound("Verified reviewer OIDC identity has not been consumed for admission.")
        return dict(row)

    def record_execution_receipt(
        self,
        receipt: CouncilExecutionReceipt,
        *,
        recorded_by: str,
    ) -> dict[str, Any]:
        if not isinstance(receipt, CouncilExecutionReceipt):
            _fail("A validated CouncilExecutionReceipt is required.")
        if not isinstance(recorded_by, str) or not _ACTOR_RE.fullmatch(recorded_by):
            _fail("recorded_by is malformed.")
        with self._transaction() as connection:
            round_row = self._round_row(connection, receipt.round_id)
            now = _now()
            self._ensure_active(connection, round_row, now)
            assignment = connection.execute(
                "SELECT * FROM council_review_assignments WHERE assignment_id=? AND round_id=?",
                (receipt.assignment_id, receipt.round_id),
            ).fetchone()
            if assignment is None:
                raise CouncilReviewNotFound("Receipt assignment does not exist in this round.")
            if (
                datetime.fromisoformat(receipt.issued_at.replace("Z", "+00:00"))
                < datetime.fromisoformat(assignment["assigned_at"].replace("Z", "+00:00"))
                or datetime.fromisoformat(receipt.issued_at.replace("Z", "+00:00"))
                > datetime.fromisoformat(now.replace("Z", "+00:00"))
                or datetime.fromisoformat(receipt.issued_at.replace("Z", "+00:00"))
                >= datetime.fromisoformat(assignment["expires_at"].replace("Z", "+00:00"))
            ):
                raise CouncilReviewConflict("Receipt timestamp must fall between assignment and now.")
            if (
                receipt.envelope_sha256 != round_row["envelope_sha256"]
                or receipt.task_input_sha256 != assignment["task_input_sha256"]
                or receipt.provider_id != assignment["provider_id"]
                or receipt.model_id != assignment["model_id"]
                or receipt.adapter_version != assignment["adapter_version"]
            ):
                raise CouncilReviewForbidden("Execution receipt does not match the immutable assignment.")
            try:
                connection.execute(
                    """
                    INSERT INTO council_review_receipts(
                        receipt_id, round_id, assignment_id, envelope_sha256, task_input_sha256,
                        provider_id, model_id, adapter_version, receipt_sha256, output_sha256,
                        runtime_sha256, issued_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        receipt.receipt_id, receipt.round_id, receipt.assignment_id,
                        receipt.envelope_sha256, receipt.task_input_sha256, receipt.provider_id,
                        receipt.model_id, receipt.adapter_version, receipt.receipt_sha256,
                        receipt.output_sha256, receipt.runtime_sha256, receipt.issued_at,
                    ),
                )
            except sqlite3.IntegrityError:
                raise CouncilReviewConflict("Execution receipt ID or assignment already exists.") from None
            self._append_event(
                connection,
                round_id=receipt.round_id,
                event_type="execution_receipt_recorded",
                actor=recorded_by,
                payload={
                    "receipt_id": receipt.receipt_id,
                    "assignment_id": receipt.assignment_id,
                    "receipt_sha256": receipt.receipt_sha256,
                    "output_sha256": receipt.output_sha256,
                    "envelope_sha256": receipt.envelope_sha256,
                    "task_input_sha256": receipt.task_input_sha256,
                    "provider_id": receipt.provider_id,
                    "model_id": receipt.model_id,
                    "adapter_version": receipt.adapter_version,
                },
                created_at=receipt.issued_at,
            )
        return self.get_receipt(receipt.receipt_id)

    def record_receipt_verification(
        self,
        receipt_id: str,
        *,
        verification_status: Literal["verified", "rejected"],
        verifier_version: str,
        evidence_sha256: str,
        verified_by: str,
        verified_at: str | None = None,
    ) -> dict[str, Any]:
        """Persist the future verifier's signed decision; this method is not a verifier."""
        if not isinstance(receipt_id, str) or not _IDENTIFIER_RE.fullmatch(receipt_id):
            _fail("receipt_id is malformed.")
        if not isinstance(verification_status, str) or verification_status not in {"verified", "rejected"}:
            _fail("verification_status must be verified or rejected.")
        _text(verifier_version, "verifier_version", maximum=64)
        _sha256(evidence_sha256, "evidence_sha256")
        if not isinstance(verified_by, str) or not _ACTOR_RE.fullmatch(verified_by):
            _fail("verified_by is malformed.")
        at = _timestamp(verified_at or _now(), "verified_at")
        with self._transaction() as connection:
            receipt = connection.execute(
                "SELECT * FROM council_review_receipts WHERE receipt_id=?",
                (receipt_id,),
            ).fetchone()
            if receipt is None:
                raise CouncilReviewNotFound("Execution receipt does not exist.")
            round_row = self._round_row(connection, receipt["round_id"])
            now = _now()
            self._ensure_active(connection, round_row, now)
            if datetime.fromisoformat(at.replace("Z", "+00:00")) > datetime.fromisoformat(
                now.replace("Z", "+00:00")
            ):
                raise CouncilReviewConflict("Receipt verification timestamp cannot be in the future.")
            assignment = connection.execute(
                "SELECT * FROM council_review_assignments WHERE assignment_id=? AND round_id=?",
                (receipt["assignment_id"], receipt["round_id"]),
            ).fetchone()
            if assignment is None:
                raise CouncilReviewNotFound("Execution receipt assignment does not exist.")
            if datetime.fromisoformat(at.replace("Z", "+00:00")) < datetime.fromisoformat(
                receipt["issued_at"].replace("Z", "+00:00")
            ):
                raise CouncilReviewConflict("Receipt verification cannot predate the receipt.")
            if datetime.fromisoformat(at.replace("Z", "+00:00")) >= datetime.fromisoformat(
                assignment["expires_at"].replace("Z", "+00:00")
            ):
                raise CouncilReviewConflict("Receipt verification cannot occur after assignment expiry.")
            try:
                verification_id = str(uuid.uuid4())
                connection.execute(
                    """
                    INSERT INTO council_review_receipt_verifications(
                        verification_id, receipt_id, verification_status, verifier_version,
                        evidence_sha256, verified_by, verified_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        verification_id, receipt_id, verification_status, verifier_version,
                        evidence_sha256, verified_by, at,
                    ),
                )
            except sqlite3.IntegrityError:
                raise CouncilReviewConflict("Execution receipt was already verified or rejected.") from None
            self._append_event(
                connection,
                round_id=receipt["round_id"],
                event_type=(
                    "execution_receipt_verified"
                    if verification_status == "verified"
                    else "execution_receipt_rejected"
                ),
                actor=verified_by,
                payload={
                    "receipt_id": receipt_id,
                    "verification_id": verification_id,
                    "verification_status": verification_status,
                    "verifier_version": verifier_version,
                    "evidence_sha256": evidence_sha256,
                },
                created_at=at,
            )
        return self.get_receipt(receipt_id)

    @staticmethod
    def _validated_findings(
        findings: Sequence[CouncilFinding],
    ) -> tuple[str, str, tuple[CouncilFinding, ...]]:
        if isinstance(findings, (str, bytes)) or not isinstance(findings, Sequence):
            _fail("findings must be a sequence of CouncilFinding values.")
        if len(findings) > _MAX_FINDINGS:
            _fail("Vote exceeds the maximum finding count.")
        if any(not isinstance(item, CouncilFinding) for item in findings):
            _fail("findings may contain only validated CouncilFinding values.")
        ids = [item.finding_id for item in findings]
        if len(ids) != len(set(ids)):
            _fail("finding_id values must be unique within one vote.")
        canonical, digest = _canonical_json(
            [item.to_dict() for item in findings],
            "vote findings",
            maximum=_MAX_FINDINGS_BYTES,
        )
        return canonical, digest, tuple(findings)

    @staticmethod
    def _validated_artifacts(artifact_sha256s: Sequence[str]) -> tuple[str, ...]:
        if (
            isinstance(artifact_sha256s, (str, bytes))
            or not isinstance(artifact_sha256s, Sequence)
            or len(artifact_sha256s) > _MAX_ARTIFACTS
        ):
            _fail("artifact_sha256s must be a bounded sequence.")
        artifacts = tuple(_sha256(item, "artifact SHA-256") for item in artifact_sha256s)
        if len(artifacts) != len(set(artifacts)):
            _fail("artifact SHA-256 references cannot be duplicated.")
        return tuple(sorted(artifacts))

    def record_vote(
        self,
        round_id: str,
        *,
        identity: AuthenticatedReviewerContext,
        outcome: Literal["approve", "changes_requested", "blocked"],
        findings: Sequence[CouncilFinding],
        artifact_sha256s: Sequence[str],
        execution_receipt_id: str,
        submitted_by: str,
        created_at: str | None = None,
    ) -> dict[str, Any]:
        """Record one vote only after server-side auth and receipt verification."""
        _uuid(round_id, "round_id")
        if not isinstance(identity, AuthenticatedReviewerContext):
            raise CouncilReviewForbidden("Vote requires server-derived authenticated reviewer context.")
        if not isinstance(outcome, str) or outcome not in _VOTE_OUTCOMES:
            _fail("Vote outcome is unsupported.")
        if not isinstance(submitted_by, str) or not _ACTOR_RE.fullmatch(submitted_by):
            _fail("submitted_by is malformed.")
        if not isinstance(execution_receipt_id, str) or not _IDENTIFIER_RE.fullmatch(execution_receipt_id):
            _fail("execution_receipt_id is malformed.")
        findings_json, findings_sha256, normalized_findings = self._validated_findings(findings)
        artifacts = self._validated_artifacts(artifact_sha256s)
        artifacts_json = canonical_json_bytes(list(artifacts)).decode("utf-8")
        at = _timestamp(created_at or _now(), "created_at")

        with self._transaction() as connection:
            round_row = self._round_row(connection, round_id)
            now = _now()
            self._ensure_active(connection, round_row, now)
            assignment = connection.execute(
                "SELECT * FROM council_review_assignments WHERE round_id=? AND role=?",
                (round_id, identity.role),
            ).fetchone()
            if assignment is None:
                raise CouncilReviewNotFound("Authenticated reviewer has no assignment in this round.")
            # Registry and Council ledger share one SQLite database. Check the current
            # enabled profile under this same write transaction so pause/reconfiguration
            # cannot race the immutable vote commit.
            registry_table = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='agent_registry'"
            ).fetchone()
            if registry_table is None:
                raise CouncilReviewForbidden(
                    "The owner-managed reviewer registry is unavailable in the Council ledger database."
                )
            registry_profile = connection.execute(
                """
                SELECT agent_id, role, provider, model, adapter_version, status, version
                FROM agent_registry
                WHERE agent_id=?
                """,
                (assignment["agent_id"],),
            ).fetchone()
            if (
                registry_profile is None
                or registry_profile["status"] != "enabled"
                or registry_profile["agent_id"] != assignment["agent_id"]
                or registry_profile["role"] != assignment["role"]
                or registry_profile["provider"] != assignment["provider_id"]
                or registry_profile["model"] != assignment["model_id"]
                or registry_profile["adapter_version"] != assignment["adapter_version"]
                or registry_profile["version"] != assignment["registry_version"]
            ):
                raise CouncilReviewForbidden(
                    "Current enabled reviewer registry state does not match the immutable assignment."
                )
            expected_identity = (
                assignment["agent_id"],
                assignment["role"],
                assignment["credential_id"],
                assignment["run_id"],
                assignment["correlation_id"],
                assignment["registry_version"],
                assignment["provider_id"],
                assignment["model_id"],
                assignment["adapter_version"],
            )
            supplied_identity = (
                identity.agent_id,
                identity.role,
                identity.credential_id,
                identity.run_id,
                identity.correlation_id,
                identity.registry_version,
                identity.provider_id,
                identity.model_id,
                identity.adapter_version,
            )
            if supplied_identity != expected_identity:
                raise CouncilReviewForbidden(
                    "Authenticated identity/run/registry/provider snapshot does not match the assignment."
                )
            if (
                datetime.fromisoformat(at.replace("Z", "+00:00")) < datetime.fromisoformat(
                    assignment["assigned_at"].replace("Z", "+00:00")
                )
                or datetime.fromisoformat(at.replace("Z", "+00:00")) > datetime.fromisoformat(
                    now.replace("Z", "+00:00")
                )
                or datetime.fromisoformat(at.replace("Z", "+00:00")) >= datetime.fromisoformat(
                    assignment["expires_at"].replace("Z", "+00:00")
                )
            ):
                raise CouncilReviewConflict("Vote timestamp is outside the active assignment window.")
            receipt = connection.execute(
                """
                SELECT r.*, v.verification_status, v.verifier_version, v.evidence_sha256
                FROM council_review_receipts r
                LEFT JOIN council_review_receipt_verifications v ON v.receipt_id=r.receipt_id
                WHERE r.receipt_id=? AND r.assignment_id=? AND r.round_id=?
                """,
                (execution_receipt_id, assignment["assignment_id"], round_id),
            ).fetchone()
            if receipt is None:
                raise CouncilReviewNotFound("Execution receipt is not bound to this assignment.")
            if receipt["verification_status"] != "verified":
                raise CouncilReviewForbidden("Execution receipt has not passed the trusted verifier.")
            if (
                receipt["envelope_sha256"] != round_row["envelope_sha256"]
                or receipt["task_input_sha256"] != assignment["task_input_sha256"]
                or receipt["provider_id"] != assignment["provider_id"]
                or receipt["model_id"] != assignment["model_id"]
                or receipt["adapter_version"] != assignment["adapter_version"]
            ):
                raise CouncilReviewForbidden("Verified receipt is stale or mismatched to the assignment.")
            vote_id = str(uuid.uuid4())
            try:
                connection.execute(
                    """
                    INSERT INTO council_review_votes(
                        vote_id, round_id, assignment_id, envelope_sha256, agent_id, credential_id, role,
                        run_id, registry_version, outcome, findings_json, findings_sha256,
                        artifact_sha256s_json, receipt_id, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        vote_id, round_id, assignment["assignment_id"], round_row["envelope_sha256"],
                        identity.agent_id, identity.credential_id, identity.role,
                        identity.run_id, identity.registry_version,
                        outcome, findings_json, findings_sha256, artifacts_json,
                        execution_receipt_id, at,
                    ),
                )
            except sqlite3.IntegrityError:
                raise CouncilReviewConflict("Reviewer, assignment, run or execution receipt already voted.") from None
            self._append_event(
                connection,
                round_id=round_id,
                event_type="vote_recorded",
                actor=submitted_by,
                payload={
                    "vote_id": vote_id,
                    "assignment_id": assignment["assignment_id"],
                    "agent_id": identity.agent_id,
                    "role": identity.role,
                    "run_id": identity.run_id,
                    "registry_version": identity.registry_version,
                    "outcome": outcome,
                    "findings_sha256": findings_sha256,
                    "artifact_sha256s": list(artifacts),
                    "execution_receipt_id": execution_receipt_id,
                    "receipt_sha256": receipt["receipt_sha256"],
                    "receipt_verification_sha256": receipt["evidence_sha256"],
                },
                created_at=at,
            )
        return self.get_vote(vote_id)

    @staticmethod
    def _final_decision_trust_blockers(
        connection: sqlite3.Connection,
        *,
        round_id: str,
        envelope: CouncilReviewEnvelope,
        evidence: VerifiedCouncilReviewEvidence,
    ) -> list[str]:
        """Require three consumed role identities and three verified signed receipts.

        OIDC JWT/run/evidence validation is completed before the immutable admission
        record is written. Ed25519 verification and settled-reservation checks are
        completed by CouncilExecutionReceiptVerifier before the vote is persisted.
        This final gate requires those append-only records to exist and to bind exactly
        to the same assignment, vote, receipt, source and current evidence snapshot.
        """
        blockers: set[str] = set()
        tables = {
            row["name"]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name IN (?, ?, ?)",
                (
                    "council_review_oidc_jti_uses",
                    "council_execution_receipt_signatures",
                    "council_review_receipt_verifications",
                ),
            ).fetchall()
        }
        if "council_review_oidc_jti_uses" not in tables:
            blockers.add("three_role_oidc_admissions_missing")
        if "council_execution_receipt_signatures" not in tables:
            blockers.add("three_signed_execution_receipts_missing")
        if "council_review_oidc_jti_uses" not in tables:
            return sorted(blockers)
        signature_store_available = "council_execution_receipt_signatures" in tables

        assignments = connection.execute(
            "SELECT * FROM council_review_assignments WHERE round_id=? ORDER BY role",
            (round_id,),
        ).fetchall()
        votes = connection.execute(
            "SELECT * FROM council_review_votes WHERE round_id=? ORDER BY role",
            (round_id,),
        ).fetchall()
        assignments_by_role = {row["role"]: row for row in assignments}
        votes_by_assignment = {row["assignment_id"]: row for row in votes}
        if set(assignments_by_role) != _REVIEW_ROLES or len(votes) != 3:
            blockers.add("three_role_unanimous_votes_missing")
            return sorted(blockers)

        repo = envelope.repository_full_name
        merge_ref = f"refs/pull/{envelope.pull_request_number}/merge"
        expected_caller_ref = (
            f"{repo}/.github/workflows/council-review-dispatch.yml@{merge_ref}"
        )
        expected_candidate_deployments = canonical_json_bytes(
            list(evidence.candidate_head_deployment_ids)
        ).decode("utf-8")

        for role in sorted(_REVIEW_ROLES):
            assignment = assignments_by_role[role]
            vote = votes_by_assignment.get(assignment["assignment_id"])
            if (
                vote is None
                or vote["round_id"] != round_id
                or vote["role"] != role
                or vote["agent_id"] != assignment["agent_id"]
                or vote["credential_id"] != assignment["credential_id"]
                or vote["run_id"] != assignment["run_id"]
                or vote["outcome"] != "approve"
            ):
                blockers.add("three_role_unanimous_votes_missing")
                continue

            admission = connection.execute(
                """
                SELECT * FROM council_review_oidc_jti_uses
                WHERE round_id=? AND assignment_id=? AND role=?
                """,
                (round_id, assignment["assignment_id"], role),
            ).fetchone()
            if admission is None:
                blockers.add("three_role_oidc_admissions_missing")
                continue

            expected_admission = {
                "agent_id": assignment["agent_id"],
                "credential_id": assignment["credential_id"],
                "run_id": assignment["run_id"],
                "repository_full_name": repo,
                "repository_id": evidence.repository_id,
                "pull_request_number": envelope.pull_request_number,
                "base_ref": envelope.base_ref,
                "base_sha": envelope.base_sha,
                "head_ref": envelope.head_ref,
                "head_sha": envelope.head_sha,
                "caller_workflow_ref": expected_caller_ref,
                "source_evidence_sha256": evidence.source_evidence_sha256,
                "check_inventory_sha256": evidence.check_inventory_sha256,
                "policy_evidence_sha256": evidence.policy_evidence_sha256,
                "admission_evidence_sha256": evidence.sha256,
                "ci_run_id": evidence.ci_run_id,
                "ci_run_attempt": evidence.ci_run_attempt,
                "codeql_run_id": evidence.codeql_run_id,
                "codeql_run_attempt": evidence.codeql_run_attempt,
                "ruleset_id": evidence.ruleset_id,
                "ruleset_updated_at": evidence.ruleset_updated_at,
                "deployment_inventory_complete": 1,
                "candidate_head_deployment_ids_json": expected_candidate_deployments,
            }
            if any(admission[key] != expected for key, expected in expected_admission.items()):
                blockers.add("three_role_oidc_admissions_mismatch")
                continue
            reusable_prefix = (
                f"{repo}/.github/workflows/council-review-{role}.yml@"
            )
            reusable_sha = admission["job_workflow_ref"].removeprefix(reusable_prefix)
            if (
                admission["workflow_run_id"] < 1
                or admission["workflow_run_attempt"] < 1
                or not re.fullmatch(r"[0-9a-f]{40}", admission["caller_sha"])
                or not re.fullmatch(r"[0-9a-f]{40}", admission["workflow_sha"])
                or not admission["job_workflow_ref"].startswith(reusable_prefix)
                or not re.fullmatch(r"[0-9a-f]{40}", reusable_sha)
            ):
                blockers.add("three_role_oidc_admissions_mismatch")
                continue

            receipt = connection.execute(
                """
                SELECT r.*, v.verification_status, v.evidence_sha256 AS verified_evidence_sha256
                FROM council_review_receipts r
                LEFT JOIN council_review_receipt_verifications v ON v.receipt_id=r.receipt_id
                WHERE r.receipt_id=? AND r.round_id=? AND r.assignment_id=?
                """,
                (vote["receipt_id"], round_id, assignment["assignment_id"]),
            ).fetchone()
            signed = (
                connection.execute(
                    """
                    SELECT * FROM council_execution_receipt_signatures
                    WHERE receipt_id=?
                    """,
                    (vote["receipt_id"],),
                ).fetchone()
                if signature_store_available
                else None
            )
            if (
                receipt is None
                or receipt["verification_status"] != "verified"
                or signed is None
                or signed["evidence_sha256"] != receipt["receipt_sha256"]
                or receipt["verified_evidence_sha256"] != receipt["receipt_sha256"]
            ):
                blockers.add("three_signed_execution_receipts_missing")
                continue
            try:
                signed_document = json.loads(signed["signed_document_json"])
                signed_bytes = canonical_json_bytes(signed_document)
                payload = signed_document.get("payload")
                signature_document_valid = (
                    signed_document.get("schema_version") == 1
                    and isinstance(signed_document.get("key_id"), str)
                    and bool(signed_document.get("key_id"))
                    and isinstance(signed_document.get("signature"), str)
                    and bool(signed_document.get("signature"))
                    and isinstance(payload, dict)
                    and signed_bytes.decode("utf-8") == signed["signed_document_json"]
                    and hashlib.sha256(signed_bytes).hexdigest() == signed["evidence_sha256"]
                )
            except (TypeError, ValueError, UnicodeDecodeError, json.JSONDecodeError):
                signature_document_valid = False
                payload = None
            expected_receipt_payload = {
                "receipt_id": vote["receipt_id"],
                "round_id": round_id,
                "assignment_id": assignment["assignment_id"],
                "envelope_sha256": envelope.sha256,
                "task_input_sha256": assignment["task_input_sha256"],
                "task_contract_sha256": assignment["task_contract_sha256"],
                "agent_id": assignment["agent_id"],
                "credential_id": assignment["credential_id"],
                "role": role,
                "run_id": assignment["run_id"],
                "correlation_id": assignment["correlation_id"],
                "registry_version": assignment["registry_version"],
                "provider_id": assignment["provider_id"],
                "model_id": assignment["model_id"],
                "adapter_version": assignment["adapter_version"],
                "source_sha": envelope.head_sha,
            }
            if (
                not signature_document_valid
                or any(payload.get(key) != expected for key, expected in expected_receipt_payload.items())
                or receipt["envelope_sha256"] != envelope.sha256
                or receipt["task_input_sha256"] != assignment["task_input_sha256"]
                or receipt["provider_id"] != assignment["provider_id"]
                or receipt["model_id"] != assignment["model_id"]
                or receipt["adapter_version"] != assignment["adapter_version"]
            ):
                blockers.add("three_signed_execution_receipts_mismatch")

        return sorted(blockers)

    def record_decision(
        self,
        round_id: str,
        *,
        envelope: CouncilReviewEnvelope,
        evidence: VerifiedCouncilReviewEvidence,
        decided_by: str,
        decided_at: str | None = None,
    ) -> dict[str, Any]:
        """Persist a deterministic decision only from unanimous, independently bound evidence.

        The affirmative value is merge consideration only. It never grants merge or
        deployment authority. The three immutable OIDC admissions and signed receipt
        records must match the exact current source/check/policy evidence and votes.
        """
        _uuid(round_id, "round_id")
        if not isinstance(envelope, CouncilReviewEnvelope):
            _fail("A validated immutable review envelope is required.")
        if not isinstance(evidence, VerifiedCouncilReviewEvidence):
            _fail("Verified source, check and policy evidence is required.")
        evidence.assert_matches(envelope)
        if not isinstance(decided_by, str) or not _ACTOR_RE.fullmatch(decided_by):
            _fail("decided_by is malformed.")
        at = _timestamp(decided_at or _now(), "decided_at")
        decision_time = datetime.fromisoformat(at.replace("Z", "+00:00"))
        now_time = datetime.fromisoformat(_now().replace("Z", "+00:00"))
        if decision_time > now_time:
            raise CouncilReviewConflict("Decision timestamp cannot be in the future.")
        freshness_fields = (
            ("source", evidence.source_verified_at),
            ("checks", evidence.checks_verified_at),
            ("policy", evidence.policy_verified_at),
            ("combined", evidence.verified_at),
        )
        stale_evidence_fields: list[str] = []
        for label, value in freshness_fields:
            observed = datetime.fromisoformat(_timestamp(value, f"evidence.{label}_verified_at").replace("Z", "+00:00"))
            age_seconds = (decision_time - observed).total_seconds()
            if age_seconds < 0 or age_seconds > _MAX_FINAL_DECISION_EVIDENCE_AGE_SECONDS:
                stale_evidence_fields.append(label)

        with self._transaction() as connection:
            round_row = self._round_row(connection, round_id)
            if (
                round_row["envelope_sha256"] != envelope.sha256
                or round_row["envelope_json"] != envelope.canonical_bytes.decode("utf-8")
            ):
                raise CouncilReviewForbidden("Decision envelope does not match the immutable round source.")
            existing = connection.execute(
                "SELECT * FROM council_review_decisions WHERE round_id=?",
                (round_id,),
            ).fetchone()
            if existing is not None:
                if (
                    existing["envelope_sha256"] == envelope.sha256
                    and existing["evidence_sha256"] == evidence.sha256
                    and existing["policy_version"] == round_row["policy_version"]
                ):
                    return self.get_decision(round_id)
                raise CouncilReviewConflict(
                    "The round already has a different immutable decision; create a new review round."
                )

            status = self._round_status_in_connection(connection, round_row, at)
            if stale_evidence_fields:
                decision = "stale"
                reasons = ["fresh_evidence_required:" + ",".join(sorted(stale_evidence_fields))]
            elif status == "stale":
                decision = "stale"
                reasons = ["round_invalidated"]
            elif status == "expired":
                decision = "stale"
                reasons = ["round_expired"]
            elif status == "changes_requested":
                decision = "changes_requested"
                reasons = ["council_changes_requested"]
            elif status == "blocked":
                decision = "blocked"
                reasons = ["council_requirements_blocked"]
            elif status == "ready_for_evaluation":
                reasons = self._final_decision_trust_blockers(
                    connection,
                    round_id=round_id,
                    envelope=envelope,
                    evidence=evidence,
                )
                decision = "blocked" if reasons else "approved_for_merge_consideration"
            else:
                raise CouncilReviewConflict(
                    "A final council decision cannot be recorded before the round reaches a terminal review state."
                )

            policy_version = round_row["policy_version"]
            decision_document = {
                "schema_version": 1,
                "round_id": round_id,
                "envelope_sha256": envelope.sha256,
                "policy_version": policy_version,
                "decision": decision,
                "reasons": reasons,
                "evidence_sha256": evidence.sha256,
            }
            decision_bytes = canonical_json_bytes(decision_document)
            decision_sha256 = hashlib.sha256(decision_bytes).hexdigest()
            decision_id = str(uuid.uuid5(_DECISION_NAMESPACE, decision_sha256))
            reasons_json = canonical_json_bytes(reasons).decode("utf-8")
            connection.execute(
                """
                INSERT INTO council_review_decisions(
                    decision_id, round_id, envelope_sha256, policy_version,
                    decision, reasons_json, evidence_sha256, decided_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    decision_id, round_id, envelope.sha256, policy_version,
                    decision, reasons_json, evidence.sha256, at,
                ),
            )
            self._append_event(
                connection,
                round_id=round_id,
                event_type="round_decision_recorded",
                actor=decided_by,
                payload={
                    **decision_document,
                    "decision_id": decision_id,
                    "decision_sha256": decision_sha256,
                },
                created_at=at,
            )
        return self.get_decision(round_id)

    def invalidate_round(
        self,
        round_id: str,
        *,
        reason_code: str,
        evidence_sha256: str,
        invalidated_by: str,
        invalidated_at: str | None = None,
    ) -> dict[str, Any]:
        _uuid(round_id, "round_id")
        if not isinstance(reason_code, str) or reason_code not in _INVALIDATION_REASONS:
            _fail("reason_code is not an allowed invalidation code.")
        _sha256(evidence_sha256, "evidence_sha256")
        if not isinstance(invalidated_by, str) or not _ACTOR_RE.fullmatch(invalidated_by):
            _fail("invalidated_by is malformed.")
        at = _timestamp(invalidated_at or _now(), "invalidated_at")
        with self._transaction() as connection:
            self._round_row(connection, round_id)
            exists = connection.execute(
                "SELECT 1 FROM council_review_events WHERE round_id=? AND event_type='round_invalidated'",
                (round_id,),
            ).fetchone()
            if exists is not None:
                raise CouncilReviewConflict("Round invalidation is append-once; create a new round.")
            self._append_event(
                connection,
                round_id=round_id,
                event_type="round_invalidated",
                actor=invalidated_by,
                payload={"reason_code": reason_code, "evidence_sha256": evidence_sha256},
                created_at=at,
            )
        return self.get_round(round_id)

    def get_active_round_for_pull_request(
        self,
        repository_full_name: str,
        pull_request_number: int,
    ) -> dict[str, Any]:
        """Resolve the sole active immutable review round for one exact repository PR.

        Old, expired, invalidated and decided rounds are ignored. Ambiguous active
        rounds fail closed instead of allowing a workflow to guess which source
        envelope should receive its authenticated identity.
        """
        if (
            not isinstance(repository_full_name, str)
            or not re.fullmatch(r"^[A-Za-z0-9_.-]{1,39}/[A-Za-z0-9_.-]{1,100}$", repository_full_name)
        ):
            _fail("repository_full_name must be a valid owner/repository slug.")
        if (
            isinstance(pull_request_number, bool)
            or not isinstance(pull_request_number, int)
            or pull_request_number < 1
        ):
            _fail("pull_request_number must be a positive integer.")

        observed_at = _timestamp(_now(), "observed_at")
        with closing(self._connect()) as connection:
            connection.execute("BEGIN")
            rows = connection.execute(
                """
                SELECT * FROM council_review_rounds
                WHERE repository_full_name=? AND pull_request_number=?
                ORDER BY created_at DESC, round_id DESC
                """,
                (repository_full_name, pull_request_number),
            ).fetchall()
            active_round_ids = [
                row["round_id"]
                for row in rows
                if self._round_status_in_connection(connection, row, observed_at)
                in {"awaiting_assignments", "awaiting_votes"}
            ]
            connection.commit()

        if not active_round_ids:
            raise CouncilReviewNotFound("No active Council review round exists for this pull request.")
        if len(active_round_ids) != 1:
            raise CouncilReviewConflict("Multiple active Council review rounds make this pull request ambiguous.")
        return self.get_round(active_round_ids[0])

    def get_round(self, round_id: str) -> dict[str, Any]:
        _uuid(round_id, "round_id")
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT * FROM council_review_rounds WHERE round_id=?",
                (round_id,),
            ).fetchone()
        if row is None:
            raise CouncilReviewNotFound("Council review round does not exist.")
        result = dict(row)
        result["envelope"] = json.loads(result.pop("envelope_json"))
        result["status"] = self.get_round_status(round_id)
        return result

    def get_assignment(self, assignment_id: str) -> dict[str, Any]:
        _uuid(assignment_id, "assignment_id")
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT * FROM council_review_assignments WHERE assignment_id=?",
                (assignment_id,),
            ).fetchone()
        if row is None:
            raise CouncilReviewNotFound("Council review assignment does not exist.")
        result = dict(row)
        result["read_only_scopes"] = json.loads(result.pop("read_only_scopes_json"))
        return result

    def get_assignment_by_run_id(self, run_id: str) -> dict[str, Any] | None:
        """Return the immutable reviewer assignment bound to a source-bound run ID."""
        _uuid(run_id, "run_id")
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT assignment_id FROM council_review_assignments WHERE run_id=?",
                (run_id,),
            ).fetchone()
        if row is None:
            return None
        return self.get_assignment(row["assignment_id"])

    def get_receipt(self, receipt_id: str) -> dict[str, Any]:
        with closing(self._connect()) as connection:
            row = connection.execute(
                """
                SELECT r.*, v.verification_status, v.verifier_version,
                       v.evidence_sha256 AS verification_evidence_sha256,
                       v.verified_by, v.verified_at
                FROM council_review_receipts r
                LEFT JOIN council_review_receipt_verifications v ON v.receipt_id=r.receipt_id
                WHERE r.receipt_id=?
                """,
                (receipt_id,),
            ).fetchone()
        if row is None:
            raise CouncilReviewNotFound("Council execution receipt does not exist.")
        return dict(row)

    def get_vote(self, vote_id: str) -> dict[str, Any]:
        _uuid(vote_id, "vote_id")
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT * FROM council_review_votes WHERE vote_id=?",
                (vote_id,),
            ).fetchone()
        if row is None:
            raise CouncilReviewNotFound("Council review vote does not exist.")
        result = dict(row)
        result["findings"] = json.loads(result.pop("findings_json"))
        result["artifact_sha256s"] = json.loads(result.pop("artifact_sha256s_json"))
        return result

    def get_decision(self, round_id: str, *, missing_ok: bool = False) -> dict[str, Any] | None:
        _uuid(round_id, "round_id")
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT * FROM council_review_decisions WHERE round_id=?",
                (round_id,),
            ).fetchone()
        if row is None:
            if missing_ok:
                return None
            raise CouncilReviewNotFound("Council review decision does not exist.")
        result = dict(row)
        try:
            reasons = json.loads(result["reasons_json"])
        except (TypeError, json.JSONDecodeError):
            _fail("Stored council decision reasons are malformed.")
        if not isinstance(reasons, list) or any(not isinstance(item, str) for item in reasons):
            _fail("Stored council decision reasons are malformed.")
        if canonical_json_bytes(reasons).decode("utf-8") != result["reasons_json"]:
            _fail("Stored council decision reasons are not canonical.")
        decision_document = {
            "schema_version": 1,
            "round_id": result["round_id"],
            "envelope_sha256": result["envelope_sha256"],
            "policy_version": result["policy_version"],
            "decision": result["decision"],
            "reasons": reasons,
            "evidence_sha256": result["evidence_sha256"],
        }
        decision_sha256 = hashlib.sha256(canonical_json_bytes(decision_document)).hexdigest()
        expected_id = str(uuid.uuid5(_DECISION_NAMESPACE, decision_sha256))
        if result["decision_id"] != expected_id:
            _fail("Stored council decision ID does not match its deterministic content digest.")
        result["reasons"] = reasons
        result["decision_sha256"] = decision_sha256
        return result

    def list_assignments(self, round_id: str) -> list[dict[str, Any]]:
        _uuid(round_id, "round_id")
        with closing(self._connect()) as connection:
            rows = connection.execute(
                "SELECT assignment_id FROM council_review_assignments WHERE round_id=? ORDER BY role",
                (round_id,),
            ).fetchall()
        return [self.get_assignment(row["assignment_id"]) for row in rows]

    def list_votes(self, round_id: str) -> list[dict[str, Any]]:
        _uuid(round_id, "round_id")
        with closing(self._connect()) as connection:
            rows = connection.execute(
                "SELECT vote_id FROM council_review_votes WHERE round_id=? ORDER BY role",
                (round_id,),
            ).fetchall()
        return [self.get_vote(row["vote_id"]) for row in rows]

    def list_events(self, round_id: str) -> list[dict[str, Any]]:
        _uuid(round_id, "round_id")
        with closing(self._connect()) as connection:
            rows = connection.execute(
                """
                SELECT * FROM council_review_events
                WHERE round_id=? ORDER BY sequence
                """,
                (round_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    @staticmethod
    def _round_status_in_connection(
        connection: sqlite3.Connection,
        round_row: sqlite3.Row,
        observed_at: str,
    ) -> str:
        round_id = round_row["round_id"]
        invalidated = connection.execute(
            """
            SELECT 1 FROM council_review_events
            WHERE round_id=? AND event_type='round_invalidated' LIMIT 1
            """,
            (round_id,),
        ).fetchone()
        if invalidated is not None:
            return "stale"
        if datetime.fromisoformat(observed_at.replace("Z", "+00:00")) >= datetime.fromisoformat(
            round_row["expires_at"].replace("Z", "+00:00")
        ):
            return "expired"
        decision = connection.execute(
            "SELECT decision FROM council_review_decisions WHERE round_id=?",
            (round_id,),
        ).fetchone()
        if decision is not None:
            return str(decision["decision"])
        receipt_rejected = connection.execute(
            """
            SELECT 1 FROM council_review_receipt_verifications v
            JOIN council_review_receipts r ON r.receipt_id=v.receipt_id
            WHERE r.round_id=? AND v.verification_status='rejected' LIMIT 1
            """,
            (round_id,),
        ).fetchone()
        if receipt_rejected is not None:
            return "blocked"
        assignments = connection.execute(
            "SELECT * FROM council_review_assignments WHERE round_id=?",
            (round_id,),
        ).fetchall()
        votes = connection.execute(
            "SELECT * FROM council_review_votes WHERE round_id=?",
            (round_id,),
        ).fetchall()
        if {row["role"] for row in assignments} != _REVIEW_ROLES:
            return "awaiting_assignments"
        if len(votes) != 3:
            if any(row["outcome"] == "blocked" for row in votes):
                return "blocked"
            if any(row["outcome"] == "changes_requested" for row in votes):
                return "changes_requested"
            return "awaiting_votes"
        if any(row["outcome"] == "blocked" for row in votes):
            return "blocked"
        if any(row["outcome"] == "changes_requested" for row in votes):
            return "changes_requested"
        if any(
            finding["severity"] in {"high", "critical"}
            for vote in votes
            for finding in json.loads(vote["findings_json"])
        ):
            return "blocked"
        receipts = connection.execute(
            """
            SELECT r.provider_id, r.model_id, r.adapter_version,
                   v.verification_status
            FROM council_review_receipts r
            JOIN council_review_receipt_verifications v ON v.receipt_id=r.receipt_id
            WHERE r.round_id=? AND v.verification_status='verified'
            """,
            (round_id,),
        ).fetchall()
        if len(receipts) != 3:
            return "blocked"
        lineages = {
            (row["provider_id"], row["model_id"], row["adapter_version"])
            for row in receipts
        }
        if len(lineages) < 2:
            return "blocked"
        return "ready_for_evaluation"

    def get_round_status(self, round_id: str, *, observed_at: str | None = None) -> str:
        """Return advisory ledger state; this is never merge or deployment eligibility."""
        _uuid(round_id, "round_id")
        at = _timestamp(observed_at or _now(), "observed_at")
        with closing(self._connect()) as connection:
            round_row = self._round_row(connection, round_id)
            return self._round_status_in_connection(connection, round_row, at)

    def get_snapshot(self, round_id: str) -> dict[str, Any]:
        _uuid(round_id, "round_id")
        return {
            "round": self.get_round(round_id),
            "assignments": self.list_assignments(round_id),
            "votes": self.list_votes(round_id),
            "decision": self.get_decision(round_id, missing_ok=True),
            "events": self.list_events(round_id),
        }

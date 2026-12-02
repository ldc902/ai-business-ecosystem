from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import unicodedata
import uuid
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from .artifact_evidence import ArtifactEvidenceError, ReadOnlyArtifactEvidenceReader
from .config import ensure_database_directory
from .github_actions_provenance import (
    GitHubActionsRunVerifier,
    GitHubActionsUnavailable,
    GitHubActionsVerificationError,
)
from .privacy import ProviderDataPolicyError, require_provider_safe_texts


_UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)
_SOURCE_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_IDEMPOTENCY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_BUILD_SCHEMA = "ai-business-ecosystem.build-evidence.v1"
_TEST_SCHEMA = "ai-business-ecosystem.test-evidence.v1"
_COMPLETION_SEMANTICS = "owner_attested_github_actions_metadata_verified"
_MAX_JSON_BYTES = 24_000


class OwnerCompletionError(ValueError):
    """A completion evidence package or lifecycle transition failed validation."""


class OwnerCompletionConflict(OwnerCompletionError):
    """A completion receipt or idempotency key conflicts with existing history."""


class OwnerCompletionNotFound(OwnerCompletionError):
    """The source-bound run, adjudication, transition or work item was not found."""


@dataclass(frozen=True, slots=True)
class OwnerWorkItemCompletion:
    completion_id: str
    run_id: str
    work_item_id: str
    adjudication_id: str
    transition_id: str
    source_branch: str
    source_sha: str
    task_contract_sha256: str
    task_artifact_ref: str
    task_artifact_sha256: str
    repository_full_name: str
    workflow_run_id: int
    workflow_run_url: str
    workflow_id: int
    workflow_name: str
    workflow_path: str
    workflow_event: str
    workflow_run_attempt: int
    workflow_run_created_at: str
    workflow_run_updated_at: str
    workflow_job_names: tuple[str, ...]
    workflow_jobs_sha256: str
    workflow_verification_sha256: str
    workflow_verified_at: str
    build_evidence_ref: str
    build_evidence_sha256: str
    build_command: str
    build_output_ref: str
    build_output_sha256: str
    test_evidence_ref: str
    test_evidence_sha256: str
    test_command: str
    passed_tests: int
    failed_tests: int
    skipped_tests: int
    completion_semantics: str
    automated_ci_attestation_verified: bool
    artifact_signature_verified: bool
    actor: str
    reason: str
    idempotency_key: str
    created_at: str


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _uuid(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _UUID_RE.fullmatch(value):
        raise OwnerCompletionError(f"{field} must be a canonical lowercase UUID.")
    try:
        if str(uuid.UUID(value)) != value:
            raise ValueError
    except (TypeError, ValueError, AttributeError):
        raise OwnerCompletionError(f"{field} must be a canonical lowercase UUID.") from None
    return value


def _safe_text(value: Any, field: str, minimum: int, maximum: int) -> str:
    if not isinstance(value, str):
        raise OwnerCompletionError(f"{field} must be text.")
    normalized = unicodedata.normalize("NFKC", value).strip()
    try:
        normalized.encode("utf-8", "strict")
    except UnicodeEncodeError:
        raise OwnerCompletionError(f"{field} must be valid UTF-8 text.") from None
    if (
        not minimum <= len(normalized) <= maximum
        or any(ord(char) < 32 and char not in "\n\t" for char in normalized)
        or any(ord(char) == 127 for char in normalized)
    ):
        raise OwnerCompletionError(f"{field} must contain {minimum}-{maximum} safe characters.")
    return normalized


def _canonical_json(value: Any) -> tuple[str, int]:
    try:
        encoded = json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        byte_length = len(encoded.encode("utf-8", "strict"))
    except (TypeError, ValueError, UnicodeEncodeError):
        raise OwnerCompletionError("Completion record must contain canonical JSON values.") from None
    if byte_length > _MAX_JSON_BYTES:
        raise OwnerCompletionError("Completion record exceeds the storage size limit.")
    return encoded, byte_length


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"Unsupported JSON constant: {value}")


def _read_evidence_document(
    reader: ReadOnlyArtifactEvidenceReader,
    *,
    artifact_ref: str,
    expected_sha256: str,
    allowlist: list[str],
    schema: str,
    source_sha: str,
    expected_fields: set[str],
) -> tuple[dict[str, Any], str]:
    if not isinstance(expected_sha256, str) or not _SHA256_RE.fullmatch(expected_sha256):
        raise OwnerCompletionError("Evidence SHA-256 value is invalid.")
    try:
        evidence = reader.read_text(artifact_ref, path_allowlist=allowlist)
    except ArtifactEvidenceError:
        raise OwnerCompletionError("Completion evidence is not readable within the exact task allowlist.") from None
    if evidence.sha256 != expected_sha256:
        raise OwnerCompletionError("Completion evidence bytes do not match the supplied SHA-256 digest.")
    try:
        document = json.loads(evidence.text, parse_constant=_reject_json_constant)
    except (TypeError, ValueError, json.JSONDecodeError):
        raise OwnerCompletionError("Completion evidence must be valid UTF-8 JSON.") from None
    if not isinstance(document, dict) or set(document) != expected_fields:
        raise OwnerCompletionError("Completion evidence fields do not match the required schema.")
    if document.get("schema") != schema or document.get("source_sha") != source_sha:
        raise OwnerCompletionError("Completion evidence is not bound to the exact source commit.")
    if document.get("status") != "passed":
        raise OwnerCompletionError("Build and test evidence must both report passed.")
    return document, evidence.sha256


def _completion_from_row(row: sqlite3.Row) -> OwnerWorkItemCompletion:
    try:
        jobs = json.loads(row["workflow_job_names_json"])
    except (TypeError, ValueError):
        raise OwnerCompletionError("Stored completion workflow job names are malformed.") from None
    if not isinstance(jobs, list) or not all(isinstance(item, str) for item in jobs):
        raise OwnerCompletionError("Stored completion workflow job names are malformed.")
    return OwnerWorkItemCompletion(
        completion_id=row["completion_id"],
        run_id=row["run_id"],
        work_item_id=row["work_item_id"],
        adjudication_id=row["adjudication_id"],
        transition_id=row["transition_id"],
        source_branch=row["source_branch"],
        source_sha=row["source_sha"],
        task_contract_sha256=row["task_contract_sha256"],
        task_artifact_ref=row["task_artifact_ref"],
        task_artifact_sha256=row["task_artifact_sha256"],
        repository_full_name=row["repository_full_name"],
        workflow_run_id=row["workflow_run_id"],
        workflow_run_url=row["workflow_run_url"],
        workflow_id=row["workflow_id"],
        workflow_name=row["workflow_name"],
        workflow_path=row["workflow_path"],
        workflow_event=row["workflow_event"],
        workflow_run_attempt=row["workflow_run_attempt"],
        workflow_run_created_at=row["workflow_run_created_at"],
        workflow_run_updated_at=row["workflow_run_updated_at"],
        workflow_job_names=tuple(jobs),
        workflow_jobs_sha256=row["workflow_jobs_sha256"],
        workflow_verification_sha256=row["workflow_verification_sha256"],
        workflow_verified_at=row["workflow_verified_at"],
        build_evidence_ref=row["build_evidence_ref"],
        build_evidence_sha256=row["build_evidence_sha256"],
        build_command=row["build_command"],
        build_output_ref=row["build_output_ref"],
        build_output_sha256=row["build_output_sha256"],
        test_evidence_ref=row["test_evidence_ref"],
        test_evidence_sha256=row["test_evidence_sha256"],
        test_command=row["test_command"],
        passed_tests=row["passed_tests"],
        failed_tests=row["failed_tests"],
        skipped_tests=row["skipped_tests"],
        completion_semantics=row["completion_semantics"],
        automated_ci_attestation_verified=bool(row["automated_ci_attestation_verified"]),
        artifact_signature_verified=bool(row["artifact_signature_verified"]),
        actor=row["actor"],
        reason=row["reason"],
        idempotency_key=row["idempotency_key"],
        created_at=row["created_at"],
    )


class OwnerWorkItemCompletionLedger:
    """Atomically complete an accepted work item using owner-attested evidence and CI metadata.

    The service verifies allowlisted build/test evidence bytes, an exact output digest,
    the latest accepted owner adjudication/transition, and GitHub Actions REST metadata
    for the exact source SHA and both Python matrix jobs. It does not execute build/tests
    or cryptographically authenticate the GitHub workflow or output artifact.
    """

    def __init__(self, database_path: str) -> None:
        if not isinstance(database_path, str) or not database_path.strip():
            raise ValueError("database_path must be a non-empty string.")
        self.database_path = database_path
        ensure_database_directory(database_path)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.database_path, timeout=10.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def _initialize(self) -> None:
        with closing(self._connect()) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS owner_work_item_completions (
                    completion_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL UNIQUE REFERENCES agent_runs(run_id) ON DELETE RESTRICT,
                    work_item_id TEXT NOT NULL UNIQUE REFERENCES portfolio_work_items(work_item_id)
                        ON DELETE RESTRICT,
                    adjudication_id TEXT NOT NULL UNIQUE
                        REFERENCES owner_run_adjudications(adjudication_id) ON DELETE RESTRICT,
                    transition_id TEXT NOT NULL UNIQUE
                        REFERENCES portfolio_owner_adjudication_transitions(transition_id)
                        ON DELETE RESTRICT,
                    source_branch TEXT NOT NULL,
                    source_sha TEXT NOT NULL CHECK (length(source_sha)=40),
                    task_contract_sha256 TEXT NOT NULL CHECK (length(task_contract_sha256)=64),
                    task_artifact_ref TEXT NOT NULL,
                    task_artifact_sha256 TEXT NOT NULL CHECK (length(task_artifact_sha256)=64),
                    repository_full_name TEXT NOT NULL,
                    workflow_run_id INTEGER NOT NULL CHECK (workflow_run_id > 0),
                    workflow_run_url TEXT NOT NULL,
                    workflow_id INTEGER NOT NULL CHECK (workflow_id > 0),
                    workflow_name TEXT NOT NULL,
                    workflow_path TEXT NOT NULL,
                    workflow_event TEXT NOT NULL,
                    workflow_run_attempt INTEGER NOT NULL CHECK (workflow_run_attempt > 0),
                    workflow_run_created_at TEXT NOT NULL,
                    workflow_run_updated_at TEXT NOT NULL,
                    workflow_job_names_json TEXT NOT NULL,
                    workflow_jobs_sha256 TEXT NOT NULL CHECK (length(workflow_jobs_sha256)=64),
                    workflow_verification_sha256 TEXT NOT NULL CHECK (
                        length(workflow_verification_sha256)=64
                    ),
                    workflow_verified_at TEXT NOT NULL,
                    build_evidence_ref TEXT NOT NULL,
                    build_evidence_sha256 TEXT NOT NULL CHECK (length(build_evidence_sha256)=64),
                    build_command TEXT NOT NULL,
                    build_output_ref TEXT NOT NULL,
                    build_output_sha256 TEXT NOT NULL CHECK (length(build_output_sha256)=64),
                    test_evidence_ref TEXT NOT NULL,
                    test_evidence_sha256 TEXT NOT NULL CHECK (length(test_evidence_sha256)=64),
                    test_command TEXT NOT NULL,
                    passed_tests INTEGER NOT NULL CHECK (passed_tests >= 1),
                    failed_tests INTEGER NOT NULL CHECK (failed_tests = 0),
                    skipped_tests INTEGER NOT NULL CHECK (skipped_tests >= 0),
                    completion_semantics TEXT NOT NULL CHECK (
                        completion_semantics='owner_attested_github_actions_metadata_verified'
                    ),
                    automated_ci_attestation_verified INTEGER NOT NULL CHECK (
                        automated_ci_attestation_verified=0
                    ),
                    artifact_signature_verified INTEGER NOT NULL CHECK (artifact_signature_verified=0),
                    actor TEXT NOT NULL CHECK (length(actor) BETWEEN 1 AND 128),
                    reason TEXT NOT NULL CHECK (length(reason) BETWEEN 20 AND 1500),
                    idempotency_key TEXT NOT NULL UNIQUE,
                    request_hash TEXT NOT NULL CHECK (length(request_hash)=64),
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS owner_work_item_completions_run_idx
                    ON owner_work_item_completions(run_id, created_at DESC);

                CREATE TRIGGER IF NOT EXISTS owner_work_item_completions_no_update
                BEFORE UPDATE ON owner_work_item_completions
                BEGIN
                    SELECT RAISE(ABORT, 'owner completion receipts are append-only');
                END;

                CREATE TRIGGER IF NOT EXISTS owner_work_item_completions_no_delete
                BEFORE DELETE ON owner_work_item_completions
                BEGIN
                    SELECT RAISE(ABORT, 'owner completion receipts are append-only');
                END;

                CREATE TRIGGER IF NOT EXISTS portfolio_done_requires_owner_completion_receipt
                BEFORE UPDATE OF status ON portfolio_work_items
                WHEN NEW.status='done' AND OLD.status!='done'
                    AND NOT EXISTS (
                        SELECT 1 FROM owner_work_item_completions completion
                        WHERE completion.work_item_id=OLD.work_item_id
                    )
                BEGIN
                    SELECT RAISE(ABORT, 'work item completion requires an owner completion receipt');
                END;
                """
            )

    def complete(
        self,
        run_id: str,
        *,
        adjudication_id: str,
        workflow_run_id: int,
        build_evidence_ref: str,
        build_evidence_sha256: str,
        test_evidence_ref: str,
        test_evidence_sha256: str,
        actor: str,
        reason: str,
        idempotency_key: str,
        artifact_reader: ReadOnlyArtifactEvidenceReader,
        github_verifier: GitHubActionsRunVerifier,
    ) -> tuple[OwnerWorkItemCompletion, bool, str]:
        clean_run_id = _uuid(run_id, "run_id")
        clean_adjudication_id = _uuid(adjudication_id, "adjudication_id")
        if isinstance(workflow_run_id, bool) or not isinstance(workflow_run_id, int) or workflow_run_id < 1:
            raise OwnerCompletionError("workflow_run_id must be a positive integer.")
        clean_build_ref = _safe_text(build_evidence_ref, "build_evidence_ref", 1, 240)
        clean_test_ref = _safe_text(test_evidence_ref, "test_evidence_ref", 1, 240)
        if clean_build_ref == clean_test_ref:
            raise OwnerCompletionError("Build and test evidence must be separate files.")
        if (
            not isinstance(actor, str)
            or not actor.strip()
            or actor != actor.strip()
            or len(actor) > 128
            or any(ord(char) < 33 or ord(char) == 127 for char in actor)
        ):
            raise OwnerCompletionError("actor must be a configured owner audit identity.")
        try:
            actor.encode("utf-8", "strict")
        except UnicodeEncodeError:
            raise OwnerCompletionError("actor must be valid UTF-8 text.") from None
        if not isinstance(idempotency_key, str) or not _IDEMPOTENCY_RE.fullmatch(idempotency_key):
            raise OwnerCompletionError("idempotency_key is invalid.")
        clean_reason = _safe_text(reason, "reason", 20, 1500)

        try:
            require_provider_safe_texts([actor, clean_reason, clean_build_ref, clean_test_ref, idempotency_key])
        except ProviderDataPolicyError:
            raise OwnerCompletionError("Completion request was blocked by local privacy screening.") from None

        # Read the immutable source/work-item/product identity before external API access.
        with closing(self._connect()) as conn:
            preflight = conn.execute(
                """
                SELECT r.run_id, r.work_item_id, r.source_branch, r.source_sha,
                       r.task_contract_sha256, r.status,
                       w.path_allowlist_json, w.status AS work_status, w.product_id,
                       p.repository_url,
                       o.adjudication_id AS preflight_adjudication_id,
                       o.artifact_ref AS adjudication_artifact_ref,
                       o.artifact_sha256 AS adjudication_artifact_sha256
                FROM agent_runs AS r
                JOIN portfolio_work_items AS w ON w.work_item_id=r.work_item_id
                JOIN portfolio_products AS p ON p.product_id=w.product_id
                LEFT JOIN owner_run_adjudications AS o
                    ON o.run_id=r.run_id AND o.adjudication_id=?
                WHERE r.run_id=?
                """,
                (clean_adjudication_id, clean_run_id),
            ).fetchone()
        if preflight is None:
            raise OwnerCompletionNotFound("Source-bound run, work item or product was not found.")
        if preflight["preflight_adjudication_id"] is None:
            raise OwnerCompletionNotFound("Source-bound owner adjudication was not found for this run.")
        if (
            not isinstance(preflight["adjudication_artifact_ref"], str)
            or not isinstance(preflight["adjudication_artifact_sha256"], str)
            or not _SHA256_RE.fullmatch(preflight["adjudication_artifact_sha256"])
        ):
            raise OwnerCompletionError("Owner adjudication has no valid byte-verified task artifact.")
        if preflight["status"] != "awaiting_review":
            raise OwnerCompletionError("Agent run must remain awaiting_review before completion.")
        if preflight["work_status"] not in {"accepted", "done"}:
            raise OwnerCompletionError("Only an accepted portfolio work item can move to done.")
        source_sha = preflight["source_sha"]
        source_branch = preflight["source_branch"]
        task_contract_sha256 = preflight["task_contract_sha256"]
        task_artifact_ref = preflight["adjudication_artifact_ref"]
        task_artifact_sha256 = preflight["adjudication_artifact_sha256"]
        if task_artifact_ref in {clean_build_ref, clean_test_ref}:
            raise OwnerCompletionError("Build and test evidence must be separate from the adjudicated task artifact.")
        if not isinstance(source_sha, str) or not _SOURCE_SHA_RE.fullmatch(source_sha):
            raise OwnerCompletionError("Agent run does not contain a full canonical source commit SHA.")
        if not isinstance(source_branch, str) or not source_branch or source_branch != source_branch.strip():
            raise OwnerCompletionError("Agent run does not contain a canonical source branch.")
        try:
            allowlist = json.loads(preflight["path_allowlist_json"])
        except (TypeError, ValueError):
            raise OwnerCompletionError("Work-item path allowlist is malformed.") from None
        if (
            not isinstance(allowlist, list)
            or not allowlist
            or not all(isinstance(item, str) for item in allowlist)
        ):
            raise OwnerCompletionError("Work-item path allowlist is invalid.")

        build_doc, build_sha = _read_evidence_document(
            artifact_reader,
            artifact_ref=clean_build_ref,
            expected_sha256=build_evidence_sha256,
            allowlist=allowlist,
            schema=_BUILD_SCHEMA,
            source_sha=source_sha,
            expected_fields={"schema", "source_sha", "status", "command", "output_ref", "output_sha256"},
        )
        test_doc, test_sha = _read_evidence_document(
            artifact_reader,
            artifact_ref=clean_test_ref,
            expected_sha256=test_evidence_sha256,
            allowlist=allowlist,
            schema=_TEST_SCHEMA,
            source_sha=source_sha,
            expected_fields={
                "schema", "source_sha", "status", "command",
                "passed_tests", "failed_tests", "skipped_tests",
            },
        )
        build_command = _safe_text(build_doc["command"], "build command", 1, 500)
        test_command = _safe_text(test_doc["command"], "test command", 1, 500)
        output_ref = _safe_text(build_doc["output_ref"], "build output reference", 1, 240)
        output_sha = build_doc["output_sha256"]
        if not isinstance(output_sha, str) or not _SHA256_RE.fullmatch(output_sha):
            raise OwnerCompletionError("Build output SHA-256 value is invalid.")
        if (
            output_ref not in allowlist
            or output_ref in {clean_build_ref, clean_test_ref, task_artifact_ref}
        ):
            raise OwnerCompletionError("Build output must be distinct from all evidence reports and the task artifact.")
        try:
            output_evidence = artifact_reader.read_text(output_ref, path_allowlist=allowlist)
        except ArtifactEvidenceError:
            raise OwnerCompletionError("Build output is not readable within the exact task allowlist.") from None
        if output_evidence.sha256 != output_sha:
            raise OwnerCompletionError("Build output bytes do not match the build manifest SHA-256.")
        counts = (test_doc["passed_tests"], test_doc["failed_tests"], test_doc["skipped_tests"])
        if any(isinstance(item, bool) or not isinstance(item, int) for item in counts):
            raise OwnerCompletionError("Test counters must be integers.")
        passed_tests, failed_tests, skipped_tests = counts
        if passed_tests < 1 or failed_tests != 0 or skipped_tests < 0:
            raise OwnerCompletionError("Test evidence must report at least one pass and zero failures.")
        try:
            require_provider_safe_texts([build_command, test_command, output_ref])
        except ProviderDataPolicyError:
            raise OwnerCompletionError("Completion evidence was blocked by local privacy screening.") from None

        # Public, read-only GitHub API verification; no token, logs, artifacts, or workflow writes.
        try:
            verified_run = github_verifier.verify(
                repository_url=preflight["repository_url"],
                workflow_run_id=workflow_run_id,
                expected_branch=source_branch,
                expected_sha=source_sha,
            )
        except GitHubActionsVerificationError as exc:
            raise OwnerCompletionError("GitHub Actions run does not match the required CI profile.") from None
        except GitHubActionsUnavailable:
            raise

        request_data = {
            "run_id": clean_run_id,
            "adjudication_id": clean_adjudication_id,
            "task_artifact_ref": preflight["adjudication_artifact_ref"],
            "task_artifact_sha256": preflight["adjudication_artifact_sha256"],
            "workflow_run_id": verified_run.workflow_run_id,
            "workflow_verification_sha256": verified_run.verification_sha256,
            "build_evidence_ref": clean_build_ref,
            "build_evidence_sha256": build_sha,
            "build_command": build_command,
            "build_output_ref": output_ref,
            "build_output_sha256": output_sha,
            "test_evidence_ref": clean_test_ref,
            "test_evidence_sha256": test_sha,
            "test_command": test_command,
            "passed_tests": passed_tests,
            "failed_tests": failed_tests,
            "skipped_tests": skipped_tests,
            "actor": actor,
            "reason": clean_reason,
        }
        request_json, _ = _canonical_json(request_data)
        request_hash = hashlib.sha256(request_json.encode("utf-8", "strict")).hexdigest()
        now = _now()

        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            existing = conn.execute(
                "SELECT * FROM owner_work_item_completions WHERE idempotency_key=?",
                (idempotency_key,),
            ).fetchone()
            if existing is not None:
                record = _completion_from_row(existing)
                if (
                    record.run_id != clean_run_id
                    or record.adjudication_id != clean_adjudication_id
                    or existing["request_hash"] != request_hash
                ):
                    raise OwnerCompletionConflict("Idempotency key belongs to a different completion request.")
                current = conn.execute(
                    "SELECT status FROM portfolio_work_items WHERE work_item_id=?",
                    (record.work_item_id,),
                ).fetchone()
                if current is None:
                    raise OwnerCompletionNotFound("Portfolio work item was not found.")
                conn.commit()
                return record, False, current["status"]

            duplicate = conn.execute(
                """
                SELECT completion_id FROM owner_work_item_completions
                WHERE run_id=? OR work_item_id=? OR adjudication_id=? OR transition_id=(
                    SELECT transition_id FROM portfolio_owner_adjudication_transitions
                    WHERE adjudication_id=?
                )
                """,
                (clean_run_id, preflight["work_item_id"], clean_adjudication_id, clean_adjudication_id),
            ).fetchone()
            if duplicate is not None:
                raise OwnerCompletionConflict("A completion receipt already exists for this run or work item.")

            run = conn.execute(
                """
                SELECT run_id, work_item_id, source_branch, source_sha, task_contract_sha256, status
                FROM agent_runs WHERE run_id=?
                """,
                (clean_run_id,),
            ).fetchone()
            if (
                run is None
                or run["status"] != "awaiting_review"
                or run["work_item_id"] != preflight["work_item_id"]
                or run["source_branch"] != source_branch
                or run["source_sha"] != source_sha
                or run["task_contract_sha256"] != task_contract_sha256
            ):
                raise OwnerCompletionConflict("Agent run identity changed before completion could commit.")

            work = conn.execute(
                """
                SELECT work_item_id, product_id, status, path_allowlist_json
                FROM portfolio_work_items WHERE work_item_id=?
                """,
                (run["work_item_id"],),
            ).fetchone()
            if work is None:
                raise OwnerCompletionNotFound("Linked portfolio work item was not found.")
            if work["status"] != "accepted" or work["path_allowlist_json"] != preflight["path_allowlist_json"]:
                raise OwnerCompletionConflict("Work-item status or allowlist changed before completion could commit.")

            product = conn.execute(
                "SELECT repository_url FROM portfolio_products WHERE product_id=?",
                (work["product_id"],),
            ).fetchone()
            if (
                product is None
                or product["repository_url"] != preflight["repository_url"]
            ):
                raise OwnerCompletionConflict("Registered repository identity changed before completion could commit.")

            adjudication = conn.execute(
                """
                SELECT adjudication_id, run_id, task_contract_sha256, owner_id, verdict,
                       artifact_bytes_verified, artifact_ref, artifact_sha256
                FROM owner_run_adjudications
                WHERE adjudication_id=? AND run_id=?
                """,
                (clean_adjudication_id, clean_run_id),
            ).fetchone()
            if adjudication is None:
                raise OwnerCompletionNotFound("Source-bound owner adjudication was not found.")
            latest_adjudication = conn.execute(
                """
                SELECT adjudication_id FROM owner_run_adjudications
                WHERE run_id=? ORDER BY created_at DESC, rowid DESC LIMIT 1
                """,
                (clean_run_id,),
            ).fetchone()
            if (
                latest_adjudication is None
                or latest_adjudication["adjudication_id"] != clean_adjudication_id
                or adjudication["owner_id"] != actor
                or adjudication["verdict"] != "supports_all_criteria"
                or adjudication["task_contract_sha256"] != task_contract_sha256
                or adjudication["artifact_bytes_verified"] != 1
                or not isinstance(adjudication["artifact_ref"], str)
                or not isinstance(adjudication["artifact_sha256"], str)
                or not _SHA256_RE.fullmatch(adjudication["artifact_sha256"])
            ):
                raise OwnerCompletionError("Completion requires the latest byte-verified all-criteria owner adjudication.")

            task_artifact_ref = adjudication["artifact_ref"]
            task_artifact_sha256 = adjudication["artifact_sha256"]
            if task_artifact_ref not in current_allowlist:
                raise OwnerCompletionError("The adjudicated task artifact is not in the exact work-item allowlist.")
            try:
                task_artifact = artifact_reader.read_text(
                    task_artifact_ref,
                    path_allowlist=current_allowlist,
                )
            except ArtifactEvidenceError:
                raise OwnerCompletionError("The adjudicated task artifact is no longer readable.") from None
            if task_artifact.sha256 != task_artifact_sha256:
                raise OwnerCompletionError("Task artifact bytes changed after owner adjudication.")

            transition = conn.execute(
                """
                SELECT transition_id, work_item_id, adjudication_id, owner_id, new_status
                FROM portfolio_owner_adjudication_transitions
                WHERE adjudication_id=?
                """,
                (clean_adjudication_id,),
            ).fetchone()
            latest_transition = conn.execute(
                """
                SELECT transition_id FROM portfolio_owner_adjudication_transitions
                WHERE work_item_id=? ORDER BY created_at DESC, rowid DESC LIMIT 1
                """,
                (run["work_item_id"],),
            ).fetchone()
            if (
                transition is None
                or latest_transition is None
                or latest_transition["transition_id"] != transition["transition_id"]
                or transition["work_item_id"] != run["work_item_id"]
                or transition["owner_id"] != actor
                or transition["new_status"] != "accepted"
            ):
                raise OwnerCompletionError("Exact latest owner adjudication transition must have accepted this work item.")

            # Evidence paths are checked again against the immutable allowlist in the transaction.
            current_allowlist = json.loads(work["path_allowlist_json"])
            if (
                clean_build_ref not in current_allowlist
                or clean_test_ref not in current_allowlist
                or output_ref not in current_allowlist
                or task_artifact_ref not in current_allowlist
            ):
                raise OwnerCompletionError("Completion evidence paths are no longer in the exact task allowlist.")

            # Re-read every evidence file immediately before the atomic receipt/state update.
            for artifact_ref, expected_sha in (
                (task_artifact_ref, task_artifact_sha256),
                (clean_build_ref, build_sha),
                (clean_test_ref, test_sha),
                (output_ref, output_sha),
            ):
                try:
                    current_bytes = artifact_reader.read_text(
                        artifact_ref,
                        path_allowlist=current_allowlist,
                    )
                except ArtifactEvidenceError:
                    raise OwnerCompletionError("A completion evidence file changed or became unreadable.") from None
                if current_bytes.sha256 != expected_sha:
                    raise OwnerCompletionError("Completion evidence bytes changed before the receipt could commit.")

            completion_id = str(uuid.uuid4())
            created_at = now
            job_names_json, _ = _canonical_json(list(verified_run.job_names))
            details = {
                "completion_id": completion_id,
                "run_id": clean_run_id,
                "work_item_id": run["work_item_id"],
                "adjudication_id": clean_adjudication_id,
                "transition_id": transition["transition_id"],
                "source_branch": source_branch,
                "source_sha": source_sha,
                "task_contract_sha256": task_contract_sha256,
                "task_artifact_ref": task_artifact_ref,
                "task_artifact_sha256": task_artifact_sha256,
                "workflow_run_id": verified_run.workflow_run_id,
                "workflow_run_url": verified_run.workflow_run_url,
                "workflow_verification_sha256": verified_run.verification_sha256,
                "build_evidence_ref": clean_build_ref,
                "build_evidence_sha256": build_sha,
                "build_output_ref": output_ref,
                "build_output_sha256": output_sha,
                "test_evidence_ref": clean_test_ref,
                "test_evidence_sha256": test_sha,
                "passed_tests": passed_tests,
                "failed_tests": failed_tests,
                "skipped_tests": skipped_tests,
                "completion_semantics": _COMPLETION_SEMANTICS,
                "automated_ci_attestation_verified": False,
                "artifact_signature_verified": False,
                "reason": clean_reason,
            }
            details_json, _ = _canonical_json(details)

            # The completion receipt is inserted first. The database trigger permits
            # accepted -> done only when this receipt exists in the same transaction.
            conn.execute(
                """
                INSERT INTO owner_work_item_completions (
                    completion_id, run_id, work_item_id, adjudication_id, transition_id,
                    source_branch, source_sha, task_contract_sha256, task_artifact_ref,
                    task_artifact_sha256, repository_full_name,
                    workflow_run_id, workflow_run_url, workflow_id, workflow_name,
                    workflow_path, workflow_event, workflow_run_attempt, workflow_run_created_at,
                    workflow_run_updated_at, workflow_job_names_json, workflow_jobs_sha256,
                    workflow_verification_sha256, workflow_verified_at,
                    build_evidence_ref, build_evidence_sha256, build_command,
                    build_output_ref, build_output_sha256,
                    test_evidence_ref, test_evidence_sha256, test_command,
                    passed_tests, failed_tests, skipped_tests,
                    completion_semantics, automated_ci_attestation_verified,
                    artifact_signature_verified, actor, reason, idempotency_key,
                    request_hash, created_at
                ) VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?, ?, ?, ?
                )
                """,
                (
                    completion_id,
                    clean_run_id,
                    run["work_item_id"],
                    clean_adjudication_id,
                    transition["transition_id"],
                    source_branch,
                    source_sha,
                    task_contract_sha256,
                    task_artifact_ref,
                    task_artifact_sha256,
                    verified_run.repository_full_name,
                    verified_run.workflow_run_id,
                    verified_run.workflow_run_url,
                    verified_run.workflow_id,
                    verified_run.workflow_name,
                    verified_run.workflow_path,
                    verified_run.event,
                    verified_run.run_attempt,
                    verified_run.run_created_at,
                    verified_run.run_updated_at,
                    job_names_json,
                    verified_run.jobs_sha256,
                    verified_run.verification_sha256,
                    verified_run.verified_at,
                    clean_build_ref,
                    build_sha,
                    build_command,
                    output_ref,
                    output_sha,
                    clean_test_ref,
                    test_sha,
                    test_command,
                    passed_tests,
                    failed_tests,
                    skipped_tests,
                    _COMPLETION_SEMANTICS,
                    actor,
                    clean_reason,
                    idempotency_key,
                    request_hash,
                    created_at,
                ),
            )
            conn.execute(
                """
                UPDATE portfolio_work_items SET status='done', updated_at=?
                WHERE work_item_id=? AND status='accepted'
                """,
                (created_at, run["work_item_id"]),
            )
            if conn.execute("SELECT changes()").fetchone()[0] != 1:
                raise OwnerCompletionConflict("Work item changed before completion could commit.")
            conn.execute(
                """
                INSERT INTO portfolio_events (
                    event_id, entity_type, entity_id, event_type, actor, details_json, created_at
                ) VALUES (?, 'work_item', ?, 'owner_attested_completion', ?, ?, ?)
                """,
                (str(uuid.uuid4()), run["work_item_id"], actor, details_json, created_at),
            )
            stored = conn.execute(
                "SELECT * FROM owner_work_item_completions WHERE completion_id=?",
                (completion_id,),
            ).fetchone()
            if stored is None:
                raise OwnerCompletionError("Completion receipt could not be read after insertion.")
            record = _completion_from_row(stored)
            conn.commit()
            return record, True, "done"
        except (OwnerCompletionError, OwnerCompletionConflict, OwnerCompletionNotFound):
            if conn.in_transaction:
                conn.rollback()
            raise
        except sqlite3.IntegrityError as exc:
            if conn.in_transaction:
                conn.rollback()
            if "UNIQUE constraint failed" in str(exc):
                raise OwnerCompletionConflict("A completion identity or idempotency key already exists.") from None
            raise
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            conn.close()

    def list_for_run(self, run_id: str, *, limit: int = 20) -> list[OwnerWorkItemCompletion]:
        clean_run_id = _uuid(run_id, "run_id")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise OwnerCompletionError("limit must be between 1 and 100.")
        with closing(self._connect()) as conn:
            if conn.execute("SELECT 1 FROM agent_runs WHERE run_id=?", (clean_run_id,)).fetchone() is None:
                raise OwnerCompletionNotFound("Source-bound agent run was not found.")
            rows = conn.execute(
                """
                SELECT * FROM owner_work_item_completions
                WHERE run_id=? ORDER BY created_at DESC, rowid DESC LIMIT ?
                """,
                (clean_run_id, limit),
            ).fetchall()
        return [_completion_from_row(row) for row in rows]

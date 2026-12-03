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
_ACTOR_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_BUILD_SCHEMA = "ai-business-ecosystem.build-evidence.v1"
_TEST_SCHEMA = "ai-business-ecosystem.test-evidence.v1"
_MAX_JSON_BYTES = 24_000


class OwnerCompletionError(ValueError):
    """A completion evidence package or lifecycle transition failed validation."""


class OwnerCompletionConflict(OwnerCompletionError):
    """A completion receipt or idempotency key conflicts with existing history."""


class OwnerCompletionNotFound(OwnerCompletionError):
    """The source-bound run or linked portfolio item was not found."""


@dataclass(frozen=True)
class OwnerAttestedWorkItemCompletion:
    completion_id: str
    run_id: str
    work_item_id: str
    adjudication_id: str
    owner_adjudication_transition_id: str
    source_branch: str
    source_sha: str
    task_contract_sha256: str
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
    repository_full_name: str | None
    workflow_run_id: int | None
    workflow_run_url: str | None
    workflow_id: int | None
    workflow_name: str | None
    workflow_path: str | None
    workflow_event: str | None
    workflow_run_attempt: int | None
    workflow_run_created_at: str | None
    workflow_run_updated_at: str | None
    workflow_job_names: tuple[str, ...]
    workflow_jobs_sha256: str | None
    workflow_verification_sha256: str | None
    workflow_verified_at: str | None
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


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"Unsupported JSON constant: {value}")


def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON object key.")
        result[key] = value
    return result


def _evidence_document(
    reader: ReadOnlyArtifactEvidenceReader,
    *,
    artifact_ref: str,
    expected_sha256: str,
    path_allowlist: list[str],
    schema: str,
    source_sha: str,
    expected_fields: set[str],
) -> tuple[dict[str, Any], str]:
    if not isinstance(expected_sha256, str) or not _SHA256_RE.fullmatch(expected_sha256):
        raise OwnerCompletionError("Evidence SHA-256 value is invalid.")
    try:
        evidence = reader.read_text(artifact_ref, path_allowlist=path_allowlist)
    except ArtifactEvidenceError as exc:
        raise OwnerCompletionError("Completion evidence is not readable within the task allowlist.") from None
    if evidence.sha256 != expected_sha256:
        raise OwnerCompletionError("Completion evidence bytes do not match the supplied SHA-256 digest.")
    try:
        document = json.loads(
            evidence.text,
            parse_constant=_reject_json_constant,
            object_pairs_hook=_unique_json_object,
        )
    except (TypeError, ValueError, json.JSONDecodeError):
        raise OwnerCompletionError("Completion evidence must be valid UTF-8 JSON.") from None
    if not isinstance(document, dict) or set(document) != expected_fields:
        raise OwnerCompletionError("Completion evidence fields do not match the required schema.")
    if document.get("schema") != schema or document.get("source_sha") != source_sha:
        raise OwnerCompletionError("Completion evidence is not bound to the exact source commit.")
    if document.get("status") != "passed":
        raise OwnerCompletionError("Build and test evidence must both report passed.")
    return document, evidence.sha256


def _completion_from_row(row: sqlite3.Row) -> OwnerAttestedWorkItemCompletion:
    return OwnerAttestedWorkItemCompletion(
        completion_id=row["completion_id"],
        run_id=row["run_id"],
        work_item_id=row["work_item_id"],
        adjudication_id=row["adjudication_id"],
        owner_adjudication_transition_id=row["owner_adjudication_transition_id"],
        source_branch=row["source_branch"],
        source_sha=row["source_sha"],
        task_contract_sha256=row["task_contract_sha256"],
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
        workflow_job_names=tuple(json.loads(row["workflow_job_names_json"] or "[]")),
        workflow_jobs_sha256=row["workflow_jobs_sha256"],
        workflow_verification_sha256=row["workflow_verification_sha256"],
        workflow_verified_at=row["workflow_verified_at"],
        completion_semantics=row["completion_semantics"] or "owner_attested",
        automated_ci_attestation_verified=bool(row["automated_ci_attestation_verified"]),
        artifact_signature_verified=bool(row["artifact_signature_verified"]),
        actor=row["actor"],
        reason=row["reason"],
        idempotency_key=row["idempotency_key"],
        created_at=row["created_at"],
    )


class OwnerAttestedWorkItemCompletionLedger:
    """Atomically mark accepted work done after owner-attested, source-bound evidence.

    The service verifies allowlisted evidence bytes, the exact latest adjudication and
    transition, and read-only GitHub Actions metadata for the same source SHA and both
    Python matrix jobs. It does not execute build/tests or cryptographically authenticate
    the workflow or output artifact.
    An authenticated owner is responsible for inspecting the referenced reports.
    """

    def __init__(self, database_path: str) -> None:
        if not isinstance(database_path, str) or not database_path.strip():
            raise ValueError("database_path must be a non-empty string.")
        self.database_path = database_path
        ensure_database_directory(database_path)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(
            self.database_path,
            timeout=10.0,
            isolation_level=None,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def _initialize(self) -> None:
        with closing(self._connect()) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS owner_attested_work_item_completions (
                    completion_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL UNIQUE REFERENCES agent_runs(run_id) ON DELETE RESTRICT,
                    work_item_id TEXT NOT NULL UNIQUE REFERENCES portfolio_work_items(work_item_id)
                        ON DELETE RESTRICT,
                    adjudication_id TEXT NOT NULL UNIQUE
                        REFERENCES owner_run_adjudications(adjudication_id) ON DELETE RESTRICT,
                    owner_adjudication_transition_id TEXT NOT NULL UNIQUE
                        REFERENCES owner_adjudication_work_item_transitions(transition_id)
                        ON DELETE RESTRICT,
                    source_branch TEXT NOT NULL,
                    source_sha TEXT NOT NULL CHECK (length(source_sha) = 40),
                    task_contract_sha256 TEXT NOT NULL CHECK (length(task_contract_sha256) = 64),
                    build_evidence_ref TEXT NOT NULL,
                    build_evidence_sha256 TEXT NOT NULL CHECK (length(build_evidence_sha256) = 64),
                    build_command TEXT NOT NULL,
                    build_output_ref TEXT NOT NULL,
                    build_output_sha256 TEXT NOT NULL CHECK (length(build_output_sha256) = 64),
                    test_evidence_ref TEXT NOT NULL,
                    test_evidence_sha256 TEXT NOT NULL CHECK (length(test_evidence_sha256) = 64),
                    test_command TEXT NOT NULL,
                    passed_tests INTEGER NOT NULL CHECK (passed_tests >= 1),
                    failed_tests INTEGER NOT NULL CHECK (failed_tests = 0),
                    skipped_tests INTEGER NOT NULL CHECK (skipped_tests >= 0),
                    actor TEXT NOT NULL CHECK (length(actor) BETWEEN 1 AND 128),
                    reason TEXT NOT NULL CHECK (length(reason) BETWEEN 20 AND 500),
                    idempotency_key TEXT NOT NULL UNIQUE,
                    request_hash TEXT NOT NULL CHECK (length(request_hash) = 64),
                    created_at TEXT NOT NULL,
                    repository_full_name TEXT,
                    workflow_run_id INTEGER,
                    workflow_run_url TEXT,
                    workflow_id INTEGER,
                    workflow_name TEXT,
                    workflow_path TEXT,
                    workflow_event TEXT,
                    workflow_run_attempt INTEGER,
                    workflow_run_created_at TEXT,
                    workflow_run_updated_at TEXT,
                    workflow_job_names_json TEXT,
                    workflow_jobs_sha256 TEXT,
                    workflow_verification_sha256 TEXT,
                    workflow_verified_at TEXT,
                    completion_semantics TEXT NOT NULL DEFAULT 'owner_attested',
                    automated_ci_attestation_verified INTEGER NOT NULL DEFAULT 0,
                    artifact_signature_verified INTEGER NOT NULL DEFAULT 0
                );

                CREATE INDEX IF NOT EXISTS owner_attested_completions_run_idx
                    ON owner_attested_work_item_completions(run_id, created_at DESC);

                CREATE TRIGGER IF NOT EXISTS owner_attested_completions_no_update
                BEFORE UPDATE ON owner_attested_work_item_completions
                BEGIN
                    SELECT RAISE(ABORT, 'owner completion receipts are append-only');
                END;

                CREATE TRIGGER IF NOT EXISTS owner_attested_completions_no_delete
                BEFORE DELETE ON owner_attested_work_item_completions
                BEGIN
                    SELECT RAISE(ABORT, 'owner completion receipts are append-only');
                END;

                CREATE TRIGGER IF NOT EXISTS portfolio_done_requires_completion_receipt
                BEFORE UPDATE OF status ON portfolio_work_items
                WHEN NEW.status = 'done' AND OLD.status != 'done'
                    AND NOT EXISTS (
                        SELECT 1
                        FROM owner_attested_work_item_completions completion
                        WHERE completion.work_item_id = OLD.work_item_id
                    )
                BEGIN
                    SELECT RAISE(ABORT, 'work item completion requires an owner-attested receipt');
                END;
                """
            )
            existing_columns = {
                row[1]
                for row in conn.execute("PRAGMA table_info(owner_attested_work_item_completions)")
            }
            migrations = {
                "repository_full_name": "TEXT",
                "workflow_run_id": "INTEGER",
                "workflow_run_url": "TEXT",
                "workflow_id": "INTEGER",
                "workflow_name": "TEXT",
                "workflow_path": "TEXT",
                "workflow_event": "TEXT",
                "workflow_run_attempt": "INTEGER",
                "workflow_run_created_at": "TEXT",
                "workflow_run_updated_at": "TEXT",
                "workflow_job_names_json": "TEXT",
                "workflow_jobs_sha256": "TEXT",
                "workflow_verification_sha256": "TEXT",
                "workflow_verified_at": "TEXT",
                "completion_semantics": "TEXT NOT NULL DEFAULT 'owner_attested'",
                "automated_ci_attestation_verified": "INTEGER NOT NULL DEFAULT 0",
                "artifact_signature_verified": "INTEGER NOT NULL DEFAULT 0",
            }
            for column, declaration in migrations.items():
                if column not in existing_columns:
                    conn.execute(
                        f"ALTER TABLE owner_attested_work_item_completions ADD COLUMN {column} {declaration}"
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
        artifact_reader: ReadOnlyArtifactEvidenceReader | None,
        github_verifier: GitHubActionsRunVerifier,
    ) -> tuple[OwnerAttestedWorkItemCompletion, bool, str]:
        clean_run_id = _uuid(run_id, "run_id")
        clean_adjudication_id = _uuid(adjudication_id, "adjudication_id")
        if isinstance(workflow_run_id, bool) or not isinstance(workflow_run_id, int) or workflow_run_id < 1:
            raise OwnerCompletionError("workflow_run_id must be a positive integer.")
        clean_build_ref = _safe_text(build_evidence_ref, "build_evidence_ref", 1, 240)
        clean_test_ref = _safe_text(test_evidence_ref, "test_evidence_ref", 1, 240)
        if clean_build_ref == clean_test_ref:
            raise OwnerCompletionError("Build and test evidence must be separate files.")
        if not isinstance(actor, str) or not _ACTOR_RE.fullmatch(actor):
            raise OwnerCompletionError("actor must be a configured owner audit identity.")
        if not isinstance(idempotency_key, str) or not _IDEMPOTENCY_RE.fullmatch(idempotency_key):
            raise OwnerCompletionError("idempotency_key is invalid.")
        clean_reason = _safe_text(reason, "reason", 20, 500)
        try:
            require_provider_safe_texts([actor, clean_reason, idempotency_key])
        except ProviderDataPolicyError:
            raise OwnerCompletionError("Completion audit content was blocked by the local privacy policy.") from None

        request_data = {
            "run_id": clean_run_id,
            "adjudication_id": clean_adjudication_id,
            "workflow_run_id": workflow_run_id,
            "build_evidence_ref": clean_build_ref,
            "build_evidence_sha256": build_evidence_sha256,
            "test_evidence_ref": clean_test_ref,
            "test_evidence_sha256": test_evidence_sha256,
            "actor": actor,
            "reason": clean_reason,
        }
        try:
            request_json = json.dumps(
                request_data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
            )
            request_bytes = request_json.encode("utf-8", "strict")
        except (TypeError, ValueError, UnicodeEncodeError):
            raise OwnerCompletionError("Completion request must be canonical UTF-8 JSON.") from None
        if len(request_bytes) > _MAX_JSON_BYTES:
            raise OwnerCompletionError("Completion request exceeds the storage limit.")
        request_hash = hashlib.sha256(request_bytes).hexdigest()

        # Exact retries return the immutable existing receipt without another API request.
        with closing(self._connect()) as replay_conn:
            replay_conn.execute("BEGIN IMMEDIATE")
            replay = replay_conn.execute(
                "SELECT * FROM owner_attested_work_item_completions WHERE idempotency_key=?",
                (idempotency_key,),
            ).fetchone()
            if replay is not None:
                replay_record = _completion_from_row(replay)
                if (
                    replay_record.run_id != clean_run_id
                    or replay_record.adjudication_id != clean_adjudication_id
                    or replay["request_hash"] != request_hash
                ):
                    replay_conn.rollback()
                    raise OwnerCompletionConflict("Idempotency key belongs to a different completion request.")
                replay_work = replay_conn.execute(
                    "SELECT status FROM portfolio_work_items WHERE work_item_id=?",
                    (replay_record.work_item_id,),
                ).fetchone()
                if replay_work is None:
                    replay_conn.rollback()
                    raise OwnerCompletionNotFound("Portfolio work item was not found.")
                replay_conn.commit()
                return replay_record, False, replay_work["status"]
            replay_conn.commit()

        # Read immutable source/repository identity before public API access.
        with closing(self._connect()) as preflight_conn:
            preflight = preflight_conn.execute(
                """
                SELECT run.run_id, run.work_item_id, run.source_branch, run.source_sha,
                       run.task_contract_sha256, run.status,
                       work.status AS work_status, product.repository_url
                FROM agent_runs AS run
                JOIN portfolio_work_items AS work ON work.work_item_id=run.work_item_id
                JOIN portfolio_products AS product ON product.product_id=work.product_id
                WHERE run.run_id=?
                """,
                (clean_run_id,),
            ).fetchone()
        if preflight is None:
            raise OwnerCompletionNotFound("Source-bound run, work item or registered product was not found.")
        if preflight["status"] != "awaiting_review" or preflight["work_status"] != "accepted":
            raise OwnerCompletionError("Workflow verification requires an awaiting_review run and accepted work item.")
        if not isinstance(preflight["source_sha"], str) or not _SOURCE_SHA_RE.fullmatch(preflight["source_sha"]):
            raise OwnerCompletionError("Agent run does not contain a full canonical source commit SHA.")
        if not isinstance(preflight["source_branch"], str) or not preflight["source_branch"].strip():
            raise OwnerCompletionError("Agent run does not contain a canonical source branch.")

        try:
            verified_run = github_verifier.verify(
                repository_url=preflight["repository_url"],
                workflow_run_id=workflow_run_id,
                expected_branch=preflight["source_branch"],
                expected_sha=preflight["source_sha"],
            )
        except GitHubActionsVerificationError:
            raise OwnerCompletionError("GitHub Actions run does not match the registered repository and source commit.") from None
        except GitHubActionsUnavailable:
            raise

        now = _now()
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")

            existing = conn.execute(
                "SELECT * FROM owner_attested_work_item_completions WHERE idempotency_key=?",
                (idempotency_key,),
            ).fetchone()
            if existing is not None:
                record = _completion_from_row(existing)
                if (
                    record.run_id != clean_run_id
                    or record.adjudication_id != clean_adjudication_id
                    or existing["request_hash"] != request_hash
                ):
                    raise OwnerCompletionConflict(
                        "Idempotency key belongs to a different completion request."
                    )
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
                SELECT completion_id FROM owner_attested_work_item_completions
                WHERE run_id=? OR adjudication_id=?
                """,
                (clean_run_id, clean_adjudication_id),
            ).fetchone()
            if duplicate is not None:
                raise OwnerCompletionConflict("A completion receipt already exists for this run or decision.")

            run = conn.execute(
                """
                SELECT run_id, work_item_id, source_branch, source_sha,
                       task_contract_sha256, status
                FROM agent_runs WHERE run_id=?
                """,
                (clean_run_id,),
            ).fetchone()
            if run is None:
                raise OwnerCompletionNotFound("Source-bound agent run was not found.")
            if run["status"] != "awaiting_review":
                raise OwnerCompletionError("The source-bound agent run must remain awaiting_review.")
            if not _SOURCE_SHA_RE.fullmatch(run["source_sha"]):
                raise OwnerCompletionError("The run does not contain a canonical full source commit SHA.")

            work = conn.execute(
                """
                SELECT work_item_id, product_id, status, path_allowlist_json
                FROM portfolio_work_items WHERE work_item_id=?
                """,
                (run["work_item_id"],),
            ).fetchone()
            if work is None:
                raise OwnerCompletionNotFound("Linked portfolio work item was not found.")
            if work["status"] != "accepted":
                raise OwnerCompletionError("Only an accepted work item can move to done.")
            if (
                run["source_branch"] != preflight["source_branch"]
                or run["source_sha"] != preflight["source_sha"]
                or run["task_contract_sha256"] != preflight["task_contract_sha256"]
            ):
                raise OwnerCompletionConflict("Agent-run source identity changed during GitHub verification.")
            product = conn.execute(
                "SELECT repository_url FROM portfolio_products WHERE product_id=?",
                (work["product_id"],),
            ).fetchone()
            if product is None or product["repository_url"] != preflight["repository_url"]:
                raise OwnerCompletionConflict("Registered repository identity changed during GitHub verification.")
            duplicate_work = conn.execute(
                """
                SELECT completion_id FROM owner_attested_work_item_completions
                WHERE work_item_id=?
                """,
                (run["work_item_id"],),
            ).fetchone()
            if duplicate_work is not None:
                raise OwnerCompletionConflict("A completion receipt already exists for this work item.")

            adjudication = conn.execute(
                """
                SELECT adjudication_id, run_id, task_contract_sha256, owner_id, verdict,
                       artifact_bytes_verified, artifact_sha256
                FROM owner_run_adjudications WHERE adjudication_id=? AND run_id=?
                """,
                (clean_adjudication_id, clean_run_id),
            ).fetchone()
            if adjudication is None:
                raise OwnerCompletionNotFound("Exact owner adjudication was not found for this run.")
            latest_adjudication = conn.execute(
                """
                SELECT adjudication_id FROM owner_run_adjudications
                WHERE run_id=? ORDER BY created_at DESC, rowid DESC LIMIT 1
                """,
                (clean_run_id,),
            ).fetchone()
            if latest_adjudication is None or latest_adjudication["adjudication_id"] != clean_adjudication_id:
                raise OwnerCompletionConflict("Only the latest owner adjudication can support completion.")
            if adjudication["verdict"] != "supports_all_criteria" or adjudication["owner_id"] != actor:
                raise OwnerCompletionError("Completion requires the configured owner's accepted all-criteria adjudication.")
            if (
                adjudication["artifact_bytes_verified"] != 1
                or not isinstance(adjudication["artifact_sha256"], str)
                or not _SHA256_RE.fullmatch(adjudication["artifact_sha256"])
            ):
                raise OwnerCompletionError(
                    "Completion requires the adjudication's byte-verified artifact and full SHA-256 digest."
                )
            if adjudication["task_contract_sha256"] != run["task_contract_sha256"]:
                raise OwnerCompletionError("Owner adjudication is not bound to the immutable task contract.")

            transition = conn.execute(
                """
                SELECT transition_id, run_id, work_item_id, adjudication_id,
                       task_contract_sha256, owner_verdict, to_status, actor
                FROM owner_adjudication_work_item_transitions
                WHERE run_id=? ORDER BY created_at DESC, rowid DESC LIMIT 1
                """,
                (clean_run_id,),
            ).fetchone()
            if (
                transition is None
                or transition["adjudication_id"] != clean_adjudication_id
                or transition["work_item_id"] != run["work_item_id"]
                or transition["owner_verdict"] != "supports_all_criteria"
                or transition["to_status"] != "accepted"
                or transition["actor"] != actor
                or transition["task_contract_sha256"] != run["task_contract_sha256"]
            ):
                raise OwnerCompletionError("The exact latest owner-adjudication transition must be accepted.")

            if artifact_reader is None:
                raise OwnerCompletionError("A configured read-only artifact workspace is required.")
            allowlist = json.loads(work["path_allowlist_json"])
            if not isinstance(allowlist, list) or not all(isinstance(item, str) for item in allowlist):
                raise OwnerCompletionError("The work-item artifact allowlist is invalid.")
            build_doc, build_sha = _evidence_document(
                artifact_reader,
                artifact_ref=clean_build_ref,
                expected_sha256=build_evidence_sha256,
                path_allowlist=allowlist,
                schema=_BUILD_SCHEMA,
                source_sha=run["source_sha"],
                expected_fields={
                    "schema", "source_sha", "status", "command", "output_ref", "output_sha256",
                },
            )
            test_doc, test_sha = _evidence_document(
                artifact_reader,
                artifact_ref=clean_test_ref,
                expected_sha256=test_evidence_sha256,
                path_allowlist=allowlist,
                schema=_TEST_SCHEMA,
                source_sha=run["source_sha"],
                expected_fields={
                    "schema", "source_sha", "status", "command",
                    "passed_tests", "failed_tests", "skipped_tests",
                },
            )
            build_command = _safe_text(build_doc["command"], "build command", 1, 500)
            output_ref = _safe_text(build_doc["output_ref"], "build output reference", 1, 240)
            output_sha256 = build_doc["output_sha256"]
            if not isinstance(output_sha256, str) or not _SHA256_RE.fullmatch(output_sha256):
                raise OwnerCompletionError("Build output SHA-256 value is invalid.")
            if output_ref not in allowlist or output_ref in {clean_build_ref, clean_test_ref}:
                raise OwnerCompletionError("Build output must be a distinct file inside the exact task allowlist.")
            try:
                output_evidence = artifact_reader.read_text(output_ref, path_allowlist=allowlist)
            except ArtifactEvidenceError:
                raise OwnerCompletionError("Build output is not readable within the task allowlist.") from None
            if output_evidence.sha256 != output_sha256:
                raise OwnerCompletionError("Build output bytes do not match the build manifest SHA-256.")
            test_command = _safe_text(test_doc["command"], "test command", 1, 500)
            try:
                require_provider_safe_texts(
                    [actor, clean_reason, idempotency_key, build_command, test_command, output_ref]
                )
            except ProviderDataPolicyError:
                raise OwnerCompletionError("Completion evidence metadata was blocked by the local privacy policy.") from None
            counts = (test_doc["passed_tests"], test_doc["failed_tests"], test_doc["skipped_tests"])
            if any(isinstance(value, bool) or not isinstance(value, int) for value in counts):
                raise OwnerCompletionError("Test counters must be integers.")
            passed_tests, failed_tests, skipped_tests = counts
            if passed_tests < 1 or failed_tests != 0 or skipped_tests < 0:
                raise OwnerCompletionError("Test evidence must contain at least one pass and zero failures.")

            completion_id = str(uuid.uuid4())
            created_at = now
            details = {
                "completion_id": completion_id,
                "run_id": clean_run_id,
                "adjudication_id": clean_adjudication_id,
                "owner_adjudication_transition_id": transition["transition_id"],
                "source_branch": run["source_branch"],
                "source_sha": run["source_sha"],
                "task_contract_sha256": run["task_contract_sha256"],
                "build_evidence_ref": clean_build_ref,
                "build_evidence_sha256": build_sha,
                "build_output_ref": output_ref,
                "build_output_sha256": output_sha256,
                "test_evidence_ref": clean_test_ref,
                "test_evidence_sha256": test_sha,
                "passed_tests": passed_tests,
                "failed_tests": failed_tests,
                "skipped_tests": skipped_tests,
                "reason": clean_reason,
                "completion_semantics": "owner_attested_github_actions_metadata_verified",
                "github_actions_metadata_verified": True,
                "workflow_run_id": verified_run.workflow_run_id,
                "workflow_verification_sha256": verified_run.verification_sha256,
                "automated_ci_attestation_verified": False,
                "artifact_signature_verified": False,
                "external_actions_enabled": False,
            }
            encoded_details = json.dumps(
                details, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
            )
            if len(encoded_details.encode("utf-8")) > _MAX_JSON_BYTES:
                raise OwnerCompletionError("Completion receipt exceeds the storage size limit.")

            # Insert the receipt first: the database trigger permits accepted -> done
            # only when this receipt exists in the same transaction.
            conn.execute(
                """
                INSERT INTO owner_attested_work_item_completions(
                    completion_id, run_id, work_item_id, adjudication_id,
                    owner_adjudication_transition_id, source_branch, source_sha,
                    task_contract_sha256, build_evidence_ref, build_evidence_sha256,
                    build_command, build_output_ref, build_output_sha256, test_evidence_ref,
                    test_evidence_sha256, test_command, passed_tests,
                    failed_tests, skipped_tests, actor, reason,
                    idempotency_key, request_hash, created_at,
                    repository_full_name, workflow_run_id, workflow_run_url, workflow_id,
                    workflow_name, workflow_path, workflow_event, workflow_run_attempt,
                    workflow_run_created_at, workflow_run_updated_at, workflow_job_names_json,
                    workflow_jobs_sha256, workflow_verification_sha256, workflow_verified_at,
                    completion_semantics, automated_ci_attestation_verified, artifact_signature_verified
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                          ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    completion_id, clean_run_id, run["work_item_id"], clean_adjudication_id,
                    transition["transition_id"], run["source_branch"], run["source_sha"],
                    run["task_contract_sha256"], clean_build_ref, build_sha,
                    build_command, output_ref, output_sha256, clean_test_ref, test_sha, test_command,
                    passed_tests, failed_tests, skipped_tests, actor, clean_reason,
                    idempotency_key, request_hash, created_at,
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
                    json.dumps(verified_run.job_names, ensure_ascii=False, separators=(",", ":")),
                    verified_run.jobs_sha256,
                    verified_run.verification_sha256,
                    verified_run.verified_at,
                    "owner_attested_github_actions_metadata_verified",
                    0,
                    0,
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
                raise OwnerCompletionConflict("Portfolio work item changed before completion could commit.")
            conn.execute(
                """
                INSERT INTO portfolio_events(
                    event_id, entity_type, entity_id, event_type, actor, details_json, created_at
                ) VALUES (?, 'work_item', ?, 'owner_attested_completion', ?, ?, ?)
                """,
                (str(uuid.uuid4()), run["work_item_id"], actor, encoded_details, created_at),
            )
            stored = conn.execute(
                "SELECT * FROM owner_attested_work_item_completions WHERE completion_id=?",
                (completion_id,),
            ).fetchone()
            if stored is None:
                raise OwnerCompletionError("Completion receipt could not be read after insertion.")
            record = _completion_from_row(stored)
            conn.commit()
            return record, True, "done"
        except (OwnerCompletionError, OwnerCompletionConflict, OwnerCompletionNotFound):
            conn.rollback()
            raise
        except sqlite3.IntegrityError as exc:
            conn.rollback()
            if "UNIQUE constraint failed" in str(exc):
                raise OwnerCompletionConflict("A completion identity or idempotency key already exists.") from None
            raise
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def list_for_run(
        self,
        run_id: str,
        *,
        limit: int = 20,
    ) -> list[OwnerAttestedWorkItemCompletion]:
        clean_run_id = _uuid(run_id, "run_id")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise OwnerCompletionError("limit must be between 1 and 100.")
        with closing(self._connect()) as conn:
            if conn.execute(
                "SELECT 1 FROM agent_runs WHERE run_id=?", (clean_run_id,)
            ).fetchone() is None:
                raise OwnerCompletionNotFound("Source-bound agent run was not found.")
            rows = conn.execute(
                """
                SELECT * FROM owner_attested_work_item_completions
                WHERE run_id=? ORDER BY created_at DESC, rowid DESC LIMIT ?
                """,
                (clean_run_id, limit),
            ).fetchall()
        return [_completion_from_row(row) for row in rows]

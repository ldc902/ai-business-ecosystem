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
from pathlib import PurePosixPath
from typing import Any, Sequence

from .agent_artifact_verifier import AgentArtifactVerificationError
from .config import ensure_database_directory
from .privacy import ProviderDataPolicyError, require_provider_safe_texts


_UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_IDEMPOTENCY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_OWNER_VERDICTS = frozenset(
    {
        "supports_all_criteria",
        "changes_requested",
        "insufficient_evidence",
        "requires_domain_expert",
        "rejected",
    }
)
_CRITERION_ASSESSMENTS = frozenset(
    {"supports", "contradicts", "insufficient_evidence", "requires_domain_expert"}
)
_MAX_CRITERIA = 20
_MAX_QUOTES_PER_CRITERION = 5
_MAX_QUOTES_TOTAL = 20
_MAX_QUOTE_CHARS = 300
_MAX_RECORD_BYTES = 24_000
_MAX_RATIONALE_CHARS = 1_500
_MAX_CRITERION_RATIONALE_CHARS = 500


class OwnerAdjudicationError(ValueError):
    """An owner adjudication failed source, evidence, privacy or lifecycle validation."""


class OwnerAdjudicationConflict(OwnerAdjudicationError):
    """An idempotency key or run/review pair conflicts with immutable review history."""


class OwnerAdjudicationNotFound(OwnerAdjudicationError):
    """The requested source-bound run or reviewer message was not found."""


@dataclass(frozen=True, slots=True)
class OwnerRunAdjudication:
    adjudication_id: str
    run_id: str
    task_contract_sha256: str
    review_message_id: str
    owner_id: str
    verdict: str
    criterion_decisions: tuple[dict[str, Any], ...]
    artifact_bytes_verified: bool
    artifact_ref: str | None
    artifact_sha256: str | None
    rationale: str
    idempotency_key: str
    created_at: str


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _uuid(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _UUID_RE.fullmatch(value):
        raise OwnerAdjudicationError(f"{field} must be a canonical lowercase UUID.")
    try:
        if str(uuid.UUID(value)) != value:
            raise ValueError
    except (TypeError, ValueError, AttributeError):
        raise OwnerAdjudicationError(f"{field} must be a canonical lowercase UUID.") from None
    return value


def _safe_text(value: Any, field: str, minimum: int, maximum: int) -> str:
    if not isinstance(value, str):
        raise OwnerAdjudicationError(f"{field} must be text.")
    normalized = unicodedata.normalize("NFKC", value).strip()
    try:
        normalized.encode("utf-8", "strict")
    except UnicodeEncodeError:
        raise OwnerAdjudicationError(f"{field} must be valid UTF-8 text.") from None
    if (
        not minimum <= len(normalized) <= maximum
        or any(ord(char) < 32 and char not in "\n\t" for char in normalized)
        or any(ord(char) == 127 for char in normalized)
    ):
        raise OwnerAdjudicationError(f"{field} must contain {minimum}-{maximum} safe characters.")
    return normalized


def _canonical_json(value: Any) -> str:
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
        raise OwnerAdjudicationError("Owner adjudication must contain canonical JSON values.") from None
    if byte_length > _MAX_RECORD_BYTES:
        raise OwnerAdjudicationError("Owner adjudication exceeds its 24000-byte record limit.")
    return encoded


def _from_row(row: sqlite3.Row) -> OwnerRunAdjudication:
    return OwnerRunAdjudication(
        adjudication_id=row["adjudication_id"],
        run_id=row["run_id"],
        task_contract_sha256=row["task_contract_sha256"],
        review_message_id=row["review_message_id"],
        owner_id=row["owner_id"],
        verdict=row["verdict"],
        criterion_decisions=tuple(json.loads(row["criterion_decisions_json"])),
        artifact_bytes_verified=bool(row["artifact_bytes_verified"]),
        artifact_ref=row["artifact_ref"],
        artifact_sha256=row["artifact_sha256"],
        rationale=row["rationale"],
        idempotency_key=row["idempotency_key"],
        created_at=row["created_at"],
    )


class OwnerAdjudicationLedger:
    """Append-only human adjudication of one exact blocked reviewer result.

    The ledger verifies source-bound run identity and linked message envelopes. If the
    local artifact verifier can verify the task result, evidence quotes must occur verbatim
    in those exact artifact bytes. An unverified or simulated result cannot be marked as
    supporting or contradicting execution evidence.

    Recording an adjudication does not transition the agent run or portfolio work item.
    """

    def __init__(
        self,
        database_path: str,
        *,
        runs: Any,
        artifact_verifier: Any,
    ) -> None:
        if not isinstance(database_path, str) or not database_path.strip():
            raise ValueError("database_path must be a non-empty string.")
        if runs is None or not all(
            callable(getattr(runs, method, None)) for method in ("get_run", "list_messages")
        ):
            raise TypeError("runs must provide get_run() and list_messages().")
        if artifact_verifier is None or not callable(getattr(artifact_verifier, "verify", None)):
            raise TypeError("artifact_verifier must provide verify(run=..., message=...).")
        self.database_path = database_path
        self.runs = runs
        self.artifact_verifier = artifact_verifier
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
                CREATE TABLE IF NOT EXISTS owner_run_adjudications (
                    adjudication_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL REFERENCES agent_runs(run_id) ON DELETE RESTRICT,
                    task_contract_sha256 TEXT NOT NULL CHECK (length(task_contract_sha256) = 64),
                    review_message_id TEXT NOT NULL REFERENCES agent_messages(message_id) ON DELETE RESTRICT,
                    owner_id TEXT NOT NULL CHECK (length(owner_id) BETWEEN 1 AND 128),
                    verdict TEXT NOT NULL CHECK (
                        verdict IN (
                            'supports_all_criteria',
                            'changes_requested',
                            'insufficient_evidence',
                            'requires_domain_expert',
                            'rejected'
                        )
                    ),
                    criterion_decisions_json TEXT NOT NULL,
                    artifact_bytes_verified INTEGER NOT NULL CHECK (artifact_bytes_verified IN (0, 1)),
                    artifact_ref TEXT,
                    artifact_sha256 TEXT CHECK (
                        artifact_sha256 IS NULL OR length(artifact_sha256) = 64
                    ),
                    rationale TEXT NOT NULL CHECK (length(rationale) BETWEEN 20 AND 1500),
                    idempotency_key TEXT NOT NULL UNIQUE,
                    request_hash TEXT NOT NULL CHECK (length(request_hash) = 64),
                    created_at TEXT NOT NULL,
                    UNIQUE(run_id, review_message_id)
                );

                CREATE INDEX IF NOT EXISTS owner_run_adjudications_recent_idx
                    ON owner_run_adjudications(run_id, created_at DESC);

                CREATE TRIGGER IF NOT EXISTS owner_run_adjudications_no_update
                BEFORE UPDATE ON owner_run_adjudications
                BEGIN
                    SELECT RAISE(ABORT, 'owner adjudications are append-only');
                END;

                CREATE TRIGGER IF NOT EXISTS owner_run_adjudications_no_delete
                BEFORE DELETE ON owner_run_adjudications
                BEGIN
                    SELECT RAISE(ABORT, 'owner adjudications are append-only');
                END;
                """
            )

    @staticmethod
    def _validate_owner_id(value: Any) -> str:
        if (
            not isinstance(value, str)
            or not value.strip()
            or value != value.strip()
            or len(value) > 128
            or any(ord(char) < 33 or ord(char) == 127 for char in value)
        ):
            raise OwnerAdjudicationError("owner_id must be a configured owner audit identity.")
        try:
            value.encode("utf-8", "strict")
        except UnicodeEncodeError:
            raise OwnerAdjudicationError("owner_id must be valid UTF-8 text.") from None
        return value

    @staticmethod
    def _verified_artifact(
        verifier: Any,
        *,
        run: dict[str, Any],
        task_result: dict[str, Any],
    ) -> Any | None:
        try:
            return verifier.verify(run=run, message=task_result)
        except (AgentArtifactVerificationError, OSError):
            # Verification errors are evidence gaps, not a reason to prevent a blocked,
            # insufficient-evidence owner record. Supporting/contradicting decisions
            # are rejected later when artifact_verified is false.
            return None

    @staticmethod
    def _validate_decisions(
        value: Any,
        *,
        run: dict[str, Any],
        artifact: Any | None,
        simulated_result: bool,
    ) -> tuple[dict[str, Any], ...]:
        contract = run.get("task_contract")
        criteria = contract.get("acceptance_criteria") if isinstance(contract, dict) else None
        if (
            not isinstance(criteria, list)
            or not 1 <= len(criteria) <= _MAX_CRITERIA
            or any(not isinstance(item, str) or not item.strip() for item in criteria)
        ):
            raise OwnerAdjudicationError("The immutable task contract has invalid acceptance criteria.")
        if (
            not isinstance(value, Sequence)
            or isinstance(value, (str, bytes))
            or len(value) != len(criteria)
        ):
            raise OwnerAdjudicationError("Every acceptance criterion must receive exactly one owner decision.")

        artifact_verified = artifact is not None
        artifact_content = getattr(artifact, "content", None) if artifact_verified else None
        artifact_ref = getattr(artifact, "relative_path", None) if artifact_verified else None
        artifact_sha = getattr(artifact, "sha256", None) if artifact_verified else None
        artifact_run_id = getattr(artifact, "run_id", None) if artifact_verified else None
        artifact_size = getattr(artifact, "size_bytes", None) if artifact_verified else None
        if artifact_verified:
            expected_ref = f".agent-artifacts/{run.get('run_id')}/result.md"
            if (
                not isinstance(artifact_content, str)
                or not isinstance(artifact_ref, str)
                or artifact_ref != expected_ref
                or artifact_run_id != run.get("run_id")
                or not isinstance(artifact_sha, str)
                or not _SHA256_RE.fullmatch(artifact_sha)
            ):
                raise OwnerAdjudicationError("The local artifact verifier returned an invalid source-bound evidence record.")
            try:
                artifact_bytes = artifact_content.encode("utf-8", "strict")
            except UnicodeEncodeError:
                raise OwnerAdjudicationError("Verified artifact content must be valid UTF-8.") from None
            if (
                len(artifact_bytes) > 64 * 1024
                or isinstance(artifact_size, bool)
                or not isinstance(artifact_size, int)
                or artifact_size != len(artifact_bytes)
                or hashlib.sha256(artifact_bytes).hexdigest() != artifact_sha
            ):
                raise OwnerAdjudicationError(
                    "The local artifact verifier returned inconsistent artifact bytes, size, or digest."
                )

        normalized: list[dict[str, Any]] = []
        seen: set[int] = set()
        total_quotes = 0
        for item in value:
            if not isinstance(item, dict) or set(item) != {
                "criterion_index", "assessment", "evidence_quotes", "rationale"
            }:
                raise OwnerAdjudicationError("Each criterion decision has an invalid field set.")
            index = item["criterion_index"]
            assessment = item["assessment"]
            quotes = item["evidence_quotes"]
            if (
                isinstance(index, bool)
                or not isinstance(index, int)
                or not 1 <= index <= len(criteria)
                or index in seen
            ):
                raise OwnerAdjudicationError("Criterion indexes must uniquely cover the task contract.")
            if not isinstance(assessment, str) or assessment not in _CRITERION_ASSESSMENTS:
                raise OwnerAdjudicationError("Criterion assessment is not supported.")
            if simulated_result and assessment in {"supports", "contradicts"}:
                raise OwnerAdjudicationError("A simulated result cannot support or contradict execution evidence.")
            if not isinstance(quotes, Sequence) or isinstance(quotes, (str, bytes)) or len(quotes) > _MAX_QUOTES_PER_CRITERION:
                raise OwnerAdjudicationError("Each criterion may cite no more than five exact excerpts.")
            rationale = _safe_text(
                item["rationale"],
                "criterion rationale",
                10,
                _MAX_CRITERION_RATIONALE_CHARS,
            )
            clean_quotes: list[dict[str, str]] = []
            for quote in quotes:
                if (
                    not isinstance(quote, str)
                    or not 5 <= len(quote) <= _MAX_QUOTE_CHARS
                    or any(ord(char) < 32 and char not in "\n\t" for char in quote)
                    or any(ord(char) == 127 for char in quote)
                ):
                    raise OwnerAdjudicationError("Each evidence quote must be 5-300 safe characters.")
                if not artifact_verified or quote not in artifact_content:
                    raise OwnerAdjudicationError("Evidence quote is not present in verified artifact bytes.")
                try:
                    quote_bytes = quote.encode("utf-8", "strict")
                except UnicodeEncodeError:
                    raise OwnerAdjudicationError("Evidence quotes must be valid UTF-8 text.") from None
                quote_hash = hashlib.sha256(quote_bytes).hexdigest()
                clean_quotes.append(
                    {
                        "artifact_ref": artifact_ref,
                        "artifact_sha256": artifact_sha,
                        "quote": quote,
                        "quote_sha256": quote_hash,
                    }
                )
            if len({item["quote_sha256"] for item in clean_quotes}) != len(clean_quotes):
                raise OwnerAdjudicationError("Evidence quotes cannot be duplicated for one criterion.")
            if assessment in {"supports", "contradicts"} and not clean_quotes:
                raise OwnerAdjudicationError("Supporting or contradicting decisions require exact artifact excerpts.")
            if assessment in {"insufficient_evidence", "requires_domain_expert"} and clean_quotes:
                raise OwnerAdjudicationError("Unresolved decisions must not cite excerpts as supporting evidence.")
            total_quotes += len(clean_quotes)
            if total_quotes > _MAX_QUOTES_TOTAL:
                raise OwnerAdjudicationError("An owner adjudication may cite no more than 20 excerpts.")
            seen.add(index)
            normalized.append(
                {
                    "criterion_index": index,
                    "criterion": criteria[index - 1],
                    "assessment": assessment,
                    "evidence_quotes": clean_quotes,
                    "rationale": rationale,
                }
            )
        if seen != set(range(1, len(criteria) + 1)):
            raise OwnerAdjudicationError("Owner adjudication must assess every criterion exactly once.")
        normalized.sort(key=lambda record: record["criterion_index"])
        return tuple(normalized)

    @staticmethod
    def _validate_verdict(verdict: Any, decisions: tuple[dict[str, Any], ...]) -> str:
        if not isinstance(verdict, str) or verdict not in _OWNER_VERDICTS:
            raise OwnerAdjudicationError("Owner verdict is not supported.")
        assessments = {item["assessment"] for item in decisions}
        if verdict == "supports_all_criteria" and assessments != {"supports"}:
            raise OwnerAdjudicationError("supports_all_criteria requires every criterion to be supported.")
        if verdict in {"changes_requested", "rejected"} and "contradicts" not in assessments:
            raise OwnerAdjudicationError(f"{verdict} requires at least one contradicting criterion.")
        if verdict == "insufficient_evidence" and "insufficient_evidence" not in assessments:
            raise OwnerAdjudicationError("insufficient_evidence requires an insufficient criterion assessment.")
        if verdict == "requires_domain_expert" and "requires_domain_expert" not in assessments:
            raise OwnerAdjudicationError("requires_domain_expert requires an expert-referral decision.")
        return verdict

    def record_adjudication(
        self,
        run_id: str,
        *,
        task_contract_sha256: str,
        review_message_id: str,
        owner_id: str,
        verdict: str,
        criterion_decisions: Sequence[dict[str, Any]],
        rationale: str,
        idempotency_key: str,
    ) -> tuple[OwnerRunAdjudication, bool]:
        clean_run_id = _uuid(run_id, "run_id")
        clean_review_id = _uuid(review_message_id, "review_message_id")
        if not isinstance(task_contract_sha256, str) or not _SHA256_RE.fullmatch(task_contract_sha256):
            raise OwnerAdjudicationError("task_contract_sha256 must be a lowercase SHA-256 digest.")
        clean_owner = self._validate_owner_id(owner_id)
        if not isinstance(idempotency_key, str) or not _IDEMPOTENCY_RE.fullmatch(idempotency_key):
            raise OwnerAdjudicationError("idempotency_key is invalid.")
        clean_rationale = _safe_text(rationale, "rationale", 20, _MAX_RATIONALE_CHARS)

        run = self.runs.get_run(clean_run_id)
        if run is None:
            raise OwnerAdjudicationNotFound("Source-bound agent run was not found.")
        if run.get("status") != "awaiting_review":
            raise OwnerAdjudicationError("Owner adjudication is available only while the run awaits review.")
        if run.get("task_contract_sha256") != task_contract_sha256:
            raise OwnerAdjudicationError("Owner adjudication contract digest does not match the immutable run.")

        messages = self.runs.list_messages(clean_run_id, limit=500)
        task_results = [
            message for message in messages
            if message.get("message_type") == "task_result"
            and message.get("sender_agent_id") == run.get("agent_id")
            and message.get("recipient_agent_id") == "reviewer"
            and message.get("correlation_id") == run.get("correlation_id")
            and message.get("status") in {"recorded", "acknowledged"}
        ]
        if len(task_results) != 1:
            raise OwnerAdjudicationError("Exactly one linked task result from the assigned agent is required.")
        review_message = next(
            (
                message for message in messages
                if message.get("message_id") == clean_review_id
                and message.get("message_type") == "review_result"
                and message.get("sender_agent_id") == "reviewer"
                and message.get("recipient_agent_id") == run.get("agent_id")
                and message.get("correlation_id") == run.get("correlation_id")
                and message.get("status") in {"recorded", "acknowledged"}
            ),
            None,
        )
        if (
            review_message is None
            or not isinstance(review_message.get("payload"), dict)
            or review_message["payload"].get("verdict") != "blocked"
        ):
            raise OwnerAdjudicationNotFound("The selected blocked reviewer result is not linked to this run.")

        task_result = task_results[0]
        summary = task_result.get("payload", {}).get("summary")
        if not isinstance(summary, str):
            raise OwnerAdjudicationError("The linked task-result summary is malformed.")
        simulated = summary.lstrip().upper().startswith("SIMULATED:")
        artifact = None if simulated else self._verified_artifact(
            self.artifact_verifier, run=run, task_result=task_result
        )
        decisions = self._validate_decisions(
            criterion_decisions,
            run=run,
            artifact=artifact,
            simulated_result=simulated,
        )
        if simulated and verdict not in {"insufficient_evidence", "requires_domain_expert"}:
            raise OwnerAdjudicationError("A simulated result can only be marked insufficient or referred to an expert.")
        clean_verdict = self._validate_verdict(verdict, decisions)
        try:
            require_provider_safe_texts(
                [
                    clean_owner,
                    idempotency_key,
                    clean_rationale,
                    *(item["criterion"] for item in decisions),
                    *(item["rationale"] for item in decisions),
                    *(
                        quote["quote"]
                        for item in decisions
                        for quote in item["evidence_quotes"]
                    ),
                ]
            )
        except ProviderDataPolicyError:
            raise OwnerAdjudicationError("Owner adjudication content was blocked by the local privacy policy.") from None

        artifact_ref = getattr(artifact, "relative_path", None) if artifact is not None else None
        artifact_sha = getattr(artifact, "sha256", None) if artifact is not None else None
        decision_payload = [dict(item) for item in decisions]
        request_data = {
            "run_id": clean_run_id,
            "task_contract_sha256": task_contract_sha256,
            "review_message_id": clean_review_id,
            "owner_id": clean_owner,
            "verdict": clean_verdict,
            "criterion_decisions": decision_payload,
            "artifact_ref": artifact_ref,
            "artifact_sha256": artifact_sha,
            "rationale": clean_rationale,
        }
        request_json = _canonical_json(request_data)
        request_hash = hashlib.sha256(request_json.encode("utf-8")).hexdigest()
        now = _now()

        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            current = conn.execute(
                "SELECT status, task_contract_sha256 FROM agent_runs WHERE run_id=?",
                (clean_run_id,),
            ).fetchone()
            if (
                current is None
                or current["status"] != "awaiting_review"
                or current["task_contract_sha256"] != task_contract_sha256
            ):
                raise OwnerAdjudicationError("Agent run changed while the owner adjudication was being recorded.")

            current_review = conn.execute(
                """
                SELECT am.message_type, am.sender_agent_id, am.recipient_agent_id,
                       am.correlation_id, am.status, am.payload_json
                FROM agent_run_messages AS link
                JOIN agent_messages AS am ON am.message_id = link.message_id
                WHERE link.run_id=? AND link.message_id=?
                """,
                (clean_run_id, clean_review_id),
            ).fetchone()
            current_task_result = conn.execute(
                """
                SELECT am.message_type, am.sender_agent_id, am.recipient_agent_id,
                       am.correlation_id, am.status, am.payload_json
                FROM agent_run_messages AS link
                JOIN agent_messages AS am ON am.message_id = link.message_id
                WHERE link.run_id=? AND link.message_id=?
                """,
                (clean_run_id, task_results[0]["message_id"]),
            ).fetchone()
            current_task_results = conn.execute(
                """
                SELECT COUNT(*) AS result_count
                FROM agent_run_messages AS link
                JOIN agent_messages AS am ON am.message_id = link.message_id
                WHERE link.run_id=?
                  AND am.message_type='task_result'
                  AND am.sender_agent_id=?
                  AND am.recipient_agent_id='reviewer'
                  AND am.correlation_id=?
                  AND am.status IN ('recorded', 'acknowledged')
                """,
                (clean_run_id, run.get("agent_id"), run.get("correlation_id")),
            ).fetchone()
            try:
                current_task_payload = (
                    json.loads(current_task_result["payload_json"])
                    if current_task_result is not None
                    else None
                )
            except (TypeError, ValueError):
                raise OwnerAdjudicationError("Linked task-result payload is malformed in storage.") from None
            if (
                current_task_result is None
                or not isinstance(current_task_payload, dict)
                or current_task_payload != task_result.get("payload")
                or current_task_result["message_type"] != "task_result"
                or current_task_result["sender_agent_id"] != run.get("agent_id")
                or current_task_result["recipient_agent_id"] != "reviewer"
                or current_task_result["correlation_id"] != run.get("correlation_id")
                or current_task_result["status"] not in {"recorded", "acknowledged"}
                or current_review is None
                or current_review["message_type"] != "review_result"
                or current_review["sender_agent_id"] != "reviewer"
                or current_review["recipient_agent_id"] != run.get("agent_id")
                or current_review["correlation_id"] != run.get("correlation_id")
                or current_review["status"] not in {"recorded", "acknowledged"}
                or current_task_results is None
                or current_task_results["result_count"] != 1
            ):
                raise OwnerAdjudicationNotFound(
                    "Linked task-result or blocked reviewer message changed during owner adjudication."
                )
            try:
                current_review_payload = json.loads(current_review["payload_json"])
            except (TypeError, ValueError):
                raise OwnerAdjudicationError("Linked reviewer payload is malformed in storage.") from None
            if (
                not isinstance(current_review_payload, dict)
                or current_review_payload != review_message.get("payload")
                or current_review_payload.get("verdict") != "blocked"
            ):
                raise OwnerAdjudicationNotFound("The selected blocked reviewer message is no longer eligible.")

            existing = conn.execute(
                "SELECT * FROM owner_run_adjudications WHERE idempotency_key=?",
                (idempotency_key,),
            ).fetchone()
            if existing is not None:
                record = _from_row(existing)
                if record.run_id != clean_run_id or existing["request_hash"] != request_hash:
                    raise OwnerAdjudicationConflict("Idempotency key belongs to a different owner adjudication.")
                conn.commit()
                return record, False
            review_existing = conn.execute(
                "SELECT adjudication_id FROM owner_run_adjudications WHERE run_id=? AND review_message_id=?",
                (clean_run_id, clean_review_id),
            ).fetchone()
            if review_existing is not None:
                raise OwnerAdjudicationConflict("This blocked reviewer message already has an owner adjudication.")

            adjudication_id = str(uuid.uuid4())
            conn.execute(
                """
                INSERT INTO owner_run_adjudications (
                    adjudication_id, run_id, task_contract_sha256, review_message_id,
                    owner_id, verdict, criterion_decisions_json, artifact_bytes_verified,
                    artifact_ref, artifact_sha256, rationale, idempotency_key, request_hash, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    adjudication_id,
                    clean_run_id,
                    task_contract_sha256,
                    clean_review_id,
                    clean_owner,
                    clean_verdict,
                    _canonical_json(decision_payload),
                    int(artifact is not None),
                    artifact_ref,
                    artifact_sha,
                    clean_rationale,
                    idempotency_key,
                    request_hash,
                    now,
                ),
            )
            row = conn.execute(
                "SELECT * FROM owner_run_adjudications WHERE adjudication_id=?",
                (adjudication_id,),
            ).fetchone()
            conn.commit()
            assert row is not None
            return _from_row(row), True
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            conn.close()

    def list_adjudications(
        self,
        run_id: str,
        *,
        limit: int = 20,
    ) -> list[OwnerRunAdjudication]:
        clean_run_id = _uuid(run_id, "run_id")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise OwnerAdjudicationError("limit must be between 1 and 100.")
        if self.runs.get_run(clean_run_id) is None:
            raise OwnerAdjudicationNotFound("Source-bound agent run was not found.")
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT * FROM owner_run_adjudications
                WHERE run_id=?
                ORDER BY created_at DESC, rowid DESC
                LIMIT ?
                """,
                (clean_run_id, limit),
            ).fetchall()
        return [_from_row(row) for row in rows]

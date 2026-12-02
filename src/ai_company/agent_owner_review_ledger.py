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

from .config import ensure_database_directory
from .privacy import ProviderDataPolicyError, require_provider_safe_texts


_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_REFERENCE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/#-]{0,255}$")
_UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)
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
_MAX_EVIDENCE_REFS_PER_CRITERION = 5
_MAX_EVIDENCE_REFS_TOTAL = 20
_MAX_RATIONALE_CHARS = 1_500
_MAX_CRITERION_RATIONALE_CHARS = 500
_MAX_RECORD_BYTES = 24_000


class AgentOwnerReviewError(ValueError):
    """An owner review failed source, evidence, privacy or lifecycle validation."""


class AgentOwnerReviewConflict(AgentOwnerReviewError):
    """An idempotency key was reused for different owner-review content."""


class AgentOwnerReviewNotFound(AgentOwnerReviewError):
    """A source-bound run or owner-review record was not found."""


@dataclass(frozen=True)
class AgentRunOwnerReview:
    review_id: str
    run_id: str
    task_contract_sha256: str
    review_message_id: str
    reviewer_id: str
    verdict: str
    criterion_decisions: tuple[dict[str, Any], ...]
    rationale: str
    idempotency_key: str
    created_at: str


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _canonical_uuid(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _UUID_RE.fullmatch(value):
        raise AgentOwnerReviewError(f"{field} must be a canonical lowercase UUID.")
    try:
        parsed = uuid.UUID(value)
    except (TypeError, ValueError, AttributeError):
        raise AgentOwnerReviewError(f"{field} must be a canonical lowercase UUID.") from None
    if str(parsed) != value:
        raise AgentOwnerReviewError(f"{field} must be a canonical lowercase UUID.")
    return value


def _clean_rationale(value: Any, *, field: str, minimum: int, maximum: int) -> str:
    if not isinstance(value, str):
        raise AgentOwnerReviewError(f"{field} must be text.")
    normalized = unicodedata.normalize("NFKC", value).strip()
    if (
        not minimum <= len(normalized) <= maximum
        or any(ord(char) < 32 and char not in "\n\t" for char in normalized)
        or any(ord(char) == 127 for char in normalized)
    ):
        raise AgentOwnerReviewError(f"{field} is outside its allowed text bounds.")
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
    except (TypeError, ValueError):
        raise AgentOwnerReviewError("Owner review must contain canonical JSON values.") from None
    if len(encoded.encode("utf-8")) > _MAX_RECORD_BYTES:
        raise AgentOwnerReviewError("Owner review exceeds the 24000-byte record limit.")
    return encoded


def _validate_evidence_ref(value: Any) -> dict[str, str]:
    if not isinstance(value, dict) or set(value) != {
        "artifact_ref", "artifact_sha256", "excerpt_sha256"
    }:
        raise AgentOwnerReviewError("Each evidence reference must contain the documented fields.")
    reference = value["artifact_ref"]
    artifact_digest = value["artifact_sha256"]
    excerpt_digest = value["excerpt_sha256"]
    if (
        not isinstance(reference, str)
        or not _REFERENCE_RE.fullmatch(reference)
        or "\\" in reference
        or reference.startswith("/")
        or PurePosixPath(reference).as_posix() != reference
        or any(part in {"", ".", ".."} for part in PurePosixPath(reference).parts)
    ):
        raise AgentOwnerReviewError("Evidence reference must be a canonical relative artifact path.")
    if (
        not isinstance(artifact_digest, str)
        or not _SHA256_RE.fullmatch(artifact_digest)
        or not isinstance(excerpt_digest, str)
        or not _SHA256_RE.fullmatch(excerpt_digest)
    ):
        raise AgentOwnerReviewError("Evidence references must contain lowercase SHA-256 digests.")
    return {
        "artifact_ref": reference,
        "artifact_sha256": artifact_digest,
        "excerpt_sha256": excerpt_digest,
    }


def _validate_decisions(
    value: Any,
    *,
    acceptance_criteria: Any,
    task_result: dict[str, Any],
    review_message: dict[str, Any],
    task_contract_sha256: str,
) -> tuple[dict[str, Any], ...]:
    if (
        not isinstance(acceptance_criteria, list)
        or not 1 <= len(acceptance_criteria) <= _MAX_CRITERIA
    ):
        raise AgentOwnerReviewError("The source-bound task contract has invalid acceptance criteria.")
    if (
        not isinstance(value, Sequence)
        or isinstance(value, (str, bytes))
        or len(value) != len(acceptance_criteria)
    ):
        raise AgentOwnerReviewError("Every acceptance criterion must receive exactly one owner assessment.")

    task_payload = task_result.get("payload")
    reviewer_payload = review_message.get("payload")
    if not isinstance(task_payload, dict) or not isinstance(reviewer_payload, dict):
        raise AgentOwnerReviewError("Linked task-result or reviewer payload is malformed.")
    declared_refs = task_payload.get("artifact_refs")
    summary = task_payload.get("summary")
    findings = reviewer_payload.get("findings")
    if (
        not isinstance(declared_refs, list)
        or any(not isinstance(item, str) for item in declared_refs)
        or not isinstance(summary, str)
        or not isinstance(findings, list)
        or any(not isinstance(item, str) for item in findings)
        or len(findings) != len(acceptance_criteria)
    ):
        raise AgentOwnerReviewError("Linked review findings do not cover the immutable criteria.")
    simulated_result = summary.lstrip().upper().startswith("SIMULATED:")

    normalized: list[dict[str, Any]] = []
    seen_indexes: set[int] = set()
    total_refs = 0
    for item in value:
        if not isinstance(item, dict) or set(item) != {
            "criterion_index", "assessment", "evidence_refs", "rationale"
        }:
            raise AgentOwnerReviewError("Each criterion assessment has an invalid field set.")
        index = item["criterion_index"]
        assessment = item["assessment"]
        evidence_refs = item["evidence_refs"]
        if (
            isinstance(index, bool)
            or not isinstance(index, int)
            or not 1 <= index <= len(acceptance_criteria)
            or index in seen_indexes
        ):
            raise AgentOwnerReviewError("Criterion indexes must be unique and cover the task contract.")
        if not isinstance(assessment, str) or assessment not in _CRITERION_ASSESSMENTS:
            raise AgentOwnerReviewError("Criterion assessment is not supported.")
        if simulated_result and assessment not in {
            "insufficient_evidence", "requires_domain_expert"
        }:
            raise AgentOwnerReviewError(
                "A simulated task result cannot be treated as supporting or contradicting execution evidence."
            )
        if (
            not isinstance(evidence_refs, Sequence)
            or isinstance(evidence_refs, (str, bytes))
            or len(evidence_refs) > _MAX_EVIDENCE_REFS_PER_CRITERION
        ):
            raise AgentOwnerReviewError("Each criterion may reference no more than five evidence excerpts.")
        rationale = _clean_rationale(
            item["rationale"],
            field="criterion rationale",
            minimum=10,
            maximum=_MAX_CRITERION_RATIONALE_CHARS,
        )
        clean_refs = [_validate_evidence_ref(ref) for ref in evidence_refs]
        if len({
            (ref["artifact_ref"], ref["artifact_sha256"], ref["excerpt_sha256"])
            for ref in clean_refs
        }) != len(clean_refs):
            raise AgentOwnerReviewError("Criterion evidence references cannot be duplicated.")
        if assessment in {"supports", "contradicts"} and not clean_refs:
            raise AgentOwnerReviewError(
                "A supporting or contradicting criterion assessment requires a cited evidence excerpt."
            )

        finding_prefix = (
            f"contract_sha256={task_contract_sha256}; criterion_{index} [UNRESOLVED]:"
        )
        simulated_finding_prefix = "SIMULATED result; " + finding_prefix
        matching_findings = [
            finding for finding in findings
            if finding.startswith(finding_prefix)
            or finding.startswith(simulated_finding_prefix)
        ]
        if len(matching_findings) != 1:
            raise AgentOwnerReviewError("Reviewer finding does not match the requested criterion index.")
        finding = matching_findings[0]
        for reference in clean_refs:
            if reference["artifact_ref"] not in declared_refs:
                raise AgentOwnerReviewError("Owner review references an artifact absent from the task result.")
            marker = (
                f"artifact={reference['artifact_ref']}; "
                f"sha256={reference['artifact_sha256']}; "
                f"quote_sha256={reference['excerpt_sha256']}; quote="
            )
            if marker not in finding:
                raise AgentOwnerReviewError(
                    "Owner review evidence fingerprints must match the linked reviewer finding."
                )
        total_refs += len(clean_refs)
        if total_refs > _MAX_EVIDENCE_REFS_TOTAL:
            raise AgentOwnerReviewError("Owner review may cite no more than 20 evidence excerpts in total.")
        seen_indexes.add(index)
        normalized.append(
            {
                "criterion_index": index,
                "assessment": assessment,
                "evidence_refs": clean_refs,
                "rationale": rationale,
            }
        )

    if seen_indexes != set(range(1, len(acceptance_criteria) + 1)):
        raise AgentOwnerReviewError("Owner review must assess every task-contract criterion exactly once.")
    normalized.sort(key=lambda record: record["criterion_index"])
    return tuple(normalized)


def _validate_verdict(verdict: Any, decisions: tuple[dict[str, Any], ...]) -> str:
    if not isinstance(verdict, str) or verdict not in _OWNER_VERDICTS:
        raise AgentOwnerReviewError("Owner review verdict is not supported.")
    assessments = {item["assessment"] for item in decisions}
    if verdict == "supports_all_criteria" and assessments != {"supports"}:
        raise AgentOwnerReviewError("supports_all_criteria requires every criterion to be supported.")
    if verdict == "changes_requested" and "contradicts" not in assessments:
        raise AgentOwnerReviewError("changes_requested requires at least one contradicting criterion.")
    if verdict == "insufficient_evidence" and "insufficient_evidence" not in assessments:
        raise AgentOwnerReviewError("insufficient_evidence requires an insufficient criterion assessment.")
    if verdict == "requires_domain_expert" and "requires_domain_expert" not in assessments:
        raise AgentOwnerReviewError("requires_domain_expert requires an expert-referral assessment.")
    if verdict == "rejected" and "contradicts" not in assessments:
        raise AgentOwnerReviewError("rejected requires at least one contradicting criterion.")
    return verdict


def _from_row(row: sqlite3.Row) -> AgentRunOwnerReview:
    return AgentRunOwnerReview(
        review_id=row["review_id"],
        run_id=row["run_id"],
        task_contract_sha256=row["task_contract_sha256"],
        review_message_id=row["review_message_id"],
        reviewer_id=row["reviewer_id"],
        verdict=row["verdict"],
        criterion_decisions=tuple(json.loads(row["criterion_decisions_json"])),
        rationale=row["rationale"],
        idempotency_key=row["idempotency_key"],
        created_at=row["created_at"],
    )


class AgentRunOwnerReviewLedger:
    """Append-only owner adjudication records for exact source-bound agent reviews.

    The ledger records a human interpretation of each criterion and evidence excerpt. It is
    deliberately separate from the agent-run state machine: writing a review never accepts,
    completes, executes, merges, publishes or otherwise transitions the underlying run.
    """

    def __init__(self, database_path: str, *, runs: Any) -> None:
        if not isinstance(database_path, str) or not database_path.strip():
            raise ValueError("database_path must be a non-empty string.")
        if runs is None or not all(
            callable(getattr(runs, method, None))
            for method in ("get_run", "list_messages")
        ):
            raise TypeError("runs must provide get_run and list_messages.")
        self.database_path = database_path
        self.runs = runs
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
                CREATE TABLE IF NOT EXISTS agent_run_owner_reviews (
                    review_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL REFERENCES agent_runs(run_id) ON DELETE RESTRICT,
                    task_contract_sha256 TEXT NOT NULL CHECK (length(task_contract_sha256) = 64),
                    review_message_id TEXT NOT NULL REFERENCES agent_messages(message_id) ON DELETE RESTRICT,
                    reviewer_id TEXT NOT NULL CHECK (length(reviewer_id) BETWEEN 1 AND 128),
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
                    rationale TEXT NOT NULL CHECK (length(rationale) BETWEEN 20 AND 1500),
                    idempotency_key TEXT NOT NULL UNIQUE,
                    request_hash TEXT NOT NULL CHECK (length(request_hash) = 64),
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS agent_run_owner_reviews_recent_idx
                    ON agent_run_owner_reviews(run_id, created_at DESC, review_id);

                CREATE TRIGGER IF NOT EXISTS agent_run_owner_reviews_no_update
                BEFORE UPDATE ON agent_run_owner_reviews
                BEGIN
                    SELECT RAISE(ABORT, 'agent run owner reviews are append-only');
                END;

                CREATE TRIGGER IF NOT EXISTS agent_run_owner_reviews_no_delete
                BEFORE DELETE ON agent_run_owner_reviews
                BEGIN
                    SELECT RAISE(ABORT, 'agent run owner reviews are append-only');
                END;
                """
            )

    def record_review(
        self,
        run_id: str,
        *,
        task_contract_sha256: str,
        review_message_id: str,
        reviewer_id: str,
        verdict: str,
        criterion_decisions: Sequence[dict[str, Any]],
        rationale: str,
        idempotency_key: str,
    ) -> tuple[AgentRunOwnerReview, bool]:
        clean_run_id = _canonical_uuid(run_id, "run_id")
        clean_review_message_id = _canonical_uuid(review_message_id, "review_message_id")
        if not isinstance(task_contract_sha256, str) or not _SHA256_RE.fullmatch(task_contract_sha256):
            raise AgentOwnerReviewError("task_contract_sha256 must be a lowercase SHA-256 digest.")
        if (
            not isinstance(reviewer_id, str)
            or not reviewer_id.strip()
            or reviewer_id != reviewer_id.strip()
            or len(reviewer_id) > 128
            or any(ord(char) < 33 or ord(char) == 127 for char in reviewer_id)
        ):
            raise AgentOwnerReviewError("reviewer_id must be a configured audit identity.")
        if not isinstance(idempotency_key, str) or not _IDEMPOTENCY_RE.fullmatch(idempotency_key):
            raise AgentOwnerReviewError("idempotency_key is invalid.")

        run = self.runs.get_run(clean_run_id)
        if run is None:
            raise AgentOwnerReviewNotFound("Source-bound agent run was not found.")
        if run.get("status") != "awaiting_review":
            raise AgentOwnerReviewError("Owner adjudication is available only while the run awaits review.")
        if run.get("task_contract_sha256") != task_contract_sha256:
            raise AgentOwnerReviewError("Owner review task-contract digest does not match the immutable run.")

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
            raise AgentOwnerReviewError(
                "Exactly one linked task result from the assigned agent is required."
            )
        review_message = next(
            (
                message for message in messages
                if message.get("message_id") == clean_review_message_id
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
            raise AgentOwnerReviewError(
                "The owner decision must reference a linked blocked finding from the dedicated reviewer."
            )

        decisions = _validate_decisions(
            criterion_decisions,
            acceptance_criteria=run.get("task_contract", {}).get("acceptance_criteria"),
            task_result=task_results[0],
            review_message=review_message,
            task_contract_sha256=task_contract_sha256,
        )
        simulated_result = task_results[0]["payload"]["summary"].lstrip().upper().startswith(
            "SIMULATED:"
        )
        if simulated_result and verdict not in {
            "insufficient_evidence", "requires_domain_expert"
        }:
            raise AgentOwnerReviewError(
                "A simulated task result can only be recorded as insufficient evidence or an expert referral."
            )
        clean_verdict = _validate_verdict(verdict, decisions)
        clean_rationale = _clean_rationale(
            rationale,
            field="rationale",
            minimum=20,
            maximum=_MAX_RATIONALE_CHARS,
        )
        try:
            require_provider_safe_texts(
                [clean_rationale, *(item["rationale"] for item in decisions)]
            )
        except ProviderDataPolicyError as exc:
            raise AgentOwnerReviewError(
                "Owner review rationale was blocked by the privacy data policy: "
                + ",".join(sorted(set(exc.categories)))
            ) from None

        decision_payload = [dict(item) for item in decisions]
        request_data = {
            "run_id": clean_run_id,
            "task_contract_sha256": task_contract_sha256,
            "review_message_id": clean_review_message_id,
            "reviewer_id": reviewer_id,
            "verdict": clean_verdict,
            "criterion_decisions": decision_payload,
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
                raise AgentOwnerReviewError("Agent run changed while owner adjudication was being recorded.")
            existing = conn.execute(
                "SELECT * FROM agent_run_owner_reviews WHERE idempotency_key=?",
                (idempotency_key,),
            ).fetchone()
            if existing is not None:
                record = _from_row(existing)
                if record.run_id != clean_run_id or existing["request_hash"] != request_hash:
                    raise AgentOwnerReviewConflict("Idempotency key belongs to a different owner review.")
                conn.commit()
                return record, False

            review_id = str(uuid.uuid4())
            conn.execute(
                """
                INSERT INTO agent_run_owner_reviews (
                    review_id, run_id, task_contract_sha256, review_message_id,
                    reviewer_id, verdict, criterion_decisions_json, rationale,
                    idempotency_key, request_hash, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    review_id,
                    clean_run_id,
                    task_contract_sha256,
                    clean_review_message_id,
                    reviewer_id,
                    clean_verdict,
                    _canonical_json(decision_payload),
                    clean_rationale,
                    idempotency_key,
                    request_hash,
                    now,
                ),
            )
            row = conn.execute(
                "SELECT * FROM agent_run_owner_reviews WHERE review_id=?",
                (review_id,),
            ).fetchone()
            conn.commit()
            assert row is not None
            record = _from_row(row)
            return record, True
        except AgentOwnerReviewConflict:
            if conn.in_transaction:
                conn.rollback()
            raise
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            conn.close()

    def list_reviews(
        self,
        run_id: str,
        *,
        limit: int = 20,
    ) -> list[AgentRunOwnerReview]:
        clean_run_id = _canonical_uuid(run_id, "run_id")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise AgentOwnerReviewError("limit must be between 1 and 100.")
        if self.runs.get_run(clean_run_id) is None:
            raise AgentOwnerReviewNotFound("Source-bound agent run was not found.")
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT * FROM agent_run_owner_reviews
                WHERE run_id=?
                ORDER BY created_at DESC, rowid DESC
                LIMIT ?
                """,
                (clean_run_id, limit),
            ).fetchall()
        return [_from_row(row) for row in rows]

from __future__ import annotations

import json
import sqlite3
import unicodedata
import uuid
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Literal, Sequence

from .claim_ledger import ClaimLedger
from .config import ensure_database_directory
from .privacy import ProviderDataPolicyError, require_provider_safe_texts


_REVIEW_VERDICTS = frozenset(
    {
        "supports_claim",
        "contradicts_claim",
        "insufficient_evidence",
        "requires_domain_expert",
    }
)
_MAX_EVIDENCE_IDS = 20
_MAX_RATIONALE_CHARS = 1_500


class ClaimReviewError(ValueError):
    """A safe, machine-readable human claim-review validation error."""

    def __init__(self, code: str, categories: Sequence[str] = ()) -> None:
        self.code = code
        self.categories = tuple(sorted(set(categories)))
        super().__init__(code)


@dataclass(frozen=True)
class ClaimSemanticReview:
    review_id: str
    claim_id: str
    reviewer_id: str
    verdict: str
    evidence_ids: tuple[str, ...]
    rationale: str
    created_at: str


def _utc_timestamp(value: datetime | None = None) -> str:
    instant = value or datetime.now(timezone.utc)
    if instant.tzinfo is None or instant.utcoffset() is None:
        raise ClaimReviewError("timezone_aware_timestamp_required")
    return instant.astimezone(timezone.utc).isoformat(timespec="microseconds")


def _canonical_uuid(value: str, code: str) -> str:
    if not isinstance(value, str) or len(value) != 36:
        raise ClaimReviewError(code)
    try:
        parsed = uuid.UUID(value)
    except (ValueError, TypeError, AttributeError):
        raise ClaimReviewError(code) from None
    if str(parsed) != value:
        raise ClaimReviewError(code)
    return value


def _from_row(row: sqlite3.Row) -> ClaimSemanticReview:
    return ClaimSemanticReview(
        review_id=row["review_id"],
        claim_id=row["claim_id"],
        reviewer_id=row["reviewer_id"],
        verdict=row["verdict"],
        evidence_ids=tuple(json.loads(row["evidence_ids_json"])),
        rationale=row["rationale"],
        created_at=row["created_at"],
    )


class ClaimReviewLedger:
    """Append-only human semantic reviews, separate from source-reference status.

    A human verdict records an interpretation of selected claim/evidence pairs. It never
    edits the original claim, citation relationship, freshness calculation, or source status.
    Later reviews append a new record; history is retained.
    """

    def __init__(self, database_path: str) -> None:
        if not isinstance(database_path, str) or not database_path.strip():
            raise ValueError("database_path must be a non-empty string.")
        self.database_path = database_path
        ensure_database_directory(database_path)
        self.claim_ledger = ClaimLedger(database_path)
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
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS research_claim_semantic_reviews (
                    review_id TEXT PRIMARY KEY,
                    claim_id TEXT NOT NULL REFERENCES research_claims(claim_id),
                    reviewer_id TEXT NOT NULL CHECK (length(reviewer_id) BETWEEN 1 AND 128),
                    verdict TEXT NOT NULL CHECK (
                        verdict IN (
                            'supports_claim',
                            'contradicts_claim',
                            'insufficient_evidence',
                            'requires_domain_expert'
                        )
                    ),
                    evidence_ids_json TEXT NOT NULL,
                    rationale TEXT NOT NULL CHECK (length(rationale) BETWEEN 20 AND 1500),
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS research_claim_semantic_reviews_recent_idx
                ON research_claim_semantic_reviews(claim_id, created_at DESC, review_id)
                """
            )

    @staticmethod
    def _validate_evidence_ids(evidence_ids: Sequence[str]) -> tuple[str, ...]:
        if isinstance(evidence_ids, (str, bytes)) or not isinstance(evidence_ids, Sequence):
            raise ClaimReviewError("evidence_ids_must_be_a_sequence")
        if not 1 <= len(evidence_ids) <= _MAX_EVIDENCE_IDS:
            raise ClaimReviewError("invalid_evidence_id_count")
        normalized = tuple(
            _canonical_uuid(value, "invalid_evidence_id")
            for value in evidence_ids
        )
        if len(set(normalized)) != len(normalized):
            raise ClaimReviewError("duplicate_evidence_id")
        return normalized

    @staticmethod
    def _validate_rationale(rationale: str) -> str:
        if not isinstance(rationale, str):
            raise ClaimReviewError("invalid_rationale")
        normalized = unicodedata.normalize("NFKC", rationale).strip()
        if (
            not 20 <= len(normalized) <= _MAX_RATIONALE_CHARS
            or any(ord(char) < 32 and char not in "\n\t" for char in normalized)
        ):
            raise ClaimReviewError("invalid_rationale")
        try:
            require_provider_safe_texts([normalized])
        except ProviderDataPolicyError as exc:
            raise ClaimReviewError(
                "rationale_sensitive_pattern_detected",
                exc.categories,
            ) from None
        return normalized

    @staticmethod
    def _validate_reviewer(reviewer_id: str) -> str:
        if (
            not isinstance(reviewer_id, str)
            or not reviewer_id.strip()
            or len(reviewer_id) > 128
            or any(ord(char) < 33 or ord(char) == 127 for char in reviewer_id)
        ):
            raise ClaimReviewError("invalid_reviewer_identity")
        return reviewer_id

    def record_review(
        self,
        claim_id: str,
        *,
        reviewer_id: str,
        verdict: Literal[
            "supports_claim",
            "contradicts_claim",
            "insufficient_evidence",
            "requires_domain_expert",
        ],
        evidence_ids: Sequence[str],
        rationale: str,
        now: datetime | None = None,
    ) -> ClaimSemanticReview:
        claim_id = _canonical_uuid(claim_id, "invalid_claim_id")
        reviewer = self._validate_reviewer(reviewer_id)
        if not isinstance(verdict, str) or verdict not in _REVIEW_VERDICTS:
            raise ClaimReviewError("invalid_review_verdict")
        selected_evidence_ids = self._validate_evidence_ids(evidence_ids)
        safe_rationale = self._validate_rationale(rationale)
        created_at = _utc_timestamp(now)

        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            claim = conn.execute(
                "SELECT 1 FROM research_claims WHERE claim_id=?",
                (claim_id,),
            ).fetchone()
            if claim is None:
                raise ClaimReviewError("unknown_claim_id")

            placeholders = ",".join("?" for _ in selected_evidence_ids)
            rows = conn.execute(
                f"""
                SELECT evidence_id
                FROM research_claim_evidence
                WHERE claim_id=? AND evidence_id IN ({placeholders})
                """,
                (claim_id, *selected_evidence_ids),
            ).fetchall()
            allowed = {row["evidence_id"] for row in rows}
            if allowed != set(selected_evidence_ids):
                raise ClaimReviewError("evidence_not_attached_to_claim")

            review_id = str(uuid.uuid4())
            conn.execute(
                """
                INSERT INTO research_claim_semantic_reviews (
                    review_id, claim_id, reviewer_id, verdict,
                    evidence_ids_json, rationale, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    review_id,
                    claim_id,
                    reviewer,
                    verdict,
                    json.dumps(selected_evidence_ids, separators=(",", ":")),
                    safe_rationale,
                    created_at,
                ),
            )
            row = conn.execute(
                "SELECT * FROM research_claim_semantic_reviews WHERE review_id=?",
                (review_id,),
            ).fetchone()
            conn.commit()
            assert row is not None
            return _from_row(row)
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def list_reviews(
        self,
        claim_id: str,
        *,
        limit: int = 20,
    ) -> list[ClaimSemanticReview]:
        claim_id = _canonical_uuid(claim_id, "invalid_claim_id")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise ClaimReviewError("invalid_review_limit")
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT * FROM research_claim_semantic_reviews
                WHERE claim_id=?
                ORDER BY created_at DESC, rowid DESC
                LIMIT ?
                """,
                (claim_id, limit),
            ).fetchall()
        return [_from_row(row) for row in rows]

    def latest_reviews(
        self,
        claim_ids: Sequence[str],
    ) -> dict[str, ClaimSemanticReview]:
        """Return the newest append-only human review for each requested claim."""
        if isinstance(claim_ids, (str, bytes)) or not isinstance(claim_ids, Sequence):
            raise ClaimReviewError("claim_ids_must_be_a_sequence")
        if len(claim_ids) > 500:
            raise ClaimReviewError("too_many_claim_ids")
        normalized = tuple(
            _canonical_uuid(value, "invalid_claim_id")
            for value in claim_ids
        )
        if len(set(normalized)) != len(normalized):
            raise ClaimReviewError("duplicate_claim_id")
        if not normalized:
            return {}

        placeholders = ",".join("?" for _ in normalized)
        query = f"""
            SELECT r.*
            FROM research_claim_semantic_reviews AS r
            WHERE r.claim_id IN ({placeholders})
              AND r.rowid = (
                  SELECT newer.rowid
                  FROM research_claim_semantic_reviews AS newer
                  WHERE newer.claim_id = r.claim_id
                  ORDER BY newer.created_at DESC, newer.rowid DESC
                  LIMIT 1
              )
        """
        with closing(self._connect()) as conn:
            rows = conn.execute(query, normalized).fetchall()
        return {row["claim_id"]: _from_row(row) for row in rows}

    def latest_review(self, claim_id: str) -> ClaimSemanticReview | None:
        reviews = self.list_reviews(claim_id, limit=1)
        return reviews[0] if reviews else None

from __future__ import annotations

import hashlib
import re
import sqlite3
import unicodedata
import uuid
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Literal, Sequence

from .config import ensure_database_directory
from .source_evidence import EvidenceStore, UNTRUSTED_SOURCE_LABEL


_CLAIM_KINDS = frozenset({"source_observation", "hypothesis"})
_RELATIONSHIPS = frozenset({"supports", "contradicts", "context"})
_CLAIM_STATUSES = frozenset(
    {"source_supported", "disputed", "stale", "unsubstantiated"}
)
_MAX_CLAIM_CHARS = 1_000
_MAX_EXCERPT_CHARS = 800
_MIN_EXCERPT_CHARS = 20
_MAX_CITATIONS = 20
_MAX_FRESHNESS_DAYS = 365
_ACTOR = "research_system"


class ClaimLedgerError(RuntimeError):
    """Base class for claim-ledger validation or persistence failures."""


class ClaimConflict(ClaimLedgerError):
    """A stable claim key was reused with a different definition."""


@dataclass(frozen=True)
class ClaimCitationInput:
    evidence_id: str
    relationship: Literal["supports", "contradicts", "context"]
    excerpt: str


@dataclass(frozen=True)
class ClaimEvidenceReference:
    evidence_id: str
    relationship: str
    excerpt: str
    source_url: str
    source_host: str
    retrieved_at: str
    content_type: str
    title: str
    content_sha256: str
    trust_label: str
    is_fresh: bool


@dataclass(frozen=True)
class ClaimAssessment:
    claim_id: str
    claim_text: str
    claim_kind: str
    created_at: str
    updated_at: str
    freshness_days: int
    status: str
    assessed_at: str
    fresh_support_count: int
    fresh_contradiction_count: int
    stale_reference_count: int
    evidence: tuple[ClaimEvidenceReference, ...]
    verification_note: str = (
        "Source support is not independent verification of truth, customer demand, "
        "or a seller's account-specific outcome."
    )


def _timestamp(value: datetime | None = None) -> str:
    instant = value or datetime.now(timezone.utc)
    if instant.tzinfo is None or instant.utcoffset() is None:
        raise ValueError("Claim timestamps must be timezone-aware.")
    return instant.astimezone(timezone.utc).isoformat(timespec="microseconds")


def _canonical_claim_key(claim_text: str, claim_kind: str) -> str:
    normalized = unicodedata.normalize("NFKC", claim_text)
    normalized = re.sub(r"\s+", " ", normalized).strip().casefold()
    digest = hashlib.sha256(
        f"{claim_kind}\n{normalized}".encode("utf-8")
    ).hexdigest()
    return digest


class ClaimLedger:
    """Append-only claim/evidence ledger with deterministic freshness assessment.

    The ledger does not decide whether a public source is truthful. It verifies only that
    each attached excerpt exists verbatim in a stored evidence snapshot and labels the
    relation asserted by the analyst. Assessment states are derived from fresh supporting
    and contradictory references; none of them means a claim is factually verified.
    """

    def __init__(self, database_path: str) -> None:
        if not isinstance(database_path, str) or not database_path.strip():
            raise ValueError("database_path must be a non-empty string.")
        self.database_path = database_path
        ensure_database_directory(database_path)
        # Ensure the referenced evidence table exists before creating foreign keys.
        self.evidence_store = EvidenceStore(database_path)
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
                CREATE TABLE IF NOT EXISTS research_claims (
                    claim_id TEXT PRIMARY KEY,
                    claim_key TEXT NOT NULL UNIQUE,
                    claim_text TEXT NOT NULL CHECK (length(claim_text) BETWEEN 1 AND 1000),
                    claim_kind TEXT NOT NULL CHECK (
                        claim_kind IN ('source_observation', 'hypothesis')
                    ),
                    freshness_days INTEGER NOT NULL CHECK (
                        freshness_days BETWEEN 1 AND 365
                    ),
                    created_by TEXT NOT NULL CHECK (created_by = 'research_system'),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS research_claim_evidence (
                    citation_id TEXT PRIMARY KEY,
                    claim_id TEXT NOT NULL REFERENCES research_claims(claim_id),
                    evidence_id TEXT NOT NULL REFERENCES research_evidence(evidence_id),
                    relationship TEXT NOT NULL CHECK (
                        relationship IN ('supports', 'contradicts', 'context')
                    ),
                    excerpt TEXT NOT NULL CHECK (length(excerpt) BETWEEN 20 AND 800),
                    created_at TEXT NOT NULL,
                    UNIQUE(claim_id, evidence_id, relationship, excerpt)
                );

                CREATE TABLE IF NOT EXISTS research_claim_events (
                    event_id TEXT PRIMARY KEY,
                    claim_id TEXT NOT NULL REFERENCES research_claims(claim_id),
                    event_type TEXT NOT NULL CHECK (
                        event_type IN ('claim_created', 'citation_added')
                    ),
                    actor TEXT NOT NULL CHECK (actor = 'research_system'),
                    evidence_id TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS research_claims_recent_idx
                    ON research_claims(created_at DESC, claim_id);

                CREATE INDEX IF NOT EXISTS research_claim_evidence_claim_idx
                    ON research_claim_evidence(claim_id, created_at);

                CREATE INDEX IF NOT EXISTS research_claim_events_recent_idx
                    ON research_claim_events(created_at DESC, event_id);
                """
            )

    @staticmethod
    def _validate_claim(
        claim_text: str,
        claim_kind: str,
        freshness_days: int,
    ) -> tuple[str, str, int]:
        if not isinstance(claim_text, str):
            raise ValueError("claim_text must be a string.")
        normalized_text = unicodedata.normalize("NFKC", claim_text).strip()
        if (
            not normalized_text
            or len(normalized_text) > _MAX_CLAIM_CHARS
            or any(ord(char) < 32 and char not in "\n\t" for char in normalized_text)
        ):
            raise ValueError("claim_text must contain 1-1000 printable characters.")
        if not isinstance(claim_kind, str) or claim_kind not in _CLAIM_KINDS:
            raise ValueError("claim_kind must be source_observation or hypothesis.")
        if isinstance(freshness_days, bool) or not isinstance(freshness_days, int):
            raise ValueError("freshness_days must be an integer.")
        if not 1 <= freshness_days <= _MAX_FRESHNESS_DAYS:
            raise ValueError("freshness_days must be between 1 and 365.")
        return normalized_text, _canonical_claim_key(normalized_text, claim_kind), freshness_days

    def _validate_citations(
        self,
        citations: Sequence[ClaimCitationInput],
    ) -> tuple[ClaimCitationInput, ...]:
        if isinstance(citations, (str, bytes)) or not isinstance(citations, Sequence):
            raise ValueError("citations must be a sequence of evidence references.")
        if not 1 <= len(citations) <= _MAX_CITATIONS:
            raise ValueError(f"citations must contain between 1 and {_MAX_CITATIONS} entries.")

        normalized: list[ClaimCitationInput] = []
        for citation in citations:
            if not isinstance(citation, ClaimCitationInput):
                raise TypeError("citations may contain only ClaimCitationInput values.")
            if (
                not isinstance(citation.evidence_id, str)
                or not citation.evidence_id
                or len(citation.evidence_id) > 64
            ):
                raise ValueError("evidence_id is invalid.")
            if not isinstance(citation.relationship, str) or citation.relationship not in _RELATIONSHIPS:
                raise ValueError("relationship must be supports, contradicts, or context.")
            if not isinstance(citation.excerpt, str):
                raise ValueError("excerpt must be a string.")
            excerpt = citation.excerpt
            if (
                excerpt != excerpt.strip()
                or not _MIN_EXCERPT_CHARS <= len(excerpt) <= _MAX_EXCERPT_CHARS
                or any(ord(char) < 32 and char not in "\n\t" for char in excerpt)
            ):
                raise ValueError("excerpt must be an exact 20-800 character printable quote.")
            normalized.append(
                ClaimCitationInput(
                    evidence_id=citation.evidence_id,
                    relationship=citation.relationship,
                    excerpt=excerpt,
                )
            )
        return tuple(normalized)

    def create_claim(
        self,
        claim_text: str,
        *,
        claim_kind: str,
        citations: Sequence[ClaimCitationInput],
        freshness_days: int = 30,
        now: datetime | None = None,
    ) -> ClaimAssessment:
        """Create an idempotent claim and attach exact excerpts from stored evidence."""
        text, claim_key, freshness_days = self._validate_claim(
            claim_text,
            claim_kind,
            freshness_days,
        )
        references = self._validate_citations(citations)
        current = _timestamp(now)
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            claim = conn.execute(
                "SELECT * FROM research_claims WHERE claim_key=?",
                (claim_key,),
            ).fetchone()
            created = claim is None
            if claim is None:
                claim_id = str(uuid.uuid4())
                conn.execute(
                    """
                    INSERT INTO research_claims (
                        claim_id, claim_key, claim_text, claim_kind, freshness_days,
                        created_by, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        claim_id,
                        claim_key,
                        text,
                        claim_kind,
                        freshness_days,
                        _ACTOR,
                        current,
                        current,
                    ),
                )
            else:
                claim_id = claim["claim_id"]
                if (
                    _canonical_claim_key(claim["claim_text"], claim["claim_kind"]) != claim_key
                    or claim["claim_kind"] != claim_kind
                    or int(claim["freshness_days"]) != freshness_days
                ):
                    raise ClaimConflict(
                        "The stable claim key already belongs to a different claim definition."
                    )

            if created:
                conn.execute(
                    """
                    INSERT INTO research_claim_events (
                        event_id, claim_id, event_type, actor, evidence_id, created_at
                    ) VALUES (?, ?, 'claim_created', ?, NULL, ?)
                    """,
                    (str(uuid.uuid4()), claim_id, _ACTOR, current),
                )

            any_new_citations = False
            for citation in references:
                evidence = conn.execute(
                    """
                    SELECT text_content, trust_label, status_code
                    FROM research_evidence WHERE evidence_id=?
                    """,
                    (citation.evidence_id,),
                ).fetchone()
                if evidence is None:
                    raise ValueError("citation references an unknown evidence_id.")
                if (
                    evidence["trust_label"] != UNTRUSTED_SOURCE_LABEL
                    or int(evidence["status_code"]) != 200
                ):
                    raise ValueError("citation evidence is not an accepted public-source snapshot.")
                if citation.excerpt not in evidence["text_content"]:
                    raise ValueError(
                        "excerpt must occur verbatim in the referenced evidence snapshot."
                    )

                cursor = conn.execute(
                    """
                    INSERT OR IGNORE INTO research_claim_evidence (
                        citation_id, claim_id, evidence_id, relationship, excerpt, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        claim_id,
                        citation.evidence_id,
                        citation.relationship,
                        citation.excerpt,
                        current,
                    ),
                )
                if cursor.rowcount == 1:
                    any_new_citations = True
                    conn.execute(
                        """
                        INSERT INTO research_claim_events (
                            event_id, claim_id, event_type, actor, evidence_id, created_at
                        ) VALUES (?, ?, 'citation_added', ?, ?, ?)
                        """,
                        (
                            str(uuid.uuid4()),
                            claim_id,
                            _ACTOR,
                            citation.evidence_id,
                            current,
                        ),
                    )

            if created or any_new_citations:
                conn.execute(
                    "UPDATE research_claims SET updated_at=? WHERE claim_id=?",
                    (current, claim_id),
                )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

        assessment = self.get_claim(claim_id, now=now)
        assert assessment is not None
        return assessment

    def add_citation(
        self,
        claim_id: str,
        citation: ClaimCitationInput,
        *,
        now: datetime | None = None,
    ) -> ClaimAssessment:
        """Append one supporting, contradicting, or context reference to an existing claim."""
        if not isinstance(claim_id, str) or not claim_id or len(claim_id) > 64:
            raise ValueError("claim_id is invalid.")
        references = self._validate_citations([citation])
        current = _timestamp(now)
        reference = references[0]
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            exists = conn.execute(
                "SELECT 1 FROM research_claims WHERE claim_id=?",
                (claim_id,),
            ).fetchone()
            if exists is None:
                raise ValueError("claim_id does not exist.")
            evidence = conn.execute(
                """
                SELECT text_content, trust_label, status_code
                FROM research_evidence WHERE evidence_id=?
                """,
                (reference.evidence_id,),
            ).fetchone()
            if evidence is None:
                raise ValueError("citation references an unknown evidence_id.")
            if (
                evidence["trust_label"] != UNTRUSTED_SOURCE_LABEL
                or int(evidence["status_code"]) != 200
            ):
                raise ValueError("citation evidence is not an accepted public-source snapshot.")
            if reference.excerpt not in evidence["text_content"]:
                raise ValueError("excerpt must occur verbatim in the referenced evidence snapshot.")

            cursor = conn.execute(
                """
                INSERT OR IGNORE INTO research_claim_evidence (
                    citation_id, claim_id, evidence_id, relationship, excerpt, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    claim_id,
                    reference.evidence_id,
                    reference.relationship,
                    reference.excerpt,
                    current,
                ),
            )
            if cursor.rowcount == 1:
                conn.execute(
                    """
                    INSERT INTO research_claim_events (
                        event_id, claim_id, event_type, actor, evidence_id, created_at
                    ) VALUES (?, ?, 'citation_added', ?, ?, ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        claim_id,
                        _ACTOR,
                        reference.evidence_id,
                        current,
                    ),
                )
                conn.execute(
                    "UPDATE research_claims SET updated_at=? WHERE claim_id=?",
                    (current, claim_id),
                )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

        assessment = self.get_claim(claim_id, now=now)
        assert assessment is not None
        return assessment

    def _assess_row(
        self,
        claim: sqlite3.Row,
        rows: Sequence[sqlite3.Row],
        *,
        now: datetime,
    ) -> ClaimAssessment:
        references: list[ClaimEvidenceReference] = []
        fresh_support = 0
        fresh_contradictions = 0
        stale_references = 0
        for row in rows:
            try:
                retrieved_at = datetime.fromisoformat(row["retrieved_at"])
                if retrieved_at.tzinfo is None or retrieved_at.utcoffset() is None:
                    raise ValueError("naive evidence timestamp")
                age_seconds = (
                    now.astimezone(timezone.utc)
                    - retrieved_at.astimezone(timezone.utc)
                ).total_seconds()
                fresh = 0 <= age_seconds <= int(claim["freshness_days"]) * 86400
            except (TypeError, ValueError):
                fresh = False

            if fresh and row["relationship"] == "supports":
                fresh_support += 1
            elif fresh and row["relationship"] == "contradicts":
                fresh_contradictions += 1
            elif not fresh:
                stale_references += 1

            references.append(
                ClaimEvidenceReference(
                    evidence_id=row["evidence_id"],
                    relationship=row["relationship"],
                    excerpt=row["excerpt"],
                    source_url=row["final_url"],
                    source_host=row["source_host"],
                    retrieved_at=row["retrieved_at"],
                    content_type=row["content_type"],
                    title=row["title"],
                    content_sha256=row["content_sha256"],
                    trust_label=row["trust_label"],
                    is_fresh=fresh,
                )
            )

        if fresh_contradictions:
            status = "disputed"
        elif fresh_support:
            status = "source_supported"
        elif stale_references:
            status = "stale"
        else:
            status = "unsubstantiated"

        return ClaimAssessment(
            claim_id=claim["claim_id"],
            claim_text=claim["claim_text"],
            claim_kind=claim["claim_kind"],
            created_at=claim["created_at"],
            updated_at=claim["updated_at"],
            freshness_days=int(claim["freshness_days"]),
            status=status,
            assessed_at=_timestamp(now),
            fresh_support_count=fresh_support,
            fresh_contradiction_count=fresh_contradictions,
            stale_reference_count=stale_references,
            evidence=tuple(references),
        )

    def get_claim(
        self,
        claim_id: str,
        *,
        now: datetime | None = None,
    ) -> ClaimAssessment | None:
        if not isinstance(claim_id, str) or not claim_id or len(claim_id) > 64:
            raise ValueError("claim_id is invalid.")
        instant = now or datetime.now(timezone.utc)
        if instant.tzinfo is None or instant.utcoffset() is None:
            raise ValueError("now must be timezone-aware.")
        with closing(self._connect()) as conn:
            claim = conn.execute(
                "SELECT * FROM research_claims WHERE claim_id=?",
                (claim_id,),
            ).fetchone()
            if claim is None:
                return None
            citations = conn.execute(
                """
                SELECT c.evidence_id, c.relationship, c.excerpt,
                       e.final_url, e.source_host, e.retrieved_at, e.content_type,
                       e.title, e.content_sha256, e.trust_label
                FROM research_claim_evidence AS c
                JOIN research_evidence AS e ON e.evidence_id=c.evidence_id
                WHERE c.claim_id=?
                ORDER BY e.retrieved_at DESC, c.citation_id
                """,
                (claim_id,),
            ).fetchall()
        return self._assess_row(claim, citations, now=instant)

    def list_recent(
        self,
        *,
        limit: int = 50,
        now: datetime | None = None,
    ) -> list[ClaimAssessment]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500.")
        instant = now or datetime.now(timezone.utc)
        if instant.tzinfo is None or instant.utcoffset() is None:
            raise ValueError("now must be timezone-aware.")
        with closing(self._connect()) as conn:
            claims = conn.execute(
                """
                SELECT * FROM research_claims
                ORDER BY created_at DESC, claim_id
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            results: list[ClaimAssessment] = []
            for claim in claims:
                citations = conn.execute(
                    """
                    SELECT c.evidence_id, c.relationship, c.excerpt,
                           e.final_url, e.source_host, e.retrieved_at, e.content_type,
                           e.title, e.content_sha256, e.trust_label
                    FROM research_claim_evidence AS c
                    JOIN research_evidence AS e ON e.evidence_id=c.evidence_id
                    WHERE c.claim_id=?
                    ORDER BY e.retrieved_at DESC, c.citation_id
                    """,
                    (claim["claim_id"],),
                ).fetchall()
                results.append(self._assess_row(claim, citations, now=instant))
        return results

    def list_events(self, *, limit: int = 100) -> list[dict[str, str | None]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500.")
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT event_id, claim_id, event_type, actor, evidence_id, created_at
                FROM research_claim_events
                ORDER BY created_at DESC, rowid DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

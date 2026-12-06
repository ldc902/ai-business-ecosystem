from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import uuid
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Iterator, Literal, Mapping
from pathlib import Path

_KEY_RE = re.compile(r"^[\x21-\x7e]{1,128}$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_ATTEMPT_NAMESPACE = uuid.UUID("867ee3e6-7d5e-4df0-b651-30af71dc8f16")


class CouncilReviewIdempotencyError(RuntimeError):
    """The durable HTTP idempotency ledger could not safely coordinate a request."""


class CouncilReviewIdempotencyConflict(CouncilReviewIdempotencyError):
    """An idempotency key conflicts with another request or active attempt."""


@dataclass(frozen=True, slots=True)
class CouncilReviewIdempotencyDecision:
    state: Literal["claimed", "replay", "in_progress"]
    key_sha256: str
    request_sha256: str
    round_id: str
    attempt_id: str
    status_code: int | None = None
    response: dict[str, Any] | None = None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _canonical_response(value: Mapping[str, Any]) -> str:
    if not isinstance(value, Mapping):
        raise CouncilReviewIdempotencyError("The idempotent response must be a JSON object.")
    try:
        result = json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        result.encode("utf-8", "strict")
    except (TypeError, ValueError, UnicodeEncodeError, RecursionError):
        raise CouncilReviewIdempotencyError("The idempotent response is not strict JSON.") from None
    if len(result.encode("utf-8")) > 64 * 1024:
        raise CouncilReviewIdempotencyError("The idempotent response exceeds its byte limit.")
    return result


def _parse_response(value: Any) -> dict[str, Any]:
    if not isinstance(value, str) or not value:
        raise CouncilReviewIdempotencyError("Stored idempotency response is missing.")
    try:
        response = json.loads(value)
    except (json.JSONDecodeError, TypeError, ValueError, RecursionError):
        raise CouncilReviewIdempotencyError("Stored idempotency response is malformed.") from None
    if not isinstance(response, dict) or _canonical_response(response) != value:
        raise CouncilReviewIdempotencyError("Stored idempotency response is not canonical.")
    return response


class CouncilReviewHTTPIdempotencyStore:
    """Append-only idempotency claims and events, sharing the council SQLite database.

    Raw Idempotency-Key values are never stored; only SHA-256 digests are retained.
    A stable UUIDv5 round ID is derived from the key digest. The append-only event log
    tracks started, released and completed attempts. An expired in-progress attempt can
    be retried safely because every retry is bound to the same immutable round ID.
    """

    def __init__(self, database_path: str, *, lease_seconds: int = 600) -> None:
        if not isinstance(database_path, str) or not database_path.strip():
            raise ValueError("database_path must be a non-empty string.")
        if (
            isinstance(lease_seconds, bool)
            or not isinstance(lease_seconds, int)
            or not 30 <= lease_seconds <= 3600
        ):
            raise ValueError("lease_seconds must be between 30 and 3600 seconds.")
        self.database_path = database_path
        self.lease_seconds = lease_seconds
        parent = Path(database_path).expanduser().parent
        parent.mkdir(parents=True, exist_ok=True)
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
                CREATE TABLE IF NOT EXISTS council_review_http_idempotency_claims (
                    key_sha256 TEXT PRIMARY KEY CHECK(length(key_sha256)=64),
                    request_sha256 TEXT NOT NULL CHECK(length(request_sha256)=64),
                    round_id TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS council_review_http_idempotency_events (
                    key_sha256 TEXT NOT NULL
                        REFERENCES council_review_http_idempotency_claims(key_sha256) ON DELETE RESTRICT,
                    sequence INTEGER NOT NULL CHECK(sequence >= 1),
                    event_type TEXT NOT NULL CHECK(event_type IN ('started','released','completed')),
                    attempt_id TEXT NOT NULL,
                    status_code INTEGER,
                    response_json TEXT,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY(key_sha256, sequence),
                    CHECK(
                        (event_type='completed' AND status_code IS NOT NULL AND status_code BETWEEN 200 AND 299 AND response_json IS NOT NULL)
                        OR
                        (event_type IN ('started','released') AND status_code IS NULL AND response_json IS NULL)
                    )
                );

                CREATE TRIGGER IF NOT EXISTS council_review_http_idempotency_claims_no_update
                BEFORE UPDATE ON council_review_http_idempotency_claims
                BEGIN SELECT RAISE(ABORT, 'idempotency claims are append-only'); END;

                CREATE TRIGGER IF NOT EXISTS council_review_http_idempotency_claims_no_delete
                BEFORE DELETE ON council_review_http_idempotency_claims
                BEGIN SELECT RAISE(ABORT, 'idempotency claims are append-only'); END;

                CREATE TRIGGER IF NOT EXISTS council_review_http_idempotency_events_no_update
                BEFORE UPDATE ON council_review_http_idempotency_events
                BEGIN SELECT RAISE(ABORT, 'idempotency events are append-only'); END;

                CREATE TRIGGER IF NOT EXISTS council_review_http_idempotency_events_no_delete
                BEFORE DELETE ON council_review_http_idempotency_events
                BEGIN SELECT RAISE(ABORT, 'idempotency events are append-only'); END;
                """
            )

    @staticmethod
    def _validate_request(key: Any, request_sha256: Any) -> tuple[str, str, str, str]:
        if not isinstance(key, str) or not key.isascii() or not _KEY_RE.fullmatch(key):
            raise CouncilReviewIdempotencyConflict(
                "Idempotency-Key must be 1-128 visible ASCII characters."
            )
        if not isinstance(request_sha256, str) or not _SHA256_RE.fullmatch(request_sha256):
            raise CouncilReviewIdempotencyConflict("Request fingerprint must be a lowercase SHA-256 digest.")
        key_digest = hashlib.sha256(key.encode("ascii")).hexdigest()
        round_id = str(uuid.uuid5(_ATTEMPT_NAMESPACE, key_digest))
        return key_digest, request_sha256, round_id, key_digest

    def begin(self, key: str, request_sha256: str) -> CouncilReviewIdempotencyDecision:
        """Claim one operation, replay a completed response or report an active attempt."""
        key_digest, request_digest, round_id, _ = self._validate_request(key, request_sha256)
        now = datetime.now(timezone.utc)
        now_text = _now()
        attempt_id = str(uuid.uuid4())
        try:
            with self._transaction() as connection:
                claim = connection.execute(
                    "SELECT request_sha256, round_id FROM council_review_http_idempotency_claims WHERE key_sha256=?",
                    (key_digest,),
                ).fetchone()
                if claim is None:
                    connection.execute(
                        """
                        INSERT INTO council_review_http_idempotency_claims
                            (key_sha256, request_sha256, round_id, created_at)
                        VALUES (?, ?, ?, ?)
                        """,
                        (key_digest, request_digest, round_id, now_text),
                    )
                else:
                    if claim["request_sha256"] != request_digest:
                        raise CouncilReviewIdempotencyConflict(
                            "Idempotency-Key was already used with different request content."
                        )
                    round_id = str(claim["round_id"])

                previous = connection.execute(
                    """
                    SELECT sequence, event_type, attempt_id, status_code, response_json, created_at
                    FROM council_review_http_idempotency_events
                    WHERE key_sha256=? ORDER BY sequence DESC LIMIT 1
                    """,
                    (key_digest,),
                ).fetchone()
                if previous is not None and previous["event_type"] == "completed":
                    return CouncilReviewIdempotencyDecision(
                        state="replay",
                        key_sha256=key_digest,
                        request_sha256=request_digest,
                        round_id=round_id,
                        attempt_id=str(previous["attempt_id"]),
                        status_code=int(previous["status_code"]),
                        response=_parse_response(previous["response_json"]),
                    )
                if previous is not None and previous["event_type"] == "started":
                    try:
                        started_at = datetime.fromisoformat(
                            str(previous["created_at"]).replace("Z", "+00:00")
                        )
                    except ValueError:
                        raise CouncilReviewIdempotencyError(
                            "Stored idempotency lease timestamp is malformed."
                        ) from None
                    age = (now - started_at.astimezone(timezone.utc)).total_seconds()
                    if age < self.lease_seconds:
                        return CouncilReviewIdempotencyDecision(
                            state="in_progress",
                            key_sha256=key_digest,
                            request_sha256=request_digest,
                            round_id=round_id,
                            attempt_id=str(previous["attempt_id"]),
                        )

                sequence = int(previous["sequence"]) + 1 if previous is not None else 1
                connection.execute(
                    """
                    INSERT INTO council_review_http_idempotency_events
                        (key_sha256, sequence, event_type, attempt_id, created_at)
                    VALUES (?, ?, 'started', ?, ?)
                    """,
                    (key_digest, sequence, attempt_id, now_text),
                )
        except CouncilReviewIdempotencyConflict:
            raise
        except CouncilReviewIdempotencyError:
            raise
        except sqlite3.Error:
            raise CouncilReviewIdempotencyError(
                "The durable idempotency ledger is unavailable."
            ) from None
        return CouncilReviewIdempotencyDecision(
            state="claimed",
            key_sha256=key_digest,
            request_sha256=request_digest,
            round_id=round_id,
            attempt_id=attempt_id,
        )

    def complete(
        self,
        claim: CouncilReviewIdempotencyDecision,
        *,
        status_code: int,
        response: Mapping[str, Any],
    ) -> dict[str, Any]:
        """Append the completed response once; return the canonical cached response."""
        if not isinstance(claim, CouncilReviewIdempotencyDecision):
            raise TypeError("claim must be a CouncilReviewIdempotencyDecision.")
        if claim.state not in {"claimed", "in_progress"}:
            raise CouncilReviewIdempotencyConflict("Only an active idempotency claim can complete.")
        if isinstance(status_code, bool) or not isinstance(status_code, int) or not 200 <= status_code <= 299:
            raise CouncilReviewIdempotencyConflict("Only successful responses can be cached.")
        encoded = _canonical_response(response)
        try:
            with self._transaction() as connection:
                previous = connection.execute(
                    """
                    SELECT sequence, event_type, attempt_id, status_code, response_json
                    FROM council_review_http_idempotency_events
                    WHERE key_sha256=? ORDER BY sequence DESC LIMIT 1
                    """,
                    (claim.key_sha256,),
                ).fetchone()
                if previous is not None and previous["event_type"] == "completed":
                    return {
                        "status_code": int(previous["status_code"]),
                        "response": _parse_response(previous["response_json"]),
                    }
                if (
                    previous is None
                    or previous["event_type"] != "started"
                    or previous["attempt_id"] != claim.attempt_id
                ):
                    raise CouncilReviewIdempotencyConflict(
                        "The idempotency attempt is no longer the active request."
                    )
                sequence = int(previous["sequence"]) + 1
                connection.execute(
                    """
                    INSERT INTO council_review_http_idempotency_events
                        (key_sha256, sequence, event_type, attempt_id, status_code, response_json, created_at)
                    VALUES (?, ?, 'completed', ?, ?, ?, ?)
                    """,
                    (
                        claim.key_sha256,
                        sequence,
                        claim.attempt_id,
                        status_code,
                        encoded,
                        _now(),
                    ),
                )
        except CouncilReviewIdempotencyConflict:
            raise
        except sqlite3.Error:
            raise CouncilReviewIdempotencyError(
                "The durable idempotency response could not be stored."
            ) from None
        return {"status_code": status_code, "response": json.loads(encoded)}

    def release(self, claim: CouncilReviewIdempotencyDecision) -> None:
        """Append a retryable release only for the caller's still-active attempt."""
        if not isinstance(claim, CouncilReviewIdempotencyDecision):
            raise TypeError("claim must be a CouncilReviewIdempotencyDecision.")
        if claim.state != "claimed":
            return
        try:
            with self._transaction() as connection:
                previous = connection.execute(
                    """
                    SELECT sequence, event_type, attempt_id
                    FROM council_review_http_idempotency_events
                    WHERE key_sha256=? ORDER BY sequence DESC LIMIT 1
                    """,
                    (claim.key_sha256,),
                ).fetchone()
                if (
                    previous is None
                    or previous["event_type"] != "started"
                    or previous["attempt_id"] != claim.attempt_id
                ):
                    return
                connection.execute(
                    """
                    INSERT INTO council_review_http_idempotency_events
                        (key_sha256, sequence, event_type, attempt_id, created_at)
                    VALUES (?, ?, 'released', ?, ?)
                    """,
                    (
                        claim.key_sha256,
                        int(previous["sequence"]) + 1,
                        claim.attempt_id,
                        _now(),
                    ),
                )
        except sqlite3.Error:
            raise CouncilReviewIdempotencyError(
                "The idempotency request could not be released safely."
            ) from None

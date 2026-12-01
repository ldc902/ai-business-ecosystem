from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
import re
import sqlite3
from typing import Any
from uuid import UUID


_MODEL = "qwen3:1.7b"
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_ERROR_CODE = re.compile(r"^[a-z][a-z0-9_]{1,63}$")
_OUTCOMES = frozenset({"succeeded", "failed", "blocked"})
_DATA_SCOPES = frozenset({"synthetic", "public"})


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


class LocalInferenceAuditError(ValueError):
    """A local-inference audit event failed validation or persistence."""


class LocalInferenceAuditLedger:
    """Append-only metadata journal; never stores prompts or model responses."""

    def __init__(self, database_path: str) -> None:
        if not isinstance(database_path, str) or not database_path.strip():
            raise ValueError("database_path must be a non-empty string.")
        self.database_path = database_path
        from .config import ensure_database_directory

        ensure_database_directory(database_path)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self.database_path,
            timeout=10.0,
            isolation_level=None,
        )
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with closing(self._connect()) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS local_inference_events (
                    event_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    provider TEXT NOT NULL CHECK (provider = 'ollama_local'),
                    model TEXT NOT NULL CHECK (model = 'qwen3:1.7b'),
                    data_scope TEXT NOT NULL CHECK (data_scope IN ('synthetic', 'public')),
                    prompt_sha256 TEXT NOT NULL CHECK (length(prompt_sha256) = 64),
                    input_tokens INTEGER NOT NULL CHECK (input_tokens >= 0),
                    output_tokens INTEGER NOT NULL CHECK (output_tokens >= 0),
                    total_tokens INTEGER NOT NULL CHECK (
                        total_tokens = input_tokens + output_tokens
                    ),
                    duration_ms INTEGER NOT NULL CHECK (duration_ms >= 0),
                    outcome TEXT NOT NULL CHECK (
                        outcome IN ('succeeded', 'failed', 'blocked')
                    ),
                    error_code TEXT
                )
                """
            )
            connection.executescript(
                """
                CREATE INDEX IF NOT EXISTS idx_local_inference_events_created
                ON local_inference_events(created_at DESC);

                CREATE TRIGGER IF NOT EXISTS local_inference_events_no_update
                BEFORE UPDATE ON local_inference_events
                BEGIN
                    SELECT RAISE(ABORT, 'local inference events are append-only');
                END;

                CREATE TRIGGER IF NOT EXISTS local_inference_events_no_delete
                BEFORE DELETE ON local_inference_events
                BEGIN
                    SELECT RAISE(ABORT, 'local inference events are append-only');
                END;
                """
            )

    def record(
        self,
        *,
        event_id: str,
        model: str,
        data_scope: str,
        prompt_sha256: str,
        input_tokens: int,
        output_tokens: int,
        duration_ms: int,
        outcome: str,
        error_code: str | None = None,
    ) -> dict[str, Any]:
        try:
            if str(UUID(event_id)) != event_id:
                raise ValueError
        except (TypeError, ValueError, AttributeError):
            raise LocalInferenceAuditError("event_id must be a canonical UUID.") from None

        if model != _MODEL:
            raise LocalInferenceAuditError("model is not in the local inference allowlist.")
        if not isinstance(data_scope, str) or data_scope not in _DATA_SCOPES:
            raise LocalInferenceAuditError("data_scope is not allowed.")
        if not isinstance(prompt_sha256, str) or not _SHA256.fullmatch(prompt_sha256):
            raise LocalInferenceAuditError("prompt_sha256 must be a lowercase SHA-256 digest.")

        for name, value in (
            ("input_tokens", input_tokens),
            ("output_tokens", output_tokens),
            ("duration_ms", duration_ms),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise LocalInferenceAuditError(f"{name} must be a non-negative integer.")

        if not isinstance(outcome, str) or outcome not in _OUTCOMES:
            raise LocalInferenceAuditError("outcome is not supported.")
        if outcome == "succeeded" and error_code is not None:
            raise LocalInferenceAuditError("successful events cannot contain error_code.")
        if outcome != "succeeded" and (
            not isinstance(error_code, str) or not _ERROR_CODE.fullmatch(error_code)
        ):
            raise LocalInferenceAuditError("failed events require a safe error_code.")

        created_at = _now()
        with closing(self._connect()) as connection:
            connection.execute(
                """
                INSERT INTO local_inference_events (
                    event_id, created_at, provider, model, data_scope, prompt_sha256,
                    input_tokens, output_tokens, total_tokens, duration_ms, outcome, error_code
                ) VALUES (?, ?, 'ollama_local', ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event_id,
                    created_at,
                    model,
                    data_scope,
                    prompt_sha256,
                    input_tokens,
                    output_tokens,
                    input_tokens + output_tokens,
                    duration_ms,
                    outcome,
                    error_code,
                ),
            )

        return {
            "event_id": event_id,
            "created_at": created_at,
            "provider": "ollama_local",
            "model": model,
            "data_scope": data_scope,
            "prompt_sha256": prompt_sha256,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": input_tokens + output_tokens,
            "duration_ms": duration_ms,
            "outcome": outcome,
            "error_code": error_code,
        }

    def list_recent(self, limit: int = 50) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise ValueError("limit must be an integer between 1 and 100.")
        with closing(self._connect()) as connection:
            rows = connection.execute(
                """
                SELECT event_id, created_at, provider, model, data_scope, prompt_sha256,
                       input_tokens, output_tokens, total_tokens, duration_ms, outcome,
                       error_code
                FROM local_inference_events
                ORDER BY created_at DESC, event_id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

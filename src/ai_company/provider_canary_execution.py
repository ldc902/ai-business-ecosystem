from __future__ import annotations

import asyncio
import json
import re
import sqlite3
import time
import uuid
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .config import ProviderConfig
from .llm.contracts import GenerationRequest, ProviderError
from .llm.data_sharing import DataSharePermit, payload_fingerprint
from .llm.spend import SpendGuardedProvider
from .providers import OpenAICompatibleChatProvider
from .provider_canary import (
    CANARY_MAX_OUTPUT_TOKENS,
    CANARY_SYSTEM_PROMPT,
    CANARY_TASK_ID,
    CANARY_USER_PROMPT,
    OPENAI_OFFICIAL_BASE_URL,
)


CANARY_TIMEOUT_SECONDS = 20
CANARY_ACKNOWLEDGEMENT = "OPENAI_CANARY_OK"
# GPT-6 Luna supports Chat Completions with reasoning_effort="none".
# Keep this override scoped to the fixed one-call canary, never ordinary agent requests.
CANARY_REASONING_EFFORT_MODEL = "gpt-6-luna"
CANARY_REASONING_EFFORT = "none"
_IDEMPOTENCY_KEY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{7,99}$")
_ACTOR = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:@/-]{0,127}$")
_ERROR_CODE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")


class CanaryExecutionBlocked(RuntimeError):
    """The current owner preflight or configuration does not permit execution."""


class CanaryExecutionConflict(RuntimeError):
    """This idempotency key has already been claimed and must never be replayed."""


class OpenAICanaryExecutionLedger:
    """Append-only canary execution evidence plus a durable at-most-once run claim.

    Prompt text, API keys and model output are never stored. The mutable run row is a
    queryable projection; every state change is also recorded in the append-only event
    table. A claimed key is never reusable, including after an ambiguous failure.
    """

    def __init__(self, database_path: str) -> None:
        if not isinstance(database_path, str) or not database_path.strip():
            raise ValueError("database_path must be a non-empty path.")
        self.database_path = str(Path(database_path).expanduser())
        Path(self.database_path).resolve().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self.database_path, timeout=15.0, isolation_level=None
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=15000")
        return connection

    def _initialize(self) -> None:
        with closing(self._connect()) as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS openai_canary_runs (
                    run_id TEXT PRIMARY KEY,
                    idempotency_key TEXT NOT NULL UNIQUE,
                    actor TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    task_id TEXT NOT NULL,
                    payload_sha256 TEXT NOT NULL CHECK(length(payload_sha256)=64),
                    status TEXT NOT NULL,
                    reservation_id TEXT,
                    rate_card_id TEXT,
                    reserved_cost_micro_usd INTEGER,
                    grant_id TEXT,
                    dispatch_claimed_at TEXT,
                    settled_at TEXT,
                    provider_request_id TEXT,
                    input_tokens INTEGER,
                    output_tokens INTEGER,
                    total_tokens INTEGER,
                    acknowledgement_matches INTEGER,
                    settled_cost_micro_usd INTEGER CHECK(
                        settled_cost_micro_usd IS NULL OR settled_cost_micro_usd >= 0
                    ),
                    error_code TEXT,
                    started_at TEXT NOT NULL,
                    finished_at TEXT,
                    elapsed_ms INTEGER
                );
                CREATE TABLE IF NOT EXISTS openai_canary_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL REFERENCES openai_canary_runs(run_id),
                    event_type TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS openai_canary_events_run_idx
                    ON openai_canary_events(run_id, event_id);
                CREATE TRIGGER IF NOT EXISTS openai_canary_events_no_update
                BEFORE UPDATE ON openai_canary_events
                BEGIN
                    SELECT RAISE(ABORT, 'OpenAI canary events are append-only');
                END;
                CREATE TRIGGER IF NOT EXISTS openai_canary_events_no_delete
                BEFORE DELETE ON openai_canary_events
                BEGIN
                    SELECT RAISE(ABORT, 'OpenAI canary events are append-only');
                END;
                """
            )
            columns = {
                row["name"]
                for row in connection.execute(
                    "PRAGMA table_info(openai_canary_runs)"
                ).fetchall()
            }
            if "settled_cost_micro_usd" not in columns:
                connection.execute(
                    "ALTER TABLE openai_canary_runs "
                    "ADD COLUMN settled_cost_micro_usd INTEGER"
                )
            if "rate_card_id" not in columns:
                connection.execute(
                    "ALTER TABLE openai_canary_runs ADD COLUMN rate_card_id TEXT"
                )
            if "reserved_cost_micro_usd" not in columns:
                connection.execute(
                    "ALTER TABLE openai_canary_runs "
                    "ADD COLUMN reserved_cost_micro_usd INTEGER"
                )

    @staticmethod
    def _timestamp() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="microseconds")

    @staticmethod
    def _append_event(
        connection: sqlite3.Connection,
        run_id: str,
        event_type: str,
        actor: str,
        details: dict[str, Any],
        timestamp: str,
    ) -> None:
        connection.execute(
            """
            INSERT INTO openai_canary_events(
                run_id, event_type, actor, details_json, created_at
            ) VALUES(?,?,?,?,?)
            """,
            (
                run_id,
                event_type,
                actor,
                json.dumps(details, sort_keys=True, separators=(",", ":")),
                timestamp,
            ),
        )

    def claim(
        self,
        *,
        idempotency_key: str,
        actor: str,
        model: str,
        payload_sha256: str,
    ) -> str:
        if not isinstance(idempotency_key, str) or not _IDEMPOTENCY_KEY.fullmatch(
            idempotency_key
        ):
            raise ValueError("idempotency_key must be 8-100 safe ASCII characters.")
        if not isinstance(actor, str) or not _ACTOR.fullmatch(actor):
            raise ValueError("actor must be a bounded safe owner identifier.")
        if not isinstance(model, str) or not model.strip() or len(model) > 128:
            raise ValueError("model must be the exact configured model.")
        if not isinstance(payload_sha256, str) or not re.fullmatch(
            r"[a-f0-9]{64}", payload_sha256
        ):
            raise ValueError("payload_sha256 must be a lowercase SHA-256 digest.")

        run_id, timestamp = uuid.uuid4().hex, self._timestamp()
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            active = connection.execute(
                """
                SELECT run_id, status FROM openai_canary_runs
                WHERE status IN (
                    'claimed', 'reserved', 'dispatch_claimed',
                    'reconciliation_required', 'settled_result_unknown'
                )
                ORDER BY started_at LIMIT 1
                """
            ).fetchone()
            if active is not None:
                raise CanaryExecutionConflict(
                    "An earlier OpenAI canary is active or unresolved; "
                    "inspect and reconcile it first."
                )
            try:
                connection.execute(
                    """
                    INSERT INTO openai_canary_runs(
                        run_id, idempotency_key, actor, provider, model, task_id,
                        payload_sha256, status, started_at
                    ) VALUES(?,?,?,?,?,?,?,'claimed',?)
                    """,
                    (
                        run_id,
                        idempotency_key,
                        actor,
                        "openai",
                        model,
                        CANARY_TASK_ID,
                        payload_sha256,
                        timestamp,
                    ),
                )
            except sqlite3.IntegrityError:
                raise CanaryExecutionConflict(
                    "This canary idempotency key was already used; do not replay it."
                ) from None
            self._append_event(
                connection,
                run_id,
                "canary_execution_claimed",
                actor,
                {
                    "provider": "openai",
                    "model": model,
                    "task_id": CANARY_TASK_ID,
                    "payload_sha256": payload_sha256,
                },
                timestamp,
            )
            connection.commit()
            return run_id
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()

    def record_reservation(
        self,
        run_id: str,
        reservation: Any,
        *,
        rate_card_id: str | None,
    ) -> None:
        timestamp = self._timestamp()
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT actor, status FROM openai_canary_runs WHERE run_id=?",
                (run_id,),
            ).fetchone()
            if row is None or row["status"] != "claimed":
                raise CanaryExecutionConflict("Canary run cannot accept a spend reservation.")
            connection.execute(
                """
                UPDATE openai_canary_runs
                SET status='reserved', reservation_id=?, rate_card_id=?,
                    reserved_cost_micro_usd=?
                WHERE run_id=? AND status='claimed'
                """,
                (
                    reservation.reservation_id,
                    rate_card_id,
                    reservation.max_cost_micro_usd,
                    run_id,
                ),
            )
            self._append_event(
                connection,
                run_id,
                "canary_spend_reserved",
                row["actor"],
                {
                    "reservation_id": reservation.reservation_id,
                    "provider": reservation.provider,
                    "model": reservation.model,
                    "task_id": reservation.task_id,
                    "rate_card_id": rate_card_id,
                    "reserved_cost_micro_usd": reservation.max_cost_micro_usd,
                },
                timestamp,
            )
            connection.commit()
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()

    def record_grant(self, run_id: str, permit: DataSharePermit) -> None:
        timestamp = self._timestamp()
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT actor, status FROM openai_canary_runs WHERE run_id=?",
                (run_id,),
            ).fetchone()
            if row is None or row["status"] != "reserved":
                raise CanaryExecutionConflict("Canary run cannot accept a data-sharing permit.")
            connection.execute(
                "UPDATE openai_canary_runs SET grant_id=? WHERE run_id=?",
                (permit.grant_id, run_id),
            )
            self._append_event(
                connection,
                run_id,
                "canary_data_share_authorized",
                row["actor"],
                {
                    "grant_id": permit.grant_id,
                    "payload_sha256": permit.payload_sha256,
                    "payload_bytes": permit.payload_bytes,
                    "use_number": permit.use_number,
                },
                timestamp,
            )
            connection.commit()
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()

    def record_dispatch(self, run_id: str, reservation: Any) -> None:
        timestamp = self._timestamp()
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT actor, status FROM openai_canary_runs WHERE run_id=?",
                (run_id,),
            ).fetchone()
            if row is None or row["status"] != "reserved":
                raise CanaryExecutionConflict("Canary run cannot claim another dispatch.")
            connection.execute(
                """
                UPDATE openai_canary_runs
                SET status='dispatch_claimed', dispatch_claimed_at=?
                WHERE run_id=? AND status='reserved'
                """,
                (timestamp, run_id),
            )
            self._append_event(
                connection,
                run_id,
                "canary_dispatch_claimed",
                row["actor"],
                {"reservation_id": reservation.reservation_id, "attempt": 1},
                timestamp,
            )
            connection.commit()
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()

    def record_settlement(
        self,
        run_id: str,
        reservation: Any,
        usage: Any,
        provider_request_id: str | None,
        settled_cost_micro_usd: int | None = None,
    ) -> None:
        timestamp = self._timestamp()
        usage_values = {
            "input_tokens": usage.input_tokens,
            "output_tokens": usage.output_tokens,
            "total_tokens": usage.total_tokens,
        }
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT actor, status FROM openai_canary_runs WHERE run_id=?",
                (run_id,),
            ).fetchone()
            if row is None or row["status"] != "dispatch_claimed":
                raise CanaryExecutionConflict("Canary run cannot accept settlement evidence.")
            if settled_cost_micro_usd is not None and (
                isinstance(settled_cost_micro_usd, bool)
                or not isinstance(settled_cost_micro_usd, int)
                or settled_cost_micro_usd < 0
            ):
                raise ValueError("settled_cost_micro_usd must be a non-negative integer.")
            connection.execute(
                """
                UPDATE openai_canary_runs
                SET status='settled', settled_at=?, provider_request_id=?,
                    input_tokens=?, output_tokens=?, total_tokens=?,
                    settled_cost_micro_usd=?
                WHERE run_id=? AND status='dispatch_claimed'
                """,
                (
                    timestamp,
                    provider_request_id,
                    usage_values["input_tokens"],
                    usage_values["output_tokens"],
                    usage_values["total_tokens"],
                    settled_cost_micro_usd,
                    run_id,
                ),
            )
            self._append_event(
                connection,
                run_id,
                "canary_spend_settled",
                row["actor"],
                {
                    "reservation_id": reservation.reservation_id,
                    "provider_request_id": provider_request_id,
                    "settled_cost_micro_usd": settled_cost_micro_usd,
                    **usage_values,
                },
                timestamp,
            )
            connection.commit()
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()

    def record_cancel(self, run_id: str, reason_code: str) -> None:
        if not _ERROR_CODE.fullmatch(reason_code):
            reason_code = "pre_send_cancelled"
        timestamp = self._timestamp()
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT actor, status FROM openai_canary_runs WHERE run_id=?",
                (run_id,),
            ).fetchone()
            if row is None or row["status"] != "reserved":
                raise CanaryExecutionConflict("Canary run cannot record a pre-send cancellation.")
            connection.execute(
                """
                UPDATE openai_canary_runs
                SET status='cancelled_before_send', error_code=?, finished_at=?
                WHERE run_id=? AND status='reserved'
                """,
                (reason_code, timestamp, run_id),
            )
            self._append_event(
                connection,
                run_id,
                "canary_reservation_cancelled_before_send",
                row["actor"],
                {"reason_code": reason_code},
                timestamp,
            )
            connection.commit()
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()

    def record_completed(
        self,
        run_id: str,
        *,
        acknowledgement_matches: bool,
        elapsed_ms: int,
    ) -> None:
        timestamp = self._timestamp()
        status = "completed" if acknowledgement_matches else "unexpected_response"
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT actor, status FROM openai_canary_runs WHERE run_id=?",
                (run_id,),
            ).fetchone()
            if row is None or row["status"] != "settled":
                raise CanaryExecutionConflict("Canary run is not ready for completion.")
            connection.execute(
                """
                UPDATE openai_canary_runs
                SET status=?, acknowledgement_matches=?, finished_at=?, elapsed_ms=?
                WHERE run_id=? AND status='settled'
                """,
                (status, int(acknowledgement_matches), timestamp, elapsed_ms, run_id),
            )
            self._append_event(
                connection,
                run_id,
                "canary_execution_completed",
                row["actor"],
                {
                    "status": status,
                    "acknowledgement_matches": acknowledgement_matches,
                    "elapsed_ms": elapsed_ms,
                },
                timestamp,
            )
            connection.commit()
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()

    def record_failure(self, run_id: str, error_code: str, elapsed_ms: int) -> None:
        if not _ERROR_CODE.fullmatch(error_code):
            error_code = "canary_execution_failed"
        timestamp = self._timestamp()
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                """
                SELECT actor, status, dispatch_claimed_at, settled_at
                FROM openai_canary_runs WHERE run_id=?
                """,
                (run_id,),
            ).fetchone()
            if row is None:
                raise CanaryExecutionConflict("Canary run was not found.")
            if row["settled_at"] is not None:
                status = "settled_result_unknown"
            elif row["dispatch_claimed_at"] is not None or row["status"] == "reserved":
                status = "reconciliation_required"
            else:
                status = "blocked"
            connection.execute(
                """
                UPDATE openai_canary_runs
                SET status=?, error_code=?, finished_at=?, elapsed_ms=?
                WHERE run_id=?
                """,
                (status, error_code, timestamp, elapsed_ms, run_id),
            )
            self._append_event(
                connection,
                run_id,
                "canary_execution_failed",
                row["actor"],
                {
                    "status": status,
                    "error_code": error_code,
                    "elapsed_ms": elapsed_ms,
                },
                timestamp,
            )
            connection.commit()
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT * FROM openai_canary_runs WHERE run_id=?",
                (run_id,),
            ).fetchone()
        return dict(row) if row is not None else None

    def get_run_by_idempotency_key(
        self, idempotency_key: str
    ) -> dict[str, Any] | None:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT * FROM openai_canary_runs WHERE idempotency_key=?",
                (idempotency_key,),
            ).fetchone()
        return dict(row) if row is not None else None

    def list_runs(self, limit: int = 50) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
            raise ValueError("limit must be between 1 and 200.")
        with closing(self._connect()) as connection:
            rows = connection.execute(
                """
                SELECT * FROM openai_canary_runs
                ORDER BY started_at DESC, run_id DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def list_events(self, run_id: str, limit: int = 100) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500.")
        with closing(self._connect()) as connection:
            rows = connection.execute(
                """
                SELECT event_id, run_id, event_type, actor, details_json, created_at
                FROM openai_canary_events WHERE run_id=? ORDER BY event_id LIMIT ?
                """,
                (run_id, limit),
            ).fetchall()
        events = []
        for row in rows:
            event = dict(row)
            event["details"] = json.loads(event.pop("details_json"))
            events.append(event)
        return events


class _RecordingSpendGate:
    def __init__(
        self,
        delegate: Any,
        ledger: OpenAICanaryExecutionLedger,
        run_id: str,
        spend_audit_reader: Any,
        expected_rate_card_id: str,
        expected_reserved_cost_micro_usd: int,
    ):
        self._delegate = delegate
        self._ledger = ledger
        self._run_id = run_id
        self._spend_audit_reader = spend_audit_reader
        self._expected_rate_card_id = expected_rate_card_id
        self._expected_reserved_cost_micro_usd = expected_reserved_cost_micro_usd

    def reserve(self, *args: Any, **kwargs: Any) -> Any:
        reservation = self._delegate.reserve(*args, **kwargs)
        reservation_record = None
        try:
            reservation_record = self._spend_audit_reader.get_reservation(
                reservation.reservation_id
            )
        except Exception:
            reservation_record = None
        observed_rate_card_id = (
            reservation_record.get("rate_card_id") if reservation_record else None
        )
        observed_reserved_cost = (
            reservation_record.get("reserved_cost_micro_usd")
            if reservation_record else None
        )
        self._ledger.record_reservation(
            self._run_id, reservation, rate_card_id=observed_rate_card_id
        )
        if (
            observed_rate_card_id != self._expected_rate_card_id
            or observed_reserved_cost != self._expected_reserved_cost_micro_usd
            or reservation.max_cost_micro_usd
            != self._expected_reserved_cost_micro_usd
        ):
            try:
                self.cancel_unsent(
                    reservation, "canary_reservation_confirmation_mismatch"
                )
            except Exception:
                raise ProviderError(
                    "openai", "canary_reservation_reconciliation_required"
                ) from None
            raise ProviderError(
                "openai", "canary_reservation_confirmation_mismatch"
            )
        return reservation

    def mark_dispatched(self, reservation: Any) -> bool:
        claimed = self._delegate.mark_dispatched(reservation)
        if claimed is True:
            self._ledger.record_dispatch(self._run_id, reservation)
        return claimed

    def settle(
        self,
        reservation: Any,
        usage: Any,
        *,
        provider_request_id: str | None = None,
    ) -> None:
        self._delegate.settle(
            reservation, usage, provider_request_id=provider_request_id
        )
        cost = None
        if self._spend_audit_reader is not None:
            try:
                reservation_record = self._spend_audit_reader.get_reservation(
                    reservation.reservation_id
                )
            except Exception:
                # The spend ledger has already committed settlement. A failed read-back
                # must not turn a known-settled provider call into a retryable error.
                reservation_record = None
            if reservation_record is not None:
                cost = reservation_record.get("actual_cost_micro_usd")
        self._ledger.record_settlement(
            self._run_id,
            reservation,
            usage,
            provider_request_id,
            settled_cost_micro_usd=cost,
        )

    def cancel_unsent(self, reservation: Any, reason_code: str) -> bool:
        cancelled = self._delegate.cancel_unsent(reservation, reason_code)
        self._ledger.record_cancel(self._run_id, reason_code)
        return cancelled


class _RecordingDataSharingGate:
    def __init__(self, delegate: Any, ledger: OpenAICanaryExecutionLedger, run_id: str):
        self._delegate = delegate
        self._ledger = ledger
        self._run_id = run_id

    def authorize(self, *args: Any, **kwargs: Any) -> DataSharePermit:
        permit = self._delegate.authorize(*args, **kwargs)
        self._ledger.record_grant(self._run_id, permit)
        return permit


async def execute_openai_canary(
    settings: Any,
    preflight: dict[str, Any],
    *,
    spend_gate: Any,
    data_sharing_gate: Any,
    ledger: OpenAICanaryExecutionLedger,
    idempotency_key: str,
    actor: str,
    provider_factory: Callable[..., Any] | None = None,
    client_factory: Callable[..., Any] | None = None,
    spend_audit_reader: Any | None = None,
) -> dict[str, Any]:
    """Execute one fixed owner-triggered OpenAI call through shared spend/data guards.

    This is the only intentional exception to the general gateway's DEMO_MODE no-call
    behavior. The exception is constrained to this exact owner-only purpose, fixed prompt,
    exact configured OpenAI route/model, enabled canary flag, current no-network preflight,
    one-use idempotency claim, exact data-sharing grant, and spend guard.
    """
    if not bool(getattr(settings, "provider_connectivity_canary_enabled", False)):
        raise CanaryExecutionBlocked("openai_canary_feature_flag_disabled")
    if not bool(getattr(settings, "demo_mode", False)):
        raise CanaryExecutionBlocked("business_demo_mode_must_remain_enabled")

    provider_config = settings.providers.get("openai")
    if not isinstance(provider_config, ProviderConfig) or not provider_config.configured:
        raise CanaryExecutionBlocked("openai_provider_not_configured")
    if provider_config.base_url != OPENAI_OFFICIAL_BASE_URL:
        raise CanaryExecutionBlocked("openai_official_endpoint_mismatch")

    payload_hash, payload_bytes = payload_fingerprint(
        CANARY_SYSTEM_PROMPT, CANARY_USER_PROMPT
    )
    rate_card_preview = preflight.get("rate_card") or {}
    expected_rate_card_id = rate_card_preview.get("rate_card_id")
    expected_reserved_cost = rate_card_preview.get(
        "estimated_max_reservation_micro_usd"
    )
    if (
        not isinstance(expected_rate_card_id, str)
        or not expected_rate_card_id.strip()
        or isinstance(expected_reserved_cost, bool)
        or not isinstance(expected_reserved_cost, int)
        or expected_reserved_cost <= 0
        or spend_audit_reader is None
        or not callable(getattr(spend_audit_reader, "get_reservation", None))
    ):
        raise CanaryExecutionBlocked("canary_owner_cost_confirmation_unavailable")

    if (
        preflight.get("provider") != "openai"
        or preflight.get("model") != provider_config.model
        or preflight.get("official_endpoint_matches") is not True
        or preflight.get("credential_configured") is not True
        or preflight.get("payload_sha256") != payload_hash
        or preflight.get("payload_bytes") != payload_bytes
        or preflight.get("ready_for_owner_review") is not True
    ):
        raise CanaryExecutionBlocked("openai_canary_preflight_mismatch")

    blockers = set(preflight.get("blockers") or [])
    if blockers:
        safe_blockers = ",".join(sorted(str(item) for item in blockers))
        raise CanaryExecutionBlocked("openai_canary_preflight_blocked:" + safe_blockers)

    if not isinstance(actor, str) or not _ACTOR.fullmatch(actor):
        raise CanaryExecutionBlocked("owner_actor_not_configured")
    if not isinstance(idempotency_key, str) or not _IDEMPOTENCY_KEY.fullmatch(
        idempotency_key
    ):
        raise ValueError("idempotency_key must be 8-100 safe ASCII characters.")

    run_id = ledger.claim(
        idempotency_key=idempotency_key,
        actor=actor,
        model=provider_config.model,
        payload_sha256=payload_hash,
    )
    spend_idempotency_key = "openai-canary:" + idempotency_key
    started = time.monotonic()
    guarded: SpendGuardedProvider | None = None

    try:
        factory = provider_factory or OpenAICompatibleChatProvider
        adapter = factory(
            provider_config,
            timeout_seconds=CANARY_TIMEOUT_SECONDS,
            client_factory=client_factory,
        )
        guarded = SpendGuardedProvider(
            adapter,
            _RecordingSpendGate(
                spend_gate,
                ledger,
                run_id,
                spend_audit_reader=spend_audit_reader,
                expected_rate_card_id=expected_rate_card_id,
                expected_reserved_cost_micro_usd=expected_reserved_cost,
            ),
            _RecordingDataSharingGate(data_sharing_gate, ledger, run_id),
            default_project_id=settings.provider_spend_project_id,
        )
        request = GenerationRequest(
            system_prompt=CANARY_SYSTEM_PROMPT,
            user_prompt=CANARY_USER_PROMPT,
            max_output_tokens=CANARY_MAX_OUTPUT_TOKENS,
            model=provider_config.model,
            project_id=settings.provider_spend_project_id,
            reasoning_effort=(
                CANARY_REASONING_EFFORT
                if provider_config.model == CANARY_REASONING_EFFORT_MODEL
                else None
            ),
        )
        response = await guarded.generate(
            request,
            task_id=CANARY_TASK_ID,
            idempotency_key=spend_idempotency_key,
            role="canary",
        )
        elapsed_ms = max(0, int((time.monotonic() - started) * 1000))
        acknowledgement_matches = (
            response.text.strip() == CANARY_ACKNOWLEDGEMENT
        )
        ledger.record_completed(
            run_id,
            acknowledgement_matches=acknowledgement_matches,
            elapsed_ms=elapsed_ms,
        )
        run = ledger.get_run(run_id) or {}
        return {
            "run_id": run_id,
            "idempotency_key": idempotency_key,
            "status": run.get("status"),
            "provider": "openai",
            "model": provider_config.model,
            "payload_sha256": payload_hash,
            "rate_card_id": run.get("rate_card_id"),
            "reserved_cost_micro_usd": run.get("reserved_cost_micro_usd"),
            "acknowledgement_matches": acknowledgement_matches,
            "provider_request_id": response.request_id,
            "settled_cost_micro_usd": run.get("settled_cost_micro_usd"),
            "usage": {
                "input_tokens": response.usage.input_tokens,
                "output_tokens": response.usage.output_tokens,
                "total_tokens": response.usage.total_tokens,
            },
            "elapsed_ms": elapsed_ms,
        }
    except asyncio.CancelledError:
        elapsed_ms = max(0, int((time.monotonic() - started) * 1000))
        try:
            ledger.record_failure(run_id, "request_cancelled", elapsed_ms)
        except Exception:
            pass
        raise
    except ProviderError as exc:
        elapsed_ms = max(0, int((time.monotonic() - started) * 1000))
        try:
            ledger.record_failure(run_id, exc.code, elapsed_ms)
        except Exception:
            pass
        raise
    except CanaryExecutionConflict:
        raise
    except Exception as exc:
        elapsed_ms = max(0, int((time.monotonic() - started) * 1000))
        try:
            ledger.record_failure(run_id, "canary_execution_failed", elapsed_ms)
        except Exception:
            pass
        raise ProviderError(
            "openai", "canary_execution_failed", error_type=type(exc).__name__
        ) from None
    finally:
        if guarded is not None:
            try:
                await guarded.close()
            except ProviderError:
                # A close failure must not make a settled, already-billed response retryable.
                pass

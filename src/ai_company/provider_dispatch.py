from __future__ import annotations

import json
import re
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timezone
from typing import Any

from .agent_catalog import AGENT_IDS
from .approvals import ApprovalExecutor, ReservationConflict, request_fingerprint
from .config import ensure_database_directory


PROVIDER_IDS = frozenset({
    "openai",
    "deepseek",
    "groq",
    "anthropic",
    "google_gemini",
    "meta",
    "ollama_local",
})
# Initial policy permits only deliberately public business information. Unknown,
# confidential, personal, financial and secret-bearing material is not eligible.
SAFE_DATA_CLASSES = frozenset({"public_business_information"})
_PROVIDER = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_MODEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$")
_ACTOR = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_MAX_INPUT_TOKENS = 1_000_000
_MAX_OUTPUT_TOKENS = 16_384
_RUN_ID = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)
_IDEMPOTENCY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


class ProviderDispatchPolicyError(ValueError):
    """A provider policy or a proposed dispatch does not satisfy its owner controls."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _identifier(value: Any, field: str, pattern: re.Pattern[str]) -> str:
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise ProviderDispatchPolicyError(f"{field} is not a valid identifier.")
    return value


def _integer(value: Any, field: str, *, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise ProviderDispatchPolicyError(
            f"{field} must be an integer between {minimum} and {maximum}."
        )
    return value


def _string_list(
    value: Any,
    field: str,
    *,
    allowed: frozenset[str],
    maximum: int,
) -> list[str]:
    if not isinstance(value, list) or len(value) > maximum:
        raise ProviderDispatchPolicyError(f"{field} must be a bounded list.")
    if any(not isinstance(item, str) for item in value):
        raise ProviderDispatchPolicyError(f"{field} contains a non-text value.")
    if len(set(value)) != len(value):
        raise ProviderDispatchPolicyError(f"{field} cannot contain duplicates.")
    if any(item not in allowed for item in value):
        raise ProviderDispatchPolicyError(f"{field} contains an unsupported value.")
    return sorted(value)


def _policy_from_row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {
        "provider_name": row["provider_name"],
        "enabled": bool(row["enabled"]),
        "allowed_models": json.loads(row["allowed_models_json"]),
        "allowed_agent_ids": json.loads(row["allowed_agent_ids_json"]),
        "allowed_data_classes": json.loads(row["allowed_data_classes_json"]),
        "max_input_tokens_per_call": row["max_input_tokens_per_call"],
        "max_output_tokens_per_call": row["max_output_tokens_per_call"],
        "billing_limits_confirmed": bool(row["billing_limits_confirmed"]),
        "data_sharing_review_confirmed": bool(row["data_sharing_review_confirmed"]),
        "version": row["version"],
        "updated_by": row["updated_by"],
        "updated_at": row["updated_at"],
    }


class ProviderDispatchPolicyLedger:
    """Durable owner-managed provider allowlist. It never performs provider dispatch.

    This is a pre-dispatch policy layer. A policy marked enabled only means the owner
    configured its allowlists and attested to reviewing data-sharing and billing limits.
    It does not prove account connectivity or grant an execution capability. Every future
    paid provider call must additionally use the exact-scope ApprovalExecutor and VND
    budget reservations from approvals.py.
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
        return conn

    def _initialize(self) -> None:
        with closing(self._connect()) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS provider_dispatch_policies (
                    provider_name TEXT PRIMARY KEY,
                    enabled INTEGER NOT NULL CHECK (enabled IN (0, 1)),
                    allowed_models_json TEXT NOT NULL,
                    allowed_agent_ids_json TEXT NOT NULL,
                    allowed_data_classes_json TEXT NOT NULL,
                    max_input_tokens_per_call INTEGER NOT NULL CHECK (max_input_tokens_per_call >= 0),
                    max_output_tokens_per_call INTEGER NOT NULL CHECK (max_output_tokens_per_call >= 0),
                    billing_limits_confirmed INTEGER NOT NULL CHECK (billing_limits_confirmed IN (0, 1)),
                    data_sharing_review_confirmed INTEGER NOT NULL CHECK (data_sharing_review_confirmed IN (0, 1)),
                    version INTEGER NOT NULL CHECK (version >= 1),
                    updated_by TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS provider_dispatch_policy_events (
                    event_id TEXT PRIMARY KEY,
                    provider_name TEXT NOT NULL,
                    sequence INTEGER NOT NULL CHECK (sequence >= 1),
                    event_type TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(provider_name, sequence)
                );

                CREATE INDEX IF NOT EXISTS provider_dispatch_events_recent_idx
                    ON provider_dispatch_policy_events(provider_name, sequence);

                CREATE TABLE IF NOT EXISTS provider_dispatch_reservations (
                    reservation_id TEXT PRIMARY KEY,
                    idempotency_key TEXT NOT NULL UNIQUE,
                    approval_budget_key TEXT NOT NULL UNIQUE,
                    approval_id TEXT NOT NULL,
                    budget_reservation_id TEXT,
                    provider_name TEXT NOT NULL,
                    model_name TEXT NOT NULL,
                    agent_id TEXT NOT NULL,
                    run_id TEXT NOT NULL,
                    data_classification TEXT NOT NULL,
                    requested_input_tokens INTEGER NOT NULL CHECK (requested_input_tokens >= 0),
                    requested_output_tokens INTEGER NOT NULL CHECK (requested_output_tokens >= 1),
                    estimated_cost_vnd_minor INTEGER NOT NULL CHECK (estimated_cost_vnd_minor > 0),
                    actual_input_tokens INTEGER,
                    actual_output_tokens INTEGER,
                    actual_cost_vnd_minor INTEGER,
                    status TEXT NOT NULL CHECK (
                        status IN ('pending_approval', 'reserved', 'settled', 'released', 'uncertain', 'rejected')
                    ),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS provider_dispatch_reservations_provider_status_idx
                    ON provider_dispatch_reservations(provider_name, status, created_at DESC);

                CREATE TRIGGER IF NOT EXISTS provider_dispatch_reservation_identity_immutable
                BEFORE UPDATE OF
                    reservation_id, idempotency_key, approval_budget_key, approval_id,
                    provider_name, model_name, agent_id, run_id, data_classification,
                    requested_input_tokens, requested_output_tokens,
                    estimated_cost_vnd_minor, created_at
                ON provider_dispatch_reservations
                BEGIN
                    SELECT RAISE(ABORT, 'provider dispatch reservation identity is immutable');
                END;

                CREATE TRIGGER IF NOT EXISTS provider_dispatch_reservations_no_delete
                BEFORE DELETE ON provider_dispatch_reservations
                BEGIN
                    SELECT RAISE(ABORT, 'provider dispatch reservations cannot be deleted');
                END;

                CREATE TRIGGER IF NOT EXISTS provider_dispatch_policy_events_no_update
                BEFORE UPDATE ON provider_dispatch_policy_events
                BEGIN
                    SELECT RAISE(ABORT, 'provider dispatch policy events are append-only');
                END;

                CREATE TRIGGER IF NOT EXISTS provider_dispatch_policy_events_no_delete
                BEFORE DELETE ON provider_dispatch_policy_events
                BEGIN
                    SELECT RAISE(ABORT, 'provider dispatch policy events are append-only');
                END;
                """
            )
            now = _now()
            for provider_name in sorted(PROVIDER_IDS):
                conn.execute(
                    """
                    INSERT OR IGNORE INTO provider_dispatch_policies (
                        provider_name, enabled, allowed_models_json, allowed_agent_ids_json,
                        allowed_data_classes_json, max_input_tokens_per_call,
                        max_output_tokens_per_call, billing_limits_confirmed,
                        data_sharing_review_confirmed, version, updated_by, updated_at
                    ) VALUES (?, 0, '[]', '[]', '[]', 0, 0, 0, 0, 1, 'system-bootstrap', ?)
                    """,
                    (provider_name, now),
                )

    @staticmethod
    def _append_event(
        conn: sqlite3.Connection,
        *,
        provider_name: str,
        event_type: str,
        actor: str,
        details: dict[str, Any],
        created_at: str,
    ) -> None:
        sequence = conn.execute(
            """
            SELECT COALESCE(MAX(sequence), 0) + 1 AS next_sequence
            FROM provider_dispatch_policy_events WHERE provider_name=?
            """,
            (provider_name,),
        ).fetchone()["next_sequence"]
        conn.execute(
            """
            INSERT INTO provider_dispatch_policy_events(
                event_id, provider_name, sequence, event_type, actor, details_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid.uuid4()),
                provider_name,
                sequence,
                event_type,
                actor,
                json.dumps(details, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
                created_at,
            ),
        )

    @staticmethod
    def _reservation_from_row(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        return dict(row)

    def configure_policy(
        self,
        provider_name: str,
        *,
        enabled: bool,
        allowed_models: list[str],
        allowed_agent_ids: list[str],
        allowed_data_classes: list[str],
        max_input_tokens_per_call: int,
        max_output_tokens_per_call: int,
        billing_limits_confirmed: bool,
        data_sharing_review_confirmed: bool,
        actor: str,
        reason: str,
    ) -> dict[str, Any]:
        provider = _identifier(provider_name, "provider_name", _PROVIDER)
        if provider not in PROVIDER_IDS:
            raise ProviderDispatchPolicyError("provider_name is not in the supported provider catalog.")
        if not isinstance(enabled, bool):
            raise ProviderDispatchPolicyError("enabled must be a boolean.")
        if not isinstance(billing_limits_confirmed, bool):
            raise ProviderDispatchPolicyError("billing_limits_confirmed must be a boolean.")
        if not isinstance(data_sharing_review_confirmed, bool):
            raise ProviderDispatchPolicyError("data_sharing_review_confirmed must be a boolean.")
        if not isinstance(actor, str) or not _ACTOR.fullmatch(actor):
            raise ProviderDispatchPolicyError("actor must be a validated audit identifier.")
        if (
            not isinstance(reason, str)
            or not 5 <= len(reason.strip()) <= 500
            or any(ord(char) < 32 or ord(char) == 127 for char in reason)
        ):
            raise ProviderDispatchPolicyError("reason must contain 5-500 printable characters.")

        models = _string_list(
            allowed_models, "allowed_models", allowed=frozenset(allowed_models), maximum=30
        )
        if any(not _MODEL.fullmatch(model) for model in models):
            raise ProviderDispatchPolicyError("allowed_models contains an invalid model identifier.")
        if len(models) != len(allowed_models):
            raise ProviderDispatchPolicyError("allowed_models must be a list without duplicates.")
        agents = _string_list(
            allowed_agent_ids, "allowed_agent_ids", allowed=AGENT_IDS, maximum=len(AGENT_IDS)
        )
        data_classes = _string_list(
            allowed_data_classes,
            "allowed_data_classes",
            allowed=SAFE_DATA_CLASSES,
            maximum=len(SAFE_DATA_CLASSES),
        )
        max_input = _integer(
            max_input_tokens_per_call,
            "max_input_tokens_per_call",
            minimum=0,
            maximum=_MAX_INPUT_TOKENS,
        )
        max_output = _integer(
            max_output_tokens_per_call,
            "max_output_tokens_per_call",
            minimum=0,
            maximum=_MAX_OUTPUT_TOKENS,
        )
        if enabled:
            if not models or not agents or not data_classes or max_input < 1 or max_output < 1:
                raise ProviderDispatchPolicyError(
                    "An enabled policy requires model, agent and data-class allowlists and positive token caps."
                )
            if not billing_limits_confirmed or not data_sharing_review_confirmed:
                raise ProviderDispatchPolicyError(
                    "An enabled policy requires owner attestations for billing limits and data-sharing review."
                )

        now = _now()
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            current = conn.execute(
                "SELECT * FROM provider_dispatch_policies WHERE provider_name=?",
                (provider,),
            ).fetchone()
            if current is None:
                raise ProviderDispatchPolicyError("Provider policy was not initialized.")
            version = int(current["version"]) + 1
            conn.execute(
                """
                UPDATE provider_dispatch_policies
                SET enabled=?, allowed_models_json=?, allowed_agent_ids_json=?,
                    allowed_data_classes_json=?, max_input_tokens_per_call=?,
                    max_output_tokens_per_call=?, billing_limits_confirmed=?,
                    data_sharing_review_confirmed=?, version=?, updated_by=?, updated_at=?
                WHERE provider_name=?
                """,
                (
                    int(enabled),
                    json.dumps(models, separators=(",", ":")),
                    json.dumps(agents, separators=(",", ":")),
                    json.dumps(data_classes, separators=(",", ":")),
                    max_input,
                    max_output,
                    int(billing_limits_confirmed),
                    int(data_sharing_review_confirmed),
                    version,
                    actor,
                    now,
                    provider,
                ),
            )
            row = conn.execute(
                "SELECT * FROM provider_dispatch_policies WHERE provider_name=?",
                (provider,),
            ).fetchone()
            sequence = conn.execute(
                """
                SELECT COALESCE(MAX(sequence), 0) + 1 AS next_sequence
                FROM provider_dispatch_policy_events WHERE provider_name=?
                """,
                (provider,),
            ).fetchone()["next_sequence"]
            details = {
                "enabled": enabled,
                "allowed_models": models,
                "allowed_agent_ids": agents,
                "allowed_data_classes": data_classes,
                "max_input_tokens_per_call": max_input,
                "max_output_tokens_per_call": max_output,
                "billing_limits_confirmed": billing_limits_confirmed,
                "data_sharing_review_confirmed": data_sharing_review_confirmed,
                "reason": reason.strip(),
                "effective_provider_dispatch_enabled": False,
            }
            conn.execute(
                """
                INSERT INTO provider_dispatch_policy_events(
                    event_id, provider_name, sequence, event_type, actor, details_json, created_at
                ) VALUES (?, ?, ?, 'policy_configured', ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    provider,
                    sequence,
                    actor,
                    json.dumps(details, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
                    now,
                ),
            )
            conn.commit()
        policy = _policy_from_row(row)
        assert policy is not None
        return policy

    def get_policy(self, provider_name: str) -> dict[str, Any] | None:
        provider = _identifier(provider_name, "provider_name", _PROVIDER)
        if provider not in PROVIDER_IDS:
            raise ProviderDispatchPolicyError("provider_name is not in the supported provider catalog.")
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM provider_dispatch_policies WHERE provider_name=?",
                (provider,),
            ).fetchone()
        return _policy_from_row(row)

    def list_policies(self, *, enabled: bool | None = None) -> list[dict[str, Any]]:
        if enabled is not None and not isinstance(enabled, bool):
            raise ProviderDispatchPolicyError("enabled filter must be a boolean.")
        query = "SELECT * FROM provider_dispatch_policies"
        parameters: tuple[Any, ...] = ()
        if enabled is not None:
            query += " WHERE enabled=?"
            parameters = (int(enabled),)
        query += " ORDER BY provider_name"
        with closing(self._connect()) as conn:
            rows = conn.execute(query, parameters).fetchall()
        return [policy for row in rows if (policy := _policy_from_row(row)) is not None]

    def evaluate(
        self,
        *,
        provider_name: str,
        model_name: str,
        agent_id: str,
        data_classification: str,
        requested_input_tokens: int,
        requested_output_tokens: int,
    ) -> dict[str, Any]:
        provider = _identifier(provider_name, "provider_name", _PROVIDER)
        model = _identifier(model_name, "model_name", _MODEL)
        if provider not in PROVIDER_IDS:
            raise ProviderDispatchPolicyError("provider_name is not in the supported provider catalog.")
        if agent_id not in AGENT_IDS:
            raise ProviderDispatchPolicyError("agent_id is not a registered agent identity.")
        if data_classification not in SAFE_DATA_CLASSES:
            raise ProviderDispatchPolicyError(
                "Only public_business_information is eligible for provider sharing in this stage."
            )
        input_tokens = _integer(
            requested_input_tokens,
            "requested_input_tokens",
            minimum=0,
            maximum=_MAX_INPUT_TOKENS,
        )
        output_tokens = _integer(
            requested_output_tokens,
            "requested_output_tokens",
            minimum=1,
            maximum=_MAX_OUTPUT_TOKENS,
        )
        policy = self.get_policy(provider)
        if policy is None or not policy["enabled"]:
            raise ProviderDispatchPolicyError("Provider dispatch policy is disabled.")
        if model not in policy["allowed_models"]:
            raise ProviderDispatchPolicyError("Model is not allowlisted by the owner policy.")
        if agent_id not in policy["allowed_agent_ids"]:
            raise ProviderDispatchPolicyError("Agent is not allowlisted by the owner policy.")
        if data_classification not in policy["allowed_data_classes"]:
            raise ProviderDispatchPolicyError("Data classification is not allowlisted by the owner policy.")
        if input_tokens > policy["max_input_tokens_per_call"]:
            raise ProviderDispatchPolicyError("Requested input tokens exceed the owner policy limit.")
        if output_tokens > policy["max_output_tokens_per_call"]:
            raise ProviderDispatchPolicyError("Requested output tokens exceed the owner policy limit.")
        return {
            "provider_name": provider,
            "model_name": model,
            "agent_id": agent_id,
            "policy_version": policy["version"],
            "decision": "policy_eligible_pending_one_shot_approval_and_budget_reservation",
            "billing_limits_confirmed": policy["billing_limits_confirmed"],
            "data_sharing_review_confirmed": policy["data_sharing_review_confirmed"],
            "one_shot_owner_approval_required": True,
            "vnd_budget_reservation_required": True,
            "provider_dispatch_enabled": False,
            "execution_enabled": False,
            "note": (
                "Policy eligibility is not permission to call a provider. The next dispatch "
                "layer must obtain an exact one-shot owner approval and reserve the VND budget."
            ),
        }

    def list_events(
        self,
        provider_name: str,
        *,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        provider = _identifier(provider_name, "provider_name", _PROVIDER)
        if provider not in PROVIDER_IDS:
            raise ProviderDispatchPolicyError("provider_name is not in the supported provider catalog.")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ProviderDispatchPolicyError("limit must be between 1 and 500.")
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT event_id, provider_name, sequence, event_type, actor, details_json, created_at
                FROM provider_dispatch_policy_events
                WHERE provider_name=?
                ORDER BY sequence DESC
                LIMIT ?
                """,
                (provider, limit),
            ).fetchall()
        return [
            {
                "event_id": row["event_id"],
                "provider_name": row["provider_name"],
                "sequence": row["sequence"],
                "event_type": row["event_type"],
                "actor": row["actor"],
                "details": json.loads(row["details_json"]),
                "created_at": row["created_at"],
            }
            for row in rows
        ]

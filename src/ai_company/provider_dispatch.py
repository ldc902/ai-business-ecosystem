from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timezone
from typing import Any

from .agent_catalog import AGENT_IDS
from .approvals import ApprovalExecutor, request_fingerprint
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
_GIT_SHA = re.compile(r"^[0-9a-f]{40}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_SOURCE_BRANCH = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,127}$")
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
                    correlation_id TEXT NOT NULL,
                    agent_registry_version INTEGER NOT NULL CHECK (agent_registry_version >= 1),
                    agent_role TEXT NOT NULL,
                    adapter_version TEXT NOT NULL,
                    source_branch TEXT NOT NULL,
                    source_sha TEXT NOT NULL CHECK (length(source_sha) = 40),
                    task_contract_sha256 TEXT NOT NULL CHECK (length(task_contract_sha256) = 64),
                    model_input_sha256 TEXT NOT NULL CHECK (length(model_input_sha256) = 64),
                    data_classification TEXT NOT NULL,
                    requested_input_tokens INTEGER NOT NULL CHECK (requested_input_tokens >= 0),
                    requested_output_tokens INTEGER NOT NULL CHECK (requested_output_tokens >= 1),
                    estimated_cost_vnd_minor INTEGER NOT NULL CHECK (estimated_cost_vnd_minor > 0),
                    policy_version INTEGER NOT NULL CHECK (policy_version >= 1),
                    request_sha256 TEXT NOT NULL CHECK (length(request_sha256) = 64),
                    actual_input_tokens INTEGER,
                    actual_output_tokens INTEGER,
                    actual_cost_vnd_minor INTEGER,
                    status TEXT NOT NULL CHECK (
                        status IN ('pending_approval', 'reserved', 'settled', 'released', 'uncertain', 'rejected')
                    ),
                    credential_issued INTEGER NOT NULL DEFAULT 0 CHECK (credential_issued IN (0, 1)),
                    credential_issued_at TEXT,
                    provider_attempt_started INTEGER NOT NULL DEFAULT 0 CHECK (provider_attempt_started IN (0, 1)),
                    provider_attempt_started_at TEXT,
                    provider_response_id TEXT,
                    provider_usage_input_tokens INTEGER,
                    provider_usage_output_tokens INTEGER,
                    provider_usage_cached_input_tokens INTEGER,
                    provider_usage_cache_write_30m_tokens INTEGER,
                    provider_usage_cache_write_12h_tokens INTEGER,
                    pricing_schedule_id TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS provider_dispatch_reservations_provider_status_idx
                    ON provider_dispatch_reservations(provider_name, status, created_at DESC);

                CREATE TRIGGER IF NOT EXISTS provider_dispatch_reservation_identity_immutable
                BEFORE UPDATE OF
                    reservation_id, idempotency_key, approval_budget_key, approval_id,
                    provider_name, model_name, agent_id, run_id, correlation_id,
                    agent_registry_version, agent_role, adapter_version, source_branch,
                    source_sha, task_contract_sha256, model_input_sha256, data_classification,
                    requested_input_tokens, requested_output_tokens,
                    estimated_cost_vnd_minor, policy_version, request_sha256, created_at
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
            # SQLite databases created by an earlier draft of this feature may already
            # have the reservation table. Add fail-closed defaults for those legacy rows.
            columns = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(provider_dispatch_reservations)")
            }
            if "policy_version" not in columns:
                conn.execute(
                    "ALTER TABLE provider_dispatch_reservations "
                    "ADD COLUMN policy_version INTEGER NOT NULL DEFAULT 0 "
                    "CHECK (policy_version >= 0)"
                )
            if "request_sha256" not in columns:
                conn.execute(
                    "ALTER TABLE provider_dispatch_reservations "
                    "ADD COLUMN request_sha256 TEXT NOT NULL DEFAULT ''"
                )
            source_migrations = {
                "correlation_id": "TEXT NOT NULL DEFAULT ''",
                "agent_registry_version": "INTEGER NOT NULL DEFAULT 0",
                "agent_role": "TEXT NOT NULL DEFAULT ''",
                "adapter_version": "TEXT NOT NULL DEFAULT ''",
                "source_branch": "TEXT NOT NULL DEFAULT ''",
                "source_sha": "TEXT NOT NULL DEFAULT ''",
                "task_contract_sha256": "TEXT NOT NULL DEFAULT ''",
                "model_input_sha256": "TEXT NOT NULL DEFAULT ''",
                "credential_issued": "INTEGER NOT NULL DEFAULT 0",
                "credential_issued_at": "TEXT",
                "provider_attempt_started": "INTEGER NOT NULL DEFAULT 0",
                "provider_attempt_started_at": "TEXT",
                "provider_response_id": "TEXT",
                "provider_usage_input_tokens": "INTEGER",
                "provider_usage_output_tokens": "INTEGER",
                "provider_usage_cached_input_tokens": "INTEGER",
                "provider_usage_cache_write_30m_tokens": "INTEGER",
                "provider_usage_cache_write_12h_tokens": "INTEGER",
                "pricing_schedule_id": "TEXT",
            }
            for column, definition in source_migrations.items():
                if column not in columns:
                    conn.execute(
                        f"ALTER TABLE provider_dispatch_reservations "
                        f"ADD COLUMN {column} {definition}"
                    )
            # Recreate the trigger so upgrades also protect the complete immutable identity.
            conn.execute("DROP TRIGGER IF EXISTS provider_dispatch_reservation_identity_immutable")
            conn.execute(
                """
                CREATE TRIGGER provider_dispatch_reservation_identity_immutable
                BEFORE UPDATE OF
                    reservation_id, idempotency_key, approval_budget_key, approval_id,
                    provider_name, model_name, agent_id, run_id, correlation_id,
                    agent_registry_version, agent_role, adapter_version, source_branch,
                    source_sha, task_contract_sha256, model_input_sha256, data_classification,
                    requested_input_tokens, requested_output_tokens,
                    estimated_cost_vnd_minor, policy_version, request_sha256, created_at
                ON provider_dispatch_reservations
                BEGIN
                    SELECT RAISE(ABORT, 'provider dispatch reservation identity is immutable');
                END;
                """
            )
            conn.execute(
                """
                CREATE TRIGGER IF NOT EXISTS provider_dispatch_credential_marker_monotonic
                BEFORE UPDATE OF credential_issued, credential_issued_at
                ON provider_dispatch_reservations
                WHEN (
                    OLD.credential_issued = 1 AND (
                        NEW.credential_issued != 1
                        OR NEW.credential_issued_at != OLD.credential_issued_at
                    )
                ) OR (
                    OLD.credential_issued = 0
                    AND NEW.credential_issued = 0
                    AND NEW.credential_issued_at IS NOT NULL
                ) OR (
                    OLD.credential_issued = 0
                    AND NEW.credential_issued = 1
                    AND NEW.credential_issued_at IS NULL
                )
                BEGIN
                    SELECT RAISE(ABORT, 'provider credential issue marker is permanent');
                END;
                """
            )
            conn.execute(
                """
                CREATE TRIGGER IF NOT EXISTS provider_dispatch_attempt_marker_monotonic
                BEFORE UPDATE OF provider_attempt_started, provider_attempt_started_at
                ON provider_dispatch_reservations
                WHEN (
                    OLD.provider_attempt_started = 1 AND (
                        NEW.provider_attempt_started != 1
                        OR NEW.provider_attempt_started_at != OLD.provider_attempt_started_at
                    )
                ) OR (
                    OLD.provider_attempt_started = 0
                    AND NEW.provider_attempt_started = 0
                    AND NEW.provider_attempt_started_at IS NOT NULL
                ) OR (
                    OLD.provider_attempt_started = 0
                    AND NEW.provider_attempt_started = 1
                    AND NEW.provider_attempt_started_at IS NULL
                )
                BEGIN
                    SELECT RAISE(ABORT, 'provider attempt marker is permanent');
                END;
                """
            )
            conn.execute(
                """
                CREATE TRIGGER IF NOT EXISTS provider_dispatch_response_receipt_immutable
                BEFORE UPDATE OF
                    provider_response_id, provider_usage_input_tokens, provider_usage_output_tokens,
                    provider_usage_cached_input_tokens, provider_usage_cache_write_30m_tokens,
                    provider_usage_cache_write_12h_tokens
                ON provider_dispatch_reservations
                WHEN (
                    OLD.provider_response_id IS NOT NULL AND (
                        NEW.provider_response_id IS NOT OLD.provider_response_id
                        OR NEW.provider_usage_input_tokens IS NOT OLD.provider_usage_input_tokens
                        OR NEW.provider_usage_output_tokens IS NOT OLD.provider_usage_output_tokens
                        OR NEW.provider_usage_cached_input_tokens IS NOT OLD.provider_usage_cached_input_tokens
                        OR NEW.provider_usage_cache_write_30m_tokens IS NOT OLD.provider_usage_cache_write_30m_tokens
                        OR NEW.provider_usage_cache_write_12h_tokens IS NOT OLD.provider_usage_cache_write_12h_tokens
                    )
                ) OR (
                    OLD.provider_response_id IS NULL AND (
                        (NEW.provider_response_id IS NULL AND (
                            NEW.provider_usage_input_tokens IS NOT NULL
                            OR NEW.provider_usage_output_tokens IS NOT NULL
                        ))
                        OR (NEW.provider_response_id IS NOT NULL AND (
                            NEW.provider_usage_input_tokens IS NULL
                            OR NEW.provider_usage_output_tokens IS NULL
                            OR NEW.provider_usage_cached_input_tokens IS NULL
                            OR NEW.provider_usage_cache_write_30m_tokens IS NULL
                            OR NEW.provider_usage_cache_write_12h_tokens IS NULL
                        ))
                    )
                )
                BEGIN
                    SELECT RAISE(ABORT, 'provider response receipt is immutable');
                END;
                """
            )
            conn.execute(
                """
                CREATE TRIGGER IF NOT EXISTS provider_dispatch_pricing_schedule_immutable
                BEFORE UPDATE OF pricing_schedule_id ON provider_dispatch_reservations
                WHEN OLD.pricing_schedule_id IS NOT NULL
                     AND NEW.pricing_schedule_id IS NOT OLD.pricing_schedule_id
                BEGIN
                    SELECT RAISE(ABORT, 'provider dispatch pricing schedule binding is immutable');
                END;
                """
            )
            conn.execute(
                """
                CREATE TRIGGER IF NOT EXISTS provider_dispatch_detailed_usage_receipt_immutable
                BEFORE UPDATE OF
                    provider_usage_cached_input_tokens, provider_usage_cache_write_30m_tokens,
                    provider_usage_cache_write_12h_tokens
                ON provider_dispatch_reservations
                WHEN (
                    OLD.provider_response_id IS NULL AND (
                        (
                            NEW.provider_response_id IS NULL AND (
                                NEW.provider_usage_cached_input_tokens IS NOT NULL
                                OR NEW.provider_usage_cache_write_30m_tokens IS NOT NULL
                                OR NEW.provider_usage_cache_write_12h_tokens IS NOT NULL
                            )
                        ) OR (
                            NEW.provider_response_id IS NOT NULL AND (
                                NEW.provider_usage_cached_input_tokens IS NULL
                                OR NEW.provider_usage_cache_write_30m_tokens IS NULL
                                OR NEW.provider_usage_cache_write_12h_tokens IS NULL
                            )
                        )
                    )
                ) OR (
                    OLD.provider_response_id IS NOT NULL AND (
                        NEW.provider_usage_cached_input_tokens IS NOT OLD.provider_usage_cached_input_tokens
                        OR NEW.provider_usage_cache_write_30m_tokens IS NOT OLD.provider_usage_cache_write_30m_tokens
                        OR NEW.provider_usage_cache_write_12h_tokens IS NOT OLD.provider_usage_cache_write_12h_tokens
                    )
                )
                BEGIN
                    SELECT RAISE(ABORT, 'provider detailed usage receipt is immutable');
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
        record = dict(row)
        if "credential_issued" in record:
            record["credential_issued"] = bool(record["credential_issued"])
        if "provider_attempt_started" in record:
            record["provider_attempt_started"] = bool(record["provider_attempt_started"])
        return record

    @staticmethod
    def _budget_matches_reservation(budget: Any, reservation: dict[str, Any]) -> bool:
        """Verify the linked VND reservation against the complete immutable request."""
        if budget is None:
            return False
        policy_version = reservation.get("policy_version")
        request_sha256 = reservation.get("request_sha256")
        if (
            isinstance(policy_version, bool)
            or not isinstance(policy_version, int)
            or policy_version < 1
            or not isinstance(request_sha256, str)
            or not re.fullmatch(r"^[0-9a-f]{64}$", request_sha256)
        ):
            return False
        payload = {
            "provider_name": reservation["provider_name"],
            "model_name": reservation["model_name"],
            "agent_id": reservation["agent_id"],
            "run_id": reservation["run_id"],
            "data_classification": reservation["data_classification"],
            "provider_sharing_consent": True,
            "requested_input_tokens": reservation["requested_input_tokens"],
            "requested_output_tokens": reservation["requested_output_tokens"],
            "estimated_cost_vnd_minor": reservation["estimated_cost_vnd_minor"],
            "policy_version": policy_version,
        }
        source_fields = {
            "correlation_id": reservation.get("correlation_id", ""),
            "agent_registry_version": reservation.get("agent_registry_version", 0),
            "agent_role": reservation.get("agent_role", ""),
            "adapter_version": reservation.get("adapter_version", ""),
            "source_branch": reservation.get("source_branch", ""),
            "source_sha": reservation.get("source_sha", ""),
            "task_contract_sha256": reservation.get("task_contract_sha256", ""),
            "model_input_sha256": reservation.get("model_input_sha256", ""),
        }
        has_source_proof = any(
            value not in ("", None, 0) for value in source_fields.values()
        )
        if has_source_proof:
            if (
                not isinstance(source_fields["correlation_id"], str)
                or not _RUN_ID.fullmatch(source_fields["correlation_id"])
                or isinstance(source_fields["agent_registry_version"], bool)
                or not isinstance(source_fields["agent_registry_version"], int)
                or source_fields["agent_registry_version"] < 1
                or source_fields["agent_role"] not in AGENT_IDS
                or not isinstance(source_fields["adapter_version"], str)
                or not _MODEL.fullmatch(source_fields["adapter_version"])
                or not isinstance(source_fields["source_branch"], str)
                or not _SOURCE_BRANCH.fullmatch(source_fields["source_branch"])
                or not isinstance(source_fields["source_sha"], str)
                or not _GIT_SHA.fullmatch(source_fields["source_sha"])
                or not isinstance(source_fields["task_contract_sha256"], str)
                or not _SHA256.fullmatch(source_fields["task_contract_sha256"])
                or not isinstance(source_fields["model_input_sha256"], str)
                or not _SHA256.fullmatch(source_fields["model_input_sha256"])
            ):
                return False
            payload.update(source_fields)
        try:
            expected_fingerprint = request_fingerprint(payload)
        except (TypeError, ValueError, KeyError):
            return False
        return (
            expected_fingerprint == request_sha256
            and budget.idempotency_key == reservation["approval_budget_key"]
            and budget.approval_id == reservation["approval_id"]
            and budget.action == "call_ai_provider"
            and budget.action_class == "financial"
            and budget.target == f"{reservation['provider_name']}:{reservation['model_name']}"
            and budget.request_hash == request_sha256
            and budget.scope == f"provider_{reservation['provider_name']}"
            and budget.amount_minor == reservation["estimated_cost_vnd_minor"]
            and budget.currency == "VND"
            and (
                reservation.get("budget_reservation_id") is None
                or budget.reservation_id == reservation["budget_reservation_id"]
            )
        )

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

    def reserve_dispatch(
        self,
        *,
        approval_executor: ApprovalExecutor,
        approval_id: str,
        approval_request_payload: dict[str, Any],
        provider_name: str,
        model_name: str,
        agent_id: str,
        run_id: str,
        correlation_id: str,
        agent_registry_version: int,
        agent_role: str,
        adapter_version: str,
        source_branch: str,
        source_sha: str,
        task_contract_sha256: str,
        model_input_sha256: str,
        data_classification: str,
        requested_input_tokens: int,
        requested_output_tokens: int,
        estimated_cost_vnd_minor: int,
        idempotency_key: str,
        actor: str,
    ) -> dict[str, Any]:
        """Reserve policy quota and an exact owner-approved VND budget before dispatch.

        This method does not call a provider. A future adapter may attempt a provider request
        only after this method returns a durable 'reserved' result. Any ambiguous outcome must
        remain reserved/uncertain and must not be retried automatically.
        """
        if not isinstance(approval_executor, ApprovalExecutor):
            raise TypeError("approval_executor must be an ApprovalExecutor.")
        if not isinstance(approval_id, str) or not approval_id:
            raise ProviderDispatchPolicyError("approval_id is required.")
        if not isinstance(run_id, str) or not _RUN_ID.fullmatch(run_id):
            raise ProviderDispatchPolicyError("run_id must be a canonical lowercase UUID.")
        if not isinstance(idempotency_key, str) or not _IDEMPOTENCY.fullmatch(idempotency_key):
            raise ProviderDispatchPolicyError("idempotency_key must contain 1-128 safe characters.")
        if not isinstance(actor, str) or not _ACTOR.fullmatch(actor):
            raise ProviderDispatchPolicyError("actor must be a validated audit identifier.")
        cost_minor = _integer(
            estimated_cost_vnd_minor,
            "estimated_cost_vnd_minor",
            minimum=1,
            maximum=10**15,
        )
        if not isinstance(correlation_id, str) or not _RUN_ID.fullmatch(correlation_id):
            raise ProviderDispatchPolicyError("correlation_id must be a canonical lowercase UUID.")
        if (
            isinstance(agent_registry_version, bool)
            or not isinstance(agent_registry_version, int)
            or agent_registry_version < 1
        ):
            raise ProviderDispatchPolicyError("agent_registry_version must be a positive integer.")
        if not isinstance(agent_role, str) or agent_role not in AGENT_IDS:
            raise ProviderDispatchPolicyError("agent_role must be a registered specialist role.")
        if not isinstance(adapter_version, str) or not _MODEL.fullmatch(adapter_version):
            raise ProviderDispatchPolicyError("adapter_version is invalid.")
        if not isinstance(source_branch, str) or not _SOURCE_BRANCH.fullmatch(source_branch):
            raise ProviderDispatchPolicyError("source_branch is invalid.")
        if not isinstance(source_sha, str) or not _GIT_SHA.fullmatch(source_sha):
            raise ProviderDispatchPolicyError("source_sha must be a full lowercase Git SHA.")
        if not isinstance(task_contract_sha256, str) or not _SHA256.fullmatch(task_contract_sha256):
            raise ProviderDispatchPolicyError("task_contract_sha256 must be a SHA-256 hex digest.")
        if not isinstance(model_input_sha256, str) or not _SHA256.fullmatch(model_input_sha256):
            raise ProviderDispatchPolicyError("model_input_sha256 must be a SHA-256 hex digest.")

        eligibility = self.evaluate(
            provider_name=provider_name,
            model_name=model_name,
            agent_id=agent_id,
            data_classification=data_classification,
            requested_input_tokens=requested_input_tokens,
            requested_output_tokens=requested_output_tokens,
        )
        expected_payload = {
            "provider_name": provider_name,
            "model_name": model_name,
            "agent_id": agent_id,
            "run_id": run_id,
            "correlation_id": correlation_id,
            "agent_registry_version": agent_registry_version,
            "agent_role": agent_role,
            "adapter_version": adapter_version,
            "source_branch": source_branch,
            "source_sha": source_sha,
            "task_contract_sha256": task_contract_sha256,
            "model_input_sha256": model_input_sha256,
            "data_classification": data_classification,
            "provider_sharing_consent": True,
            "requested_input_tokens": requested_input_tokens,
            "requested_output_tokens": requested_output_tokens,
            "estimated_cost_vnd_minor": cost_minor,
            "policy_version": eligibility["policy_version"],
        }
        if approval_request_payload != expected_payload:
            raise ProviderDispatchPolicyError(
                "Owner approval payload must exactly match the provider, model, agent, run, "
                "data class, sharing consent, token reservations and estimated VND cost."
            )
        try:
            fingerprint = request_fingerprint(expected_payload)
        except (TypeError, ValueError):
            raise ProviderDispatchPolicyError("Provider approval payload is not valid canonical JSON.") from None

        provider = eligibility["provider_name"]
        current_policy = self.get_policy(provider)
        if (
            current_policy is None
            or not current_policy["enabled"]
            or current_policy["version"] != eligibility["policy_version"]
        ):
            raise ProviderDispatchPolicyError(
                "Provider policy changed during approval preparation; create a new exact-scope approval."
            )
        target = f"{provider}:{eligibility['model_name']}"
        approval_budget_key = "pdp-" + hashlib.sha256(
            f"{provider}\0{idempotency_key}".encode("utf-8")
        ).hexdigest()
        now = _now()
        reservation_id = str(uuid.uuid4())

        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            locked_policy = conn.execute(
                "SELECT enabled, version FROM provider_dispatch_policies WHERE provider_name=?",
                (provider,),
            ).fetchone()
            if (
                locked_policy is None
                or not bool(locked_policy["enabled"])
                or locked_policy["version"] != eligibility["policy_version"]
            ):
                raise ProviderDispatchPolicyError(
                    "Provider policy changed before the reservation was recorded; create a new exact-scope approval."
                )
            existing = conn.execute(
                "SELECT * FROM provider_dispatch_reservations WHERE idempotency_key=?",
                (idempotency_key,),
            ).fetchone()
            if existing is not None:
                same = (
                    existing["approval_id"] == approval_id
                    and existing["provider_name"] == provider
                    and existing["model_name"] == model_name
                    and existing["agent_id"] == agent_id
                    and existing["run_id"] == run_id
                    and existing["correlation_id"] == correlation_id
                    and existing["agent_registry_version"] == agent_registry_version
                    and existing["agent_role"] == agent_role
                    and existing["adapter_version"] == adapter_version
                    and existing["source_branch"] == source_branch
                    and existing["source_sha"] == source_sha
                    and existing["task_contract_sha256"] == task_contract_sha256
                    and existing["model_input_sha256"] == model_input_sha256
                    and existing["data_classification"] == data_classification
                    and existing["requested_input_tokens"] == requested_input_tokens
                    and existing["requested_output_tokens"] == requested_output_tokens
                    and existing["estimated_cost_vnd_minor"] == cost_minor
                    and existing["policy_version"] == eligibility["policy_version"]
                    and existing["request_sha256"] == fingerprint
                )
                if not same:
                    raise ProviderDispatchPolicyError(
                        "Provider dispatch idempotency key belongs to a different request."
                    )
                raise ProviderDispatchPolicyError(
                    "A reservation already exists for this key. Reconcile its provider and "
                    "budget state before attempting another call."
                )
            conn.execute(
                """
                INSERT INTO provider_dispatch_reservations(
                    reservation_id, idempotency_key, approval_budget_key, approval_id,
                    budget_reservation_id, provider_name, model_name, agent_id, run_id,
                    correlation_id, agent_registry_version, agent_role, adapter_version,
                    source_branch, source_sha, task_contract_sha256, model_input_sha256,
                    data_classification, requested_input_tokens, requested_output_tokens,
                    estimated_cost_vnd_minor, policy_version, request_sha256,
                    actual_input_tokens, actual_output_tokens, actual_cost_vnd_minor,
                    status, created_at, updated_at
                ) VALUES (
                    ?, ?, ?, ?, NULL,
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                    NULL, NULL, NULL, 'pending_approval', ?, ?
                )
                """,
                (
                    reservation_id,
                    idempotency_key,
                    approval_budget_key,
                    approval_id,
                    provider,
                    model_name,
                    agent_id,
                    run_id,
                    correlation_id,
                    agent_registry_version,
                    agent_role,
                    adapter_version,
                    source_branch,
                    source_sha,
                    task_contract_sha256,
                    model_input_sha256,
                    data_classification,
                    requested_input_tokens,
                    requested_output_tokens,
                    cost_minor,
                    eligibility["policy_version"],
                    fingerprint,
                    now,
                    now,
                ),
            )
            self._append_event(
                conn,
                provider_name=provider,
                event_type="dispatch_reservation_pending_approval",
                actor=actor,
                details={
                    "reservation_id": reservation_id,
                    "run_id": run_id,
                    "correlation_id": correlation_id,
                    "agent_id": agent_id,
                    "agent_registry_version": agent_registry_version,
                    "agent_role": agent_role,
                    "adapter_version": adapter_version,
                    "source_branch": source_branch,
                    "source_sha": source_sha,
                    "task_contract_sha256": task_contract_sha256,
                    "model_input_sha256": model_input_sha256,
                    "model_name": model_name,
                    "requested_input_tokens": requested_input_tokens,
                    "requested_output_tokens": requested_output_tokens,
                    "estimated_cost_vnd_minor": cost_minor,
                    "policy_version": eligibility["policy_version"],
                    "approval_id": approval_id,
                    "request_sha256": fingerprint,
                },
                created_at=now,
            )
            conn.commit()

        grant = approval_executor.get_approval(approval_id)
        if (
            grant is None
            or grant.status != "active"
            or grant.action != "call_ai_provider"
            or grant.action_class != "financial"
            or grant.target != target
            or grant.request_hash != fingerprint
            or grant.max_uses != 1
            or grant.use_count != 0
            or grant.max_amount_minor is None
            or grant.max_amount_minor < cost_minor
            or grant.currency != "VND"
            or grant.expires_at <= now
        ):
            with closing(self._connect()) as conn:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    """
                    UPDATE provider_dispatch_reservations
                    SET status='rejected', updated_at=?
                    WHERE reservation_id=? AND status='pending_approval'
                    """,
                    (_now(), reservation_id),
                )
                self._append_event(
                    conn,
                    provider_name=provider,
                    event_type="dispatch_reservation_rejected",
                    actor=actor,
                    details={
                        "reservation_id": reservation_id,
                        "reason_code": "approval_not_exact_one_shot",
                    },
                    created_at=_now(),
                )
                conn.commit()
            raise ProviderDispatchPolicyError(
                "A matching active one-shot financial approval with an adequate VND cap is required."
            )

        try:
            budget = approval_executor.reserve(
                approval_id=approval_id,
                idempotency_key=approval_budget_key,
                action="call_ai_provider",
                target=target,
                request_hash=fingerprint,
                amount_minor=cost_minor,
                currency="VND",
                scope=f"provider_{provider}",
                actor=actor,
            )
        except Exception:
            # A caller can lose the return response after the approval ledger commits.
            # Inspect the durable idempotency key before declaring this reservation rejected.
            try:
                observed_budget = approval_executor.get_reservation_by_key(approval_budget_key)
            except Exception:
                raise ProviderDispatchPolicyError(
                    "The VND budget result could not be verified; the provider reservation remains pending for reconciliation."
                ) from None
            if observed_budget is not None:
                pending_record = self.get_reservation(reservation_id)
                if (
                    pending_record is None
                    or not self._budget_matches_reservation(observed_budget, pending_record)
                ):
                    raise ProviderDispatchPolicyError(
                        "A VND budget record exists but does not match the pending provider request; reconciliation is required."
                    ) from None
                raise ProviderDispatchPolicyError(
                    "The VND budget may already be reserved; the provider reservation remains pending for reconciliation."
                ) from None

            with closing(self._connect()) as conn:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    """
                    UPDATE provider_dispatch_reservations
                    SET status='rejected', updated_at=?
                    WHERE reservation_id=? AND status='pending_approval'
                    """,
                    (_now(), reservation_id),
                )
                self._append_event(
                    conn,
                    provider_name=provider,
                    event_type="dispatch_reservation_rejected",
                    actor=actor,
                    details={"reservation_id": reservation_id, "reason_code": "approval_or_budget_denied"},
                    created_at=_now(),
                )
                conn.commit()
            raise ProviderDispatchPolicyError(
                "Exact owner approval or VND daily/monthly budget reservation was rejected."
            ) from None

        pending_record = self.get_reservation(reservation_id)
        if pending_record is None or not self._budget_matches_reservation(budget, pending_record):
            # Leave the pending record and any budget held. Never attach an unrelated
            # reservation or treat an identity mismatch as authorization.
            raise ProviderDispatchPolicyError(
                "The VND budget reservation identity did not match the approved provider request; reconciliation remains pending."
            )

        finalized_at = _now()
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """
                UPDATE provider_dispatch_reservations
                SET budget_reservation_id=?, status='reserved', updated_at=?
                WHERE reservation_id=? AND status='pending_approval'
                """,
                (budget.reservation_id, finalized_at, reservation_id),
            )
            row = conn.execute(
                "SELECT * FROM provider_dispatch_reservations WHERE reservation_id=?",
                (reservation_id,),
            ).fetchone()
            self._append_event(
                conn,
                provider_name=provider,
                event_type="dispatch_budget_reserved",
                actor=actor,
                details={
                    "reservation_id": reservation_id,
                    "budget_reservation_id": budget.reservation_id,
                    "scope": budget.scope,
                    "amount_minor": cost_minor,
                    "currency": "VND",
                },
                created_at=finalized_at,
            )
            conn.commit()
        result = self._reservation_from_row(row)
        assert result is not None
        return result

    def reconcile_pending_dispatch(
        self,
        idempotency_key: str,
        *,
        approval_executor: ApprovalExecutor,
        actor: str,
    ) -> dict[str, Any] | None:
        """Reconcile a crash between approval-budget reserve and local finalization.

        A missing external reservation is not guessed to mean failure; the pending record
        remains non-dispatchable for owner review. A held budget becomes locally reserved.
        A committed budget with unknown provider usage is marked uncertain, never released.
        """
        if not isinstance(approval_executor, ApprovalExecutor):
            raise TypeError("approval_executor must be an ApprovalExecutor.")
        if not isinstance(idempotency_key, str) or not _IDEMPOTENCY.fullmatch(idempotency_key):
            raise ProviderDispatchPolicyError("idempotency_key must contain 1-128 safe characters.")
        if not isinstance(actor, str) or not _ACTOR.fullmatch(actor):
            raise ProviderDispatchPolicyError("actor must be a validated audit identifier.")
        local = self.get_reservation_by_key(idempotency_key)
        if local is None:
            return None
        if local["status"] != "pending_approval":
            return local

        budget = approval_executor.get_reservation_by_key(local["approval_budget_key"])
        if budget is None:
            return local
        if not self._budget_matches_reservation(budget, local):
            raise ProviderDispatchPolicyError(
                "The linked VND budget reservation identity does not match; recovery remains pending."
            )

        if budget.status == "reserved":
            new_status = "reserved"
            event_type = "dispatch_budget_reservation_reconciled"
        elif budget.status == "released":
            new_status = "released"
            event_type = "dispatch_budget_release_reconciled"
        elif budget.status == "committed":
            # Provider outcome and token usage are not durably known here.
            new_status = "uncertain"
            event_type = "dispatch_budget_commit_reconciled_uncertain"
        else:
            return local

        now = _now()
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """
                UPDATE provider_dispatch_reservations
                SET budget_reservation_id=?, status=?, updated_at=?
                WHERE reservation_id=? AND status='pending_approval'
                """,
                (budget.reservation_id, new_status, now, local["reservation_id"]),
            )
            self._append_event(
                conn,
                provider_name=local["provider_name"],
                event_type=event_type,
                actor=actor,
                details={
                    "reservation_id": local["reservation_id"],
                    "budget_reservation_id": budget.reservation_id,
                    "budget_status": budget.status,
                    "new_status": new_status,
                },
                created_at=now,
            )
            updated = conn.execute(
                "SELECT * FROM provider_dispatch_reservations WHERE reservation_id=?",
                (local["reservation_id"],),
            ).fetchone()
            conn.commit()
        result = self._reservation_from_row(updated)
        assert result is not None
        return result

    def list_reservations(
        self,
        *,
        provider_name: str | None = None,
        status: str | None = None,
        run_id: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        if provider_name is not None:
            provider_name = _identifier(provider_name, "provider_name", _PROVIDER)
            if provider_name not in PROVIDER_IDS:
                raise ProviderDispatchPolicyError("provider_name is not in the supported provider catalog.")
        allowed_statuses = {
            "pending_approval", "reserved", "settled", "released", "uncertain", "rejected"
        }
        if status is not None and status not in allowed_statuses:
            raise ProviderDispatchPolicyError("status is not a supported reservation state.")
        if run_id is not None and (
            not isinstance(run_id, str) or not _RUN_ID.fullmatch(run_id)
        ):
            raise ProviderDispatchPolicyError("run_id must be a canonical lowercase UUID.")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ProviderDispatchPolicyError("limit must be between 1 and 500.")
        clauses: list[str] = []
        parameters: list[Any] = []
        if provider_name is not None:
            clauses.append("provider_name=?")
            parameters.append(provider_name)
        if status is not None:
            clauses.append("status=?")
            parameters.append(status)
        if run_id is not None:
            clauses.append("run_id=?")
            parameters.append(run_id)
        where = "WHERE " + " AND ".join(clauses) if clauses else ""
        parameters.append(limit)
        with closing(self._connect()) as conn:
            rows = conn.execute(
                f"""
                SELECT * FROM provider_dispatch_reservations
                {where}
                ORDER BY created_at DESC, reservation_id
                LIMIT ?
                """,
                parameters,
            ).fetchall()
        return [
            record for row in rows
            if (record := self._reservation_from_row(row)) is not None
        ]

    @staticmethod
    def _pricing_snapshot_matches(
        binding: sqlite3.Row | dict[str, Any] | None,
        schedule: sqlite3.Row | dict[str, Any] | None,
    ) -> bool:
        if binding is None or schedule is None or not bool(schedule["owner_confirmed"]):
            return False
        try:
            snapshot = json.loads(binding["rate_snapshot_json"])
        except (TypeError, ValueError):
            return False
        expected = {
            "pricing_schedule_id": schedule["pricing_schedule_id"],
            "provider_name": schedule["provider_name"],
            "model_name": schedule["model_name"],
            "price_version": schedule["price_version"],
            "input_usd_per_million": schedule["input_usd_per_million"],
            "cached_input_usd_per_million": schedule["cached_input_usd_per_million"],
            "cache_write_30m_usd_per_million": schedule["cache_write_30m_usd_per_million"],
            "cache_write_12h_usd_per_million": schedule["cache_write_12h_usd_per_million"],
            "output_usd_per_million": schedule["output_usd_per_million"],
            "usd_vnd_rate": schedule["usd_vnd_rate"],
            "source_url": schedule["source_url"],
            "fx_source_url": schedule["fx_source_url"],
            "owner_confirmed": True,
        }
        return snapshot == expected

    def has_valid_pricing_binding(self, reservation_id: str) -> bool:
        """Return true only for an owner-confirmed, immutable schedule bound to this reservation."""
        if not isinstance(reservation_id, str) or not _RUN_ID.fullmatch(reservation_id):
            raise ProviderDispatchPolicyError("reservation_id must be a canonical lowercase UUID.")
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM provider_dispatch_reservations WHERE reservation_id=?",
                (reservation_id,),
            ).fetchone()
            if row is None or row["pricing_schedule_id"] is None:
                return False
            binding = conn.execute(
                "SELECT * FROM provider_dispatch_pricing_bindings WHERE reservation_id=?",
                (reservation_id,),
            ).fetchone()
            if (
                binding is None
                or binding["pricing_schedule_id"] != row["pricing_schedule_id"]
                or binding["provider_name"] != row["provider_name"]
                or binding["model_name"] != row["model_name"]
                or binding["estimated_cost_vnd_minor"] != row["estimated_cost_vnd_minor"]
            ):
                return False
            schedule = conn.execute(
                "SELECT * FROM provider_model_price_schedules WHERE pricing_schedule_id=?",
                (row["pricing_schedule_id"],),
            ).fetchone()
        if (
            schedule is None
            or not bool(schedule["owner_confirmed"])
            or schedule["provider_name"] != row["provider_name"]
            or schedule["model_name"] != row["model_name"]
            or schedule["price_version"] != binding["price_version"]
        ):
            return False
        return self._pricing_snapshot_matches(binding, schedule)

    def _validate_council_assignment_for_dispatch(
        self,
        connection: sqlite3.Connection,
        reservation: sqlite3.Row,
        now: datetime,
    ) -> None:
        """Revalidate an immutable Council assignment inside the provider write transaction."""
        required_tables = {
            "council_review_assignments",
            "council_review_rounds",
            "council_review_events",
            "council_review_votes",
            "council_review_receipts",
            "council_review_receipt_verifications",
            "council_review_decisions",
        }
        present_tables = {
            item["name"]
            for item in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name IN "
                "('council_review_assignments','council_review_rounds',"
                "'council_review_events','council_review_votes','council_review_receipts',"
                "'council_review_receipt_verifications','council_review_decisions')"
            )
        }
        if present_tables != required_tables:
            raise ProviderDispatchPolicyError(
                "The Council assignment ledger is unavailable or incomplete."
            )

        assignment = connection.execute(
            "SELECT * FROM council_review_assignments WHERE run_id=?",
            (reservation["run_id"],),
        ).fetchone()
        if assignment is None:
            raise ProviderDispatchPolicyError(
                "The source-bound agent run is unavailable and no Council assignment matches it."
            )
        review_round = connection.execute(
            "SELECT * FROM council_review_rounds WHERE round_id=?",
            (assignment["round_id"],),
        ).fetchone()
        if review_round is None:
            raise ProviderDispatchPolicyError("The Council assignment's immutable round is unavailable.")

        try:
            envelope = json.loads(review_round["envelope_json"])
            assigned_at = datetime.fromisoformat(assignment["assigned_at"].replace("Z", "+00:00"))
            assignment_expires = datetime.fromisoformat(assignment["expires_at"].replace("Z", "+00:00"))
            round_expires = datetime.fromisoformat(review_round["expires_at"].replace("Z", "+00:00"))
        except (TypeError, ValueError, json.JSONDecodeError):
            raise ProviderDispatchPolicyError(
                "The Council assignment time/source evidence is malformed."
            ) from None
        if (
            not isinstance(envelope, dict)
            or any(
                item.tzinfo is None or item.utcoffset() is None
                for item in (assigned_at, assignment_expires, round_expires)
            )
        ):
            raise ProviderDispatchPolicyError(
                "The Council assignment time/source evidence is malformed."
            )

        roles = {
            item["role"]
            for item in connection.execute(
                "SELECT role FROM council_review_assignments WHERE round_id=?",
                (assignment["round_id"],),
            )
        }
        invalidated = connection.execute(
            "SELECT 1 FROM council_review_events WHERE round_id=? "
            "AND event_type='round_invalidated' LIMIT 1",
            (assignment["round_id"],),
        ).fetchone()
        decision = connection.execute(
            "SELECT 1 FROM council_review_decisions WHERE round_id=? LIMIT 1",
            (assignment["round_id"],),
        ).fetchone()
        existing_vote = connection.execute(
            "SELECT 1 FROM council_review_votes WHERE assignment_id=? LIMIT 1",
            (assignment["assignment_id"],),
        ).fetchone()
        prior_blocking_vote = connection.execute(
            "SELECT 1 FROM council_review_votes WHERE round_id=? "
            "AND outcome IN ('changes_requested','blocked') LIMIT 1",
            (assignment["round_id"],),
        ).fetchone()
        existing_receipt = connection.execute(
            "SELECT 1 FROM council_review_receipts WHERE assignment_id=? LIMIT 1",
            (assignment["assignment_id"],),
        ).fetchone()
        rejected_receipt = connection.execute(
            """
            SELECT 1
            FROM council_review_receipts r
            JOIN council_review_receipt_verifications v ON v.receipt_id=r.receipt_id
            WHERE r.round_id=? AND v.verification_status='rejected'
            LIMIT 1
            """,
            (assignment["round_id"],),
        ).fetchone()

        if (
            roles != {"architect", "reviewer", "test_engineer"}
            or assignment["round_id"] != review_round["round_id"]
            or assignment["agent_id"] != assignment["role"]
            or assignment["role"] not in {"architect", "reviewer", "test_engineer"}
            or assignment["run_id"] != reservation["run_id"]
            or assignment["agent_id"] != reservation["agent_id"]
            or assignment["correlation_id"] != reservation["correlation_id"]
            or assignment["registry_version"] != reservation["agent_registry_version"]
            or assignment["role"] != reservation["agent_role"]
            or assignment["provider_id"] != reservation["provider_name"]
            or assignment["model_id"] != reservation["model_name"]
            or assignment["adapter_version"] != reservation["adapter_version"]
            or assignment["task_contract_sha256"] != reservation["task_contract_sha256"]
            or envelope.get("head_ref") != reservation["source_branch"]
            or envelope.get("head_sha") != reservation["source_sha"]
            or reservation["data_classification"] != "public_business_information"
            or assigned_at > now
            or assignment_expires <= now
            or round_expires <= now
            or invalidated is not None
            or decision is not None
            or existing_vote is not None
            or prior_blocking_vote is not None
            or existing_receipt is not None
            or rejected_receipt is not None
        ):
            raise ProviderDispatchPolicyError(
                "The immutable Council assignment is stale, consumed, mismatched or no longer eligible."
            )

    def claim_credential_for_dispatch(
        self,
        reservation_id: str,
        *,
        actor: str,
    ) -> dict[str, Any]:
        """Atomically revalidate run/profile/policy/approval/budget and issue one credential.

        All authoritative state is checked inside the same SQLite write transaction that
        commits the one-time marker. This closes the gap between the broker's preliminary
        checks and the final secret handoff if the owner pauses an agent, revokes approval,
        changes policy or releases the budget while the broker is preparing the key.
        No provider request is sent by this method.
        """
        if not isinstance(reservation_id, str) or not _RUN_ID.fullmatch(reservation_id):
            raise ProviderDispatchPolicyError("reservation_id must be a canonical lowercase UUID.")
        if not isinstance(actor, str) or not _ACTOR.fullmatch(actor):
            raise ProviderDispatchPolicyError("actor must be a validated audit identifier.")
        now_dt = datetime.now(timezone.utc)
        now = now_dt.isoformat(timespec="microseconds")

        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT * FROM provider_dispatch_reservations WHERE reservation_id=?",
                (reservation_id,),
            ).fetchone()
            if row is None:
                raise ProviderDispatchPolicyError("Provider dispatch reservation was not found.")
            if row["status"] != "reserved":
                raise ProviderDispatchPolicyError("Only a reserved provider request may receive a credential.")
            if bool(row["credential_issued"]):
                raise ProviderDispatchPolicyError(
                    "This reservation has already issued its one-time credential; do not retry it."
                )
            if actor != row["agent_id"]:
                raise ProviderDispatchPolicyError(
                    "Only the assigned agent identity may claim this one-time credential."
                )
            if int(row["policy_version"]) < 1:
                raise ProviderDispatchPolicyError(
                    "Legacy provider reservations have no source-bound provider policy version."
                )
            if row["pricing_schedule_id"] is None:
                raise ProviderDispatchPolicyError(
                    "An owner-confirmed model price schedule must be bound before credential issuance."
                )
            price_binding = conn.execute(
                "SELECT * FROM provider_dispatch_pricing_bindings WHERE reservation_id=?",
                (reservation_id,),
            ).fetchone()
            price_schedule = conn.execute(
                "SELECT * FROM provider_model_price_schedules WHERE pricing_schedule_id=?",
                (row["pricing_schedule_id"],),
            ).fetchone()
            if (
                price_binding is None
                or price_schedule is None
                or price_binding["pricing_schedule_id"] != row["pricing_schedule_id"]
                or price_binding["provider_name"] != row["provider_name"]
                or price_binding["model_name"] != row["model_name"]
                or price_binding["price_version"] != price_schedule["price_version"]
                or price_binding["estimated_cost_vnd_minor"] != row["estimated_cost_vnd_minor"]
                or not bool(price_schedule["owner_confirmed"])
                or price_schedule["provider_name"] != row["provider_name"]
                or price_schedule["model_name"] != row["model_name"]
                or not self._pricing_snapshot_matches(price_binding, price_schedule)
            ):
                raise ProviderDispatchPolicyError(
                    "The immutable owner-confirmed pricing snapshot is missing or mismatched."
                )

            run = conn.execute(
                "SELECT * FROM agent_runs WHERE run_id=?",
                (row["run_id"],),
            ).fetchone()
            if run is not None:
                if (
                    run["status"] != "running"
                    or run["agent_id"] != row["agent_id"]
                    or run["correlation_id"] != row["correlation_id"]
                    or run["agent_registry_version"] != row["agent_registry_version"]
                    or run["agent_role_snapshot"] != row["agent_role"]
                    or run["provider_snapshot"] != row["provider_name"]
                    or run["model_snapshot"] != row["model_name"]
                    or run["adapter_version_snapshot"] != row["adapter_version"]
                    or run["source_branch"] != row["source_branch"]
                    or run["source_sha"] != row["source_sha"]
                    or run["task_contract_sha256"] != row["task_contract_sha256"]
                ):
                    raise ProviderDispatchPolicyError(
                        "The source-bound agent run is no longer active or no longer matches this reservation."
                    )
            else:
                # Council assignments are distinct from product runs; keep the product
                # run contract unchanged and revalidate the review binding atomically.
                self._validate_council_assignment_for_dispatch(conn, row, now_dt)

            agent = conn.execute(
                "SELECT * FROM agent_registry WHERE agent_id=?",
                (row["agent_id"],),
            ).fetchone()
            if (
                agent is None
                or agent["status"] != "enabled"
                or agent["version"] != row["agent_registry_version"]
                or agent["role"] != row["agent_role"]
                or agent["provider"] != row["provider_name"]
                or agent["model"] != row["model_name"]
                or agent["adapter_version"] != row["adapter_version"]
            ):
                raise ProviderDispatchPolicyError(
                    "The assigned agent profile changed or was disabled before credential issuance."
                )

            policy = conn.execute(
                "SELECT * FROM provider_dispatch_policies WHERE provider_name=?",
                (row["provider_name"],),
            ).fetchone()
            if (
                policy is None
                or not bool(policy["enabled"])
                or policy["version"] != row["policy_version"]
            ):
                raise ProviderDispatchPolicyError(
                    "The current provider policy is disabled or has changed since owner approval."
                )
            try:
                allowed_models = json.loads(policy["allowed_models_json"])
                allowed_agents = json.loads(policy["allowed_agent_ids_json"])
                allowed_data_classes = json.loads(policy["allowed_data_classes_json"])
            except (TypeError, ValueError):
                raise ProviderDispatchPolicyError(
                    "The current provider policy allowlist is not valid."
                ) from None
            if (
                row["model_name"] not in allowed_models
                or row["agent_id"] not in allowed_agents
                or row["data_classification"] not in allowed_data_classes
                or row["requested_input_tokens"] > policy["max_input_tokens_per_call"]
                or row["requested_output_tokens"] > policy["max_output_tokens_per_call"]
                or not bool(policy["billing_limits_confirmed"])
                or not bool(policy["data_sharing_review_confirmed"])
            ):
                raise ProviderDispatchPolicyError(
                    "The reservation no longer satisfies the current provider policy allowlists or limits."
                )

            expected_payload = {
                "provider_name": row["provider_name"],
                "model_name": row["model_name"],
                "agent_id": row["agent_id"],
                "run_id": row["run_id"],
                "correlation_id": row["correlation_id"],
                "agent_registry_version": row["agent_registry_version"],
                "agent_role": row["agent_role"],
                "adapter_version": row["adapter_version"],
                "source_branch": row["source_branch"],
                "source_sha": row["source_sha"],
                "task_contract_sha256": row["task_contract_sha256"],
                "model_input_sha256": row["model_input_sha256"],
                "data_classification": row["data_classification"],
                "provider_sharing_consent": True,
                "requested_input_tokens": row["requested_input_tokens"],
                "requested_output_tokens": row["requested_output_tokens"],
                "estimated_cost_vnd_minor": row["estimated_cost_vnd_minor"],
                "policy_version": row["policy_version"],
            }
            expected_fingerprint = request_fingerprint(expected_payload)
            target = f"{row['provider_name']}:{row['model_name']}"

            grant = conn.execute(
                "SELECT * FROM approval_grants WHERE approval_id=?",
                (row["approval_id"],),
            ).fetchone()
            try:
                expires_at = (
                    datetime.fromisoformat(grant["expires_at"])
                    if grant is not None
                    else None
                )
            except (TypeError, ValueError):
                expires_at = None
            if (
                grant is None
                or grant["status"] != "active"
                or grant["action"] != "call_ai_provider"
                or grant["action_class"] != "financial"
                or grant["target"] != target
                or grant["request_hash"] != expected_fingerprint
                or grant["max_uses"] != 1
                or grant["use_count"] != 1
                or grant["max_amount_minor"] is None
                or grant["max_amount_minor"] < row["estimated_cost_vnd_minor"]
                or grant["currency"] != "VND"
                or expires_at is None
                or expires_at.tzinfo is None
                or expires_at.astimezone(timezone.utc) <= now_dt
            ):
                raise ProviderDispatchPolicyError(
                    "The exact one-shot financial owner approval is no longer active or no longer matches."
                )

            budget = conn.execute(
                "SELECT * FROM budget_reservations WHERE reservation_id=?",
                (row["budget_reservation_id"],),
            ).fetchone()
            if (
                budget is None
                or budget["idempotency_key"] != row["approval_budget_key"]
                or budget["approval_id"] != row["approval_id"]
                or budget["status"] != "reserved"
                or budget["action"] != "call_ai_provider"
                or budget["action_class"] != "financial"
                or budget["target"] != target
                or budget["request_hash"] != expected_fingerprint
                or budget["scope"] != f"provider_{row['provider_name']}"
                or budget["amount_minor"] != row["estimated_cost_vnd_minor"]
                or budget["currency"] != "VND"
            ):
                raise ProviderDispatchPolicyError(
                    "The exact VND budget reservation is no longer active or no longer matches."
                )

            changed = conn.execute(
                """
                UPDATE provider_dispatch_reservations
                SET credential_issued=1, credential_issued_at=?
                WHERE reservation_id=? AND status='reserved' AND credential_issued=0
                """,
                (now, reservation_id),
            ).rowcount
            if changed != 1:
                raise ProviderDispatchPolicyError(
                    "The one-time credential handoff was concurrently claimed or is no longer eligible."
                )
            self._append_event(
                conn,
                provider_name=row["provider_name"],
                event_type="dispatch_credential_issued",
                actor=actor,
                details={
                    "reservation_id": reservation_id,
                    "provider_name": row["provider_name"],
                    "model_name": row["model_name"],
                    "agent_id": row["agent_id"],
                    "run_id": row["run_id"],
                    "provider_call_sent": False,
                },
                created_at=now,
            )
            updated = conn.execute(
                "SELECT * FROM provider_dispatch_reservations WHERE reservation_id=?",
                (reservation_id,),
            ).fetchone()
            conn.commit()
        result = self._reservation_from_row(updated)
        assert result is not None
        return result

    def begin_provider_attempt(
        self,
        reservation_id: str,
        *,
        actor: str,
    ) -> dict[str, Any]:
        """Atomically consume the single provider-attempt capability before network I/O."""
        if not isinstance(reservation_id, str) or not _RUN_ID.fullmatch(reservation_id):
            raise ProviderDispatchPolicyError("reservation_id must be a canonical lowercase UUID.")
        if not isinstance(actor, str) or not _ACTOR.fullmatch(actor):
            raise ProviderDispatchPolicyError("actor must be a validated audit identifier.")
        now_dt = datetime.now(timezone.utc)
        now = now_dt.isoformat(timespec="microseconds")
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT * FROM provider_dispatch_reservations WHERE reservation_id=?",
                (reservation_id,),
            ).fetchone()
            if row is None:
                raise ProviderDispatchPolicyError("Provider dispatch reservation was not found.")
            if row["status"] != "reserved" or not bool(row["credential_issued"]):
                raise ProviderDispatchPolicyError(
                    "A provider attempt requires an active reservation with a committed credential handoff."
                )
            if bool(row["provider_attempt_started"]):
                raise ProviderDispatchPolicyError(
                    "This reservation already consumed its single provider attempt; do not retry it."
                )
            if row["pricing_schedule_id"] is None:
                raise ProviderDispatchPolicyError(
                    "An owner-confirmed model price schedule must be bound before provider dispatch."
                )
            price_binding = conn.execute(
                "SELECT * FROM provider_dispatch_pricing_bindings WHERE reservation_id=?",
                (reservation_id,),
            ).fetchone()
            price_schedule = conn.execute(
                "SELECT * FROM provider_model_price_schedules WHERE pricing_schedule_id=?",
                (row["pricing_schedule_id"],),
            ).fetchone()
            if (
                price_binding is None
                or price_schedule is None
                or price_binding["pricing_schedule_id"] != row["pricing_schedule_id"]
                or price_binding["provider_name"] != row["provider_name"]
                or price_binding["model_name"] != row["model_name"]
                or price_binding["price_version"] != price_schedule["price_version"]
                or price_binding["estimated_cost_vnd_minor"] != row["estimated_cost_vnd_minor"]
                or not bool(price_schedule["owner_confirmed"])
                or price_schedule["provider_name"] != row["provider_name"]
                or price_schedule["model_name"] != row["model_name"]
                or not self._pricing_snapshot_matches(price_binding, price_schedule)
            ):
                raise ProviderDispatchPolicyError(
                    "The immutable owner-confirmed pricing snapshot is missing or mismatched."
                )
            if actor != row["agent_id"]:
                raise ProviderDispatchPolicyError("Only the assigned agent may start this provider attempt.")
            run = conn.execute(
                "SELECT * FROM agent_runs WHERE run_id=?",
                (row["run_id"],),
            ).fetchone()
            if run is None:
                # Use the same atomic source/round/role checks as the credential-claim
                # transaction. No product work item is created for a Council review.
                self._validate_council_assignment_for_dispatch(conn, row, now_dt)
            elif (
                run["status"] != "running"
                or run["agent_id"] != row["agent_id"]
                or run["correlation_id"] != row["correlation_id"]
                or run["agent_registry_version"] != row["agent_registry_version"]
                or run["agent_role_snapshot"] != row["agent_role"]
                or run["provider_snapshot"] != row["provider_name"]
                or run["model_snapshot"] != row["model_name"]
                or run["adapter_version_snapshot"] != row["adapter_version"]
                or run["source_branch"] != row["source_branch"]
                or run["source_sha"] != row["source_sha"]
                or run["task_contract_sha256"] != row["task_contract_sha256"]
            ):
                raise ProviderDispatchPolicyError("The source-bound agent run changed before provider dispatch.")
            agent = conn.execute(
                "SELECT * FROM agent_registry WHERE agent_id=?",
                (row["agent_id"],),
            ).fetchone()
            if (
                agent is None
                or agent["status"] != "enabled"
                or agent["version"] != row["agent_registry_version"]
                or agent["role"] != row["agent_role"]
                or agent["provider"] != row["provider_name"]
                or agent["model"] != row["model_name"]
                or agent["adapter_version"] != row["adapter_version"]
            ):
                raise ProviderDispatchPolicyError("The assigned agent profile changed before provider dispatch.")
            policy = conn.execute(
                "SELECT * FROM provider_dispatch_policies WHERE provider_name=?",
                (row["provider_name"],),
            ).fetchone()
            if (
                policy is None
                or not bool(policy["enabled"])
                or policy["version"] != row["policy_version"]
                or not bool(policy["billing_limits_confirmed"])
                or not bool(policy["data_sharing_review_confirmed"])
            ):
                raise ProviderDispatchPolicyError("The provider policy changed before provider dispatch.")
            try:
                allowed_models = json.loads(policy["allowed_models_json"])
                allowed_agents = json.loads(policy["allowed_agent_ids_json"])
                allowed_data_classes = json.loads(policy["allowed_data_classes_json"])
            except (TypeError, ValueError):
                raise ProviderDispatchPolicyError("The provider policy allowlists are invalid.") from None
            if (
                row["model_name"] not in allowed_models
                or row["agent_id"] not in allowed_agents
                or row["data_classification"] not in allowed_data_classes
                or row["requested_input_tokens"] > policy["max_input_tokens_per_call"]
                or row["requested_output_tokens"] > policy["max_output_tokens_per_call"]
            ):
                raise ProviderDispatchPolicyError("The current provider policy no longer permits this request.")
            target = f"{row['provider_name']}:{row['model_name']}"
            expected_payload = {
                "provider_name": row["provider_name"],
                "model_name": row["model_name"],
                "agent_id": row["agent_id"],
                "run_id": row["run_id"],
                "correlation_id": row["correlation_id"],
                "agent_registry_version": row["agent_registry_version"],
                "agent_role": row["agent_role"],
                "adapter_version": row["adapter_version"],
                "source_branch": row["source_branch"],
                "source_sha": row["source_sha"],
                "task_contract_sha256": row["task_contract_sha256"],
                "model_input_sha256": row["model_input_sha256"],
                "data_classification": row["data_classification"],
                "provider_sharing_consent": True,
                "requested_input_tokens": row["requested_input_tokens"],
                "requested_output_tokens": row["requested_output_tokens"],
                "estimated_cost_vnd_minor": row["estimated_cost_vnd_minor"],
                "policy_version": row["policy_version"],
            }
            fingerprint = request_fingerprint(expected_payload)
            grant = conn.execute(
                "SELECT * FROM approval_grants WHERE approval_id=?",
                (row["approval_id"],),
            ).fetchone()
            try:
                expiry = datetime.fromisoformat(grant["expires_at"]) if grant is not None else None
            except (TypeError, ValueError):
                expiry = None
            if (
                grant is None
                or grant["status"] != "active"
                or grant["action"] != "call_ai_provider"
                or grant["action_class"] != "financial"
                or grant["target"] != target
                or grant["request_hash"] != fingerprint
                or grant["max_uses"] != 1
                or grant["use_count"] != 1
                or grant["max_amount_minor"] is None
                or grant["max_amount_minor"] < row["estimated_cost_vnd_minor"]
                or grant["currency"] != "VND"
                or expiry is None
                or expiry.tzinfo is None
                or expiry.astimezone(timezone.utc) <= now_dt
            ):
                raise ProviderDispatchPolicyError("The one-shot owner approval is no longer valid.")
            budget = conn.execute(
                "SELECT * FROM budget_reservations WHERE reservation_id=?",
                (row["budget_reservation_id"],),
            ).fetchone()
            if (
                budget is None
                or budget["idempotency_key"] != row["approval_budget_key"]
                or budget["approval_id"] != row["approval_id"]
                or budget["status"] != "reserved"
                or budget["action"] != "call_ai_provider"
                or budget["action_class"] != "financial"
                or budget["target"] != target
                or budget["request_hash"] != fingerprint
                or budget["scope"] != f"provider_{row['provider_name']}"
                or budget["amount_minor"] != row["estimated_cost_vnd_minor"]
                or budget["currency"] != "VND"
            ):
                raise ProviderDispatchPolicyError("The VND reservation is no longer valid for provider dispatch.")
            changed = conn.execute(
                """
                UPDATE provider_dispatch_reservations
                SET provider_attempt_started=1, provider_attempt_started_at=?
                WHERE reservation_id=? AND status='reserved'
                  AND credential_issued=1 AND provider_attempt_started=0
                """,
                (now, reservation_id),
            ).rowcount
            if changed != 1:
                raise ProviderDispatchPolicyError("The single provider attempt was concurrently consumed.")
            self._append_event(
                conn,
                provider_name=row["provider_name"],
                event_type="provider_attempt_started",
                actor=actor,
                details={
                    "reservation_id": reservation_id,
                    "run_id": row["run_id"],
                    "agent_id": row["agent_id"],
                    "model_name": row["model_name"],
                    "network_request_started": False,
                },
                created_at=now,
            )
            updated = conn.execute(
                "SELECT * FROM provider_dispatch_reservations WHERE reservation_id=?",
                (reservation_id,),
            ).fetchone()
            conn.commit()
        result = self._reservation_from_row(updated)
        assert result is not None
        return result

    def record_provider_response(
        self,
        reservation_id: str,
        *,
        response_id: str,
        input_tokens: int,
        output_tokens: int,
        actor: str,
        cached_input_tokens: int = 0,
        cache_write_30m_tokens: int = 0,
        cache_write_12h_tokens: int = 0,
    ) -> dict[str, Any]:
        """Persist only immutable provider receipt metadata; never persist raw output here."""
        if not isinstance(reservation_id, str) or not _RUN_ID.fullmatch(reservation_id):
            raise ProviderDispatchPolicyError("reservation_id must be a canonical lowercase UUID.")
        if not isinstance(response_id, str) or not re.fullmatch(r"^[A-Za-z0-9][A-Za-z0-9_-]{7,199}$", response_id):
            raise ProviderDispatchPolicyError("The provider response ID is invalid.")
        input_count = _integer(input_tokens, "input_tokens", minimum=0, maximum=_MAX_INPUT_TOKENS)
        output_count = _integer(output_tokens, "output_tokens", minimum=0, maximum=_MAX_OUTPUT_TOKENS)
        cached_count = _integer(cached_input_tokens, "cached_input_tokens", minimum=0, maximum=_MAX_INPUT_TOKENS)
        write_30m_count = _integer(cache_write_30m_tokens, "cache_write_30m_tokens", minimum=0, maximum=_MAX_INPUT_TOKENS)
        write_12h_count = _integer(cache_write_12h_tokens, "cache_write_12h_tokens", minimum=0, maximum=_MAX_INPUT_TOKENS)
        if cached_count + write_30m_count + write_12h_count > input_count:
            raise ProviderDispatchPolicyError("Cached and cache-write input token counts exceed total input tokens.")
        if not isinstance(actor, str) or not _ACTOR.fullmatch(actor):
            raise ProviderDispatchPolicyError("actor must be a validated audit identifier.")
        now = _now()
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT * FROM provider_dispatch_reservations WHERE reservation_id=?",
                (reservation_id,),
            ).fetchone()
            if row is None:
                raise ProviderDispatchPolicyError("Provider dispatch reservation was not found.")
            if (
                row["status"] != "reserved"
                or not bool(row["provider_attempt_started"])
                or row["agent_id"] != actor
            ):
                raise ProviderDispatchPolicyError("No active provider attempt can accept this response receipt.")
            if input_count > row["requested_input_tokens"] or output_count > row["requested_output_tokens"]:
                raise ProviderDispatchPolicyError("Provider usage exceeded the approved token ceilings.")
            if row["provider_response_id"] is not None:
                if (
                    row["provider_response_id"] == response_id
                    and row["provider_usage_input_tokens"] == input_count
                    and row["provider_usage_output_tokens"] == output_count
                    and row["provider_usage_cached_input_tokens"] == cached_count
                    and row["provider_usage_cache_write_30m_tokens"] == write_30m_count
                    and row["provider_usage_cache_write_12h_tokens"] == write_12h_count
                ):
                    conn.commit()
                    result = self._reservation_from_row(row)
                    assert result is not None
                    return result
                raise ProviderDispatchPolicyError("A provider response receipt cannot be replaced.")
            changed = conn.execute(
                """
                UPDATE provider_dispatch_reservations
                SET provider_response_id=?, provider_usage_input_tokens=?,
                    provider_usage_output_tokens=?, provider_usage_cached_input_tokens=?,
                    provider_usage_cache_write_30m_tokens=?, provider_usage_cache_write_12h_tokens=?,
                    updated_at=?
                WHERE reservation_id=? AND status='reserved' AND provider_attempt_started=1
                  AND provider_response_id IS NULL
                """,
                (response_id, input_count, output_count, cached_count, write_30m_count, write_12h_count, now, reservation_id),
            ).rowcount
            if changed != 1:
                raise ProviderDispatchPolicyError("The provider response receipt was concurrently recorded.")
            self._append_event(
                conn,
                provider_name=row["provider_name"],
                event_type="provider_response_received",
                actor=actor,
                details={
                    "reservation_id": reservation_id,
                    "response_id": response_id,
                    "input_tokens": input_count,
                    "output_tokens": output_count,
                    "cached_input_tokens": cached_count,
                    "cache_write_30m_tokens": write_30m_count,
                    "cache_write_12h_tokens": write_12h_count,
                    "cost_settled": False,
                },
                created_at=now,
            )
            updated = conn.execute(
                "SELECT * FROM provider_dispatch_reservations WHERE reservation_id=?",
                (reservation_id,),
            ).fetchone()
            conn.commit()
        result = self._reservation_from_row(updated)
        assert result is not None
        return result

    def get_reservation(self, reservation_id: str) -> dict[str, Any] | None:
        if not isinstance(reservation_id, str) or not reservation_id:
            raise ProviderDispatchPolicyError("reservation_id is required.")
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM provider_dispatch_reservations WHERE reservation_id=?",
                (reservation_id,),
            ).fetchone()
        return self._reservation_from_row(row)

    def get_reservation_by_key(self, idempotency_key: str) -> dict[str, Any] | None:
        if not isinstance(idempotency_key, str) or not _IDEMPOTENCY.fullmatch(idempotency_key):
            raise ProviderDispatchPolicyError("idempotency_key must contain 1-128 safe characters.")
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM provider_dispatch_reservations WHERE idempotency_key=?",
                (idempotency_key,),
            ).fetchone()
        return self._reservation_from_row(row)

    def mark_dispatch_uncertain(
        self,
        reservation_id: str,
        *,
        approval_executor: ApprovalExecutor,
        actor: str,
        reason_code: str,
    ) -> dict[str, Any]:
        """Keep a matching linked VND reservation held after an ambiguous provider response."""
        if not isinstance(approval_executor, ApprovalExecutor):
            raise TypeError("approval_executor must be an ApprovalExecutor.")
        if not isinstance(actor, str) or not _ACTOR.fullmatch(actor):
            raise ProviderDispatchPolicyError("actor must be a validated audit identifier.")
        if not isinstance(reason_code, str) or not re.fullmatch(r"^[a-z][a-z0-9_]{0,63}$", reason_code):
            raise ProviderDispatchPolicyError("reason_code must be a safe machine identifier.")
        reservation = self.get_reservation(reservation_id)
        if reservation is None:
            raise ProviderDispatchPolicyError("Provider dispatch reservation was not found.")
        budget = approval_executor.get_reservation_by_key(reservation["approval_budget_key"])
        if (
            not self._budget_matches_reservation(budget, reservation)
            or budget.reservation_id != reservation["budget_reservation_id"]
            or budget.status != "reserved"
        ):
            raise ProviderDispatchPolicyError(
                "The linked VND budget reservation does not match or is not held."
            )
        now = _now()
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT * FROM provider_dispatch_reservations WHERE reservation_id=?",
                (reservation_id,),
            ).fetchone()
            if row is None:
                raise ProviderDispatchPolicyError("Provider dispatch reservation was not found.")
            if row["status"] == "uncertain":
                conn.commit()
                result = self._reservation_from_row(row)
                assert result is not None
                return result
            if row["status"] != "reserved":
                raise ProviderDispatchPolicyError("Only a reserved dispatch can be marked uncertain.")
            conn.execute(
                """
                UPDATE provider_dispatch_reservations
                SET status='uncertain', updated_at=? WHERE reservation_id=?
                """,
                (now, reservation_id),
            )
            self._append_event(
                conn,
                provider_name=row["provider_name"],
                event_type="dispatch_outcome_uncertain",
                actor=actor,
                details={"reservation_id": reservation_id, "reason_code": reason_code},
                created_at=now,
            )
            updated = conn.execute(
                "SELECT * FROM provider_dispatch_reservations WHERE reservation_id=?",
                (reservation_id,),
            ).fetchone()
            conn.commit()
        result = self._reservation_from_row(updated)
        assert result is not None
        return result

    def settle_dispatch(
        self,
        reservation_id: str,
        *,
        approval_executor: ApprovalExecutor,
        actual_input_tokens: int,
        actual_output_tokens: int,
        actual_cost_vnd_minor: int,
        actor: str,
    ) -> dict[str, Any]:
        """Settle a known provider outcome against its VND reservation and token ceiling."""
        if not isinstance(approval_executor, ApprovalExecutor):
            raise TypeError("approval_executor must be an ApprovalExecutor.")
        if not isinstance(actor, str) or not _ACTOR.fullmatch(actor):
            raise ProviderDispatchPolicyError("actor must be a validated audit identifier.")
        actual_input = _integer(
            actual_input_tokens, "actual_input_tokens", minimum=0, maximum=_MAX_INPUT_TOKENS
        )
        actual_output = _integer(
            actual_output_tokens, "actual_output_tokens", minimum=0, maximum=_MAX_OUTPUT_TOKENS
        )
        actual_cost = _integer(
            actual_cost_vnd_minor, "actual_cost_vnd_minor", minimum=0, maximum=10**15
        )
        reservation = self.get_reservation(reservation_id)
        if reservation is None:
            raise ProviderDispatchPolicyError("Provider dispatch reservation was not found.")
        budget = approval_executor.get_reservation_by_key(reservation["approval_budget_key"])
        if (
            not self._budget_matches_reservation(budget, reservation)
            or budget.reservation_id != reservation["budget_reservation_id"]
            or budget.status not in {"reserved", "committed"}
        ):
            raise ProviderDispatchPolicyError(
                "The linked VND budget reservation does not match or is not settleable."
            )
        if reservation["status"] == "settled":
            same = (
                reservation["actual_input_tokens"] == actual_input
                and reservation["actual_output_tokens"] == actual_output
                and reservation["actual_cost_vnd_minor"] == actual_cost
            )
            if (
                not same
                or budget.status != "committed"
                or budget.actual_amount_minor != actual_cost
            ):
                raise ProviderDispatchPolicyError("A settled dispatch cannot be reconciled differently.")
            return reservation
        if reservation["status"] not in {"reserved", "uncertain"}:
            raise ProviderDispatchPolicyError("Only a reserved or uncertain dispatch can be settled.")
        if actual_input > reservation["requested_input_tokens"]:
            raise ProviderDispatchPolicyError("Actual input tokens exceed the reserved token ceiling.")
        if actual_output > reservation["requested_output_tokens"]:
            raise ProviderDispatchPolicyError("Actual output tokens exceed the reserved token ceiling.")
        if actual_cost > reservation["estimated_cost_vnd_minor"]:
            raise ProviderDispatchPolicyError("Actual VND cost exceeds the reserved amount.")
        if reservation.get("provider_attempt_started") and reservation.get("provider_response_id") is None:
            raise ProviderDispatchPolicyError(
                "An attempted provider call cannot be settled without a confirmed immutable response receipt."
            )
        if reservation.get("provider_response_id") is not None and (
            reservation.get("provider_usage_input_tokens") != actual_input
            or reservation.get("provider_usage_output_tokens") != actual_output
        ):
            raise ProviderDispatchPolicyError(
                "Settlement token usage must exactly match the immutable provider response receipt."
            )

        budget = approval_executor.settle(
            reservation["budget_reservation_id"],
            actual_amount_minor=actual_cost,
            actor=actor,
        )
        now = _now()
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """
                UPDATE provider_dispatch_reservations
                SET status='settled', actual_input_tokens=?, actual_output_tokens=?,
                    actual_cost_vnd_minor=?, updated_at=?
                WHERE reservation_id=? AND status IN ('reserved', 'uncertain')
                """,
                (actual_input, actual_output, actual_cost, now, reservation_id),
            )
            self._append_event(
                conn,
                provider_name=reservation["provider_name"],
                event_type="dispatch_budget_settled",
                actor=actor,
                details={
                    "reservation_id": reservation_id,
                    "budget_reservation_id": budget.reservation_id,
                    "actual_input_tokens": actual_input,
                    "actual_output_tokens": actual_output,
                    "actual_cost_vnd_minor": actual_cost,
                    "currency": "VND",
                },
                created_at=now,
            )
            updated = conn.execute(
                "SELECT * FROM provider_dispatch_reservations WHERE reservation_id=?",
                (reservation_id,),
            ).fetchone()
            conn.commit()
        result = self._reservation_from_row(updated)
        assert result is not None
        return result

    def release_dispatch(
        self,
        reservation_id: str,
        *,
        approval_executor: ApprovalExecutor,
        confirmed_not_sent: bool,
        reason_code: str,
        actor: str,
    ) -> dict[str, Any]:
        """Release only when the provider call is known not to have been sent."""
        if not isinstance(approval_executor, ApprovalExecutor):
            raise TypeError("approval_executor must be an ApprovalExecutor.")
        if confirmed_not_sent is not True:
            raise ProviderDispatchPolicyError(
                "An uncertain provider call cannot be released without confirmation that no request was sent."
            )
        if not isinstance(reason_code, str) or not re.fullmatch(r"^[a-z][a-z0-9_]{0,63}$", reason_code):
            raise ProviderDispatchPolicyError("reason_code must be a safe machine identifier.")
        if not isinstance(actor, str) or not _ACTOR.fullmatch(actor):
            raise ProviderDispatchPolicyError("actor must be a validated audit identifier.")
        reservation = self.get_reservation(reservation_id)
        if reservation is None:
            raise ProviderDispatchPolicyError("Provider dispatch reservation was not found.")
        budget = approval_executor.get_reservation_by_key(reservation["approval_budget_key"])
        if (
            not self._budget_matches_reservation(budget, reservation)
            or budget.reservation_id != reservation["budget_reservation_id"]
        ):
            raise ProviderDispatchPolicyError("Linked VND budget reservation identity does not match.")
        if reservation["status"] == "released":
            if budget.status != "released":
                raise ProviderDispatchPolicyError("Released provider reservation has a non-released VND budget.")
            return reservation
        if reservation["status"] not in {"reserved", "uncertain"}:
            raise ProviderDispatchPolicyError("Only a reserved or uncertain dispatch can be released.")
        if reservation.get("provider_response_id") is not None:
            raise ProviderDispatchPolicyError(
                "A reservation with a confirmed provider response receipt cannot be released as not sent."
            )
        if budget.status not in {"reserved", "released"}:
            raise ProviderDispatchPolicyError("The VND budget reservation is not releasable; reconcile its state.")
        if budget.status == "reserved":
            approval_executor.release(
                reservation["budget_reservation_id"],
                reason_code=reason_code,
                actor=actor,
            )
        elif budget.status != "released":
            raise ProviderDispatchPolicyError(
                "The VND budget reservation is not releasable; reconcile its state before proceeding."
            )
        now = _now()
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """
                UPDATE provider_dispatch_reservations
                SET status='released', updated_at=? WHERE reservation_id=?
                """,
                (now, reservation_id),
            )
            self._append_event(
                conn,
                provider_name=reservation["provider_name"],
                event_type="dispatch_budget_released",
                actor=actor,
                details={
                    "reservation_id": reservation_id,
                    "reason_code": reason_code,
                    "confirmed_not_sent": True,
                },
                created_at=now,
            )
            updated = conn.execute(
                "SELECT * FROM provider_dispatch_reservations WHERE reservation_id=?",
                (reservation_id,),
            ).fetchone()
            conn.commit()
        result = self._reservation_from_row(updated)
        assert result is not None
        return result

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

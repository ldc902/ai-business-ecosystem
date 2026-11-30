from __future__ import annotations
import hashlib
import json
import re
import sqlite3
import uuid
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from .contracts import TokenUsage, openai_client_request_id
from .deepseek_pricing import classify_deepseek_pricing_period
from ..operational_controls import spend_execution_allows
from .spend import ProviderSpendPaused, SpendReservation
_PROVIDER = re.compile('^[a-z][a-z0-9_-]{0,63}$')
_MODEL = re.compile('^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$')
_TASK = re.compile('^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$')
_PROJECT = re.compile('^[a-z][a-z0-9_-]{1,63}$')
_KEY = re.compile('^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$')
_SHA_REFERENCE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/#-]{7,255}$")
_PROVIDER_REQUEST_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,255}$")
_REASON_CODE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_MICRO_USD_PER_MILLION = 1000000
_MAX_RATE = 10 ** 15
_MAX_LIMIT = 10 ** 15
_MAX_PROMPT_BYTES = 100000
_PROMPT_OVERHEAD_TOKENS = 256
_OFFICIAL_PRICING_DOMAINS = {
    "openai": ("openai.com",),
    "anthropic": ("anthropic.com", "claude.com"),
    "google": ("google.com", "google.dev"),
    "gemini": ("google.com", "google.dev"),
    "google_gemini": ("google.com", "google.dev"),
    "deepseek": ("deepseek.com",),
    "groq": ("groq.com",),
}

# Groq documents a 50% prompt-cache price discount only for these exact model IDs.
# Unknown/future models fail closed until the official eligibility list is reviewed.
_GROQ_PROMPT_CACHE_DISCOUNT_MODELS = frozenset({
    "openai/gpt-oss-20b",
    "openai/gpt-oss-120b",
    "openai/gpt-oss-safeguard-20b",
})

def _groq_cached_rate_error(
    provider: str,
    model: str,
    input_rate: int,
    cached_input_rate: int,
) -> str | None:
    """Return a fail-closed validation error for an unsupported Groq cache discount."""
    if provider != "groq" or cached_input_rate >= input_rate:
        return None
    if model not in _GROQ_PROMPT_CACHE_DISCOUNT_MODELS:
        return (
            "Groq cached-input discounts are restricted to the currently documented "
            "GPT-OSS cache-enabled model IDs."
        )
    expected_cached_rate = (input_rate + 1) // 2
    if cached_input_rate != expected_cached_rate:
        return "Groq cached-input rate must equal the documented 50% discount rate."
    return None

class ProviderSpendError(RuntimeError):
    """Base class for fail-closed provider spend governance errors."""

class RateCardUnavailable(ProviderSpendError):
    pass

class SpendLimitMissing(ProviderSpendError):
    pass

class ProviderBudgetExceeded(ProviderSpendError):
    pass

class SpendReservationConflict(ProviderSpendError):
    pass

class SpendReservationNotFound(ProviderSpendError):
    pass

class SpendReservationStateError(ProviderSpendError):
    pass

@dataclass(frozen=True)
class RateCard:
    rate_card_id: str
    provider: str
    model: str
    version: int
    input_micro_usd_per_million: int
    cached_input_micro_usd_per_million: int
    cache_write_micro_usd_per_million: int
    cache_write_30m_micro_usd_per_million: int
    cache_write_12h_micro_usd_per_million: int
    output_micro_usd_per_million: int
    off_peak_input_micro_usd_per_million: int | None
    off_peak_cached_input_micro_usd_per_million: int | None
    off_peak_output_micro_usd_per_million: int | None
    pricing_source_url: str
    pricing_review_reference: str
    pricing_reviewed_by: str
    pricing_reviewed_at: str
    valid_from: str
    expires_at: str
    created_by: str
    created_at: str
    revoked_at: str | None = None

@dataclass(frozen=True)
class SpendBudget:
    scope_type: str
    scope_key: str
    period: str
    limit_micro_usd: int
    updated_by: str
    updated_at: str

def _now(value: datetime | None=None) -> datetime:
    instant = value or datetime.now(timezone.utc)
    if instant.tzinfo is None or instant.utcoffset() is None:
        raise ValueError('Timestamps must be timezone-aware.')
    return instant.astimezone(timezone.utc)

def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec='microseconds')

def _safe_actor(actor: str) -> str:
    if not isinstance(actor, str) or not actor.strip() or len(actor) > 128 or any((ord(char) < 32 or ord(char) == 127 for char in actor)):
        raise ValueError('actor must contain 1-128 printable characters.')
    return actor.strip()

def _nonnegative_rate(value: int, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= _MAX_RATE:
        raise ValueError(f"{name} must be an integer between zero and {_MAX_RATE}.")


def _positive_integer(value: int, name: str, maximum: int=_MAX_LIMIT) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or (not 1 <= value <= maximum):
        raise ValueError(f'{name} must be an integer between 1 and {maximum}.')

def _cost_micro_usd(tokens_and_rates: tuple[tuple[int, int], ...]) -> int:
    numerator = sum((tokens * rate for tokens, rate in tokens_and_rates))
    if numerator < 0 or numerator > 10 ** 30:
        raise ValueError('The estimated provider cost exceeds the supported range.')
    return (numerator + _MICRO_USD_PER_MILLION - 1) // _MICRO_USD_PER_MILLION

def _prompt_token_ceiling(system_prompt: str, user_prompt: str) -> int:
    try:
        byte_count = len(system_prompt.encode('utf-8')) + len(user_prompt.encode('utf-8'))
    except UnicodeEncodeError:
        raise ValueError('Prompts must be valid UTF-8 text.') from None
    if byte_count > _MAX_PROMPT_BYTES:
        raise ValueError(f'Combined prompts cannot exceed {_MAX_PROMPT_BYTES} UTF-8 bytes.')
    return byte_count + _PROMPT_OVERHEAD_TOKENS

def _validate_pricing_source(provider: str, source_url: str) -> str:
    if not isinstance(source_url, str) or len(source_url) > 2048:
        raise ValueError('pricing_source_url must be an HTTPS URL from the provider official domain.')
    try:
        parsed = urlsplit(source_url)
        port = parsed.port
    except ValueError:
        raise ValueError('pricing_source_url is malformed.') from None
    domains = _OFFICIAL_PRICING_DOMAINS.get(provider)
    host = (parsed.hostname or '').lower().rstrip('.')
    trusted = bool(domains) and any(host == domain or host.endswith('.' + domain) for domain in domains)
    if (
        parsed.scheme != 'https'
        or not trusted
        or port not in (None, 443)
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or not parsed.path.startswith('/')
    ):
        raise ValueError('pricing_source_url must be HTTPS on the provider official domain, without credentials, query, or fragment.')
    return source_url


def _usage_payload(usage: TokenUsage) -> str:
    return json.dumps(
        {
            "input_tokens": usage.input_tokens,
            "output_tokens": usage.output_tokens,
            "total_tokens": usage.total_tokens,
            "cached_input_tokens": usage.cached_input_tokens,
            "cache_write_input_tokens": usage.cache_write_input_tokens,
            "cache_write_30m_tokens": usage.cache_write_30m_tokens,
            "cache_write_12h_tokens": usage.cache_write_12h_tokens,
            "reasoning_output_tokens": usage.reasoning_output_tokens,
        },
        sort_keys=True,
        separators=(",", ":"),
    )


_RECEIPT_PRICING_FIELDS = (
    "pricing_period",
    "pricing_dispatched_at",
    "pricing_input_micro_usd_per_million",
    "pricing_cached_input_micro_usd_per_million",
    "pricing_cache_write_micro_usd_per_million",
    "pricing_cache_write_30m_micro_usd_per_million",
    "pricing_cache_write_12h_micro_usd_per_million",
    "pricing_output_micro_usd_per_million",
)
_RECEIPT_SETTLEMENT_FIELDS = (
    "task_id",
    "project_id",
    "period_day",
    "period_month",
    "reserved_cost_micro_usd",
    "input_token_ceiling",
    "output_token_ceiling",
)


def _pricing_snapshot_payload(row: sqlite3.Row) -> str:
    snapshot = {"rate_card_id": row["rate_card_id"]}
    snapshot.update({name: row[name] for name in _RECEIPT_PRICING_FIELDS})
    snapshot.update({name: row[name] for name in _RECEIPT_SETTLEMENT_FIELDS})
    return json.dumps(snapshot, sort_keys=True, separators=(",", ":"))


def _normalize_provider_request_id(value: Any) -> str | None:
    """Keep a bounded opaque ID; never persist arbitrary provider response data."""
    if not isinstance(value, str) or not _PROVIDER_REQUEST_ID.fullmatch(value):
        return None
    return value


def _usage_receipt_digest(
    reservation_id: str,
    provider: str,
    model: str,
    idempotency_key: str,
    usage_json: str,
    pricing_snapshot_json: str,
    provider_request_id: str | None = None,
) -> str:
    payload = {
        "reservation_id": reservation_id,
        "provider": provider,
        "model": model,
        "idempotency_key": idempotency_key,
        "usage_json": usage_json,
        "pricing_snapshot_json": pricing_snapshot_json,
    }
    # Omitting null preserves the exact digest format of receipts created before this field.
    if provider_request_id is not None:
        payload["provider_request_id"] = provider_request_id
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _provider_evidence_digest(
    evidence_id: str,
    reservation_id: str,
    provider: str,
    model: str,
    evidence_source: str,
    disposition: str,
    evidence_reference: str,
    provider_request_id: str | None,
    usage_json: str | None,
    checked_at: str,
    recorded_by: str,
    recorded_at: str,
) -> str:
    payload = {
        "evidence_id": evidence_id,
        "reservation_id": reservation_id,
        "provider": provider,
        "model": model,
        "evidence_source": evidence_source,
        "disposition": disposition,
        "evidence_reference": evidence_reference,
        "provider_request_id": provider_request_id,
        "usage_json": usage_json,
        "checked_at": checked_at,
        "recorded_by": recorded_by,
        "recorded_at": recorded_at,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()

class ProviderSpendLedger:
    """SQLite ledger for immutable provider rate cards and atomic USD reservations.

    This is not an owner-authentication system. Keep ProviderSpendAdmin inside a trusted
    owner control plane; give agents only ProviderSpendExecutor. Amounts are integer USD
    micro-units. Reservations are conservative estimates, not provider-side billing caps.
    """

    def __init__(
        self,
        database_path: str,
        *,
        enforce_operational_controls: bool = False,
    ) -> None:
        if not isinstance(database_path, str) or not database_path.strip():
            raise ValueError('database_path must be a non-empty path.')
        if not isinstance(enforce_operational_controls, bool):
            raise ValueError('enforce_operational_controls must be a boolean.')
        self.database_path = str(Path(database_path).expanduser())
        self.enforce_operational_controls = enforce_operational_controls
        Path(self.database_path).resolve().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _assert_spend_execution_allowed(self, connection: sqlite3.Connection) -> None:
        if not self.enforce_operational_controls:
            return
        try:
            allowed = spend_execution_allows(connection)
        except RuntimeError:
            raise ProviderSpendPaused(
                'Operational spend control is unavailable; provider execution is blocked.'
            ) from None
        if not allowed:
            raise ProviderSpendPaused(
                'Provider spend is paused by owner operational control.'
            )

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=15.0, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute('PRAGMA foreign_keys=ON')
        connection.execute('PRAGMA busy_timeout=15000')
        return connection

    def _initialize(self) -> None:
        with closing(self._connect()) as connection:
            connection.execute('PRAGMA journal_mode=WAL')
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS provider_rate_cards (
                    rate_card_id TEXT PRIMARY KEY,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    version INTEGER NOT NULL CHECK(version >= 1),
                    input_micro_usd_per_million INTEGER NOT NULL CHECK(input_micro_usd_per_million > 0),
                    cached_input_micro_usd_per_million INTEGER NOT NULL CHECK(cached_input_micro_usd_per_million >= 0),
                    cache_write_micro_usd_per_million INTEGER NOT NULL CHECK(cache_write_micro_usd_per_million >= 0),
                    cache_write_30m_micro_usd_per_million INTEGER NOT NULL CHECK(cache_write_30m_micro_usd_per_million >= 0),
                    cache_write_12h_micro_usd_per_million INTEGER NOT NULL CHECK(cache_write_12h_micro_usd_per_million >= 0),
                    output_micro_usd_per_million INTEGER NOT NULL CHECK(output_micro_usd_per_million > 0),
                    pricing_source_url TEXT NOT NULL DEFAULT '',
                    pricing_review_reference TEXT NOT NULL DEFAULT '',
                    pricing_reviewed_by TEXT NOT NULL DEFAULT '',
                    pricing_reviewed_at TEXT NOT NULL DEFAULT '',
                    currency TEXT NOT NULL CHECK(currency = 'USD'),
                    valid_from TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    created_by TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    revoked_at TEXT,
                    UNIQUE(provider, model, version),
                    CHECK(cached_input_micro_usd_per_million <= input_micro_usd_per_million),
                    CHECK(valid_from < expires_at)
                );
                CREATE INDEX IF NOT EXISTS provider_rate_lookup_idx
                    ON provider_rate_cards(provider, model, valid_from, expires_at, revoked_at);
                CREATE TABLE IF NOT EXISTS provider_spend_limits (
                    scope_type TEXT NOT NULL CHECK(scope_type IN ('global', 'provider', 'model', 'project', 'task')),
                    scope_key TEXT NOT NULL,
                    period TEXT NOT NULL CHECK(period IN ('per_call', 'per_task', 'daily', 'monthly')),
                    limit_micro_usd INTEGER NOT NULL CHECK(limit_micro_usd > 0),
                    updated_by TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(scope_type, scope_key, period)
                );
                CREATE TABLE IF NOT EXISTS provider_spend_reservations (
                    reservation_id TEXT PRIMARY KEY,
                    idempotency_key TEXT NOT NULL UNIQUE,
                    task_id TEXT NOT NULL,
                    project_id TEXT,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    rate_card_id TEXT NOT NULL REFERENCES provider_rate_cards(rate_card_id),
                    input_token_ceiling INTEGER NOT NULL CHECK(input_token_ceiling > 0),
                    output_token_ceiling INTEGER NOT NULL CHECK(output_token_ceiling > 0),
                    reserved_cost_micro_usd INTEGER NOT NULL CHECK(reserved_cost_micro_usd > 0),
                    actual_cost_micro_usd INTEGER CHECK(actual_cost_micro_usd IS NULL OR actual_cost_micro_usd >= 0),
                    status TEXT NOT NULL CHECK(status IN ('reserved', 'committed', 'overage', 'released')),
                    usage_json TEXT,
                    reserved_at TEXT NOT NULL,
                    period_day TEXT NOT NULL,
                    period_month TEXT NOT NULL,
                    settled_at TEXT,
                    released_at TEXT,
                    release_evidence_ref TEXT,
                    dispatch_claimed_at TEXT
                );
                CREATE TABLE IF NOT EXISTS provider_spend_usage_receipts (
                    reservation_id TEXT PRIMARY KEY
                        REFERENCES provider_spend_reservations(reservation_id) ON DELETE RESTRICT,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL,
                    provider_request_id TEXT,
                    usage_json TEXT NOT NULL,
                    pricing_snapshot_json TEXT NOT NULL,
                    receipt_sha256 TEXT NOT NULL CHECK(length(receipt_sha256) = 64),
                    recorded_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS provider_spend_receipt_recorded_idx
                    ON provider_spend_usage_receipts(recorded_at);
                CREATE TRIGGER IF NOT EXISTS provider_spend_usage_receipts_no_update
                BEFORE UPDATE ON provider_spend_usage_receipts
                BEGIN
                    SELECT RAISE(ABORT, 'provider usage receipts are immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS provider_spend_usage_receipts_no_delete
                BEFORE DELETE ON provider_spend_usage_receipts
                BEGIN
                    SELECT RAISE(ABORT, 'provider usage receipts are immutable');
                END;
                CREATE TABLE IF NOT EXISTS provider_spend_external_evidence (
                    evidence_id TEXT PRIMARY KEY,
                    reservation_id TEXT NOT NULL
                        REFERENCES provider_spend_reservations(reservation_id) ON DELETE RESTRICT,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    evidence_source TEXT NOT NULL
                        CHECK(evidence_source IN (
                            'provider_console', 'provider_usage_export',
                            'provider_support_case', 'provider_invoice'
                        )),
                    disposition TEXT NOT NULL
                        CHECK(disposition IN (
                            'usage_confirmed', 'not_billed_confirmed', 'inconclusive'
                        )),
                    evidence_reference TEXT NOT NULL,
                    provider_request_id TEXT,
                    usage_json TEXT,
                    checked_at TEXT NOT NULL,
                    recorded_by TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    evidence_sha256 TEXT NOT NULL CHECK(length(evidence_sha256) = 64),
                    CHECK(
                        (disposition = 'usage_confirmed' AND usage_json IS NOT NULL)
                        OR (disposition <> 'usage_confirmed' AND usage_json IS NULL)
                    )
                );
                CREATE INDEX IF NOT EXISTS provider_spend_external_evidence_idx
                    ON provider_spend_external_evidence(reservation_id, recorded_at);
                CREATE TRIGGER IF NOT EXISTS provider_spend_external_evidence_no_update
                BEFORE UPDATE ON provider_spend_external_evidence
                BEGIN
                    SELECT RAISE(ABORT, 'provider external evidence is immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS provider_spend_external_evidence_no_delete
                BEFORE DELETE ON provider_spend_external_evidence
                BEGIN
                    SELECT RAISE(ABORT, 'provider external evidence is immutable');
                END;
                CREATE INDEX IF NOT EXISTS provider_spend_usage_idx
                    ON provider_spend_reservations(status, period_day, period_month, provider, task_id);
                CREATE TABLE IF NOT EXISTS provider_spend_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    reservation_id TEXT,
                    event_type TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TRIGGER IF NOT EXISTS provider_spend_events_no_update
                BEFORE UPDATE ON provider_spend_events
                BEGIN
                    SELECT RAISE(ABORT, 'provider spend audit events are immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS provider_spend_events_no_delete
                BEFORE DELETE ON provider_spend_events
                BEGIN
                    SELECT RAISE(ABORT, 'provider spend audit events are immutable');
                END;
            """)
            # Keep additive schema changes and safety revocations in one write
            # transaction. Otherwise a crash after ADD COLUMN but before revoking
            # legacy price cards would make the next startup believe migration finished.
            connection.execute("BEGIN IMMEDIATE")
            try:
                reservation_columns = {
                    row["name"]
                    for row in connection.execute(
                        "PRAGMA table_info(provider_spend_reservations)"
                    ).fetchall()
                }
                if "project_id" not in reservation_columns:
                    # Historical reservations remain unattributed; never guess their project.
                    connection.execute(
                        "ALTER TABLE provider_spend_reservations ADD COLUMN project_id TEXT"
                    )
                connection.execute(
                    "CREATE INDEX IF NOT EXISTS provider_spend_project_usage_idx "
                    "ON provider_spend_reservations(project_id, status, period_day, period_month)"
                )
                columns = {
                    row["name"]
                    for row in connection.execute(
                        "PRAGMA table_info(provider_rate_cards)"
                    ).fetchall()
                }
                required_rate_columns = (
                    "pricing_source_url",
                    "pricing_review_reference",
                    "pricing_reviewed_by",
                    "pricing_reviewed_at",
                    "cache_write_micro_usd_per_million",
                    "cache_write_30m_micro_usd_per_million",
                    "cache_write_12h_micro_usd_per_million",
                )
                missing_rate_columns = [
                    column for column in required_rate_columns if column not in columns
                ]
                for column in missing_rate_columns:
                    if column.startswith("cache_write_"):
                        connection.execute(
                            f"ALTER TABLE provider_rate_cards ADD COLUMN {column} "
                            "INTEGER NOT NULL DEFAULT 1"
                        )
                    else:
                        connection.execute(
                            f"ALTER TABLE provider_rate_cards ADD COLUMN {column} "
                            "TEXT NOT NULL DEFAULT ''"
                        )
                if missing_rate_columns:
                    # A card priced under the previous schema cannot authorize a live
                    # call after cache-write TTL accounting changes. Require owner review.
                    timestamp = _iso(_now())
                    legacy = connection.execute(
                        "SELECT rate_card_id FROM provider_rate_cards WHERE revoked_at IS NULL"
                    ).fetchall()
                    connection.execute(
                        "UPDATE provider_rate_cards SET revoked_at=? WHERE revoked_at IS NULL",
                        (timestamp,),
                    )
                    for row in legacy:
                        self._event(
                            connection,
                            None,
                            "rate_card_revoked_schema_upgrade",
                            "system_migration",
                            {
                                "rate_card_id": row["rate_card_id"],
                                "reason": "cache_write_ttl_pricing_schema_changed",
                            },
                            timestamp,
                        )
                receipt_columns = {
                    row["name"]
                    for row in connection.execute(
                        "PRAGMA table_info(provider_spend_usage_receipts)"
                    ).fetchall()
                }
                if not receipt_columns:
                    raise ProviderSpendError(
                        "The durable provider usage receipt table is missing during spend migration."
                    )
                if "provider_request_id" not in receipt_columns:
                    connection.execute(
                        "ALTER TABLE provider_spend_usage_receipts ADD COLUMN provider_request_id TEXT"
                    )
                connection.commit()
            except Exception:
                if connection.in_transaction:
                    connection.rollback()
                raise

            self._rebuild_zero_cache_write_rate_schema(connection)
            self._ensure_deepseek_pricing_schema(connection)
            self._ensure_model_budget_scope(connection)
            self._ensure_project_budget_scope(connection)
            self._ensure_rate_card_immutability(connection)

    @staticmethod
    def _ensure_rate_card_immutability(connection: sqlite3.Connection) -> None:
        """Protect every current rate-card column; allow one-way revocation only.

        SQLite does not rewrite an existing trigger when ALTER TABLE adds a column.
        Verify the installed trigger against the live table schema and atomically
        recreate it when a later migration adds another price/provenance field.
        """
        connection.execute("BEGIN IMMEDIATE")
        try:
            columns = {
                row["name"]
                for row in connection.execute(
                    "PRAGMA table_info(provider_rate_cards)"
                ).fetchall()
            }
            if "revoked_at" not in columns:
                raise ProviderSpendError(
                    "provider_rate_cards is missing its revocation column."
                )
            immutable_columns = sorted(columns - {"revoked_at"})
            required_checks = [
                f"new.{column.lower()} is old.{column.lower()}"
                for column in immutable_columns
            ]
            trigger_row = connection.execute(
                "SELECT sql FROM sqlite_master "
                "WHERE type='trigger' AND name='provider_rate_cards_immutable'"
            ).fetchone()
            installed_sql = (trigger_row["sql"] or "").lower() if trigger_row else ""
            revocation_markers = (
                "new.revoked_at is old.revoked_at",
                "old.revoked_at is null and new.revoked_at is not null",
            )
            trigger_matches_schema = (
                trigger_row is not None
                and all(check in installed_sql for check in required_checks)
                and all(marker in installed_sql for marker in revocation_markers)
            )
            if not trigger_matches_schema:
                immutable_columns_sql = " AND ".join(
                    f"NEW.{column} IS OLD.{column}"
                    for column in immutable_columns
                )
                connection.execute(
                    "DROP TRIGGER IF EXISTS provider_rate_cards_immutable"
                )
                connection.execute(
                    f"""
                    CREATE TRIGGER provider_rate_cards_immutable
                    BEFORE UPDATE ON provider_rate_cards
                    WHEN NOT (({immutable_columns_sql}) AND
                        (NEW.revoked_at IS OLD.revoked_at OR
                         (OLD.revoked_at IS NULL AND NEW.revoked_at IS NOT NULL)))
                    BEGIN
                        SELECT RAISE(
                            ABORT,
                            'provider rate cards are immutable except one-way revocation'
                        );
                    END
                    """
                )
            connection.execute(
                """
                CREATE TRIGGER IF NOT EXISTS provider_rate_cards_no_delete
                BEFORE DELETE ON provider_rate_cards
                BEGIN
                    SELECT RAISE(ABORT, 'provider rate cards are immutable');
                END
                """
            )
            connection.commit()
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise

    @staticmethod
    def _ensure_deepseek_pricing_schema(connection: sqlite3.Connection) -> None:
        """Add time-tier rate fields and immutable dispatch-price snapshots."""
        connection.execute("BEGIN IMMEDIATE")
        try:
            rate_columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(provider_rate_cards)").fetchall()
            }
            for column in (
                "off_peak_input_micro_usd_per_million",
                "off_peak_cached_input_micro_usd_per_million",
                "off_peak_output_micro_usd_per_million",
            ):
                if column not in rate_columns:
                    connection.execute(f"ALTER TABLE provider_rate_cards ADD COLUMN {column} INTEGER")
    
            reservation_definitions = {
                "pricing_period": "TEXT NOT NULL DEFAULT 'static'",
                "pricing_dispatched_at": "TEXT",
                "dispatch_claimed_at": "TEXT",
                "pricing_input_micro_usd_per_million": "INTEGER NOT NULL DEFAULT 0",
                "pricing_cached_input_micro_usd_per_million": "INTEGER NOT NULL DEFAULT 0",
                "pricing_cache_write_micro_usd_per_million": "INTEGER NOT NULL DEFAULT 0",
                "pricing_cache_write_30m_micro_usd_per_million": "INTEGER NOT NULL DEFAULT 0",
                "pricing_cache_write_12h_micro_usd_per_million": "INTEGER NOT NULL DEFAULT 0",
                "pricing_output_micro_usd_per_million": "INTEGER NOT NULL DEFAULT 0",
            }
            reservation_columns = {
                row["name"]
                for row in connection.execute(
                    "PRAGMA table_info(provider_spend_reservations)"
                ).fetchall()
            }
            dispatch_claim_column_added = "dispatch_claimed_at" not in reservation_columns
            for column, definition in reservation_definitions.items():
                if column not in reservation_columns:
                    connection.execute(
                        f"ALTER TABLE provider_spend_reservations ADD COLUMN {column} {definition}"
                    )
    
            # Existing reservations represent calls already dispatched under their original
            # static rate card. Backfill their exact old prices and mark them as legacy/static.
            # New DeepSeek reservations have a null dispatch timestamp until mark_dispatched().
            connection.execute(
                """
                UPDATE provider_spend_reservations
                SET pricing_period='static',
                    pricing_dispatched_at=COALESCE(pricing_dispatched_at, reserved_at),
                    pricing_input_micro_usd_per_million=(
                        SELECT input_micro_usd_per_million FROM provider_rate_cards
                        WHERE rate_card_id=provider_spend_reservations.rate_card_id
                    ),
                    pricing_cached_input_micro_usd_per_million=(
                        SELECT cached_input_micro_usd_per_million FROM provider_rate_cards
                        WHERE rate_card_id=provider_spend_reservations.rate_card_id
                    ),
                    pricing_cache_write_micro_usd_per_million=(
                        SELECT cache_write_micro_usd_per_million FROM provider_rate_cards
                        WHERE rate_card_id=provider_spend_reservations.rate_card_id
                    ),
                    pricing_cache_write_30m_micro_usd_per_million=(
                        SELECT cache_write_30m_micro_usd_per_million FROM provider_rate_cards
                        WHERE rate_card_id=provider_spend_reservations.rate_card_id
                    ),
                    pricing_cache_write_12h_micro_usd_per_million=(
                        SELECT cache_write_12h_micro_usd_per_million FROM provider_rate_cards
                        WHERE rate_card_id=provider_spend_reservations.rate_card_id
                    ),
                    pricing_output_micro_usd_per_million=(
                        SELECT output_micro_usd_per_million FROM provider_rate_cards
                        WHERE rate_card_id=provider_spend_reservations.rate_card_id
                    )
                WHERE pricing_input_micro_usd_per_million=0
                """
            )

            # A legacy unresolved reservation may already have crossed the network
            # boundary before this column existed. We cannot prove it was unsent, so
            # claim it conservatively and require owner reconciliation rather than
            # risking an accidental duplicate provider call after an upgrade.
            if dispatch_claim_column_added:
                legacy_unresolved = connection.execute(
                    """
                    SELECT reservation_id, provider, pricing_dispatched_at, reserved_at
                    FROM provider_spend_reservations
                    WHERE status='reserved' AND dispatch_claimed_at IS NULL
                    """
                ).fetchall()
                connection.execute(
                    """
                    UPDATE provider_spend_reservations
                    SET dispatch_claimed_at=COALESCE(
                        dispatch_claimed_at, pricing_dispatched_at, reserved_at
                    )
                    WHERE status IN ('reserved', 'committed', 'overage')
                      AND dispatch_claimed_at IS NULL
                    """
                )
                for legacy_row in legacy_unresolved:
                    ProviderSpendLedger._event(
                        connection,
                        legacy_row["reservation_id"],
                        "reservation_dispatch_claim_backfilled",
                        "system_migration",
                        {
                            "reason": "legacy_dispatch_state_unknown",
                            "provider": legacy_row["provider"],
                        },
                        _iso(_now()),
                    )
            connection.commit()
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise

    @staticmethod
    def _ensure_model_budget_scope(connection: sqlite3.Connection) -> None:
        """Add model-specific daily/monthly budgets while preserving existing limit rows.

        SQLite cannot extend a CHECK constraint in place. Rebuild only the small limits
        table under a write lock; the migration is transactional and copies all prior
        global, provider, and task limits unchanged.
        """
        connection.execute("BEGIN IMMEDIATE")
        try:
            row = connection.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name='provider_spend_limits'"
            ).fetchone()
            if row is None:
                raise RuntimeError("provider_spend_limits table is missing during migration.")
            schema_sql = " ".join((row["sql"] or "").lower().split())
            if "'model'" in schema_sql:
                connection.commit()
                return

            connection.execute(
                "ALTER TABLE provider_spend_limits RENAME TO provider_spend_limits_legacy"
            )
            connection.execute(
                """
                CREATE TABLE provider_spend_limits (
                    scope_type TEXT NOT NULL
                        CHECK(scope_type IN ('global', 'provider', 'model', 'project', 'task')),
                    scope_key TEXT NOT NULL,
                    period TEXT NOT NULL
                        CHECK(period IN ('per_call', 'per_task', 'daily', 'monthly')),
                    limit_micro_usd INTEGER NOT NULL CHECK(limit_micro_usd > 0),
                    updated_by TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(scope_type, scope_key, period)
                )
                """
            )
            connection.execute(
                """
                INSERT INTO provider_spend_limits(
                    scope_type, scope_key, period, limit_micro_usd, updated_by, updated_at
                )
                SELECT scope_type, scope_key, period, limit_micro_usd, updated_by, updated_at
                FROM provider_spend_limits_legacy
                """
            )
            connection.execute("DROP TABLE provider_spend_limits_legacy")
            connection.commit()
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise

    @staticmethod
    def _ensure_project_budget_scope(connection: sqlite3.Connection) -> None:
        """Add project-wide budgets while preserving all existing limit rows.

        Historical reservations remain unattributed (project_id=NULL); migration never
        guesses which project should own spend that predates project-aware routing.
        """
        connection.execute("BEGIN IMMEDIATE")
        try:
            row = connection.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name='provider_spend_limits'"
            ).fetchone()
            if row is None:
                raise RuntimeError("provider_spend_limits table is missing during migration.")
            schema_sql = " ".join((row["sql"] or "").lower().split())
            if "'project'" in schema_sql:
                connection.commit()
                return

            connection.execute(
                "ALTER TABLE provider_spend_limits RENAME TO provider_spend_limits_legacy"
            )
            connection.execute(
                """
                CREATE TABLE provider_spend_limits (
                    scope_type TEXT NOT NULL
                        CHECK(scope_type IN ('global', 'provider', 'model', 'project', 'task')),
                    scope_key TEXT NOT NULL,
                    period TEXT NOT NULL
                        CHECK(period IN ('per_call', 'per_task', 'daily', 'monthly')),
                    limit_micro_usd INTEGER NOT NULL CHECK(limit_micro_usd > 0),
                    updated_by TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(scope_type, scope_key, period)
                )
                """
            )
            connection.execute(
                """
                INSERT INTO provider_spend_limits(
                    scope_type, scope_key, period, limit_micro_usd, updated_by, updated_at
                )
                SELECT scope_type, scope_key, period, limit_micro_usd, updated_by, updated_at
                FROM provider_spend_limits_legacy
                """
            )
            connection.execute("DROP TABLE provider_spend_limits_legacy")
            connection.commit()
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise

    @staticmethod
    def _rebuild_zero_cache_write_rate_schema(connection: sqlite3.Connection) -> None:
        """Rebuild spend tables for zero-priced cache writes without orphaning receipts."""
        # Receipt rows reference reservations, and reservations reference rate cards.
        # Rename/rebuild all three tables under one write lock so SQLite never leaves the
        # durable receipt FK pointing at a dropped *_legacy table.
        connection.execute("PRAGMA foreign_keys=OFF")
        try:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name='provider_rate_cards'"
            ).fetchone()
            schema_sql = (row["sql"] or "") if row is not None else ""
            constrained = any(
                f"{column} > 0" in schema_sql
                for column in (
                    "cache_write_micro_usd_per_million",
                    "cache_write_30m_micro_usd_per_million",
                    "cache_write_12h_micro_usd_per_million",
                )
            )
            if not constrained:
                connection.commit()
                return

            rate_columns_before = {
                row["name"]
                for row in connection.execute(
                    "PRAGMA table_info(provider_rate_cards)"
                ).fetchall()
            }
            reservation_columns_before = {
                row["name"]
                for row in connection.execute(
                    "PRAGMA table_info(provider_spend_reservations)"
                ).fetchall()
            }
            receipt_columns_before = {
                row["name"]
                for row in connection.execute(
                    "PRAGMA table_info(provider_spend_usage_receipts)"
                ).fetchall()
            }
            evidence_columns_before = {
                row["name"]
                for row in connection.execute(
                    "PRAGMA table_info(provider_spend_external_evidence)"
                ).fetchall()
            }
            if not evidence_columns_before:
                raise ProviderSpendError(
                    "The provider external evidence table is missing during spend migration."
                )
            if not receipt_columns_before:
                raise ProviderSpendError(
                    "The durable provider usage receipt table is missing during spend migration."
                )

            connection.execute("DROP INDEX IF EXISTS provider_rate_lookup_idx")
            connection.execute("DROP INDEX IF EXISTS provider_spend_usage_idx")
            connection.execute("DROP INDEX IF EXISTS provider_spend_project_usage_idx")
            connection.execute("DROP INDEX IF EXISTS provider_spend_receipt_recorded_idx")
            connection.execute("DROP INDEX IF EXISTS provider_spend_external_evidence_idx")

            # Rename both child tables before the reservation parent. SQLite rewrites
            # both child FKs to the legacy parent, so both must be rebuilt atomically.
            connection.execute(
                "ALTER TABLE provider_spend_external_evidence "
                "RENAME TO provider_spend_external_evidence_legacy"
            )
            connection.execute(
                "ALTER TABLE provider_spend_usage_receipts "
                "RENAME TO provider_spend_usage_receipts_legacy"
            )
            connection.execute(
                "ALTER TABLE provider_spend_reservations "
                "RENAME TO provider_spend_reservations_legacy"
            )
            connection.execute(
                "ALTER TABLE provider_rate_cards RENAME TO provider_rate_cards_legacy"
            )

            connection.execute(
                """
                CREATE TABLE provider_rate_cards (
                    rate_card_id TEXT PRIMARY KEY,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    version INTEGER NOT NULL CHECK(version >= 1),
                    input_micro_usd_per_million INTEGER NOT NULL CHECK(input_micro_usd_per_million > 0),
                    cached_input_micro_usd_per_million INTEGER NOT NULL CHECK(cached_input_micro_usd_per_million >= 0),
                    cache_write_micro_usd_per_million INTEGER NOT NULL CHECK(cache_write_micro_usd_per_million >= 0),
                    cache_write_30m_micro_usd_per_million INTEGER NOT NULL CHECK(cache_write_30m_micro_usd_per_million >= 0),
                    cache_write_12h_micro_usd_per_million INTEGER NOT NULL CHECK(cache_write_12h_micro_usd_per_million >= 0),
                    output_micro_usd_per_million INTEGER NOT NULL CHECK(output_micro_usd_per_million > 0),
                    pricing_source_url TEXT NOT NULL DEFAULT '',
                    pricing_review_reference TEXT NOT NULL DEFAULT '',
                    pricing_reviewed_by TEXT NOT NULL DEFAULT '',
                    pricing_reviewed_at TEXT NOT NULL DEFAULT '',
                    currency TEXT NOT NULL CHECK(currency = 'USD'),
                    valid_from TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    created_by TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    revoked_at TEXT,
                    off_peak_input_micro_usd_per_million INTEGER,
                    off_peak_cached_input_micro_usd_per_million INTEGER,
                    off_peak_output_micro_usd_per_million INTEGER,
                    UNIQUE(provider, model, version),
                    CHECK(cached_input_micro_usd_per_million <= input_micro_usd_per_million),
                    CHECK(valid_from < expires_at)
                )
                """
            )
            rate_column_order = (
                "rate_card_id,provider,model,version,input_micro_usd_per_million,"
                "cached_input_micro_usd_per_million,cache_write_micro_usd_per_million,"
                "cache_write_30m_micro_usd_per_million,cache_write_12h_micro_usd_per_million,"
                "output_micro_usd_per_million,pricing_source_url,pricing_review_reference,"
                "pricing_reviewed_by,pricing_reviewed_at,currency,valid_from,expires_at,"
                "created_by,created_at,revoked_at,off_peak_input_micro_usd_per_million,"
                "off_peak_cached_input_micro_usd_per_million,off_peak_output_micro_usd_per_million"
            ).split(",")
            rate_copy_columns = [
                column for column in rate_column_order if column in rate_columns_before
            ]
            rate_copy_csv = ",".join(rate_copy_columns)
            connection.execute(
                f"INSERT INTO provider_rate_cards({rate_copy_csv}) "
                f"SELECT {rate_copy_csv} FROM provider_rate_cards_legacy"
            )

            connection.execute(
                """
                CREATE TABLE provider_spend_reservations (
                    reservation_id TEXT PRIMARY KEY,
                    idempotency_key TEXT NOT NULL UNIQUE,
                    task_id TEXT NOT NULL,
                    project_id TEXT,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    rate_card_id TEXT NOT NULL REFERENCES provider_rate_cards(rate_card_id),
                    input_token_ceiling INTEGER NOT NULL CHECK(input_token_ceiling > 0),
                    output_token_ceiling INTEGER NOT NULL CHECK(output_token_ceiling > 0),
                    reserved_cost_micro_usd INTEGER NOT NULL CHECK(reserved_cost_micro_usd > 0),
                    actual_cost_micro_usd INTEGER CHECK(actual_cost_micro_usd IS NULL OR actual_cost_micro_usd >= 0),
                    status TEXT NOT NULL CHECK(status IN ('reserved', 'committed', 'overage', 'released')),
                    usage_json TEXT,
                    reserved_at TEXT NOT NULL,
                    period_day TEXT NOT NULL,
                    period_month TEXT NOT NULL,
                    settled_at TEXT,
                    released_at TEXT,
                    release_evidence_ref TEXT,
                    pricing_period TEXT NOT NULL DEFAULT 'static',
                    pricing_dispatched_at TEXT,
                    dispatch_claimed_at TEXT,
                    pricing_input_micro_usd_per_million INTEGER NOT NULL DEFAULT 0,
                    pricing_cached_input_micro_usd_per_million INTEGER NOT NULL DEFAULT 0,
                    pricing_cache_write_micro_usd_per_million INTEGER NOT NULL DEFAULT 0,
                    pricing_cache_write_30m_micro_usd_per_million INTEGER NOT NULL DEFAULT 0,
                    pricing_cache_write_12h_micro_usd_per_million INTEGER NOT NULL DEFAULT 0,
                    pricing_output_micro_usd_per_million INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            reservation_column_order = (
                "reservation_id,idempotency_key,task_id,project_id,provider,model,rate_card_id,"
                "input_token_ceiling,output_token_ceiling,reserved_cost_micro_usd,actual_cost_micro_usd,"
                "status,usage_json,reserved_at,period_day,period_month,settled_at,released_at,"
                "release_evidence_ref,pricing_period,pricing_dispatched_at,dispatch_claimed_at,"
                "pricing_input_micro_usd_per_million,pricing_cached_input_micro_usd_per_million,"
                "pricing_cache_write_micro_usd_per_million,pricing_cache_write_30m_micro_usd_per_million,"
                "pricing_cache_write_12h_micro_usd_per_million,pricing_output_micro_usd_per_million"
            ).split(",")
            reservation_copy_columns = [
                column for column in reservation_column_order
                if column in reservation_columns_before
            ]
            reservation_copy_csv = ",".join(reservation_copy_columns)
            connection.execute(
                f"INSERT INTO provider_spend_reservations({reservation_copy_csv}) "
                f"SELECT {reservation_copy_csv} FROM provider_spend_reservations_legacy"
            )
            if "dispatch_claimed_at" not in reservation_columns_before:
                legacy_unresolved = connection.execute(
                    """
                    SELECT reservation_id, provider, pricing_dispatched_at, reserved_at
                    FROM provider_spend_reservations
                    WHERE status='reserved' AND dispatch_claimed_at IS NULL
                    """
                ).fetchall()
                connection.execute(
                    """
                    UPDATE provider_spend_reservations
                    SET dispatch_claimed_at=COALESCE(
                        pricing_dispatched_at, settled_at, reserved_at
                    )
                    WHERE status IN ('reserved', 'committed', 'overage')
                      AND dispatch_claimed_at IS NULL
                    """
                )
                for legacy_row in legacy_unresolved:
                    ProviderSpendLedger._event(
                        connection,
                        legacy_row["reservation_id"],
                        "reservation_dispatch_claim_backfilled",
                        "system_migration",
                        {
                            "reason": "legacy_dispatch_state_unknown",
                            "provider": legacy_row["provider"],
                        },
                        _iso(_now()),
                    )

            connection.execute(
                """
                CREATE TABLE provider_spend_usage_receipts (
                    reservation_id TEXT PRIMARY KEY
                        REFERENCES provider_spend_reservations(reservation_id) ON DELETE RESTRICT,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL,
                    provider_request_id TEXT,
                    usage_json TEXT NOT NULL,
                    pricing_snapshot_json TEXT NOT NULL,
                    receipt_sha256 TEXT NOT NULL CHECK(length(receipt_sha256) = 64),
                    recorded_at TEXT NOT NULL
                )
                """
            )
            receipt_column_order = (
                "reservation_id,provider,model,idempotency_key,provider_request_id,usage_json,"
                "pricing_snapshot_json,receipt_sha256,recorded_at"
            ).split(",")
            receipt_copy_columns = [
                column for column in receipt_column_order if column in receipt_columns_before
            ]
            required_receipt_columns = set(receipt_column_order) - {"provider_request_id"}
            if not required_receipt_columns.issubset(receipt_columns_before):
                raise ProviderSpendError(
                    "The durable provider usage receipt schema is incomplete during spend migration."
                )
            receipt_copy_csv = ",".join(receipt_copy_columns)
            connection.execute(
                f"INSERT INTO provider_spend_usage_receipts({receipt_copy_csv}) "
                f"SELECT {receipt_copy_csv} FROM provider_spend_usage_receipts_legacy"
            )

            connection.execute(
                """
                CREATE TABLE provider_spend_external_evidence (
                    evidence_id TEXT PRIMARY KEY,
                    reservation_id TEXT NOT NULL
                        REFERENCES provider_spend_reservations(reservation_id) ON DELETE RESTRICT,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    evidence_source TEXT NOT NULL
                        CHECK(evidence_source IN (
                            'provider_console', 'provider_usage_export',
                            'provider_support_case', 'provider_invoice'
                        )),
                    disposition TEXT NOT NULL
                        CHECK(disposition IN (
                            'usage_confirmed', 'not_billed_confirmed', 'inconclusive'
                        )),
                    evidence_reference TEXT NOT NULL,
                    provider_request_id TEXT,
                    usage_json TEXT,
                    checked_at TEXT NOT NULL,
                    recorded_by TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    evidence_sha256 TEXT NOT NULL CHECK(length(evidence_sha256) = 64),
                    CHECK(
                        (disposition = 'usage_confirmed' AND usage_json IS NOT NULL)
                        OR (disposition <> 'usage_confirmed' AND usage_json IS NULL)
                    )
                )
                """
            )
            evidence_column_order = (
                "evidence_id,reservation_id,provider,model,evidence_source,disposition,"
                "evidence_reference,provider_request_id,usage_json,checked_at,recorded_by,"
                "recorded_at,evidence_sha256"
            ).split(",")
            if not set(evidence_column_order).issubset(evidence_columns_before):
                raise ProviderSpendError(
                    "The provider external evidence schema is incomplete during spend migration."
                )
            evidence_copy_csv = ",".join(evidence_column_order)
            connection.execute(
                f"INSERT INTO provider_spend_external_evidence({evidence_copy_csv}) "
                f"SELECT {evidence_copy_csv} FROM provider_spend_external_evidence_legacy"
            )

            # Drop both child tables before the parent; their renamed triggers are
            # removed and reinstalled on the rebuilt tables below.
            connection.execute("DROP TABLE provider_spend_external_evidence_legacy")
            connection.execute("DROP TABLE provider_spend_usage_receipts_legacy")
            connection.execute("DROP TABLE provider_spend_reservations_legacy")
            connection.execute("DROP TABLE provider_rate_cards_legacy")

            connection.execute(
                """
                CREATE INDEX provider_rate_lookup_idx
                ON provider_rate_cards(provider, model, valid_from, expires_at, revoked_at)
                """
            )
            connection.execute(
                """
                CREATE INDEX provider_spend_usage_idx
                ON provider_spend_reservations(status, period_day, period_month, provider, task_id)
                """
            )
            connection.execute(
                """
                CREATE INDEX provider_spend_project_usage_idx
                ON provider_spend_reservations(project_id, status, period_day, period_month)
                """
            )
            connection.execute(
                """
                CREATE INDEX provider_spend_receipt_recorded_idx
                ON provider_spend_usage_receipts(recorded_at)
                """
            )
            connection.execute(
                """
                CREATE INDEX provider_spend_external_evidence_idx
                ON provider_spend_external_evidence(reservation_id, recorded_at)
                """
            )
            connection.execute(
                """
                CREATE TRIGGER provider_spend_external_evidence_no_update
                BEFORE UPDATE ON provider_spend_external_evidence
                BEGIN
                    SELECT RAISE(ABORT, 'provider external evidence is immutable');
                END
                """
            )
            connection.execute(
                """
                CREATE TRIGGER provider_spend_external_evidence_no_delete
                BEFORE DELETE ON provider_spend_external_evidence
                BEGIN
                    SELECT RAISE(ABORT, 'provider external evidence is immutable');
                END
                """
            )
            connection.execute(
                """
                CREATE TRIGGER provider_spend_usage_receipts_no_update
                BEFORE UPDATE ON provider_spend_usage_receipts
                BEGIN
                    SELECT RAISE(ABORT, 'provider usage receipts are immutable');
                END
                """
            )
            connection.execute(
                """
                CREATE TRIGGER provider_spend_usage_receipts_no_delete
                BEFORE DELETE ON provider_spend_usage_receipts
                BEGIN
                    SELECT RAISE(ABORT, 'provider usage receipts are immutable');
                END
                """
            )
            connection.commit()
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.execute("PRAGMA foreign_keys=ON")

        violations = connection.execute("PRAGMA foreign_key_check").fetchall()
        if violations:
            raise ProviderSpendError(
                "The cache-write pricing schema migration left invalid foreign keys."
            )

    def _admin_add_rate_card(self, *, provider: str, model: str, version: int, input_micro_usd_per_million: int, cached_input_micro_usd_per_million: int, cache_write_micro_usd_per_million: int, cache_write_30m_micro_usd_per_million: int, cache_write_12h_micro_usd_per_million: int, output_micro_usd_per_million: int, pricing_source_url: str, pricing_review_reference: str, pricing_reviewed_by: str, valid_from: datetime, expires_at: datetime, created_by: str, off_peak_input_micro_usd_per_million: int | None=None, off_peak_cached_input_micro_usd_per_million: int | None=None, off_peak_output_micro_usd_per_million: int | None=None, now: datetime | None=None) -> RateCard:
        if not isinstance(provider, str) or not _PROVIDER.fullmatch(provider):
            raise ValueError('provider must be a lowercase provider identifier.')
        if provider not in {"openai", "deepseek", "groq"}:
            raise ValueError(
                "The current spend ledger supports only configured text-chat providers: "
                "openai, deepseek, and groq."
            )
        if not isinstance(model, str) or not _MODEL.fullmatch(model):
            raise ValueError('model must be an exact, safe model identifier.')
        _positive_integer(version, 'version', 1000000)
        _positive_integer(input_micro_usd_per_million, 'input_micro_usd_per_million', _MAX_RATE)
        _positive_integer(output_micro_usd_per_million, 'output_micro_usd_per_million', _MAX_RATE)
        if isinstance(cached_input_micro_usd_per_million, bool) or not isinstance(cached_input_micro_usd_per_million, int) or not 0 <= cached_input_micro_usd_per_million <= input_micro_usd_per_million:
            raise ValueError('cached input rate must be between zero and the regular input rate.')
        groq_cache_error = _groq_cached_rate_error(
            provider,
            model,
            input_micro_usd_per_million,
            cached_input_micro_usd_per_million,
        )
        if groq_cache_error is not None:
            raise ValueError(groq_cache_error)
        _nonnegative_rate(cache_write_micro_usd_per_million, 'cache_write_micro_usd_per_million')
        _nonnegative_rate(cache_write_30m_micro_usd_per_million, 'cache_write_30m_micro_usd_per_million')
        _nonnegative_rate(cache_write_12h_micro_usd_per_million, 'cache_write_12h_micro_usd_per_million')
        if cache_write_micro_usd_per_million < max(
            cache_write_30m_micro_usd_per_million,
            cache_write_12h_micro_usd_per_million,
        ):
            raise ValueError(
                "Generic cache-write rate must be at least the maximum TTL-specific write rate."
            )
        off_peak_values = (
            off_peak_input_micro_usd_per_million,
            off_peak_cached_input_micro_usd_per_million,
            off_peak_output_micro_usd_per_million,
        )
        if provider == "deepseek":
            if any(value is None for value in off_peak_values):
                raise ValueError("DeepSeek rate cards require all three reviewed off-peak rates.")
            _positive_integer(off_peak_input_micro_usd_per_million, "off_peak_input_micro_usd_per_million", _MAX_RATE)
            _positive_integer(off_peak_output_micro_usd_per_million, "off_peak_output_micro_usd_per_million", _MAX_RATE)
            _nonnegative_rate(off_peak_cached_input_micro_usd_per_million, "off_peak_cached_input_micro_usd_per_million")
            if off_peak_cached_input_micro_usd_per_million > off_peak_input_micro_usd_per_million:
                raise ValueError("Off-peak cached-input rate cannot exceed off-peak input rate.")
            if (
                off_peak_input_micro_usd_per_million > input_micro_usd_per_million
                or off_peak_cached_input_micro_usd_per_million > cached_input_micro_usd_per_million
                or off_peak_output_micro_usd_per_million > output_micro_usd_per_million
            ):
                raise ValueError("DeepSeek off-peak rates cannot exceed the corresponding peak rates.")
        elif any(value is not None for value in off_peak_values):
            raise ValueError("Time-tier off-peak rates are currently supported only for DeepSeek.")
        source_url = _validate_pricing_source(provider, pricing_source_url)
        if not isinstance(pricing_review_reference, str) or not _SHA_REFERENCE.fullmatch(pricing_review_reference):
            raise ValueError('pricing_review_reference must be a durable review reference of 8-256 safe characters.')
        reviewer = _safe_actor(pricing_reviewed_by)
        start, end = _now(valid_from), _now(expires_at)
        instant = _now(now)
        if end <= start or end <= instant or end - start > timedelta(days=90):
            raise ValueError('Rate card validity must be future-valid and no longer than 90 days.')
        actor, created_at, card_id = _safe_actor(created_by), _iso(instant), str(uuid.uuid4())
        connection = self._connect()
        try:
            connection.execute('BEGIN IMMEDIATE')
            overlaps = connection.execute("""SELECT COUNT(*) AS n FROM provider_rate_cards
                WHERE provider=? AND model=? AND revoked_at IS NULL AND valid_from < ? AND expires_at > ?""",
                (provider, model, _iso(end), _iso(start))).fetchone()['n']
            if overlaps:
                raise ProviderSpendError('A non-revoked rate card already overlaps this validity window.')
            connection.execute("""INSERT INTO provider_rate_cards(
                rate_card_id,provider,model,version,input_micro_usd_per_million,
                cached_input_micro_usd_per_million,cache_write_micro_usd_per_million,
                cache_write_30m_micro_usd_per_million,cache_write_12h_micro_usd_per_million,
                output_micro_usd_per_million,off_peak_input_micro_usd_per_million,
                off_peak_cached_input_micro_usd_per_million,off_peak_output_micro_usd_per_million,
                pricing_source_url,pricing_review_reference,
                pricing_reviewed_by,pricing_reviewed_at,currency,valid_from,expires_at,
                created_by,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'USD',?,?,?,?)""",
                (card_id, provider, model, version, input_micro_usd_per_million,
                 cached_input_micro_usd_per_million, cache_write_micro_usd_per_million,
                 cache_write_30m_micro_usd_per_million, cache_write_12h_micro_usd_per_million,
                 output_micro_usd_per_million, off_peak_input_micro_usd_per_million,
                 off_peak_cached_input_micro_usd_per_million, off_peak_output_micro_usd_per_million,
                 source_url, pricing_review_reference,
                 reviewer, created_at, _iso(start), _iso(end), actor, created_at))
            self._event(connection, None, 'rate_card_created', actor, {
                'provider': provider, 'model': model, 'version': version,
                'valid_from': _iso(start), 'expires_at': _iso(end),
                'input_micro_usd_per_million': input_micro_usd_per_million,
                'cached_input_micro_usd_per_million': cached_input_micro_usd_per_million,
                'cache_write_micro_usd_per_million': cache_write_micro_usd_per_million,
                'cache_write_30m_micro_usd_per_million': cache_write_30m_micro_usd_per_million,
                'cache_write_12h_micro_usd_per_million': cache_write_12h_micro_usd_per_million,
                'output_micro_usd_per_million': output_micro_usd_per_million,
                'off_peak_input_micro_usd_per_million': off_peak_input_micro_usd_per_million,
                'off_peak_cached_input_micro_usd_per_million': off_peak_cached_input_micro_usd_per_million,
                'off_peak_output_micro_usd_per_million': off_peak_output_micro_usd_per_million,
                'pricing_source_url': source_url,
                'pricing_review_reference': pricing_review_reference,
                'pricing_reviewed_by': reviewer}, created_at)
            row = connection.execute('SELECT * FROM provider_rate_cards WHERE rate_card_id=?',
                                     (card_id,)).fetchone()
            connection.commit()
            return self._rate_card(row)
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _admin_set_limit(self, *, scope_type: str, scope_key: str, period: str, limit_micro_usd: int, configured_by: str, now: datetime | None=None) -> SpendBudget:
        if scope_type not in {'global', 'provider', 'model', 'project', 'task'} or period not in {'per_call', 'per_task', 'daily', 'monthly'}:
            raise ValueError('Unsupported spend limit scope or period.')
        if not isinstance(scope_key, str):
            raise ValueError('scope_key must be a string.')
        if scope_type == 'global' and scope_key != 'global':
            raise ValueError("The global scope key must be 'global'.")
        if scope_type == 'provider' and not _PROVIDER.fullmatch(scope_key):
            raise ValueError('Provider scope key must be a provider identifier.')
        if scope_type == 'model':
            provider_key, separator, model_key = scope_key.partition('|')
            if (
                not separator
                or '|' in model_key
                or not _PROVIDER.fullmatch(provider_key)
                or not _MODEL.fullmatch(model_key)
            ):
                raise ValueError("Model scope key must use the exact '<provider>|<model>' format.")
        if scope_type == 'project' and not _PROJECT.fullmatch(scope_key):
            raise ValueError('Project scope key must be a safe lowercase project identifier.')
        if scope_type == 'task' and not _TASK.fullmatch(scope_key):
            raise ValueError('Task scope key must be a safe task identifier.')
        if (
            (scope_type == 'global' and period == 'per_task')
            or (scope_type == 'task' and period != 'per_task')
            or (scope_type in {'provider', 'model'} and period not in {'daily', 'monthly'})
            or (scope_type == 'project' and period not in {'per_call', 'daily', 'monthly'})
        ):
            raise ValueError('This scope cannot configure the requested budget period.')
        _positive_integer(limit_micro_usd, 'limit_micro_usd', _MAX_LIMIT)
        actor, timestamp = _safe_actor(configured_by), _iso(_now(now))
        connection = self._connect()
        try:
            connection.execute('BEGIN IMMEDIATE')
            connection.execute("""INSERT INTO provider_spend_limits(
                scope_type,scope_key,period,limit_micro_usd,updated_by,updated_at)
                VALUES(?,?,?,?,?,?) ON CONFLICT(scope_type,scope_key,period) DO UPDATE SET
                limit_micro_usd=excluded.limit_micro_usd,updated_by=excluded.updated_by,
                updated_at=excluded.updated_at""",
                (scope_type, scope_key, period, limit_micro_usd, actor, timestamp))
            self._event(connection, None, 'spend_limit_set', actor, {
                'scope_type': scope_type, 'scope_key': scope_key, 'period': period,
                'limit_micro_usd': limit_micro_usd}, timestamp)
            row = connection.execute("""SELECT * FROM provider_spend_limits
                WHERE scope_type=? AND scope_key=? AND period=?""",
                (scope_type, scope_key, period)).fetchone()
            connection.commit()
            return SpendBudget(**dict(row))
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _admin_revoke_rate_card(self, rate_card_id: str, *, revoked_by: str, now: datetime | None=None) -> bool:
        actor, timestamp = _safe_actor(revoked_by), _iso(_now(now))
        connection = self._connect()
        try:
            connection.execute('BEGIN IMMEDIATE')
            row = connection.execute('SELECT revoked_at FROM provider_rate_cards WHERE rate_card_id=?',
                                     (rate_card_id,)).fetchone()
            if row is None:
                raise SpendReservationNotFound('Rate card was not found.')
            if row['revoked_at'] is not None:
                connection.commit()
                return False
            connection.execute('UPDATE provider_rate_cards SET revoked_at=? WHERE rate_card_id=?',
                                (timestamp, rate_card_id))
            self._event(connection, None, 'rate_card_revoked', actor,
                        {'rate_card_id': rate_card_id}, timestamp)
            connection.commit()
            return True
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _admin_release(
        self,
        reservation_id: str,
        *,
        released_by: str,
        evidence_ref: str,
        provider_evidence_id: str | None = None,
        now: datetime | None = None,
    ) -> bool:
        actor = _safe_actor(released_by)
        if not isinstance(evidence_ref, str) or not _SHA_REFERENCE.fullmatch(evidence_ref):
            raise ValueError('evidence_ref must be a durable reference of 8-256 safe characters.')
        if provider_evidence_id is not None and not re.fullmatch(
            r"[a-f0-9]{32}", provider_evidence_id
        ):
            raise ValueError("provider_evidence_id must be a 32-character lowercase UUID hex value.")
        timestamp, connection = _iso(_now(now)), self._connect()
        try:
            connection.execute('BEGIN IMMEDIATE')
            row = connection.execute('SELECT * FROM provider_spend_reservations WHERE reservation_id=?',
                                     (reservation_id,)).fetchone()
            if row is None:
                raise SpendReservationNotFound('Spend reservation was not found.')
            receipt = connection.execute(
                "SELECT 1 FROM provider_spend_usage_receipts WHERE reservation_id=?",
                (reservation_id,),
            ).fetchone()
            if receipt is not None:
                raise SpendReservationStateError(
                    "A reservation with a durable usage receipt must be reconciled, not released."
                )
            if row['status'] == 'released':
                if row['release_evidence_ref'] == evidence_ref:
                    connection.commit()
                    return False
                raise SpendReservationConflict('Reservation was released against different evidence.')
            if row['status'] != 'reserved':
                raise SpendReservationStateError('Only unresolved reservations may be released.')

            provider_evidence = None
            if row["dispatch_claimed_at"] is not None and provider_evidence_id is None:
                raise SpendReservationStateError(
                    "A dispatch-claimed reservation requires not_billed_confirmed provider evidence before release."
                )
            if provider_evidence_id is not None:
                provider_evidence = connection.execute(
                    """SELECT * FROM provider_spend_external_evidence
                    WHERE evidence_id=? AND reservation_id=?""",
                    (provider_evidence_id, reservation_id),
                ).fetchone()
                if provider_evidence is None:
                    raise SpendReservationNotFound(
                        "Provider evidence was not found for this reservation."
                    )
                evidence_view = self._admin_provider_evidence_view(
                    provider_evidence, row
                )
                evidence_rows = connection.execute(
                    """SELECT * FROM provider_spend_external_evidence
                    WHERE reservation_id=? ORDER BY recorded_at DESC, rowid DESC""",
                    (reservation_id,),
                ).fetchall()
                evidence_history = [
                    self._admin_provider_evidence_view(item, row)
                    for item in evidence_rows
                ]
                evidence_summary = self._admin_provider_evidence_consistency(
                    evidence_history
                )
                if evidence_summary["status"] == "integrity_hold":
                    raise SpendReservationStateError(
                        "Release requires an integrity-valid provider evidence journal."
                    )
                if evidence_summary["status"] == "conflict":
                    raise SpendReservationStateError(
                        "Release is blocked by conflicting provider evidence records."
                    )
                if (
                    evidence_view["integrity_status"] != "valid"
                    or evidence_view["disposition"] != "not_billed_confirmed"
                    or evidence_summary["disposition"] != "not_billed_confirmed"
                    or evidence_view["evidence_source"] == "provider_invoice"
                    or evidence_view["usage"] is not None
                    or evidence_view["evidence_reference"] != evidence_ref
                ):
                    raise SpendReservationStateError(
                        "Release requires matching, integrity-valid, conflict-free not_billed_confirmed provider evidence."
                    )

            connection.execute("""UPDATE provider_spend_reservations SET status='released',
                released_at=?,release_evidence_ref=? WHERE reservation_id=? AND status='reserved'""",
                (timestamp, evidence_ref, reservation_id))
            release_details = {"evidence_ref": evidence_ref}
            if provider_evidence is not None:
                release_details.update({
                    "provider_evidence_id": provider_evidence_id,
                    "provider_evidence_source": provider_evidence["evidence_source"],
                    "provider_request_id": provider_evidence["provider_request_id"],
                })
            self._event(
                connection, reservation_id, 'reservation_released', actor,
                release_details, timestamp
            )
            connection.commit()
            return True
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _reserve(self, provider: str, model: str, request: Any, task_id: str,
                 idempotency_key: str, *, now: datetime | None=None) -> SpendReservation:
        if not isinstance(provider, str) or not _PROVIDER.fullmatch(provider):
            raise ValueError('provider must be a lowercase provider identifier.')
        if not isinstance(model, str) or not _MODEL.fullmatch(model):
            raise ValueError('model must be an exact model identifier.')
        if not isinstance(task_id, str) or not _TASK.fullmatch(task_id):
            raise ValueError('task_id must be a safe lowercase identifier.')
        if not isinstance(idempotency_key, str) or not _KEY.fullmatch(idempotency_key):
            raise ValueError('idempotency_key must be 1-128 safe ASCII characters.')
        if not hasattr(request, 'system_prompt') or not hasattr(request, 'user_prompt'):
            raise ValueError('A valid generation request is required.')
        project_id = getattr(request, "project_id", None)
        if project_id is not None and (
            not isinstance(project_id, str) or not _PROJECT.fullmatch(project_id)
        ):
            raise ValueError("project_id must be None or a safe lowercase project identifier.")
        input_ceiling = _prompt_token_ceiling(request.system_prompt, request.user_prompt)
        output_ceiling = request.max_output_tokens
        _positive_integer(output_ceiling, 'max_output_tokens', 4096)
        instant = _now(now)
        timestamp, day, month = _iso(instant), instant.strftime('%Y-%m-%d'), instant.strftime('%Y-%m')
        reservation_id, connection = str(uuid.uuid4()), self._connect()
        try:
            connection.execute('BEGIN IMMEDIATE')
            self._assert_spend_execution_allowed(connection)
            existing = connection.execute('SELECT 1 FROM provider_spend_reservations WHERE idempotency_key=?',
                                           (idempotency_key,)).fetchone()
            if existing:
                raise SpendReservationConflict('Idempotency key already exists; reconcile it, never replay it.')
            # A logical review may contain several independently billed role calls.
            # The unique idempotency key prevents replay of an individual invocation,
            # while the task-level budget below aggregates every reservation for this task.
            cards = connection.execute("""SELECT * FROM provider_rate_cards WHERE provider=? AND model=?
                AND revoked_at IS NULL AND pricing_source_url<>'' AND pricing_review_reference<>''
                AND valid_from<=? AND expires_at>?""",
                (provider, model, timestamp, timestamp)).fetchall()
            if len(cards) != 1:
                raise RateCardUnavailable('Exactly one current, non-revoked exact-model rate card is required.')
            card = cards[0]
            # Revalidate persisted rows too: databases may contain cards created
            # before this model-specific rule was introduced or imported/migrated
            # from another environment. Never trust creation-time validation alone.
            groq_cache_error = _groq_cached_rate_error(
                provider,
                model,
                card["input_micro_usd_per_million"],
                card["cached_input_micro_usd_per_million"],
            )
            if groq_cache_error is not None:
                raise RateCardUnavailable(groq_cache_error)
            if provider == "deepseek":
                off_peak = (
                    card["off_peak_input_micro_usd_per_million"],
                    card["off_peak_cached_input_micro_usd_per_million"],
                    card["off_peak_output_micro_usd_per_million"],
                )
                if any(value is None for value in off_peak):
                    raise RateCardUnavailable(
                        "DeepSeek requires a reviewed peak and off-peak rate card before dispatch."
                    )
                # "pending" makes it explicit that reservation-time is not the
                # provider dispatch time. The exact pricing tier is frozen later.
                pricing_period = "pending"
                pricing_input_rate = card["input_micro_usd_per_million"]
                pricing_cached_rate = card["cached_input_micro_usd_per_million"]
                pricing_output_rate = card["output_micro_usd_per_million"]
                # The hold always uses peak prices, even when the current tier is cheaper.
                # mark_dispatched() refreshes the settlement snapshot immediately before I/O.
                reservation_input_rate = max(
                    card["input_micro_usd_per_million"],
                    card["cache_write_micro_usd_per_million"],
                    card["cache_write_30m_micro_usd_per_million"],
                    card["cache_write_12h_micro_usd_per_million"],
                )
                reservation_output_rate = card["output_micro_usd_per_million"]
                pricing_dispatched_at = None
            else:
                pricing_period = "static"
                pricing_input_rate = card["input_micro_usd_per_million"]
                pricing_cached_rate = card["cached_input_micro_usd_per_million"]
                pricing_output_rate = card["output_micro_usd_per_million"]
                reservation_input_rate = max(
                    card["input_micro_usd_per_million"],
                    card["cache_write_micro_usd_per_million"],
                    card["cache_write_30m_micro_usd_per_million"],
                    card["cache_write_12h_micro_usd_per_million"],
                )
                reservation_output_rate = card["output_micro_usd_per_million"]
                pricing_dispatched_at = timestamp

            reserved = _cost_micro_usd((
                (input_ceiling, reservation_input_rate),
                (output_ceiling, reservation_output_rate),
            ))
            if reserved <= 0:
                raise ProviderBudgetExceeded('The conservative per-call reservation must be positive.')
            model_scope_key = f"{provider}|{model}"
            required = [
                ('global','global','per_call'),
                ('global','global','daily'),
                ('global','global','monthly'),
                ('provider',provider,'daily'),
                ('provider',provider,'monthly'),
                ('model',model_scope_key,'daily'),
                ('model',model_scope_key,'monthly'),
            ]
            if project_id is not None:
                required.extend((
                    ('project', project_id, 'per_call'),
                    ('project', project_id, 'daily'),
                    ('project', project_id, 'monthly'),
                ))
            required.append(('task',task_id,'per_task'))
            for scope_type, scope_key, period in required:
                limit = connection.execute("""SELECT limit_micro_usd FROM provider_spend_limits
                    WHERE scope_type=? AND scope_key=? AND period=?""",
                    (scope_type, scope_key, period)).fetchone()
                if limit is None:
                    raise SpendLimitMissing(f'Required {scope_type}:{scope_key} {period} spend limit is missing.')
                used = 0
                if period != 'per_call':
                    where, params = self._scope_where(scope_type, scope_key)
                    clause = '' if period == 'per_task' else (' AND period_day=?' if period == 'daily' else ' AND period_month=?')
                    if period == 'daily':
                        params.append(day)
                    elif period == 'monthly':
                        params.append(month)
                    used = connection.execute(f"""SELECT COALESCE(SUM(CASE
                        WHEN status='reserved' THEN reserved_cost_micro_usd
                        WHEN status IN ('committed','overage') THEN actual_cost_micro_usd
                        ELSE 0 END),0) AS total FROM provider_spend_reservations
                        WHERE status IN ('reserved','committed','overage') AND {where}{clause}""",
                        tuple(params)).fetchone()['total']
                if used + reserved > limit['limit_micro_usd']:
                    raise ProviderBudgetExceeded(f'The {scope_type}:{scope_key} {period} budget would be exceeded.')
            connection.execute("""INSERT INTO provider_spend_reservations(
                reservation_id,idempotency_key,task_id,project_id,provider,model,rate_card_id,input_token_ceiling,
                output_token_ceiling,reserved_cost_micro_usd,status,reserved_at,period_day,period_month,
                pricing_period,pricing_dispatched_at,pricing_input_micro_usd_per_million,
                pricing_cached_input_micro_usd_per_million,pricing_cache_write_micro_usd_per_million,
                pricing_cache_write_30m_micro_usd_per_million,pricing_cache_write_12h_micro_usd_per_million,
                pricing_output_micro_usd_per_million)
                VALUES(?,?,?,?,?,?,?,?,?,?,'reserved',?,?,?,?,?,?,?,?,?,?,?)""",
                (reservation_id,idempotency_key,task_id,project_id,provider,model,card['rate_card_id'],
                 input_ceiling,output_ceiling,reserved,timestamp,day,month,pricing_period,
                 pricing_dispatched_at,pricing_input_rate,pricing_cached_rate,
                 card['cache_write_micro_usd_per_million'],card['cache_write_30m_micro_usd_per_million'],
                 card['cache_write_12h_micro_usd_per_million'],pricing_output_rate))
            self._event(connection,reservation_id,'reservation_created','provider_executor',{
                'provider':provider,'model':model,'task_id':task_id,'project_id':project_id,
                'rate_card_id':card['rate_card_id'],
                'reserved_cost_micro_usd':reserved,'input_token_ceiling':input_ceiling,
                'output_token_ceiling':output_ceiling},timestamp)
            connection.commit()
            return SpendReservation(reservation_id,provider,model,task_id,idempotency_key,reserved)
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _mark_dispatched(
        self,
        reservation: SpendReservation,
        *,
        now: datetime | None = None,
    ) -> bool:
        """Atomically claim one provider dispatch and freeze any dispatch-time price tier."""
        if not isinstance(reservation, SpendReservation):
            raise ValueError("reservation must be a SpendReservation.")
        instant = _now(now)
        timestamp = _iso(instant)
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            self._assert_spend_execution_allowed(connection)
            row = connection.execute(
                """SELECT r.*, c.input_micro_usd_per_million,
                    c.cached_input_micro_usd_per_million,
                    c.cache_write_micro_usd_per_million,
                    c.cache_write_30m_micro_usd_per_million,
                    c.cache_write_12h_micro_usd_per_million,
                    c.output_micro_usd_per_million,
                    c.off_peak_input_micro_usd_per_million,
                    c.off_peak_cached_input_micro_usd_per_million,
                    c.off_peak_output_micro_usd_per_million,
                    c.valid_from, c.expires_at, c.revoked_at
                FROM provider_spend_reservations r
                JOIN provider_rate_cards c ON c.rate_card_id=r.rate_card_id
                WHERE r.reservation_id=?""",
                (reservation.reservation_id,),
            ).fetchone()
            if row is None:
                raise SpendReservationNotFound("Spend reservation was not found.")
            identity = (
                row["provider"], row["model"], row["task_id"], row["idempotency_key"],
                row["reserved_cost_micro_usd"],
            )
            expected = (
                reservation.provider, reservation.model, reservation.task_id,
                reservation.idempotency_key, reservation.max_cost_micro_usd,
            )
            if identity != expected:
                raise SpendReservationConflict("Reservation identity does not match the ledger.")
            if row["status"] != "reserved":
                raise SpendReservationStateError("Only an outstanding reservation may be dispatched.")
            # Claim the right to dispatch exactly once for every provider. Pricing
            # timestamps have different meanings for static and dynamic providers and
            # must never double as an at-most-once dispatch marker.
            if row["dispatch_claimed_at"] is not None:
                connection.commit()
                return False

            # A rate-card revocation/expiry is a dispatch kill switch for every provider,
            # not only the provider with dynamic time-of-day pricing. The reservation hold
            # remains unresolved until the guard proves this request was not sent.
            valid_from = _now(datetime.fromisoformat(row["valid_from"]))
            expires_at = _now(datetime.fromisoformat(row["expires_at"]))
            if (
                row["revoked_at"] is not None
                or valid_from > instant
                or expires_at <= instant
            ):
                raise RateCardUnavailable(
                    "Rate card is revoked or outside its validity window at dispatch."
                )

            # The six base rates were frozen into the reservation at reserve-time.
            # Reject any in-place edit of the referenced card rather than silently
            # changing the rate between budget reservation and provider dispatch.
            frozen_rate_fields = (
                "pricing_input_micro_usd_per_million",
                "pricing_cached_input_micro_usd_per_million",
                "pricing_cache_write_micro_usd_per_million",
                "pricing_cache_write_30m_micro_usd_per_million",
                "pricing_cache_write_12h_micro_usd_per_million",
                "pricing_output_micro_usd_per_million",
            )
            card_rate_fields = (
                "input_micro_usd_per_million",
                "cached_input_micro_usd_per_million",
                "cache_write_micro_usd_per_million",
                "cache_write_30m_micro_usd_per_million",
                "cache_write_12h_micro_usd_per_million",
                "output_micro_usd_per_million",
            )
            if tuple(row[name] for name in frozen_rate_fields) != tuple(
                row[name] for name in card_rate_fields
            ):
                raise RateCardUnavailable(
                    "Rate-card prices changed after reservation; a new reviewed card and reservation are required."
                )

            if row["provider"] != "deepseek" and row["pricing_dispatched_at"] is not None:
                # Static prices were frozen at reservation time. Atomically claim the
                # one allowed handoff without rewriting their pricing snapshot.
                cursor = connection.execute(
                    """
                    UPDATE provider_spend_reservations
                    SET dispatch_claimed_at=?
                    WHERE reservation_id=? AND status='reserved'
                      AND dispatch_claimed_at IS NULL
                    """,
                    (timestamp, reservation.reservation_id),
                )
                if cursor.rowcount != 1:
                    connection.commit()
                    return False
                self._event(
                    connection,
                    reservation.reservation_id,
                    "reservation_dispatch_claimed",
                    "provider_executor",
                    {
                        "provider": row["provider"],
                        "model": row["model"],
                        "provider_client_request_id": (
                            openai_client_request_id(reservation.reservation_id)
                            if row["provider"] == "openai" else None
                        ),
                    },
                    timestamp,
                )
                connection.commit()
                return True

            period = "static"
            input_rate = row["pricing_input_micro_usd_per_million"]
            cached_rate = row["pricing_cached_input_micro_usd_per_million"]
            output_rate = row["pricing_output_micro_usd_per_million"]
            if row["provider"] == "deepseek":
                if any(
                    row[name] is None
                    for name in (
                        "off_peak_input_micro_usd_per_million",
                        "off_peak_cached_input_micro_usd_per_million",
                        "off_peak_output_micro_usd_per_million",
                    )
                ):
                    raise RateCardUnavailable(
                        "DeepSeek requires reviewed off-peak prices before provider dispatch."
                    )
                period = classify_deepseek_pricing_period(instant).value
                if period == "off_peak":
                    input_rate = row["off_peak_input_micro_usd_per_million"]
                    cached_rate = row["off_peak_cached_input_micro_usd_per_million"]
                    output_rate = row["off_peak_output_micro_usd_per_million"]

            cursor = connection.execute(
                """UPDATE provider_spend_reservations
                SET pricing_period=?, pricing_dispatched_at=?, dispatch_claimed_at=?,
                    pricing_input_micro_usd_per_million=?,
                    pricing_cached_input_micro_usd_per_million=?,
                    pricing_cache_write_micro_usd_per_million=?,
                    pricing_cache_write_30m_micro_usd_per_million=?,
                    pricing_cache_write_12h_micro_usd_per_million=?,
                    pricing_output_micro_usd_per_million=?
                WHERE reservation_id=? AND status='reserved'
                  AND dispatch_claimed_at IS NULL""",
                (
                    period, timestamp, timestamp, input_rate, cached_rate,
                    row["cache_write_micro_usd_per_million"],
                    row["cache_write_30m_micro_usd_per_million"],
                    row["cache_write_12h_micro_usd_per_million"],
                    output_rate, reservation.reservation_id,
                ),
            )
            if cursor.rowcount != 1:
                connection.commit()
                return False
            self._event(
                connection,
                reservation.reservation_id,
                "reservation_dispatch_claimed",
                "provider_executor",
                {
                    "provider": row["provider"],
                    "model": row["model"],
                    "provider_client_request_id": (
                        openai_client_request_id(reservation.reservation_id)
                        if row["provider"] == "openai" else None
                    ),
                },
                timestamp,
            )
            self._event(
                connection, reservation.reservation_id, "reservation_dispatch_priced",
                "provider_executor",
                {
                    "pricing_period": period,
                    "pricing_dispatched_at": timestamp,
                    "input_micro_usd_per_million": input_rate,
                    "cached_input_micro_usd_per_million": cached_rate,
                    "output_micro_usd_per_million": output_rate,
                },
                timestamp,
            )
            connection.commit()
            return True
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()

    def _assert_provider_evidence_compatible_with_usage(
        self,
        connection: sqlite3.Connection,
        reservation_row: sqlite3.Row,
        usage: TokenUsage,
        local_provider_request_id: str | None,
        evidence_id: str | None = None,
    ) -> None:
        """Revalidate evidence under the same write lock used for receipt/settlement."""
        rows = connection.execute(
            """SELECT * FROM provider_spend_external_evidence
            WHERE reservation_id=? ORDER BY recorded_at DESC, rowid DESC""",
            (reservation_row["reservation_id"],),
        ).fetchall()
        history = [
            self._admin_provider_evidence_view(item, reservation_row)
            for item in rows
        ]
        if not history:
            if evidence_id is not None:
                raise SpendReservationNotFound(
                    "Provider evidence was not found for this reservation."
                )
            return

        summary = self._admin_provider_evidence_consistency(history)
        if summary["status"] == "integrity_hold":
            raise SpendReservationConflict(
                "The provider evidence journal contains an integrity-invalid record."
            )
        if summary["status"] == "conflict":
            raise SpendReservationConflict(
                "Conflicting provider evidence records prevent usage reconciliation."
            )

        selected = (
            next(
                (item for item in history if item["evidence_id"] == evidence_id),
                None,
            )
            if evidence_id is not None else summary["selected_evidence"]
        )
        if evidence_id is not None and (
            selected is None
            or selected["integrity_status"] != "valid"
            or selected["disposition"] != "usage_confirmed"
            or summary["disposition"] != "usage_confirmed"
        ):
            raise SpendReservationConflict(
                "The selected provider evidence does not consistently confirm usage."
            )

        disposition = summary["disposition"]
        if disposition == "not_billed_confirmed":
            raise SpendReservationConflict(
                "Provider not-billed evidence conflicts with the received usage receipt."
            )
        if disposition == "usage_confirmed":
            if (
                selected is None
                or selected["usage"] != json.loads(_usage_payload(usage))
            ):
                raise SpendReservationConflict(
                    "Provider-confirmed usage does not match the received usage receipt."
                )

        external_request_ids = {
            item["provider_request_id"]
            for item in history
            if item.get("provider_request_id") is not None
        }
        normalized_local_id = _normalize_provider_request_id(
            local_provider_request_id
        )
        if (
            normalized_local_id is not None
            and external_request_ids
            and external_request_ids != {normalized_local_id}
        ):
            raise SpendReservationConflict(
                "Provider request ID evidence changed before settlement."
            )

    def _record_usage_receipt(
        self,
        reservation: SpendReservation,
        usage: TokenUsage,
        *,
        provider_request_id: str | None = None,
        recorded_by: str = "provider_executor",
        provider_evidence_id: str | None = None,
        now: datetime | None = None,
    ) -> bool:
        """Durably record normalized usage, request identity and immutable pricing snapshot."""
        if not isinstance(reservation, SpendReservation):
            raise ValueError("reservation must be a SpendReservation.")
        if not isinstance(usage, TokenUsage):
            raise ValueError("usage must be a validated TokenUsage object.")
        provider_request_id = _normalize_provider_request_id(provider_request_id)
        actor = _safe_actor(recorded_by)
        if provider_evidence_id is not None and not re.fullmatch(r"[a-f0-9]{32}", provider_evidence_id):
            raise ValueError("provider_evidence_id must be a 32-character lowercase UUID hex value.")
        timestamp = _iso(_now(now))
        usage_json = _usage_payload(usage)
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM provider_spend_reservations WHERE reservation_id=?",
                (reservation.reservation_id,),
            ).fetchone()
            if row is None:
                raise SpendReservationNotFound("Spend reservation was not found.")
            identity = (
                row["provider"], row["model"], row["task_id"], row["idempotency_key"],
                row["reserved_cost_micro_usd"],
            )
            expected = (
                reservation.provider, reservation.model, reservation.task_id,
                reservation.idempotency_key, reservation.max_cost_micro_usd,
            )
            if identity != expected:
                raise SpendReservationConflict("Reservation identity does not match the ledger.")
            if row["status"] == "released":
                raise SpendReservationStateError("A released reservation cannot receive a usage receipt.")
            if row["dispatch_claimed_at"] is None:
                raise SpendReservationStateError(
                    "A durable usage receipt requires a committed provider dispatch claim."
                )
            if provider_evidence_id is not None:
                self._assert_provider_evidence_compatible_with_usage(
                    connection,
                    row,
                    usage,
                    provider_request_id,
                    evidence_id=provider_evidence_id,
                )
            if row["status"] in {"committed", "overage"} and row["usage_json"] != usage_json:
                raise SpendReservationConflict("A settled reservation cannot accept different usage.")
            if row["provider"] == "deepseek" and row["pricing_dispatched_at"] is None:
                raise RateCardUnavailable(
                    "DeepSeek usage receipt requires a dispatch-time pricing snapshot."
                )

            pricing_snapshot_json = _pricing_snapshot_payload(row)
            digest = _usage_receipt_digest(
                row["reservation_id"], row["provider"], row["model"],
                row["idempotency_key"], usage_json, pricing_snapshot_json,
                provider_request_id,
            )
            existing = connection.execute(
                "SELECT * FROM provider_spend_usage_receipts WHERE reservation_id=?",
                (reservation.reservation_id,),
            ).fetchone()
            if existing is not None:
                if (
                    existing["provider"] != row["provider"]
                    or existing["model"] != row["model"]
                    or existing["idempotency_key"] != row["idempotency_key"]
                    or existing["provider_request_id"] != provider_request_id
                    or existing["usage_json"] != usage_json
                    or existing["pricing_snapshot_json"] != pricing_snapshot_json
                    or existing["receipt_sha256"] != digest
                ):
                    raise SpendReservationConflict(
                        "A different usage receipt is already recorded for this reservation."
                    )
                connection.commit()
                return False

            connection.execute(
                """INSERT INTO provider_spend_usage_receipts(
                    reservation_id,provider,model,idempotency_key,provider_request_id,
                    usage_json,pricing_snapshot_json,receipt_sha256,recorded_at
                ) VALUES(?,?,?,?,?,?,?,?,?)""",
                (
                    row["reservation_id"], row["provider"], row["model"],
                    row["idempotency_key"], provider_request_id, usage_json,
                    pricing_snapshot_json, digest, timestamp,
                ),
            )
            self._event(
                connection,
                reservation.reservation_id,
                "usage_receipt_recorded",
                actor,
                {
                    "receipt_sha256": digest,
                    "usage_sha256": hashlib.sha256(usage_json.encode("utf-8")).hexdigest(),
                    "pricing_period": row["pricing_period"],
                    "receipt_source": (
                        "owner_provider_evidence" if provider_evidence_id else "provider_response"
                    ),
                    **(
                        {"provider_evidence_id": provider_evidence_id}
                        if provider_evidence_id else {}
                    ),
                },
                timestamp,
            )
            connection.commit()
            return True
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()

    def _settle(
        self,
        reservation: SpendReservation,
        usage: TokenUsage,
        *,
        provider_request_id: str | None = None,
        now: datetime | None = None,
    ) -> None:
        # This first commit is deliberately separate from settlement. If the process
        # dies after the receipt commit, the trusted owner control plane can reconcile
        # the exact normalized usage without dispatching the provider again.
        self._record_usage_receipt(
            reservation, usage, provider_request_id=provider_request_id, now=now
        )
        self._settle_recorded_usage(reservation, usage)

    def _settle_recorded_usage(
        self,
        reservation: SpendReservation,
        usage: TokenUsage,
        *,
        settled_by: str = "provider_executor",
        reconciliation_reference: str | None = None,
        reconciliation_evidence_id: str | None = None,
        now: datetime | None = None,
    ) -> None:
        if reconciliation_evidence_id is not None and not re.fullmatch(
            r"[a-f0-9]{32}", reconciliation_evidence_id
        ):
            raise ValueError("reconciliation_evidence_id must be a 32-character lowercase UUID hex value.")
        if not isinstance(usage, TokenUsage):
            raise ValueError('usage must be a validated TokenUsage object.')
        timestamp, usage_json = _iso(_now(now)), _usage_payload(usage)
        connection, overage = self._connect(), False
        try:
            connection.execute('BEGIN IMMEDIATE')
            row = connection.execute(
                "SELECT * FROM provider_spend_reservations WHERE reservation_id=?",
                (reservation.reservation_id,),
            ).fetchone()
            if row is None:
                raise SpendReservationNotFound('Spend reservation was not found.')
            if (row['provider'],row['model'],row['task_id'],row['idempotency_key'],
                row['reserved_cost_micro_usd']) != (reservation.provider,reservation.model,
                reservation.task_id,reservation.idempotency_key,reservation.max_cost_micro_usd):
                raise SpendReservationConflict('Reservation identity does not match the ledger.')
            receipt = connection.execute(
                "SELECT * FROM provider_spend_usage_receipts WHERE reservation_id=?",
                (reservation.reservation_id,),
            ).fetchone()
            if receipt is None:
                raise SpendReservationStateError(
                    "Settlement requires a previously committed durable usage receipt."
                )
            if row["dispatch_claimed_at"] is None:
                raise SpendReservationStateError(
                    "Settlement requires a committed provider dispatch claim."
                )
            expected_snapshot = _pricing_snapshot_payload(row)
            receipt_request_id = receipt["provider_request_id"]
            if _normalize_provider_request_id(receipt_request_id) != receipt_request_id:
                raise SpendReservationConflict(
                    "The durable usage receipt has an invalid provider request ID."
                )
            expected_digest = _usage_receipt_digest(
                row["reservation_id"], row["provider"], row["model"],
                row["idempotency_key"], usage_json, expected_snapshot, receipt_request_id,
            )
            if (
                receipt["provider"] != row["provider"]
                or receipt["model"] != row["model"]
                or receipt["idempotency_key"] != row["idempotency_key"]
                or receipt["usage_json"] != usage_json
                or receipt["pricing_snapshot_json"] != expected_snapshot
                or receipt["receipt_sha256"] != expected_digest
            ):
                raise SpendReservationConflict(
                    "The durable usage receipt does not match reservation identity, usage, or pricing."
                )
            self._assert_provider_evidence_compatible_with_usage(
                connection,
                row,
                usage,
                receipt_request_id,
                evidence_id=reconciliation_evidence_id,
            )
            if row['status'] in {'committed','overage'}:
                if row['usage_json'] == usage_json:
                    overage = row['status'] == 'overage'
                    if settled_by != "provider_executor":
                        replay_details = {"receipt_sha256": receipt["receipt_sha256"]}
                        if reconciliation_reference is not None:
                            replay_details["reconciliation_reference"] = reconciliation_reference
                        if reconciliation_evidence_id is not None:
                            replay_details["provider_evidence_id"] = reconciliation_evidence_id
                        self._event(
                            connection,
                            reservation.reservation_id,
                            "usage_receipt_reconciliation_replayed",
                            _safe_actor(settled_by),
                            replay_details,
                            timestamp,
                        )
                    connection.commit()
                    if overage:
                        raise ProviderBudgetExceeded('Reported usage exceeded its reserved maximum.')
                    return
                raise SpendReservationConflict('A settled reservation cannot be changed.')
            if row['status'] != 'reserved':
                raise SpendReservationStateError('Only a reserved request can be settled.')
            if row['provider'] == 'deepseek' and row['pricing_dispatched_at'] is None:
                raise RateCardUnavailable(
                    'DeepSeek settlement requires a dispatch-time pricing snapshot.'
                )
            cache_write_30m = usage.cache_write_30m_tokens or 0
            cache_write_12h = usage.cache_write_12h_tokens or 0
            if usage.cache_write_30m_tokens is None:
                generic_cache_write = usage.cache_write_input_tokens
            else:
                generic_cache_write = 0
            if generic_cache_write and row['pricing_cache_write_micro_usd_per_million'] == 0:
                raise RateCardUnavailable(
                    'A positive generic cache-write usage count has no approved price.'
                )
            if cache_write_30m and row['pricing_cache_write_30m_micro_usd_per_million'] == 0:
                raise RateCardUnavailable(
                    'A positive 30-minute cache-write usage count has no approved price.'
                )
            if cache_write_12h and row['pricing_cache_write_12h_micro_usd_per_million'] == 0:
                raise RateCardUnavailable(
                    'A positive 12-hour cache-write usage count has no approved price.'
                )
            ordinary_input = (
                usage.input_tokens
                - usage.cached_input_tokens
                - usage.cache_write_input_tokens
            )
            actual = _cost_micro_usd((
                (ordinary_input, row['pricing_input_micro_usd_per_million']),
                (usage.cached_input_tokens, row['pricing_cached_input_micro_usd_per_million']),
                (generic_cache_write, row['pricing_cache_write_micro_usd_per_million']),
                (cache_write_30m, row['pricing_cache_write_30m_micro_usd_per_million']),
                (cache_write_12h, row['pricing_cache_write_12h_micro_usd_per_million']),
                (usage.output_tokens, row['pricing_output_micro_usd_per_million']),
            ))
            overage = (usage.input_tokens > row['input_token_ceiling']
                       or usage.output_tokens > row['output_token_ceiling']
                       or actual > row['reserved_cost_micro_usd'])
            status = 'overage' if overage else 'committed'
            connection.execute("""UPDATE provider_spend_reservations SET status=?,
                actual_cost_micro_usd=?,usage_json=?,settled_at=?
                WHERE reservation_id=? AND status='reserved'""",
                (status,actual,usage_json,timestamp,reservation.reservation_id))
            settlement_details = {
                'status':status,
                'actual_cost_micro_usd':actual,
                'reserved_cost_micro_usd':row['reserved_cost_micro_usd'],
                'usage':json.loads(usage_json),
            }
            if reconciliation_reference is not None:
                settlement_details["reconciliation_reference"] = reconciliation_reference
            if reconciliation_evidence_id is not None:
                settlement_details["provider_evidence_id"] = reconciliation_evidence_id
            self._event(
                connection,
                reservation.reservation_id,
                'reservation_settled',
                _safe_actor(settled_by),
                settlement_details,
                timestamp,
            )
            connection.commit()
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()
        if overage:
            raise ProviderBudgetExceeded('Reported usage exceeded its reserved maximum.')

    def _admin_reconcile_usage_receipt(
        self,
        reservation_id: str,
        *,
        reconciled_by: str,
        reconciliation_reference: str,
        reconciliation_evidence_id: str | None = None,
    ) -> dict[str, Any]:
        """Settle a persisted receipt without provider I/O or another consent grant."""
        actor = _safe_actor(reconciled_by)
        if (
            not isinstance(reconciliation_reference, str)
            or not _SHA_REFERENCE.fullmatch(reconciliation_reference)
        ):
            raise ValueError("reconciliation_reference must be a durable 8-256 character reference.")
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT * FROM provider_spend_reservations WHERE reservation_id=?",
                (reservation_id,),
            ).fetchone()
            if row is None:
                raise SpendReservationNotFound("Spend reservation was not found.")
            receipt = connection.execute(
                "SELECT * FROM provider_spend_usage_receipts WHERE reservation_id=?",
                (reservation_id,),
            ).fetchone()
        if receipt is None:
            raise SpendReservationStateError(
                "No durable usage receipt exists; the reservation remains unresolved."
            )
        if (
            receipt["provider"] != row["provider"]
            or receipt["model"] != row["model"]
            or receipt["idempotency_key"] != row["idempotency_key"]
            or (
                _normalize_provider_request_id(receipt["provider_request_id"])
                != receipt["provider_request_id"]
            )
            or receipt["pricing_snapshot_json"] != _pricing_snapshot_payload(row)
            or receipt["receipt_sha256"] != _usage_receipt_digest(
                row["reservation_id"], row["provider"], row["model"],
                row["idempotency_key"], receipt["usage_json"],
                receipt["pricing_snapshot_json"], receipt["provider_request_id"],
            )
        ):
            raise SpendReservationConflict("The stored usage receipt failed integrity validation.")
        try:
            usage_data = json.loads(receipt["usage_json"])
            if not isinstance(usage_data, dict) or set(usage_data) != set(TokenUsage.__dataclass_fields__):
                raise ValueError("Unexpected usage fields.")
            usage = TokenUsage(**usage_data)
        except (TypeError, ValueError, json.JSONDecodeError):
            raise SpendReservationStateError("The stored usage receipt is malformed.") from None
        reservation = SpendReservation(
            reservation_id=row["reservation_id"],
            provider=row["provider"],
            model=row["model"],
            task_id=row["task_id"],
            idempotency_key=row["idempotency_key"],
            max_cost_micro_usd=row["reserved_cost_micro_usd"],
        )
        try:
            self._settle_recorded_usage(
                reservation,
                usage,
                settled_by=actor,
                reconciliation_reference=reconciliation_reference,
                reconciliation_evidence_id=reconciliation_evidence_id,
            )
        except ProviderBudgetExceeded:
            # Overage is a committed accounting outcome, not a failed recovery.
            # _settle_recorded_usage has already persisted status, cost and event.
            pass
        result = self._admin_get_reservation(reservation_id)
        if result is None:
            raise SpendReservationNotFound("Spend reservation was not found after reconciliation.")
        return result

    def _admin_usage_receipt_view(
        self,
        receipt_row: sqlite3.Row,
        reservation_row: sqlite3.Row | None,
    ) -> dict[str, Any]:
        """Return an owner-safe receipt view without treating stored JSON as trusted."""
        result = dict(receipt_row)
        usage_json = result.pop("usage_json")
        pricing_snapshot_json = result.pop("pricing_snapshot_json")
        result["provider_client_request_id"] = (
            openai_client_request_id(reservation_row["reservation_id"])
            if reservation_row is not None
            and reservation_row["provider"] == "openai"
            and reservation_row["dispatch_claimed_at"] is not None
            else None
        )
        candidate_request_id = result.get("provider_request_id")
        result["provider_request_id"] = None
        result["usage"] = None
        result["pricing_snapshot"] = None
        result["integrity_status"] = "invalid"

        if reservation_row is None:
            result["integrity_error"] = "reservation_missing"
            return result
        if (
            result["reservation_id"] != reservation_row["reservation_id"]
            or result["provider"] != reservation_row["provider"]
            or result["model"] != reservation_row["model"]
            or result["idempotency_key"] != reservation_row["idempotency_key"]
        ):
            result["integrity_error"] = "reservation_identity_mismatch"
            return result

        if (
            _normalize_provider_request_id(candidate_request_id)
            != candidate_request_id
        ):
            result["integrity_error"] = "invalid_provider_request_id"
            return result

        try:
            usage_data = json.loads(usage_json)
            if (
                not isinstance(usage_data, dict)
                or set(usage_data) != set(TokenUsage.__dataclass_fields__)
            ):
                raise ValueError("Unexpected usage receipt fields.")
            usage = TokenUsage(**usage_data)
            # Require the exact canonical representation. This rejects duplicate keys,
            # non-canonical numeric forms, and other ambiguous serialized receipts.
            if _usage_payload(usage) != usage_json:
                raise ValueError("Non-canonical usage receipt.")
        except (TypeError, ValueError, json.JSONDecodeError):
            result["integrity_error"] = "malformed_usage_json"
            return result

        expected_snapshot = _pricing_snapshot_payload(reservation_row)
        if pricing_snapshot_json != expected_snapshot:
            result["integrity_error"] = "pricing_snapshot_mismatch"
            return result

        expected_digest = _usage_receipt_digest(
            result["reservation_id"],
            result["provider"],
            result["model"],
            result["idempotency_key"],
            usage_json,
            expected_snapshot,
            candidate_request_id,
        )
        if result["receipt_sha256"] != expected_digest:
            result["integrity_error"] = "receipt_digest_mismatch"
            return result

        result["provider_request_id"] = candidate_request_id
        result["usage"] = usage_data
        result["pricing_snapshot"] = json.loads(expected_snapshot)
        result["integrity_status"] = "valid"
        result["integrity_error"] = None
        return result

    def _admin_get_usage_receipt(self, reservation_id: str) -> dict[str, Any] | None:
        with closing(self._connect()) as connection:
            receipt_row = connection.execute(
                "SELECT * FROM provider_spend_usage_receipts WHERE reservation_id=?",
                (reservation_id,),
            ).fetchone()
            if receipt_row is None:
                return None
            reservation_row = connection.execute(
                "SELECT * FROM provider_spend_reservations WHERE reservation_id=?",
                (reservation_id,),
            ).fetchone()
        return self._admin_usage_receipt_view(receipt_row, reservation_row)

    def _admin_pending_usage_receipts(self, limit: int = 100) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000.")
        with closing(self._connect()) as connection:
            receipt_rows = connection.execute(
                """SELECT u.*
                FROM provider_spend_usage_receipts u
                JOIN provider_spend_reservations r USING(reservation_id)
                WHERE r.status='reserved'
                ORDER BY u.recorded_at
                LIMIT ?""",
                (limit,),
            ).fetchall()
            results = []
            for receipt_row in receipt_rows:
                reservation_row = connection.execute(
                    "SELECT * FROM provider_spend_reservations WHERE reservation_id=?",
                    (receipt_row["reservation_id"],),
                ).fetchone()
                item = self._admin_usage_receipt_view(receipt_row, reservation_row)
                item["status"] = reservation_row["status"] if reservation_row is not None else "unknown"
                results.append(item)
        return results

    def _admin_provider_evidence_view(
        self,
        evidence_row: sqlite3.Row,
        reservation_row: sqlite3.Row | None,
    ) -> dict[str, Any]:
        """Decode and integrity-check owner-recorded provider evidence without trusting it."""
        result = dict(evidence_row)
        usage_json = result.pop("usage_json")
        result["provider_client_request_id"] = (
            openai_client_request_id(reservation_row["reservation_id"])
            if reservation_row is not None
            and reservation_row["provider"] == "openai"
            and reservation_row["dispatch_claimed_at"] is not None
            else None
        )
        candidate_request_id = result.get("provider_request_id")
        result["provider_request_id"] = None
        result["usage"] = None
        result["integrity_status"] = "invalid"
        result["authenticity"] = "owner_attested_not_provider_signed"

        if reservation_row is None:
            result["integrity_error"] = "reservation_missing"
            return result
        if (
            result["evidence_source"] not in {
                "provider_console",
                "provider_usage_export",
                "provider_support_case",
                "provider_invoice",
            }
            or result["disposition"] not in {
                "usage_confirmed", "not_billed_confirmed", "inconclusive"
            }
        ):
            result["integrity_error"] = "unsupported_evidence_type"
            return result
        if (
            result["evidence_source"] == "provider_invoice"
            and result["disposition"] == "not_billed_confirmed"
        ):
            result["integrity_error"] = "unsupported_evidence_source_disposition"
            return result
        if (
            not isinstance(result["evidence_reference"], str)
            or not _SHA_REFERENCE.fullmatch(result["evidence_reference"])
        ):
            result["integrity_error"] = "invalid_evidence_reference"
            return result
        if (
            result["reservation_id"] != reservation_row["reservation_id"]
            or result["provider"] != reservation_row["provider"]
            or result["model"] != reservation_row["model"]
        ):
            result["integrity_error"] = "reservation_identity_mismatch"
            return result
        if (
            _normalize_provider_request_id(candidate_request_id)
            != candidate_request_id
        ):
            result["integrity_error"] = "invalid_provider_request_id"
            return result
        minimum_evidence_time = (
            reservation_row["dispatch_claimed_at"]
            if reservation_row["dispatch_claimed_at"] is not None
            else reservation_row["reserved_at"]
        )
        try:
            checked_time = datetime.fromisoformat(result["checked_at"])
            minimum_time = datetime.fromisoformat(minimum_evidence_time)
            recorded_time = datetime.fromisoformat(result["recorded_at"])
            if _now(checked_time) < _now(minimum_time):
                result["integrity_error"] = "provider_evidence_predates_dispatch"
                return result
            if _now(checked_time) > _now(recorded_time):
                result["integrity_error"] = "provider_evidence_from_future"
                return result
        except (TypeError, ValueError):
            result["integrity_error"] = "invalid_evidence_timestamp"
            return result

        usage_data = None
        if result["disposition"] == "usage_confirmed":
            try:
                usage_data = json.loads(usage_json)
                if (
                    not isinstance(usage_data, dict)
                    or set(usage_data) != set(TokenUsage.__dataclass_fields__)
                ):
                    raise ValueError("Unexpected provider usage fields.")
                usage = TokenUsage(**usage_data)
                if _usage_payload(usage) != usage_json:
                    raise ValueError("Non-canonical provider usage JSON.")
            except (TypeError, ValueError, json.JSONDecodeError):
                result["integrity_error"] = "malformed_provider_usage"
                return result
        elif usage_json is not None:
            result["integrity_error"] = "unexpected_provider_usage"
            return result

        expected_digest = _provider_evidence_digest(
            result["evidence_id"],
            result["reservation_id"],
            result["provider"],
            result["model"],
            result["evidence_source"],
            result["disposition"],
            result["evidence_reference"],
            candidate_request_id,
            usage_json,
            result["checked_at"],
            result["recorded_by"],
            result["recorded_at"],
        )
        if result["evidence_sha256"] != expected_digest:
            result["integrity_error"] = "evidence_digest_mismatch"
            return result

        result["provider_request_id"] = candidate_request_id
        result["usage"] = usage_data
        result["integrity_status"] = "valid"
        result["integrity_error"] = None
        return result

    def _admin_record_provider_usage_evidence(
        self,
        reservation_id: str,
        *,
        evidence_source: str,
        disposition: str,
        evidence_reference: str,
        provider_request_id: str | None,
        usage: TokenUsage | None,
        checked_at: datetime,
        recorded_by: str,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        """Append an owner-attested provider-console/usage evidence record."""
        allowed_sources = {
            "provider_console",
            "provider_usage_export",
            "provider_support_case",
            "provider_invoice",
        }
        allowed_dispositions = {
            "usage_confirmed",
            "not_billed_confirmed",
            "inconclusive",
        }
        if evidence_source not in allowed_sources:
            raise ValueError("Unsupported provider evidence source.")
        if disposition not in allowed_dispositions:
            raise ValueError("Unsupported provider evidence disposition.")
        if disposition == "not_billed_confirmed" and evidence_source == "provider_invoice":
            raise ValueError(
                "An aggregate provider invoice cannot establish that one specific request was not billed."
            )
        if (
            not isinstance(evidence_reference, str)
            or not _SHA_REFERENCE.fullmatch(evidence_reference)
        ):
            raise ValueError("evidence_reference must be a durable 8-256 character reference.")
        if provider_request_id is not None:
            normalized_request_id = _normalize_provider_request_id(provider_request_id)
            if normalized_request_id != provider_request_id:
                raise ValueError("provider_request_id is malformed or exceeds 256 characters.")
        if disposition == "usage_confirmed":
            if not isinstance(usage, TokenUsage):
                raise ValueError("usage_confirmed evidence requires validated provider usage counters.")
        elif usage is not None:
            raise ValueError("Only usage_confirmed evidence may contain usage counters.")
        if not isinstance(checked_at, datetime):
            raise ValueError("checked_at must be a timezone-aware datetime.")
        checked_timestamp = _iso(_now(checked_at))
        actor = _safe_actor(recorded_by)
        timestamp = _iso(_now(now))
        if _now(datetime.fromisoformat(checked_timestamp)) > _now(
            datetime.fromisoformat(timestamp)
        ):
            raise ValueError("checked_at cannot be later than the evidence recording time.")
        evidence_id = uuid.uuid4().hex
        usage_json = _usage_payload(usage) if usage is not None else None

        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            reservation = connection.execute(
                "SELECT * FROM provider_spend_reservations WHERE reservation_id=?",
                (reservation_id,),
            ).fetchone()
            if reservation is None:
                raise SpendReservationNotFound("Spend reservation was not found.")
            if reservation["status"] not in {"reserved", "committed", "overage"}:
                raise SpendReservationStateError(
                    "External evidence can only be attached to unresolved or settled, non-released reservations."
                )
            reservation_time = datetime.fromisoformat(reservation["reserved_at"])
            if _now(checked_at) < _now(reservation_time):
                raise ValueError("checked_at cannot predate the provider reservation.")
            if reservation["dispatch_claimed_at"] is not None:
                dispatch_time = datetime.fromisoformat(reservation["dispatch_claimed_at"])
                if _now(checked_at) < _now(dispatch_time):
                    raise ValueError("checked_at cannot predate the provider dispatch claim.")
            if disposition == "usage_confirmed" and reservation["dispatch_claimed_at"] is None:
                raise SpendReservationStateError(
                    "Provider usage evidence requires a committed dispatch claim."
                )
            receipt = connection.execute(
                "SELECT 1 FROM provider_spend_usage_receipts WHERE reservation_id=?",
                (reservation_id,),
            ).fetchone()
            if receipt is not None and disposition == "not_billed_confirmed":
                raise SpendReservationConflict(
                    "A reservation with a durable usage receipt cannot be marked not billed."
                )

            digest = _provider_evidence_digest(
                evidence_id,
                reservation_id,
                reservation["provider"],
                reservation["model"],
                evidence_source,
                disposition,
                evidence_reference,
                provider_request_id,
                usage_json,
                checked_timestamp,
                actor,
                timestamp,
            )
            connection.execute(
                """INSERT INTO provider_spend_external_evidence(
                    evidence_id,reservation_id,provider,model,evidence_source,disposition,
                    evidence_reference,provider_request_id,usage_json,checked_at,recorded_by,
                    recorded_at,evidence_sha256
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    evidence_id,
                    reservation_id,
                    reservation["provider"],
                    reservation["model"],
                    evidence_source,
                    disposition,
                    evidence_reference,
                    provider_request_id,
                    usage_json,
                    checked_timestamp,
                    actor,
                    timestamp,
                    digest,
                ),
            )
            self._event(
                connection,
                reservation_id,
                "provider_usage_evidence_recorded",
                actor,
                {
                    "evidence_id": evidence_id,
                    "evidence_source": evidence_source,
                    "disposition": disposition,
                    "evidence_reference": evidence_reference,
                    "provider_request_id": provider_request_id,
                    "evidence_sha256": digest,
                    "authenticity": "owner_attested_not_provider_signed",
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

        result = self._admin_get_provider_usage_evidence(evidence_id)
        if result is None:
            raise SpendReservationNotFound("Provider evidence was not found after recording.")
        return result

    def _admin_get_provider_usage_evidence(self, evidence_id: str) -> dict[str, Any] | None:
        with closing(self._connect()) as connection:
            evidence = connection.execute(
                "SELECT * FROM provider_spend_external_evidence WHERE evidence_id=?",
                (evidence_id,),
            ).fetchone()
            if evidence is None:
                return None
            reservation = connection.execute(
                "SELECT * FROM provider_spend_reservations WHERE reservation_id=?",
                (evidence["reservation_id"],),
            ).fetchone()
        return self._admin_provider_evidence_view(evidence, reservation)

    def _admin_list_provider_usage_evidence(
        self,
        reservation_id: str,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100.")
        with closing(self._connect()) as connection:
            reservation = connection.execute(
                "SELECT * FROM provider_spend_reservations WHERE reservation_id=?",
                (reservation_id,),
            ).fetchone()
            if reservation is None:
                raise SpendReservationNotFound("Spend reservation was not found.")
            rows = connection.execute(
                """SELECT * FROM provider_spend_external_evidence
                WHERE reservation_id=? ORDER BY recorded_at DESC, rowid DESC LIMIT ?""",
                (reservation_id, limit),
            ).fetchall()
        return [
            self._admin_provider_evidence_view(row, reservation)
            for row in rows
        ]

    def _admin_all_provider_usage_evidence(
        self,
        reservation_id: str,
    ) -> list[dict[str, Any]]:
        """Read the complete owner evidence history; safety decisions must not use a truncated view."""
        with closing(self._connect()) as connection:
            reservation = connection.execute(
                "SELECT * FROM provider_spend_reservations WHERE reservation_id=?",
                (reservation_id,),
            ).fetchone()
            if reservation is None:
                raise SpendReservationNotFound("Spend reservation was not found.")
            rows = connection.execute(
                """SELECT * FROM provider_spend_external_evidence
                WHERE reservation_id=? ORDER BY recorded_at DESC, rowid DESC""",
                (reservation_id,),
            ).fetchall()
        return [
            self._admin_provider_evidence_view(row, reservation)
            for row in rows
        ]

    @staticmethod
    def _admin_provider_evidence_consistency(
        evidence: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Summarize every evidence row; a newer record never silently overrides a conflict."""
        if not evidence:
            return {
                "status": "not_checked",
                "disposition": None,
                "selected_evidence": None,
                "conflict_reasons": [],
            }

        invalid = [
            item for item in evidence
            if item.get("integrity_status") != "valid"
        ]
        if invalid:
            return {
                "status": "integrity_hold",
                "disposition": None,
                "selected_evidence": None,
                "conflict_reasons": ["invalid_evidence_record"],
                "invalid_evidence_ids": [
                    item.get("evidence_id") for item in invalid
                ],
            }

        usage_confirmed = [
            item for item in evidence
            if item["disposition"] == "usage_confirmed"
        ]
        not_billed_confirmed = [
            item for item in evidence
            if item["disposition"] == "not_billed_confirmed"
        ]
        conflict_reasons: list[str] = []

        conflicting_evidence_ids: set[str] = set()
        if usage_confirmed and not_billed_confirmed:
            conflict_reasons.append("usage_and_not_billed_disagree")
            conflicting_evidence_ids.update(
                item["evidence_id"] for item in usage_confirmed + not_billed_confirmed
            )

        request_id_evidence = [
            item for item in evidence
            if item.get("provider_request_id") is not None
        ]
        request_ids = {item["provider_request_id"] for item in request_id_evidence}
        if len(request_ids) > 1:
            conflict_reasons.append("provider_request_id_mismatch")
            conflicting_evidence_ids.update(
                item["evidence_id"] for item in request_id_evidence
            )

        usage_signatures = {
            json.dumps(item["usage"], sort_keys=True, separators=(",", ":"))
            for item in usage_confirmed
        }
        if len(usage_signatures) > 1:
            conflict_reasons.append("provider_usage_mismatch")
            conflicting_evidence_ids.update(
                item["evidence_id"] for item in usage_confirmed
            )

        if conflict_reasons:
            return {
                "status": "conflict",
                "disposition": None,
                "selected_evidence": None,
                "conflict_reasons": conflict_reasons,
                "conflicting_evidence_ids": sorted(conflicting_evidence_ids),
            }

        if usage_confirmed:
            selected = usage_confirmed[0]
        elif not_billed_confirmed:
            selected = not_billed_confirmed[0]
        else:
            # The source list is newest-first. Inconclusive records may add context,
            # but they cannot hide an older, internally consistent definitive finding.
            selected = evidence[0]

        return {
            "status": "consistent",
            "disposition": selected["disposition"],
            "selected_evidence": selected,
            "conflict_reasons": [],
        }

    def _admin_reconciliation_cases(self, limit: int = 100) -> list[dict[str, Any]]:
        """Join unresolved holds, durable receipts and the complete provider evidence journal."""
        unresolved = self._admin_unresolved(limit=limit)
        cases = []
        for reservation in unresolved:
            reservation_id = reservation["reservation_id"]
            receipt = self._admin_get_usage_receipt(reservation_id)
            evidence_history = self._admin_all_provider_usage_evidence(reservation_id)
            evidence = evidence_history[:20]
            evidence_summary = self._admin_provider_evidence_consistency(
                evidence_history
            )
            selected_evidence = evidence_summary["selected_evidence"]

            if receipt is None:
                receipt_state = "missing"
                reconciliation_state = (
                    "dispatch_claimed_without_receipt"
                    if reservation["dispatch_claimed_at"] is not None
                    else "not_dispatch_claimed"
                )
            elif receipt["integrity_status"] != "valid":
                receipt_state = "invalid"
                reconciliation_state = "receipt_integrity_hold"
            else:
                receipt_state = "valid"
                reconciliation_state = "receipt_pending_settlement"

            if evidence_summary["status"] == "integrity_hold":
                external_match = "provider_evidence_integrity_hold"
            elif evidence_summary["status"] == "conflict":
                external_match = "provider_evidence_conflict"
            elif receipt is None:
                external_match = (
                    "provider_usage_confirmed_receipt_missing"
                    if evidence_summary["disposition"] == "usage_confirmed"
                    else (
                        "provider_not_billed_confirmed"
                        if evidence_summary["disposition"] == "not_billed_confirmed"
                        else (
                            "inconclusive"
                            if evidence_summary["disposition"] == "inconclusive"
                            else "not_checked"
                        )
                    )
                )
            elif receipt["integrity_status"] != "valid":
                external_match = "cannot_compare_invalid_receipt"
            elif selected_evidence is None:
                external_match = "not_checked"
            elif selected_evidence["disposition"] == "inconclusive":
                external_match = "inconclusive"
            elif selected_evidence["disposition"] == "not_billed_confirmed":
                external_match = "provider_evidence_conflicts_with_receipt"
            else:
                same_usage = selected_evidence["usage"] == receipt["usage"]
                local_id = receipt["provider_request_id"]
                external_id = selected_evidence["provider_request_id"]
                same_id = not (local_id and external_id) or local_id == external_id
                external_match = (
                    "matched" if same_usage and same_id else "mismatch"
                )

            provider_client_request_id = (
                openai_client_request_id(reservation_id)
                if reservation["provider"] == "openai"
                and reservation["dispatch_claimed_at"] is not None
                else None
            )
            reservation["provider_client_request_id"] = provider_client_request_id

            if evidence_summary["status"] == "integrity_hold":
                next_action = (
                    "Preserve the hold and investigate every integrity-invalid entry in the provider evidence journal."
                )
            elif evidence_summary["status"] == "conflict":
                next_action = (
                    "Preserve the hold; compare all provider dispositions, request IDs and usage counters. Do not choose the newest entry."
                )
            else:
                next_action = {
                    "receipt_pending_settlement": "Compare provider evidence, then reconcile the existing receipt.",
                    "receipt_integrity_hold": "Preserve the hold and investigate the invalid local receipt.",
                    "dispatch_claimed_without_receipt": "Search provider-side records; attach usage-confirmed, not-billed-confirmed, or inconclusive evidence.",
                    "not_dispatch_claimed": "Verify the pre-send state; do not infer provider billing from reservation existence alone.",
                }[reconciliation_state]

            cases.append({
                "reservation": reservation,
                "receipt": receipt,
                "receipt_state": receipt_state,
                "external_evidence": evidence,
                "external_evidence_consistency_status": evidence_summary["status"],
                "external_evidence_conflict_reasons": evidence_summary["conflict_reasons"],
                "external_evidence_conflict_evidence_ids": evidence_summary.get(
                    "conflicting_evidence_ids", []
                ),
                "external_evidence_invalid_ids": evidence_summary.get(
                    "invalid_evidence_ids", []
                ),
                "latest_valid_external_evidence_id": (
                    selected_evidence["evidence_id"]
                    if evidence_summary["status"] == "consistent"
                    and selected_evidence is not None else None
                ),
                "reconciliation_state": reconciliation_state,
                "external_match_status": external_match,
                "provider_client_request_id": provider_client_request_id,
                "provider_request_id": (
                    receipt["provider_request_id"]
                    if receipt and receipt["integrity_status"] == "valid"
                    and receipt["provider_request_id"]
                    else (
                        selected_evidence["provider_request_id"]
                        if evidence_summary["status"] == "consistent"
                        and selected_evidence is not None else None
                    )
                ),
                "next_action": next_action,
            })
        return cases

    def _admin_reconcile_provider_usage_evidence(
        self,
        reservation_id: str,
        *,
        evidence_id: str,
        reconciled_by: str,
    ) -> dict[str, Any]:
        """Import owner-confirmed provider usage when a worker did not persist a local receipt."""
        actor = _safe_actor(reconciled_by)
        if not isinstance(evidence_id, str) or not re.fullmatch(r"[a-f0-9]{32}", evidence_id):
            raise ValueError("evidence_id must be a 32-character lowercase UUID hex value.")
        evidence_history = self._admin_all_provider_usage_evidence(reservation_id)
        evidence_summary = self._admin_provider_evidence_consistency(
            evidence_history
        )
        if evidence_summary["status"] == "integrity_hold":
            raise SpendReservationConflict(
                "The provider evidence journal contains an integrity-invalid record."
            )
        if evidence_summary["status"] == "conflict":
            raise SpendReservationConflict(
                "Conflicting provider evidence records prevent usage reconciliation."
            )
        evidence = next(
            (
                item for item in evidence_history
                if item["evidence_id"] == evidence_id
            ),
            None,
        )
        if evidence is None:
            raise SpendReservationNotFound("Provider evidence was not found for this reservation.")
        if evidence["integrity_status"] != "valid":
            raise SpendReservationConflict("Provider evidence failed its integrity check.")
        if evidence["disposition"] != "usage_confirmed" or evidence["usage"] is None:
            raise SpendReservationStateError(
                "Only usage_confirmed provider evidence can settle a reservation."
            )
        if evidence_summary["disposition"] != "usage_confirmed":
            raise SpendReservationConflict(
                "The complete provider evidence journal does not consistently confirm usage."
            )

        reservation = self._admin_get_reservation(reservation_id)
        if reservation is None:
            raise SpendReservationNotFound("Spend reservation was not found.")
        if reservation["status"] not in {"reserved", "committed", "overage"}:
            raise SpendReservationStateError("Only an unresolved or already-settled reservation can be reconciled.")
        if reservation["dispatch_claimed_at"] is None:
            raise SpendReservationStateError(
                "Provider usage evidence requires a committed provider dispatch claim."
            )
        usage = TokenUsage(**evidence["usage"])
        existing_receipt = self._admin_get_usage_receipt(reservation_id)
        if existing_receipt is not None:
            if existing_receipt["integrity_status"] != "valid":
                raise SpendReservationConflict("The existing local receipt is invalid.")
            if existing_receipt["usage"] != evidence["usage"]:
                raise SpendReservationConflict(
                    "Provider-side usage does not match the durable local receipt."
                )
            local_id = existing_receipt["provider_request_id"]
            external_id = evidence["provider_request_id"]
            if local_id and external_id and local_id != external_id:
                raise SpendReservationConflict(
                    "Provider request ID does not match the durable local receipt."
                )
        else:
            if reservation["status"] in {"committed", "overage"}:
                raise SpendReservationStateError(
                    "An already-settled reservation without its durable receipt cannot be reconciled from new evidence."
                )
            spend_reservation = SpendReservation(
                reservation_id=reservation["reservation_id"],
                provider=reservation["provider"],
                model=reservation["model"],
                task_id=reservation["task_id"],
                idempotency_key=reservation["idempotency_key"],
                max_cost_micro_usd=reservation["reserved_cost_micro_usd"],
            )
            self._record_usage_receipt(
                spend_reservation,
                usage,
                provider_request_id=evidence["provider_request_id"],
                recorded_by=actor,
                provider_evidence_id=evidence_id,
            )

        return self._admin_reconcile_usage_receipt(
            reservation_id,
            reconciled_by=actor,
            reconciliation_reference=evidence["evidence_reference"],
            reconciliation_evidence_id=evidence_id,
        )

    @staticmethod
    def _scope_where(scope_type: str, scope_key: str) -> tuple[str, list[Any]]:
        if scope_type == 'global':
            return ('1=1', [])
        if scope_type == 'provider':
            return ('provider=?', [scope_key])
        if scope_type == 'model':
            provider, separator, model = scope_key.partition('|')
            if not separator or '|' in model:
                raise ValueError('Model scope key must use the exact provider|model format.')
            return ('provider=? AND model=?', [provider, model])
        if scope_type == 'project':
            return ('project_id=?', [scope_key])
        return ('task_id=?', [scope_key])

    @staticmethod
    def _event(connection: sqlite3.Connection, reservation_id: str | None,
                event_type: str, actor: str, details: dict[str, Any], timestamp: str) -> None:
        connection.execute('INSERT INTO provider_spend_events(reservation_id,event_type,actor,details_json,created_at) VALUES(?,?,?,?,?)',
                           (reservation_id,event_type,actor,json.dumps(details,sort_keys=True,separators=(',',':')),timestamp))

    @staticmethod
    def _rate_card(row: sqlite3.Row) -> RateCard:
        return RateCard(**{key:row[key] for key in RateCard.__dataclass_fields__})

    def _cancel_unsent(
        self,
        reservation: SpendReservation,
        reason_code: str,
        *,
        now: datetime | None = None,
    ) -> bool:
        """Release a hold only when trusted wrapper code proves the adapter was not called."""
        if not isinstance(reservation, SpendReservation):
            raise ValueError("reservation must be a SpendReservation.")
        if not isinstance(reason_code, str) or not _REASON_CODE.fullmatch(reason_code):
            raise ValueError("reason_code must be a safe lowercase identifier.")
        timestamp = _iso(_now(now))
        evidence = "pre_send:" + reason_code
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM provider_spend_reservations WHERE reservation_id=?",
                (reservation.reservation_id,),
            ).fetchone()
            if row is None:
                raise SpendReservationNotFound("Spend reservation was not found.")
            receipt = connection.execute(
                "SELECT 1 FROM provider_spend_usage_receipts WHERE reservation_id=?",
                (reservation.reservation_id,),
            ).fetchone()
            if receipt is not None:
                raise SpendReservationStateError(
                    "A reservation with a durable usage receipt cannot be cancelled as unsent."
                )
            if row["dispatch_claimed_at"] is not None:
                raise SpendReservationStateError(
                    "A dispatch-claimed reservation cannot be cancelled as unsent."
                )
            identity = (
                row["provider"],
                row["model"],
                row["task_id"],
                row["idempotency_key"],
                row["reserved_cost_micro_usd"],
            )
            expected = (
                reservation.provider,
                reservation.model,
                reservation.task_id,
                reservation.idempotency_key,
                reservation.max_cost_micro_usd,
            )
            if identity != expected:
                raise SpendReservationConflict("Reservation identity does not match the ledger.")
            if row["status"] == "released":
                if row["release_evidence_ref"] == evidence:
                    connection.commit()
                    return False
                raise SpendReservationConflict("Reservation was released under a different reason.")
            if row["status"] != "reserved":
                raise SpendReservationStateError("Only an outstanding hold can be cancelled before send.")
            connection.execute(
                """UPDATE provider_spend_reservations SET status='released',
                   released_at=?,release_evidence_ref=?
                   WHERE reservation_id=? AND status='reserved'""",
                (timestamp, evidence, reservation.reservation_id),
            )
            self._event(
                connection,
                reservation.reservation_id,
                "reservation_cancelled_before_send",
                "provider_guard",
                {"reason_code": reason_code},
                timestamp,
            )
            connection.commit()
            return True
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()

    def _admin_rate_cards(self, limit: int=100) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError('limit must be between 1 and 1000.')
        with closing(self._connect()) as connection:
            rows = connection.execute(
                "SELECT * FROM provider_rate_cards ORDER BY created_at DESC, provider, model LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def _admin_limits(self) -> list[dict[str, Any]]:
        with closing(self._connect()) as connection:
            rows = connection.execute(
                """
                SELECT scope_type, scope_key, period, limit_micro_usd, updated_by, updated_at
                FROM provider_spend_limits
                ORDER BY
                    CASE scope_type
                        WHEN 'global' THEN 0
                        WHEN 'provider' THEN 1
                        WHEN 'model' THEN 2
                        WHEN 'project' THEN 3
                        ELSE 4
                    END,
                    scope_key,
                    CASE period
                        WHEN 'per_call' THEN 0
                        WHEN 'per_task' THEN 1
                        WHEN 'daily' THEN 2
                        WHEN 'monthly' THEN 3
                        ELSE 4
                    END
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def _admin_get_reservation(self, reservation_id: str) -> dict[str, Any] | None:
        with closing(self._connect()) as connection:
            row = connection.execute("""SELECT reservation_id,idempotency_key,task_id,provider,model,
                rate_card_id,input_token_ceiling,output_token_ceiling,reserved_cost_micro_usd,
                actual_cost_micro_usd,status,usage_json,reserved_at,period_day,period_month,project_id,
                settled_at,released_at,release_evidence_ref,pricing_period,pricing_dispatched_at,
                dispatch_claimed_at,pricing_input_micro_usd_per_million,pricing_cached_input_micro_usd_per_million,
                pricing_cache_write_micro_usd_per_million,pricing_cache_write_30m_micro_usd_per_million,
                pricing_cache_write_12h_micro_usd_per_million,pricing_output_micro_usd_per_million
                FROM provider_spend_reservations
                WHERE reservation_id=?""",(reservation_id,)).fetchone()
        if row is None:
            return None
        result = dict(row)
        result['usage'] = json.loads(result.pop('usage_json')) if result['usage_json'] else None
        result["provider_client_request_id"] = (
            openai_client_request_id(result["reservation_id"])
            if result["provider"] == "openai" and result["dispatch_claimed_at"] is not None
            else None
        )
        return result

    def _admin_unresolved(self, limit: int=100) -> list[dict[str, Any]]:
        if isinstance(limit,bool) or not isinstance(limit,int) or not 1<=limit<=1000:
            raise ValueError('limit must be between 1 and 1000.')
        with closing(self._connect()) as connection:
            rows = connection.execute("""SELECT reservation_id,idempotency_key,task_id,project_id,provider,model,
                reserved_cost_micro_usd,reserved_at,period_day,period_month,pricing_period,
                pricing_dispatched_at,dispatch_claimed_at,
                pricing_input_micro_usd_per_million,pricing_cached_input_micro_usd_per_million,
                pricing_output_micro_usd_per_million
                FROM provider_spend_reservations WHERE status='reserved'
                ORDER BY reserved_at LIMIT ?""",(limit,)).fetchall()
        results = []
        for row in rows:
            item = dict(row)
            item["provider_client_request_id"] = (
                openai_client_request_id(item["reservation_id"])
                if item["provider"] == "openai" and item["dispatch_claimed_at"] is not None
                else None
            )
            results.append(item)
        return results

    def _admin_usage_summary(self) -> dict[str,int]:
        with closing(self._connect()) as connection:
            row = connection.execute("""SELECT
                COALESCE(SUM(CASE WHEN status='reserved' THEN reserved_cost_micro_usd ELSE 0 END),0) AS outstanding_micro_usd,
                COALESCE(SUM(CASE WHEN status='committed' THEN actual_cost_micro_usd ELSE 0 END),0) AS committed_micro_usd,
                COALESCE(SUM(CASE WHEN status='overage' THEN actual_cost_micro_usd ELSE 0 END),0) AS overage_micro_usd,
                SUM(CASE WHEN status='reserved' THEN 1 ELSE 0 END) AS unresolved_count
                FROM provider_spend_reservations""").fetchone()
        return {key:int(row[key] or 0) for key in row.keys()}

class ProviderSpendAdmin:
    """Privileged operations. Never pass this object to a model agent or worker."""
    def __init__(self, ledger: ProviderSpendLedger) -> None:
        self._ledger = ledger
    def add_rate_card(self, **kwargs: Any) -> RateCard:
        return self._ledger._admin_add_rate_card(**kwargs)
    def set_limit(self, **kwargs: Any) -> SpendBudget:
        return self._ledger._admin_set_limit(**kwargs)
    def revoke_rate_card(self, rate_card_id: str, *, revoked_by: str) -> bool:
        return self._ledger._admin_revoke_rate_card(rate_card_id,revoked_by=revoked_by)
    def release_unresolved(
        self,
        reservation_id: str,
        *,
        released_by: str,
        evidence_ref: str,
        provider_evidence_id: str | None = None,
    ) -> bool:
        return self._ledger._admin_release(
            reservation_id,
            released_by=released_by,
            evidence_ref=evidence_ref,
            provider_evidence_id=provider_evidence_id,
        )
    def get_reservation(self, reservation_id: str) -> dict[str,Any] | None:
        return self._ledger._admin_get_reservation(reservation_id)
    def list_unresolved(self, limit: int=100) -> list[dict[str,Any]]:
        return self._ledger._admin_unresolved(limit)
    def list_rate_cards(self, limit: int=100) -> list[dict[str, Any]]:
        return self._ledger._admin_rate_cards(limit)
    def list_limits(self) -> list[dict[str, Any]]:
        return self._ledger._admin_limits()
    def usage_summary(self) -> dict[str,int]:
        return self._ledger._admin_usage_summary()
    def get_usage_receipt(self, reservation_id: str) -> dict[str, Any] | None:
        return self._ledger._admin_get_usage_receipt(reservation_id)
    def list_pending_usage_receipts(self, limit: int = 100) -> list[dict[str, Any]]:
        return self._ledger._admin_pending_usage_receipts(limit)
    def reconcile_usage_receipt(
        self,
        reservation_id: str,
        *,
        reconciled_by: str,
        reconciliation_reference: str,
    ) -> dict[str, Any]:
        return self._ledger._admin_reconcile_usage_receipt(
            reservation_id,
            reconciled_by=reconciled_by,
            reconciliation_reference=reconciliation_reference,
        )
    def record_provider_usage_evidence(
        self,
        reservation_id: str,
        **kwargs: Any,
    ) -> dict[str, Any]:
        return self._ledger._admin_record_provider_usage_evidence(
            reservation_id, **kwargs
        )
    def get_provider_usage_evidence(
        self,
        evidence_id: str,
    ) -> dict[str, Any] | None:
        return self._ledger._admin_get_provider_usage_evidence(evidence_id)
    def list_provider_usage_evidence(
        self,
        reservation_id: str,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        return self._ledger._admin_list_provider_usage_evidence(
            reservation_id, limit=limit
        )
    def reconciliation_cases(self, limit: int = 100) -> list[dict[str, Any]]:
        return self._ledger._admin_reconciliation_cases(limit=limit)
    def reconcile_provider_usage_evidence(
        self,
        reservation_id: str,
        *,
        evidence_id: str,
        reconciled_by: str,
    ) -> dict[str, Any]:
        return self._ledger._admin_reconcile_provider_usage_evidence(
            reservation_id,
            evidence_id=evidence_id,
            reconciled_by=reconciled_by,
        )

class ProviderSpendExecutor:
    """Narrow worker capability: reserve, claim one dispatch, settle and cancel only when unsent.

    It cannot administer rate cards, budgets, owner reconciliation or evidence-backed release.
    """
    def __init__(self, ledger: ProviderSpendLedger) -> None:
        self._ledger = ledger
    def reserve(self, provider: str, model: str, request: Any, task_id: str,
                idempotency_key: str, *, now: datetime | None=None) -> SpendReservation:
        return self._ledger._reserve(provider,model,request,task_id,idempotency_key,now=now)
    def mark_dispatched(
        self,
        reservation: SpendReservation,
        *,
        now: datetime | None = None,
    ) -> bool:
        """Claim the reservation's single provider handoff; False means another claim exists."""
        return self._ledger._mark_dispatched(reservation, now=now)
    def settle(
        self,
        reservation: SpendReservation,
        usage: TokenUsage,
        *,
        provider_request_id: str | None = None,
    ) -> None:
        """Persist usage and its optional provider request ID after a dispatch claim."""
        self._ledger._settle(
            reservation, usage, provider_request_id=provider_request_id
        )
    def cancel_unsent(self, reservation: SpendReservation, reason_code: str) -> bool:
        """Release only before dispatch claim when the wrapper proves no adapter call occurred."""
        return self._ledger._cancel_unsent(reservation,reason_code)

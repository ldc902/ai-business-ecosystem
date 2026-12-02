from __future__ import annotations

import json
import re
import sqlite3
import uuid
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_CEILING, localcontext
from typing import Any
from urllib.parse import urlsplit

from .approvals import ApprovalExecutor
from .config import ensure_database_directory
from .provider_dispatch import PROVIDER_IDS, ProviderDispatchPolicyError, ProviderDispatchPolicyLedger


_PRICE_FIELDS = (
    "input_usd_per_million",
    "cached_input_usd_per_million",
    "cache_write_30m_usd_per_million",
    "cache_write_12h_usd_per_million",
    "output_usd_per_million",
)
_MODEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$")
_ACTOR = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_RATE_MAX = Decimal("1000000")
_FX_MAX = Decimal("1000000000")
_PRICE_SOURCE_HOSTS = {
    "openai": ("openai.com",),
    "anthropic": ("anthropic.com",),
    "google_gemini": ("google.dev", "google.com"),
    "deepseek": ("deepseek.com",),
    "groq": ("groq.com",),
    "meta": ("meta.com", "llama.com"),
}
_DECIMAL_CONTEXT_PRECISION = 50


class ProviderPricingError(ValueError):
    """A price schedule, usage quote or settlement binding is invalid or unavailable."""


@dataclass(frozen=True, slots=True)
class ProviderCostQuote:
    pricing_schedule_id: str
    provider_name: str
    model_name: str
    price_version: int
    input_tokens: int
    cached_input_tokens: int
    cache_write_30m_tokens: int
    cache_write_12h_tokens: int
    output_tokens: int
    usd_cost: str
    usd_vnd_rate: str
    estimated_cost_vnd_minor: int
    rounding_policy: str = "ceil_to_whole_vnd"

    def __repr__(self) -> str:
        return (
            "ProviderCostQuote("
            f"pricing_schedule_id={self.pricing_schedule_id!r}, "
            f"provider_name={self.provider_name!r}, model_name={self.model_name!r}, "
            f"price_version={self.price_version}, usd_cost={self.usd_cost!r}, "
            f"estimated_cost_vnd_minor={self.estimated_cost_vnd_minor}, "
            f"rounding_policy={self.rounding_policy!r})"
        )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _decimal(value: Any, field: str, *, allow_zero: bool = True, maximum: Decimal = _RATE_MAX) -> Decimal:
    if isinstance(value, (bool, float)) or not isinstance(value, (str, int, Decimal)):
        raise ProviderPricingError(f"{field} must be supplied as an exact decimal string or integer.")
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ProviderPricingError(f"{field} is not a valid decimal.") from None
    if not parsed.is_finite() or parsed < 0 or (not allow_zero and parsed == 0) or parsed > maximum:
        raise ProviderPricingError(f"{field} is outside the supported range.")
    return parsed


def _decimal_text(value: Decimal) -> str:
    return format(value.normalize(), "f")


def _count(value: Any, field: str, *, maximum: int = 1_000_000) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= maximum:
        raise ProviderPricingError(f"{field} must be an integer between 0 and {maximum}.")
    return value


def _source_url(provider: str, value: Any) -> str:
    if not isinstance(value, str) or len(value) > 2048:
        raise ProviderPricingError("source_url must be an HTTPS URL from the provider's official documentation.")
    try:
        parsed = urlsplit(value)
        hostname = (parsed.hostname or "").lower().rstrip(".")
    except ValueError:
        hostname = ""
        parsed = None
    allowed = _PRICE_SOURCE_HOSTS[provider]
    if (
        parsed is None
        or parsed.scheme != "https"
        or not hostname
        or parsed.username is not None
        or parsed.password is not None
        or not any(hostname == host or hostname.endswith("." + host) for host in allowed)
    ):
        raise ProviderPricingError("source_url must use the provider's official HTTPS documentation domain.")
    return value


def _compute_quote(
    *,
    pricing_schedule_id: str,
    provider_name: str,
    model_name: str,
    price_version: int,
    rates: dict[str, Any],
    usd_vnd_rate: str,
    input_tokens: int,
    cached_input_tokens: int,
    cache_write_30m_tokens: int,
    cache_write_12h_tokens: int,
    output_tokens: int,
) -> ProviderCostQuote:
    input_count = _count(input_tokens, "input_tokens")
    cached = _count(cached_input_tokens, "cached_input_tokens")
    write_30m = _count(cache_write_30m_tokens, "cache_write_30m_tokens")
    write_12h = _count(cache_write_12h_tokens, "cache_write_12h_tokens")
    output_count = _count(output_tokens, "output_tokens", maximum=16_384)
    if cached + write_30m + write_12h > input_count:
        raise ProviderPricingError("Cached and cache-write counts exceed total input tokens.")

    ordinary_input = input_count - cached - write_30m - write_12h

    input_rate = Decimal(rates["input_usd_per_million"])
    cached_rate = Decimal(rates["cached_input_usd_per_million"])
    output_rate = Decimal(rates["output_usd_per_million"])
    write_30m_rate = rates.get("cache_write_30m_usd_per_million")
    write_12h_rate = rates.get("cache_write_12h_usd_per_million")

    if write_30m and write_30m_rate is None:
        raise ProviderPricingError("This schedule has no verified 30-minute cache-write price.")
    if write_12h and write_12h_rate is None:
        raise ProviderPricingError("This schedule has no verified 12-hour cache-write price.")

    with localcontext() as ctx:
        ctx.prec = _DECIMAL_CONTEXT_PRECISION
        usd_numerator = (
            Decimal(ordinary_input) * input_rate
            + Decimal(cached) * cached_rate
            + Decimal(write_30m) * Decimal(write_30m_rate or "0")
            + Decimal(write_12h) * Decimal(write_12h_rate or "0")
            + Decimal(output_count) * output_rate
        )
        usd_cost = usd_numerator / Decimal(1_000_000)
        fx = Decimal(usd_vnd_rate)
        vnd_cost = int((usd_cost * fx).to_integral_value(rounding=ROUND_CEILING))

    return ProviderCostQuote(
        pricing_schedule_id=pricing_schedule_id,
        provider_name=provider_name,
        model_name=model_name,
        price_version=price_version,
        input_tokens=input_count,
        cached_input_tokens=cached,
        cache_write_30m_tokens=write_30m,
        cache_write_12h_tokens=write_12h,
        output_tokens=output_count,
        usd_cost=_decimal_text(usd_cost),
        usd_vnd_rate=usd_vnd_rate,
        estimated_cost_vnd_minor=vnd_cost,
    )


class ProviderModelPricingLedger:
    """Owner-confirmed, append-only price schedules and reservation-bound price snapshots.

    No model price or FX rate is pre-seeded. Each configured schedule must identify an
    official HTTPS source and an explicit owner attestation. Rates are exact decimal strings
    in USD per million tokens; exchange rate is VND per USD. Calculations use Decimal and
    round upward to the next whole VND dong.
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
                CREATE TABLE IF NOT EXISTS provider_model_price_schedules (
                    pricing_schedule_id TEXT PRIMARY KEY,
                    provider_name TEXT NOT NULL,
                    model_name TEXT NOT NULL,
                    price_version INTEGER NOT NULL CHECK(price_version >= 1),
                    input_usd_per_million TEXT NOT NULL,
                    cached_input_usd_per_million TEXT NOT NULL,
                    cache_write_30m_usd_per_million TEXT,
                    cache_write_12h_usd_per_million TEXT,
                    output_usd_per_million TEXT NOT NULL,
                    usd_vnd_rate TEXT NOT NULL,
                    source_url TEXT NOT NULL,
                    fx_source_url TEXT NOT NULL,
                    owner_confirmed INTEGER NOT NULL CHECK(owner_confirmed IN (0, 1)),
                    actor TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(provider_name, model_name, price_version)
                );

                CREATE TABLE IF NOT EXISTS provider_model_price_events (
                    event_id TEXT PRIMARY KEY,
                    pricing_schedule_id TEXT NOT NULL,
                    provider_name TEXT NOT NULL,
                    model_name TEXT NOT NULL,
                    price_version INTEGER NOT NULL,
                    event_type TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS provider_dispatch_pricing_bindings (
                    reservation_id TEXT PRIMARY KEY,
                    pricing_schedule_id TEXT NOT NULL,
                    provider_name TEXT NOT NULL,
                    model_name TEXT NOT NULL,
                    price_version INTEGER NOT NULL,
                    rate_snapshot_json TEXT NOT NULL,
                    estimated_cost_vnd_minor INTEGER NOT NULL CHECK(estimated_cost_vnd_minor >= 0),
                    created_by TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

            # Migrate an early Stage 65 schedule table that did not store FX provenance.
            # Keep existing rows untouched; _schedule_from_row treats a blank FX source as unconfirmed.
            existing_columns = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(provider_model_price_schedules)")
            }
            if "fx_source_url" not in existing_columns:
                conn.execute(
                    "ALTER TABLE provider_model_price_schedules "
                    "ADD COLUMN fx_source_url TEXT NOT NULL DEFAULT ''"
                )

            conn.executescript(
                """
                CREATE TRIGGER IF NOT EXISTS provider_model_price_schedules_no_update
                BEFORE UPDATE ON provider_model_price_schedules
                BEGIN
                    SELECT RAISE(ABORT, 'provider model price schedules are append-only');
                END;

                CREATE TRIGGER IF NOT EXISTS provider_model_price_schedules_no_delete
                BEFORE DELETE ON provider_model_price_schedules
                BEGIN
                    SELECT RAISE(ABORT, 'provider model price schedules are append-only');
                END;

                CREATE TRIGGER IF NOT EXISTS provider_model_price_events_no_update
                BEFORE UPDATE ON provider_model_price_events
                BEGIN
                    SELECT RAISE(ABORT, 'provider pricing events are append-only');
                END;

                CREATE TRIGGER IF NOT EXISTS provider_model_price_events_no_delete
                BEFORE DELETE ON provider_model_price_events
                BEGIN
                    SELECT RAISE(ABORT, 'provider pricing events are append-only');
                END;

                CREATE TRIGGER IF NOT EXISTS provider_dispatch_pricing_bindings_no_update
                BEFORE UPDATE ON provider_dispatch_pricing_bindings
                BEGIN
                    SELECT RAISE(ABORT, 'provider dispatch price snapshots are immutable');
                END;

                CREATE TRIGGER IF NOT EXISTS provider_dispatch_pricing_bindings_no_delete
                BEFORE DELETE ON provider_dispatch_pricing_bindings
                BEGIN
                    SELECT RAISE(ABORT, 'provider dispatch price snapshots are immutable');
                END;
                """
            )

    @staticmethod
    def _schedule_from_row(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        record = dict(row)
        record["owner_confirmed"] = bool(record["owner_confirmed"]) and bool(record.get("fx_source_url"))
        return record

    def create_schedule(
        self,
        *,
        provider_name: str,
        model_name: str,
        input_usd_per_million: str,
        cached_input_usd_per_million: str,
        output_usd_per_million: str,
        usd_vnd_rate: str,
        source_url: str,
        fx_source_url: str,
        owner_confirmed: bool,
        actor: str,
        reason: str,
        cache_write_30m_usd_per_million: str | None = None,
        cache_write_12h_usd_per_million: str | None = None,
    ) -> dict[str, Any]:
        if not isinstance(provider_name, str) or provider_name not in _PRICE_SOURCE_HOSTS:
            raise ProviderPricingError("This provider has no verified external pricing source catalog.")
        if not isinstance(model_name, str) or not _MODEL.fullmatch(model_name):
            raise ProviderPricingError("model_name is not a valid provider model identifier.")
        if not isinstance(owner_confirmed, bool) or not owner_confirmed:
            raise ProviderPricingError("An explicit owner price and FX confirmation is required.")
        if not isinstance(actor, str) or not _ACTOR.fullmatch(actor):
            raise ProviderPricingError("actor must be a validated audit identifier.")
        if (
            not isinstance(reason, str)
            or not 8 <= len(reason.strip()) <= 500
            or any(ord(char) < 32 or ord(char) == 127 for char in reason)
        ):
            raise ProviderPricingError("reason must contain 8-500 printable characters.")
        source = _source_url(provider_name, source_url)
        if not isinstance(fx_source_url, str) or len(fx_source_url) > 2048:
            raise ProviderPricingError("fx_source_url must identify the owner-reviewed exchange-rate source.")
        fx_parsed = urlsplit(fx_source_url)
        if (
            fx_parsed.scheme != "https"
            or not fx_parsed.hostname
            or fx_parsed.username is not None
            or fx_parsed.password is not None
        ):
            raise ProviderPricingError("fx_source_url must be an HTTPS URL.")
        rates = {
            "input_usd_per_million": _decimal(input_usd_per_million, "input_usd_per_million", allow_zero=False),
            "cached_input_usd_per_million": _decimal(cached_input_usd_per_million, "cached_input_usd_per_million"),
            "cache_write_30m_usd_per_million": (
                _decimal(cache_write_30m_usd_per_million, "cache_write_30m_usd_per_million")
                if cache_write_30m_usd_per_million is not None else None
            ),
            "cache_write_12h_usd_per_million": (
                _decimal(cache_write_12h_usd_per_million, "cache_write_12h_usd_per_million")
                if cache_write_12h_usd_per_million is not None else None
            ),
            "output_usd_per_million": _decimal(output_usd_per_million, "output_usd_per_million", allow_zero=False),
        }
        fx = _decimal(usd_vnd_rate, "usd_vnd_rate", allow_zero=False, maximum=_FX_MAX)
        if provider_name == "openai" and (
            rates["cache_write_30m_usd_per_million"] is None
            or rates["cache_write_12h_usd_per_million"] is None
        ):
            raise ProviderPricingError(
                "OpenAI price schedules require both 30-minute and 12-hour cache-write rates."
            )
        normalized = {
            key: _decimal_text(value) if value is not None else None
            for key, value in rates.items()
        }
        now = _now()
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            version = conn.execute(
                """
                SELECT COALESCE(MAX(price_version), 0) + 1 AS next_version
                FROM provider_model_price_schedules
                WHERE provider_name=? AND model_name=?
                """,
                (provider_name, model_name),
            ).fetchone()["next_version"]
            schedule_id = str(uuid.uuid4())
            conn.execute(
                """
                INSERT INTO provider_model_price_schedules(
                    pricing_schedule_id, provider_name, model_name, price_version,
                    input_usd_per_million, cached_input_usd_per_million,
                    cache_write_30m_usd_per_million, cache_write_12h_usd_per_million,
                    output_usd_per_million, usd_vnd_rate, source_url, fx_source_url, owner_confirmed,
                    actor, reason, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?)
                """,
                (
                    schedule_id, provider_name, model_name, version,
                    normalized["input_usd_per_million"], normalized["cached_input_usd_per_million"],
                    normalized["cache_write_30m_usd_per_million"],
                    normalized["cache_write_12h_usd_per_million"],
                    normalized["output_usd_per_million"], _decimal_text(fx),
                    source, fx_source_url, actor, reason.strip(), now,
                ),
            )
            details = {
                "input_usd_per_million": normalized["input_usd_per_million"],
                "cached_input_usd_per_million": normalized["cached_input_usd_per_million"],
                "cache_write_30m_usd_per_million": normalized["cache_write_30m_usd_per_million"],
                "cache_write_12h_usd_per_million": normalized["cache_write_12h_usd_per_million"],
                "output_usd_per_million": normalized["output_usd_per_million"],
                "usd_vnd_rate": _decimal_text(fx),
                "source_url": source,
                "fx_source_url": fx_source_url,
                "owner_confirmed": True,
                "reason": reason.strip(),
            }
            conn.execute(
                """
                INSERT INTO provider_model_price_events(
                    event_id, pricing_schedule_id, provider_name, model_name,
                    price_version, event_type, actor, details_json, created_at
                ) VALUES (?, ?, ?, ?, ?, 'price_schedule_created', ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()), schedule_id, provider_name, model_name,
                    version, actor, json.dumps(details, ensure_ascii=False, sort_keys=True, separators=(",", ":")), now,
                ),
            )
            conn.commit()
        return self.get_schedule(schedule_id) or {}

    def get_schedule(self, pricing_schedule_id: str) -> dict[str, Any] | None:
        if not isinstance(pricing_schedule_id, str) or not re.fullmatch(
            r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
            pricing_schedule_id,
        ):
            raise ProviderPricingError("pricing_schedule_id must be a canonical lowercase UUID.")
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM provider_model_price_schedules WHERE pricing_schedule_id=?",
                (pricing_schedule_id,),
            ).fetchone()
        return self._schedule_from_row(row)

    def list_schedules(
        self,
        *,
        provider_name: str | None = None,
        model_name: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ProviderPricingError("limit must be between 1 and 500.")
        clauses: list[str] = []
        values: list[Any] = []
        if provider_name is not None:
            if provider_name not in PROVIDER_IDS:
                raise ProviderPricingError("provider_name is not supported.")
            clauses.append("provider_name=?")
            values.append(provider_name)
        if model_name is not None:
            if not isinstance(model_name, str) or not _MODEL.fullmatch(model_name):
                raise ProviderPricingError("model_name is invalid.")
            clauses.append("model_name=?")
            values.append(model_name)
        where = "WHERE " + " AND ".join(clauses) if clauses else ""
        values.append(limit)
        with closing(self._connect()) as conn:
            rows = conn.execute(
                f"SELECT * FROM provider_model_price_schedules {where} ORDER BY provider_name, model_name, price_version DESC LIMIT ?",
                values,
            ).fetchall()
        return [record for row in rows if (record := self._schedule_from_row(row)) is not None]

    @staticmethod
    def _rates(schedule: dict[str, Any]) -> dict[str, Any]:
        return {
            "input_usd_per_million": schedule["input_usd_per_million"],
            "cached_input_usd_per_million": schedule["cached_input_usd_per_million"],
            "cache_write_30m_usd_per_million": schedule["cache_write_30m_usd_per_million"],
            "cache_write_12h_usd_per_million": schedule["cache_write_12h_usd_per_million"],
            "output_usd_per_million": schedule["output_usd_per_million"],
        }

    def quote(
        self,
        pricing_schedule_id: str,
        *,
        input_tokens: int,
        output_tokens: int,
        cached_input_tokens: int = 0,
        cache_write_30m_tokens: int = 0,
        cache_write_12h_tokens: int = 0,
    ) -> ProviderCostQuote:
        schedule = self.get_schedule(pricing_schedule_id)
        if schedule is None or not schedule["owner_confirmed"]:
            raise ProviderPricingError("No owner-confirmed price and FX schedule exists for this model.")
        return _compute_quote(
            pricing_schedule_id=pricing_schedule_id,
            provider_name=schedule["provider_name"],
            model_name=schedule["model_name"],
            price_version=schedule["price_version"],
            rates=self._rates(schedule),
            usd_vnd_rate=schedule["usd_vnd_rate"],
            input_tokens=input_tokens,
            cached_input_tokens=cached_input_tokens,
            cache_write_30m_tokens=cache_write_30m_tokens,
            cache_write_12h_tokens=cache_write_12h_tokens,
            output_tokens=output_tokens,
        )

    def quote_reservation_ceiling(
        self,
        pricing_schedule_id: str,
        *,
        input_tokens: int,
        output_tokens: int,
    ) -> ProviderCostQuote:
        """Quote worst-case input pricing (every input token at the highest input/cache-write rate)."""
        schedule = self.get_schedule(pricing_schedule_id)
        if schedule is None or not schedule["owner_confirmed"]:
            raise ProviderPricingError("No owner-confirmed price and FX schedule exists for this model.")
        rates = self._rates(schedule)
        input_rates = [
            Decimal(rates["input_usd_per_million"]),
            Decimal(rates["cached_input_usd_per_million"]),
        ]
        if rates["cache_write_30m_usd_per_million"] is not None:
            input_rates.append(Decimal(rates["cache_write_30m_usd_per_million"]))
        if rates["cache_write_12h_usd_per_million"] is not None:
            input_rates.append(Decimal(rates["cache_write_12h_usd_per_million"]))
        worst_rate = max(input_rates)
        worst_rates = {
            **rates,
            "input_usd_per_million": _decimal_text(worst_rate),
            "cached_input_usd_per_million": _decimal_text(worst_rate),
            "cache_write_30m_usd_per_million": _decimal_text(worst_rate),
            "cache_write_12h_usd_per_million": _decimal_text(worst_rate),
        }
        return _compute_quote(
            pricing_schedule_id=pricing_schedule_id,
            provider_name=schedule["provider_name"],
            model_name=schedule["model_name"],
            price_version=schedule["price_version"],
            rates=worst_rates,
            usd_vnd_rate=schedule["usd_vnd_rate"],
            input_tokens=input_tokens,
            cached_input_tokens=0,
            cache_write_30m_tokens=0,
            cache_write_12h_tokens=0,
            output_tokens=output_tokens,
        )

    def bind_schedule_to_reservation(
        self,
        reservation_id: str,
        *,
        pricing_schedule_id: str,
        dispatch_ledger: ProviderDispatchPolicyLedger,
        actor: str,
    ) -> dict[str, Any]:
        if not isinstance(dispatch_ledger, ProviderDispatchPolicyLedger):
            raise TypeError("dispatch_ledger must be a ProviderDispatchPolicyLedger.")
        if dispatch_ledger.database_path != self.database_path:
            raise ProviderPricingError("The price schedule and dispatch reservation must share the same database.")
        if not isinstance(actor, str) or not _ACTOR.fullmatch(actor):
            raise ProviderPricingError("actor must be a validated audit identifier.")
        schedule = self.get_schedule(pricing_schedule_id)
        if schedule is None or not schedule["owner_confirmed"]:
            raise ProviderPricingError("No owner-confirmed price and FX schedule exists for this model.")
        reservation = dispatch_ledger.get_reservation(reservation_id)
        if reservation is None:
            raise ProviderPricingError("Provider dispatch reservation was not found.")
        if (
            reservation["provider_name"] != schedule["provider_name"]
            or reservation["model_name"] != schedule["model_name"]
        ):
            raise ProviderPricingError("Price schedule provider/model does not match the reservation.")
        quote = self.quote_reservation_ceiling(
            pricing_schedule_id,
            input_tokens=reservation["requested_input_tokens"],
            output_tokens=reservation["requested_output_tokens"],
        )
        if quote.estimated_cost_vnd_minor != reservation["estimated_cost_vnd_minor"]:
            raise ProviderPricingError(
                "The approved VND reservation does not exactly match the worst-case owner price quote."
            )
        snapshot = {
            "pricing_schedule_id": pricing_schedule_id,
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
            "owner_confirmed": schedule["owner_confirmed"],
        }
        serialized = json.dumps(snapshot, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        now = _now()
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT * FROM provider_dispatch_reservations WHERE reservation_id=?",
                (reservation_id,),
            ).fetchone()
            if row is None or row["status"] != "reserved":
                raise ProviderPricingError("Only a held provider reservation can bind a price schedule.")
            if bool(row["credential_issued"]) or bool(row["provider_attempt_started"]):
                raise ProviderPricingError("Price schedule must be bound before credential handoff or provider attempt.")
            if row["pricing_schedule_id"] is not None:
                existing = conn.execute(
                    "SELECT * FROM provider_dispatch_pricing_bindings WHERE reservation_id=?",
                    (reservation_id,),
                ).fetchone()
                if existing is not None and existing["pricing_schedule_id"] == pricing_schedule_id:
                    conn.commit()
                    return dict(existing)
                raise ProviderPricingError("A provider reservation cannot change its bound price schedule.")
            conn.execute(
                """
                INSERT INTO provider_dispatch_pricing_bindings(
                    reservation_id, pricing_schedule_id, provider_name, model_name,
                    price_version, rate_snapshot_json, estimated_cost_vnd_minor,
                    created_by, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    reservation_id, pricing_schedule_id, schedule["provider_name"],
                    schedule["model_name"], schedule["price_version"], serialized,
                    quote.estimated_cost_vnd_minor, actor, now,
                ),
            )
            changed = conn.execute(
                """
                UPDATE provider_dispatch_reservations
                SET pricing_schedule_id=?, updated_at=?
                WHERE reservation_id=? AND status='reserved' AND pricing_schedule_id IS NULL
                  AND credential_issued=0 AND provider_attempt_started=0
                """,
                (pricing_schedule_id, now, reservation_id),
            ).rowcount
            if changed != 1:
                raise ProviderPricingError(
                    "The provider reservation changed before its price snapshot could be bound."
                )
            conn.commit()
        return {
            "reservation_id": reservation_id,
            "pricing_schedule_id": pricing_schedule_id,
            "provider_name": schedule["provider_name"],
            "model_name": schedule["model_name"],
            "price_version": schedule["price_version"],
            "estimated_cost_vnd_minor": quote.estimated_cost_vnd_minor,
            "source_url": schedule["source_url"],
            "fx_source_url": schedule["fx_source_url"],
            "created_by": actor,
            "created_at": now,
        }

    def settle_provider_response(
        self,
        reservation_id: str,
        *,
        dispatch_ledger: ProviderDispatchPolicyLedger,
        approval_executor: ApprovalExecutor,
        actor: str,
    ) -> dict[str, Any]:
        if not isinstance(dispatch_ledger, ProviderDispatchPolicyLedger):
            raise TypeError("dispatch_ledger must be a ProviderDispatchPolicyLedger.")
        if dispatch_ledger.database_path != self.database_path:
            raise ProviderPricingError("The price schedule and dispatch reservation must share the same database.")
        if not isinstance(approval_executor, ApprovalExecutor):
            raise TypeError("approval_executor must be an ApprovalExecutor.")
        reservation = dispatch_ledger.get_reservation(reservation_id)
        if reservation is None:
            raise ProviderPricingError("Provider dispatch reservation was not found.")
        if reservation.get("pricing_schedule_id") is None:
            raise ProviderPricingError("No immutable owner-confirmed price snapshot is bound to this reservation.")
        if reservation.get("provider_response_id") is None:
            raise ProviderPricingError("No immutable provider usage receipt is available for settlement.")
        with closing(self._connect()) as conn:
            binding = conn.execute(
                "SELECT * FROM provider_dispatch_pricing_bindings WHERE reservation_id=?",
                (reservation_id,),
            ).fetchone()
        if binding is None or binding["pricing_schedule_id"] != reservation["pricing_schedule_id"]:
            raise ProviderPricingError("The reservation's immutable price snapshot is missing or mismatched.")
        if not dispatch_ledger.has_valid_pricing_binding(reservation_id):
            raise ProviderPricingError("The owner-confirmed price schedule snapshot no longer matches the reservation.")
        snapshot = json.loads(binding["rate_snapshot_json"])
        quote = _compute_quote(
            pricing_schedule_id=binding["pricing_schedule_id"],
            provider_name=binding["provider_name"],
            model_name=binding["model_name"],
            price_version=binding["price_version"],
            rates={
                "input_usd_per_million": snapshot["input_usd_per_million"],
                "cached_input_usd_per_million": snapshot["cached_input_usd_per_million"],
                "cache_write_30m_usd_per_million": snapshot["cache_write_30m_usd_per_million"],
                "cache_write_12h_usd_per_million": snapshot["cache_write_12h_usd_per_million"],
                "output_usd_per_million": snapshot["output_usd_per_million"],
            },
            usd_vnd_rate=snapshot["usd_vnd_rate"],
            input_tokens=reservation["provider_usage_input_tokens"],
            cached_input_tokens=reservation["provider_usage_cached_input_tokens"],
            cache_write_30m_tokens=reservation["provider_usage_cache_write_30m_tokens"],
            cache_write_12h_tokens=reservation["provider_usage_cache_write_12h_tokens"],
            output_tokens=reservation["provider_usage_output_tokens"],
        )
        settled = dispatch_ledger.settle_dispatch(
            reservation_id,
            approval_executor=approval_executor,
            actual_input_tokens=reservation["provider_usage_input_tokens"],
            actual_output_tokens=reservation["provider_usage_output_tokens"],
            actual_cost_vnd_minor=quote.estimated_cost_vnd_minor,
            actor=actor,
        )
        return {
            **settled,
            "pricing_schedule_id": binding["pricing_schedule_id"],
            "price_version": binding["price_version"],
            "actual_cost_usd": quote.usd_cost,
            "actual_cost_vnd_minor": quote.estimated_cost_vnd_minor,
        }

    def list_events(
        self,
        pricing_schedule_id: str,
        *,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ProviderPricingError("limit must be between 1 and 500.")
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT event_id, pricing_schedule_id, provider_name, model_name,
                    price_version, event_type, actor, details_json, created_at
                FROM provider_model_price_events
                WHERE pricing_schedule_id=?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (pricing_schedule_id, limit),
            ).fetchall()
        return [
            {
                "event_id": row["event_id"],
                "pricing_schedule_id": row["pricing_schedule_id"],
                "provider_name": row["provider_name"],
                "model_name": row["model_name"],
                "price_version": row["price_version"],
                "event_type": row["event_type"],
                "actor": row["actor"],
                "details": json.loads(row["details_json"]),
                "created_at": row["created_at"],
            }
            for row in rows
        ]

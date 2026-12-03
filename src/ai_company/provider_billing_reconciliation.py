from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

from .config import ensure_database_directory
from .provider_dispatch import PROVIDER_IDS


_EXTERNAL_PROVIDERS = PROVIDER_IDS - {"ollama_local"}
_ALIAS = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_SHA256 = re.compile(r"^[0-9a-fA-F]{64}$")
_REASON_CODES = frozenset(
    {
        "monthly_invoice_review",
        "usage_cost_export_review",
        "billing_dispute_review",
        "routine_reconciliation",
    }
)
_MAX_USD = Decimal("1000000000")
_MAX_DECIMAL_PLACES = 12


class ProviderBillingReconciliationError(ValueError):
    """Provider billing evidence is incomplete, inconsistent or unsafe to record."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _identifier(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _ALIAS.fullmatch(value):
        raise ProviderBillingReconciliationError(
            f"{field} must be a non-empty owner-chosen alias."
        )
    return value


def _utc_timestamp(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value or len(value) > 64:
        raise ProviderBillingReconciliationError(f"{field} must be an ISO-8601 UTC timestamp.")
    try:
        normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        raise ProviderBillingReconciliationError(
            f"{field} must be an ISO-8601 UTC timestamp."
        ) from None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ProviderBillingReconciliationError(f"{field} must include an explicit timezone.")
    return parsed.astimezone(timezone.utc).isoformat(timespec="microseconds")


def _amount(value: Any, field: str) -> Decimal:
    if isinstance(value, (bool, float)) or not isinstance(value, (str, int, Decimal)):
        raise ProviderBillingReconciliationError(
            f"{field} must be supplied as an exact decimal string or integer."
        )
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ProviderBillingReconciliationError(f"{field} is not a valid decimal.") from None
    if (
        not parsed.is_finite()
        or parsed < 0
        or parsed > _MAX_USD
        or max(0, -parsed.as_tuple().exponent) > _MAX_DECIMAL_PLACES
    ):
        raise ProviderBillingReconciliationError(f"{field} is outside the supported USD range.")
    return parsed


def _decimal_text(value: Decimal) -> str:
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def _sha256(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        raise ProviderBillingReconciliationError(f"{field} must be a SHA-256 hex digest.")
    return value.lower()


def _status(export_total: Decimal, invoice_total: Decimal) -> tuple[str, Decimal]:
    variance = invoice_total - export_total
    if variance == 0:
        return "exact_match", variance
    export_cents = export_total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    invoice_cents = invoice_total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if export_cents == invoice_cents:
        return "cent_rounding_match", variance
    return "discrepancy", variance


def _record(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    value = dict(row)
    value["owner_reviewed"] = bool(value["owner_reviewed"])
    return value


class ProviderBillingReconciliationLedger:
    """Append-only evidence comparing a provider cost export to invoice API-usage subtotal.

    This ledger deliberately does not store payment-card data, raw invoices, API keys,
    payment amounts, taxes, credits, or bank details. It stores only owner-chosen scope
    aliases, exact USD totals, source SHA-256 digests and a bounded review reason code.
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
                CREATE TABLE IF NOT EXISTS provider_billing_reconciliations (
                    reconciliation_id TEXT PRIMARY KEY,
                    provider_name TEXT NOT NULL,
                    organization_alias TEXT NOT NULL,
                    project_scope_alias TEXT NOT NULL,
                    period_start_utc TEXT NOT NULL,
                    period_end_utc_exclusive TEXT NOT NULL,
                    currency TEXT NOT NULL CHECK(currency = 'USD'),
                    cost_export_total_usd TEXT NOT NULL,
                    invoice_usage_total_usd TEXT NOT NULL,
                    variance_usd TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(
                        status IN ('exact_match', 'cent_rounding_match', 'discrepancy')
                    ),
                    cost_export_sha256 TEXT NOT NULL,
                    invoice_sha256 TEXT NOT NULL,
                    owner_reviewed INTEGER NOT NULL CHECK(owner_reviewed = 1),
                    actor TEXT NOT NULL,
                    reason_code TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(
                        provider_name, organization_alias, project_scope_alias,
                        period_start_utc, period_end_utc_exclusive
                    )
                );

                CREATE TABLE IF NOT EXISTS provider_billing_reconciliation_events (
                    event_id TEXT PRIMARY KEY,
                    reconciliation_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TRIGGER IF NOT EXISTS provider_billing_reconciliations_no_update
                BEFORE UPDATE ON provider_billing_reconciliations
                BEGIN
                    SELECT RAISE(ABORT, 'provider billing reconciliations are append-only');
                END;

                CREATE TRIGGER IF NOT EXISTS provider_billing_reconciliations_no_delete
                BEFORE DELETE ON provider_billing_reconciliations
                BEGIN
                    SELECT RAISE(ABORT, 'provider billing reconciliations are append-only');
                END;

                CREATE TRIGGER IF NOT EXISTS provider_billing_events_no_update
                BEFORE UPDATE ON provider_billing_reconciliation_events
                BEGIN
                    SELECT RAISE(ABORT, 'provider billing events are append-only');
                END;

                CREATE TRIGGER IF NOT EXISTS provider_billing_events_no_delete
                BEFORE DELETE ON provider_billing_reconciliation_events
                BEGIN
                    SELECT RAISE(ABORT, 'provider billing events are append-only');
                END;
                """
            )

    def record_reconciliation(
        self,
        *,
        provider_name: str,
        organization_alias: str,
        project_scope_alias: str,
        period_start_utc: str,
        period_end_utc_exclusive: str,
        cost_export_total_usd: str | int | Decimal,
        invoice_usage_total_usd: str | int | Decimal,
        cost_export_sha256: str,
        invoice_sha256: str,
        owner_reviewed: bool,
        actor: str,
        reason_code: str,
    ) -> dict[str, Any]:
        if not isinstance(provider_name, str) or provider_name not in _EXTERNAL_PROVIDERS:
            raise ProviderBillingReconciliationError("An externally billed provider is required.")
        organization = _identifier(organization_alias, "organization_alias")
        project = _identifier(project_scope_alias, "project_scope_alias")
        start = _utc_timestamp(period_start_utc, "period_start_utc")
        end = _utc_timestamp(period_end_utc_exclusive, "period_end_utc_exclusive")
        if end <= start:
            raise ProviderBillingReconciliationError("The UTC billing period must have positive duration.")
        export_total = _amount(cost_export_total_usd, "cost_export_total_usd")
        invoice_total = _amount(invoice_usage_total_usd, "invoice_usage_total_usd")
        export_hash = _sha256(cost_export_sha256, "cost_export_sha256")
        invoice_hash = _sha256(invoice_sha256, "invoice_sha256")
        if not isinstance(owner_reviewed, bool) or not owner_reviewed:
            raise ProviderBillingReconciliationError("Explicit owner review is required.")
        if not isinstance(actor, str) or not _ALIAS.fullmatch(actor):
            raise ProviderBillingReconciliationError("actor must be a validated audit identifier.")
        if not isinstance(reason_code, str) or reason_code not in _REASON_CODES:
            raise ProviderBillingReconciliationError("reason_code is not an allowed review reason.")

        status, variance = _status(export_total, invoice_total)
        values = {
            "provider_name": provider_name,
            "organization_alias": organization,
            "project_scope_alias": project,
            "period_start_utc": start,
            "period_end_utc_exclusive": end,
            "currency": "USD",
            "cost_export_total_usd": _decimal_text(export_total),
            "invoice_usage_total_usd": _decimal_text(invoice_total),
            "variance_usd": _decimal_text(variance),
            "status": status,
            "cost_export_sha256": export_hash,
            "invoice_sha256": invoice_hash,
            "owner_reviewed": 1,
            "actor": actor,
            "reason_code": reason_code,
        }
        now = _now()
        reconciliation_id = str(uuid.uuid4())

        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            existing = conn.execute(
                """
                SELECT * FROM provider_billing_reconciliations
                WHERE provider_name=? AND organization_alias=? AND project_scope_alias=?
                  AND period_start_utc=? AND period_end_utc_exclusive=?
                """,
                (provider_name, organization, project, start, end),
            ).fetchone()
            if existing is not None:
                current = _record(existing)
                if all(current.get(key) == value for key, value in values.items()):
                    conn.rollback()
                    return current
                conn.rollback()
                raise ProviderBillingReconciliationError(
                    "A reconciliation already exists for this provider, scope and period; "
                    "append a separately reviewed correction in a later version."
                )

            conn.execute(
                """
                INSERT INTO provider_billing_reconciliations(
                    reconciliation_id, provider_name, organization_alias, project_scope_alias,
                    period_start_utc, period_end_utc_exclusive, currency,
                    cost_export_total_usd, invoice_usage_total_usd, variance_usd, status,
                    cost_export_sha256, invoice_sha256, owner_reviewed, actor, reason_code,
                    created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    reconciliation_id, provider_name, organization, project, start, end,
                    values["currency"], values["cost_export_total_usd"],
                    values["invoice_usage_total_usd"], values["variance_usd"], status,
                    export_hash, invoice_hash, 1, actor, reason_code, now,
                ),
            )
            event_details = {
                "currency": "USD",
                "cost_export_total_usd": values["cost_export_total_usd"],
                "invoice_usage_total_usd": values["invoice_usage_total_usd"],
                "variance_usd": values["variance_usd"],
                "status": status,
                "cost_export_sha256": export_hash,
                "invoice_sha256": invoice_hash,
                "reason_code": reason_code,
            }
            conn.execute(
                """
                INSERT INTO provider_billing_reconciliation_events(
                    event_id, reconciliation_id, event_type, actor, details_json, created_at
                ) VALUES (?, ?, 'owner_reviewed_reconciliation', ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()), reconciliation_id, actor,
                    json.dumps(event_details, sort_keys=True, separators=(",", ":")), now,
                ),
            )
            conn.commit()

        return self.get_reconciliation(reconciliation_id) or {}

    def get_reconciliation(self, reconciliation_id: str) -> dict[str, Any] | None:
        if not isinstance(reconciliation_id, str):
            return None
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM provider_billing_reconciliations WHERE reconciliation_id=?",
                (reconciliation_id,),
            ).fetchone()
        return _record(row)

    def list_reconciliations(
        self,
        *,
        provider_name: str | None = None,
        organization_alias: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
            raise ProviderBillingReconciliationError("limit must be an integer between 1 and 200.")
        clauses: list[str] = []
        params: list[Any] = []
        if provider_name is not None:
            if not isinstance(provider_name, str) or provider_name not in _EXTERNAL_PROVIDERS:
                raise ProviderBillingReconciliationError("provider_name is not supported.")
            clauses.append("provider_name=?")
            params.append(provider_name)
        if organization_alias is not None:
            clauses.append("organization_alias=?")
            params.append(_identifier(organization_alias, "organization_alias"))
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT * FROM provider_billing_reconciliations"
                + where
                + " ORDER BY created_at DESC LIMIT ?",
                (*params, limit),
            ).fetchall()
        return [_record(row) for row in rows if row is not None]

    def list_events(self, reconciliation_id: str) -> list[dict[str, Any]]:
        if not isinstance(reconciliation_id, str) or not re.fullmatch(
            r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
            reconciliation_id,
        ):
            raise ProviderBillingReconciliationError(
                "reconciliation_id must be a canonical lowercase UUID."
            )
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT * FROM provider_billing_reconciliation_events
                WHERE reconciliation_id=? ORDER BY created_at, event_id
                """,
                (reconciliation_id,),
            ).fetchall()
        events = []
        for row in rows:
            event = dict(row)
            event["details"] = json.loads(event.pop("details_json"))
            events.append(event)
        return events

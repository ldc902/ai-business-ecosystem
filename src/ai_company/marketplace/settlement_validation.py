from __future__ import annotations

import json
import re
from collections.abc import Mapping
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any


class SettlementValidationError(ValueError):
    """Raised when an independent aggregate reference cannot be validated safely."""


_REFERENCE_METHODS = {
    "seller_center_displayed_summary",
    "spreadsheet_independent_sum",
    "second_operator_independent_sum",
}
_SCOPE_KEYS = (
    "fee_rate_validation",
    "individual_transaction_fee_recalculation",
    "fee_discount_eligibility_validation",
    "underpayment_determination",
)
_METRICS = {
    "actual_settlement_amount": "Actual settlement amount",
    "reported_revenue": "Reported revenue",
    "reported_fees_signed": "Reported fees (signed)",
}
_REFERENCE_KEYS = {
    "schema_version",
    "period_start",
    "period_end",
    "currency",
    "reference_method",
    "reference_checked_at",
    "reviewer_code",
    "reference_totals",
}


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise SettlementValidationError("Reference JSON contains a duplicate key.")
        result[key] = value
    return result


def load_reference_summary(path: str | Path) -> dict[str, Any]:
    """Load a manually transcribed aggregate reference without accepting duplicate keys."""
    try:
        raw = Path(path).read_text(encoding="utf-8-sig")
        value = json.loads(
            raw,
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=lambda _value: (_ for _ in ()).throw(
                SettlementValidationError("Reference JSON contains a non-finite number.")
            ),
        )
    except SettlementValidationError:
        raise
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        raise SettlementValidationError(
            "Could not read the reference summary as valid UTF-8 JSON."
        ) from None
    if not isinstance(value, dict):
        raise SettlementValidationError("Reference summary must be a JSON object.")
    return value


def _decimal_string(value: Any, field: str) -> Decimal:
    if not isinstance(value, str) or not value or len(value) > 80:
        raise SettlementValidationError(f"{field} must be a decimal string.")
    try:
        parsed = Decimal(value)
    except InvalidOperation:
        raise SettlementValidationError(f"{field} is not a valid decimal.") from None
    if not parsed.is_finite() or abs(parsed) > Decimal("1e30"):
        raise SettlementValidationError(f"{field} is outside the supported finite range.")
    return parsed


def _money_text(value: Decimal) -> str:
    return format(value, "f")


def _iso_date(value: Any, field: str) -> str:
    if not isinstance(value, str):
        raise SettlementValidationError(f"{field} must be an ISO date.")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise SettlementValidationError(f"{field} must be an ISO date.") from None
    if parsed.isoformat() != value:
        raise SettlementValidationError(f"{field} must use YYYY-MM-DD format.")
    return value


def _aware_timestamp(value: Any) -> str:
    if not isinstance(value, str) or len(value) > 40:
        raise SettlementValidationError("reference_checked_at must be an offset-aware ISO timestamp.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise SettlementValidationError(
            "reference_checked_at must be an offset-aware ISO timestamp."
        ) from None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise SettlementValidationError("reference_checked_at must include a timezone offset.")
    return value


def _validate_reference(reference: Mapping[str, Any]) -> dict[str, Any]:
    if set(reference) != _REFERENCE_KEYS:
        raise SettlementValidationError("Reference summary fields do not match schema version 1.")
    version = reference.get("schema_version")
    if isinstance(version, bool) or not isinstance(version, int) or version != 1:
        raise SettlementValidationError("Unsupported reference summary schema version.")

    start = _iso_date(reference.get("period_start"), "period_start")
    end = _iso_date(reference.get("period_end"), "period_end")
    if date.fromisoformat(start) > date.fromisoformat(end):
        raise SettlementValidationError("period_start must not be after period_end.")

    currency = reference.get("currency")
    if not isinstance(currency, str) or not re.fullmatch(r"[A-Z]{3}", currency):
        raise SettlementValidationError("currency must be a three-letter uppercase code.")

    method = reference.get("reference_method")
    if not isinstance(method, str) or method not in _REFERENCE_METHODS:
        raise SettlementValidationError("reference_method is not supported.")

    reviewer_code = reference.get("reviewer_code")
    if not isinstance(reviewer_code, str) or not re.fullmatch(
        r"[A-Za-z0-9_-]{2,32}", reviewer_code
    ):
        raise SettlementValidationError(
            "reviewer_code must be a non-identifying 2-32 character code."
        )

    checked_at = _aware_timestamp(reference.get("reference_checked_at"))
    totals = reference.get("reference_totals")
    if not isinstance(totals, Mapping) or set(totals) != set(_METRICS):
        raise SettlementValidationError("reference_totals must contain the three required aggregate fields.")

    parsed_totals = {
        key: _decimal_string(totals[key], f"reference_totals.{key}")
        for key in _METRICS
    }
    return {
        "period_start": start,
        "period_end": end,
        "currency": currency,
        "reference_method": method,
        "reference_checked_at": checked_at,
        "reviewer_code": reviewer_code,
        "reference_totals": parsed_totals,
    }


def build_validation_record(
    analyzer_report: Mapping[str, Any],
    reference_summary: Mapping[str, Any],
    source_file_sha256: str,
) -> dict[str, Any]:
    """Compare analyzer aggregates with independently entered reference totals.

    A match is an arithmetic agreement between two sets of aggregate values. It is
    not proof that the source export is complete, that every row was mapped correctly,
    or that platform fees were correctly charged.
    """
    if not isinstance(analyzer_report, Mapping):
        raise SettlementValidationError("Analyzer report must be an object.")
    if not isinstance(reference_summary, Mapping):
        raise SettlementValidationError("Reference summary must be an object.")
    if not isinstance(source_file_sha256, str) or not re.fullmatch(
        r"[a-f0-9]{64}", source_file_sha256
    ):
        raise SettlementValidationError("source_file_sha256 must be a lowercase SHA-256 digest.")

    scope = analyzer_report.get("analysis_scope")
    if not isinstance(scope, Mapping) or any(
        scope.get(key) != "not_performed" for key in _SCOPE_KEYS
    ):
        raise SettlementValidationError("Analyzer report does not satisfy the aggregate-only scope.")
    privacy = analyzer_report.get("privacy")
    if (
        not isinstance(privacy, Mapping)
        or privacy.get("raw_order_ids_in_report") is not False
        or privacy.get("raw_order_ids_persisted_by_analyzer") is not False
        or privacy.get("buyer_contact_or_delivery_columns_allowed") is not False
        or privacy.get("processing_mode") != "local_file_processing_only"
    ):
        raise SettlementValidationError("Analyzer report does not satisfy the local privacy contract.")
    row_count = analyzer_report.get("row_count")
    if isinstance(row_count, bool) or not isinstance(row_count, int) or row_count < 1:
        raise SettlementValidationError("Analyzer report row_count is invalid.")

    totals = analyzer_report.get("totals")
    if not isinstance(totals, Mapping):
        raise SettlementValidationError("Analyzer report totals are missing.")
    reference = _validate_reference(reference_summary)

    analyzer_currency = analyzer_report.get("currency")
    if analyzer_currency != reference["currency"]:
        raise SettlementValidationError("Reference currency does not match the analyzed export currency.")

    comparisons: dict[str, dict[str, str | None]] = {}
    for key in _METRICS:
        analyzer_value = totals.get(key)
        reference_value = reference["reference_totals"][key]
        if analyzer_value is None:
            comparisons[key] = {
                "status": "not_comparable",
                "analyzer_value": None,
                "reference_value": _money_text(reference_value),
                "analyzer_minus_reference": None,
            }
            continue
        analyzed = _decimal_string(analyzer_value, f"analyzer totals.{key}")
        delta = analyzed - reference_value
        comparisons[key] = {
            "status": "match" if delta == 0 else "mismatch",
            "analyzer_value": _money_text(analyzed),
            "reference_value": _money_text(reference_value),
            "analyzer_minus_reference": _money_text(delta),
        }

    statuses = [item["status"] for item in comparisons.values()]
    if "mismatch" in statuses:
        overall_status = "mismatch"
    elif all(status == "match" for status in statuses):
        overall_status = "match"
    elif "match" in statuses:
        overall_status = "partial"
    else:
        overall_status = "not_comparable"

    return {
        "schema_version": 1,
        "record_type": "settlement_aggregate_validation",
        "source_file_sha256": source_file_sha256,
        "reference_context": {
            "period_start": reference["period_start"],
            "period_end": reference["period_end"],
            "currency": reference["currency"],
            "reference_method": reference["reference_method"],
            "reference_checked_at": reference["reference_checked_at"],
            "reviewer_code": reference["reviewer_code"],
        },
        "aggregate_comparisons": comparisons,
        "overall_status": overall_status,
        "human_review": {
            "report_review_status": "pending",
            "reference_checked_by_code": reference["reviewer_code"],
            "reference_checked_at": reference["reference_checked_at"],
            "human_conclusion": "not_recorded",
        },
        "limitations": [
            "A match checks only the three supplied aggregate totals; it does not verify row-by-row coverage or column mapping.",
            "A mismatch is a review flag and is not evidence of underpayment, overcharging, platform error, or recoverable money.",
            "The period is operator-entered and must be confirmed against the exact source export before interpreting the comparison.",
            "Transaction-level fee-rate validation, fee recalculation, discount eligibility, and underpayment determination were not performed.",
        ],
    }

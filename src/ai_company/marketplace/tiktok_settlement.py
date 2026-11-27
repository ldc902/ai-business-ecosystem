from __future__ import annotations

import csv
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Iterable


MAX_ROWS = 200_000
MAX_HEADER_SCAN_ROWS = 30


class SettlementFileError(ValueError):
    """Raised when an uploaded/exported file is unsafe or not a supported report."""


@dataclass(frozen=True)
class ColumnMap:
    order_id: int
    settlement_amount: int
    revenue: int | None
    fees: int | None
    settlement_date: int | None
    currency: int | None


@dataclass(frozen=True)
class SettlementAnalysis:
    report: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return self.report


# These names are based on TikTok Shop Seller Center's Vietnam help articles.
# Aliases are intentionally conservative; unknown report layouts fail rather than
# silently assigning the wrong column to a financial value.
ALIASES: dict[str, set[str]] = {
    "order_id": {
        "order adjustment id",
        "order id",
        "ma don hang dieu chinh",
        "ma don dieu chinh",
        "ma giao dich",
        "transaction id",
    },
    "settlement_amount": {
        "settlement amount",
        "actual settlement amount",
        "so tien quyet toan",
        "so tien thanh toan",
    },
    "revenue": {
        "revenue",
        "est revenue",
        "doanh thu",
    },
    "fees": {
        "fees",
        "est fees",
        "phi",
        "tong phi",
    },
    "settlement_date": {
        "settlement date",
        "settlement time",
        "ngay quyet toan",
        "ngay thanh toan",
    },
    "currency": {
        "currency",
        "tien te",
        "don vi tien te",
    },
}

# The product deliberately refuses order exports that may contain buyer PII.
PII_HEADER_TERMS = {
    "buyer name",
    "customer name",
    "recipient",
    "recipient name",
    "recipient phone number",
    "buyer phone number",
    "customer phone number",
    "consignee",
    "receiver name",
    "receiver phone",
    "contact number",
    "ship to",
    "phone",
    "phone number",
    "mobile",
    "mobile number",
    "email",
    "email address",
    "address",
    "shipping address",
    "delivery address",
    "buyer address",
    "ten khach hang",
    "ten nguoi nhan",
    "so dien thoai",
    "dia chi",
    "dia chi giao hang",
}


def normalize_header(value: Any) -> str:
    text = str(value or "").strip().casefold().replace("đ", "d")
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def _column_map(headers: list[Any]) -> ColumnMap | None:
    normalized = [normalize_header(item) for item in headers]
    positions: dict[str, int | None] = {}
    for field, aliases in ALIASES.items():
        alias_norms = {normalize_header(alias) for alias in aliases}
        positions[field] = next(
            (index for index, header in enumerate(normalized) if header in alias_norms),
            None,
        )

    if positions["order_id"] is None or positions["settlement_amount"] is None:
        return None
    return ColumnMap(
        order_id=int(positions["order_id"]),
        settlement_amount=int(positions["settlement_amount"]),
        revenue=positions["revenue"],
        fees=positions["fees"],
        settlement_date=positions["settlement_date"],
        currency=positions["currency"],
    )


def _looks_like_pii(headers: list[Any]) -> list[str]:
    detected: list[str] = []
    for header in headers:
        normalized = normalize_header(header)
        if normalized in PII_HEADER_TERMS or any(
            term in normalized
            for term in (
                "phone", "mobile", "email", "address", "recipient", "consignee",
                "receiver", "ship to",
            )
        ):
            detected.append(str(header))
    return detected


def _safe_cell(row: Iterable[Any], index: int | None) -> Any:
    if index is None:
        return None
    values = list(row)
    return values[index] if index < len(values) else None


def _decimal_value(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, (int, float)):
        return Decimal(str(value))

    raw = str(value).strip()
    if not raw:
        return None
    negative = raw.startswith("(") and raw.endswith(")")
    if negative:
        raw = raw[1:-1]
    raw = raw.replace("−", "-")
    raw = re.sub(r"[^0-9,\.\-+]", "", raw)
    if raw in {"", "-", "+"}:
        return None

    # CSV exports may localize separators. XLSX numeric cells avoid this ambiguity.
    if "," in raw and "." in raw:
        if raw.rfind(",") > raw.rfind("."):
            raw = raw.replace(".", "").replace(",", ".")
        else:
            raw = raw.replace(",", "")
    elif "," in raw:
        left, right = raw.rsplit(",", 1)
        if len(right) == 3 and left.replace("-", "").replace("+", "").isdigit():
            raw = left + right
        else:
            raw = left + "." + right
    elif raw.count(".") > 1:
        chunks = raw.split(".")
        if all(len(chunk) == 3 for chunk in chunks[1:]):
            raw = "".join(chunks)
    elif "." in raw:
        left, right = raw.rsplit(".", 1)
        if len(right) == 3 and left.replace("-", "").replace("+", "").isdigit():
            raw = left + right

    try:
        number = Decimal(raw)
    except InvalidOperation:
        return None
    return -number if negative else number


def _money(value: Decimal | None) -> str | None:
    return format(value, "f") if value is not None else None


def _date_label(value: Any) -> str | None:
    if value is None or value == "":
        return None
    if hasattr(value, "isoformat"):
        try:
            return value.isoformat(sep=" ")
        except TypeError:
            return value.isoformat()
    return str(value).strip() or None


def _iter_xlsx(path: Path) -> tuple[str, list[Any], list[list[Any]]]:
    try:
        from openpyxl import load_workbook
    except ImportError as exc:  # pragma: no cover - package dependency is declared
        raise SettlementFileError(
            "XLSX support requires openpyxl. Reinstall the project dependencies."
        ) from exc

    try:
        workbook = load_workbook(path, read_only=True, data_only=True)
    except Exception as exc:
        raise SettlementFileError(
            "Could not read this XLSX file. Re-export it from Seller Center."
        ) from exc

    try:
        for worksheet in workbook.worksheets:
            for row_number, values in enumerate(
                worksheet.iter_rows(
                    min_row=1, max_row=MAX_HEADER_SCAN_ROWS, values_only=True
                ),
                start=1,
            ):
                headers = list(values)
                mapping = _column_map(headers)
                if mapping is None:
                    continue
                pii_headers = _looks_like_pii(headers)
                if pii_headers:
                    raise SettlementFileError(
                        "This sheet appears to contain buyer contact or delivery data "
                        f"({', '.join(pii_headers)}). Use the finance settlement export, not an order/shipping export."
                    )
                body: list[list[Any]] = []
                for data in worksheet.iter_rows(
                    min_row=row_number + 1, values_only=True
                ):
                    body.append(list(data))
                    if len(body) > MAX_ROWS:
                        raise SettlementFileError(
                            f"The file exceeds the {MAX_ROWS:,}-row safety limit."
                        )
                return worksheet.title, headers, body
        raise SettlementFileError(
            "No supported settlement table was found. Expected columns include "
            "Order/adjustment ID and Settlement amount."
        )
    finally:
        workbook.close()


def _iter_csv(path: Path) -> tuple[str, list[Any], list[list[Any]]]:
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            rows = csv.reader(handle)
            scanned: list[list[str]] = []
            for _ in range(MAX_HEADER_SCAN_ROWS):
                try:
                    scanned.append(next(rows))
                except StopIteration:
                    break
            for offset, headers in enumerate(scanned):
                if _column_map(headers) is None:
                    continue
                pii_headers = _looks_like_pii(headers)
                if pii_headers:
                    raise SettlementFileError(
                        "This CSV appears to contain buyer contact or delivery data. "
                        "Use the finance settlement export, not an order/shipping export."
                    )
                body = scanned[offset + 1 :]
                body.extend(list(row) for row in rows)
                if len(body) > MAX_ROWS:
                    raise SettlementFileError(
                        f"The file exceeds the {MAX_ROWS:,}-row safety limit."
                    )
                return "CSV input", headers, body
    except UnicodeDecodeError as exc:
        raise SettlementFileError(
            "CSV must be UTF-8 encoded. Re-export it as UTF-8 CSV or XLSX."
        ) from exc
    except OSError as exc:
        raise SettlementFileError("Could not open the input file.") from exc
    raise SettlementFileError(
        "No supported settlement table was found. Expected columns include "
        "Order/adjustment ID and Settlement amount."
    )


def analyze_tiktok_settlement(
    file_path: str | Path, currency_override: str | None = None
) -> SettlementAnalysis:
    """Analyze a TikTok Shop Vietnam settlement export without persisting raw IDs.

    This is an operational reconciliation aid, not accounting, tax, or legal advice.
    Raw order/adjustment IDs are held in memory only for duplicate counting and are never
    emitted into the JSON report or written to disk by this analyzer.
    """
    path = Path(file_path)
    if not path.is_file():
        raise SettlementFileError("Input file does not exist or is not a regular file.")
    if path.stat().st_size > 25 * 1024 * 1024:
        raise SettlementFileError("Input file exceeds the 25 MB safety limit.")
    suffix = path.suffix.casefold()
    if suffix == ".xlsx":
        sheet_name, headers, rows = _iter_xlsx(path)
    elif suffix == ".csv":
        sheet_name, headers, rows = _iter_csv(path)
    else:
        raise SettlementFileError("Supported input formats are .xlsx and .csv only.")

    mapping = _column_map(headers)
    assert mapping is not None  # enforced by readers above

    settlement_total = Decimal("0")
    revenue_total = Decimal("0")
    fees_total = Decimal("0")
    fee_values: list[Decimal] = []
    actual_values: list[Decimal] = []
    ids: list[str] = []
    missing_amount_rows = 0
    missing_revenue_rows = 0
    missing_fee_rows = 0
    missing_id_rows = 0
    row_count = 0
    dates: set[str] = set()
    currencies: set[str] = set()

    for row in rows:
        if not row or all(value is None or str(value).strip() == "" for value in row):
            continue
        row_count += 1
        raw_id = _safe_cell(row, mapping.order_id)
        order_id = str(raw_id).strip() if raw_id is not None else ""
        if order_id:
            ids.append(order_id)
        else:
            missing_id_rows += 1

        actual = _decimal_value(_safe_cell(row, mapping.settlement_amount))
        if actual is None:
            missing_amount_rows += 1
        else:
            settlement_total += actual
            actual_values.append(actual)

        if mapping.revenue is not None:
            value = _decimal_value(_safe_cell(row, mapping.revenue))
            if value is not None:
                revenue_total += value
            else:
                missing_revenue_rows += 1
        if mapping.fees is not None:
            value = _decimal_value(_safe_cell(row, mapping.fees))
            if value is not None:
                fees_total += value
                fee_values.append(value)
            else:
                missing_fee_rows += 1

        date_value = _date_label(_safe_cell(row, mapping.settlement_date))
        if date_value:
            dates.add(date_value)
        currency_value = _safe_cell(row, mapping.currency)
        if currency_value is not None and str(currency_value).strip():
            currencies.add(str(currency_value).strip().upper())

    if row_count == 0:
        raise SettlementFileError("The settlement table contains no data rows.")
    if not actual_values:
        raise SettlementFileError("No numeric Settlement amount values were found.")

    if currency_override:
        currency = currency_override.strip().upper()
        currency_status = "provided_by_operator"
    elif len(currencies) == 1:
        currency = next(iter(currencies))
        currency_status = "reported_in_file"
    else:
        currency = None
        currency_status = "mixed_in_file" if len(currencies) > 1 else "not_detected"

    duplicate_counts = Counter(ids)
    duplicate_ids = sorted(
        item for item, count in duplicate_counts.items() if count > 1
    )
    fee_signs = {
        1 if value > 0 else -1 if value < 0 else 0 for value in fee_values
    }
    expected_settlement: Decimal | None = None
    variance: Decimal | None = None
    formula: str | None = None
    reconciliation_status = "not_calculated"
    warnings: list[str] = []

    if mapping.revenue is None or mapping.fees is None:
        warnings.append(
            "Revenue and/or Fees columns were not present; only actual settlements were totaled."
        )
    elif missing_amount_rows or missing_revenue_rows or missing_fee_rows:
        reconciliation_status = "incomplete_data"
        warnings.append(
            "One or more rows lack a numeric amount required for reconciliation; no expected payout formula was calculated."
        )
    elif not fee_values:
        warnings.append(
            "The Fees column was present but no numeric Fees values were found; no expected payout formula was calculated."
        )
    elif fee_signs <= {0, 1} or fee_signs <= {0, -1}:
        if fee_signs <= {0, 1}:
            expected_settlement = revenue_total - fees_total
            formula = "reported_revenue_minus_nonnegative_reported_fees"
        else:
            expected_settlement = revenue_total + fees_total
            formula = "reported_revenue_plus_nonpositive_reported_fees"
        variance = settlement_total - expected_settlement
        reconciliation_status = (
            "matches_under_inferred_formula"
            if variance == 0
            else "variance_detected_under_inferred_formula"
        )
        if variance != 0:
            warnings.append(
                "Reported revenue/fee totals do not equal the sum of settled amounts under the inferred sign convention. "
                "This is a review flag, not proof of missing payout; settlement periods, adjustments, reserves, and report scope may differ."
            )
    else:
        warnings.append(
            "Fee values have mixed positive and negative signs; a net-settlement formula was not inferred. "
            "Review the platform's Fees Explanation tab before interpreting totals."
        )

    if missing_amount_rows:
        warnings.append(
            f"{missing_amount_rows} row(s) had blank or non-numeric settlement amounts and were excluded from the total."
        )
    if missing_id_rows:
        warnings.append(
            f"{missing_id_rows} row(s) had no order/adjustment ID; duplicate checks are incomplete."
        )
    if missing_revenue_rows:
        warnings.append(
            f"{missing_revenue_rows} row(s) had blank or non-numeric Revenue values."
        )
    if missing_fee_rows:
        warnings.append(
            f"{missing_fee_rows} row(s) had blank or non-numeric Fees values."
        )
    if duplicate_ids:
        warnings.append(
            f"{len(duplicate_ids)} order/adjustment ID(s) appeared more than once. This can be legitimate for adjustments; inspect before deduplicating."
        )
    if len(currencies) > 1 and not currency_override:
        warnings.append(
            "Multiple currencies were detected. Run the report separately for each currency or specify the intended currency after checking the source file."
        )
    elif (
        currency_override
        and currencies
        and currencies != {currency_override.strip().upper()}
    ):
        warnings.append(
            "The supplied currency override differs from the currency value(s) in the file. Verify the source export before using these amounts."
        )
    if currency is None:
        warnings.append(
            "Currency was not detected. Confirm the Seller Center report currency before using these amounts."
        )

    report = {
        "product": "Marketplace Reconciliation MVP",
        "platform": "TikTok Shop",
        "market": "Vietnam",
        "report_type": "seller_export_settlement_reconciliation",
        "source_sheet": sheet_name,
        "row_count": row_count,
        "currency": currency,
        "currency_source": currency_status,
        "totals": {
            "actual_settlement_amount": _money(settlement_total),
            "reported_revenue": _money(revenue_total)
            if mapping.revenue is not None
            else None,
            "reported_fees_signed": _money(fees_total)
            if mapping.fees is not None
            else None,
            "expected_settlement_under_inferred_formula": _money(
                expected_settlement
            ),
            "actual_minus_expected_variance": _money(variance),
            "reconciliation_status": reconciliation_status,
            "formula": formula,
        },
        "quality_checks": {
            "rows_with_missing_amount": missing_amount_rows,
            "rows_with_missing_order_id": missing_id_rows,
            "duplicate_order_or_adjustment_ids": len(duplicate_ids),
            "settlement_date_values_seen": len(dates),
            "fee_signs_seen": sorted(fee_signs),
        },
        "privacy": {
            "raw_order_ids_in_report": False,
            "raw_order_ids_persisted_by_analyzer": False,
            "buyer_contact_or_delivery_columns_allowed": False,
            "processing_mode": "local_file_processing_only",
        },
        "limitations": [
            "This tool summarizes seller-exported settlement data; it does not calculate product profit because cost of goods, advertising, and other off-platform costs are not included.",
            "This is not bookkeeping, tax, audit, or legal advice. Verify totals against Seller Center and a qualified accountant.",
            "A settlement variance is a review prompt, not evidence of underpayment or platform error.",
            "Fee arithmetic is inferred from the sign convention in this file; verify it against the Seller Center Fees Explanation tab before acting.",
            "Header-based personal-data screening catches common fields but is not a complete privacy classifier; inspect the file before processing.",
        ],
        "warnings": warnings,
    }
    return SettlementAnalysis(report)

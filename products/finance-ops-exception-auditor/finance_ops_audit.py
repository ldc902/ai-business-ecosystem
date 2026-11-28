from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import sys
import tempfile
import zipfile
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Iterable

def _configure_utf8_stdio() -> None:
    """Use UTF-8 for CLI text where the active terminal supports reconfiguration."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="strict")
            except (OSError, ValueError):
                # Some embedded consoles and capture streams do not support this.
                continue


MAX_INPUT_BYTES = 25 * 1024 * 1024
MAX_DATA_ROWS = 100_000
MAX_COLUMNS = 32
MAX_IDENTIFIER_LENGTH = 128
MAX_AMOUNT = Decimal("1e24")
ALLOWED_DELIMITERS = (",", ";", "\t", "|")

INVOICE_COLUMNS = (
    "invoice_id",
    "supplier_id",
    "invoice_number",
    "invoice_date",
    "due_date",
    "amount",
    "currency",
)
PAYMENT_COLUMNS = (
    "payment_id",
    "invoice_id",
    "supplier_id",
    "payment_date",
    "amount",
    "currency",
)


class FinanceOpsAuditError(ValueError):
    """Raised when an invoice/payment export cannot be reviewed safely."""


@dataclass(frozen=True)
class Invoice:
    row_number: int
    invoice_id: str
    supplier_id: str
    invoice_number: str
    invoice_date: date
    due_date: date
    amount: Decimal
    currency: str


@dataclass(frozen=True)
class Payment:
    row_number: int
    payment_id: str
    invoice_id: str
    supplier_id: str
    payment_date: date
    amount: Decimal
    currency: str


def _input_path(value: str | Path) -> Path:
    path = Path(value).expanduser().resolve()
    if not path.is_file():
        raise FinanceOpsAuditError("Each input must be an existing regular file.")
    if path.stat().st_size > MAX_INPUT_BYTES:
        raise FinanceOpsAuditError("Each input must be no larger than 25 MiB.")
    return path


def _detect_delimiter(path: Path, explicit: str | None) -> str:
    if explicit is not None:
        if explicit not in ALLOWED_DELIMITERS:
            raise FinanceOpsAuditError("Delimiter must be comma, semicolon, tab, or pipe.")
        return explicit
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            sample = handle.read(65_536)
    except UnicodeError as exc:
        raise FinanceOpsAuditError("CSV files must be UTF-8 or UTF-8 with BOM.") from exc
    if not sample.strip():
        raise FinanceOpsAuditError("CSV input is empty.")
    try:
        return csv.Sniffer().sniff(sample, delimiters="".join(ALLOWED_DELIMITERS)).delimiter
    except csv.Error:
        return ","


def _read_csv(
    path: Path,
    expected_columns: tuple[str, ...],
    *,
    delimiter: str | None,
) -> tuple[list[tuple[int, dict[str, str]]], str]:
    selected_delimiter = _detect_delimiter(path, delimiter)
    output: list[tuple[int, dict[str, str]]] = []
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle, delimiter=selected_delimiter, strict=True)
            raw_header = next(reader, None)
            if raw_header is None:
                raise FinanceOpsAuditError("CSV input must contain a header row.")
            header = [item.strip().casefold() for item in raw_header]
            if not 1 <= len(header) <= MAX_COLUMNS:
                raise FinanceOpsAuditError("CSV header contains an unsupported number of columns.")
            if len(header) != len(set(header)):
                raise FinanceOpsAuditError("CSV header contains duplicate names.")
            if set(header) != set(expected_columns) or len(header) != len(expected_columns):
                raise FinanceOpsAuditError(
                    "CSV headers must match the documented schema exactly; "
                    "remove unneeded or identifying columns before processing."
                )
            index = {name: position for position, name in enumerate(header)}
            for row_number, row in enumerate(reader, start=2):
                if not row or all(not cell.strip() for cell in row):
                    continue
                if len(output) >= MAX_DATA_ROWS:
                    raise FinanceOpsAuditError(
                        f"CSV input exceeds the {MAX_DATA_ROWS:,} data-row limit."
                    )
                if len(row) != len(header):
                    raise FinanceOpsAuditError(
                        f"CSV row {row_number} has an inconsistent number of columns."
                    )
                values = {name: row[index[name]].strip() for name in expected_columns}
                if any(not value for value in values.values()):
                    raise FinanceOpsAuditError(
                        f"CSV row {row_number} contains an empty required field."
                    )
                output.append((row_number, values))
    except FinanceOpsAuditError:
        raise
    except UnicodeError as exc:
        raise FinanceOpsAuditError("CSV files must be UTF-8 or UTF-8 with BOM.") from exc
    except csv.Error as exc:
        raise FinanceOpsAuditError("CSV contains invalid quoting or escaping.") from exc
    return output, selected_delimiter


def _text(value: str, field: str, row_number: int) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > MAX_IDENTIFIER_LENGTH:
        raise FinanceOpsAuditError(f"CSV row {row_number} has an invalid {field}.")
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise FinanceOpsAuditError(f"CSV row {row_number} has an invalid {field}.")
    return value.strip()


def _iso_date(value: str, field: str, row_number: int) -> date:
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise FinanceOpsAuditError(
            f"CSV row {row_number} has an invalid {field}; use YYYY-MM-DD."
        ) from None
    if parsed.isoformat() != value:
        raise FinanceOpsAuditError(
            f"CSV row {row_number} has an invalid {field}; use YYYY-MM-DD."
        )
    return parsed


def _currency(value: str, row_number: int) -> str:
    if not re.fullmatch(r"[A-Z]{3}", value):
        raise FinanceOpsAuditError(
            f"CSV row {row_number} currency must be a three-letter uppercase code."
        )
    return value


def _amount(value: str, row_number: int) -> Decimal:
    if not re.fullmatch(r"\d+(?:\.\d{1,8})?", value):
        raise FinanceOpsAuditError(
            f"CSV row {row_number} amount must be a positive decimal without separators."
        )
    try:
        parsed = Decimal(value)
    except InvalidOperation:
        raise FinanceOpsAuditError(f"CSV row {row_number} amount is invalid.") from None
    if not parsed.is_finite() or parsed <= 0 or parsed > MAX_AMOUNT:
        raise FinanceOpsAuditError(
            f"CSV row {row_number} amount must be finite and greater than zero."
        )
    return parsed


def _load_invoices(path: Path, delimiter: str | None) -> tuple[list[Invoice], str]:
    rows, used_delimiter = _read_csv(path, INVOICE_COLUMNS, delimiter=delimiter)
    invoices = [
        Invoice(
            row_number=row_number,
            invoice_id=_text(values["invoice_id"], "invoice_id", row_number),
            supplier_id=_text(values["supplier_id"], "supplier_id", row_number),
            invoice_number=_text(values["invoice_number"], "invoice_number", row_number),
            invoice_date=_iso_date(values["invoice_date"], "invoice_date", row_number),
            due_date=_iso_date(values["due_date"], "due_date", row_number),
            amount=_amount(values["amount"], row_number),
            currency=_currency(values["currency"], row_number),
        )
        for row_number, values in rows
    ]
    for invoice in invoices:
        if invoice.due_date < invoice.invoice_date:
            raise FinanceOpsAuditError(
                f"CSV row {invoice.row_number} due_date is before invoice_date."
            )
    return invoices, used_delimiter


def _load_payments(path: Path, delimiter: str | None) -> tuple[list[Payment], str]:
    rows, used_delimiter = _read_csv(path, PAYMENT_COLUMNS, delimiter=delimiter)
    payments = [
        Payment(
            row_number=row_number,
            payment_id=_text(values["payment_id"], "payment_id", row_number),
            invoice_id=_text(values["invoice_id"], "invoice_id", row_number),
            supplier_id=_text(values["supplier_id"], "supplier_id", row_number),
            payment_date=_iso_date(values["payment_date"], "payment_date", row_number),
            amount=_amount(values["amount"], row_number),
            currency=_currency(values["currency"], row_number),
        )
        for row_number, values in rows
    ]
    return payments, used_delimiter


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _decimal_text(value: Decimal | None) -> str | None:
    return None if value is None else format(value, "f")


def _exception(
    code: str,
    severity: str,
    *,
    invoice_rows: Iterable[int] = (),
    payment_rows: Iterable[int] = (),
    currency: str | None = None,
    invoice_amount: Decimal | None = None,
    valid_payment_total: Decimal | None = None,
    open_balance: Decimal | None = None,
) -> dict[str, Any]:
    descriptions = {
        "duplicate_invoice_id": "More than one invoice row uses the same invoice identifier.",
        "duplicate_invoice_key": "The same supplier and invoice number appear on multiple rows.",
        "duplicate_payment_id": "More than one payment row uses the same payment identifier.",
        "payment_without_invoice": "The payment references no invoice in the supplied export.",
        "ambiguous_invoice_reference": "The payment references an invoice identifier that appears more than once.",
        "supplier_mismatch": "The payment supplier does not match the referenced invoice supplier.",
        "currency_mismatch": "The payment currency does not match the referenced invoice currency.",
        "partial_payment": "Valid matched payments are below the invoice amount.",
        "overpayment": "Valid matched payments exceed the invoice amount.",
        "overdue_balance": "The invoice due date has passed and a balance remains open.",
    }
    return {
        "code": code,
        "severity": severity,
        "invoice_rows": sorted(set(invoice_rows)),
        "payment_rows": sorted(set(payment_rows)),
        "currency": currency,
        "invoice_amount": _decimal_text(invoice_amount),
        "valid_payment_total": _decimal_text(valid_payment_total),
        "open_balance": _decimal_text(open_balance),
        "description": descriptions[code],
    }


def analyze_invoice_payments(
    invoice_path: str | Path,
    payment_path: str | Path,
    *,
    as_of_date: str,
    invoice_delimiter: str | None = None,
    payment_delimiter: str | None = None,
) -> dict[str, Any]:
    """Match invoice and payment exports and emit review-only exceptions.

    Raw invoice IDs, payment IDs, supplier IDs, and invoice numbers are used only
    in memory for matching. The report contains row numbers, currencies, and exact
    amount strings, but never the source identifiers or customer/vendor names.
    """
    invoice_file = _input_path(invoice_path)
    payment_file = _input_path(payment_path)
    if invoice_file == payment_file:
        raise FinanceOpsAuditError("Invoice and payment inputs must be different files.")
    checked_on = _iso_date(as_of_date, "as_of_date", 0)
    invoices, detected_invoice_delimiter = _load_invoices(invoice_file, invoice_delimiter)
    payments, detected_payment_delimiter = _load_payments(payment_file, payment_delimiter)

    invoices_by_id: dict[str, list[Invoice]] = defaultdict(list)
    invoices_by_business_key: dict[tuple[str, str], list[Invoice]] = defaultdict(list)
    payments_by_id: dict[str, list[Payment]] = defaultdict(list)
    for invoice in invoices:
        invoices_by_id[invoice.invoice_id.casefold()].append(invoice)
        invoices_by_business_key[
            (invoice.supplier_id.casefold(), invoice.invoice_number.casefold())
        ].append(invoice)
    for payment in payments:
        payments_by_id[payment.payment_id.casefold()].append(payment)

    exceptions: list[dict[str, Any]] = []
    duplicate_invoice_ids = {
        key: rows for key, rows in invoices_by_id.items() if len(rows) > 1
    }
    duplicate_invoice_keys = {
        key: rows for key, rows in invoices_by_business_key.items() if len(rows) > 1
    }
    duplicate_payment_ids = {
        key: rows for key, rows in payments_by_id.items() if len(rows) > 1
    }

    for rows in duplicate_invoice_ids.values():
        exceptions.append(_exception(
            "duplicate_invoice_id",
            "high",
            invoice_rows=(row.row_number for row in rows),
        ))
    for rows in duplicate_invoice_keys.values():
        exceptions.append(_exception(
            "duplicate_invoice_key",
            "review",
            invoice_rows=(row.row_number for row in rows),
            currency=rows[0].currency if len({row.currency for row in rows}) == 1 else None,
        ))
    for rows in duplicate_payment_ids.values():
        exceptions.append(_exception(
            "duplicate_payment_id",
            "high",
            payment_rows=(row.row_number for row in rows),
        ))

    matched: dict[str, list[Payment]] = defaultdict(list)
    excluded_payment_rows: set[int] = {
        payment.row_number
        for rows in duplicate_payment_ids.values()
        for payment in rows
    }
    for payment in payments:
        if payment.row_number in excluded_payment_rows:
            continue
        invoice_matches = invoices_by_id.get(payment.invoice_id.casefold(), [])
        if not invoice_matches:
            excluded_payment_rows.add(payment.row_number)
            exceptions.append(_exception(
                "payment_without_invoice",
                "high",
                payment_rows=(payment.row_number,),
                currency=payment.currency,
            ))
            continue
        if len(invoice_matches) != 1:
            excluded_payment_rows.add(payment.row_number)
            exceptions.append(_exception(
                "ambiguous_invoice_reference",
                "high",
                invoice_rows=(item.row_number for item in invoice_matches),
                payment_rows=(payment.row_number,),
                currency=payment.currency,
            ))
            continue
        invoice = invoice_matches[0]
        if payment.supplier_id.casefold() != invoice.supplier_id.casefold():
            excluded_payment_rows.add(payment.row_number)
            exceptions.append(_exception(
                "supplier_mismatch",
                "high",
                invoice_rows=(invoice.row_number,),
                payment_rows=(payment.row_number,),
                currency=payment.currency,
                invoice_amount=invoice.amount,
            ))
            continue
        if payment.currency != invoice.currency:
            excluded_payment_rows.add(payment.row_number)
            exceptions.append(_exception(
                "currency_mismatch",
                "high",
                invoice_rows=(invoice.row_number,),
                payment_rows=(payment.row_number,),
                currency=invoice.currency,
                invoice_amount=invoice.amount,
            ))
            continue
        matched[invoice.invoice_id.casefold()].append(payment)

    for invoice in invoices:
        invoice_key = invoice.invoice_id.casefold()
        if len(invoices_by_id[invoice_key]) != 1:
            continue
        valid_payments = matched.get(invoice_key, [])
        payment_total = sum((payment.amount for payment in valid_payments), Decimal("0"))
        balance = invoice.amount - payment_total
        payment_rows = [payment.row_number for payment in valid_payments]
        if payment_total > invoice.amount:
            exceptions.append(_exception(
                "overpayment",
                "high",
                invoice_rows=(invoice.row_number,),
                payment_rows=payment_rows,
                currency=invoice.currency,
                invoice_amount=invoice.amount,
                valid_payment_total=payment_total,
                open_balance=balance,
            ))
        elif Decimal("0") < payment_total < invoice.amount:
            exceptions.append(_exception(
                "partial_payment",
                "review",
                invoice_rows=(invoice.row_number,),
                payment_rows=payment_rows,
                currency=invoice.currency,
                invoice_amount=invoice.amount,
                valid_payment_total=payment_total,
                open_balance=balance,
            ))
        if invoice.due_date < checked_on and balance > 0:
            exceptions.append(_exception(
                "overdue_balance",
                "attention",
                invoice_rows=(invoice.row_number,),
                payment_rows=payment_rows,
                currency=invoice.currency,
                invoice_amount=invoice.amount,
                valid_payment_total=payment_total,
                open_balance=balance,
            ))

    exceptions.sort(key=lambda item: (
        item["code"],
        item["invoice_rows"],
        item["payment_rows"],
    ))
    counts = Counter(item["code"] for item in exceptions)
    matched_payment_count = sum(len(items) for items in matched.values())
    excluded_payment_count = len(excluded_payment_rows)
    return {
        "schema_version": 1,
        "report_type": "finance_ops_invoice_payment_exception_audit",
        "as_of_date": checked_on.isoformat(),
        "inputs": {
            "invoice_file_sha256": _sha256(invoice_file),
            "payment_file_sha256": _sha256(payment_file),
            "invoice_delimiter": "TAB" if detected_invoice_delimiter == "\t" else detected_invoice_delimiter,
            "payment_delimiter": "TAB" if detected_payment_delimiter == "\t" else detected_payment_delimiter,
        },
        "metrics": {
            "invoice_rows": len(invoices),
            "payment_rows": len(payments),
            "matched_payment_rows": matched_payment_count,
            "excluded_payment_rows": excluded_payment_count,
            "exception_count": len(exceptions),
            "exception_counts_by_code": dict(sorted(counts.items())),
        },
        "exceptions": exceptions,
        "human_review": {
            "status": "pending",
            "review_required": bool(exceptions),
            "automated_accounting_decision": False,
        },
        "privacy": {
            "raw_invoice_ids_in_report": False,
            "raw_payment_ids_in_report": False,
            "raw_supplier_ids_in_report": False,
            "invoice_numbers_in_report": False,
            "raw_source_rows_persisted": False,
            "processing_mode": "local_file_processing_only",
        },
        "limitations": [
            "This report matches only the supplied invoice and payment CSV exports; it does not validate completeness of either source system.",
            "An exception is a review signal, not proof of fraud, error, a disputed debt, or a required accounting adjustment.",
            "The tool does not provide accounting, tax, legal, or payment advice.",
            "The tool never connects to a bank, posts accounting entries, approves invoices, schedules payments, or moves money.",
            "Only positive payment amounts and single-currency invoice matches are supported; credits, refunds, FX conversion, and netting are outside scope.",
            "Review all exceptions against source documents before taking action.",
        ],
    }


def _write_new_report(path: Path, report: dict[str, Any]) -> None:
    destination = path.expanduser().resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        with destination.open("x", encoding="utf-8", newline="\n") as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    except FileExistsError:
        raise FinanceOpsAuditError("Report already exists; choose a new path.") from None


def _write_xlsx_report(path: Path, report: dict[str, Any]) -> None:
    """Write a privacy-minimized three-sheet workbook without overwriting files."""
    requested = path.expanduser()
    if requested.is_symlink():
        raise FinanceOpsAuditError("Report destination must not be a symbolic link.")
    destination = requested.resolve()
    if destination.suffix.casefold() != ".xlsx":
        raise FinanceOpsAuditError("XLSX output paths must use the .xlsx extension.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise FinanceOpsAuditError("Report already exists; choose a new path.")

    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
    except ImportError:
        raise FinanceOpsAuditError(
            "XLSX reports require openpyxl; install the finance-ops-exception-auditor package."
        ) from None

    workbook = Workbook()
    summary = workbook.active
    summary.title = "Summary"
    summary.append(["Field", "Value"])

    metrics = report["metrics"]
    inputs = report["inputs"]
    privacy = report["privacy"]
    human_review = report["human_review"]
    summary_rows = [
        ("Report type", report["report_type"]),
        ("As-of date", report["as_of_date"]),
        ("Invoice rows", metrics["invoice_rows"]),
        ("Payment rows", metrics["payment_rows"]),
        ("Matched payment rows", metrics["matched_payment_rows"]),
        ("Excluded payment rows", metrics["excluded_payment_rows"]),
        ("Exception count", metrics["exception_count"]),
        (
            "Exception counts by code",
            json.dumps(metrics["exception_counts_by_code"], ensure_ascii=False, sort_keys=True),
        ),
        ("Invoice source SHA-256", inputs["invoice_file_sha256"]),
        ("Payment source SHA-256", inputs["payment_file_sha256"]),
        ("Human review status", human_review["status"]),
        ("Automated accounting decision", str(human_review["automated_accounting_decision"]).lower()),
        ("Processing mode", privacy["processing_mode"]),
        ("Raw invoice IDs in report", str(privacy["raw_invoice_ids_in_report"]).lower()),
        ("Raw payment IDs in report", str(privacy["raw_payment_ids_in_report"]).lower()),
        ("Raw supplier IDs in report", str(privacy["raw_supplier_ids_in_report"]).lower()),
        ("Invoice numbers in report", str(privacy["invoice_numbers_in_report"]).lower()),
    ]
    for row in summary_rows:
        summary.append(list(row))

    exceptions = workbook.create_sheet("Exceptions")
    exception_headers = [
        "Code",
        "Severity",
        "Invoice source rows",
        "Payment source rows",
        "Currency",
        "Invoice amount",
        "Valid payment total",
        "Open balance",
        "Description",
    ]
    exceptions.append(exception_headers)
    if report["exceptions"]:
        for item in report["exceptions"]:
            exceptions.append([
                item["code"],
                item["severity"],
                ", ".join(str(value) for value in item["invoice_rows"]),
                ", ".join(str(value) for value in item["payment_rows"]),
                item["currency"] or "",
                item["invoice_amount"] or "",
                item["valid_payment_total"] or "",
                item["open_balance"] or "",
                item["description"],
            ])
    else:
        exceptions.append(["none", "", "", "", "", "", "", "", "No review exceptions were flagged."])

    limitations = workbook.create_sheet("Limitations")
    limitations.append(["Review limitations"])
    for limitation in report["limitations"]:
        limitations.append([limitation])
    limitations.append(["Human review status"])
    limitations.append(["PENDING — automated output is not an accounting decision."])

    header_fill = PatternFill(fill_type="solid", fgColor="183153")
    header_font = Font(bold=True, color="FFFFFF")
    for sheet in workbook.worksheets:
        sheet.freeze_panes = "A2"
        sheet.sheet_view.showGridLines = False
        for cell in sheet[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(vertical="top", wrap_text=True)
        for row in sheet.iter_rows(min_row=2):
            for cell in row:
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                # All report strings are literal text. No user-controlled formula is emitted.
                if isinstance(cell.value, str):
                    cell.data_type = "s"
        for column in sheet.columns:
            letter = column[0].column_letter
            width = max(
                (len(str(cell.value or "")) for cell in column),
                default=10,
            )
            sheet.column_dimensions[letter].width = min(max(width + 2, 14), 60)

    exceptions.auto_filter.ref = exceptions.dimensions
    workbook.properties.title = "Finance Operations Exception Review"
    workbook.properties.subject = "Local invoice/payment exception report; human review pending"
    workbook.properties.creator = "AI Business Ecosystem"

    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            prefix=".finance-ops-report-",
            suffix=".xlsx",
            dir=str(destination.parent),
            delete=False,
        ) as handle:
            temporary_path = Path(handle.name)
        workbook.save(temporary_path)
        with zipfile.ZipFile(temporary_path, "r") as archive:
            if archive.testzip() is not None:
                raise FinanceOpsAuditError("Generated XLSX workbook failed archive integrity verification.")
        try:
            # Atomic no-overwrite commit on the destination filesystem.
            os.link(temporary_path, destination)
        except FileExistsError:
            raise FinanceOpsAuditError("Report already exists; choose a new path.") from None
        except OSError:
            raise FinanceOpsAuditError("The XLSX report could not be committed safely.") from None
    except FinanceOpsAuditError:
        raise
    except (OSError, zipfile.BadZipFile):
        raise FinanceOpsAuditError("The XLSX report could not be written or verified.") from None
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="finance-ops-audit",
        description="Create a local, review-only invoice/payment exception report.",
    )
    parser.add_argument("--invoices", required=True, type=Path, help="Invoice CSV export.")
    parser.add_argument("--payments", required=True, type=Path, help="Payment CSV export.")
    parser.add_argument("--as-of", required=True, help="Review date in YYYY-MM-DD format.")
    parser.add_argument("--invoice-delimiter", choices=(",", ";", "TAB", "|"))
    parser.add_argument("--payment-delimiter", choices=(",", ";", "TAB", "|"))
    parser.add_argument(
        "--format",
        dest="report_format",
        choices=("json", "xlsx"),
        default="json",
        help="Report format. JSON is the default; XLSX creates Summary, Exceptions, and Limitations sheets.",
    )
    parser.add_argument(
        "--out",
        type=Path,
        help="New report path. XLSX output requires an explicit .xlsx path; existing files are never overwritten.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    _configure_utf8_stdio()
    args = build_parser().parse_args(argv)
    invoice_delimiter = "\t" if args.invoice_delimiter == "TAB" else args.invoice_delimiter
    payment_delimiter = "\t" if args.payment_delimiter == "TAB" else args.payment_delimiter
    try:
        invoice_file = _input_path(args.invoices)
        payment_file = _input_path(args.payments)
        if invoice_file == payment_file:
            raise FinanceOpsAuditError("Invoice and payment inputs must be different files.")
        if args.report_format == "xlsx" and args.out is None:
            raise FinanceOpsAuditError("XLSX format requires an explicit --out path.")
        if args.out:
            requested_output = args.out.expanduser()
            if requested_output.is_symlink():
                raise FinanceOpsAuditError("Report destination must not be a symbolic link.")
            destination = requested_output.resolve()
            if destination in {invoice_file, payment_file}:
                raise FinanceOpsAuditError("Report path must differ from both input files.")
            if destination.exists():
                raise FinanceOpsAuditError("Report already exists; choose a new path.")
            if args.report_format == "xlsx" and destination.suffix.casefold() != ".xlsx":
                raise FinanceOpsAuditError("XLSX output paths must use the .xlsx extension.")
        report = analyze_invoice_payments(
            invoice_file,
            payment_file,
            as_of_date=args.as_of,
            invoice_delimiter=invoice_delimiter,
            payment_delimiter=payment_delimiter,
        )
        if args.out:
            if args.report_format == "xlsx":
                _write_xlsx_report(args.out, report)
            else:
                _write_new_report(args.out, report)
        if args.report_format == "xlsx":
            print(json.dumps({
                "status": "created",
                "format": "xlsx",
                "report": str(args.out.expanduser().resolve()),
                "exception_count": report["metrics"]["exception_count"],
                "human_review": report["human_review"]["status"],
                "raw_identifiers_in_report": False,
            }, ensure_ascii=False, sort_keys=True))
        else:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        return 1 if report["metrics"]["exception_count"] else 0
    except (FinanceOpsAuditError, OSError) as exc:
        print(f"finance-ops-audit: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

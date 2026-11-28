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
from typing import Any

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
MAX_ROWS = 100_000
MAX_COLUMNS = 16
MAX_IDENTIFIER_LENGTH = 128
MAX_AMOUNT = Decimal("1e24")
MAX_AMOUNT_TOLERANCE = Decimal("1.00")

LEDGER_COLUMNS = (
    "entry_id",
    "reference",
    "transaction_date",
    "amount",
    "currency",
    "direction",
)
BANK_COLUMNS = (
    "transaction_id",
    "reference",
    "transaction_date",
    "amount",
    "currency",
    "direction",
)


class ReconciliationError(ValueError):
    """Raised when an input file or report path is not safe or supported."""


@dataclass(frozen=True)
class Entry:
    row_number: int
    source_id: str
    reference: str
    transaction_date: date
    amount: Decimal
    currency: str
    direction: str


def _safe_input(value: str | Path) -> Path:
    supplied = Path(value).expanduser()
    if supplied.is_symlink():
        raise ReconciliationError("Input paths must not be symbolic links.")
    try:
        resolved = supplied.resolve(strict=True)
    except OSError:
        raise ReconciliationError("Each input must be an accessible existing file.") from None
    if not resolved.is_file():
        raise ReconciliationError("Each input must be a regular file.")
    if resolved.stat().st_size <= 0 or resolved.stat().st_size > MAX_INPUT_BYTES:
        raise ReconciliationError("Each CSV input must be non-empty and no larger than 25 MiB.")
    return resolved


def _read_rows(path: Path, columns: tuple[str, ...], source_id_name: str) -> list[Entry]:
    rows: list[Entry] = []
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle, strict=True)
            header = next(reader, None)
            if header is None:
                raise ReconciliationError("CSV input must contain a header row.")
            normalized = [item.strip().casefold() for item in header]
            if len(normalized) != len(columns) or set(normalized) != set(columns):
                raise ReconciliationError(
                    "CSV headers must match the documented schema exactly; "
                    "remove descriptions, names, account details, and unrelated columns."
                )
            if len(normalized) > MAX_COLUMNS or len(normalized) != len(set(normalized)):
                raise ReconciliationError("CSV header contains an unsupported or duplicate column.")
            positions = {name: index for index, name in enumerate(normalized)}

            for row_number, row in enumerate(reader, start=2):
                if not row or all(not cell.strip() for cell in row):
                    continue
                if len(rows) >= MAX_ROWS:
                    raise ReconciliationError(f"CSV exceeds the {MAX_ROWS:,} data-row limit.")
                if len(row) != len(columns):
                    raise ReconciliationError(f"CSV row {row_number} has an inconsistent column count.")

                values = {name: row[positions[name]].strip() for name in columns}
                source_id = _required_text(values[source_id_name], source_id_name, row_number)
                reference = _optional_text(values["reference"], "reference", row_number)
                transaction_date = _iso_date(values["transaction_date"], row_number)
                amount = _amount(values["amount"], row_number)
                currency = values["currency"]
                if not re.fullmatch(r"[A-Z]{3}", currency):
                    raise ReconciliationError(
                        f"CSV row {row_number} currency must be a three-letter uppercase code."
                    )
                direction = values["direction"].upper()
                if direction not in {"DEBIT", "CREDIT"}:
                    raise ReconciliationError(
                        f"CSV row {row_number} direction must be DEBIT or CREDIT."
                    )
                rows.append(Entry(
                    row_number=row_number,
                    source_id=source_id,
                    reference=reference,
                    transaction_date=transaction_date,
                    amount=amount,
                    currency=currency,
                    direction=direction,
                ))
    except ReconciliationError:
        raise
    except (OSError, UnicodeError, csv.Error):
        raise ReconciliationError("CSV could not be read as a valid UTF-8 delimited file.") from None
    return rows


def _required_text(value: str, field: str, row_number: int) -> str:
    if not value or len(value) > MAX_IDENTIFIER_LENGTH:
        raise ReconciliationError(f"CSV row {row_number} has an invalid {field}.")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        raise ReconciliationError(f"CSV row {row_number} has an invalid {field}.")
    return value


def _optional_text(value: str, field: str, row_number: int) -> str:
    if len(value) > MAX_IDENTIFIER_LENGTH:
        raise ReconciliationError(f"CSV row {row_number} has an invalid {field}.")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        raise ReconciliationError(f"CSV row {row_number} has an invalid {field}.")
    return value


def _iso_date(value: str, row_number: int) -> date:
    try:
        result = date.fromisoformat(value)
    except ValueError:
        raise ReconciliationError(
            f"CSV row {row_number} transaction_date must use YYYY-MM-DD."
        ) from None
    if result.isoformat() != value:
        raise ReconciliationError(
            f"CSV row {row_number} transaction_date must use YYYY-MM-DD."
        )
    return result


def _amount(value: str, row_number: int) -> Decimal:
    if not re.fullmatch(r"\d+(?:\.\d{1,8})?", value):
        raise ReconciliationError(
            f"CSV row {row_number} amount must be a positive decimal without separators."
        )
    try:
        result = Decimal(value)
    except InvalidOperation:
        raise ReconciliationError(f"CSV row {row_number} amount is invalid.") from None
    if not result.is_finite() or result <= 0 or result > MAX_AMOUNT:
        raise ReconciliationError(
            f"CSV row {row_number} amount must be finite and greater than zero."
        )
    return result


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _decimal_text(value: Decimal) -> str:
    return format(value, "f")


def _aggregate(rows: list[Entry]) -> dict[tuple[str, str], Decimal]:
    totals: dict[tuple[str, str], Decimal] = defaultdict(lambda: Decimal("0"))
    for row in rows:
        totals[(row.currency, row.direction)] += row.amount
    return dict(totals)


def _duplicate_ids(rows: list[Entry]) -> dict[str, list[Entry]]:
    grouped: dict[str, list[Entry]] = defaultdict(list)
    for row in rows:
        grouped[row.source_id.casefold()].append(row)
    return {key: group for key, group in grouped.items() if len(group) > 1}


def reconcile(
    ledger_path: str | Path,
    bank_path: str | Path,
    *,
    date_window_days: int = 3,
    amount_tolerance: str | Decimal = "0",
) -> dict[str, Any]:
    """Compare minimized ledger and bank exports with conservative one-to-one rules.

    Exact reference + currency + direction + amount-within-tolerance + date-window
    matches may be accepted when the relationship is unique in both directions.
    Amount/date-only matches are review candidates and are never auto-accepted.
    Source IDs and raw references are used only in memory and never enter reports.
    """
    if isinstance(date_window_days, bool) or not isinstance(date_window_days, int):
        raise ReconciliationError("date_window_days must be an integer between 0 and 31.")
    if not 0 <= date_window_days <= 31:
        raise ReconciliationError("date_window_days must be between 0 and 31.")
    try:
        tolerance = amount_tolerance if isinstance(amount_tolerance, Decimal) else Decimal(str(amount_tolerance))
    except InvalidOperation:
        raise ReconciliationError("amount_tolerance must be a valid non-negative decimal.") from None
    if not tolerance.is_finite() or tolerance < 0 or tolerance > MAX_AMOUNT_TOLERANCE:
        raise ReconciliationError("amount_tolerance must be between 0 and 1.00.")

    ledger_file = _safe_input(ledger_path)
    bank_file = _safe_input(bank_path)
    if ledger_file == bank_file:
        raise ReconciliationError("Ledger and bank inputs must be different files.")

    ledger = _read_rows(ledger_file, LEDGER_COLUMNS, "entry_id")
    bank = _read_rows(bank_file, BANK_COLUMNS, "transaction_id")

    duplicate_ledger = _duplicate_ids(ledger)
    duplicate_bank = _duplicate_ids(bank)
    invalid_ledger_rows = {
        row.row_number for group in duplicate_ledger.values() for row in group
    }
    invalid_bank_rows = {
        row.row_number for group in duplicate_bank.values() for row in group
    }

    exceptions: list[dict[str, Any]] = []
    for group in duplicate_ledger.values():
        exceptions.append({
            "code": "duplicate_ledger_id",
            "severity": "high",
            "ledger_rows": sorted(row.row_number for row in group),
            "bank_rows": [],
            "description": "Ledger identifier occurs more than once; all affected rows are excluded from matching.",
        })
    for group in duplicate_bank.values():
        exceptions.append({
            "code": "duplicate_bank_transaction_id",
            "severity": "high",
            "ledger_rows": [],
            "bank_rows": sorted(row.row_number for row in group),
            "description": "Bank transaction identifier occurs more than once; all affected rows are excluded from matching.",
        })

    valid_bank = [row for row in bank if row.row_number not in invalid_bank_rows]
    bank_by_reference: dict[str, list[Entry]] = defaultdict(list)
    ledger_by_reference: dict[str, list[Entry]] = defaultdict(list)
    bank_by_amount: dict[tuple[str, str, Decimal], list[Entry]] = defaultdict(list)
    for row in valid_bank:
        if row.reference:
            bank_by_reference[row.reference.casefold()].append(row)
        bank_by_amount[(row.currency, row.direction, row.amount)].append(row)
    for row in ledger:
        if row.row_number not in invalid_ledger_rows and row.reference:
            ledger_by_reference[row.reference.casefold()].append(row)

    strong_edges: dict[int, set[int]] = defaultdict(set)
    fallback_edges: dict[int, set[int]] = defaultdict(set)
    mismatch_exceptions: list[dict[str, Any]] = []
    ambiguous_references_reported: set[str] = set()
    ledger_by_row = {row.row_number: row for row in ledger}
    bank_by_row = {row.row_number: row for row in bank}

    for left in ledger:
        if left.row_number in invalid_ledger_rows:
            continue

        reference_candidates = (
            bank_by_reference.get(left.reference.casefold(), [])
            if left.reference else []
        )
        if reference_candidates:
            reference_key = left.reference.casefold()
            ledger_reference_candidates = ledger_by_reference[reference_key]
            if len(ledger_reference_candidates) != 1 or len(reference_candidates) != 1:
                if reference_key not in ambiguous_references_reported:
                    exceptions.append({
                        "code": "ambiguous_reference_match",
                        "severity": "high",
                        "ledger_rows": sorted(row.row_number for row in ledger_reference_candidates),
                        "bank_rows": sorted(row.row_number for row in reference_candidates),
                        "description": (
                            "Reference occurs more than once in one or both inputs; "
                            "the entire reference group requires human review."
                        ),
                    })
                    ambiguous_references_reported.add(reference_key)
                continue

            reasons: set[str] = set()
            compatible: list[Entry] = []
            for right in reference_candidates:
                row_reasons: set[str] = set()
                if right.currency != left.currency:
                    row_reasons.add("currency_mismatch")
                if right.direction != left.direction:
                    row_reasons.add("direction_mismatch")
                if abs(right.amount - left.amount) > tolerance:
                    row_reasons.add("amount_mismatch")
                if abs((right.transaction_date - left.transaction_date).days) > date_window_days:
                    row_reasons.add("date_mismatch")
                if row_reasons:
                    reasons.update(row_reasons)
                else:
                    compatible.append(right)
            if compatible:
                strong_edges[left.row_number].update(row.row_number for row in compatible)
            elif reasons:
                mismatch_exceptions.append({
                    "code": "same_reference_mismatch",
                    "severity": "high",
                    "ledger_rows": [left.row_number],
                    "bank_rows": sorted(row.row_number for row in reference_candidates),
                    "reasons": sorted(reasons),
                    "description": "A reference was found, but amount, currency, direction, or date constraints did not all pass.",
                })
            continue

        # Fallback is intentionally exact on amount/currency/direction and narrow on date.
        # It is never auto-accepted because references did not confirm identity.
        candidates = bank_by_amount.get((left.currency, left.direction, left.amount), [])
        dated = [
            right for right in candidates
            if abs((right.transaction_date - left.transaction_date).days) <= date_window_days
        ]
        if dated:
            fallback_edges[left.row_number].update(row.row_number for row in dated)

    # Strong reference matches are accepted only when one-to-one and reciprocal.
    bank_to_strong_ledgers: dict[int, set[int]] = defaultdict(set)
    for ledger_row, bank_rows in strong_edges.items():
        for bank_row in bank_rows:
            bank_to_strong_ledgers[bank_row].add(ledger_row)

    matched_pairs: list[tuple[Entry, Entry]] = []
    matched_ledger_rows: set[int] = set()
    matched_bank_rows: set[int] = set()
    for ledger_row, bank_rows in sorted(strong_edges.items()):
        if len(bank_rows) == 1:
            bank_row = next(iter(bank_rows))
            if len(bank_to_strong_ledgers[bank_row]) == 1:
                matched_pairs.append((ledger_by_row[ledger_row], bank_by_row[bank_row]))
                matched_ledger_rows.add(ledger_row)
                matched_bank_rows.add(bank_row)
                continue
        exceptions.append({
            "code": "ambiguous_reference_match",
            "severity": "high",
            "ledger_rows": [ledger_row],
            "bank_rows": sorted(bank_rows),
            "description": "Reference-based match is not one-to-one; no automatic match was accepted.",
        })

    # Amount/date-only pairs remain review candidates. They are never auto-accepted.
    bank_to_fallback_ledgers: dict[int, set[int]] = defaultdict(set)
    for ledger_row, bank_rows in fallback_edges.items():
        if ledger_row in matched_ledger_rows:
            continue
        for bank_row in bank_rows:
            if bank_row not in matched_bank_rows:
                bank_to_fallback_ledgers[bank_row].add(ledger_row)

    review_candidates: list[dict[str, Any]] = []
    for ledger_row, bank_rows in sorted(fallback_edges.items()):
        if ledger_row in matched_ledger_rows:
            continue
        available = sorted(bank_row for bank_row in bank_rows if bank_row not in matched_bank_rows)
        if not available:
            continue
        reciprocal_unique = (
            len(available) == 1 and len(bank_to_fallback_ledgers[available[0]]) == 1
        )
        for bank_row in available:
            left = ledger_by_row[ledger_row]
            right = bank_by_row[bank_row]
            review_candidates.append({
                "ledger_row": ledger_row,
                "bank_row": bank_row,
                "ledger_amount": _decimal_text(left.amount),
                "bank_amount": _decimal_text(right.amount),
                "currency": left.currency,
                "direction": left.direction,
                "date_difference_days": abs((right.transaction_date - left.transaction_date).days),
                "candidate_status": "unique_review_candidate" if reciprocal_unique else "ambiguous_review_candidate",
            })

    for item in mismatch_exceptions:
        exceptions.append(item)

    # Record a non-unique fallback as one grouped exception, not as an automatic match.
    ambiguous_fallback_rows = [
        row for row in review_candidates if row["candidate_status"] == "ambiguous_review_candidate"
    ]
    if ambiguous_fallback_rows:
        exceptions.append({
            "code": "ambiguous_amount_date_candidate",
            "severity": "review",
            "ledger_rows": sorted({row["ledger_row"] for row in ambiguous_fallback_rows}),
            "bank_rows": sorted({row["bank_row"] for row in ambiguous_fallback_rows}),
            "description": "Amount/date-only candidates are not unique; a human must choose whether any records correspond.",
        })

    unmatched_ledger = [row for row in ledger if row.row_number not in matched_ledger_rows]
    unmatched_bank = [row for row in bank if row.row_number not in matched_bank_rows]

    ledger_totals = _aggregate(ledger)
    bank_totals = _aggregate(bank)
    total_keys = sorted(set(ledger_totals) | set(bank_totals))
    control_totals = []
    for currency, direction in total_keys:
        ledger_total = ledger_totals.get((currency, direction), Decimal("0"))
        bank_total = bank_totals.get((currency, direction), Decimal("0"))
        control_totals.append({
            "currency": currency,
            "direction": direction,
            "ledger_total": _decimal_text(ledger_total),
            "bank_total": _decimal_text(bank_total),
            "difference_bank_minus_ledger": _decimal_text(bank_total - ledger_total),
        })

    return {
        "schema_version": 1,
        "report_type": "bank_ledger_reconciliation_review",
        "matching_policy": {
            "automatic_match": "unique one-to-one exact reference, same currency/direction, amount within explicit tolerance, date within window",
            "fallback": "exact amount, currency, direction, and date-window candidates only; always human review",
            "date_window_days": date_window_days,
            "amount_tolerance": _decimal_text(tolerance),
        },
        "inputs": {
            "ledger_sha256": _sha256(ledger_file),
            "bank_sha256": _sha256(bank_file),
        },
        "metrics": {
            "ledger_rows": len(ledger),
            "bank_rows": len(bank),
            "matched_rows": len(matched_pairs),
            "review_candidate_count": len(review_candidates),
            "unmatched_ledger_rows": len(unmatched_ledger),
            "unmatched_bank_rows": len(unmatched_bank),
            "exception_count": len(exceptions),
            "exception_counts_by_code": dict(sorted(Counter(x["code"] for x in exceptions).items())),
        },
        "matched_pairs": [
            {
                "ledger_row": left.row_number,
                "bank_row": right.row_number,
                "ledger_amount": _decimal_text(left.amount),
                "bank_amount": _decimal_text(right.amount),
                "difference": _decimal_text(right.amount - left.amount),
                "currency": left.currency,
                "direction": left.direction,
                "date_difference_days": abs((right.transaction_date - left.transaction_date).days),
                "matched_by": "reference",
            }
            for left, right in matched_pairs
        ],
        "review_candidates": review_candidates,
        "unmatched_ledger": [
            {
                "row": row.row_number,
                "date": row.transaction_date.isoformat(),
                "amount": _decimal_text(row.amount),
                "currency": row.currency,
                "direction": row.direction,
            }
            for row in unmatched_ledger
        ],
        "unmatched_bank": [
            {
                "row": row.row_number,
                "date": row.transaction_date.isoformat(),
                "amount": _decimal_text(row.amount),
                "currency": row.currency,
                "direction": row.direction,
            }
            for row in unmatched_bank
        ],
        "control_totals": control_totals,
        "exceptions": sorted(
            exceptions,
            key=lambda item: (item["code"], item["ledger_rows"], item["bank_rows"]),
        ),
        "human_review": {
            "status": "pending",
            "review_required": True,
            "automated_accounting_decision": False,
            "fallback_matches_auto_accepted": False,
        },
        "privacy": {
            "raw_entry_ids_in_report": False,
            "raw_transaction_ids_in_report": False,
            "raw_references_in_report": False,
            "descriptions_in_report": False,
            "source_rows_persisted": False,
            "processing_mode": "local_file_processing_only",
        },
        "limitations": [
            "Only exact, unique reference-based pairs are accepted as matched; amount/date-only pairs remain review candidates.",
            "The tool does not connect to banks or accounting platforms and does not verify statement completeness.",
            "Rounding tolerance is explicit and does not establish that a difference is immaterial or correct.",
            "Control totals are arithmetic comparisons of supplied files, not bank balance certification or accounting sign-off.",
            "Transfers, fees, interest, reversals, refunds, FX conversion, split/merged payments, and many-to-many matching are outside scope.",
            "No transaction is categorized, journaled, approved, or changed; all review candidates and exceptions require a qualified human reviewer.",
        ],
    }


def _report_path(path: str | Path, extension: str) -> Path:
    requested = Path(path).expanduser()
    if requested.is_symlink():
        raise ReconciliationError("Report paths must not be symbolic links.")
    destination = requested.resolve()
    if destination.suffix.casefold() != extension:
        raise ReconciliationError(f"Report path must use the {extension} extension.")
    if destination.exists():
        raise ReconciliationError("Report already exists; choose a new path.")
    return destination


def _write_json(path: Path, report: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="utf-8", newline="\n") as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    except FileExistsError:
        raise ReconciliationError("Report already exists; choose a new path.") from None


def _write_xlsx(path: Path, report: dict[str, Any]) -> None:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
    except ImportError:
        raise ReconciliationError("XLSX output requires openpyxl>=3.1.") from None
    path.parent.mkdir(parents=True, exist_ok=True)
    workbook = Workbook()
    summary = workbook.active
    summary.title = "Summary"
    summary.append(["Field", "Value"])
    for key, value in [
        ("Report type", report["report_type"]),
        ("Ledger rows", report["metrics"]["ledger_rows"]),
        ("Bank rows", report["metrics"]["bank_rows"]),
        ("Matched rows", report["metrics"]["matched_rows"]),
        ("Review candidate count", report["metrics"]["review_candidate_count"]),
        ("Unmatched ledger rows", report["metrics"]["unmatched_ledger_rows"]),
        ("Unmatched bank rows", report["metrics"]["unmatched_bank_rows"]),
        ("Exception count", report["metrics"]["exception_count"]),
        ("Human review status", report["human_review"]["status"]),
        ("Automated accounting decision", "false"),
        ("Matching policy", report["matching_policy"]["automatic_match"]),
        ("Date window days", report["matching_policy"]["date_window_days"]),
        ("Amount tolerance", report["matching_policy"]["amount_tolerance"]),
        ("Ledger source SHA-256", report["inputs"]["ledger_sha256"]),
        ("Bank source SHA-256", report["inputs"]["bank_sha256"]),
    ]:
        summary.append([key, value])

    control = workbook.create_sheet("Control Totals")
    control.append(["Currency", "Direction", "Ledger total", "Bank total", "Bank minus ledger"])
    for row in report["control_totals"]:
        control.append([
            row["currency"], row["direction"], row["ledger_total"],
            row["bank_total"], row["difference_bank_minus_ledger"],
        ])

    matched = workbook.create_sheet("Matched")
    matched.append([
        "Ledger row", "Bank row", "Ledger amount", "Bank amount", "Difference",
        "Currency", "Direction", "Date difference (days)", "Matched by",
    ])
    for row in report["matched_pairs"]:
        matched.append([
            row["ledger_row"], row["bank_row"], row["ledger_amount"], row["bank_amount"],
            row["difference"], row["currency"], row["direction"],
            row["date_difference_days"], row["matched_by"],
        ])

    candidates = workbook.create_sheet("Review Candidates")
    candidates.append([
        "Ledger row", "Bank row", "Ledger amount", "Bank amount", "Currency",
        "Direction", "Date difference (days)", "Candidate status",
    ])
    for row in report["review_candidates"]:
        candidates.append([
            row["ledger_row"], row["bank_row"], row["ledger_amount"], row["bank_amount"],
            row["currency"], row["direction"], row["date_difference_days"],
            row["candidate_status"],
        ])

    exceptions = workbook.create_sheet("Exceptions")
    exceptions.append(["Code", "Severity", "Ledger rows", "Bank rows", "Reasons", "Description"])
    for row in report["exceptions"]:
        exceptions.append([
            row["code"], row["severity"], ", ".join(map(str, row["ledger_rows"])),
            ", ".join(map(str, row["bank_rows"])), ", ".join(row.get("reasons", [])),
            row["description"],
        ])

    unmatched_ledger = workbook.create_sheet("Unmatched Ledger")
    unmatched_ledger.append(["Source row", "Date", "Amount", "Currency", "Direction"])
    for row in report["unmatched_ledger"]:
        unmatched_ledger.append([row["row"], row["date"], row["amount"], row["currency"], row["direction"]])

    unmatched_bank = workbook.create_sheet("Unmatched Bank")
    unmatched_bank.append(["Source row", "Date", "Amount", "Currency", "Direction"])
    for row in report["unmatched_bank"]:
        unmatched_bank.append([row["row"], row["date"], row["amount"], row["currency"], row["direction"]])

    limitations = workbook.create_sheet("Limitations")
    limitations.append(["Review limitations"])
    for item in report["limitations"]:
        limitations.append([item])
    limitations.append(["Human review status"])
    limitations.append(["PENDING — no automated accounting decision has been made."])

    for sheet in workbook.worksheets:
        sheet.freeze_panes = "A2"
        sheet.sheet_view.showGridLines = False
        for cell in sheet[1]:
            cell.fill = PatternFill(fill_type="solid", fgColor="183153")
            cell.font = Font(bold=True, color="FFFFFF")
            cell.alignment = Alignment(vertical="top", wrap_text=True)
        for row in sheet.iter_rows(min_row=2):
            for cell in row:
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                if isinstance(cell.value, str):
                    cell.data_type = "s"
        for column in sheet.columns:
            letter = column[0].column_letter
            width = max((len(str(cell.value or "")) for cell in column), default=10)
            sheet.column_dimensions[letter].width = min(max(width + 2, 14), 60)

    exceptions.auto_filter.ref = exceptions.dimensions
    workbook.properties.title = "Bank and Ledger Reconciliation Review"
    workbook.properties.subject = "Conservative local matching; human review pending"
    workbook.properties.creator = "AI Business Ecosystem"

    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            prefix=".bank-ledger-reconcile-",
            suffix=".xlsx",
            dir=str(path.parent),
            delete=False,
        ) as handle:
            temporary = Path(handle.name)
        workbook.save(temporary)
        with zipfile.ZipFile(temporary, "r") as archive:
            if archive.testzip() is not None:
                raise ReconciliationError("Generated XLSX workbook failed integrity verification.")
        try:
            os.link(temporary, path)
        except FileExistsError:
            raise ReconciliationError("Report already exists; choose a new path.") from None
        except OSError:
            raise ReconciliationError("Report could not be committed safely.") from None
    except ReconciliationError:
        raise
    except (OSError, zipfile.BadZipFile):
        raise ReconciliationError("Report could not be written or verified.") from None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bank-ledger-reconcile",
        description="Conservative local bank/ledger reconciliation review.",
    )
    parser.add_argument("--ledger", required=True, type=Path, help="Ledger CSV export.")
    parser.add_argument("--bank", required=True, type=Path, help="Bank CSV export.")
    parser.add_argument("--date-window-days", type=int, default=3)
    parser.add_argument("--amount-tolerance", default="0")
    parser.add_argument("--format", choices=("json", "xlsx"), default="xlsx")
    parser.add_argument("--out", required=True, type=Path, help="New .json or .xlsx report path.")
    return parser


def main(argv: list[str] | None = None) -> int:
    _configure_utf8_stdio()
    args = _parser().parse_args(argv)
    try:
        ledger_file = _safe_input(args.ledger)
        bank_file = _safe_input(args.bank)
        if ledger_file == bank_file:
            raise ReconciliationError("Ledger and bank inputs must be different files.")
        extension = ".xlsx" if args.format == "xlsx" else ".json"
        output = _report_path(args.out, extension)
        if output in {ledger_file, bank_file}:
            raise ReconciliationError("Report output must differ from both input files.")
        report = reconcile(
            ledger_file,
            bank_file,
            date_window_days=args.date_window_days,
            amount_tolerance=args.amount_tolerance,
        )
        if args.format == "xlsx":
            _write_xlsx(output, report)
            result = {
                "status": "created",
                "format": "xlsx",
                "report": str(output),
                "matched_rows": report["metrics"]["matched_rows"],
                "review_candidate_count": report["metrics"]["review_candidate_count"],
                "exception_count": report["metrics"]["exception_count"],
                "human_review": "pending",
            }
            print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        else:
            _write_json(output, report)
            print(json.dumps({
                "status": "created",
                "format": "json",
                "report": str(output),
                "matched_rows": report["metrics"]["matched_rows"],
                "review_candidate_count": report["metrics"]["review_candidate_count"],
                "exception_count": report["metrics"]["exception_count"],
                "human_review": "pending",
            }, ensure_ascii=False, sort_keys=True))
        return 1 if (
            report["metrics"]["review_candidate_count"]
            or report["metrics"]["exception_count"]
            or report["metrics"]["unmatched_ledger_rows"]
            or report["metrics"]["unmatched_bank_rows"]
        ) else 0
    except (ReconciliationError, OSError) as exc:
        print(f"bank-ledger-reconcile: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

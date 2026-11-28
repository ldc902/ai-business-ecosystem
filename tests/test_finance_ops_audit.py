from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest
from openpyxl import load_workbook

from ai_company.finance_ops_audit import (
    FinanceOpsAuditError,
    analyze_invoice_payments,
    main,
)


INVOICE_COLUMNS = [
    "invoice_id", "supplier_id", "invoice_number", "invoice_date",
    "due_date", "amount", "currency",
]
PAYMENT_COLUMNS = [
    "payment_id", "invoice_id", "supplier_id", "payment_date", "amount", "currency",
]


def write_csv(path: Path, columns: list[str], rows: list[list[str]]) -> Path:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(columns)
        writer.writerows(rows)
    return path


def create_pair(
    tmp_path: Path,
    invoice_rows: list[list[str]],
    payment_rows: list[list[str]],
) -> tuple[Path, Path]:
    invoices = write_csv(tmp_path / "invoices.csv", INVOICE_COLUMNS, invoice_rows)
    payments = write_csv(tmp_path / "payments.csv", PAYMENT_COLUMNS, payment_rows)
    return invoices, payments


def test_partial_payment_and_overdue_balance_use_exact_decimal(tmp_path: Path) -> None:
    invoices, payments = create_pair(
        tmp_path,
        [["INV-001", "SUP-01", "A-001", "2026-10-01", "2026-10-10", "100.00", "USD"]],
        [["PAY-001", "INV-001", "SUP-01", "2026-10-12", "60.10", "USD"]],
    )
    report = analyze_invoice_payments(invoices, payments, as_of_date="2026-10-20")
    codes = [item["code"] for item in report["exceptions"]]
    assert codes.count("partial_payment") == 1
    assert codes.count("overdue_balance") == 1
    partial = next(item for item in report["exceptions"] if item["code"] == "partial_payment")
    assert partial["invoice_amount"] == "100.00"
    assert partial["valid_payment_total"] == "60.10"
    assert partial["open_balance"] == "39.90"
    assert report["human_review"]["status"] == "pending"


def test_exact_payment_has_no_exceptions(tmp_path: Path) -> None:
    invoices, payments = create_pair(
        tmp_path,
        [["INV-001", "SUP-01", "A-001", "2026-10-01", "2026-10-30", "100.00", "USD"]],
        [["PAY-001", "INV-001", "SUP-01", "2026-10-12", "100.00", "USD"]],
    )
    report = analyze_invoice_payments(invoices, payments, as_of_date="2026-10-20")
    assert report["exceptions"] == []
    assert report["metrics"]["matched_payment_rows"] == 1
    assert report["metrics"]["exception_count"] == 0


def test_overpayment_is_flagged_without_netting(tmp_path: Path) -> None:
    invoices, payments = create_pair(
        tmp_path,
        [["INV-001", "SUP-01", "A-001", "2026-10-01", "2026-10-30", "100.00", "USD"]],
        [["PAY-001", "INV-001", "SUP-01", "2026-10-12", "120.00", "USD"]],
    )
    report = analyze_invoice_payments(invoices, payments, as_of_date="2026-10-20")
    item = next(item for item in report["exceptions"] if item["code"] == "overpayment")
    assert item["open_balance"] == "-20.00"
    assert item["valid_payment_total"] == "120.00"


def test_unknown_invoice_supplier_and_currency_mismatches_are_excluded(tmp_path: Path) -> None:
    invoices, payments = create_pair(
        tmp_path,
        [["INV-001", "SUP-01", "A-001", "2026-10-01", "2026-10-30", "100.00", "USD"]],
        [
            ["PAY-001", "NOT-THERE", "SUP-01", "2026-10-12", "10.00", "USD"],
            ["PAY-002", "INV-001", "OTHER", "2026-10-12", "20.00", "USD"],
            ["PAY-003", "INV-001", "SUP-01", "2026-10-12", "30.00", "EUR"],
        ],
    )
    report = analyze_invoice_payments(invoices, payments, as_of_date="2026-10-20")
    codes = {item["code"] for item in report["exceptions"]}
    assert {"payment_without_invoice", "supplier_mismatch", "currency_mismatch"} <= codes
    assert report["metrics"]["matched_payment_rows"] == 0
    assert report["metrics"]["excluded_payment_rows"] == 3


def test_duplicate_invoice_id_and_duplicate_business_key_are_flagged(tmp_path: Path) -> None:
    invoices, payments = create_pair(
        tmp_path,
        [
            ["INV-001", "SUP-01", "A-001", "2026-10-01", "2026-10-30", "100.00", "USD"],
            ["INV-001", "SUP-01", "A-002", "2026-10-02", "2026-10-30", "100.00", "USD"],
            ["INV-003", "SUP-02", "DUP-01", "2026-10-02", "2026-10-30", "50.00", "USD"],
            ["INV-004", "SUP-02", "DUP-01", "2026-10-03", "2026-10-30", "50.00", "USD"],
        ],
        [["PAY-001", "INV-001", "SUP-01", "2026-10-12", "100.00", "USD"]],
    )
    report = analyze_invoice_payments(invoices, payments, as_of_date="2026-10-20")
    codes = {item["code"] for item in report["exceptions"]}
    assert "duplicate_invoice_id" in codes
    assert "duplicate_invoice_key" in codes
    assert "ambiguous_invoice_reference" in codes
    assert report["metrics"]["matched_payment_rows"] == 0


def test_duplicate_payment_id_rows_are_excluded_from_matching(tmp_path: Path) -> None:
    invoices, payments = create_pair(
        tmp_path,
        [["INV-001", "SUP-01", "A-001", "2026-10-01", "2026-10-30", "100.00", "USD"]],
        [
            ["PAY-001", "INV-001", "SUP-01", "2026-10-12", "60.00", "USD"],
            ["PAY-001", "INV-001", "SUP-01", "2026-10-13", "60.00", "USD"],
        ],
    )
    report = analyze_invoice_payments(invoices, payments, as_of_date="2026-10-20")
    assert any(item["code"] == "duplicate_payment_id" for item in report["exceptions"])
    assert report["metrics"]["matched_payment_rows"] == 0
    assert report["metrics"]["excluded_payment_rows"] == 2


def test_not_yet_due_unpaid_invoice_is_not_flagged(tmp_path: Path) -> None:
    invoices, payments = create_pair(
        tmp_path,
        [["INV-001", "SUP-01", "A-001", "2026-10-01", "2026-12-30", "100.00", "USD"]],
        [],
    )
    report = analyze_invoice_payments(invoices, payments, as_of_date="2026-10-20")
    assert report["exceptions"] == []


def test_overdue_unpaid_invoice_is_flagged(tmp_path: Path) -> None:
    invoices, payments = create_pair(
        tmp_path,
        [["INV-001", "SUP-01", "A-001", "2026-10-01", "2026-10-10", "100.00", "USD"]],
        [],
    )
    report = analyze_invoice_payments(invoices, payments, as_of_date="2026-10-20")
    item = next(item for item in report["exceptions"] if item["code"] == "overdue_balance")
    assert item["valid_payment_total"] == "0"
    assert item["open_balance"] == "100.00"


def test_identifiers_and_invoice_numbers_are_not_written_to_report(tmp_path: Path) -> None:
    invoices, payments = create_pair(
        tmp_path,
        [["SECRET-INVOICE-ID", "SECRET-SUPPLIER", "SECRET-NUMBER", "2026-10-01", "2026-10-10", "100.00", "USD"]],
        [["SECRET-PAYMENT-ID", "SECRET-INVOICE-ID", "SECRET-SUPPLIER", "2026-10-12", "50.00", "USD"]],
    )
    report = analyze_invoice_payments(invoices, payments, as_of_date="2026-10-20")
    serialized = json.dumps(report)
    for secret in ("SECRET-INVOICE-ID", "SECRET-SUPPLIER", "SECRET-NUMBER", "SECRET-PAYMENT-ID"):
        assert secret not in serialized
    assert report["privacy"]["raw_invoice_ids_in_report"] is False
    assert report["privacy"]["raw_payment_ids_in_report"] is False
    assert report["privacy"]["raw_supplier_ids_in_report"] is False


def test_rejects_unexpected_columns_instead_of_processing_extra_data(tmp_path: Path) -> None:
    invoice = write_csv(
        tmp_path / "invoices.csv",
        INVOICE_COLUMNS + ["supplier_email"],
        [["INV-001", "SUP-01", "A-001", "2026-10-01", "2026-10-10", "100.00", "USD", "a@example.com"]],
    )
    payment = write_csv(
        tmp_path / "payments.csv",
        PAYMENT_COLUMNS,
        [["PAY-001", "INV-001", "SUP-01", "2026-10-12", "100.00", "USD"]],
    )
    with pytest.raises(FinanceOpsAuditError, match="exactly"):
        analyze_invoice_payments(invoice, payment, as_of_date="2026-10-20")


def test_rejects_invalid_amounts_and_dates(tmp_path: Path) -> None:
    invoices, payments = create_pair(
        tmp_path,
        [["INV-001", "SUP-01", "A-001", "2026-10-01", "2026-10-10", "NaN", "USD"]],
        [],
    )
    with pytest.raises(FinanceOpsAuditError, match="positive decimal"):
        analyze_invoice_payments(invoices, payments, as_of_date="2026-10-20")
    invoices, payments = create_pair(
        tmp_path,
        [["INV-001", "SUP-01", "A-001", "2026-10-01", "2026-09-10", "100.00", "USD"]],
        [],
    )
    with pytest.raises(FinanceOpsAuditError, match="before invoice_date"):
        analyze_invoice_payments(invoices, payments, as_of_date="2026-10-20")


def test_requires_an_iso_as_of_date_and_separate_inputs(tmp_path: Path) -> None:
    invoices, payments = create_pair(
        tmp_path,
        [["INV-001", "SUP-01", "A-001", "2026-10-01", "2026-10-30", "100.00", "USD"]],
        [],
    )
    with pytest.raises(FinanceOpsAuditError, match="as_of_date"):
        analyze_invoice_payments(invoices, payments, as_of_date="10/20/2026")
    with pytest.raises(FinanceOpsAuditError, match="different files"):
        analyze_invoice_payments(invoices, invoices, as_of_date="2026-10-20")


def test_cli_writes_report_without_overwriting_inputs_or_existing_report(tmp_path: Path) -> None:
    invoices, payments = create_pair(
        tmp_path,
        [["INV-001", "SUP-01", "A-001", "2026-10-01", "2026-10-30", "100.00", "USD"]],
        [["PAY-001", "INV-001", "SUP-01", "2026-10-12", "100.00", "USD"]],
    )
    output = tmp_path / "report.json"
    result = main([
        "--invoices", str(invoices),
        "--payments", str(payments),
        "--as-of", "2026-10-20",
        "--out", str(output),
    ])
    assert result == 0
    saved = json.loads(output.read_text(encoding="utf-8"))
    assert saved["metrics"]["exception_count"] == 0
    assert invoices.exists() and payments.exists()
    again = main([
        "--invoices", str(invoices),
        "--payments", str(payments),
        "--as-of", "2026-10-20",
        "--out", str(output),
    ])
    assert again == 2
    assert json.loads(output.read_text(encoding="utf-8")) == saved


def test_sample_standalone_module_matches_application_module() -> None:
    root = Path(__file__).resolve().parents[1]
    app = root / "src" / "ai_company" / "finance_ops_audit.py"
    product = root / "products" / "finance-ops-exception-auditor" / "finance_ops_audit.py"
    assert app.read_bytes() == product.read_bytes()


def test_sample_exports_exercise_the_documented_exception_types() -> None:
    root = Path(__file__).resolve().parents[1]
    product = root / "products" / "finance-ops-exception-auditor"
    report = analyze_invoice_payments(
        product / "sample_invoices.csv",
        product / "sample_payments.csv",
        as_of_date="2026-11-28",
    )
    codes = report["metrics"]["exception_counts_by_code"]
    assert codes == {
        "currency_mismatch": 1,
        "duplicate_invoice_key": 1,
        "overdue_balance": 3,
        "overpayment": 1,
        "partial_payment": 1,
        "payment_without_invoice": 1,
        "supplier_mismatch": 1,
    }
    assert report["metrics"]["matched_payment_rows"] == 3
    assert report["metrics"]["excluded_payment_rows"] == 3


def test_cli_creates_client_ready_xlsx_with_three_privacy_minimized_sheets(tmp_path: Path) -> None:
    invoices, payments = create_pair(
        tmp_path,
        [[
            "PRIVATE-INVOICE-ID", "PRIVATE-SUPPLIER-ID", "PRIVATE-INVOICE-NUMBER",
            "2026-10-01", "2026-10-10", "100.00", "USD",
        ]],
        [[
            "PRIVATE-PAYMENT-ID", "PRIVATE-INVOICE-ID", "PRIVATE-SUPPLIER-ID",
            "2026-10-12", "60.10", "USD",
        ]],
    )
    output = tmp_path / "review.xlsx"
    result = main([
        "--invoices", str(invoices),
        "--payments", str(payments),
        "--as-of", "2026-10-20",
        "--format", "xlsx",
        "--out", str(output),
    ])
    assert result == 1
    workbook = load_workbook(output, data_only=False)
    try:
        assert workbook.sheetnames == ["Summary", "Exceptions", "Limitations"]
        summary = {
            row[0].value: row[1].value
            for row in workbook["Summary"].iter_rows(min_row=2, values_only=False)
        }
        assert summary["Human review status"] == "pending"
        assert summary["Automated accounting decision"] == "false"
        assert summary["Invoice rows"] == 1
        assert summary["Payment rows"] == 1
        assert summary["Exception count"] == 2
        assert summary["Raw invoice IDs in report"] == "false"

        exception_values = [
            value
            for row in workbook["Exceptions"].iter_rows(values_only=True)
            for value in row
            if value is not None
        ]
        serialized = json.dumps(exception_values, ensure_ascii=False)
        for private_value in (
            "PRIVATE-INVOICE-ID",
            "PRIVATE-SUPPLIER-ID",
            "PRIVATE-INVOICE-NUMBER",
            "PRIVATE-PAYMENT-ID",
        ):
            assert private_value not in serialized
        assert "partial_payment" in serialized
        assert "overdue_balance" in serialized
        assert "2" in serialized  # source row number, not a raw identifier

        limitation_values = [
            value
            for row in workbook["Limitations"].iter_rows(values_only=True)
            for value in row
            if value is not None
        ]
        assert any("Review all exceptions" in str(value) for value in limitation_values)

        # The report contains no executable spreadsheet formulas.
        for sheet in workbook.worksheets:
            assert all(
                cell.data_type != "f"
                for row in sheet.iter_rows()
                for cell in row
            )
    finally:
        workbook.close()


def test_xlsx_format_requires_an_explicit_new_xlsx_path(tmp_path: Path, capsys) -> None:
    invoices, payments = create_pair(
        tmp_path,
        [["INV-001", "SUP-01", "A-001", "2026-10-01", "2026-10-30", "100.00", "USD"]],
        [],
    )
    no_output = main([
        "--invoices", str(invoices),
        "--payments", str(payments),
        "--as-of", "2026-10-20",
        "--format", "xlsx",
    ])
    assert no_output == 2
    assert "explicit --out path" in capsys.readouterr().err

    wrong_extension = main([
        "--invoices", str(invoices),
        "--payments", str(payments),
        "--as-of", "2026-10-20",
        "--format", "xlsx",
        "--out", str(tmp_path / "report.json"),
    ])
    assert wrong_extension == 2
    assert "must use the .xlsx extension" in capsys.readouterr().err


def test_xlsx_output_never_overwrites_existing_files_or_input_csv(tmp_path: Path, capsys) -> None:
    invoices, payments = create_pair(
        tmp_path,
        [["INV-001", "SUP-01", "A-001", "2026-10-01", "2026-10-30", "100.00", "USD"]],
        [],
    )
    existing = tmp_path / "existing.xlsx"
    existing.write_bytes(b"preserve this file")
    original_invoice = invoices.read_bytes()

    result = main([
        "--invoices", str(invoices),
        "--payments", str(payments),
        "--as-of", "2026-10-20",
        "--format", "xlsx",
        "--out", str(existing),
    ])
    assert result == 2
    assert "already exists" in capsys.readouterr().err
    assert existing.read_bytes() == b"preserve this file"
    assert invoices.read_bytes() == original_invoice

    source_as_output = main([
        "--invoices", str(invoices),
        "--payments", str(payments),
        "--as-of", "2026-10-20",
        "--format", "xlsx",
        "--out", str(invoices),
    ])
    assert source_as_output == 2
    assert invoices.read_bytes() == original_invoice

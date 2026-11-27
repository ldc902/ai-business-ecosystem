from __future__ import annotations

import csv

import pytest
from openpyxl import Workbook

from ai_company.marketplace.tiktok_settlement import (
    SettlementFileError,
    analyze_tiktok_settlement,
)


def make_workbook(path, headers, rows):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Order details"
    sheet.append(headers)
    for row in rows:
        sheet.append(row)
    workbook.save(path)


def test_analyzes_vietnamese_tiktok_settlement_xlsx(tmp_path):
    path = tmp_path / "synthetic_settlement.xlsx"
    make_workbook(
        path,
        ["Order/adjustment ID", "Settlement date", "Settlement amount", "Revenue", "Fees"],
        [
            ["SYNTHETIC-ORDER-001", "2026-10-01", 90000, 100000, 10000],
            ["SYNTHETIC-ORDER-002", "2026-10-02", 45000, 50000, 5000],
        ],
    )

    report = analyze_tiktok_settlement(path, currency_override="VND").to_dict()

    assert report["row_count"] == 2
    assert report["currency"] == "VND"
    assert report["totals"]["actual_settlement_amount"] == "135000"
    assert report["totals"]["reported_revenue"] == "150000"
    assert report["totals"]["reported_fees_signed"] == "15000"
    assert report["totals"]["expected_settlement_under_inferred_formula"] == "135000"
    assert report["totals"]["reconciliation_status"] == "matches_under_inferred_formula"
    assert report["privacy"]["raw_order_ids_in_report"] is False
    assert report["analysis_scope"] == {
        "settlement_summary": "aggregate_export_totals",
        "fee_rate_validation": "not_performed",
        "individual_transaction_fee_recalculation": "not_performed",
        "fee_discount_eligibility_validation": "not_performed",
        "underpayment_determination": "not_performed",
    }
    assert any("does not recalculate individual fee rates" in item for item in report["limitations"])
    assert any("not proof of underpayment" in item for item in report["limitations"])
    assert "SYNTHETIC-ORDER-001" not in str(report)


def test_negative_fee_convention_is_supported(tmp_path):
    path = tmp_path / "negative_fees.xlsx"
    make_workbook(
        path,
        ["Order/adjustment ID", "Settlement amount", "Revenue", "Fees"],
        [["ORDER-1", 90000, 100000, -10000]],
    )

    report = analyze_tiktok_settlement(path).to_dict()
    assert report["totals"]["formula"] == "reported_revenue_plus_nonpositive_reported_fees"
    assert report["totals"]["expected_settlement_under_inferred_formula"] == "90000"
    assert report["totals"]["reconciliation_status"] == "matches_under_inferred_formula"


def test_mixed_fee_signs_do_not_guess_formula(tmp_path):
    path = tmp_path / "mixed.xlsx"
    make_workbook(
        path,
        ["Order/adjustment ID", "Settlement amount", "Revenue", "Fees"],
        [["A", 90, 100, 10], ["B", 110, 100, -10]],
    )

    report = analyze_tiktok_settlement(path).to_dict()
    assert report["totals"]["expected_settlement_under_inferred_formula"] is None
    assert report["totals"]["reconciliation_status"] == "not_calculated"
    assert any("mixed positive and negative" in warning for warning in report["warnings"])


def test_refuses_order_export_with_customer_personal_data(tmp_path):
    path = tmp_path / "order_export.xlsx"
    make_workbook(
        path,
        ["Order ID", "Settlement amount", "Buyer phone", "Shipping address"],
        [["ORDER-1", 100, "0900000000", "Street 1"]],
    )

    with pytest.raises(SettlementFileError, match="buyer contact or delivery"):
        analyze_tiktok_settlement(path)


def test_refuses_generic_customer_address_and_contact_headers(tmp_path):
    path = tmp_path / "pii.csv"
    path.write_text(
        "Order ID,Settlement amount,Customer address,Contact phone\n"
        "ORDER-1,100,Private address,0123456789\n",
        encoding="utf-8",
    )
    with pytest.raises(SettlementFileError, match="buyer contact or delivery"):
        analyze_tiktok_settlement(path)


def test_duplicate_ids_are_flagged_but_not_deduplicated(tmp_path):
    path = tmp_path / "duplicates.xlsx"
    make_workbook(
        path,
        ["Order/adjustment ID", "Settlement amount", "Revenue", "Fees"],
        [["ORDER-1", 90, 100, 10], ["ORDER-1", -5, 0, 5]],
    )

    report = analyze_tiktok_settlement(path).to_dict()
    assert report["row_count"] == 2
    assert report["quality_checks"]["duplicate_order_or_adjustment_ids"] == 1
    assert "duplicate_reference_hashes" not in report["quality_checks"]
    assert report["totals"]["actual_settlement_amount"] == "85"
    assert "ORDER-1" not in str(report)


def test_csv_supports_vietnamese_headers_and_thousands_separators(tmp_path):
    path = tmp_path / "settlement.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Mã đơn hàng/điều chỉnh", "Số tiền quyết toán", "Doanh thu", "Phí"])
        writer.writerow(["DON-1", "1.234.000", "1.300.000", "66.000"])

    report = analyze_tiktok_settlement(path, currency_override="VND").to_dict()
    assert report["totals"]["actual_settlement_amount"] == "1234000"
    assert report["totals"]["expected_settlement_under_inferred_formula"] == "1234000"


def test_unsupported_file_extension_is_rejected(tmp_path):
    path = tmp_path / "settlement.xls"
    path.write_text("not supported", encoding="utf-8")
    with pytest.raises(SettlementFileError, match=r"\.xlsx.*\.csv"):
        analyze_tiktok_settlement(path)


def test_missing_numeric_fee_row_prevents_false_reconciliation_match(tmp_path):
    path = tmp_path / "missing_fee.xlsx"
    make_workbook(
        path,
        ["Order/adjustment ID", "Settlement amount", "Revenue", "Fees"],
        [["A", 90, 100, 10], ["B", 20, 20, None]],
    )
    report = analyze_tiktok_settlement(path).to_dict()
    assert report["totals"]["reconciliation_status"] == "incomplete_data"
    assert report["totals"]["expected_settlement_under_inferred_formula"] is None


def test_unknown_layout_is_rejected_instead_of_guessing(tmp_path):
    path = tmp_path / "unknown.csv"
    path.write_text("amount,total\n10,20\n", encoding="utf-8")
    with pytest.raises(SettlementFileError, match="No supported settlement table"):
        analyze_tiktok_settlement(path)

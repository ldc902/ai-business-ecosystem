from __future__ import annotations

import csv

import pytest
from openpyxl import Workbook

import ai_company.marketplace.tiktok_settlement as settlement
from ai_company.marketplace.cli import main
from ai_company.marketplace.tiktok_settlement import (
    SettlementFileError,
    _decimal_value,
    analyze_tiktok_settlement,
)


def test_mixed_currencies_are_rejected_even_with_override(tmp_path):
    path = tmp_path / "mixed-currencies.csv"
    path.write_text(
        "Order/adjustment ID,Settlement amount,Revenue,Fees,Currency\n"
        "A,90,100,10,USD\n"
        "B,90000,100000,10000,VND\n",
        encoding="utf-8",
    )
    with pytest.raises(SettlementFileError, match="multiple currencies"):
        analyze_tiktok_settlement(path, currency_override="VND")


def test_currency_override_cannot_relabel_source_currency(tmp_path):
    path = tmp_path / "currency-mismatch.csv"
    path.write_text(
        "Order/adjustment ID,Settlement amount,Revenue,Fees,Currency\n"
        "A,90,100,10,USD\n",
        encoding="utf-8",
    )
    with pytest.raises(SettlementFileError, match="does not match"):
        analyze_tiktok_settlement(path, currency_override="VND")


def test_currency_override_requires_three_letter_code(tmp_path):
    path = tmp_path / "currency-override.csv"
    path.write_text(
        "Order/adjustment ID,Settlement amount,Revenue,Fees\nA,90,100,10\n",
        encoding="utf-8",
    )
    with pytest.raises(SettlementFileError, match="three-letter"):
        analyze_tiktok_settlement(path, currency_override="Vietnamese Dong")


def test_rejects_sensitive_columns_in_any_workbook_sheet(tmp_path):
    path = tmp_path / "multi-sheet-sensitive.xlsx"
    workbook = Workbook()
    main_sheet = workbook.active
    main_sheet.title = "Settlement"
    main_sheet.append(["Order/adjustment ID", "Settlement amount", "Revenue", "Fees"])
    main_sheet.append(["A", 90, 100, 10])
    extra = workbook.create_sheet("Other export")
    extra.append(["Order ID", "Bank account number", "Amount"])
    extra.append(["B", "123456789", 100])
    workbook.save(path)

    with pytest.raises(SettlementFileError, match="personal or sensitive account fields"):
        analyze_tiktok_settlement(path)


def test_rejects_ambiguous_duplicate_financial_headers(tmp_path):
    path = tmp_path / "duplicate-headers.csv"
    path.write_text(
        "Order ID,Order/adjustment ID,Settlement amount,Revenue,Fees\n"
        "A,A,90,100,10\n",
        encoding="utf-8",
    )
    with pytest.raises(SettlementFileError, match="multiple columns matching 'order_id'"):
        analyze_tiktok_settlement(path)


def test_non_finite_decimal_values_are_not_accepted():
    assert _decimal_value(float("nan")) is None
    assert _decimal_value(float("inf")) is None


def test_cli_refuses_to_overwrite_its_input_file(tmp_path, monkeypatch, capsys):
    path = tmp_path / "settlement.csv"
    original = "Order/adjustment ID,Settlement amount,Revenue,Fees\nA,90,100,10\n"
    path.write_text(original, encoding="utf-8")
    monkeypatch.setattr(
        "sys.argv",
        ["ai-ecosystem-reconcile", str(path), "--output", str(path), "--force"],
    )

    exit_code = main()
    captured = capsys.readouterr()

    assert exit_code == 2
    assert "must not be the input file" in captured.err
    assert path.read_text(encoding="utf-8") == original


def test_numeric_text_parser_does_not_extract_digits_from_words():
    assert _decimal_value("invoice 123") is None
    assert _decimal_value("12 units") is None
    assert _decimal_value("VND 1.234.000") == 1234000
    assert _decimal_value("₫1,234,000") == 1234000
    assert _decimal_value("(1,234)") == -1234


def test_numeric_text_parser_rejects_embedded_currency_and_invalid_negative():
    assert _decimal_value("1$2") is None
    assert _decimal_value("(-1,234)") is None


def test_csv_has_total_cell_processing_limit(tmp_path, monkeypatch):
    path = tmp_path / "wide.csv"
    path.write_text(
        "Order ID,Settlement amount,Revenue,Fees\n"
        "A,90,100,10\n"
        "B,90,100,10\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(settlement, "MAX_DATA_CELLS", 4)

    with pytest.raises(SettlementFileError, match="cell processing safety limit"):
        analyze_tiktok_settlement(path)

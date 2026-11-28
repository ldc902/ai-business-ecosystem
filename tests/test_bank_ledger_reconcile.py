from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest
from openpyxl import load_workbook

from ai_company.bank_ledger_reconcile import (
    ReconciliationError,
    main,
    reconcile,
)

LEDGER_COLUMNS = [
    "entry_id", "reference", "transaction_date", "amount", "currency", "direction",
]
BANK_COLUMNS = [
    "transaction_id", "reference", "transaction_date", "amount", "currency", "direction",
]


def write_csv(path: Path, columns: list[str], rows: list[list[str]]) -> Path:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(columns)
        writer.writerows(rows)
    return path


def pair(tmp_path: Path, ledger_rows, bank_rows):
    return (
        write_csv(tmp_path / "ledger.csv", LEDGER_COLUMNS, ledger_rows),
        write_csv(tmp_path / "bank.csv", BANK_COLUMNS, bank_rows),
    )


def test_reference_match_accepted_but_amount_date_only_stays_review_candidate(tmp_path: Path):
    ledger, bank = pair(
        tmp_path,
        [
            ["L-001", "REF-001", "2026-11-01", "100.00", "USD", "DEBIT"],
            ["L-002", "REF-002", "2026-11-02", "50.00", "USD", "CREDIT"],
        ],
        [
            ["B-001", "REF-001", "2026-11-02", "100.00", "USD", "DEBIT"],
            ["B-002", "", "2026-11-03", "50.00", "USD", "CREDIT"],
        ],
    )
    report = reconcile(ledger, bank)

    assert report["metrics"]["matched_rows"] == 1
    assert report["metrics"]["review_candidate_count"] == 1
    assert report["matched_pairs"][0]["ledger_row"] == 2
    assert report["matched_pairs"][0]["bank_row"] == 2
    assert report["review_candidates"][0]["ledger_row"] == 3
    assert report["review_candidates"][0]["bank_row"] == 3
    assert report["review_candidates"][0]["candidate_status"] == "unique_review_candidate"
    assert report["human_review"]["status"] == "pending"
    assert report["human_review"]["fallback_matches_auto_accepted"] is False


def test_ambiguous_amount_date_candidates_are_never_auto_matched(tmp_path: Path):
    ledger, bank = pair(
        tmp_path,
        [["L-001", "", "2026-11-01", "100.00", "USD", "DEBIT"]],
        [
            ["B-001", "", "2026-11-02", "100.00", "USD", "DEBIT"],
            ["B-002", "", "2026-11-03", "100.00", "USD", "DEBIT"],
        ],
    )
    report = reconcile(ledger, bank)

    assert report["metrics"]["matched_rows"] == 0
    assert report["metrics"]["review_candidate_count"] == 2
    assert all(
        row["candidate_status"] == "ambiguous_review_candidate"
        for row in report["review_candidates"]
    )
    assert any(
        row["code"] == "ambiguous_amount_date_candidate"
        for row in report["exceptions"]
    )


def test_reference_match_can_use_explicit_amount_rounding_tolerance(tmp_path: Path):
    ledger, bank = pair(
        tmp_path,
        [["L-001", "REF-001", "2026-11-01", "100.00", "USD", "DEBIT"]],
        [["B-001", "REF-001", "2026-11-02", "100.01", "USD", "DEBIT"]],
    )
    report = reconcile(ledger, bank, amount_tolerance="0.01")

    assert report["metrics"]["matched_rows"] == 1
    assert report["matched_pairs"][0]["difference"] == "0.01"
    assert report["matching_policy"]["amount_tolerance"] == "0.01"


def test_same_reference_amount_mismatch_is_flagged_not_matched(tmp_path: Path):
    ledger, bank = pair(
        tmp_path,
        [["L-001", "REF-001", "2026-11-01", "100.00", "USD", "DEBIT"]],
        [["B-001", "REF-001", "2026-11-02", "95.00", "USD", "DEBIT"]],
    )
    report = reconcile(ledger, bank)

    assert report["metrics"]["matched_rows"] == 0
    mismatch = next(x for x in report["exceptions"] if x["code"] == "same_reference_mismatch")
    assert mismatch["reasons"] == ["amount_mismatch"]


def test_currency_and_direction_are_never_netted_or_cross_matched(tmp_path: Path):
    ledger, bank = pair(
        tmp_path,
        [
            ["L-001", "REF-001", "2026-11-01", "100.00", "USD", "DEBIT"],
            ["L-002", "REF-002", "2026-11-01", "100.00", "EUR", "DEBIT"],
        ],
        [
            ["B-001", "REF-001", "2026-11-02", "100.00", "EUR", "DEBIT"],
            ["B-002", "REF-002", "2026-11-02", "100.00", "EUR", "CREDIT"],
        ],
    )
    report = reconcile(ledger, bank)

    assert report["metrics"]["matched_rows"] == 0
    assert {
        reason
        for item in report["exceptions"]
        for reason in item.get("reasons", [])
    } == {"currency_mismatch", "direction_mismatch"}


def test_duplicate_source_ids_are_excluded_and_flagged(tmp_path: Path):
    ledger, bank = pair(
        tmp_path,
        [
            ["L-001", "REF-001", "2026-11-01", "100.00", "USD", "DEBIT"],
            ["L-001", "REF-002", "2026-11-02", "100.00", "USD", "DEBIT"],
        ],
        [
            ["B-001", "REF-001", "2026-11-02", "100.00", "USD", "DEBIT"],
            ["B-001", "REF-002", "2026-11-03", "100.00", "USD", "DEBIT"],
        ],
    )
    report = reconcile(ledger, bank)

    codes = {row["code"] for row in report["exceptions"]}
    assert {"duplicate_ledger_id", "duplicate_bank_transaction_id"} <= codes
    assert report["metrics"]["matched_rows"] == 0


def test_control_totals_are_separated_by_currency_and_direction(tmp_path: Path):
    ledger, bank = pair(
        tmp_path,
        [
            ["L-001", "REF-001", "2026-11-01", "100.00", "USD", "DEBIT"],
            ["L-002", "REF-002", "2026-11-01", "50.00", "EUR", "CREDIT"],
        ],
        [
            ["B-001", "REF-001", "2026-11-02", "100.00", "USD", "DEBIT"],
            ["B-002", "REF-002", "2026-11-02", "40.00", "EUR", "CREDIT"],
        ],
    )
    report = reconcile(ledger, bank)

    totals = {
        (row["currency"], row["direction"]): row
        for row in report["control_totals"]
    }
    assert totals[("USD", "DEBIT")]["difference_bank_minus_ledger"] == "0.00"
    assert totals[("EUR", "CREDIT")]["difference_bank_minus_ledger"] == "-10.00"


def test_invalid_tolerances_and_date_windows_fail_closed(tmp_path: Path):
    ledger, bank = pair(tmp_path, [], [])
    with pytest.raises(ReconciliationError, match="date_window_days"):
        reconcile(ledger, bank, date_window_days=32)
    with pytest.raises(ReconciliationError, match="amount_tolerance"):
        reconcile(ledger, bank, amount_tolerance="NaN")
    with pytest.raises(ReconciliationError, match="between 0 and 1.00"):
        reconcile(ledger, bank, amount_tolerance="1.01")


def test_strict_schema_rejects_extra_descriptions_and_account_details(tmp_path: Path):
    ledger = write_csv(
        tmp_path / "ledger.csv",
        LEDGER_COLUMNS + ["description"],
        [["L-001", "REF-001", "2026-11-01", "100.00", "USD", "DEBIT", "supplier contact"]],
    )
    bank = write_csv(
        tmp_path / "bank.csv",
        BANK_COLUMNS,
        [["B-001", "REF-001", "2026-11-02", "100.00", "USD", "DEBIT"]],
    )
    with pytest.raises(ReconciliationError, match="exactly"):
        reconcile(ledger, bank)


def test_report_omits_raw_ids_references_and_descriptions(tmp_path: Path):
    ledger, bank = pair(
        tmp_path,
        [["PRIVATE-LEDGER-ID", "PRIVATE-REFERENCE", "2026-11-01", "100.00", "USD", "DEBIT"]],
        [["PRIVATE-BANK-ID", "PRIVATE-REFERENCE", "2026-11-02", "100.00", "USD", "DEBIT"]],
    )
    report = reconcile(ledger, bank)
    serialized = json.dumps(report, ensure_ascii=False)

    for private_value in ("PRIVATE-LEDGER-ID", "PRIVATE-BANK-ID", "PRIVATE-REFERENCE"):
        assert private_value not in serialized
    assert report["privacy"]["raw_entry_ids_in_report"] is False
    assert report["privacy"]["raw_transaction_ids_in_report"] is False
    assert report["privacy"]["raw_references_in_report"] is False
    assert report["privacy"]["descriptions_in_report"] is False


def test_cli_creates_xlsx_review_workbook_without_formulas_or_raw_ids(tmp_path: Path):
    ledger, bank = pair(
        tmp_path,
        [["PRIVATE-LEDGER-ID", "PRIVATE-REFERENCE", "2026-11-01", "100.00", "USD", "DEBIT"]],
        [["PRIVATE-BANK-ID", "PRIVATE-REFERENCE", "2026-11-02", "100.00", "USD", "DEBIT"]],
    )
    output = tmp_path / "review.xlsx"
    result = main([
        "--ledger", str(ledger),
        "--bank", str(bank),
        "--format", "xlsx",
        "--out", str(output),
    ])
    assert result == 0

    workbook = load_workbook(output, data_only=False)
    try:
        assert workbook.sheetnames == [
            "Summary", "Control Totals", "Matched", "Review Candidates",
            "Exceptions", "Unmatched Ledger", "Unmatched Bank", "Limitations",
        ]
        all_values = [
            cell.value
            for sheet in workbook.worksheets
            for row in sheet.iter_rows()
            for cell in row
        ]
        serialized = str(all_values)
        assert "PRIVATE-LEDGER-ID" not in serialized
        assert "PRIVATE-BANK-ID" not in serialized
        assert "PRIVATE-REFERENCE" not in serialized
        assert any("PENDING" in str(value) for value in all_values)
        assert all(
            cell.data_type != "f"
            for sheet in workbook.worksheets
            for row in sheet.iter_rows()
            for cell in row
        )
    finally:
        workbook.close()


def test_cli_refuses_existing_report_path(tmp_path: Path):
    ledger, bank = pair(tmp_path, [], [])
    output = tmp_path / "existing.json"
    output.write_text("preserve", encoding="utf-8")
    result = main([
        "--ledger", str(ledger),
        "--bank", str(bank),
        "--format", "json",
        "--out", str(output),
    ])
    assert result == 2
    assert output.read_text(encoding="utf-8") == "preserve"


def test_synthetic_sample_exports_cover_exact_candidate_and_exception_paths():
    root = Path(__file__).resolve().parents[1]
    product = root / "products" / "bank-ledger-reconciliation"
    report = reconcile(
        product / "sample_ledger.csv",
        product / "sample_bank.csv",
    )

    assert report["metrics"]["matched_rows"] == 1
    assert report["metrics"]["review_candidate_count"] == 3
    assert report["metrics"]["unmatched_ledger_rows"] == 3
    assert report["metrics"]["unmatched_bank_rows"] == 4
    assert report["metrics"]["exception_counts_by_code"] == {
        "ambiguous_amount_date_candidate": 1,
        "same_reference_mismatch": 1,
    }


def test_same_reference_outside_date_window_is_flagged_not_matched(tmp_path: Path):
    ledger, bank = pair(
        tmp_path,
        [["L-001", "REF-001", "2026-11-01", "100.00", "USD", "DEBIT"]],
        [["B-001", "REF-001", "2026-11-10", "100.00", "USD", "DEBIT"]],
    )
    report = reconcile(ledger, bank, date_window_days=3)

    assert report["metrics"]["matched_rows"] == 0
    mismatch = next(
        x for x in report["exceptions"]
        if x["code"] == "same_reference_mismatch"
    )
    assert mismatch["reasons"] == ["date_mismatch"]


def test_duplicate_bank_reference_is_not_accepted_when_only_one_row_is_compatible(tmp_path: Path):
    ledger, bank = pair(
        tmp_path,
        [["L-001", "REF-SHARED", "2026-11-01", "100.00", "USD", "DEBIT"]],
        [
            ["B-001", "REF-SHARED", "2026-11-02", "100.00", "USD", "DEBIT"],
            ["B-002", "REF-SHARED", "2026-11-02", "105.00", "USD", "DEBIT"],
        ],
    )

    report = reconcile(ledger, bank)

    assert report["metrics"]["matched_rows"] == 0
    ambiguity = next(
        item for item in report["exceptions"]
        if item["code"] == "ambiguous_reference_match"
    )
    assert ambiguity["ledger_rows"] == [2]
    assert ambiguity["bank_rows"] == [2, 3]


def test_duplicate_ledger_reference_is_not_accepted_even_if_one_row_fits(tmp_path: Path):
    ledger, bank = pair(
        tmp_path,
        [
            ["L-001", "REF-SHARED", "2026-11-01", "100.00", "USD", "DEBIT"],
            ["L-002", "REF-SHARED", "2026-11-01", "200.00", "USD", "DEBIT"],
        ],
        [["B-001", "REF-SHARED", "2026-11-02", "100.00", "USD", "DEBIT"]],
    )

    report = reconcile(ledger, bank)

    assert report["metrics"]["matched_rows"] == 0
    ambiguity = next(
        item for item in report["exceptions"]
        if item["code"] == "ambiguous_reference_match"
    )
    assert ambiguity["ledger_rows"] == [2, 3]
    assert ambiguity["bank_rows"] == [2]

from __future__ import annotations

import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from ai_company.marketplace.settlement_validation import (
    SettlementValidationError,
    build_validation_record,
    load_reference_summary,
)
from ai_company.marketplace.tiktok_settlement import analyze_tiktok_settlement
from ai_company.marketplace.settlement_validation_report import (
    SettlementValidationReportError,
    render_settlement_validation_markdown,
)


def _settlement_csv(path: Path, *, include_revenue: bool = True) -> None:
    headers = ["Order/adjustment ID", "Settlement amount"]
    if include_revenue:
        headers.extend(["Revenue", "Fees"])
    headers.append("Currency")
    rows = [
        ["SYNTHETIC-001", "90000", "100000", "10000", "VND"],
        ["SYNTHETIC-002", "45000", "50000", "5000", "VND"],
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(headers)
        for row in rows:
            writer.writerow(row if include_revenue else [row[0], row[1], row[4]])


def _reference(**overrides):
    value = {
        "schema_version": 1,
        "period_start": "2026-10-01",
        "period_end": "2026-10-31",
        "currency": "VND",
        "reference_method": "spreadsheet_independent_sum",
        "reference_checked_at": "2026-11-28T10:00:00+07:00",
        "reviewer_code": "OPS-01",
        "reference_totals": {
            "actual_settlement_amount": "135000",
            "reported_revenue": "150000",
            "reported_fees_signed": "15000",
        },
    }
    value.update(overrides)
    return value


def test_validation_record_matches_independently_entered_totals_and_is_unsigned(tmp_path):
    source = tmp_path / "synthetic.csv"
    _settlement_csv(source)
    report = analyze_tiktok_settlement(source).to_dict()
    digest = hashlib.sha256(source.read_bytes()).hexdigest()

    record = build_validation_record(report, _reference(), digest)

    assert record["overall_status"] == "match"
    assert all(
        item["status"] == "match"
        for item in record["aggregate_comparisons"].values()
    )
    assert record["source_file_sha256"] == digest
    assert record["human_review"]["report_review_status"] == "pending"
    assert record["human_review"]["human_conclusion"] == "not_recorded"
    assert "SYNTHETIC-001" not in json.dumps(record)
    assert "SYNTHETIC-002" not in json.dumps(record)
    assert "underpayment" in " ".join(record["limitations"]).lower()


def test_mismatch_is_a_review_flag_with_exact_decimal_delta(tmp_path):
    source = tmp_path / "synthetic.csv"
    _settlement_csv(source)
    report = analyze_tiktok_settlement(source).to_dict()
    reference = _reference()
    reference["reference_totals"]["actual_settlement_amount"] = "135001.25"

    record = build_validation_record(
        report,
        reference,
        hashlib.sha256(source.read_bytes()).hexdigest(),
    )

    comparison = record["aggregate_comparisons"]["actual_settlement_amount"]
    assert record["overall_status"] == "mismatch"
    assert comparison == {
        "status": "mismatch",
        "analyzer_value": "135000",
        "reference_value": "135001.25",
        "analyzer_minus_reference": "-1.25",
    }
    assert record["human_review"]["report_review_status"] == "pending"


def test_missing_analyzer_metric_produces_partial_not_false_match(tmp_path):
    source = tmp_path / "settlement_only.csv"
    _settlement_csv(source, include_revenue=False)
    report = analyze_tiktok_settlement(source).to_dict()

    record = build_validation_record(
        report,
        _reference(),
        hashlib.sha256(source.read_bytes()).hexdigest(),
    )

    assert record["overall_status"] == "partial"
    assert record["aggregate_comparisons"]["actual_settlement_amount"]["status"] == "match"
    assert record["aggregate_comparisons"]["reported_revenue"]["status"] == "not_comparable"
    assert record["aggregate_comparisons"]["reported_fees_signed"]["status"] == "not_comparable"


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"currency": "USD"}, "currency does not match"),
        ({"period_start": "2026-11-01", "period_end": "2026-10-01"}, "period_start"),
        ({"reference_checked_at": "2026-11-28T10:00:00"}, "timezone offset"),
        ({"reviewer_code": "operator@example.com"}, "non-identifying"),
        ({"reference_method": "unknown"}, "reference_method"),
        ({"unexpected": "field"}, "schema version 1"),
    ],
)
def test_invalid_reference_metadata_is_rejected(tmp_path, overrides, message):
    source = tmp_path / "synthetic.csv"
    _settlement_csv(source)
    report = analyze_tiktok_settlement(source).to_dict()

    with pytest.raises(SettlementValidationError, match=message):
        build_validation_record(
            report,
            _reference(**overrides),
            hashlib.sha256(source.read_bytes()).hexdigest(),
        )


def test_invalid_scope_privacy_and_digest_are_rejected(tmp_path):
    source = tmp_path / "synthetic.csv"
    _settlement_csv(source)
    report = analyze_tiktok_settlement(source).to_dict()
    digest = hashlib.sha256(source.read_bytes()).hexdigest()

    unsafe_scope = dict(report)
    unsafe_scope["analysis_scope"] = dict(report["analysis_scope"])
    unsafe_scope["analysis_scope"]["fee_rate_validation"] = "performed"
    with pytest.raises(SettlementValidationError, match="aggregate-only scope"):
        build_validation_record(unsafe_scope, _reference(), digest)

    unsafe_privacy = dict(report)
    unsafe_privacy["privacy"] = dict(report["privacy"])
    unsafe_privacy["privacy"]["raw_order_ids_in_report"] = True
    with pytest.raises(SettlementValidationError, match="privacy contract"):
        build_validation_record(unsafe_privacy, _reference(), digest)

    with pytest.raises(SettlementValidationError, match="SHA-256"):
        build_validation_record(report, _reference(), "not-a-digest")


def test_reference_loader_rejects_duplicate_keys_and_non_finite_values(tmp_path):
    duplicate = tmp_path / "duplicate.json"
    duplicate.write_text('{"schema_version":1,"schema_version":1}', encoding="utf-8")
    with pytest.raises(SettlementValidationError, match="duplicate key"):
        load_reference_summary(duplicate)

    non_finite = tmp_path / "non-finite.json"
    non_finite.write_text('{"amount":NaN}', encoding="utf-8")
    with pytest.raises(SettlementValidationError, match="non-finite"):
        load_reference_summary(non_finite)


def test_cli_creates_validation_json_and_protects_reference_file(tmp_path):
    source = tmp_path / "settlement.csv"
    reference_path = tmp_path / "reference.json"
    output = tmp_path / "validation.json"
    _settlement_csv(source)
    reference_path.write_text(
        json.dumps(_reference(), ensure_ascii=False),
        encoding="utf-8",
    )
    command = [
        sys.executable,
        "-m",
        "ai_company.marketplace.cli",
        str(source),
        "--reference-summary",
        str(reference_path),
        "--output",
        str(output),
    ]

    result = subprocess.run(command, check=False, capture_output=True, text=True)

    assert result.returncode == 0, result.stderr
    record = json.loads(output.read_text(encoding="utf-8"))
    assert record["overall_status"] == "match"
    assert record["source_file_sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()
    assert "SYNTHETIC-001" not in output.read_text(encoding="utf-8")

    overwrite_reference = subprocess.run(
        [
            sys.executable,
            "-m",
            "ai_company.marketplace.cli",
            str(source),
            "--reference-summary",
            str(reference_path),
            "--output",
            str(reference_path),
            "--force",
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert overwrite_reference.returncode == 2
    assert json.loads(reference_path.read_text(encoding="utf-8"))["schema_version"] == 1


def test_markdown_validation_report_displays_mismatch_and_pending_human_review(tmp_path):
    source = tmp_path / "synthetic.csv"
    _settlement_csv(source)
    report = analyze_tiktok_settlement(source).to_dict()
    reference = _reference()
    reference["reference_totals"]["actual_settlement_amount"] = "135001.25"
    record = build_validation_record(
        report,
        reference,
        hashlib.sha256(source.read_bytes()).hexdigest(),
    )

    markdown = render_settlement_validation_markdown(record)

    assert "SAI KHÁC — CẦN RÀ SOÁT" in markdown
    assert "135000" in markdown
    assert "135001.25" in markdown
    assert "-1.25" in markdown
    assert "CHỜ NGƯỜI VẬN HÀNH RÀ SOÁT" in markdown
    assert "CHƯA ĐƯỢC GHI NHẬN" in markdown
    assert "không xác định nền tảng trả thiếu tiền" in markdown
    assert "SYNTHETIC-001" not in markdown


def test_markdown_validation_report_escapes_untrusted_limitations(tmp_path):
    source = tmp_path / "synthetic.csv"
    _settlement_csv(source)
    report = analyze_tiktok_settlement(source).to_dict()
    record = build_validation_record(
        report,
        _reference(),
        hashlib.sha256(source.read_bytes()).hexdigest(),
    )
    record["limitations"] = [
        "Untrusted <img src=x onerror=alert(1)>\n## forged heading\n| injected | row |"
    ]

    markdown = render_settlement_validation_markdown(record)

    assert "&lt;img" in markdown
    assert "onerror=alert(1)" in markdown
    assert "\\#\\# forged heading" in markdown
    assert "\\| injected \\| row \\|" in markdown
    assert "\n## forged heading" not in markdown


def test_markdown_validation_report_rejects_tampered_delta_or_approval(tmp_path):
    source = tmp_path / "synthetic.csv"
    _settlement_csv(source)
    report = analyze_tiktok_settlement(source).to_dict()
    record = build_validation_record(
        report,
        _reference(),
        hashlib.sha256(source.read_bytes()).hexdigest(),
    )
    record["aggregate_comparisons"]["actual_settlement_amount"]["analyzer_minus_reference"] = "1"

    with pytest.raises(SettlementValidationReportError, match="delta"):
        render_settlement_validation_markdown(record)

    record = build_validation_record(
        report,
        _reference(),
        hashlib.sha256(source.read_bytes()).hexdigest(),
    )
    record["human_review"]["report_review_status"] = "approved"
    with pytest.raises(SettlementValidationReportError, match="pending"):
        render_settlement_validation_markdown(record)


def test_cli_renders_validation_markdown_to_explicit_output_path(tmp_path):
    source = tmp_path / "settlement.csv"
    reference_path = tmp_path / "reference.json"
    output = tmp_path / "validation-report.md"
    _settlement_csv(source)
    reference_path.write_text(json.dumps(_reference()), encoding="utf-8")

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "ai_company.marketplace.cli",
            str(source),
            "--reference-summary",
            str(reference_path),
            "--format",
            "markdown",
            "--output",
            str(output),
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    markdown = output.read_text(encoding="utf-8")
    assert markdown.startswith("# Biên bản đối chiếu tổng hợp quyết toán")
    assert "Trạng thái đối chiếu:" in markdown
    assert "CHỜ NGƯỜI VẬN HÀNH RÀ SOÁT" in markdown
    assert "CHƯA ĐƯỢC GHI NHẬN" in markdown
    assert "SYNTHETIC-001" not in markdown
    assert "Validation report written" in result.stdout

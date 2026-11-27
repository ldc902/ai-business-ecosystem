from __future__ import annotations

import csv
import json
import subprocess
import sys
from pathlib import Path

import pytest
from openpyxl import Workbook

from ai_company.marketplace.settlement_report import (
    SettlementReportError,
    render_settlement_markdown,
)
from ai_company.marketplace.tiktok_settlement import analyze_tiktok_settlement


def _workbook(path: Path, sheet_title: str = "Finance Details") -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = sheet_title
    sheet.append(["Order/adjustment ID", "Settlement amount", "Revenue", "Fees", "Currency"])
    sheet.append(["SYNTHETIC-001", 90000, 100000, 10000, "VND"])
    sheet.append(["SYNTHETIC-002", 45000, 50000, 5000, "VND"])
    workbook.save(path)


def test_markdown_report_is_operator_review_draft_and_explains_scope(tmp_path):
    source = tmp_path / "synthetic.xlsx"
    _workbook(source)
    report = analyze_tiktok_settlement(source).to_dict()

    markdown = render_settlement_markdown(report)

    assert "CHỜ NGƯỜI VẬN HÀNH RÀ SOÁT" in markdown
    assert "CHƯA ĐƯỢC GHI NHẬN" in markdown
    assert "Tổng tiền quyết toán thực tế trong tệp" in markdown
    assert "135000" in markdown
    assert "150000" in markdown
    assert "15000" in markdown
    assert "Kiểm tra tỷ lệ phí theo từng giao dịch" in markdown
    assert "Tính lại phí cho từng giao dịch" in markdown
    assert "Xác minh điều kiện và mức tiết kiệm phí" in markdown
    assert "Kết luận nền tảng trả thiếu tiền" in markdown
    assert "không phải" in markdown.lower()
    assert "SYNTHETIC-001" not in markdown
    assert "SYNTHETIC-002" not in markdown
    assert "- [ ]" in markdown


def test_markdown_report_escapes_untrusted_sheet_names_and_warning_text(tmp_path):
    source = tmp_path / "untrusted_sheet.xlsx"
    _workbook(source, sheet_title="Finance #1 [draft]")
    report = analyze_tiktok_settlement(source).to_dict()
    report["warnings"] = [
        "Injected HTML <img src=x onerror=alert(1)>\n## fake section\n- fake approval"
    ]

    markdown = render_settlement_markdown(report)

    assert "Finance #1 [draft]" in markdown
    assert "&lt;img" in markdown
    assert "onerror=alert(1)" in markdown
    assert "\n## fake section" not in markdown
    assert "\n- fake approval" not in markdown
    assert "\\# fake section" in markdown


def test_markdown_report_rejects_a_scope_that_claims_unperformed_audit_was_done(tmp_path):
    source = tmp_path / "scope.xlsx"
    _workbook(source)
    report = analyze_tiktok_settlement(source).to_dict()
    report["analysis_scope"]["fee_rate_validation"] = "performed"

    with pytest.raises(SettlementReportError, match="aggregate-only analysis scope"):
        render_settlement_markdown(report)


def test_markdown_report_rejects_privacy_contract_drift(tmp_path):
    source = tmp_path / "privacy.xlsx"
    _workbook(source)
    report = analyze_tiktok_settlement(source).to_dict()
    report["privacy"]["raw_order_ids_in_report"] = True

    with pytest.raises(SettlementReportError, match="local privacy contract"):
        render_settlement_markdown(report)


def test_markdown_report_rejects_non_finite_or_invalid_amounts(tmp_path):
    source = tmp_path / "amount.xlsx"
    _workbook(source)
    report = analyze_tiktok_settlement(source).to_dict()
    report["totals"]["actual_settlement_amount"] = "NaN"

    with pytest.raises(SettlementReportError, match="not finite"):
        render_settlement_markdown(report)


def test_cli_keeps_json_as_default_and_supports_markdown_output(tmp_path):
    source = tmp_path / "settlement.csv"
    with source.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Order/adjustment ID", "Settlement amount", "Revenue", "Fees", "Currency"])
        writer.writerow(["SYNTHETIC-001", "90000", "100000", "10000", "VND"])
        writer.writerow(["SYNTHETIC-002", "45000", "50000", "5000", "VND"])

    script = Path(__file__).resolve().parents[1] / "scripts" / "analyze_tiktok_settlement.py"
    json_result = subprocess.run(
        [sys.executable, str(script), str(source)],
        check=False,
        capture_output=True,
        text=True,
    )
    markdown_result = subprocess.run(
        [sys.executable, str(script), str(source), "--format", "markdown"],
        check=False,
        capture_output=True,
        text=True,
    )

    assert json_result.returncode == 0, json_result.stderr
    assert json.loads(json_result.stdout)["row_count"] == 2
    assert markdown_result.returncode == 0, markdown_result.stderr
    assert markdown_result.stdout.startswith("# Báo cáo kiểm tra tổng hợp quyết toán")
    assert "CHỜ NGƯỜI VẬN HÀNH RÀ SOÁT" in markdown_result.stdout
    assert "SYNTHETIC-001" not in markdown_result.stdout


def test_cli_writes_markdown_to_explicit_output_path(tmp_path):
    source = tmp_path / "settlement.csv"
    source.write_text(
        "Order/adjustment ID,Settlement amount,Revenue,Fees,Currency\n"
        "SYNTHETIC-001,90,100,10,VND\n",
        encoding="utf-8",
    )
    output = tmp_path / "seller-report.md"
    script = Path(__file__).resolve().parents[1] / "scripts" / "analyze_tiktok_settlement.py"

    result = subprocess.run(
        [
            sys.executable,
            str(script),
            str(source),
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
    assert output.is_file()
    assert output.read_text(encoding="utf-8").startswith("# Báo cáo kiểm tra tổng hợp quyết toán")

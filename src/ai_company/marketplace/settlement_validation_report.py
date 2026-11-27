from __future__ import annotations

import html
import re
from collections.abc import Mapping
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any


class SettlementValidationReportError(ValueError):
    """Raised when a validation record is not safe to render."""


_METRIC_LABELS = {
    "actual_settlement_amount": "Tiền quyết toán thực tế",
    "reported_revenue": "Doanh thu báo cáo",
    "reported_fees_signed": "Phí báo cáo (giữ nguyên dấu)",
}
_STATUS_LABELS = {
    "match": "KHỚP",
    "mismatch": "SAI KHÁC — CẦN RÀ SOÁT",
    "partial": "KHỚP MỘT PHẦN",
    "not_comparable": "KHÔNG ĐỦ DỮ LIỆU SO SÁNH",
}
_METHOD_LABELS = {
    "seller_center_displayed_summary": "Tổng số hiển thị trong Seller Center",
    "spreadsheet_independent_sum": "Tự cộng độc lập trong bảng tính",
    "second_operator_independent_sum": "Người vận hành thứ hai kiểm tra độc lập",
}
_REFERENCE_CONTEXT_KEYS = {
    "period_start",
    "period_end",
    "currency",
    "reference_method",
    "reference_checked_at",
    "reviewer_code",
}
_RECORD_KEYS = {
    "schema_version",
    "record_type",
    "source_file_sha256",
    "reference_context",
    "aggregate_comparisons",
    "overall_status",
    "human_review",
    "limitations",
}
_COMPARISON_KEYS = {
    "status",
    "analyzer_value",
    "reference_value",
    "analyzer_minus_reference",
}


def _decimal(value: Any, field: str) -> Decimal:
    if not isinstance(value, str) or not value or len(value) > 80:
        raise SettlementValidationReportError(f"{field} must be a decimal string.")
    try:
        number = Decimal(value)
    except InvalidOperation:
        raise SettlementValidationReportError(f"{field} is not a valid decimal.") from None
    if not number.is_finite() or abs(number) > Decimal("1e30"):
        raise SettlementValidationReportError(f"{field} is outside the supported finite range.")
    return number


def _validate_context(value: Any) -> dict[str, str]:
    if not isinstance(value, Mapping) or set(value) != _REFERENCE_CONTEXT_KEYS:
        raise SettlementValidationReportError("Reference context does not match schema version 1.")
    start = value.get("period_start")
    end = value.get("period_end")
    if not isinstance(start, str) or not isinstance(end, str):
        raise SettlementValidationReportError("Reference period must use ISO dates.")
    try:
        parsed_start = date.fromisoformat(start)
        parsed_end = date.fromisoformat(end)
    except ValueError:
        raise SettlementValidationReportError("Reference period must use ISO dates.") from None
    if parsed_start.isoformat() != start or parsed_end.isoformat() != end or parsed_start > parsed_end:
        raise SettlementValidationReportError("Reference period is invalid or reversed.")

    currency = value.get("currency")
    if not isinstance(currency, str) or not re.fullmatch(r"[A-Z]{3}", currency):
        raise SettlementValidationReportError("Reference currency is invalid.")
    method = value.get("reference_method")
    if not isinstance(method, str) or method not in _METHOD_LABELS:
        raise SettlementValidationReportError("Reference method is invalid.")

    checked_at = value.get("reference_checked_at")
    if not isinstance(checked_at, str) or len(checked_at) > 40:
        raise SettlementValidationReportError("Reference timestamp is invalid.")
    try:
        timestamp = datetime.fromisoformat(checked_at.replace("Z", "+00:00"))
    except ValueError:
        raise SettlementValidationReportError("Reference timestamp is invalid.") from None
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise SettlementValidationReportError("Reference timestamp must include a timezone offset.")

    reviewer = value.get("reviewer_code")
    if not isinstance(reviewer, str) or not re.fullmatch(r"[A-Za-z0-9_-]{2,32}", reviewer):
        raise SettlementValidationReportError("Reviewer code is invalid.")
    return {
        "period_start": start,
        "period_end": end,
        "currency": currency,
        "reference_method": method,
        "reference_checked_at": checked_at,
        "reviewer_code": reviewer,
    }


def _validate_record(record: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(record, Mapping) or set(record) != _RECORD_KEYS:
        raise SettlementValidationReportError("Validation record fields do not match schema version 1.")
    version = record.get("schema_version")
    if isinstance(version, bool) or not isinstance(version, int) or version != 1:
        raise SettlementValidationReportError("Unsupported validation record schema version.")
    if record.get("record_type") != "settlement_aggregate_validation":
        raise SettlementValidationReportError("Unsupported validation record type.")

    digest = record.get("source_file_sha256")
    if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise SettlementValidationReportError("Source file SHA-256 digest is invalid.")
    context = _validate_context(record.get("reference_context"))

    comparisons = record.get("aggregate_comparisons")
    if not isinstance(comparisons, Mapping) or set(comparisons) != set(_METRIC_LABELS):
        raise SettlementValidationReportError("Aggregate comparison fields do not match schema version 1.")

    statuses: list[str] = []
    normalized: dict[str, dict[str, Any]] = {}
    for key in _METRIC_LABELS:
        item = comparisons[key]
        if not isinstance(item, Mapping) or set(item) != _COMPARISON_KEYS:
            raise SettlementValidationReportError(f"Comparison for {key} is malformed.")
        status = item.get("status")
        if not isinstance(status, str) or status not in {"match", "mismatch", "not_comparable"}:
            raise SettlementValidationReportError(f"Comparison status for {key} is invalid.")
        reference_value = _decimal(item.get("reference_value"), f"{key}.reference_value")
        analyzer_raw = item.get("analyzer_value")
        delta_raw = item.get("analyzer_minus_reference")
        if status == "not_comparable":
            if analyzer_raw is not None or delta_raw is not None:
                raise SettlementValidationReportError(
                    f"Non-comparable metric {key} must not contain an analyzer value or delta."
                )
            analyzer_value = None
            delta = None
        else:
            analyzer_value = _decimal(analyzer_raw, f"{key}.analyzer_value")
            delta = _decimal(delta_raw, f"{key}.analyzer_minus_reference")
            expected_delta = analyzer_value - reference_value
            if delta != expected_delta:
                raise SettlementValidationReportError(f"Comparison delta for {key} is inconsistent.")
            expected_status = "match" if expected_delta == 0 else "mismatch"
            if status != expected_status:
                raise SettlementValidationReportError(f"Comparison status for {key} is inconsistent.")
        statuses.append(status)
        normalized[key] = {
            "status": status,
            "analyzer_value": analyzer_value,
            "reference_value": reference_value,
            "analyzer_minus_reference": delta,
        }

    if "mismatch" in statuses:
        expected_overall = "mismatch"
    elif all(status == "match" for status in statuses):
        expected_overall = "match"
    elif "match" in statuses:
        expected_overall = "partial"
    else:
        expected_overall = "not_comparable"
    if record.get("overall_status") != expected_overall:
        raise SettlementValidationReportError("Overall validation status is inconsistent.")

    human = record.get("human_review")
    human_keys = {
        "report_review_status",
        "reference_checked_by_code",
        "reference_checked_at",
        "human_conclusion",
    }
    if (
        not isinstance(human, Mapping)
        or set(human) != human_keys
        or human.get("report_review_status") != "pending"
        or human.get("human_conclusion") != "not_recorded"
        or human.get("reference_checked_by_code") != context["reviewer_code"]
        or human.get("reference_checked_at") != context["reference_checked_at"]
    ):
        raise SettlementValidationReportError("Human-review state must remain unsigned and pending.")

    limitations = record.get("limitations")
    if (
        not isinstance(limitations, list)
        or not limitations
        or len(limitations) > 12
        or any(not isinstance(item, str) or not item.strip() or len(item) > 500 for item in limitations)
    ):
        raise SettlementValidationReportError("Validation limitations are malformed.")
    return {
        "source_file_sha256": digest,
        "reference_context": context,
        "aggregate_comparisons": normalized,
        "overall_status": expected_overall,
        "limitations": limitations,
    }


def _safe_text(value: str) -> str:
    """Keep dynamic metadata in one line and prevent Markdown/HTML injection."""
    normalized = " ".join(value.split())
    escaped = html.escape(normalized, quote=True)
    special = ("\\", chr(96), "*", "_", "{", "}", "[", "]", "|", "#", "!")
    for char in special:
        escaped = escaped.replace(char, f"\\{char}")
    return escaped


def _amount(value: Decimal | None) -> str:
    return "Không có dữ liệu" if value is None else format(value, "f")


def render_settlement_validation_markdown(record: Mapping[str, Any]) -> str:
    """Render a validated, unsigned Vietnamese aggregate-comparison report."""
    data = _validate_record(record)
    context = data["reference_context"]
    overall = data["overall_status"]

    lines = [
        "# Biên bản đối chiếu tổng hợp quyết toán",
        "",
        f"**Trạng thái đối chiếu:** {_STATUS_LABELS[overall]}",
        "",
        "> **CHỜ NGƯỜI VẬN HÀNH RÀ SOÁT.** Biên bản này không phải báo cáo đã phê duyệt.",
        "",
        "## Phạm vi tham chiếu",
        "",
        f"- Kỳ tham chiếu: {_safe_text(context['period_start'])} đến {_safe_text(context['period_end'])}",
        f"- Tiền tệ: {_safe_text(context['currency'])}",
        f"- Nguồn tham chiếu: {_METHOD_LABELS[context['reference_method']]}",
        f"- Thời điểm kiểm tra: {_safe_text(context['reference_checked_at'])}",
        f"- Mã bí danh người kiểm tra: {_safe_text(context['reviewer_code'])}",
        f"- SHA-256 tệp nguồn: {data['source_file_sha256']}",
        "",
        "## Đối chiếu các tổng số",
        "",
        "| Chỉ tiêu | Bộ phân tích | Tham chiếu độc lập | Chênh lệch (phân tích − tham chiếu) | Trạng thái |",
        "|---|---:|---:|---:|---|",
    ]

    for key, label in _METRIC_LABELS.items():
        comparison = data["aggregate_comparisons"][key]
        status_label = _STATUS_LABELS[comparison["status"]]
        lines.append(
            "| "
            + " | ".join(
                (
                    label,
                    _amount(comparison["analyzer_value"]),
                    _amount(comparison["reference_value"]),
                    _amount(comparison["analyzer_minus_reference"]),
                    status_label,
                )
            )
            + " |"
        )

    lines.extend(
        [
            "",
            "## Cách diễn giải",
            "",
            "- KHỚP chỉ xác nhận hai giá trị tổng hợp được nhập bằng nhau theo số thập phân.",
            "- SAI KHÁC là dấu hiệu cần kiểm tra kỳ dữ liệu, tiền tệ, phạm vi tệp, dòng điều chỉnh và cách tính tham chiếu.",
            "- KHÔNG ĐỦ DỮ LIỆU SO SÁNH nghĩa là bộ phân tích không tạo được chỉ tiêu tương ứng.",
            "- Đối chiếu tổng số không chứng minh dữ liệu đầy đủ, không kiểm tra từng giao dịch và không xác định nền tảng trả thiếu tiền.",
            "",
            "## Kiểm tra của con người",
            "",
            "- Trạng thái phê duyệt báo cáo: **CHƯA RÀ SOÁT**",
            "- Kết luận của con người: **CHƯA ĐƯỢC GHI NHẬN**",
            "- Người kiểm tra cần đối chiếu tệp gốc, kỳ quyết toán, các khoản điều chỉnh và tài liệu Fees Explanation trước khi ghi nhận kết luận riêng.",
            "",
            "## Giới hạn",
            "",
        ]
    )
    for limitation in data["limitations"]:
        lines.append(f"- {_safe_text(limitation)}")
    lines.extend(
        [
            "",
            "Không sử dụng biên bản này làm bằng chứng về lỗi nền tảng, khoản tiền có thể thu hồi, hay căn cứ tự động gửi khiếu nại hoặc thực hiện giao dịch tài chính.",
        ]
    )
    return "\n".join(lines) + "\n"

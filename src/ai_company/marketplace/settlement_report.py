from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping, Sequence
from decimal import Decimal, InvalidOperation
from typing import Any


class SettlementReportError(ValueError):
    """Raised when an analyzer result is incomplete or outside the report contract."""


_SCOPE_EXCLUSIONS = (
    ("fee_rate_validation", "Kiểm tra tỷ lệ phí theo từng giao dịch"),
    ("individual_transaction_fee_recalculation", "Tính lại phí cho từng giao dịch"),
    ("fee_discount_eligibility_validation", "Xác minh điều kiện và mức tiết kiệm phí"),
    ("underpayment_determination", "Kết luận nền tảng trả thiếu tiền"),
)

_STATUS_LABELS = {
    "matches_under_inferred_formula": (
        "Tổng số khớp theo công thức suy luận từ dấu phí trong tệp"
    ),
    "variance_detected_under_inferred_formula": (
        "Có chênh lệch theo công thức suy luận; cần người vận hành kiểm tra"
    ),
    "incomplete_data": "Dữ liệu chưa đầy đủ; không tính công thức quyết toán kỳ vọng",
    "not_calculated": "Không tính công thức quyết toán kỳ vọng",
}


def _one_line(value: Any, *, max_length: int = 500) -> str:
    if not isinstance(value, str):
        raise SettlementReportError("A report text field is not a string.")
    normalized = unicodedata.normalize("NFKC", value)
    normalized = " ".join(
        "".join(ch for ch in normalized if ch == "\t" or ord(ch) >= 32).split()
    )
    return normalized[:max_length]


def _escape_markdown(value: Any, *, max_length: int = 500) -> str:
    text = _one_line(value, max_length=max_length)
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|~])", r"\\\1", text)


def _inline_code(value: Any, *, max_length: int = 120) -> str:
    text = _one_line(value, max_length=max_length)
    # A backslash-escaped backtick cannot terminate the inline code span.
    text = text.replace("\\", "\\\\").replace("`", "\\`")
    return f"`{text}`"


def _amount(value: Any, currency: str | None) -> str:
    if value is None:
        return "Chưa có dữ liệu"
    if not isinstance(value, str):
        raise SettlementReportError("A report amount is not a decimal string.")
    try:
        parsed = Decimal(value)
    except InvalidOperation:
        raise SettlementReportError("A report amount is invalid.") from None
    if not parsed.is_finite():
        raise SettlementReportError("A report amount is not finite.")
    code = currency or "Chưa xác định tiền tệ"
    return f"{_inline_code(format(parsed, 'f'), max_length=80)} {code}"


def _count(quality: Mapping[str, Any], key: str) -> int:
    value = quality.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise SettlementReportError(f"Invalid quality-check count: {key}.")
    return value


def render_settlement_markdown(report: Mapping[str, Any]) -> str:
    """Render a seller-facing, aggregate-only Markdown report from analyzer JSON.

    The output makes the absence of human review explicit. It never turns an
    aggregate arithmetic variance into a fee audit or an underpayment conclusion.
    """
    if not isinstance(report, Mapping):
        raise SettlementReportError("report must be a mapping.")

    scope = report.get("analysis_scope")
    required_scope = {key: "not_performed" for key, _label in _SCOPE_EXCLUSIONS}
    if not isinstance(scope, Mapping) or any(
        scope.get(key) != expected for key, expected in required_scope.items()
    ):
        raise SettlementReportError(
            "The report does not satisfy the aggregate-only analysis scope."
        )

    privacy = report.get("privacy")
    if (
        not isinstance(privacy, Mapping)
        or privacy.get("raw_order_ids_in_report") is not False
        or privacy.get("raw_order_ids_persisted_by_analyzer") is not False
        or privacy.get("buyer_contact_or_delivery_columns_allowed") is not False
        or privacy.get("processing_mode") != "local_file_processing_only"
    ):
        raise SettlementReportError("The report does not satisfy the local privacy contract.")

    totals = report.get("totals")
    quality = report.get("quality_checks")
    if not isinstance(totals, Mapping) or not isinstance(quality, Mapping):
        raise SettlementReportError("The report is missing totals or quality checks.")

    row_count = report.get("row_count")
    if isinstance(row_count, bool) or not isinstance(row_count, int) or row_count < 1:
        raise SettlementReportError("The report row_count is invalid.")

    currency = report.get("currency")
    if currency is not None and (
        not isinstance(currency, str) or not re.fullmatch(r"[A-Z]{3}", currency)
    ):
        raise SettlementReportError("The report currency is invalid.")
    currency_source = report.get("currency_source")
    if currency_source not in {"reported_in_file", "provided_by_operator", "not_detected"}:
        raise SettlementReportError("The report currency source is invalid.")

    status = totals.get("reconciliation_status")
    if status not in _STATUS_LABELS:
        raise SettlementReportError("The report reconciliation status is unsupported.")

    source_sheet = _escape_markdown(report.get("source_sheet", "Không xác định"), max_length=120)
    settlement = _amount(totals.get("actual_settlement_amount"), currency)
    revenue = _amount(totals.get("reported_revenue"), currency)
    fees = _amount(totals.get("reported_fees_signed"), currency)
    expected = _amount(totals.get("expected_settlement_under_inferred_formula"), currency)
    variance = _amount(totals.get("actual_minus_expected_variance"), currency)

    if currency is None:
        currency_note = "Chưa xác định; cần xác nhận với người bán trước khi diễn giải số tiền."
    elif currency_source == "provided_by_operator":
        currency_note = "Mã tiền tệ do người vận hành cung cấp; cần đối chiếu với tệp nguồn."
    else:
        currency_note = "Mã tiền tệ được đọc từ tệp nguồn; vẫn cần người vận hành xác nhận."

    formula = totals.get("formula")
    if formula is None:
        formula_label = "Không suy luận công thức."
    elif formula == "reported_revenue_minus_nonnegative_reported_fees":
        formula_label = "Doanh thu báo cáo trừ tổng phí báo cáo không âm."
    elif formula == "reported_revenue_plus_nonpositive_reported_fees":
        formula_label = "Doanh thu báo cáo cộng tổng phí báo cáo không dương."
    else:
        raise SettlementReportError("The report formula is unsupported.")

    warnings = report.get("warnings")
    limitations = report.get("limitations")
    if (
        not isinstance(warnings, Sequence)
        or isinstance(warnings, (str, bytes))
        or not isinstance(limitations, Sequence)
        or isinstance(limitations, (str, bytes))
    ):
        raise SettlementReportError("Report warnings and limitations must be lists.")
    if len(warnings) > 100 or len(limitations) > 100:
        raise SettlementReportError("The report has too many warnings or limitations.")
    safe_warnings = [_escape_markdown(item) for item in warnings]
    safe_limitations = [_escape_markdown(item) for item in limitations]

    date_values = _count(quality, "settlement_date_values_seen")
    missing_amount = _count(quality, "rows_with_missing_amount")
    missing_id = _count(quality, "rows_with_missing_order_id")
    duplicates = _count(quality, "duplicate_order_or_adjustment_ids")

    lines = [
        "# Báo cáo kiểm tra tổng hợp quyết toán",
        "",
        (
            "> **Trạng thái: CHỜ NGƯỜI VẬN HÀNH RÀ SOÁT.** Báo cáo này được tạo tự động "
            "từ tệp do người bán cung cấp; chưa phải kết luận đã được con người xác minh."
        ),
        "",
        "## 1. Phạm vi tệp",
        "",
        f"- Nền tảng: {_escape_markdown(str(report.get('platform', 'TikTok Shop')))}",
        f"- Thị trường: {_escape_markdown(str(report.get('market', 'Vietnam')))}",
        f"- Trang tính được phân tích: {source_sheet}",
        f"- Số dòng dữ liệu được đọc: **{row_count:,}**",
        f"- Số giá trị ngày quyết toán khác nhau: **{date_values:,}**",
        f"- Tiền tệ: **{currency or 'Chưa xác định'}**",
        f"- Nguồn tiền tệ: {_escape_markdown(currency_source)}",
        f"- Ghi chú tiền tệ: {currency_note}",
        "",
        "## 2. Tổng hợp số liệu",
        "",
        "| Chỉ tiêu | Giá trị |",
        "|---|---:|",
        f"| Tổng tiền quyết toán thực tế trong tệp | {settlement} |",
        f"| Tổng doanh thu được báo cáo | {revenue} |",
        f"| Tổng phí được báo cáo (giữ nguyên dấu) | {fees} |",
        f"| Quyết toán kỳ vọng theo công thức suy luận | {expected} |",
        f"| Chênh lệch: thực tế trừ kỳ vọng | {variance} |",
        "",
        f"**Trạng thái đối chiếu số học:** {_escape_markdown(_STATUS_LABELS[status])}.",
        "",
        f"**Quy ước công thức được suy luận:** {_escape_markdown(formula_label)}",
        "",
        (
            "Đối chiếu này chỉ là phép tính tổng hợp dựa trên dấu của cột Fees trong tệp. "
            "Nó không xác minh công thức hoặc mức phí của từng đơn."
        ),
        "",
        "## 3. Kiểm tra chất lượng dữ liệu",
        "",
        "| Kiểm tra | Số lượng |",
        "|---|---:|",
        f"| Dòng thiếu hoặc không đọc được số tiền quyết toán | **{missing_amount:,}** |",
        f"| Dòng thiếu mã đơn/điều chỉnh | **{missing_id:,}** |",
        f"| Mã đơn/điều chỉnh xuất hiện nhiều lần | **{duplicates:,}** |",
        "",
        (
            "Mã trùng không tự động bị loại bỏ; một đơn có thể có nhiều điều chỉnh hợp lệ. "
            "Cần kiểm tra ngữ cảnh trước khi loại trừ dòng."
        ),
        "",
        "## 4. Các nội dung không được thực hiện",
        "",
    ]
    lines.extend(
        f"- **Chưa thực hiện:** {_escape_markdown(label)}."
        for _key, label in _SCOPE_EXCLUSIONS
    )
    lines.extend(
        [
            "",
            (
                "Báo cáo này không phải kiểm toán phí, xác nhận nền tảng trả thiếu tiền, "
                "báo cáo lợi nhuận, dịch vụ kế toán/thuế hoặc tư vấn pháp lý."
            ),
            "",
            "## 5. Cảnh báo từ bộ phân tích",
            "",
        ]
    )
    if safe_warnings:
        lines.extend(f"- {item}" for item in safe_warnings)
    else:
        lines.append(
            "- Không có cảnh báo tự động. Điều này không đồng nghĩa dữ liệu đã được xác minh."
        )
    lines.extend(
        [
            "",
            "## 6. Giới hạn sử dụng",
            "",
        ]
    )
    lines.extend(f"- {item}" for item in safe_limitations)
    lines.extend(
        [
            "",
            "## 7. Danh sách rà soát của người vận hành",
            "",
            "- [ ] Xác nhận đúng kỳ quyết toán, tài khoản người bán và loại tiền tệ với người bán.",
            "- [ ] Đối chiếu tổng tiền với tệp Seller Center gốc.",
            (
                "- [ ] Kiểm tra các khoản điều chỉnh, hoàn tiền, dự trữ và các dòng xuất hiện "
                "nhiều lần."
            ),
            (
                "- [ ] Đối chiếu các thành phần phí với Fees Explanation và chứng từ cấp đơn "
                "nếu người bán cung cấp."
            ),
            "- [ ] Giải thích từng cảnh báo hoặc ghi rõ mục chưa thể kết luận.",
            (
                "- [ ] Xác nhận không còn dữ liệu người mua/khách hàng hoặc thông tin ngân hàng "
                "trong tài liệu bàn giao."
            ),
            (
                "- [ ] Ghi tên/mã người rà soát, ngày rà soát và nội dung đã kiểm tra "
                "trong biên bản riêng."
            ),
            "",
            (
                "> **Kết luận của con người: CHƯA ĐƯỢC GHI NHẬN.** Không gửi báo cáo này "
                "cho người bán như một báo cáo đã rà soát cho tới khi các mục phù hợp được "
                "một người có trách nhiệm kiểm tra và ký xác nhận."
            ),
            "",
            "---",
            (
                "*Xử lý tệp cục bộ. Báo cáo không chứa mã đơn thô và không phải bằng chứng "
                "về sai phạm hoặc khoản tiền có thể thu hồi.*"
            ),
            "",
        ]
    )
    return "\n".join(lines)

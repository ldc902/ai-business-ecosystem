# Stage 04U — Biên bản kiểm chứng tổng hợp độc lập

## Mục tiêu

Stage 04U bổ sung một bước đối chiếu có thể lặp lại giữa ba tổng số mà bộ phân tích đọc từ tệp quyết toán và ba tổng số do người vận hành nhập từ một phép kiểm tra độc lập. Kết quả gắn với đúng tệp nguồn bằng SHA-256 để có thể phát hiện việc vô tình thay tệp sau khi kiểm chứng.

Đây là công cụ kiểm soát chất lượng phép tổng hợp, không phải công cụ kiểm toán phí hay xác định nền tảng còn nợ tiền.

## Quy trình vận hành

1. Chỉ nhận tệp Finance / Settled mà người bán đã đồng ý chia sẻ. Trước khi chạy, người vận hành phải tự kiểm tra các trang tính và cột có thông tin người mua, liên hệ, giao hàng, tài khoản ngân hàng hoặc dữ liệu cá nhân khác. Không đưa dữ liệu đó vào hệ thống.
2. Xác nhận kỳ quyết toán và tiền tệ. Tạo ba số tham chiếu bằng một con đường độc lập: tổng trên giao diện Seller Center, phép SUM/kiểm tra độc lập trong bảng tính, hoặc một người vận hành thứ hai kiểm tra. Không sao chép ba số từ chính kết quả của CLI.
3. Điền mẫu docs/templates/settlement_reference_summary.example.json thành một tệp riêng. Chỉ nhập ba tổng số, mã người rà soát không định danh, phương pháp tham chiếu, kỳ dữ liệu và thời điểm kiểm tra có múi giờ.
4. Chạy bộ phân tích và đối chiếu cục bộ:

   ~~~bash
   ai-ecosystem-reconcile finance-settled.csv \
     --reference-summary seller-center-reference.json \
     --output validation-record.json
   ~~~

   Nếu tệp kết quả đã tồn tại, CLI từ chối ghi đè trừ khi người vận hành chỉ định --force. Không dùng --format markdown cùng --reference-summary: biên bản kiểm chứng được xuất dưới dạng JSON.
5. Lưu biên bản JSON cùng hồ sơ kiểm tra nội bộ. Đối chiếu source_file_sha256 với đúng tệp đã được dùng. Xem mọi trạng thái mismatch, partial hoặc not_comparable là yêu cầu kiểm tra thủ công; không tự sửa dữ liệu, loại dòng, hoàn tiền, gửi khiếu nại hoặc kết luận có sai phạm.
6. Người có trách nhiệm tiếp tục kiểm tra file gốc, phạm vi ngày, các khoản điều chỉnh và tài liệu Fees Explanation. Báo cáo Markdown ở Stage 04T vẫn là bản nháp chưa ký cho tới khi người rà soát ghi nhận kết luận riêng.

## Cấu trúc dữ liệu tham chiếu

Các trường đầu vào được giới hạn chính xác theo schema phiên bản 1. Không thêm tên shop, mã shop, mã đơn hàng, tên người bán, email, số điện thoại, số tài khoản, URL riêng tư hay ghi chú tự do.

| Trường | Yêu cầu |
|---|---|
| schema_version | Số nguyên 1 |
| period_start, period_end | Ngày ISO YYYY-MM-DD, bắt đầu không sau ngày kết thúc |
| currency | Mã ba chữ cái viết hoa, ví dụ VND |
| reference_method | seller_center_displayed_summary, spreadsheet_independent_sum hoặc second_operator_independent_sum |
| reference_checked_at | Thời điểm ISO 8601 bắt buộc có múi giờ |
| reviewer_code | Mã bí danh không tiết lộ danh tính, 2–32 ký tự chữ/số/_/-; không nhập tên, email, số điện thoại, tên tài khoản hoặc mã định danh thật |
| reference_totals | Ba số tiền dạng chuỗi thập phân: quyết toán thực tế, doanh thu báo cáo và phí báo cáo giữ nguyên dấu |

Xem tệp mẫu đi kèm để biết định dạng hoàn chỉnh. Các số liệu trong tệp mẫu chỉ là dữ liệu giả lập.

## Cách đọc biên bản

Với từng chỉ tiêu:

$$
\Delta = \text{tổng do CLI tính} - \text{tổng tham chiếu độc lập}
$$

- match: hai tổng số bằng nhau chính xác theo số thập phân.
- mismatch: hai tổng số khác nhau; cần kiểm tra kỳ dữ liệu, tiền tệ, dòng điều chỉnh, cách chọn cột và phép tính độc lập.
- not_comparable: bộ phân tích không tạo được chỉ tiêu tương ứng.
- Trạng thái tổng thể match chỉ có nghĩa cả ba tổng số đã nhập khớp nhau. partial nghĩa chỉ một phần có thể so sánh. Nếu có bất kỳ sai khác nào, trạng thái chung là mismatch.

Biên bản luôn giữ human_review.report_review_status=pending và human_conclusion=not_recorded. Người nhập số tham chiếu không mặc nhiên là người phê duyệt báo cáo.

## Giới hạn và bảo vệ dữ liệu

- Công cụ không lưu hoặc xuất mã đơn thô. SHA-256 chỉ là dấu vân tay của tệp nguồn; nó không mã hóa tệp và không chứng minh tệp đầy đủ hoặc chính xác.
- Người vận hành phải nhập các số tham chiếu độc lập. Phần mềm không đăng nhập Seller Center và không tự đọc giao diện người bán.
- Đối chiếu tổng số không kiểm tra từng dòng, không chứng minh mọi giao dịch đã được đưa vào tệp, không xác thực tỷ lệ phí, không tính lại phí từng đơn, không kiểm tra điều kiện chiết khấu và không xác định trả thiếu tiền.
- Sai khác tổng số không phải bằng chứng về lỗi nền tảng, khoản tiền có thể thu hồi hoặc hành vi sai phạm.
- Không có tệp người bán thật nào được xác thực bởi việc thêm công cụ này. Chỉ khi người vận hành hoàn tất kiểm thử với tệp thực đã được làm sạch, có sự đồng ý, và so sánh với nguồn tham chiếu độc lập mới được ghi nhận là một lần xác thực thực tế.
- Xử lý vẫn diễn ra cục bộ; Stage 04U không thêm API tải tệp, gửi email, đăng bài, thanh toán, tài khoản bên ngoài, lời gọi AI, lịch chạy hay hành động tài chính.

## Kiểm thử

tests/test_settlement_validation.py kiểm tra trường hợp khớp, sai khác Decimal, chỉ so sánh được một phần, sai tiền tệ/kỳ/thời điểm/mã rà soát, thay đổi hợp đồng phạm vi và quyền riêng tư, khóa JSON trùng, giá trị không hữu hạn, dấu vân tay tệp, và luồng CLI không ghi đè tệp tham chiếu.

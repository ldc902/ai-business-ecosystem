# Stage 04V — Báo cáo Markdown cho biên bản đối chiếu

## Mục tiêu

Stage 04V tạo bản Markdown tiếng Việt từ biên bản kiểm chứng tổng hợp của Stage 04U. Mục tiêu là giúp người vận hành đọc được ba phép đối chiếu, chênh lệch chính xác và các bước kiểm tra tiếp theo mà không phải tự diễn giải JSON.

Bản Markdown này là tài liệu nội bộ chưa phê duyệt. Nó không thay thế báo cáo tổng hợp Stage 04T, kiểm toán kế toán, kiểm tra phí từng giao dịch hay kết luận về khoản tiền nền tảng phải trả.

## Cách chạy

Tạo biên bản JSON hoặc Markdown trực tiếp từ tệp quyết toán và số tham chiếu đã được kiểm tra độc lập:

~~~bash
ai-ecosystem-reconcile finance-settled.csv \
  --reference-summary seller-center-reference.json \
  --format markdown \
  --output validation-report.md
~~~

Bỏ --format markdown để giữ đầu ra JSON mặc định:

~~~bash
ai-ecosystem-reconcile finance-settled.csv \
  --reference-summary seller-center-reference.json \
  --output validation-record.json
~~~

Nếu tệp đích đã tồn tại, lệnh từ chối ghi đè trừ khi có --force. Tệp nguồn và tệp tham chiếu luôn bị cấm dùng làm đường dẫn đầu ra, kể cả khi có --force.

## Nội dung báo cáo

Báo cáo hiển thị:

- Kỳ tham chiếu, tiền tệ, phương pháp đối chiếu, thời điểm kiểm tra và mã bí danh của người kiểm tra.
- SHA-256 của tệp quyết toán đã được phân tích.
- Ba tổng số: tiền quyết toán thực tế, doanh thu báo cáo và phí báo cáo giữ nguyên dấu.
- Giá trị của bộ phân tích, giá trị tham chiếu, chênh lệch chính xác và trạng thái từng chỉ tiêu.
- Trạng thái tổng thể, giới hạn phân tích và các bước người vận hành cần kiểm tra.

Các trạng thái được giải thích riêng biệt:

| Trạng thái | Ý nghĩa |
|---|---|
| KHỚP | Hai giá trị tổng hợp được nhập bằng nhau theo số thập phân |
| SAI KHÁC — CẦN RÀ SOÁT | Có chênh lệch; cần kiểm tra tệp, kỳ, tiền tệ, dòng điều chỉnh và phép tính tham chiếu |
| KHỚP MỘT PHẦN | Có chỉ tiêu khớp nhưng một hoặc nhiều chỉ tiêu không thể so sánh |
| KHÔNG ĐỦ DỮ LIỆU SO SÁNH | Không có chỉ tiêu nào đủ dữ liệu để đối chiếu |

## Kiểm tra an toàn trước khi render

Renderer không tin cậy nội dung JSON chỉ vì nó có đúng tên trường. Nó kiểm tra lại:

- Schema phiên bản 1, loại bản ghi và đúng tập trường.
- SHA-256 dạng hex 64 ký tự.
- Kỳ ISO, tiền tệ, phương pháp tham chiếu, thời điểm có múi giờ và mã bí danh.
- Ba so sánh, số thập phân hữu hạn, trạng thái và phép tính chênh lệch.
- Trạng thái tổng thể phải khớp với ba trạng thái thành phần.
- Trạng thái rà soát của con người bắt buộc là pending và kết luận bắt buộc là not_recorded.
- Nội dung giới hạn được chuẩn hóa một dòng và escape trước khi đưa vào Markdown.

Nếu delta, status hoặc trạng thái rà soát bị sửa thủ công, renderer từ chối tạo báo cáo.

## Giới hạn

- Giá trị tham chiếu do người vận hành nhập và không được phần mềm xác minh trực tiếp với Seller Center.
- SHA-256 nhận diện chính xác tệp đầu vào nhưng không chứng minh nội dung tệp đầy đủ hoặc đúng.
- KHỚP không xác thực từng dòng, mapping cột, chính sách phí, quyền lợi người bán hoặc tính đúng đắn của nền tảng.
- SAI KHÁC không phải bằng chứng trả thiếu, overcharge, lỗi nền tảng hay khoản tiền thu hồi được.
- Báo cáo luôn chờ con người rà soát. Người nhập số tham chiếu không mặc nhiên là người phê duyệt báo cáo.
- Stage 04V không gửi báo cáo, tải tệp lên, gọi AI, liên hệ người bán, nhận thanh toán, đăng nội dung hoặc thực hiện hành động tài chính.
- Việc thêm renderer không xác thực tệp Seller Center thật và không ghi nhận phỏng vấn, khách hàng, đơn hàng hay doanh thu.

## Kiểm thử

tests/test_settlement_validation.py bao gồm kết quả khớp và sai khác, kiểm tra delta chính xác, escape HTML/Markdown độc hại, từ chối delta bị sửa, từ chối trạng thái phê duyệt giả, và kiểm thử CLI ghi Markdown ra tệp.

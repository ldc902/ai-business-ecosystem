# Stage 04W — Quy trình vận hành pilot seller có kiểm soát

## Mục tiêu và trạng thái

Stage 04W chuẩn hóa cách tiếp nhận, kiểm tra, đối chiếu, bàn giao và đánh giá một pilot ngoại tuyến với nhà bán TikTok Shop. Stage này chỉ bổ sung tài liệu vận hành và một CSV trống; không thêm upload service, backend, AI call, worker, scheduler, payment gateway hoặc hành động liên hệ tự động.

**Trạng thái tại thời điểm tạo tài liệu:** chưa có seller nào được mời hoặc đồng ý pilot; chưa nhận file thật; chưa hoàn thành phỏng vấn; chưa có cam kết trả phí hay doanh thu. Biểu mẫu không phải bằng chứng rằng hoạt động đã diễn ra.

## 1. Phạm vi không được mở rộng

Một pilot thử nghiệm chỉ bao gồm:
- Một seller tự nguyện, một file Finance / Settled CSV hoặc XLSX, một kỳ và một loại tiền tệ.
- Tối đa 20.000 transaction rows và 25 MB theo brief pilot hiện tại.
- Tổng hợp actual settlement, reported revenue và reported fees nếu file có các trường hỗ trợ; rà soát chất lượng dữ liệu và giải thích bằng người thật.
- Đối chiếu ba tổng số với giá trị tham chiếu được tạo độc lập từ Seller Center / Fees Explanation hoặc hồ sơ settlement riêng của seller.
- Xử lý cục bộ trên máy do operator kiểm soát. Không chuyển file, JSON tham chiếu, report chứa số liệu, hay dữ liệu seller sang LLM, API provider, cloud storage, GitHub hoặc dịch vụ upload.

Đây **không** phải kiểm toán phí từng đơn, phép tính lại commission theo từng giao dịch, kiểm tra eligibility/discount, xác định platform trả thiếu tiền, tư vấn thuế/kế toán, đối soát ngân hàng, hay dịch vụ thu hồi tiền. Trạng thái **match** chỉ có nghĩa là các tổng số đã nhập bằng nhau theo Decimal; **mismatch** chỉ là cờ cần rà soát. Không trạng thái nào chứng minh TikTok Shop sai hoặc seller có khoản tiền được thu hồi.

## 2. Trước khi nhận file

1. Thực hiện discovery trước; xác nhận seller thực sự tự kiểm tra Finance / Settled và có vấn đề cụ thể. Không giới thiệu sản phẩm để dẫn dắt câu trả lời.
2. Ghi nhận đồng ý rõ ràng cho đúng mục đích, file, kỳ, loại tiền, thao tác cục bộ, người xử lý, người nhận kết quả và điều khoản lưu/xóa. Không nhận file nếu phạm vi hoặc retention chưa được thống nhất.
3. Seller tự tải file và tự loại bỏ tên, số điện thoại, email, địa chỉ, dữ liệu người mua, tài khoản/ngân hàng, mã số thuế/định danh và các cột không cần thiết trước khi bàn giao.
4. Nhắc lại: tuyệt đối không gửi mật khẩu Seller Center, OTP, cookie/session, quyền truy cập tài khoản, thông tin ngân hàng hoặc dữ liệu buyer.
5. Gán mã pilot giả danh như **P01**. Thông tin liên hệ, bản đồng ý có chữ ký, nội dung trao đổi và chứng từ thanh toán (nếu có) được giữ riêng trong hồ sơ cục bộ có kiểm soát truy cập; không ghi vào CSV, GitHub issue/PR, log hoặc ngữ cảnh AI.

Không xem một biểu mẫu sàng lọc đã điền là một cuộc phỏng vấn, và không xem phản hồi quan tâm là đồng ý pilot.

## 3. Preflight — chấp nhận hoặc từ chối

Trước khi chạy CLI:
- Kiểm tra file có đúng một kỳ, một loại tiền tệ, đúng định dạng và nằm trong giới hạn 20.000 dòng / 25 MB đã thống nhất.
- Kiểm tra tất cả sheet, kể cả sheet ẩn nếu có thể truy cập; xem tiêu đề, cột và vùng dữ liệu để xác nhận không còn dữ liệu cá nhân, ngân hàng, định danh hoặc cột không cần thiết.
- Xác nhận người gửi có quyền cung cấp file và đã đồng ý rõ ràng.
- Xác nhận máy làm việc không tự đồng bộ thư mục nguồn lên cloud; giới hạn người có thể truy cập file. Không đặt file trong repository hoặc thư mục dùng chung.
- Ghi kết quả preflight bằng mã lỗi tổng quát trong CSV. Không chép tiêu đề nhạy cảm, dòng dữ liệu, tên file hoặc ảnh chụp màn hình vào tracker.

**Từ chối và dừng trước khi phân tích** nếu còn PII/credential/bank data; consent không rõ; file sai phạm vi; nhiều tiền tệ; sheet không thể kiểm tra; file vượt giới hạn; hoặc cấu trúc/fee sign convention không thể diễn giải an toàn. Yêu cầu seller tự làm sạch và gửi lại chỉ khi seller chủ động đồng ý. Không cố “lọc nhanh” hoặc chuyển dữ liệu sang AI để làm sạch.

## 4. Xử lý và đối chiếu cục bộ

1. Giữ bản nguồn và mọi artifact phát sinh trên máy cục bộ được kiểm soát; không commit vào Git. Không gửi tệp tới Cloudflare Pages, Railway, email automation hoặc provider API.
2. Chạy analyzer theo hướng dẫn hiện có. Nếu file không được nhận dạng hoặc có cảnh báo không giải thích được, dừng và ghi mã lỗi; không tự sửa số liệu nguồn.
3. Tạo giá trị tham chiếu độc lập. Ghi phương pháp lấy tham chiếu và người kiểm tra; không chỉ sao chép kết quả của analyzer sang reference summary.
4. Dùng Stage 04U/04V để so sánh ba tổng số được hỗ trợ: actual settlement, reported revenue và signed reported fees. Giữ JSON reference, validation record, Markdown report và SHA-256 bên ngoài GitHub; chúng chứa aggregate values hoặc dấu vết liên kết tới file.
5. Đối chiếu kỳ, tiền tệ, mapping cột, fee sign convention, các khoản adjustment/refund và cách seller tạo reference. Ghi riêng metric nào có trạng thái **match**, **mismatch**, **partial**, **not_comparable** hoặc **not_run**; không suy diễn khi thiếu reference.
6. Báo cáo CLI vẫn là bản nháp unsigned và hiển thị human review pending. Operator có thể ghi nhận việc rà soát thủ công trong hồ sơ pilot và giải thích trực tiếp, nhưng không được sửa report để giả thành chữ ký/phê duyệt, hoặc nói phần mềm đã xác minh platform.

Không copy exact aggregate totals, Decimal deltas, JSON validation record, SHA-256 thật, filename hay raw exception text vào CSV hoặc GitHub. Chúng chỉ ở hồ sơ cục bộ cần thiết để thực hiện và tái kiểm tra pilot.

## 5. Human review và bàn giao

Trước khi bàn giao:
- Một operator rà soát file nguồn, kỳ, tiền tệ, mapping, ba phép tổng hợp, reference method, các warning và giới hạn.
- Nếu có thể, một người thứ hai kiểm tra độc lập phép tính tham chiếu hoặc các ngoại lệ trọng yếu.
- Nếu còn mismatch/partial/not-comparable không giải thích được, nói rõ điều chưa kết luận; không gắn nhãn lỗi nền tảng.
- Chỉ bàn giao qua kênh riêng đã thống nhất với seller. Không đăng report công khai hoặc gửi qua nhóm cộng đồng.
- Giải thích bằng ngôn ngữ trung lập. Báo cáo là tổng hợp hỗ trợ rà soát, không phải kết luận kiểm toán hay xác nhận khoản tiền seller được nhận.

CSV chỉ lưu trạng thái công việc, các band thời gian/khối lượng và mã issue; không lưu nội dung trao đổi có thể nhận diện seller.

## 6. Thử nghiệm thương mại — ghi nhận đúng tín hiệu

- Chỉ báo giá sau khi hiểu quy trình, nỗi đau và người có quyền quyết định. VND 99.000 hiện là giả thuyết thử nghiệm, không phải bảng giá công khai hoặc mức sẵn sàng chi trả đã được xác thực.
- Ghi riêng **price_quoted_vnd**, **written_paid_commitment** và **payment_status**. Không suy từ “nghe hay”, lời khen, đăng ký screening hoặc lời hứa chung chung thành cam kết trả phí.
- Chỉ đánh dấu cam kết trả phí khi người có quyền quyết định đã chấp thuận bằng văn bản phạm vi, mức giá và bước/thời điểm tiếp theo cụ thể; lưu bằng chứng ở hồ sơ cục bộ, không đính kèm vào GitHub.
- Payment received là trạng thái riêng; không tuyên bố đã thu tiền chỉ vì có cam kết. Hệ thống hiện không xử lý thanh toán.
- Ghi tổng phút xử lý, rà soát và hỗ trợ. So sánh công sức thực tế với mức giá đã báo; ghi nhận khi seller từ chối hoặc công cụ hiện có đã đủ.

## 7. Đóng pilot và xử lý dữ liệu

Thực hiện đúng retention đã thỏa thuận. Xóa bản nguồn và working copies khi hết mục đích/đến hạn; xác minh trạng thái xóa theo khả năng thực tế của thiết bị, không tuyên bố secure-erasure nếu chưa xác minh. Nếu cần giữ một artifact cho hỗ trợ, phải có thỏa thuận rõ ràng, thời hạn và quyền truy cập giới hạn. Giữ riêng tài liệu consent/chứng từ thương mại theo điều khoản đã thống nhất.

Chỉ ghi **source_file_disposition** / **working_copy_disposition** sau khi đã thực hiện và kiểm tra; không đánh dấu **deleted** theo kế hoạch dự kiến.

## 8. Quy ước ghi CSV

Dùng một dòng cho mỗi pilot code. Không điền tên shop, tên người, username, số điện thoại, email, địa chỉ, mã đơn, tài khoản, filename, path, SHA-256 thực, exact settlement/revenue/fee totals, exact deltas, nội dung file hay trích dẫn có thể nhận diện.

Các giá trị trạng thái khuyến nghị:
- **yes/no/unknown/not_applicable** cho xác nhận và consent.
- **preflight_status**: **accepted/rejected/not_run**.
- **parser_status**: **success/partial/failed/not_run**.
- Mỗi metric và **overall_comparison_status**: **match/mismatch/partial/not_comparable/not_run**.
- **manual_review_status**: **pending/completed/blocked/not_started**.
- **report_delivery_status**: **not_started/held/delivered/withdrawn**.
- **payment_status**: **not_quoted/not_requested/requested/received/refunded/not_applicable**.
- **source_file_disposition** và **working_copy_disposition**: **not_received/retained_per_agreement/deleted/unknown/not_applicable**.

Band thời gian/khối lượng phải được dùng nhất quán. Quy ước gợi ý để các dòng so sánh được:
- **file_format**: **csv/xlsx/other**; chỉ nhận CSV/XLSX trong phạm vi pilot.
- **file_size_band**: **under_1mb/1_to_10mb/10_to_25mb/over_25mb**; **over_25mb** là từ chối.
- **row_count_band**: **under_1k/1k_to_5k/5k_to_20k/over_20k**; **over_20k** là từ chối.
- **monthly_order_band**: **0_99/100_499/500_plus/unknown**; không ghi số đơn chính xác.
- **operator_preflight_check**: **passed/failed/incomplete**.
- **reference_basis**: **seller_center_fees_explanation/seller_internal_settlement/independent_recalculation/second_operator/not_available**.
- **explanation_call_status**: **not_scheduled/scheduled/completed/declined/not_applicable**.
- **confirmed_exception_count_band**: **0/1_to_5/6_to_20/over_20/unknown**.
- **stop_reason_code** chỉ dùng mã chung như **consent_missing/pii_present/scope_outside_bounds/unsupported_format/multi_currency/unclear_fee_sign/reference_missing/parser_failed/unresolved_variance/seller_declined/other**.

**non_identifying_notes** chỉ ghi mã phân loại chung như **column_mapping_unclear**; không ghi câu chuyện, tên, sự kiện đặc thù hoặc dữ liệu gốc. CSV mẫu trong repository chỉ là header trống. Mỗi bản sao đã điền phải ở local, không commit hoặc upload vào GitHub.

## 9. Cổng quyết định vẫn giữ nguyên

Stage 04W không thay thế điều kiện trong GitHub Issue #2:
- 10 structured seller interviews;
- 3 file thật đã được consent, làm sạch và kiểm chứng cục bộ theo ba aggregate references được hỗ trợ;
- ít nhất 3/10 seller độc lập mô tả cùng một nỗi đau lặp lại có hậu quả đo được;
- ít nhất 2 qualified prospects có cam kết paid pilot cụ thể;
- đánh giá chi phí hỗ trợ, acquisition, willingness-to-pay và contribution margin.

Dừng/pivot nếu dữ liệu không thể làm sạch an toàn, Seller Center/spreadsheet/kế toán/đối thủ đã giải quyết đủ tốt, sai khác không thể giải thích, hoặc support burden vượt giá trị khách hàng. Không phát triển hosted SaaS, mua quảng cáo, kích hoạt provider trả phí, triển khai worker hoặc tăng ngân sách chỉ vì template đã hoàn tất.

## 10. Kiểm tra nghiệm thu Stage 04W

- Tài liệu quy định consent, preflight, local-only processing, aggregate-only boundaries, human review, delivery, retention, commercial evidence và stop conditions.
- CSV chỉ có header, không có dữ liệu giả hoặc dữ liệu seller.
- CSV không có cột chứa tên/contact, file path/name, exact financial totals/deltas, raw IDs hoặc actual digest.
- Roadmap và ADR ghi rõ đây chỉ là tài liệu vận hành; không đổi trạng thái market-validation gate.

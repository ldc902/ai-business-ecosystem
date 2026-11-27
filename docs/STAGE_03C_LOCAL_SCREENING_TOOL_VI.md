# Stage 03C — Biểu mẫu sàng lọc ngoại tuyến

**Trạng thái:** công cụ một-tệp đã tạo và kiểm tra tự động; chưa xuất bản lên web và chưa nhận câu trả lời nào.

## File và cách mở

Mở tệp `tools/seller_screening_form_vi.html` bằng trình duyệt hiện đại. Không cần Python, cài đặt, máy chủ, API key hoặc kết nối AI. Tệp HTML có thể chạy cục bộ bằng cách tải xuống và mở trực tiếp.

## Quy trình sử dụng

1. Người nghiên cứu tải tệp HTML và kiểm tra trước phần nội dung mời tham gia trong tài liệu Stage 03B.
2. Gửi tệp trực tiếp cho người tự nguyện quan tâm hoặc đính kèm trên kênh mà admin cho phép. Một số nền tảng có thể chặn tệp HTML; khi đó không tìm cách lách bộ lọc, mà dùng bản câu hỏi văn bản trong tài liệu Stage 03B hoặc một trang tĩnh do chủ tài khoản tự xuất bản sau khi được cho phép.
3. Seller mở tệp trong trình duyệt và tự trả lời 7 câu hỏi. Không cần đăng nhập và không cần cung cấp danh tính.
4. Nếu phù hợp sơ bộ, biểu mẫu hiển thị mã gồm các câu trả lời dạng nhóm. Seller tự quyết định có sao chép và gửi mã qua chính tài khoản đã chia sẻ tệp hay không.
5. Người nghiên cứu chỉ tính người đủ chuẩn sau khi trao đổi trực tiếp và xác minh trải nghiệm. Mã do seller tự khai, không phải danh tính hoặc bằng chứng độc lập.
6. Ghi số lượng tổng hợp hoặc gán mã S01–S10 trong tracker riêng. Không đưa mã sàng lọc, tin nhắn, contact hay ghi chú định danh lên GitHub.

## Dữ liệu và giới hạn

- Không có tên, tên shop, Shop Code, email, số điện thoại, URL hồ sơ, upload hoặc câu trả lời dạng tự do.
- Không có form submission endpoint. Content Security Policy chặn kết nối mạng và form action.
- Không dùng analytics, cookie, localStorage hoặc sessionStorage. Câu trả lời chỉ tồn tại trong tab đang mở; refresh/đóng trang xóa câu trả lời.
- Chỉ tạo mã khi seller đủ điều kiện sơ bộ và chủ động nhấn Submit. Nút Copy chỉ sao chép khi seller nhấn.
- Mã bao gồm tình trạng shop, hoạt động gần đây, vai trò, việc xem Finance/Settled, khoảng đơn hàng, ngành hàng và ý định tham gia. Đây là thông tin phân khúc không định danh trực tiếp, nhưng vẫn có thể là thông tin kinh doanh; không công khai mã hoặc gắn mã với danh tính.
- Nếu được host trên một dịch vụ công khai, dịch vụ host vẫn có thể ghi nhật ký truy cập như IP/thời gian. Nội dung form không gửi câu trả lời cho host, nhưng không thể bảo đảm host không có access logs.
- Công cụ không thay thế chính sách privacy/legal, không xác minh danh tính/độ chính xác của câu trả lời và không phải công cụ tuyển đại diện thống kê.

## Kiểm thử

`tests/test_screening_form_privacy.py` kiểm tra:
- chính sách không kết nối mạng và không gửi form;
- không có analytics/storage/upload hoặc tham chiếu tài nguyên HTTP;
- có đủ bảy câu hỏi và điều kiện đủ chuẩn đã định.

Đã chạy hai test riêng cho file này và kiểm tra cú pháp JavaScript bằng Node.js. CI repository sẽ chạy bộ test trên Python 3.11 và 3.12.

## Nếu cần link công khai

Không tự bật GitHub Pages, mở repository thành public, tạo dịch vụ hosting hoặc publish nội dung trong stage này. Khi cần link công khai, chủ tài khoản phải chọn/ủy quyền host và xem xét access logs, privacy notice, moderation và nơi nhận mã trước khi xuất bản. Không thêm analytics hoặc bất kỳ cơ chế thu thập tự động nào.

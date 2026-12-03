# Stage 03D — Static screening site deployment (Vietnamese)

**Trạng thái: đã triển khai và xác minh production ngày 27–28/11/2026.**

## 1. Thông tin production đã xác nhận

- URL: https://seller-screening-research.pages.dev
- Cloudflare Pages project: seller-screening-research
- Gói: Free
- Git repository: ldc902/ai-business-ecosystem (private)
- Production branch: main
- Root directory: /
- Build output directory: /site
- Build command: không có lệnh build tùy chỉnh
- Production deployment được dashboard ghi nhận: 2783f392-80bb-4df3-b64d-e7d663d849c6
- Commit triển khai tại thời điểm audit: 0f4e33a0da1b8afefe67af3cbfa5cbee639740e7
- Cloudflare ghi nhận 2 static assets đã publish, 1 header rule hợp lệ, không có Pages Functions và không có redirects.

Cloudflare Git integration tự triển khai production khi thay đổi được merge vào nhánh main. Pull request có thể tạo preview build riêng; preview không thay đổi production branch.

## 2. Các tệp được xuất bản

Thư mục site/ chứa đúng ba tệp nguồn:

- index.html — biểu mẫu sàng lọc bảy câu hỏi, xử lý hoàn toàn trong trình duyệt.
- _headers — cấu hình response security headers, CSP, noindex, cache và loại bỏ wildcard CORS.
- robots.txt — User-agent: * và Allow: / để crawler có thể đọc response header noindex.

Cloudflare xử lý _headers như cấu hình khi deploy; không kỳ vọng nó xuất hiện như một tệp tĩnh công khai. Số lượng hai static assets trong deployment dashboard không có nghĩa tệp cấu hình _headers bị thiếu.

## 3. Hành vi dữ liệu và quyền riêng tư

Biểu mẫu:
- Không gửi câu trả lời tới server.
- Không dùng analytics, cookie hoặc browser storage.
- Không có trường tên, shop code, email, số điện thoại, thông tin ngân hàng hoặc dữ liệu người mua.
- Chỉ hiển thị mã sàng lọc dạng lựa chọn để người tham gia tự nguyện sao chép và gửi qua kênh đã được người nghiên cứu chia sẻ.
- Không tự động thu thập câu trả lời hoặc thông tin liên hệ.

Lưu ý:
- Hosting provider có thể có access logs riêng; không được diễn giải tuyên bố “không gửi câu trả lời” thành “không có access log”.
- noindex/nofollow là chỉ thị crawler, không phải kiểm soát truy cập. Người biết URL vẫn có thể mở trang.
- Không yêu cầu mật khẩu, OTP, Seller Center credentials, file Finance đầy đủ, dữ liệu người mua hay thông tin ngân hàng.

## 4. Kiểm tra production

Workflow thủ công read-only: verify-screening-deployment.yml.

Run thành công:
https://github.com/ldc902/ai-business-ecosystem/actions/runs/46046995086

Kết quả log:
- DEPLOYMENT CHECK PASSED
- HTTPS và same-host redirect
- Landing page HTTP 200, Content-Type text/html
- Required security response headers và restrictive CSP
- Không có Access-Control-Allow-Origin
- robots.txt crawlable, trong khi X-Robots-Tag hướng crawler không index

GET / và GET /robots.txt cũng trả về HTTP 200 trong browser audit. Nội dung robots.txt là:

    User-agent: *
    Allow: /

Công cụ browser không đọc được toàn bộ response headers; GitHub Actions runner đã thực thi verifier Python để kiểm tra chúng trực tiếp.

## 5. Quy trình thay đổi trong tương lai

1. Sửa form canonical trong tools/seller_screening_form_vi.html.
2. Chạy scripts/build_screening_site.py để đồng bộ site/index.html.
3. Chạy test suite và static site packaging tests.
4. Mở pull request, kiểm tra CI và Cloudflare preview deployment.
5. Chỉ merge thay đổi đã review; Cloudflare Git integration sẽ triển khai main.
6. Sau thay đổi ảnh hưởng đến hosting hoặc headers, chạy workflow Verify seller screening production deployment.

Workflow Static seller screening package vẫn tạo ZIP artifact riêng tư có retention 14 ngày. Artifact này là bản đóng gói tải về; không phải production deployment.

## 6. Tình trạng nghiên cứu khách hàng

Trang sàng lọc đã public, nhưng chưa có recruitment invitation nào được đăng và chưa có phỏng vấn nào được ghi nhận. Không được coi lượt truy cập, mã tự sàng lọc hoặc việc website hoạt động là bằng chứng nhu cầu hoặc ý định trả tiền.

Các cổng tiếp tục vẫn là:
- 10 phỏng vấn có cấu trúc.
- 3 Seller Center Finance/Settled exports đã được người bán đồng ý và làm sạch dữ liệu, được kiểm tra locally.
- 2 cam kết paid pilot cụ thể trước khi phát triển hosted product.

Không có paid Cloudflare service, domain, DNS change, paid AI provider, ads hoặc hạ tầng bổ sung được tạo ở giai đoạn deploy này.


## Current repository visibility notice — 3 December 2026

The private-repository statement above records the configuration at the time of that stage and is historical. The repository is now public: source, branches, pull requests, workflow logs and workflow artifacts may be accessible to anyone with read access. Do not rely on the old visibility label as a current security control.

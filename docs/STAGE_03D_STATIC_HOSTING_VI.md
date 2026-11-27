# Stage 03D — Gói website tĩnh và hướng dẫn xuất bản có kiểm soát

**Trạng thái:** gói website tĩnh đã được chuẩn bị trong repository. Chưa tạo Cloudflare account/project, chưa upload, chưa phát hành URL công khai và chưa kết nối GitHub với nhà cung cấp hosting.

## 1. Mặc định kỹ thuật

Chọn Cloudflare Pages Direct Upload làm đường đi mặc định vì:
- Có thể upload các file tĩnh đã build từ máy tính qua phương thức kéo-thả hoặc Wrangler.
- Không cần framework, backend, database, API, function, worker hoặc provider AI cho form này.
- Direct Upload tránh phải cấp cho Cloudflare quyền truy cập repository GitHub private.
- Cloudflare nói static asset requests miễn phí và không giới hạn trên cả gói free và trả phí, miễn là request chỉ phục vụ static assets và không gọi Functions.

**Caveat lựa chọn:** theo tài liệu Cloudflare, project được tạo bằng Direct Upload không thể đổi sang Git integration về sau. Nếu muốn tự động deploy từ GitHub trong tương lai, phải tạo project khác. Direct Upload phù hợp với gói độc lập một-trang ở giai đoạn hiện tại.

Nguồn chính thức (đã kiểm tra 27/11/2026):
- Direct Upload: https://developers.cloudflare.com/pages/get-started/direct-upload/
- Custom response headers: https://developers.cloudflare.com/pages/configuration/headers/
- Static asset requests / pricing: https://developers.cloudflare.com/pages/functions/pricing/
- Pages limits: https://developers.cloudflare.com/pages/platform/limits/

## 2. Cấu trúc deploy

Thư mục `site/` chỉ chứa:
- `index.html` — form đã được rà soát.
- `_headers` — response security headers cho Cloudflare Pages.
- `robots.txt` — cho phép crawler đọc phản hồi; header `X-Robots-Tag: noindex, nofollow` hướng dẫn không lập chỉ mục.

Không đưa README dự án, mã Python, test, tracker, ghi chú nội bộ hoặc tài liệu kinh doanh lên public site.

Form canonical nằm ở `tools/seller_screening_form_vi.html`. Để đồng bộ bản deploy:

```bash
python scripts/build_screening_site.py
pytest -q tests/test_screening_form_privacy.py tests/test_static_site_package.py
```

Để đóng gói folder deploy:

```bash
python scripts/package_screening_site.py
```

File ZIP được tạo tại `dist/tiktok-shop-screening-static-site.zip`. Giải nén ZIP và upload **chỉ ba file bên trong** (hoặc nội dung thư mục `site/`) khi tới bước Direct Upload. Không upload toàn bộ repository. Sau mỗi thay đổi phù hợp trên `main`, workflow **Static seller screening package** cũng tự tạo artifact riêng tư trong GitHub Actions; artifact có thời hạn 14 ngày. Có thể tải ZIP từ trang workflow run, không cần clone toàn bộ repository.

## 3. Các header đã chuẩn bị

- CSP: cấm network connect, form action, frame, image, font và object; chỉ cho phép inline script/style mà HTML hiện tại cần.
- `frame-ancestors 'none'` và `X-Frame-Options: DENY`: chặn nhúng trang trong iframe.
- `X-Content-Type-Options: nosniff`.
- `Referrer-Policy: no-referrer`.
- `Permissions-Policy`: tắt camera, microphone, geolocation, payment và USB.
- Gỡ `Access-Control-Allow-Origin: *` mặc định nếu Cloudflare Pages thêm header đó.
- `X-Robots-Tag: noindex, nofollow`: hướng dẫn crawler không lập chỉ mục. `robots.txt` cho phép crawler truy cập để đọc header noindex; chặn crawler bằng `Disallow: /` có thể khiến crawler không nhìn thấy chỉ thị noindex.
- `Cache-Control: no-store`: tránh cache bản form trong browser/proxy.

Các header này chỉ áp dụng khi site được phục vụ bởi Cloudflare Pages hỗ trợ `_headers`; một host khác có thể bỏ qua file này. Kiểm tra response headers thực tế sau deploy trước khi chia sẻ.

## 4. Hướng dẫn Direct Upload — chỉ thực hiện sau khi được phép công khai

1. Chủ tài khoản đăng nhập Cloudflare bằng trình duyệt của họ.
2. Mở Cloudflare Dashboard > Workers & Pages và chọn tạo Pages project mới.
3. Chọn Direct Upload; không chọn Git integration cho gói này.
4. Đặt tên trung tính, ví dụ `seller-screening-research`.
5. Chọn kéo-thả và upload thư mục output `site/` hoặc ba file deploy sau khi đã giải nén ZIP.
6. Deploy và kiểm tra URL `*.pages.dev` do Cloudflare cấp.
7. Trước khi chia sẻ URL, kiểm tra trên thiết bị khác: trang tải được; câu trả lời không bị gửi đi; eligible/ineligible flow hoạt động; security headers có mặt; robots/noindex đang có hiệu lực.
8. Giữ URL không được quảng bá rộng cho tới khi đã có người phụ trách nhận phản hồi và có quy trình xóa dữ liệu liên hệ riêng.

Không kết nối GitHub, không mua domain, không bật Workers/Functions, analytics hoặc form endpoint. Không nâng cấp gói trả phí. Không dùng custom domain giai đoạn này.

## 5. Lưu ý về log và privacy

Form không truyền câu trả lời về server. Tuy nhiên, public hosting provider vẫn có thể xử lý metadata truy cập như IP, user-agent và thời điểm request theo vận hành dịch vụ. Không được quảng cáo rằng trang web ẩn danh tuyệt đối hoặc không có log.

Mã sàng lọc chỉ được người tham gia sao chép và gửi thủ công. Không publish mã, screenshot phản hồi, tin nhắn hoặc dữ liệu người tham gia lên repository.

## 6. Kiểm thử tự động

`tests/test_static_site_package.py` kiểm tra:
- Bản `site/index.html` phải byte-for-byte giống file canonical đã review.
- Host headers và noindex phải được giữ.
- Scripts đóng gói chỉ dùng standard library.

CI chạy trên Python 3.11 và 3.12; test đóng gói thực sự chạy packager vào thư mục tạm và kiểm tra ZIP chỉ gồm ba file deploy. Workflow **Static seller screening package** chỉ tạo và lưu ZIP artifact riêng tư trong GitHub Actions 14 ngày. Workflow không deploy và không tạo URL public; không có gì được publish khi commit lên main.

## 7. Smoke test sau khi xuất bản

Sau khi chủ tài khoản đã tự deploy và cung cấp URL HTTPS, chạy:

```bash
python scripts/verify_screening_deployment.py --url https://YOUR-PROJECT.pages.dev
```

Script chỉ thực hiện GET tới trang chính và robots.txt. Nó kiểm tra HTTPS, không redirect sang host khác, HTTP 200, Content-Type, CSP, các security headers, không có wildcard CORS và robots.txt có thể được crawler truy cập và response header noindex đang có mặt. Script không gửi dữ liệu form và không submit câu trả lời. Test tự động dùng HTTP response giả, không gọi mạng.

Nếu một header bị thiếu hoặc khác giá trị, không chia sẻ public URL; sửa cấu hình host rồi chạy lại. `X-Robots-Tag: noindex, nofollow` là lựa chọn có chủ đích cho pilot giới hạn. `robots.txt` phải cho phép crawler đọc header noindex; đây không phải biện pháp kiểm soát truy cập. Bất kỳ ai có URL vẫn có thể mở trang. Nếu cần hạn chế truy cập thật sự, cần thêm lớp access control được thiết kế riêng và đánh giá privacy trước khi mời seller.

## 8. Ranh giới phê duyệt

Việc chuẩn bị static bundle không đồng nghĩa với sự cho phép công khai. Tạo Cloudflare project và deploy sẽ làm nội dung truy cập được qua internet. Chỉ thực hiện khi chủ tài khoản xác nhận muốn công khai trang và đã chọn tài khoản hosting của mình. Không thay đổi visibility repository để phục vụ mục đích này.

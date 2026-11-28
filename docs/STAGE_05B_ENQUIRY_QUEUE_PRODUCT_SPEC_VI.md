# Stage 05B — Enquiry handoff and follow-up workflow specification

**Ngày lập:** 28 November 2026  
**Trạng thái:** đặc tả giả thuyết; chưa có phỏng vấn khách hàng, chưa có dữ liệu vận hành thật, chưa phê duyệt triển khai MVP.

## 1. Quyết định hiện tại

Ứng viên để kiểm chứng là một quy trình hẹp:

> **Tiếp nhận enquiry → xác định người phụ trách → ghi hành động tiếp theo và hạn xử lý → con người xử lý → ghi nhận kết quả.**

Đây không phải kết luận rằng doanh nghiệp Đà Nẵng đang gặp vấn đề này hoặc sẽ trả tiền cho công cụ. Báo cáo nghiên cứu công khai mới chỉ giúp hình thành giả thuyết; chưa có customer discovery độc lập nào xác nhận mất enquiry, chậm follow-up hay thiệt hại kinh tế.

**Không xây thêm integration, SaaS, AI agent hay tính năng gửi tin nhắn ở giai đoạn này.** Công việc hiện tại chỉ xác định workflow cần kiểm chứng và điều kiện để dừng hoặc tiếp tục.

## 2. Người dùng cần phỏng vấn — chưa phải phân khúc đã chọn

Đối tượng walkthrough ban đầu là người trực tiếp chịu trách nhiệm tiếp nhận hoặc điều phối enquiry tại một doanh nghiệp dịch vụ nhỏ: chủ doanh nghiệp, quản lý vận hành hoặc người phụ trách sales/support.

Câu hỏi sàng lọc mang tính khám phá:
- Enquiry đến từ những kênh nào?
- Ai quyết định người phụ trách?
- Người khác có thể nhìn thấy ai đang chịu trách nhiệm không?
- Hành động tiếp theo và hạn xử lý được ghi ở đâu?
- Làm sao phát hiện một enquiry chưa được phản hồi hoặc bị bỏ quên?
- Khi đổi ca hoặc bàn giao, trạng thái có bị mất không?
- Công cụ hiện tại (inbox, spreadsheet, CRM, OTA/POS hoặc quy trình thủ công) giải quyết được phần nào?

Không giả định trước ngành du lịch, lưu trú, bán lẻ hay bất kỳ phân khúc cụ thể nào. Chỉ chọn phân khúc sau khi nhiều người độc lập mô tả cùng một quy trình và cùng một vấn đề có thể đo lường.

## 3. Luồng công việc giả thuyết

1. **Ghi nhận:** nhân viên nhập một mã enquiry nội bộ, mã kênh, nhóm enquiry, mã tóm tắt và thời điểm nhận.
2. **Phân công:** con người chọn mã người phụ trách. Hệ thống không tự suy đoán chủ sở hữu.
3. **Kế hoạch:** con người chọn mã hành động tiếp theo và hạn xử lý. Không để mô hình tự đặt SLA hoặc deadline.
4. **Theo dõi:** hiển thị các mục chưa phân công, đến hạn, quá hạn, đang giữ và đã đóng.
5. **Xử lý thực tế:** nhân viên tiếp tục liên hệ khách qua công cụ/kênh hiện tại của doanh nghiệp. Phần mềm demonstrator không gửi hoặc trả lời khách hàng.
6. **Kết quả:** người phụ trách chọn mã kết quả có kiểm soát và ghi nhận thời điểm hoàn tất.
7. **Đo lường:** báo cáo tổng hợp số lượng, thời gian, trạng thái, ngoại lệ và khối lượng công việc; không đưa nội dung enquiry hoặc dữ liệu khách hàng vào báo cáo.

## 4. Ranh giới dữ liệu

### 4.1 Trường dữ liệu được phép trong demonstrator

| Trường | Quy tắc |
|---|---|
| `event_id` | Mã ngẫu nhiên nội bộ; không sao chép mã khách hàng, đơn hàng, booking hoặc tài khoản bên ngoài |
| `idempotency_key` | Khóa nội bộ ổn định để chống gửi lặp; không chứa thông tin nhận dạng |
| `source_channel_code` | Enum hữu hạn, ví dụ `email`, `phone`, `social`, `website`, `ota`, `walk_in`, `other` |
| `category` | Enum hữu hạn: `sales`, `support`, `general` |
| `summary_code` | Mã phân loại có kiểm soát; không phải đoạn văn tự do |
| `received_at` | Timestamp có timezone; chuẩn hóa UTC trong lưu trữ |
| `owner_code` | Mã nhân viên giả danh nội bộ, tùy chọn |
| `next_action_code` | Enum hành động nội bộ, tùy chọn |
| `follow_up_due_at` | Timestamp có timezone, tùy chọn |
| `outcome_code` | Enum kết quả nội bộ, tùy chọn |

Danh sách enum phải ngắn, có phiên bản và được cấu hình rõ ràng; không cho mô hình tự tạo nhãn mới trong lúc xử lý.

### 4.2 Dữ liệu bị loại trừ

Không nhập hoặc lưu:
- Tên, số điện thoại, email, địa chỉ, tài khoản mạng xã hội hoặc bất kỳ định danh khách hàng thật nào.
- Nội dung tin nhắn, bản ghi cuộc gọi, tệp đính kèm hoặc nội dung tự do.
- Mã đơn hàng, mã booking, mã tài khoản hoặc định danh có thể tra ngược về khách hàng.
- Dữ liệu hộ chiếu, thanh toán, ngân hàng, sức khỏe hoặc dữ liệu nhạy cảm.
- Mật khẩu, OTP, cookie, access token hoặc thông tin đăng nhập.

Nếu một thử nghiệm trong tương lai thực sự cần dữ liệu vận hành, chỉ được dùng tập dữ liệu đã tối thiểu hóa, được chủ dữ liệu cho phép rõ ràng và đã loại bỏ các trường bị cấm. Không yêu cầu quyền truy cập tài khoản hoặc thông tin đăng nhập. Không gửi dữ liệu đó tới LLM/provider.

## 5. Yêu cầu chức năng nếu và chỉ nếu vượt qua validation gate

Các yêu cầu sau là tiêu chí thiết kế cho một thử nghiệm MVP sau này; **không phải cam kết sẽ triển khai**.

- Nhập thủ công hoặc file cục bộ theo schema đóng; từ chối trường không biết, kiểu sai, timestamp không có timezone và mã ngoài allowlist.
- Gửi lặp cùng `idempotency_key` và cùng fingerprint phải được nhận diện là duplicate, không tạo việc thứ hai.
- Cùng idempotency key nhưng payload khác phải trả conflict và giữ nguyên bản ghi ban đầu.
- Người dùng tự phân công; không tự động gửi tin nhắn, tự đặt lịch hẹn hoặc đưa ra quyết định khách hàng.
- Ghi audit event bất biến cho nhận, phân công, đổi hành động, đổi hạn, giữ, đóng và ngoại lệ.
- Bảng điều khiển chỉ là danh sách cục bộ: chưa phân công, đến hạn, quá hạn, đang giữ, đã đóng.
- Không có push notification hay lời nhắc gửi ra ngoài trong phiên bản đầu; chỉ hiển thị danh sách công việc cần chú ý.
- Báo cáo chỉ xuất số liệu tổng hợp; không xuất danh sách định danh hoặc free-text.
- Lỗi, dữ liệu không hợp lệ và xung đột phải hiển thị bằng mã lỗi ổn định, có thể xử lý thủ công.

## 6. Trạng thái và quy tắc chuyển trạng thái

Một bản ghi có thể đi qua các trạng thái nghiệp vụ sau:

`received → unassigned → assigned → action_scheduled → resolved`

Các trạng thái phụ:
- `overdue`: trạng thái dẫn xuất khi bản ghi còn mở và `follow_up_due_at < now`; không phải tác vụ tự gửi tin.
- `held`: con người tạm dừng xử lý và ghi mã lý do.
- `exception`: schema, dữ liệu hoặc chuyển trạng thái không hợp lệ; cần người vận hành xem xét.
- `duplicate`: kết quả của lần submit lặp, không phải bản ghi mới.

Không được chuyển trực tiếp từ `received` sang `resolved` mà không lưu audit trail. Nếu một hành động được sửa, phải giữ dấu vết trước/sau ở dạng mã không nhạy cảm. Không xóa audit event đã ghi.

## 7. Chỉ số và công thức

Gọi \\(E\\) là tập enquiry duy nhất được chấp nhận trong khoảng quan sát, sau khi loại các lần submit duplicate. Các chỉ số cần được tính trên cùng một khoảng thời gian và cùng định nghĩa trạng thái.

**Độ bao phủ phân công**

\\[
A = \frac{\#\{i \in E: i\text{ có owner hợp lệ}\}}{|E|} \times 100\%
\\]

**Độ bao phủ hành động tiếp theo trên các mục còn mở**

\\[
N = \frac{\#\{i \in O: i\text{ có next-action và due time}\}}{|O|} \times 100\%
\\]

Trong đó \\(O\\) là tập enquiry còn mở tại thời điểm chụp báo cáo.

**Tỷ lệ quá hạn**

\\[
D = \frac{\#\{i \in O: due_i < t_{snapshot}\}}{\#\{i \in O: due_i\text{ được đặt}\}} \times 100\%
\\]

Nếu mẫu số bằng 0, hiển thị `not_applicable`, không hiển thị 0%.

**Độ trễ phân công cho mỗi enquiry**

\\[
T_{assign,i} = t_{assigned,i} - t_{received,i}
\\]

Báo cáo median và percentile 90; không chỉ dùng mean vì một số trường hợp cực đoan có thể làm sai lệch.

**Tỷ lệ ngoại lệ**

\\[
X = \frac{\#\{i \in E: i\text{ kết thúc ở exception}\}}{|E|} \times 100\%
\\]

**Thời gian vận hành trung bình trên mỗi enquiry**

\\[
M = \frac{\text{tổng phút lao động thực tế ghi nhận cho workflow}}{|E|}
\\]

**Chi phí trên mỗi enquiry được xử lý đúng**

\\[
C = \frac{\text{chi phí trực tiếp của thử nghiệm trong kỳ}}
{\#\{i: i\text{ hoàn tất và vượt qua kiểm tra mẫu của con người}\}}
\\]

Nếu chưa có dữ liệu giờ công hoặc chi phí đáng tin cậy, ghi rõ `not_measured`; không suy diễn doanh thu tăng, enquiry cứu được hoặc lợi nhuận từ các chỉ số thời gian đơn thuần.

## 8. So sánh với giải pháp thay thế

Trước khi viết code mới, phải thử cấu hình quy trình bằng:
- Spreadsheet đơn giản với cột owner, next action, due date và status.
- Quy tắc/gắn nhãn trong inbox hiện có.
- CRM mà doanh nghiệp đã trả tiền hoặc đã có quyền sử dụng.
- Công cụ OTA/PMS hoặc phần mềm ngành dọc nếu phù hợp.
- Quy trình bàn giao thủ công có checklist và người chịu trách nhiệm.

Nếu cách cấu hình spreadsheet, inbox hoặc CRM hiện tại giải quyết vấn đề với tổng chi phí và gánh nặng thấp hơn, đề xuất sử dụng giải pháp đó và dừng phát triển sản phẩm.

Không chọn tích hợp Zalo, Facebook, email, OTA hay CRM trước khi xác minh hệ thống cụ thể, quyền sở hữu dữ liệu, API/export chính thức, điều khoản sử dụng và chi phí duy trì.

## 9. Validation gate và quy tắc quyết định

### Gate A — Walkthrough độc lập

- Tối thiểu 3 walkthrough riêng biệt với người đang thực sự làm công việc.
- Tối thiểu 2 người độc lập chỉ ra cùng một lỗi quy trình lặp lại (ví dụ không rõ owner hoặc không có next action), không chỉ nói rằng công cụ “nghe hữu ích”.
- Với mỗi ví dụ, ghi tần suất, hậu quả, thời gian thất thoát và cách xử lý hiện tại; đánh dấu riêng sự kiện đã xảy ra và giả định.
- Người được phỏng vấn phải tự nguyện tham gia; không gửi lời mời hoặc liên hệ thay mặt chủ dự án.

### Gate B — Giải pháp hiện có

- Chứng minh bằng walkthrough rằng spreadsheet, inbox hoặc CRM hiện tại không giải quyết đủ tốt vấn đề, sau khi đã thử cách cấu hình đơn giản.
- Làm rõ chi phí chuyển đổi, tích hợp, đào tạo, bảo trì và hỗ trợ.
- Nếu giải pháp hiện tại đã đủ tốt, dừng hoặc chỉ đề xuất cấu hình/quy trình.

### Gate C — Tín hiệu mua và khả năng phân phối

- Có ít nhất một hành động mua cụ thể từ người có quyền quyết định (ưu tiên cam kết pilot có trả phí hoặc đề nghị mua rõ ràng); lời khen hoặc câu trả lời “có thể dùng” không được tính.
- Chứng minh một kênh tiếp cận hợp lệ với chi phí có thể đo được.
- Ước lượng chi phí cài đặt, hỗ trợ, vận hành và biên đóng góp trước khi báo giá.
- Chưa có giá bán được xác nhận. Không sao chép giả thuyết giá từ sản phẩm TikTok Shop trước đó.

### Quyết định

**Proceed to a limited prototype** chỉ khi Gate A, B và C đều có bằng chứng đủ tốt, quyền xử lý dữ liệu rõ ràng và rủi ro tuân thủ được xem xét.

**Pivot/stop** khi:
- Sự cố không lặp lại hoặc không có hậu quả đo được.
- Giải pháp hiện tại giải quyết tốt hơn.
- Khách hàng không có hành động mua cụ thể.
- Dữ liệu tối thiểu cần thiết vẫn có thể nhận dạng khách hàng hoặc không có quyền xử lý.
- Giá có thể thu không bù được thời gian cài đặt, hỗ trợ và vận hành.

## 10. Giới hạn triển khai hiện tại

- Stage 05A vẫn chỉ là simulator in-memory dùng dữ liệu tổng hợp; không có nhập CSV thật, persistence riêng cho enquiry, màn hình queue hoặc reminder engine.
- Không có kết nối Zalo, Facebook, email, OTA, CRM, POS, ngân hàng hay lịch hẹn.
- Không có customer messaging, booking, payment, refund hoặc hành động thay mặt người dùng.
- Demo mode vẫn bật; không cấu hình provider credentials, hosting mới, worker mới hoặc subscription cho thử nghiệm này.
- Không thay đổi Issue #2 và không thay đổi các gate xác thực TikTok Shop seller.
- Tài liệu này không chứng minh có khách hàng, doanh thu, willingness-to-pay hay product-market fit.

## 11. Công việc tiếp theo

1. Giữ đặc tả này ở trạng thái giả thuyết cho đến khi có walkthrough thật.
2. Dùng câu hỏi mở để ghi lại quy trình hiện tại, không gợi ý trước câu trả lời.
3. Hoàn thành scorecard bằng bằng chứng, confidence và nguồn độc lập.
4. Chỉ khi đủ gate mới viết backlog MVP và kiểm thử bằng dữ liệu tổng hợp trước.
5. Nếu không đủ gate, dừng đúng lúc; không tăng quy mô hệ thống agent để thay thế bằng chứng thị trường.

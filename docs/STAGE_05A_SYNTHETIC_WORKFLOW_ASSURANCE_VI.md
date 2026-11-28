# Stage 05A — Bộ mô phỏng đảm bảo workflow bằng dữ liệu tổng hợp

## Mục tiêu và trạng thái

Stage 05A hiện thực hóa thí nghiệm kỹ thuật tiếp theo từ Opportunity 002: mô phỏng luồng tiếp nhận enquiry, đưa vào work queue, xử lý lỗi, yêu cầu con người duyệt và ghi nhận kết quả mô phỏng.

Đây là một thư viện Python chạy trong bộ nhớ và một script ví dụ. Nó không phải workflow builder, sản phẩm SaaS, integration connector hoặc dịch vụ đang hoạt động cho khách hàng.

**Phạm vi dữ liệu:** chỉ dùng synthetic records. Không đưa tên người, email, số điện thoại, nội dung enquiry thật, customer records, dữ liệu seller hoặc credential vào đầu vào. Schema cố ý chỉ nhận mã sự kiện, khóa idempotency, category code, summary code và timestamp.

## 1. Chạy ví dụ

Cài project ở chế độ editable và các dependency:

~~~bash
python -m pip install -e ".[dev]"
~~~

Chạy ví dụ:

~~~bash
python examples/run_synthetic_enquiry_workflow.py
~~~

Chạy test:

~~~bash
pytest -q tests/test_enquiry_workflow.py
~~~

Script chỉ tạo một record giả, xử lý thành công, ghi nhận approval code giả danh và chuyển trạng thái thành simulated completion. Nó in ra số liệu tổng hợp; không gửi email, tin nhắn, HTTP request hoặc gọi AI provider.

## 2. Schema input được chấp nhận

Mỗi synthetic event phải có đúng năm trường:

| Field | Quy tắc |
|---|---|
| `event_id` | Mã ASCII an toàn, 1–64 ký tự |
| `idempotency_key` | Mã ASCII an toàn, 1–128 ký tự |
| `category` | Một trong `sales`, `support`, `general` |
| `summary_code` | Mã slug dạng lowercase, 1–48 ký tự |
| `received_at` | ISO-8601 datetime có timezone |

Thiếu trường, field lạ, category ngoài allowlist, code sai định dạng hoặc datetime không có timezone đều bị từ chối bằng các issue code tổng quát. Input không lưu raw error text hoặc tự sửa dữ liệu.

## 3. Idempotency và duplicate handling

Hệ thống lập chỉ mục event theo `idempotency_key` và tính fingerprint nội bộ trên payload đã chuẩn hóa:
- Cùng key và cùng event: trả trạng thái `duplicate`, giữ nguyên work item cũ.
- Cùng key nhưng payload khác: trả `idempotency_conflict`; không tạo item mới.
- Event ID đã được sử dụng với key khác: trả `event_id_conflict`; không ghi đè item cũ.

Fingerprint chỉ dùng nội bộ để so sánh. Báo cáo tổng hợp không xuất fingerprint hoặc nội dung event.

## 4. Trạng thái workflow

| State | Ý nghĩa |
|---|---|
| `queued` | Event hợp lệ đã được nhận vào bộ mô phỏng |
| `retry_wait` | Gặp lỗi transient/timeout và đang chờ thời điểm retry |
| `awaiting_approval` | Bước chuẩn bị xử lý thành công; cần người duyệt |
| `approved` | Đã ghi nhận mã reviewer giả danh |
| `simulated_completed` | Hoàn thành bước giả lập sau approval; không có side effect thật |
| `exception` | Lỗi cần người vận hành xem, ví dụ permission denied hoặc malformed response |
| `failed` | Đã hết số lần retry được cho phép |
| `held` | Human reviewer từ chối; không được tiếp tục giả lập gửi |

Luồng thành công:

~~~text
queued -> awaiting_approval -> approved -> simulated_completed
~~~

Luồng lỗi có retry:

~~~text
queued -> retry_wait -> queued-equivalent retry -> awaiting_approval
                         -> failed (retry exhausted)
~~~

Permission denied và malformed response chuyển thẳng sang `exception`; không retry tự động. Human rejection chuyển thành `held`.

## 5. Retry và thời gian

Mặc định tối đa ba attempts, retry delay 30 giây. Cấu hình cho phép tối đa năm attempts và delay từ 1 đến 3.600 giây. Thời gian trong test/demo được truyền tường minh để tạo kết quả lặp lại. Retry không thể được thực hiện trước `next_attempt_at`; khi quá giới hạn, item chuyển `failed`.

Bộ mô phỏng không sleep, không mở socket và không có worker chạy nền. Người gọi truyền kết quả giả lập bằng một trong các outcome đã định nghĩa:
- `success`
- `timeout`
- `transient_failure`
- `permission_denied`
- `malformed_response`

Những outcome này là scenario của test/demo, không phải kết quả từ một hệ thống ngoài.

## 6. Human approval và simulated side effect

Sau `success`, item chỉ ở trạng thái `awaiting_approval`. Operator phải gọi `approve(task_id, reviewer_code)` trước khi gọi `simulate_send(task_id)`.

- Reviewer code chỉ là mã giả danh dạng uppercase; không phải xác thực danh tính hoặc chữ ký.
- `simulate_send` từ chối mọi trạng thái ngoài `approved`.
- Hàm này chỉ đổi trạng thái thành `simulated_completed` và đánh dấu `simulated_side_effect=true`.
- Không có adapter gửi tin, không có kết nối inbox/CRM, không có outbound action và không có recipient.

Trong ứng dụng thật, một mã reviewer nhập từ CLI không đủ để xác thực người phê duyệt. Cần một cơ chế authentication/authorization riêng trước mọi tích hợp hoặc hành động có tác động.

## 7. Báo cáo vận hành

`workflow.report().to_dict()` chỉ xuất:
- số event được chấp nhận;
- số input invalid, duplicate, idempotency conflict và event ID conflict;
- tổng attempts;
- số simulated completion và exception;
- số item hiện ở mỗi workflow status.

Không xuất event ID, idempotency key, category code, summary code, raw payload, fingerprint hoặc nội dung khách hàng.

## 8. Giới hạn và điều kiện trước khi dùng thật

- Trạng thái chỉ tồn tại trong RAM; process restart làm mất dữ liệu. Đây không phải durable queue.
- Không có API, UI, login, RBAC, secret store, tenant isolation hay database.
- Không có integration, message sending, CRM write, external task executor, payment, email hoặc social account.
- Không có performance claim, market validation, customer validation hoặc revenue claim.
- Không có PII classifier. Schema thu hẹp input nhưng không chứng minh mọi dữ liệu an toàn; chỉ nhập synthetic values.
- Không dùng trong healthcare, finance, legal, employment, safety hoặc quyết định có hậu quả cao.
- Trước bất kỳ pilot thật nào, cần xác nhận quy trình, quyền truy cập tối thiểu, consent/data terms, logging, retention, backup, rollback, failure handling, security review và human authorization. Mọi tích hợp phải chạy trong account/environment do khách hàng kiểm soát.
- Không dùng n8n/Zapier/CRM connector hoặc paid API nếu chưa rà license, terms, data processing, cost và phê duyệt.

## 9. Kiểm tra nghiệm thu

- Unit tests kiểm tra normal flow, required/unknown fields, malformed timestamps, duplicate, idempotency conflict, event ID conflict, retry delay, exhaustion, timeout, permission denial, malformed response, human rejection, approval gate và aggregate report.
- `python -m compileall -q src tests examples` phải thành công.
- `pytest` phải pass trên Python 3.11 và 3.12.
- Chạy example không tạo network traffic hoặc yêu cầu secret.
- Không thêm live connector, LLM/provider call, worker, scheduler, payment hoặc cloud infrastructure.

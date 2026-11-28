# Stage 05C — Bộ hướng dẫn walkthrough quy trình enquiry

**Ngày lập:** 28 November 2026  
**Trạng thái:** tài liệu chuẩn bị nghiên cứu; chưa có cuộc walkthrough nào được thực hiện.  
**Quan hệ với Stage 05B:** tài liệu này hướng dẫn thu thập bằng chứng cho giả thuyết enquiry handoff; không thay thế các gate trong `docs/STAGE_05B_ENQUIRY_QUEUE_PRODUCT_SPEC_VI.md`.

## 1. Mục tiêu và nguyên tắc

Mục tiêu là hiểu một người đang thực sự tiếp nhận và xử lý enquiry làm việc như thế nào, tìm một sự kiện gần đây có thể kiểm tra, đo tần suất/hậu quả, và xác định công cụ hiện tại đã giải quyết được đến đâu.

Không bắt đầu bằng demo hay giới thiệu AI. Không mặc định doanh nghiệp có vấn đề. Một người nói “ý tưởng hay” không phải bằng chứng về nỗi đau hoặc nhu cầu mua hàng.

**Đơn vị phân tích:** một người trực tiếp thực hiện hoặc quản lý workflow tại một doanh nghiệp. Ba người thuộc cùng một nhóm vận hành không được xem là ba bằng chứng độc lập. Ưu tiên ba doanh nghiệp/đơn vị vận hành độc lập; ghi rõ khi có quan hệ giữa người tham gia.

## 2. Chọn người tham gia

Walkthrough có ích khi người tham gia:
- Trực tiếp tiếp nhận, phân công, theo dõi hoặc xử lý enquiry trong công việc hiện tại.
- Có thể kể lại một trường hợp đã xảy ra gần đây, tốt nhất trong 30 ngày qua.
- Có hiểu biết thực tế về công cụ và quy trình hiện đang sử dụng.
- Tự nguyện dành khoảng 25–35 phút và có thể từ chối bất kỳ câu hỏi nào.

Không cần giới hạn vào du lịch, lưu trú, bán lẻ hoặc một ngành cụ thể. Chưa đủ bằng chứng để chọn một vertical. Không chọn người tham gia chỉ vì họ đồng ý với ý tưởng.

## 3. Quyền riêng tư và đồng ý tham gia

### Lời mở đầu gợi ý

> Cảm ơn anh/chị đã dành thời gian. Tôi đang tìm hiểu quy trình doanh nghiệp tiếp nhận và bàn giao enquiry, chưa chào bán sản phẩm. Tôi muốn nghe về cách anh/chị thực sự xử lý một trường hợp gần đây, kể cả khi quy trình hiện tại đang hoạt động tốt. Anh/chị có thể bỏ qua câu hỏi hoặc dừng bất cứ lúc nào. Xin không chia sẻ tên, số điện thoại, email, nội dung tin nhắn, mã booking/đơn hàng, thông tin thanh toán, thông tin đăng nhập hoặc dữ liệu nhận dạng khách hàng. Tôi chỉ ghi chú bằng mã và các khoảng số liệu tổng quát. Anh/chị có đồng ý tham gia và để tôi ghi chú không?

### Quy tắc bắt buộc

- Mặc định không ghi âm, ghi hình, chụp màn hình hoặc chụp ảnh.
- Không yêu cầu xem inbox thật, CRM thật, danh sách khách, hồ sơ booking hoặc cuộc hội thoại.
- Nếu người tham gia muốn minh họa màn hình, chỉ dùng bản demo hoặc bản ghi giả lập đã xóa hoàn toàn dữ liệu nhận dạng; không chụp/lưu màn hình.
- Nếu dữ liệu thật xuất hiện ngoài dự kiến, dừng xem ngay, yêu cầu đóng/ẩn màn hình và không sao chép nội dung đó vào ghi chú.
- Không thu thập tên cá nhân, tên doanh nghiệp, username, số điện thoại, email, URL tài khoản, địa chỉ, mã đơn/booking, nội dung khách hàng, dữ liệu thanh toán/ngân hàng hoặc thông tin xác thực.
- Dùng mã `P01`, `P02`, `P03`… trong tracker. Thông tin liên hệ/lịch hẹn (nếu có) phải được lưu tách biệt, trong hệ thống riêng do người nghiên cứu kiểm soát; không nhập vào tracker hoặc repository.
- Chỉ ghi số lượng và thời gian theo khoảng nếu số chính xác không cần thiết. Không đưa ghi chú thô hoặc dữ liệu người tham gia vào GitHub, LLM, dịch vụ phiên âm hay công cụ đám mây.
- Việc người tham gia đồng ý nói chuyện không đồng nghĩa họ đồng ý xử lý dữ liệu vận hành hoặc sử dụng sản phẩm.

Không liên hệ, mời, nhắc lịch hoặc đại diện dự án gửi thông điệp cho bất kỳ người nào bằng tài liệu này. Chủ dự án tự quyết định có tổ chức nghiên cứu hay không và chịu trách nhiệm xin phép phù hợp.

## 4. Kịch bản walkthrough 30 phút

| Thời gian | Mục tiêu | Cách tiến hành |
|---|---|---|
| 0–3 phút | Đồng ý và bối cảnh | Đọc lời mở đầu; xác nhận vai trò thực tế; không hỏi thông tin định danh |
| 3–9 phút | Quy trình bình thường | Yêu cầu kể lại enquiry gần nhất từ lúc nhận đến lúc kết thúc; lập các bước theo thứ tự |
| 9–16 phút | Một trường hợp khó | Hỏi về lần gần nhất phân công chậm, mất dấu, phải bàn giao, xử lý lặp hoặc bị quá hạn; nếu không có thì ghi nhận là không có |
| 16–21 phút | Định lượng | Hỏi tần suất trong tuần/tháng, thời gian thao tác, thời gian chờ, số lần chuyển người, hậu quả đã thực sự xảy ra |
| 21–26 phút | Công cụ thay thế | Kiểm tra inbox, spreadsheet, CRM, OTA/PMS, POS hoặc quy trình thủ công; xác định tính năng đã có và workaround |
| 26–30 phút | Bác bỏ và tín hiệu tiếp theo | Hỏi phần nào giả thuyết không đúng; hỏi người quyết định, quy trình mua công cụ hiện tại và điều kiện cần để đánh giá một giải pháp |

**Không trình bày ý tưởng sản phẩm trước phút 26.** Nếu người tham gia tự hỏi về ý tưởng, trả lời ngắn rằng đây mới là giả thuyết đang kiểm chứng, rồi quay lại cách họ đang làm hiện tại.

## 5. Câu hỏi trung lập

### A. Đi theo một trường hợp thực tế

1. “Anh/chị hãy kể lại enquiry gần nhất mà anh/chị trực tiếp xử lý. Nó bắt đầu từ đâu?”
2. “Sau khi nhận được, bước tiếp theo là gì? Ai làm?”
3. “Làm thế nào người khác biết rằng đã có người nhận trách nhiệm?”
4. “Anh/chị ghi hành động tiếp theo và thời hạn ở đâu?”
5. “Điều gì khiến enquiry được xem là đã xử lý xong?”
6. “Có bước bàn giao cho người khác không? Khi bàn giao, thông tin trạng thái được chuyển thế nào?”

Không hỏi tên hoặc nội dung enquiry. Dùng mã giả lập để đánh dấu từng bước.

### B. Tìm sự cố đã xảy ra, không gợi ý trước

1. “Trong 30 ngày qua, có trường hợp nào bị chậm, không rõ người phụ trách hoặc phải làm lại không?”
2. Nếu có: “Lần gần nhất xảy ra khi nào? Điều gì đã xảy ra theo trình tự?”
3. “Anh/chị biết sự cố đó bằng cách nào? Có quan sát trực tiếp hay chỉ nghe kể?”
4. “Nó ảnh hưởng thế nào? Có chậm phản hồi, thêm công việc, mất cơ hội hay chi phí nào được xác nhận không?”
5. “Nếu không có sự cố, quy trình hiện tại đã giúp ngăn nó như thế nào?”

Không biến một enquiry không được chuyển đổi thành “mất doanh thu” nếu không có bằng chứng về nguyên nhân và kết quả.

### C. Định lượng

- Một tuần bình thường có khoảng bao nhiêu enquiry? Dùng khoảng: 0–10, 11–30, 31–100, trên 100 hoặc không rõ.
- Bao nhiêu người thường tham gia xử lý?
- Từ lúc nhận đến lúc có người nhận trách nhiệm thường mất bao lâu?
- Có bao nhiêu enquiry cần bàn giao hoặc phải nhập lại?
- Mỗi enquiry thường cần bao nhiêu phút thao tác chủ động?
- Trong tháng gần nhất, có bao nhiêu trường hợp quá hạn hoặc không tìm thấy trạng thái?
- Có bằng chứng nào về chi phí/hậu quả thực tế, hay chỉ là ước lượng?

Ghi rõ mẫu số, khung thời gian và nguồn ước lượng. Không gộp số chính xác với con số đoán.

### D. Kiểm tra giải pháp thay thế

- “Anh/chị đang sử dụng công cụ nào để nhận, giao việc và theo dõi?”
- “Công cụ đó đã có tính năng assignment, reminder, audit history hoặc shared inbox chưa?”
- “Có thể cấu hình lại công cụ hiện tại để giải quyết vấn đề không?”
- “Hiện phải làm thủ công bước nào, vì sao?”
- “Ai quyết định mua/thay đổi công cụ? Chi phí và thời gian triển khai hiện tại ra sao?”
- “Điều gì khiến anh/chị không muốn thay đổi cách làm hiện có?”

Nếu spreadsheet, inbox hoặc CRM hiện tại giải quyết đủ tốt với tổng chi phí thấp hơn, ghi nhận kết luận đó. Không cố thuyết phục người tham gia rằng họ cần sản phẩm mới.

### E. Câu hỏi kết thúc để bác bỏ giả thuyết

- “Tôi đã hiểu sai điều gì về quy trình của anh/chị?”
- “Có lý do nào khiến một công cụ riêng cho workflow này không đáng dùng?”
- “Nếu không thay đổi gì trong 6 tháng tới, điều gì có khả năng xảy ra?”
- “Ai là người có quyền quyết định nếu doanh nghiệp muốn đánh giá một công cụ mới?”
- “Doanh nghiệp đã từng trả tiền cho giải pháp tương tự chưa? Vì sao chọn hoặc không chọn?”

Không hỏi dẫn dắt kiểu “Anh/chị có muốn AI tự động làm việc này không?” hoặc “Nếu có phần mềm thì anh/chị có mua không?”.

## 6. Phân loại bằng chứng

| Mã | Loại | Quy tắc |
|---|---|---|
| `OBSERVED` | Quan sát trực tiếp | Người tham gia walkthrough quy trình bằng mô tả hoặc ví dụ giả lập; không quan sát màn hình chứa dữ liệu thật |
| `REPORTED_RECENT` | Sự kiện gần đây được kể lại | Có mốc thời gian tương đối, trình tự, người/vai trò thực hiện và kết quả; chưa được kiểm chứng độc lập |
| `REDACTED_ARTIFACT` | Tài liệu đã làm sạch | Chỉ khi có đồng ý rõ ràng và đã loại bỏ toàn bộ dữ liệu nhận dạng; mặc định không cần thu tài liệu |
| `HYPOTHETICAL` | Ý kiến/giả định | Mong muốn, dự đoán, câu trả lời cho concept hoặc ý tưởng tương lai; không tính là bằng chứng vấn đề đã xảy ra |

Mức tin cậy:
- **HIGH:** quan sát thực tế hoặc artifact tối thiểu đã làm sạch hỗ trợ đúng phát hiện, định nghĩa và mẫu số rõ ràng.
- **MEDIUM:** lời kể cụ thể, có mốc thời gian/hậu quả nhưng chưa xác minh độc lập.
- **LOW:** chung chung, suy đoán, nhớ không rõ, không có mẫu số hoặc mâu thuẫn chưa giải quyết.

Ghi cả evidence hỗ trợ lẫn evidence phản bác. Không tăng confidence chỉ vì người tham gia nói chắc chắn.

## 7. Chỉ số nên ghi

| Chỉ số | Định nghĩa thực tế |
|---|---|
| Volume band | Số enquiry trong tuần bình thường, theo khoảng |
| Assignment latency | Thời gian từ khi nhận đến khi một người cụ thể nhận trách nhiệm |
| Owner coverage | Tỷ lệ enquiry duy nhất có owner được xác định |
| Next-action coverage | Tỷ lệ enquiry còn mở có hành động tiếp theo và thời hạn |
| Overdue rate | Tỷ lệ enquiry còn mở đã quá hạn trên số enquiry còn mở có deadline |
| Handoff count | Số lần thay đổi người phụ trách trên một enquiry |
| Rework | Số lần nhập lại, tìm lại hoặc làm lại một bước |
| Operator time | Phút thao tác chủ động, tách khỏi thời gian chờ |
| Verified impact | Hậu quả đã xảy ra và cách người tham gia xác nhận; không tự quy đổi thành doanh thu |

Dùng khoảng khi không có số chính xác. Chỉ so sánh các doanh nghiệp có cùng định nghĩa và khung thời gian.

## 8. Tín hiệu mua hàng — không đánh đồng quan tâm với cam kết

| Mã | Diễn giải | Buying signal đủ mạnh? |
|---|---|---|
| `NONE` | Không quan tâm cụ thể | Không |
| `POLITE_INTEREST` | “Nghe hay”, “có thể hữu ích” | Không |
| `FOLLOW_UP_ACCEPTED` | Đồng ý trao đổi tiếp | Không |
| `PILOT_SCOPING` | Chủ động cùng bàn phạm vi, người quyết định và điều kiện | Chưa |
| `PRICE_DISCUSSION` | Trao đổi giá nhưng chưa chấp nhận | Chưa |
| `WRITTEN_PAID_COMMITMENT` | Người có thẩm quyền xác nhận bằng văn bản phạm vi, giá/điều kiện và bước mua tiếp theo | Có thể, cần kiểm tra đủ điều kiện |
| `PAID` | Giao dịch đã hoàn tất, có bằng chứng phù hợp | Có |

Không đặt giá giả định trong buổi khám phá. Không phát hành báo giá, nhận tiền, ký hợp đồng hoặc hứa tính năng chỉ dựa trên một cuộc trò chuyện.

## 9. Quyết định sau ba walkthrough

**Chỉ xem xét prototype giới hạn** khi đồng thời có:
1. Ba người trực tiếp thực hiện workflow từ ba đơn vị vận hành độc lập (hoặc ghi rõ vì sao không độc lập).
2. Ít nhất hai người độc lập mô tả cùng một failure mode đã xảy ra gần đây, có tần suất hoặc hậu quả đo được.
3. Bằng chứng cho thấy inbox/spreadsheet/CRM hiện tại không thể giải quyết đủ tốt bằng cấu hình đơn giản.
4. Có ít nhất một buying signal cụ thể từ người có quyền quyết định; ưu tiên cam kết thử nghiệm có trả phí hoặc yêu cầu scoping bằng văn bản.
5. Có thể thử nghiệm bằng dữ liệu tổng hợp hoặc dữ liệu đã tối thiểu hóa và được cho phép.

**Pivot/stop** nếu sự cố không lặp lại, công cụ hiện tại đáp ứng đủ, không có hậu quả đo được, không có buying signal, hoặc việc xử lý cần dữ liệu nhạy cảm/quyền truy cập không thể chấp nhận.

Ba walkthrough là một vòng sàng lọc định tính nhỏ, không phải bằng chứng đại diện thống kê cho thị trường.

## 10. Ghi tracker

Hai file header-only đi kèm:
- `docs/ENQUIRY_WORKFLOW_PARTICIPANT_TEMPLATE.csv`: một dòng cho mỗi participant code.
- `docs/ENQUIRY_WORKFLOW_EVIDENCE_TEMPLATE.csv`: một dòng cho mỗi sự kiện/phát hiện cụ thể.

Chỉ dùng mã và giá trị theo danh mục. Không thêm cột liên hệ, tên doanh nghiệp, free-text, đường dẫn file riêng tư hoặc ID khách hàng.

**Giữ bản đã điền ở thiết bị/lưu trữ riêng được bảo vệ. Không commit tracker đã điền vào GitHub, kể cả repository private; không tải dữ liệu người tham gia lên ChatGPT hoặc LLM.** Repository chỉ chứa các mẫu rỗng và hướng dẫn.

## 11. Checklist trước khi đóng một walkthrough

- [ ] Người tham gia trực tiếp làm hoặc chịu trách nhiệm cho workflow.
- [ ] Đã xin đồng ý tham gia và giải thích quyền bỏ qua/dừng.
- [ ] Không ghi âm/ghi hình/chụp màn hình.
- [ ] Đã đi theo một trường hợp gần đây từ đầu đến cuối.
- [ ] Đã tách quy trình bình thường khỏi sự cố thực tế.
- [ ] Đã ghi frequency, time window, denominator và nguồn ước lượng.
- [ ] Đã hỏi về công cụ hiện tại và khả năng cấu hình lại.
- [ ] Đã ghi evidence chống lại giả thuyết.
- [ ] Đã phân loại evidence type, confidence và buying signal.
- [ ] Không có dữ liệu định danh hoặc nội dung khách hàng trong tracker.

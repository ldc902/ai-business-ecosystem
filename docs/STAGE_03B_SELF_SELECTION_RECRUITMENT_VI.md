# Stage 03B — Tuyển người tự nguyện khi chưa có mạng lưới seller

**Trạng thái:** chiến lược self-selection đã chuẩn bị; bài đăng chưa xuất bản và chưa tuyển được người tham gia. Biểu mẫu HTML ngoại tuyến đã được triển khai trong Stage 03C.

**Tình huống:** người nghiên cứu chưa có danh sách seller và không thể vào TikTokHood nếu không có mã cửa hàng hợp lệ. Phương án thay thế là self-selection: đăng lời mời công khai trên tài khoản do người nghiên cứu quản lý hoặc kênh cộng đồng đã cho phép, để seller tự nguyện chủ động liên hệ.

## 1. Điều chỉnh chiến lược

TikTok Shop công bố TikTokHood là cộng đồng seller chính thức; quy trình gia nhập yêu cầu Mã Cửa Hàng và câu hỏi quản trị viên. Không cần mua shop, tạo shop giả hoặc mượn mã của người khác chỉ để tham gia.

TikTok Shop cũng công bố các kênh chính thức gồm Seller Center, TikTokHood, fanpage Bán Hàng Cùng TikTok Shop, YouTube Học Viện TikTok Shop, kênh TikTok SellwithTikTokShopVietnam và Zalo OA. Đây là các kênh thông tin cho seller, không phải quyền mặc định để đăng lời mời nghiên cứu. Chỉ xin phép admin hoặc đăng trên tài khoản của mình.

Thứ tự thực thi:
1. Đăng một lời mời trên tài khoản mạng xã hội do người nghiên cứu quản lý.
2. Xin phép admin trước khi đăng trong bất kỳ nhóm Facebook/Zalo nào.
3. Xin đơn vị đào tạo/đối tác chuyển tiếp lời mời, không yêu cầu danh sách học viên/khách hàng.
4. Theo dõi kênh TikTok Shop để biết sự kiện hoặc đầu mối cộng đồng; không spam bình luận hoặc dùng email hỗ trợ kỹ thuật để tuyển người.

## 2. Bài đăng công khai — bản có thể sao chép

> **Tìm nhà bán TikTok Shop tham gia trao đổi nghiên cứu độc lập (20–25 phút)**
>
> Chào anh/chị! Mình đang tìm hiểu cách các nhà bán TikTok Shop tại Việt Nam kiểm tra tiền quyết toán và các khoản phí trong Seller Center.
>
> Mình muốn trao đổi với chủ shop hoặc người trực tiếp phụ trách vận hành/kế toán/đối soát để hiểu quy trình thực tế: hiện shop kiểm tra bằng cách nào, mất khoảng bao lâu, gần đây có tình huống nào khó giải thích không và shop đang dùng công cụ gì.
>
> Đây là nghiên cứu khám phá, không phải quảng cáo hay chào bán. Hiện mình chưa có sản phẩm hoàn chỉnh. Không cần gửi file Finance, doanh thu, mã đơn, dữ liệu người mua, thông tin ngân hàng, mật khẩu hoặc OTP. Anh/chị có thể bỏ qua bất kỳ câu hỏi nào và dừng bất cứ lúc nào.
>
> Mình ưu tiên shop có phát sinh đơn trong 60 ngày gần đây và người đã trực tiếp kiểm tra Finance / Settled gần đây. Quy mô đơn hàng chỉ hỏi theo khoảng, không yêu cầu số chính xác.
>
> Nếu muốn tham gia, anh/chị vui lòng nhắn riêng cho tài khoản đã đăng bài với nội dung “NGHIÊN CỨU TIKTOK SHOP”. Mình sẽ gửi biểu mẫu sàng lọc 7 câu hỏi và thống nhất lịch. Xin cảm ơn!

Không tự nhận là đối tác TikTok, chuyên gia tài chính, kiểm toán viên hoặc đại diện TikTok Shop. Không nói công cụ đã tìm ra thất thoát, chứng minh TikTok tính sai hoặc giúp tăng lợi nhuận.

### Bản xin phép admin trước khi đăng

> Chào admin, mình muốn xin phép đăng lời mời nghiên cứu độc lập, không bán hàng, tìm tối đa 10 nhà bán TikTok Shop để trao đổi 20–25 phút về quy trình kiểm tra tiền quyết toán/phí. Không yêu cầu file, số liệu tài chính, dữ liệu người mua, ngân hàng, mật khẩu hoặc OTP. Thành viên tự nguyện nhắn riêng nếu quan tâm. Admin cho mình hỏi nội quy nhóm có cho phép nội dung như vậy không? Nếu không phù hợp, mình tôn trọng và sẽ không đăng. Cảm ơn admin.

Chỉ đăng sau khi admin xác nhận nếu nội quy yêu cầu. Không tự ý đăng trong cộng đồng của bên khác.

## 3. Biểu mẫu sàng lọc

Bản đặc tả form 7 câu hỏi trước đây nay đã được hiện thực hóa thành HTML ngoại tuyến trong `tools/seller_screening_form_vi.html`. Xem `docs/STAGE_03C_LOCAL_SCREENING_TOOL_VI.md` để biết cách mở, chia sẻ và các giới hạn riêng tư. File chạy cục bộ, không submit câu trả lời lên server và không lưu vào browser storage. Không có form công khai nào được xuất bản.

## 4. Quy tắc tuyển chọn chống thiên lệch

- Không chỉ chọn người đã gặp vấn đề. Cần cả seller có quy trình trơn tru để biết giải pháp hiện tại đã đủ hay chưa.
- Không chỉ chọn seller lớn hoặc một ngành.
- Không tính người không trực tiếp hiểu quy trình.
- Không tính phản hồi form là một cuộc phỏng vấn.
- Không xem lượt thích/bình luận là nhu cầu mua.
- Không giới thiệu sản phẩm trước khi hiểu hành vi thực tế.
- Không trả tiền để đổi lấy đánh giá tích cực hoặc lời chứng thực.

## 5. Theo dõi và cổng thử nghiệm

Dùng `SELLER_OUTREACH_BATCH_TEMPLATE.csv` để ghi số liệu tổng hợp theo kênh, không ghi contact hoặc thông tin định danh. Đếm riêng bài được phép đăng, lượt tự nguyện quan tâm, sàng lọc hoàn tất, người đủ chuẩn, lịch đặt và phỏng vấn hoàn thành. Một phản hồi quan tâm không đồng nghĩa seller đủ chuẩn; form hợp lệ không đồng nghĩa interview.

Mục tiêu lượt đầu: tối đa một bài trên tài khoản cá nhân, tối đa hai bài trong cộng đồng khi admin cho phép; theo dõi bảy ngày, không bump liên tục hay DM người không yêu cầu. Chọn tối đa ba cuộc phỏng vấn đầu tiên từ người đủ chuẩn. Nếu không có phản hồi đủ chuẩn, thử đối tác cộng đồng khác; chưa mua quảng cáo.

## 6. Nguồn chính thức

1. TikTok Shop Academy, `Tổng hợp kênh thông tin cho Nhà bán hàng TikTok Shop`, cập nhật 03/08/2026: https://seller-vn.tiktok.com/university/essay?knowledge_id=915288233838356
2. TikTok Shop Academy, `Gia nhập TikTokHood`, cập nhật 21/10/2024; yêu cầu Mã Cửa Hàng và câu hỏi quản trị viên: https://seller-vn.tiktok.com/university/essay?knowledge_id=10019667
3. TikTok Shop Academy, `Ra mắt Đại sứ Nhà bán hàng 2026`, cập nhật 06/11/2026: https://seller-vn.tiktok.com/university/essay?knowledge_id=3817614285063956

Các trang xác nhận kênh/điều kiện công khai; chúng không cấp quyền đăng bài trong cộng đồng và không chứng minh seller đã quan tâm nghiên cứu.

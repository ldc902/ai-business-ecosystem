# Hướng dẫn phỏng vấn — Quy trình đối soát order-to-cash đa kênh tại Việt Nam

**Mục tiêu:** tìm hiểu cách người bán và đội ngũ kế toán thực tế đối chiếu đơn hàng, hóa đơn, giao nhận/3PL, COD, quyết toán sàn, ngân hàng và sổ kế toán. Đây là nghiên cứu quy trình, không phải buổi bán hàng. Không mặc định người tham gia đang bị thất thoát tiền hoặc cần một công cụ mới.

## 1. Ai phù hợp để phỏng vấn?

Ưu tiên người trong 90 ngày gần nhất đã trực tiếp thực hiện, giám sát hoặc phê duyệt một phần quy trình đối soát:

- Chủ shop hoặc trưởng bộ phận tài chính của shop bán trên từ hai kênh trở lên.
- Kế toán thương mại điện tử / kế toán công nợ / nhân sự finance phụ trách order-to-cash.
- Đơn vị dịch vụ kế toán hoặc vận hành thương mại điện tử thực hiện đối soát cho nhiều shop.
- Quản lý vận hành/tài chính chịu trách nhiệm kết nối marketplace, kho/3PL, COD và ngân hàng.

Không tính người chỉ nghe kể về quy trình mà không có trải nghiệm gần đây. Cần phân biệt marketplace-only với mô hình có thêm website, kho/OMS/WMS, 3PL hoặc COD.

## 2. Lời mở đầu

> Mình đang tìm hiểu quy trình đối soát doanh thu và dòng tiền của các shop bán hàng qua sàn và các kênh khác. Mình muốn hiểu lần gần nhất anh/chị thực hiện quy trình này: dữ liệu đi từ đâu đến đâu, những bước nào làm thủ công, mất bao lâu và công cụ hiện tại giải quyết được phần nào. Đây là buổi nghiên cứu, không mặc định shop có sai lệch và chưa phải lời chào bán. Vui lòng không chia sẻ file thật, thông tin người mua, tài khoản ngân hàng, mật khẩu hay OTP. Anh/chị có thể bỏ qua bất kỳ câu hỏi nào.

Xin phép ghi chú. Chỉ ghi âm nếu người tham gia đồng ý rõ ràng. Không thu thập tên shop, tên cá nhân hoặc dữ liệu giao dịch trong tracker.

## 3. Câu hỏi sàng lọc

1. Trong 90 ngày qua, anh/chị có trực tiếp làm hoặc chịu trách nhiệm đối soát đơn hàng, hóa đơn, COD, tiền quyết toán sàn hay sao kê ngân hàng không?
2. Shop/đơn vị đang xử lý một kênh hay nhiều kênh? Có dùng kho, OMS/WMS, đơn vị giao hàng/3PL hoặc COD không?
3. Anh/chị là người trực tiếp thao tác, người quản lý, người phê duyệt ngân sách hay chỉ là người tham khảo?

Chỉ tiếp tục như một cuộc phỏng vấn đủ điều kiện khi người tham gia mô tả được một quy trình đã thực hiện gần đây.

## 4. Mười hai câu hỏi khám phá trung lập

1. **Lần gần nhất:** Anh/chị kể lại lần gần nhất chốt/đối soát một kỳ được không? Kỳ nào, ai tham gia, kết quả cuối cùng được lưu ở đâu?
2. **Nguồn dữ liệu:** Trong lần đó đã mở những hệ thống hoặc báo cáo nào? Ví dụ marketplace, hóa đơn điện tử, kho/OMS/WMS, 3PL/COD, ngân hàng/cổng thanh toán và phần mềm kế toán. Hãy nêu đúng các nguồn thực sự được dùng.
3. **Luồng dữ liệu:** Anh/chị bắt đầu từ nguồn nào rồi đối chiếu sang nguồn nào? Có bước nào phải xuất Excel/CSV, đổi mẫu cột, copy/paste hoặc nhập tay?
4. **Khối lượng và nhịp:** Quy trình làm hàng ngày, hàng tuần hay cuối tháng? Khoảng bao nhiêu đơn/giao dịch/kỳ và bao nhiêu kênh/đơn vị vận chuyển?
5. **Thời gian:** Lần gần nhất mất bao lâu cho chuẩn bị file, ghép giao dịch, xử lý ngoại lệ và lập báo cáo? Phần nào tốn công nhất?
6. **Ngoại lệ thực tế:** Trong ba kỳ gần nhất có trường hợp cụ thể nào khó xử lý như hủy sau khi giao, hoàn/đổi, giao thất bại, COD chưa về, phí/chiết khấu/voucher, lệch ngày quyết toán, thiếu hóa đơn hoặc ngân hàng ghi nhận khác kỳ không?
7. **Cách giải quyết:** Với ngoại lệ gần nhất, ai tra cứu, tra ở hệ thống nào, cần bao nhiêu bước và mất bao lâu để đóng lại?
8. **Hậu quả:** Khi không giải thích được chênh lệch, hệ quả thực tế là gì? Có đo được số giờ, thời gian chờ tiền, công nợ treo, chậm khóa sổ hay chi phí dịch vụ không?
9. **Công cụ đang dùng:** Công cụ hoặc nhà cung cấp hiện tại đã giải quyết phần nào tự động? Có tính năng nào đã trả tiền nhưng không dùng, hoặc vẫn phải xử lý ngoài hệ thống?
10. **Chất lượng đối chiếu:** Khóa ghép nào đáng tin nhất: mã đơn, mã vận đơn, mã settlement, mã giao dịch ngân hàng, hóa đơn, mã COD hay tổ hợp khác? Có trường hợp một khoản tiền gộp nhiều đơn hoặc một đơn phát sinh nhiều khoản không?
11. **Hành vi mua:** Lần gần nhất đơn vị trả tiền cho phần mềm, kế toán thuê ngoài hoặc dịch vụ đối soát là khi nào? Ai đề xuất, ai phê duyệt, ngân sách lấy từ đâu và kết quả thực tế ra sao?
12. **Bước tiếp theo:** Nếu có một vấn đề lặp lại cần xử lý, ai có quyền phê duyệt một thử nghiệm nhỏ? Họ cần bằng chứng, điều khoản dữ liệu, kết quả và ngân sách nào trước khi quyết định?

Câu hỏi đào sâu: “Lần gần nhất cụ thể là khi nào?”, “Anh/chị đã mở báo cáo nào?”, “Bước sau đó là gì?”, “Có đo thời gian/khối lượng thực tế không?”. Tránh hỏi dẫn dắt như “Anh/chị có muốn AI tự động đối soát không?” hoặc gợi ý trước rằng nền tảng đã tính sai phí.

## 5. Vẽ bản đồ nguồn dữ liệu, không thu thập dữ liệu thật

Sau khi người tham gia kể quy trình, vẽ bảng chỉ bằng tên loại hệ thống và trường dữ liệu tổng quát:

| Bước | Nguồn → đích | Khóa ghép đang dùng | Ngoại lệ phải xử lý |
|---|---|---|---|
| Đơn hàng | Marketplace → OMS/kho | Mã đơn / mã sản phẩm | Hủy, thay đổi đơn |
| Giao hàng | OMS/kho → 3PL | Mã vận đơn / mã đơn | Giao thất bại, hoàn |
| COD | 3PL → ngân hàng | Mã lô COD / mã giao dịch | Thiếu, chậm, gộp nhiều đơn |
| Quyết toán | Marketplace → ngân hàng | Mã settlement / kỳ / tham chiếu | Phí, voucher, refund, điều chỉnh |
| Hóa đơn/kế toán | Đơn hàng & thanh toán → kế toán | Mã hóa đơn / mã đơn | Sai kỳ, hủy/điều chỉnh |

Bảng chỉ là ví dụ để hỗ trợ hỏi, không phải khẳng định mọi shop có đúng các bước này. Ghi lại đường đi thực tế của từng người. Có thể hỏi tên cột đã được làm sạch hoặc một schema giả lập; không chụp màn hình, không nhận bản export, không ghi mã đơn hay giá trị giao dịch thật.

## 6. Phân biệt bằng chứng

- **Sự kiện quy trình quan sát/nhớ được:** người tham gia mô tả một kỳ gần đây, nguồn thật, bước đã làm hoặc công cụ thực sự dùng.
- **Ước lượng có định lượng:** số đơn, số giờ, số kỳ, tần suất lỗi; ghi rõ là ước lượng.
- **Ý kiến:** mong muốn, tính năng ưa thích, giả định “sẽ dùng”.
- **Tín hiệu mua:** người có quyền quyết định yêu cầu phạm vi/đề xuất cụ thể, thống nhất bước tiếp theo có ngân sách hoặc chấp thuận pilot có trả phí. Lời khen hay yêu cầu thử miễn phí không phải cam kết mua.

Ghi participant code như E01, E02. Không ghi họ tên, shop ID, đường dẫn tài khoản, tên người mua, điện thoại, email, địa chỉ, mã đơn, mã vận đơn, số tài khoản, file hoặc exact total.

## 7. Ngưỡng ra quyết định sau 10 cuộc phỏng vấn

Các ngưỡng này là quy tắc nội bộ để tránh tự thuyết phục bằng vài phản hồi tích cực, không phải thống kê đại diện thị trường:

- Hoàn thành 10 cuộc phỏng vấn đủ điều kiện tại ít nhất 8 tổ chức độc lập.
- Ít nhất 4 người mô tả độc lập cùng một điểm nghẽn lặp lại giữa các hệ thống.
- Ít nhất 3 người trong số đó ước lượng được tần suất và thời gian/chi phí/hậu quả gần đây.
- Ít nhất 3 tổ chức mô tả được schema tương thích bằng tên cột đã làm sạch hoặc dữ liệu tổng hợp.
- Ít nhất một người có quyền mua ký phạm vi pilot cụ thể hoặc cấp kinh phí thực tế.
- Có quy trình ủy quyền, bảo mật, xử lý cục bộ, lưu giữ/xóa dữ liệu và con người rà soát rõ ràng.

Nếu phần mềm kế toán, báo cáo marketplace, bảng tính hoặc đơn vị thuê ngoài hiện tại giải quyết đủ tốt, hãy dừng/pivot. Không phát triển tích hợp hay engine chung chỉ vì các nguồn dữ liệu khác nhau.

## 8. Kết thúc

> Cảm ơn anh/chị. Mình sẽ chỉ ghi nhận quy trình ở mức không định danh. Mình không cần file thật hoặc quyền truy cập hệ thống. Nếu sau nghiên cứu có một thử nghiệm cụ thể, mình chỉ liên hệ lại khi anh/chị đồng ý và sẽ thống nhất rõ phạm vi, dữ liệu, bảo mật và phí trước khi nhận bất kỳ file nào.

**Không tự động gửi tin nhắn tiếp theo.** Chỉ follow-up nếu người tham gia đồng ý được liên hệ lại và kênh liên hệ cho phép.

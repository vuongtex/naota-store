# Gói `naota.crm`: Quản lý khách hàng (CRM)

Gói này biến **trang Hội thoại** của NAOTA thành một sổ khách hàng. Lõi Naota đã tự gom tin của
khách từ bot Telegram, bot Zalo và Zalo cá nhân về một chỗ. Cài gói xong, bạn hỏi Naota bằng lời là
biết: ai đang chờ trả lời, khách đó là ai, đã hỏi gì. Bạn cũng gắn tag, ghi chú, xem số liệu và xuất
ra Excel được.

Gói cần **NAOTA 1.0.0 trở lên**. Nếu Naota cũ hơn, gói sẽ bị tắt ngay khi cài và có ghi lý do.

## Gói gồm những gì

| Loại | Tên | Làm gì |
|---|---|---|
| Plugin | `crm` | 8 tool `crm_*`, dùng được với mọi bộ não (xem bảng dưới) |
| Kỹ năng | `cham-soc-khach-hang` | Cách xem hộp thư, gắn tag, xuất CSV, và dữ liệu còn thiếu gì |
| Trợ lý | `cs-cham-soc-khach` | Người chăm sóc khách: tìm khách đang chờ, viết sẵn câu trả lời để bạn duyệt |
| Quy trình | `ra-soat-khach-hang-ngay` | Chạy buổi sáng hoặc buổi chiều: khách chờ, khách mới, tag, câu trả lời gợi ý |

## 8 tool

| Tool | Quyền | Làm gì |
|---|---|---|
| `crm_khach_hang` | chỉ đọc | Danh sách khách, lọc theo kênh, tag, chữ hoặc số ngày |
| `crm_ho_so_khach` | chỉ đọc | Hồ sơ một khách kèm mọi cuộc hội thoại và tin mới nhất |
| `crm_hoi_thoai` | chỉ đọc | Danh sách hội thoại, hoặc toàn bộ tin của một hội thoại |
| `crm_tim_tin` | chỉ đọc | Tìm một chữ trong mọi tin nhắn |
| `crm_cho_tra_loi` | chỉ đọc | Hội thoại mà khách nói câu cuối và đã quá N giờ chưa ai đáp |
| `crm_thong_ke` | chỉ đọc | Tổng số, hôm nay, chưa đọc, theo kênh, khách mới mỗi ngày, số khách mỗi tag |
| `crm_gan_tag` | ghi nhẹ | Thêm hoặc bỏ tag, ghi chú cho khách (chỉ lưu trong Naota) |
| `crm_xuat_csv` | ghi nhẹ | Xuất danh sách khách vào thư mục `exports/` của brain, mở bằng Excel |

Không tool nào gửi tin hay kết nối ra bên ngoài. Muốn trả lời khách thì vẫn dùng tool của kênh
(`zalo_send_message`, bot Telegram) hoặc app trên điện thoại.

## Hỏi trong chat thế nào

- "Có khách nào chờ hơn 2 tiếng mà chưa ai trả lời không?"
- "Chị Lan bên Zalo hỏi gì rồi, tóm tắt giúp anh."
- "Gắn tag VIP cho chị Lan, ghi chú là chị thích màu be."
- "Tuần này có mấy khách mới, kênh nào đông nhất?"
- "Xuất danh sách khách đã hỏi giá ra Excel."

## Những điều cần biết

- Hộp thư chỉ có tin **từ lúc bot hoặc Zalo được nối vào Naota**. Tin cũ hơn thì không có.
- **Zalo cá nhân chỉ được ghi khi bạn bật** ở mục Kênh của trang Hội thoại. Tin bạn tự trả lời bằng
  app trên điện thoại có khi không vào hộp thư. Vì vậy "chờ trả lời" ở kênh này là để bạn xem lại,
  chưa chắc khách bị bỏ sót.
- Với ảnh, file, tin thoại, hộp thư chỉ giữ loại tin và tên hoặc đường dẫn. Bản thân file nằm trong
  inbox của brain và sẽ bị xóa khi hết hạn lưu.

## Sau khi cài

Trợ lý, kỹ năng và quy trình được chép vào **brain đang mở lúc bạn bấm Cài**. Trợ lý để
`model: ""`, tức là chạy bằng mô hình mặc định của bộ não đang dùng. Muốn mỗi sáng tự rà khách, vào
trang Việc định kỳ tạo một Nhắc hẹn trỏ vào quy trình `ra-soat-khach-hang-ngay`, rồi chọn nơi nhận
báo cáo (Telegram của bạn hoặc khung chat trên trang quản lý).

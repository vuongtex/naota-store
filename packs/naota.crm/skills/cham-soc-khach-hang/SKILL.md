---
name: Chăm sóc khách hàng đa kênh
description: "Dùng tool crm_* xem hộp thư khách Telegram, Zalo Bot, Zalo cá nhân: ai chờ trả lời, hồ sơ, tag, ghi chú, số liệu, xuất CSV."
description_en: "Handle the multi-channel customer inbox with the crm_* tools: who is waiting, profiles, tags, notes, numbers, CSV export."
group: Bán hàng
---

# Chăm sóc khách hàng đa kênh

## Khi nào dùng

Người dùng hỏi kiểu như: "hôm nay còn khách nào chưa được trả lời", "khách A hỏi gì rồi",
"gắn tag VIP cho chị Lan", "tuần này có mấy khách mới", "xuất danh sách khách đã hỏi giá ra
Excel", "có khách nào đòi trả tiền không", "tóm tắt cuộc nói chuyện với anh Nam".

Skill này không dùng để GỬI tin. Các tool `crm_*` chỉ đọc, gắn tag và ghi chú. Khi người dùng
bảo gửi thì mới dùng tool của kênh (`zalo_send_message`, bot Telegram).

## Dữ liệu lấy từ đâu, thiếu gì

Hộp thư của Naota (trang **Hội thoại** ở thanh bên) gom tin từ ba chỗ: khách nhắn bot Telegram,
khách nhắn bot Zalo, và tin gửi tới tài khoản Zalo cá nhân đã nối vào Naota.

Trước khi kết luận điều gì, nhớ ba điểm:

- **Chỉ có tin từ ngày Naota bắt đầu nhận.** Tin cũ hơn thì không có.
- **Zalo cá nhân chỉ được ghi khi chủ bật** (mục Kênh ở trang Hội thoại). Tin chủ tự trả lời bằng
  app trên điện thoại có khi không vào hộp thư. Vì thế hội thoại Zalo cá nhân đang "chờ trả lời"
  có thể đã được trả lời. Hãy nói rõ điều này, đừng nói là "khách bị bỏ quên".
- **Ảnh, file, tin nhắn thoại chỉ lưu loại tin và tên hoặc đường dẫn**, không lưu nội dung bên trong.
  Muốn xem thì mở file trong inbox của brain, hoặc mở link `url` nếu có.

## Làm từng việc thế nào

**Tìm khách đang chờ (nên làm mỗi sáng và mỗi chiều)**
1. Gọi `crm_cho_tra_loi` với `gio` = 2, hoặc số giờ người dùng muốn.
2. Đọc `tin_cuoi` của từng hội thoại. Việc cần người thật lo (hỏi giá sỉ, khiếu nại, đòi trả tiền)
   thì đưa lên đầu.
3. Báo bằng danh sách ngắn: tên khách, kênh, đã chờ bao lâu, khách hỏi gì. Có thể kèm câu trả lời
   gợi ý nếu người dùng muốn, nhưng KHÔNG tự gửi.

**Xem hồ sơ một khách**
1. Gọi `crm_ho_so_khach` với `q` là tên khách. Nếu nhiều người trùng tên, tool trả về một danh sách:
   hỏi lại người dùng muốn xem ai, đừng tự chọn.
2. Tóm tắt: khách đã hỏi gì, shop đã trả lời gì, việc gì còn dở, tag và ghi chú đang có.

**Gắn tag và ghi chú**
- Gọi `crm_gan_tag` kèm `khach_id`. Tag nên ngắn, viết hoa chữ đầu. Dùng lại tag đã có (xem mục
  `tag` trong `crm_thong_ke`) thay vì đặt tag mới gần giống. Tag gợi ý: `Quan tâm`, `Đã hỏi giá`,
  `Đã mua`, `VIP`, `Khiếu nại`, `Cần gọi lại`.
- Ghi chú dành cho điều tool không tự biết: khách thích màu gì, hẹn gọi lúc nào, vì sao chưa mua.

**Số liệu và xuất file**
- `crm_thong_ke` cho số của hôm nay, của tuần, theo từng kênh, và khách mới theo từng ngày. Nếu
  người dùng hỏi tăng hay giảm thì so với tuần trước.
- `crm_xuat_csv` lưu file vào `exports/` của brain. Chèn link `[tên file](exports/...)` vào câu
  trả lời để người dùng bấm tải.

## Lỗi thường gặp

- Tool báo `ERROR: ... cần NAOTA 1.0.0`: Naota chưa có hộp thư khách. Bảo người dùng cập nhật Naota
  (mục Cập nhật ở thanh bên).
- Đã có bot mà hộp thư vẫn trống: bot chưa được BẬT ở trang Chatbot, hoặc chưa có khách nào nhắn từ
  lúc bật. Với Zalo cá nhân thì xem công tắc Ghi hội thoại ở mục Kênh của trang Hội thoại.

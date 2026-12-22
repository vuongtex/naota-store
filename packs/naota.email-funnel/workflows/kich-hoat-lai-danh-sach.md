---
type: workflow
name: Kích hoạt lại danh sách nguội
slug: kich-hoat-lai-danh-sach
group: Marketing
description: Viết chuỗi email gọi lại người lâu rồi không mở thư, và dọn danh sách một cách lịch sự.
status: active
steps:
- agent: em-chien-luoc-pheu
  task: |
    Danh sách đã nguội: {{input}}

    Đoán xem vì sao họ không mở thư nữa. Có ba khả năng hay gặp: nội dung không còn hợp với họ, gửi dày quá, hoặc họ đã giải quyết xong vấn đề. Với mỗi khả năng, nói cách thử bằng một email.
- agent: em-viet-email
  task: |
    Phân tích danh sách:

    {{prev}}

    Viết chuỗi 4 email gọi người đọc quay lại. Thư cuối là lời tạm biệt tử tế, để ai muốn rời đi thì rời dễ dàng. Danh sách nhỏ mà người ta chịu mở vẫn tốt hơn danh sách lớn mà không ai đọc.
  verify_agent: em-kiem-chung
  max_retries: 2
updated: '2026-12-22'
---

Chuỗi email kéo lại những người đã lâu không mở thư. Ai không muốn nhận nữa thì được rời đi nhẹ nhàng.

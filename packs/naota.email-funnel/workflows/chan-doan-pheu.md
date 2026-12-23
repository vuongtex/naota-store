---
type: workflow
name: "Chẩn đoán phễu đang rò"
slug: chan-doan-pheu
group: Bán hàng
description: Đếm khách ở từng chặng từ lúc thấy quà tới lúc trả tiền, rồi chọn chỗ nên sửa đầu tiên.
status: active
updated: "2026-12-23"
steps:
  - agent: em-chien-luoc-pheu
    task: |
      Chủ shop thấy có người quan tâm mà ít người mua. Thứ họ đưa: {{input}}

      Lúc này chỉ dựng lại con đường khách đi và ghi điều có thật, chưa phán đoán. Mỗi chặng ghi: khách thấy gì, bao nhiêu người vào, bao nhiêu người đi tiếp, trong khoảng ngày nào, số lấy từ đâu.
      Mở được trang hoặc đọc được thư thì ghi điều đã thấy, trích đúng chữ. Chặng không có số thì ghi chưa đo. Có số kỳ trước thì để cạnh.
  - agent: em-chien-luoc-pheu
    task: |
      Chủ shop hỏi và đưa số như sau: {{input}}

      Con đường khách đi, bước trước đã dựng:
      {{prev}}

      Dò số người của từng chặng với số chủ shop đưa; khác nhau thì dùng số của chủ shop.

      Giờ mới chẩn đoán. Nói ngay ở đầu: nghi chỗ nào làm mất khách nhất và chắc tới đâu. Đưa bảng các chặng có số người và phần tính được.
      Với chỗ nghi, đưa bằng chứng, một cách hiểu khác cũng có thể đúng, và một phép thử nhỏ để biết cách nào đúng. Chọn một việc sửa trước, tối đa hai việc để sau.
      Chỉ so với kỳ trước của shop. Số chưa đủ để kết luận thì nói chưa đủ và chỉ cách đếm chặng còn thiếu.
    verify_agent: em-kiem-chung
    max_retries: 2
---
Gõ vào: số người xem trang, số người để lại email, số người bấm link, số người mua, trong cùng một khoảng ngày. Có link trang và vài bức thư thì gửi kèm.

Mới có hai con số vẫn chạy được. Kết quả sẽ chỉ rõ cần đếm thêm gì.

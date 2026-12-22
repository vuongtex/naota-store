---
type: workflow
name: Chăm khách sau mua
slug: cham-khach-sau-mua
group: Bán hàng
description: Dẫn khách mới mua tới kết quả đầu tiên, rồi xin lời nhận xét dùng được.
status: active
steps:
- agent: bh-cham-khach
  task: |
    Sản phẩm: {{input}}

    Soạn chuỗi chăm khách sau khi mua. Trước hết tìm kết quả đầu tiên khách đạt được trong 24 giờ. Sau đó kê những chỗ khách hay bị kẹt. Cuối cùng viết chuỗi tin nhắn, tin nào cũng có giờ gửi.
- agent: bh-cham-khach
  task: |
    Chuỗi chăm khách hiện có:

    {{prev}}

    Viết thêm phần xin lời nhận xét. Chỉ gửi khi khách đã có kết quả thật. Hỏi bằng câu đo được, đừng hỏi chung chung. Ghi cả cách làm khi khách không trả lời.
  verify_agent: bh-kiem-chung
  max_retries: 1
updated: '2026-12-22'
---

Chuỗi tin giúp khách mới mua có kết quả sớm, sau đó mới xin lời nhận xét để dùng được.

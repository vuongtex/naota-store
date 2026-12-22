---
type: workflow
name: Chuỗi email sau tài liệu miễn phí
slug: chuoi-email-sau-lead-magnet
group: Marketing
description: Từ quà miễn phí và sản phẩm trả phí, viết chuỗi email nuôi khách, có soát phần được phép tặng.
status: active
steps:
- agent: em-chien-luoc-pheu
  task: |
    Quà miễn phí và sản phẩm trả phí: {{input}}

    Vẽ đường đi từ món quà miễn phí tới sản phẩm trả phí.
- agent: em-viet-email
  task: |
    Đường đi đã vẽ:

    {{prev}}

    Viết chuỗi email theo đường đi này, mỗi lý do chưa mua thành một thư. Thư đầu gửi ngay khi khách nhận quà. Các thư sau giãn dần ra. Thư nào cũng ghi ngày gửi.
  verify_agent: em-kiem-chung
  max_retries: 2
updated: '2026-12-22'
---

Viết chuỗi email gửi sau khi khách nhận quà miễn phí, dẫn dần tới sản phẩm trả phí. Bước cuối soát xem có tặng quá tay không.

---
type: workflow
name: Chẩn đoán phễu đang rò
slug: chan-doan-pheu
group: Marketing
description: Đọc số liệu từng khâu của phễu, tìm khâu mất khách nhiều nhất và việc nên sửa trước.
status: active
steps:
- agent: em-chien-luoc-pheu
  task: |
    Số liệu phễu: {{input}}

    Tính phần trăm khách đi tiếp ở mỗi khâu, rồi so với mức thường gặp của kiểu phễu này. Chỉ ra khâu lọt khách nặng nhất, và ước tính sửa xong thì có thêm bao nhiêu khách. Khâu nào chưa có số thì nói rõ cần đo gì trước, đừng đoán.
  verify_agent: em-kiem-chung
  max_retries: 2
updated: '2026-12-22'
---

Xem số của từng khâu trong phễu, tìm ra khâu đang làm mất khách nhiều nhất và nên sửa gì trước.

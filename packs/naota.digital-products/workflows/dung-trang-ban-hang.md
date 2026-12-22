---
type: workflow
name: Dựng trang bán hàng
slug: dung-trang-ban-hang
group: Bán hàng
description: Từ sản phẩm dựng lời chào bán, rồi viết trang bán hàng, có bước soát lời hứa quá tay.
status: active
steps:
- agent: bh-chien-luoc-offer
  task: |
    Sản phẩm: {{input}}

    Dựng lời chào bán đủ sáu phần: điểm A, điểm B, con đường, vì sao tin, rào cản, giá.
- agent: bh-viet-ban-hang
  task: |
    Lời chào bán đã dựng:

    {{prev}}

    Viết thành một trang bán hàng hoàn chỉnh. Chỗ nào cần bằng chứng thật mà chưa có thì để trống, ghi chú trong ngoặc vuông. Không được bịa.
  verify_agent: bh-kiem-chung
  max_retries: 2
updated: '2026-12-22'
---

Từ một sản phẩm, dựng lời chào bán rồi viết trang bán hàng. Bước cuối soát kỹ xem có hứa quá tay không.

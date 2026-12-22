---
type: workflow
name: Từ kỹ năng ra sản phẩm số
slug: y-tuong-thanh-san-pham-so
group: Bán hàng
description: Từ những việc bạn đã làm giỏi, tìm ra một sản phẩm số bán được và gói thành lời chào hoàn chỉnh.
status: active
steps:
- agent: bh-chien-luoc-offer
  task: |
    Người này đang có: {{input}}

    Từ những thứ đó, đề xuất 3 hướng sản phẩm số. Mỗi hướng nói: bán cho ai, giải quyết việc gì, vì sao người này đủ sức bán. Chấm điểm từng hướng theo hai thước đo: dễ làm tới đâu, và khách sẵn lòng trả tiền tới đâu. Cuối cùng chọn một hướng và nói lý do.
- agent: bh-chien-luoc-offer
  task: |
    Hướng đã chọn:

    {{prev}}

    Gói hướng này thành lời chào hoàn chỉnh, đủ sáu phần: điểm A, điểm B, con đường, vì sao tin, rào cản, giá.
  verify_agent: bh-kiem-chung
  max_retries: 2
updated: '2026-12-22'
---

Bắt đầu từ kỹ năng bạn đang có, kết thúc bằng một sản phẩm số và lời chào bán đủ sáu phần.

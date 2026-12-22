---
type: workflow
name: Săn ngân sách lãng phí
slug: san-ngan-sach-lang-phi
group: Marketing
description: Tìm nhóm quảng cáo tiêu tiền mà không ra đơn, ước tính mỗi tháng cứu lại được bao nhiêu.
status: active
steps:
- agent: qc-phan-tich-so-lieu
  task: |
    Kỳ cần xem: {{input}}

    Kê ra mọi nhóm quảng cáo đang chạy trong kỳ. Mỗi nhóm ghi tiền đã tiêu, số đơn và tiền cho mỗi đơn. Xếp nhóm tiêu nhiều nhất lên đầu. Nhóm nào tiêu tiền mà chưa có đơn nào thì đánh dấu rõ.
- agent: qc-phan-tich-quang-cao
  task: |
    Đây là danh sách nhóm quảng cáo:

    {{prev}}

    Chỉ ra nhóm nên tắt hoặc nên giảm tiền. Mỗi nhóm nói ba điều: vì sao, mỗi tháng tiết kiệm được bao nhiêu, và nếu tắt nhầm thì mất gì. Nhóm cứu được nhiều tiền nhất đứng đầu.
  verify_agent: qc-kiem-chung
  max_retries: 2
updated: '2026-12-22'
---

Lọc ra những nhóm quảng cáo đang tốn tiền mà không mang về đơn, rồi ước tính số tiền cứu lại được mỗi tháng.

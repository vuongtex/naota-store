---
type: workflow
name: Báo cáo quảng cáo tuần
slug: bao-cao-quang-cao-tuan
group: Marketing
description: Lấy số quảng cáo của tuần, viết báo cáo kèm việc nên làm, rồi cho người soát độc lập kiểm lại.
status: active
steps:
- agent: qc-phan-tich-so-lieu
  task: |
    Kỳ cần xem: {{input}}

    Với từng chiến dịch, lấy tiền đã tiêu, lượt hiển thị, lượt bấm, số đơn và doanh thu. Đặt cạnh số của kỳ ngay trước đó. Nguồn nào chưa lấy được thì ghi là thiếu. Trả về bảng số và ba dòng nhận xét.
- agent: qc-phan-tich-quang-cao
  task: |
    Đây là bảng số của tuần:

    {{prev}}

    Viết báo cáo tuần cho chủ shop. Phần đầu: chỗ đang mất tiền. Phần giữa: chỗ đang tốt, có nên dồn thêm tiền không. Phần cuối: 3-5 việc làm ngay trong tuần tới, việc nào cũng có con số đi kèm.
  verify_agent: qc-kiem-chung
  max_retries: 2
updated: '2026-12-22'
---

Mỗi tuần một lần: gom số quảng cáo, viết báo cáo dễ đọc cho chủ shop, kèm danh sách việc nên làm. Bước cuối có người soát độc lập.

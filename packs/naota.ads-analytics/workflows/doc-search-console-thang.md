---
type: workflow
name: Đọc Search Console hàng tháng
slug: doc-search-console-thang
group: Marketing
description: Đọc số Google Search Console của tháng, ra danh sách trang và từ khoá nên làm tiếp.
status: active
steps:
- agent: qc-phan-tich-so-lieu
  task: |
    Kỳ cần xem: {{input}}

    Từ Google Search Console, lấy các trang và các từ khoá đứng đầu. Mỗi dòng có lượt hiển thị, lượt bấm, tỉ lệ bấm và vị trí trung bình, đặt cạnh số của kỳ trước.
- agent: qc-phan-tich-quang-cao
  task: |
    Đây là số Search Console của kỳ:

    {{prev}}

    Chia việc nên làm thành ba nhóm. Một: trang được thấy nhiều mà ít người bấm, nên sửa tiêu đề và đoạn mô tả. Hai: từ khoá đang ở vị trí 8-20, đẩy lên trang đầu dễ hơn viết bài mới. Ba: trang tụt so với kỳ trước. Mục nào cũng kèm một việc cụ thể.
  verify_agent: qc-kiem-chung
  max_retries: 2
updated: '2026-12-22'
---

Mỗi tháng đọc số Google Search Console một lần, rồi chọn ra trang và từ khoá đáng đầu tư tiếp.

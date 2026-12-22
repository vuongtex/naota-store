---
type: workflow
name: Lịch nội dung một tháng
slug: lich-noi-dung-thang
group: Nội dung
description: Từ chủ đề và sản phẩm đang bán, lên lịch đăng một tháng, xen bài bán với bài cho giá trị.
status: active
steps:
- agent: nd-goc-nhin
  task: |
    Chủ đề và sản phẩm: {{input}}

    Lên khung nội dung cho một tháng, chia theo tuần, mỗi tuần một chủ đề lớn. Trong mỗi tuần có 5 bài: 3 bài cho người đọc kiến thức hữu ích, 1 bài kể chuyện, 1 bài bán hàng. Mỗi bài ghi tiêu đề nháp, ai đọc, đọc xong được gì, vào bài bằng cách nào.
- agent: nd-bien-tap
  task: |
    Lịch nội dung cần soát:

    {{prev}}

    Xem ba điều: có bài nào trùng ý nhau, bài bán có dày quá không, tuần nào yếu nhất. Chỗ nào có vấn đề thì đề nghị sửa cụ thể.
  verify_agent: nd-kiem-chung
  max_retries: 1
updated: '2026-12-22'
---

Lên lịch đăng bài cho cả tháng. Bài bán hàng được xen giữa những bài mang lại giá trị cho người đọc.

---
type: workflow
name: "Đọc Search Console hàng tháng"
slug: doc-search-console-thang
group: Website
description: Đọc số Google Search Console, cho biết khách tìm gì để tới website và nên sửa trang nào.
status: active
updated: "2026-12-23"
steps:
  - agent: qc-phan-tich-so-lieu
    task: |
      Lấy số Google Search Console theo yêu cầu này: {{input}}

      Không nói tháng thì lấy tháng trọn gần nhất và tháng liền trước. Cần có tổng số lần hiện, lần bấm, tỉ lệ bấm, vị trí trung bình; các từ khách gõ; các trang được bấm.
      Đánh dấu từ nào chứa tên shop. Ghi tên website, khoảng ngày, bộ lọc đang bật và những gì chủ shop quan tâm.
      Không có tháng trước hay thiếu bảng nào thì ghi thiếu. Giữ nguyên số gốc để bước sau dùng.
  - agent: qc-phan-tich-so-lieu
    task: |
      Viết bản đọc hằng tháng về website cho một chủ shop không rành kỹ thuật.

      Nguyên văn yêu cầu của chủ shop: {{input}}

      Bảng số đã lấy:
      {{prev}}

      Tên website, tháng hay số nào trái với nguyên văn thì theo nguyên văn.

      Trả lời lần lượt: người từ Google tới nhiều hơn hay ít hơn, họ đang tìm gì, trang nào kéo khách, trang nào hay hiện ra mà ít người bấm.
      Rồi chọn tối đa bốn việc cho website, việc đáng làm trước đứng trước. Mỗi việc chỉ đúng trang hoặc đúng từ khóa, số nào khiến bạn chọn nó, và sửa cụ thể gì. Trang chưa mở xem được thì ghi là cần xem trang rồi mới sửa.
      Không hứa thứ hạng hay lượng khách sẽ tăng. Tháng này có ngày chưa đủ số thì nói ra.
    verify_agent: qc-kiem-chung
    max_retries: 2
---
Gõ vào: tên website và tháng muốn xem, kèm file xuất hoặc ảnh chụp trang Hiệu suất trong Search Console nếu chưa nối.

Kết quả là gợi ý. Không có gì trên website bị sửa.

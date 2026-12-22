---
type: workflow
name: Báo cáo quảng cáo tuần
slug: bao-cao-quang-cao-tuan
group: Quảng cáo
description: Xem tuần qua quảng cáo tốn bao nhiêu, ra bao nhiêu đơn và tuần tới nên làm gì.
status: active
updated: "2026-12-23"
steps:
  - agent: qc-phan-tich-so-lieu
    task: |
      Chủ shop muốn xem quảng cáo tuần qua. Họ gửi: {{input}}

      Gom số thành một bảng. Không nói ngày nào thì lấy bảy ngày trọn gần nhất và bảy ngày ngay trước đó. Mỗi kênh có tiền chi, tin nhắn hoặc lượt bấm, đơn, doanh thu, trong chừng mực có số.
      Tìm thêm giá bán, giá vốn, các loại phí nếu chủ shop đã đưa hoặc đã lưu. Kênh nào shop có chạy mà không đọc được số thì nêu tên.
      Ghi kèm mọi số gốc bạn dùng và nơi lấy, để bước sau dò lại được.
  - agent: qc-phan-tich-quang-cao
    task: |
      Lời gốc của chủ shop: {{input}}

      Bảng số do bước trước gom:
      {{prev}}

      Bảng khác lời gốc ở số nào thì lấy lời gốc và ghi chú chỗ lệch.

      Viết báo cáo để chủ shop đọc trên điện thoại. Mở đầu bằng hai hoặc ba câu: tuần này tốn bao nhiêu, được gì, khá hơn hay kém hơn tuần trước.
      Sau đó là bảng theo kênh, chuyện đáng chú ý trong tuần, và nhiều nhất ba việc nên làm tuần tới. Mỗi việc có lý do bằng số và ngày xem lại.
      Kênh thiếu số thì gọi tên và nói cần gửi gì để lần sau có. Chỉ khuyên, chủ shop tự bấm trong tài khoản quảng cáo.
    verify_agent: qc-kiem-chung
    max_retries: 2
---
Gõ vào: khoảng ngày cần xem, rồi gửi ảnh chụp hoặc số từ trình quản lý quảng cáo. Kênh đã nối với NAOTA thì chỉ cần nói tên kênh.

Có thêm giá vốn và phí giao hàng thì báo cáo nói được lãi hay lỗ, không chỉ nói số đơn.

---
type: workflow
name: Khoản quảng cáo nào nên dừng?
slug: san-ngan-sach-lang-phi
group: Quảng cáo
description: Đặt tiền từng quảng cáo cạnh số đơn và giá vốn, để chủ shop quyết dừng, sửa hay chờ.
status: active
updated: "2026-12-23"
steps:
  - agent: qc-phan-tich-so-lieu
    task: |
      Tìm mọi khoản tiền quảng cáo trong dữ liệu này: {{input}}

      Chia nhỏ tới mức số cho phép: chiến dịch, nhóm, từng mẫu quảng cáo hoặc từ khóa. Xếp khoản tốn nhiều lên trên.
      Mỗi dòng có: tên đúng như trong tài khoản, đã chạy từ ngày nào tới ngày nào, tiền đã chi, số đơn (hoặc tin nhắn, ghi rõ là loại nào), nguồn số.
      Kèm giá bán, giá vốn, phí của món hàng nếu có. Không có thì ghi là chưa có. Chép lại cả điều chủ shop dặn giữ, ví dụ một quảng cáo họ chủ ý chạy để nhiều người biết tên shop.
      Khoan kết luận nên dừng khoản nào.
  - agent: qc-phan-tich-quang-cao
    task: |
      Chủ shop sắp mở tài khoản quảng cáo để quyết từng khoản. Hãy soạn tờ giấy họ cầm theo lúc đó.

      Họ đã nói: {{input}}

      Danh sách khoản chi đã gom:
      {{prev}}

      Số trong danh sách lệch với lời họ nói thì theo lời họ, và báo chỗ lệch.

      Xếp vào ba nhóm: nên dừng, nên sửa rồi thử lại, chưa đủ số để kết tội. Ở mỗi khoản, viết tên quảng cáo, số tiền đã chi trong kỳ, vì sao xếp vào đó và chủ shop cần kiểm gì trước khi bấm.
      Cộng riêng số tiền của nhóm nên dừng. Đó là tiền đã chi, không được gọi là tiền chắc chắn tiết kiệm được sau này.
      Không có khoản nào đáng dừng thì nói vậy, đừng cố tìm cho có. Chủ shop tự tắt, bạn không động vào tài khoản.
    verify_agent: qc-kiem-chung
    max_retries: 2
---
Gõ vào: số tiền chi và số đơn của từng quảng cáo, dán chữ, ảnh chụp hay file đều được. Nói luôn giá bán và giá vốn của món đang chạy.

Kỳ xem nên đủ dài để có vài đơn. Quảng cáo mới bật hôm qua thường chỉ nằm ở nhóm chưa đủ số.

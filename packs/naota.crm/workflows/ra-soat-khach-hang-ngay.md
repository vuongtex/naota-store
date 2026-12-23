---
type: workflow
name: "Rà soát khách hàng trong ngày"
slug: ra-soat-khach-hang-ngay
status: active
group: Chăm sóc khách
description: Mỗi sáng một trang ngắn, ai cần trả lời trước, câu nháp chép được ngay, khách mới là ai và nhãn nào vừa ghi.
steps:
  - agent: cs-cham-soc-khach
    task: |
      Gạn hộp thư, chưa viết nháp và chưa ghi nhãn ở bước này.
      Chủ dặn riêng cho lần này (để trống là làm như thường): {{input}}

      Lấy hai nhóm người:
      - Đang chờ: crm_cho_tra_loi, giữ ngưỡng giờ mặc định trừ khi chủ dặn khác.
      - Mới tới: crm_khach_hang với ngay=1, giữ những người có lan_dau trong 24 giờ qua. Ai đã nằm trong
        nhóm đang chờ thì không ghi lần hai.

      Bỏ riêng ra những cuộc mà tin cuối chỉ là lời chào kết, cảm ơn hay nhãn dán. Với các cuộc còn lại, đọc
      tin gần đây rồi tự hỏi: để tới trưa thì mất gì? Chọn nhiều nhất 10 cuộc đáng lo nhất để đi tiếp.

      Giao lại cho bước sau, mỗi người một dòng: khach_id, hoi_thoai_id, tên, kênh, riêng hay nhóm, đợi mấy
      giờ, khách cần gì, điều cũ nên nhắc lại, nhãn đang có. Cuối danh sách ghi số cuộc đã bỏ ra, số cuộc
      chưa kịp đọc, và danh sách có bị rút ngắn hay không.
  - agent: cs-cham-soc-khach
    task: |
      Viết trang buổi sáng cho chủ từ danh sách đã gạn dưới đây. Không gửi gì cho khách.
      Chủ dặn riêng cho lần này: {{input}}

      Danh sách đã gạn:
      {{prev}}

      Trước khi viết, ghi nhãn cho khách chat riêng chưa có nhãn nào mà tin nhắn cho thấy rõ việc phải làm
      tiếp. Dùng nhãn shop đang có (xem mục tag của crm_thong_ke); shop chưa có nhãn nào thì đặt nhãn ngắn
      kiểu "chờ báo giá", "chờ giao hàng". Không rõ thì để trống. Không sửa ghi chú, không gỡ nhãn cũ. Nếu
      lần chạy này không được phép ghi thì nêu nhãn nên gắn và đi tiếp.

      Trang gồm, theo đúng thứ tự chủ cần:
      - Một câu mở: hôm nay nên trả lời ai đầu tiên và vì sao.
      - Từng người đang chờ: tên, kênh, đợi bao lâu, chuyện gì, câu nháp. Chỗ cần giá, hàng còn hay ngày
        giao mà chưa có nguồn thì để [chủ điền].
      - Khách mới tới, mỗi người một dòng: họ tìm gì.
      - Nhãn vừa ghi: ai, nhãn gì.
      - Một dòng về phần chưa chắc: cuộc chưa kịp đọc, và khách Zalo cá nhân có thể đã được trả lời trên
        điện thoại.
      Mục nào trống thì bỏ. Không ai chờ và không ai mới thì chỉ cần nói đúng một câu như vậy.
---
Chạy tay khi cần, hoặc hẹn giờ mỗi sáng. Ô nhập có thể để trống, hoặc ghi lời dặn như "chỉ xem Messenger" hay
"lấy cả người mới đợi 30 phút". Quy trình chỉ soạn nháp và ghi nhãn, không nhắn cho khách.

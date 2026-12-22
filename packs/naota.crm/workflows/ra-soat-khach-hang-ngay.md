---
slug: ra-soat-khach-hang-ngay
name: Rà soát khách hàng trong ngày
type: workflow
group: Bán hàng
status: active
description: Xem khách đang chờ trả lời và khách mới trong ngày, gắn tag, rồi gửi bản tóm tắt kèm câu trả lời gợi ý để chủ duyệt.
steps:
- agent: cs-cham-soc-khach
  task: 'Xem lại hộp thư khách của hôm nay. Chủ shop dặn thêm (có thể để trống): {{input}}


    Cần làm đủ ba phần. Một: khách đã chờ trả lời hơn 2 giờ, xếp khách gấp lên trước.
    Hai: khách mới trong hôm nay và họ hỏi gì. Ba: gắn tag cho khách chưa có tag nào.
    Cuối cùng đưa danh sách câu trả lời gợi ý cho từng khách gấp và một dòng tổng số.
    Không gửi tin nào cho khách.'
  max_retries: 1
updated: '2026-12-22'
---

Nên chạy mỗi sáng hoặc mỗi chiều. Bạn nhận được một bản tóm tắt đọc trong khoảng một phút, rồi tự chọn
trả lời khách nào trước. Muốn quy trình tự chạy, vào trang Việc định kỳ tạo một Nhắc hẹn trỏ vào quy
trình này và chọn nơi nhận báo cáo.

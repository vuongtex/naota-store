---
type: workflow
name: Hỏi thăm người lâu rồi không mở thư
slug: kich-hoat-lai-danh-sach
group: Email
description: Viết vài thư cho người từng đồng ý nhận tin mà im lặng lâu, ai không muốn thì cho nghỉ.
status: active
updated: "2026-12-23"
steps:
  - agent: em-chien-luoc-pheu
    task: |
      Có một danh sách email nguội lạnh. Thông tin từ chủ shop: {{input}}

      Trước hết phân rõ ai được gửi: từng đồng ý và chưa hủy. Ai không rõ nguồn hoặc đã hủy thì để ngoài. Nêu cách nhận ra "im lặng" theo dữ liệu shop có; phải tự chọn mốc thời gian thì ghi đó là đề xuất.
      Sau đó tìm một lý do thật để viết lại: shop có gì mới, có gì hữu ích cho họ. Không có tin gì mới thì chọn cách hỏi thẳng họ còn muốn nhận thư không.
      Lên một chuỗi ngắn, có điểm dừng: không phản hồi sau thư cuối thì thôi gửi. Chép lại tên, điện thoại, email, địa chỉ, web của shop, các dữ kiện về hàng, link và những điều chủ shop chưa cho biết.
  - agent: em-viet-email
    task: |
      Viết chuỗi thư nối lại liên lạc với người lâu rồi im lặng.

      Chủ shop kể nguyên văn: {{input}}

      Kế hoạch đã lên:
      {{prev}}

      Kế hoạch trái với lời chủ shop ở đâu thì sửa theo lời chủ shop.

      Đừng trách khách vắng mặt, đừng vờ như hôm qua mới nói chuyện. Nhắc nhẹ vì sao họ có tên trong danh sách. Trong thư đầu, câu "ở lại" và câu "ngừng nhận" đều phải dễ thấy.
      Coi mọi thư ở đây là thư quảng cáo: nhãn [QC] ở đầu tiêu đề, cuối thư có tên và liên hệ của shop, liền sau là quyền từ chối với đủ ba lối web hoặc mạng xã hội, email, điện thoại. Kèm một thư xác nhận không bán hàng cho người từ chối, nói đã nhận lúc nào và ngừng từ lúc nào. Chỉ nêu quà hay ưu đãi khi chủ shop thật sự có.
      Cuối cùng dặn riêng chủ shop: lọc danh sách ra sao, thư nào gửi cho ai, sau thư cuối phải bỏ ai khỏi danh sách, thông tin shop nào còn thiếu, và lưu bằng chứng đồng ý hay từ chối ít nhất một năm. Chỉ soạn, không gửi.
    verify_agent: em-kiem-chung
    max_retries: 2
---
Gõ vào: danh sách có từ đâu, lần gửi gần nhất khi nào, shop đang có gì mới, cùng tên, điện thoại, email, địa chỉ của shop. Đừng dán tên và email của khách, trợ lý không cần tới.

Danh sách mua hoặc xin từ người khác thì việc này không giúp được, vì những người đó chưa đồng ý nhận thư của shop.

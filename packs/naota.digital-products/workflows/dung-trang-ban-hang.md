---
type: workflow
name: "Dựng trang bán hàng"
slug: dung-trang-ban-hang
group: Bán hàng
description: Viết trọn phần chữ cho trang bán một món hàng, dùng đúng thông tin thật chủ shop đưa.
status: active
updated: "2026-12-23"
steps:
  - agent: bh-chien-luoc-offer
    task: |
      Chủ shop cần một trang bán món này: {{input}}

      Gom thông tin cho người viết trang. Trả lời từng câu người mua sẽ hỏi, chỉ dùng điều chủ shop đưa hoặc đã lưu; bên cạnh ghi lấy từ đâu.
      Chép nguyên giá, thứ khách nhận, cách mua, đổi trả, liên hệ, lời khách khen có thật và cách xưng hô. Không có thì ghi "chưa có".
      Chỉ ra điều gì đáng nói nhất với người mua, và lời hứa nào chủ shop đang nói quá tay cần hạ xuống. Không tự đổi giá hay thêm quà.
  - agent: bh-viet-ban-hang
    task: |
      Trang chỉ được nói những điều có trong hai phần dưới đây.

      Chủ shop viết: {{input}}

      Bản thông tin đã sắp xếp:
      {{prev}}

      Giá, thứ khách nhận hay chính sách khác nhau giữa hai phần thì lấy theo chủ shop viết. Lời hứa đã được khuyên hạ xuống thì dùng bản đã hạ.

      Viết chữ cho cả trang, từ dòng đầu tới nút mua cuối, theo thứ tự khách sẽ thắc mắc. Mỗi phần có tiêu đề nhỏ và gợi ý ảnh thật nên đặt cạnh.
      Chỗ ghi "chưa có" thì trang vẫn phải đọc trôi chảy mà không cần tới nó. Không có lời khách khen thì không làm mục khách khen.
      Tách hẳn khỏi phần chữ trên trang, để lại cho chủ shop danh sách thứ còn thiếu và điều phải xác nhận trước khi đăng.
    verify_agent: bh-kiem-chung
    max_retries: 2
---
Gõ vào: món hàng là gì, bán cho ai, giá, khách nhận được gì, mua bằng cách nào, đổi trả ra sao. Có lời khách khen thật thì dán nguyên văn.

Nhận về phần chữ để duyệt. Muốn thành trang trong Webcake thì nhờ tiếp trợ lý viết trang.

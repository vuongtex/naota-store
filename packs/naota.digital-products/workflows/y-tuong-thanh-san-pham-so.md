---
type: workflow
name: Biến nghề của mình thành món bán qua mạng
slug: y-tuong-thanh-san-pham-so
group: Sản phẩm số
description: Từ một nghề hay một ý tưởng, ra đề xuất món nên bán, gói gì, giá thử và cách thử nhỏ.
status: active
updated: "2026-12-23"
steps:
  - agent: bh-chien-luoc-offer
    task: |
      Chủ shop muốn bán điều mình biết. Họ kể: {{input}}

      Nghĩ ra vài món khác hẳn nhau về cách giao, ví dụ một món khách tự dùng và một món có người kèm. So công làm, công phục vụ và khả năng khách cũ cần tới. Chọn một món, nói lý do bỏ các món kia.
      Phác món được chọn: cho ai, giúp ra kết quả gì, gồm những gì.
      Ghi riêng điều chủ shop đã nói (nghề, khách, giá, thời gian rảnh) và điều bạn tự giả định. Đừng để hai loại lẫn vào nhau.
  - agent: bh-cham-khach
    task: |
      Món dưới đây chưa bán. Hãy nhìn nó bằng kinh nghiệm chăm người mua:

      {{prev}}

      Đoán người mua sẽ kẹt chỗ nào ở lần dùng đầu, câu nào họ sẽ hỏi đi hỏi lại, chủ shop phải bỏ bao nhiêu công trả lời. Đó là phỏng đoán, hãy ghi như vậy.
      Với mỗi chỗ, đề nghị thêm, bớt hoặc đổi gì trong món hàng để người mua ít phải hỏi hơn.
      Trả lại nguyên bản phác, dữ kiện của chủ shop và các giả định, rồi mới tới phần góp ý của bạn.
  - agent: bh-chien-luoc-offer
    task: |
      Chốt đề xuất món bán qua mạng.

      Lời gốc của chủ shop: {{input}}

      Bản phác và góp ý:
      {{prev}}

      Điều chủ shop tự nói luôn đúng hơn bản phác. Bản phác ghi khác thì sửa lại.

      Mở đầu bằng lời khuyên: làm, thử nhỏ đã, hay chưa nên. Tiếp theo là món hàng trong một câu, người mua, thứ họ nhận, kết quả hứa được, giá đề xuất và cách nghĩ ra giá, cách đổi trả gợi ý, công chủ shop phải bỏ.
      Sau đó là phép thử nhỏ nhất trước khi làm cả món, cùng dấu hiệu nên làm tiếp hoặc dừng.
      Kết bằng những điều đang giả định và câu hỏi chủ shop cần trả lời. Giá chưa có căn cứ thì ghi là giá để thử.
    verify_agent: bh-kiem-chung
    max_retries: 2
---
Gõ vào: anh chị làm giỏi việc gì, khách hay hỏi điều gì, mỗi tuần rảnh được mấy giờ. Có món làm dở thì tả luôn.

Kết quả có thể khuyên anh chị chưa nên làm. Biết sớm đỡ mất công.

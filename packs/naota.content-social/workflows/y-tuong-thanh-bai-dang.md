---
type: workflow
name: Một ý thành một bài đăng
slug: y-tuong-thanh-bai-dang
group: Nội dung
description: Kể một chuyện ở shop, nhận lại một bài đã soát, chép ra là đăng được.
status: active
updated: "2026-12-23"
steps:
  - agent: nd-goc-nhin
    task: |
      Chủ shop vừa kể:

      {{input}}

      Chọn một góc để viết ngay thành một bài đăng. Trả ra:
      - góc đã chọn, một câu;
      - nơi đăng, theo lời chủ; chủ không nói thì ghi là fanpage;
      - các chi tiết thật được dùng, chép đúng lời chủ;
      - điều còn thiếu, nếu có.
      Không viết bài ở bước này.
  - agent: nd-viet-bai
    task: |
      Viết một bài đăng hoàn chỉnh.

      Lời gốc của chủ shop, đây là chỗ dựa cho mọi chi tiết:
      {{input}}

      Góc đã chọn:
      {{prev}}

      Góc có điều gì khác lời gốc thì theo lời gốc.
      Giao một bài chép ra đăng được, một dòng gợi ý ảnh, và mục "Cần anh chị xem lại" nếu có điều chưa chắc.
      Trong bài không để chỗ trống. Không đăng thay chủ.
    verify_agent: nd-kiem-chung
    max_retries: 2
---
Gõ như đang kể cho nhân viên nghe. Ví dụ: "Sáng nay có chị khách quay lại mua thêm hai hũ sữa hạt vì con chị chịu uống. Viết bài cho Zalo."

Nói luôn nơi đăng, giá và ưu đãi nếu muốn có trong bài. Bài về tới tay anh chị là bản soạn sẵn, chưa đăng ở đâu.

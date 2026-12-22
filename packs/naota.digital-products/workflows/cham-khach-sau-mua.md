---
type: workflow
name: Bộ tin chăm người đã mua
slug: cham-khach-sau-mua
group: Chăm sóc khách
description: Soạn bộ tin sau khi bán, gồm chỉ cách dùng, đáp lúc khách kẹt hay bực, hỏi ý kiến để sửa hàng.
status: active
updated: "2026-12-23"
steps:
  - agent: bh-cham-khach
    task: |
      Soạn bộ tin gửi người đã mua món này: {{input}}

      Tự nghĩ trước: khách nhận hàng qua đâu, việc đầu tiên nên làm là gì, dễ bỏ dở ở chỗ nào. Từ đó chọn số tin vừa đủ. Bộ tin cần lo được: lúc vừa mua, lúc khách im lặng, lúc khách báo kẹt, lúc khách không hài lòng, và một mốc chung để hỏi ý kiến.
      Mỗi tin ghi khi nào gửi, gửi qua đâu, nguyên văn tin, và trường hợp nào thì không gửi nữa. Shop không nói kênh thì viết cho Zalo.
      Chủ shop chưa nói cách mở hàng, chính sách đổi trả hay người hỗ trợ thì đừng đoán. Viết tin sao cho vẫn gửi được, rồi ghi điều còn thiếu ở mục riêng cho chủ shop.
      Với khách im lặng, hỏi lý do kèm vài câu đáp sẵn, và soạn lời trả lời cho từng lý do.
      Tin hỏi ý kiến giống nhau cho mọi người mua, gửi cùng một mốc sau khi giao, hỏi chỗ cần sửa của món hàng. Nêu mốc và lý do chọn.
      Chỉ thêm tin mời mua khi chủ shop muốn; tin đó phải theo đủ quy tắc tin quảng cáo. Đây là bản để chủ shop duyệt, chưa gửi cho ai.
    verify_agent: bh-kiem-chung
    max_retries: 2
---
Gõ vào: món đã bán, khách nhận qua đâu, bước đầu tiên khách phải làm, câu khách hay hỏi, chính sách đổi trả của shop.

Dùng được cho cả hàng thường lẫn hàng gửi qua mạng.

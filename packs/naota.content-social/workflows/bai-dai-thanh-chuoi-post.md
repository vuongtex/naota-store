---
type: workflow
name: "Bẻ bài dài thành chuỗi post"
slug: bai-dai-thanh-chuoi-post
group: Nội dung
description: Đưa một bài dài, bản ghi video hay buổi livestream, nhận một chuỗi bài ngắn đã soát.
status: active
updated: "2026-12-23"
steps:
  - agent: nd-goc-nhin
    task: |
      Đây là bài dài của chủ shop, hoặc đường dẫn tới bài đó, kèm lời dặn nếu có:

      {{input}}

      Tìm những mẩu có thể tách ra thành bài riêng mà người chưa đọc bài gốc vẫn hiểu.
      Mỗi mẩu ghi: ý chính trong một câu, và đoạn gốc chống lưng cho nó, chép nguyên văn.
      Theo số bài chủ yêu cầu. Chủ không nói số thì lấy bao nhiêu mẩu cũng được miễn mẩu nào cũng đứng riêng được, đừng kéo mỏng cho đủ số.
      Chủ xin nhiều hơn số ý có trong bài thì đưa đủ ý thật và nói rõ vì sao ít hơn.
      Không mở được đường dẫn thì chỉ trả lời rằng chưa đọc được bài gốc và nhờ chủ dán nội dung vào.
  - agent: nd-viet-bai
    task: |
      Viết mỗi mẩu dưới đây thành một bài đăng ngắn.

      Các mẩu đã tách:
      {{prev}}

      Bài gốc và lời dặn của chủ:
      {{input}}

      Chỉ dùng điều có trong bài gốc. Đánh số các bài. Dưới mỗi bài, chép lại đoạn gốc mà bài dựa vào, tách rõ khỏi phần để đăng.
      Bước trước báo chưa đọc được bài gốc thì chuyển nguyên lời báo đó, không tự viết bài.
  - agent: nd-bien-tap
    task: |
      Đọc cả chuỗi bài dưới đây một mạch rồi sửa cho thành một chuỗi.

      {{prev}}

      Bài gốc và lời dặn của chủ, để so khi cần:
      {{input}}

      Bỏ chỗ hai bài nói trùng nhau, đổi những câu mở đầu giống nhau, xếp bài nào đăng trước để người đọc dễ theo.
      Giao đủ mọi bài, có đánh số, mỗi bài chép ra đăng được. Bỏ phần đoạn gốc đi kèm.
      Cuối cùng là vài dòng về thứ tự nên đăng và điều cần chủ xem lại.
      Nếu các bước trước báo chưa đọc được bài gốc thì trả lại lời báo đó cho chủ. Trong trường hợp ấy, lời báo thiếu là kết quả đúng.
    verify_agent: nd-kiem-chung
    max_retries: 2
---
Dán thẳng chữ của bài vào là chắc nhất. Video hay livestream thì cần bản chữ, vì trợ lý không phải lúc nào cũng xem được video.

Có thể dặn thêm số bài và nơi đăng, ví dụ: "Tách thành 4 bài cho fanpage".

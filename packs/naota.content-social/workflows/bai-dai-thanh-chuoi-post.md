---
type: workflow
name: Bẻ bài dài thành chuỗi post
slug: bai-dai-thanh-chuoi-post
group: Nội dung
description: Chia một bài dài hay một tài liệu thành chuỗi bài đăng dần, bài nào đọc riêng cũng hiểu.
status: active
steps:
- agent: nd-goc-nhin
  task: |
    Nội dung dài cần chia nhỏ:

    {{input}}

    Rút ra 5-7 ý, ý nào cũng đủ làm một bài riêng. Mỗi ý ghi: ai đọc, họ khó chịu vì gì, đọc xong được gì, vào bài bằng cách nào. Xếp theo thứ tự nên đăng và giải thích vì sao xếp vậy.
- agent: nd-viet-bai
  task: |
    Dàn ý của cả chuỗi:

    {{prev}}

    Viết mỗi ý thành một bài. Bài nào cũng phải đọc riêng mà vẫn hiểu, không bắt người đọc xem bài trước. Bài sau được phép nhắc bài trước, nhưng chỉ một câu.
  verify_agent: nd-kiem-chung
  max_retries: 2
updated: '2026-12-22'
---

Biến một bài dài hoặc một tài liệu thành nhiều bài ngắn đăng dần. Mỗi bài tự đứng được một mình.

---
type: workflow
name: Từ ý tưởng ra bài đăng
slug: y-tuong-thanh-bai-dang
group: Nội dung
description: Chọn góc tiếp cận, viết bài, biên tập cho gọn, rồi soát lại trước khi đăng.
status: active
steps:
- agent: nd-goc-nhin
  task: |
    Ý tưởng cần làm thành bài: {{input}}

    Chốt góc tiếp cận cho ý tưởng này.
- agent: nd-viet-bai
  task: |
    Góc tiếp cận đã chốt:

    {{prev}}

    Viết thành một bài đăng hoàn chỉnh theo đúng góc này.
- agent: nd-bien-tap
  task: |
    Bài cần biên tập:

    {{prev}}

    Sửa cho gọn hơn và chắc hơn.
  verify_agent: nd-kiem-chung
  max_retries: 2
updated: '2026-12-22'
---

Đưa vào một ý tưởng, nhận về một bài đăng đã biên tập và đã được soát lại.

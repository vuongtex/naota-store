---
type: workflow
name: "Lịch nội dung một tháng"
slug: lich-noi-dung-thang
group: Nội dung
description: Nói shop bán gì và tháng này có gì, nhận lịch đăng từng ngày vừa sức người làm.
status: active
updated: "2026-12-23"
steps:
  - agent: nd-goc-nhin
    task: |
      Chủ shop muốn có lịch đăng bài cho một tháng. Lời chủ:

      {{input}}

      Bước này chỉ kẻ tờ lịch, chưa nghĩ chuyện để kể. Trả ra:
      - tháng nào. Chủ không nói thì lấy tháng kế tiếp tính từ hôm nay;
      - mỗi tuần mấy bài và đăng ở đâu. Chủ không nói thì lấy 2 bài một tuần, đăng fanpage;
      - những ngày có việc thật: hàng về, ưu đãi, ngày lễ. Bài báo tin phải nằm trước ngày đó;
      - danh sách các ô, mỗi ô ghi ngày và thứ, ô nào đã dành cho việc thật thì ghi rõ.
      Chỗ nào là bạn tự chọn thay chủ thì ghi "tự chọn". Ngày lễ hay ngày âm lịch chưa tra được thì ghi "cần chủ xem lại", không xếp vào ô.
  - agent: nd-goc-nhin
    task: |
      Tìm chuyện cho từng ô của tờ lịch dưới đây.

      {{prev}}

      Lời chủ shop:
      {{input}}

      Lấy chuyện từ lời chủ, rồi từ ghi chép của shop nếu tra được. Chuyện do bạn gợi ý thì ghi "gợi ý".
      Hai ô liền nhau không cùng mời mua. Ô nào không có chuyện đáng kể thì bỏ, và nói thẳng là shop đang thiếu chuyện gì.
      Giao một bảng dùng được ngay: ngày và thứ, nơi đăng, kể chuyện gì, cần chuẩn bị ảnh hay thông tin nào.
      Trên bảng, nói những điều đã tự chọn thay chủ. Dưới bảng, ghi ngày cần chủ xem lại và việc phải chuẩn bị trong tuần đầu.
    verify_agent: nd-kiem-chung
    max_retries: 2
---
Nên nói: tháng nào, shop bán gì, có đợt hàng hay ưu đãi nào, mỗi tuần có thời gian làm mấy bài.

Quy trình này chỉ xếp lịch. Muốn có bài cho một dòng trong lịch, đưa dòng đó vào `y-tuong-thanh-bai-dang`. Lịch không tự đăng bài.

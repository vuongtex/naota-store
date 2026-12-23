---
type: workflow
name: "Chuỗi email sau tài liệu miễn phí"
slug: chuoi-email-sau-lead-magnet
group: Email
description: Soạn thư giúp người vừa nhận quà dùng được quà; ai dùng xong mới nhận lời mời mua.
status: active
updated: "2026-12-23"
steps:
  - agent: em-chien-luoc-pheu
    task: |
      Chủ shop có một món quà miễn phí và muốn có thư gửi tiếp cho người đã nhận. Họ kể: {{input}}

      Bắt đầu từ món quà: liệt kê từng việc khách phải làm để quà có ích, khoanh việc dễ bỏ dở. Mỗi chỗ khoanh là một thư gỡ, không thêm thư nào ngoài đó.
      Kế đến là thư hỏi khách dùng tới đâu. Vạch hướng đi cho từng câu trả lời: dùng xong thì mời xem hàng, đang dở thì giúp tiếp, không đáp thì dừng. Ghi mỗi thư gửi sau bao lâu và vì sao.
      Nói người nhận đã đồng ý nhận tin quảng cáo ra sao. Chưa rõ thì ghi: chỉ gửi cho người đã đồng ý.
      Kèm trang dữ kiện để người viết dùng: quà là gì, hàng là gì, giá, link, cách xưng hô, tên, điện thoại, email, địa chỉ và web của shop, bằng chứng thật shop đang có. Thứ nào chủ shop không cho thì ghi là không có.
  - agent: em-viet-email
    task: |
      Viết trọn các bức thư để người nhận dùng được món quà trước, rồi mới cân nhắc mua.

      Lời gốc của chủ shop: {{input}}

      Kế hoạch và dữ kiện do bước trước soạn:
      {{prev}}

      Giá, link hay lời hứa nào hai bên ghi khác nhau thì theo lời gốc.
      Xếp thư theo ba phần: thư giúp dùng quà, thư hỏi dùng tới đâu, thư dành riêng cho người đã dùng xong. Trên mỗi thư ghi ai nhận, khi nào, và khách làm gì thì chuyển sang thư nào. Mỗi thư có đủ tiêu đề, dòng xem trước, thân thư và một việc mời khách làm.
      Thư mời mua, và thư nào giới thiệu hàng, dịch vụ hay shop, đều là thư quảng cáo: nhãn [QC] ở đầu tiêu đề, cuối thư có thông tin shop rồi tới quyền từ chối với đủ ba lối. Phân vân thì gắn nhãn. Kèm một thư xác nhận cho người từ chối, nói đã nhận lúc nào và ngừng từ lúc nào.
      Sau cùng viết "Nhắn chủ shop": điều phải bổ sung hoặc thử trước khi gửi, nơi lưu bằng chứng đồng ý và từ chối. Đừng gửi gì đi.
    verify_agent: em-kiem-chung
    max_retries: 2
---
Gõ vào: quà tặng là gì, món định bán, giá, link mua, và khách đã để lại email ở đâu. Cho thêm tên, điện thoại, email, địa chỉ shop, vì thư quảng cáo bắt buộc có.

Nhận về: các bức thư chép được vào công cụ gửi email. Anh chị đọc duyệt rồi tự gửi.

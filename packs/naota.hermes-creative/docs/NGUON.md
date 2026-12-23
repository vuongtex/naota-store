# Nguồn của gói naota.hermes-creative

Các skill trong gói này không phải do NAOTA viết. Trang này cho bạn biết chúng của ai, bạn có được dùng không, NAOTA đã đổi gì và bạn cần gì trước khi dùng.

## Của ai

- Tác giả: Nous Research. Dự án: Hermes Agent.
- Giấy phép: MIT.
- Giấy phép MIT cho bạn dùng, sửa và phát lại, kể cả để kinh doanh. Điều kiện: giữ dòng bản quyền và nội dung giấy phép đi kèm.
- Dòng bản quyền của tác giả: Copyright (c) 2025 Nous Research
- Toàn văn giấy phép nằm ngay trong gói: `docs/LICENSE.txt`, `skills/humanizer/LICENSE`. Mấy dòng tóm tắt ở trên không thay cho toàn văn.
- Riêng `claude-design` là skill do NAOTA tự viết (Proprietary, bản quyền Hoàng Ngọc Vương), giấy phép MIT của gói không áp dụng cho nó. Tên được giữ để máy đã cài không mất skill. Nó không phải sản phẩm Claude Design của Anthropic.

## Lấy từ bản nào

- Kho mã công khai của tác giả: https://github.com/NousResearch/hermes-agent
- Gói lấy đúng một bản, mã bản (commit) là `463292351fec7ea74013e8ff6080eba82806cab3`, ngày 05/09/2026.
- Xem bản đó: https://github.com/NousResearch/hermes-agent/tree/463292351fec7ea74013e8ff6080eba82806cab3
- Tệp đính kèm giống bản đó từng chữ. Phần thân của từng tệp lời dặn cũng vậy. Chỗ khác bản gốc được kể ở dưới.

## Từng mục và chỗ của nó trong kho của tác giả

Đường dẫn tính từ gốc kho của tác giả, ở đúng bản nói trên.

- `architecture-diagram`: ở `skills/creative/architecture-diagram`.
  Người viết ghi trong tệp: Cocoon AI (hello@cocoon-ai.com), ported by Hermes Agent.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
- `ascii-video`: ở `skills/creative/ascii-video`.
  Người viết ghi trong tệp: SHL0MS, Hermes Agent.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
- `baoyu-infographic`: ở `skills/creative/baoyu-infographic`.
  Người viết ghi trong tệp: 宝玉 (JimLiu).
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
- `design-md`: ở `skills/creative/design-md`.
  Người viết ghi trong tệp: Hermes Agent.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
- `humanizer`: ở `skills/creative/humanizer`.
  Người viết ghi trong tệp: Siqi Chen (@blader, https://github.com/blader/humanizer), ported by Hermes Agent.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
- `manim-video`: ở `skills/creative/manim-video`.
  Người viết ghi trong tệp: SHL0MS, Hermes Agent.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
  Trong tệp có mục Prerequisites của tác giả: đọc mục đó trước khi dùng.
- `p5js`: ở `skills/creative/p5js`.
  Người viết ghi trong tệp: SHL0MS, Hermes Agent.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
- `popular-web-designs`: ở `skills/creative/popular-web-designs`.
  Người viết ghi trong tệp: Hermes Agent + Teknium (design systems sourced from VoltAgent/awesome-design-md).
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
- `songwriting-and-ai-music`: ở `skills/creative/songwriting-and-ai-music`.
  Người viết ghi trong tệp: Teknium (teknium1), Hermes Agent.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
  Tác giả có nhắc tới: hook.

"Tác giả có nhắc tới" là những thứ lời dặn gọi tên. Thiếu chúng chưa chắc mục đó không chạy được.

## NAOTA đã làm gì với gói

- Chọn mục nào vào gói và xếp nhóm cho chúng.
- Ở từng tệp lời dặn: những thay đổi ghi theo từng mục ở trên. Chữ trong phần thân vẫn là của tác giả.
- Đổi dấu xuống dòng kiểu Windows thành kiểu Unix cho mọi tệp chữ.

## Cần gì trước khi dùng

- Không có yêu cầu chung cho cả gói. Yêu cầu riêng của từng mục, nếu có, ghi ở danh sách trên.

## Gói không tự đổi theo tác giả

Gói đứng yên ở bản nói trên. Tác giả sửa gì về sau thì gói chưa có, cho tới khi NAOTA ra bản mới của gói.

Lần gần nhất NAOTA xem kho của tác giả là ngày 22/12/2026, ở bản `ce0bcaefec7f`. Lúc đó:

- `design-md` đã dời sang `optional-skills/creative/design-md`.
- Tác giả đã sửa tiếp: `baoyu-infographic`, `manim-video`, `p5js`, `popular-web-designs`.

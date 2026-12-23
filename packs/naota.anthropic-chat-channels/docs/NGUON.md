# Nguồn của gói naota.anthropic-chat-channels

Các skill trong gói này không phải do NAOTA viết. Trang này cho bạn biết chúng của ai, bạn có được dùng không, NAOTA đã đổi gì và bạn cần gì trước khi dùng.

## Của ai

- Tác giả: Anthropic. Dự án: claude-plugins-official.
- Giấy phép: Apache-2.0.
- Giấy phép Apache-2.0 cho bạn dùng, sửa và phát lại, kể cả để kinh doanh. Điều kiện: giữ nội dung giấy phép, giữ các ghi chú của tác giả, và ghi rõ tệp nào đã bị sửa.
- Toàn văn giấy phép nằm ngay trong gói: `docs/LICENSE.txt`. Mấy dòng tóm tắt ở trên không thay cho toàn văn.

## Lấy từ bản nào

- Kho mã công khai của tác giả: https://github.com/anthropics/claude-plugins-official
- Gói lấy đúng một bản, mã bản (commit) là `f713a7c59b729741282f9c2d9a04e28e2abbd20c`, ngày 08/10/2026.
- Xem bản đó: https://github.com/anthropics/claude-plugins-official/tree/f713a7c59b729741282f9c2d9a04e28e2abbd20c
- Tệp đính kèm giống bản đó từng chữ. Phần thân của từng tệp lời dặn cũng vậy. Chỗ khác bản gốc được kể ở dưới.

## Từng mục và chỗ của nó trong kho của tác giả

Đường dẫn tính từ gốc kho của tác giả, ở đúng bản nói trên.

- `discord-configure`: ở `external_plugins/discord/skills/configure`.
  NAOTA đổi: tên trong gói khác tên gốc `configure`; thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
  Tác giả có nhắc tới: thư mục ~/.claude.
- `discord-access`: ở `external_plugins/discord/skills/access`.
  NAOTA đổi: tên trong gói khác tên gốc `access`; thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
  Tác giả có nhắc tới: thư mục ~/.claude.
- `telegram-configure`: ở `external_plugins/telegram/skills/configure`.
  NAOTA đổi: tên trong gói khác tên gốc `configure`; thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
  Tác giả có nhắc tới: thư mục ~/.claude.
- `telegram-access`: ở `external_plugins/telegram/skills/access`.
  NAOTA đổi: tên trong gói khác tên gốc `access`; thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
  Tác giả có nhắc tới: thư mục ~/.claude.
- `imessage-configure`: ở `external_plugins/imessage/skills/configure`.
  NAOTA đổi: tên trong gói khác tên gốc `configure`; thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
  Tác giả có nhắc tới: thư mục ~/.claude.
- `imessage-access`: ở `external_plugins/imessage/skills/access`.
  NAOTA đổi: tên trong gói khác tên gốc `access`; thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
  Tác giả có nhắc tới: thư mục ~/.claude.

"Tác giả có nhắc tới" là những thứ lời dặn gọi tên. Thiếu chúng chưa chắc mục đó không chạy được.

## NAOTA đã làm gì với gói

- Chọn mục nào vào gói và xếp nhóm cho chúng.
- Ở từng tệp lời dặn: những thay đổi ghi theo từng mục ở trên. Chữ trong phần thân vẫn là của tác giả.
- Đổi dấu xuống dòng kiểu Windows thành kiểu Unix cho mọi tệp chữ.

## Cần gì trước khi dùng

- Các skill này chỉ cài đặt và quản lý plugin kênh chat của Claude Code. Phần máy chủ của plugin không nằm trong gói, nên bạn phải cài plugin kênh chat tương ứng trong Claude Code trước.

## Gói không tự đổi theo tác giả

Gói đứng yên ở bản nói trên. Tác giả sửa gì về sau thì gói chưa có, cho tới khi NAOTA ra bản mới của gói.

Lần gần nhất NAOTA xem kho của tác giả là ngày 18/12/2026, ở bản `c9308d8f85c0`. Lúc đó:

- Các mục trong gói chưa bị tác giả sửa.

# Nguồn của gói naota.anthropic-plugin-dev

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

- `plugin-structure`: ở `plugins/plugin-dev/skills/plugin-structure`.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
  Tác giả có nhắc tới: hook, Task/Agent tool.
- `command-development`: ở `plugins/plugin-dev/skills/command-development`.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
  Tác giả có nhắc tới: thư mục ~/.claude, hook, Task/Agent tool.
- `agent-development`: ở `plugins/plugin-dev/skills/agent-development`.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
- `hook-development`: ở `plugins/plugin-dev/skills/hook-development`.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
  Tác giả có nhắc tới: thư mục ~/.claude, hook, Task/Agent tool.
- `mcp-integration`: ở `plugins/plugin-dev/skills/mcp-integration`.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
- `plugin-settings`: ở `plugins/plugin-dev/skills/plugin-settings`.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
  Tác giả có nhắc tới: thư mục ~/.claude, hook.
- `skill-development`: ở `plugins/plugin-dev/skills/skill-development`.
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

Lần gần nhất NAOTA xem kho của tác giả là ngày 18/12/2026, ở bản `c9308d8f85c0`. Lúc đó:

- Tác giả đã sửa tiếp: `mcp-integration`.

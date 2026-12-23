# Nguồn của gói naota.anthropic-claude-setup

Các skill trong gói này không phải do NAOTA viết. Trang này cho bạn biết chúng của ai, bạn có được dùng không, NAOTA đã đổi gì và bạn cần gì trước khi dùng.

## Của ai

- Tác giả: Anthropic. Dự án: claude-plugins-official.
- Giấy phép: Apache-2.0.
- Giấy phép Apache-2.0 cho bạn dùng, sửa và phát lại, kể cả để kinh doanh. Điều kiện: giữ nội dung giấy phép, giữ các ghi chú của tác giả, và ghi rõ tệp nào đã bị sửa.
- Toàn văn giấy phép nằm ngay trong gói: `docs/LICENSE.txt`, `skills/skill-creator/LICENSE.txt`. Mấy dòng tóm tắt ở trên không thay cho toàn văn.

## Lấy từ bản nào

- Kho mã công khai của tác giả: https://github.com/anthropics/claude-plugins-official
- Gói lấy đúng một bản, mã bản (commit) là `f713a7c59b729741282f9c2d9a04e28e2abbd20c`, ngày 08/10/2026.
- Xem bản đó: https://github.com/anthropics/claude-plugins-official/tree/f713a7c59b729741282f9c2d9a04e28e2abbd20c
- Tệp đính kèm giống bản đó từng chữ. Phần thân của từng tệp lời dặn cũng vậy. Chỗ khác bản gốc được kể ở dưới.

## Từng mục và chỗ của nó trong kho của tác giả

Đường dẫn tính từ gốc kho của tác giả, ở đúng bản nói trên.

- `skill-creator`: ở `plugins/skill-creator/skills/skill-creator`.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
  Tác giả có nhắc tới: Task/Agent tool.
- `claude-automation-recommender`: ở `plugins/claude-code-setup/skills/claude-automation-recommender`.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
  Tác giả có nhắc tới: Context7, thư mục ~/.claude, hook, Task/Agent tool.
- `claude-md-improver`: ở `plugins/claude-md-management/skills/claude-md-improver`.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
  Tác giả có nhắc tới: thư mục ~/.claude.
- `writing-hookify-rules`: ở `plugins/hookify/skills/writing-rules`.
  NAOTA đổi: tên trong gói khác tên gốc `writing-rules`, đúng với tên tác giả ghi ở đầu tệp; thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
  Tác giả có nhắc tới: thư mục ~/.claude, hook.

"Tác giả có nhắc tới" là những thứ lời dặn gọi tên. Thiếu chúng chưa chắc mục đó không chạy được.

## NAOTA đã làm gì với gói

- Chọn mục nào vào gói và xếp nhóm cho chúng.
- Ở từng tệp lời dặn: những thay đổi ghi theo từng mục ở trên. Chữ trong phần thân vẫn là của tác giả.
- Đổi dấu xuống dòng kiểu Windows thành kiểu Unix cho mọi tệp chữ.

## Cần gì trước khi dùng

- Gói từng có skill claude-security. Nay không còn, vì plugin đó của Anthropic không theo Apache-2.0 và không cho phát lại. Ai cần thì cài gói `naota.claude-security`: gói đó không chứa tệp của Anthropic mà để Claude Code tự cài plugin chính thức.

## Gói không tự đổi theo tác giả

Gói đứng yên ở bản nói trên. Tác giả sửa gì về sau thì gói chưa có, cho tới khi NAOTA ra bản mới của gói.

Lần gần nhất NAOTA xem kho của tác giả là ngày 18/12/2026, ở bản `c9308d8f85c0`. Lúc đó:

- Tác giả đã sửa tiếp: `claude-automation-recommender`.

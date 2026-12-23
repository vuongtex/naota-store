# Nguồn của gói naota.hermes-ai-agents

Các skill trong gói này không phải do NAOTA viết. Trang này cho bạn biết chúng của ai, bạn có được dùng không, NAOTA đã đổi gì và bạn cần gì trước khi dùng.

## Của ai

- Tác giả: Nous Research. Dự án: Hermes Agent.
- Giấy phép: MIT.
- Giấy phép MIT cho bạn dùng, sửa và phát lại, kể cả để kinh doanh. Điều kiện: giữ dòng bản quyền và nội dung giấy phép đi kèm.
- Dòng bản quyền của tác giả: Copyright (c) 2025 Nous Research
- Toàn văn giấy phép nằm ngay trong gói: `docs/LICENSE.txt`. Mấy dòng tóm tắt ở trên không thay cho toàn văn.

## Lấy từ bản nào

- Kho mã công khai của tác giả: https://github.com/NousResearch/hermes-agent
- Gói lấy đúng một bản, mã bản (commit) là `463292351fec7ea74013e8ff6080eba82806cab3`, ngày 05/09/2026.
- Xem bản đó: https://github.com/NousResearch/hermes-agent/tree/463292351fec7ea74013e8ff6080eba82806cab3
- Tệp đính kèm giống bản đó từng chữ. Phần thân của từng tệp lời dặn cũng vậy. Chỗ khác bản gốc được kể ở dưới.

## Từng mục và chỗ của nó trong kho của tác giả

Đường dẫn tính từ gốc kho của tác giả, ở đúng bản nói trên.

- `claude-code`: ở `skills/autonomous-ai-agents/claude-code`.
  Người viết ghi trong tệp: Hermes Agent + Teknium.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
  Trong tệp có mục Prerequisites của tác giả: đọc mục đó trước khi dùng.
  Tác giả có nhắc tới: thư mục ~/.claude, hook, Task/Agent tool.
- `codex`: ở `skills/autonomous-ai-agents/codex`.
  Người viết ghi trong tệp: Hermes Agent.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
  Trong tệp có mục Prerequisites của tác giả: đọc mục đó trước khi dùng.
- `opencode`: ở `skills/autonomous-ai-agents/opencode`.
  Người viết ghi trong tệp: Hermes Agent.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
  Trong tệp có mục Prerequisites của tác giả: đọc mục đó trước khi dùng.
- `computer-use`: ở `skills/autonomous-ai-agents/computer-use`.
  Người viết ghi trong tệp: Francesco Bonacci (f-trycua), Hermes Agent.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
- `hermes-agent`: ở `skills/autonomous-ai-agents/hermes-agent`.
  Người viết ghi trong tệp: Hermes Agent + Teknium.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
- `hermes-agent-skill-authoring`: ở `skills/software-development/hermes-agent-skill-authoring`.
  Người viết ghi trong tệp: Hermes Agent.
  NAOTA đổi: thêm ô `group` ở đầu tệp; thêm khối ghi nguồn ở cuối tệp.
  Trong tệp có mục Prerequisites của tác giả: đọc mục đó trước khi dùng.
- `inspecting-hermes-desktop-dom`: ở `skills/software-development/inspecting-hermes-desktop-dom`.
  Người viết ghi trong tệp: Hermes Agent.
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

- `opencode` đã dời sang `optional-skills/autonomous-ai-agents/opencode`.
- `hermes-agent-skill-authoring` đã dời sang `optional-skills/software-development/hermes-agent-skill-authoring`.
- `inspecting-hermes-desktop-dom` đã dời sang `optional-skills/software-development/inspecting-hermes-desktop-dom`.
- Tác giả đã sửa tiếp: `claude-code`, `codex`, `opencode`, `computer-use`, `hermes-agent`, `hermes-agent-skill-authoring`, `inspecting-hermes-desktop-dom`.

# Gói `naota.hermes-ai-agents` lấy từ đâu

Các skill trong gói này do **Nous Research** viết, thuộc dự án Hermes Agent.
Trang gốc: <https://github.com/NousResearch/hermes-agent>

Bản gốc dùng giấy phép **MIT**. Toàn văn giấy phép đi kèm gói, ở tệp `docs/LICENSE.txt`.

## Từng skill và chỗ của nó ở bản gốc

- `claude-code`: thư mục `skills/autonomous-ai-agents/claude-code`.
- `codex`: thư mục `skills/autonomous-ai-agents/codex`.
- `opencode`: thư mục `optional-skills/autonomous-ai-agents/opencode` (lúc lấy về nằm trong `skills/`).
- `computer-use`: thư mục `skills/autonomous-ai-agents/computer-use`.
- `hermes-agent`: thư mục `skills/autonomous-ai-agents/hermes-agent`.
- `hermes-agent-skill-authoring`: thư mục `optional-skills/software-development/hermes-agent-skill-authoring` (lúc lấy về nằm trong `skills/`).
- `inspecting-hermes-desktop-dom`: thư mục `optional-skills/software-development/inspecting-hermes-desktop-dom` (lúc lấy về nằm trong `skills/`).

## Naota đã chỉnh gì

- Phần ruột của skill giữ đúng như bản gốc, không dịch: lời hướng dẫn, `scripts/`, `references/`, `templates/`.
- Phần đầu `SKILL.md` có thêm ô `group`, để trang Kỹ năng xếp skill theo nhóm.
- Cuối mỗi `SKILL.md` có một dòng ghi rõ skill lấy từ đâu.

## Đọc trước khi dùng

- Skill viết cho máy của tác giả gốc. Có skill cần một chương trình dòng lệnh hay một biến môi trường mà máy bạn chưa có. Đọc phần `## Prerequisites` của skill đó trước khi chạy.

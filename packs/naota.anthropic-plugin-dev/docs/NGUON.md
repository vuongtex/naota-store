# Gói `naota.anthropic-plugin-dev` lấy từ đâu

Các skill trong gói này do **Anthropic** viết, thuộc kho plugin chính thức claude-plugins-official.
Trang gốc: <https://github.com/anthropics/claude-plugins-official>

Bản gốc dùng giấy phép **Apache-2.0**. Toàn văn giấy phép đi kèm gói, ở tệp `docs/LICENSE.txt`.

## Từng skill và chỗ của nó ở bản gốc

- `plugin-structure`: thư mục `plugins/plugin-dev/skills/plugin-structure`.
- `command-development`: thư mục `plugins/plugin-dev/skills/command-development`.
- `agent-development`: thư mục `plugins/plugin-dev/skills/agent-development`.
- `hook-development`: thư mục `plugins/plugin-dev/skills/hook-development`.
- `mcp-integration`: thư mục `plugins/plugin-dev/skills/mcp-integration`.
- `plugin-settings`: thư mục `plugins/plugin-dev/skills/plugin-settings`.
- `skill-development`: thư mục `plugins/plugin-dev/skills/skill-development`.

## Naota đã chỉnh gì

- Phần ruột của skill giữ đúng như bản gốc, không dịch: lời hướng dẫn và các tệp đi kèm.
- Mô tả nào dài quá 150 ký tự thì được viết ngắn lại. Naota chỉ đọc 150 ký tự đầu để chọn skill, phần thừa sẽ bị bỏ mất. Mô tả gốc vẫn được giữ ở cuối tệp.
- Phần đầu `SKILL.md` có thêm ô `group`, để trang Kỹ năng xếp skill theo nhóm.
- Cuối mỗi `SKILL.md` có một dòng ghi rõ skill lấy từ đâu.

## Đọc trước khi dùng

- Skill viết cho máy của tác giả gốc. Có skill cần một chương trình dòng lệnh hay một biến môi trường mà máy bạn chưa có. Đọc phần `## Prerequisites` của skill đó trước khi chạy.

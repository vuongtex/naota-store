# Gói `naota.anthropic-chat-channels` lấy từ đâu

Các skill trong gói này do **Anthropic** viết, thuộc kho plugin chính thức claude-plugins-official.
Trang gốc: <https://github.com/anthropics/claude-plugins-official>

Bản gốc dùng giấy phép **Apache-2.0**. Toàn văn giấy phép đi kèm gói, ở tệp `docs/LICENSE.txt`.

## Từng skill và chỗ của nó ở bản gốc

- `discord-configure`: thư mục `external_plugins/discord/skills/configure`.
- `discord-access`: thư mục `external_plugins/discord/skills/access`.
- `telegram-configure`: thư mục `external_plugins/telegram/skills/configure`.
- `telegram-access`: thư mục `external_plugins/telegram/skills/access`.
- `imessage-configure`: thư mục `external_plugins/imessage/skills/configure`.
- `imessage-access`: thư mục `external_plugins/imessage/skills/access`.

## Naota đã chỉnh gì

- Phần ruột của skill giữ đúng như bản gốc, không dịch: lời hướng dẫn và các tệp đi kèm.
- Mô tả nào dài quá 150 ký tự thì được viết ngắn lại. Naota chỉ đọc 150 ký tự đầu để chọn skill, phần thừa sẽ bị bỏ mất. Mô tả gốc vẫn được giữ ở cuối tệp.
- Phần đầu `SKILL.md` có thêm ô `group`, để trang Kỹ năng xếp skill theo nhóm.
- Cuối mỗi `SKILL.md` có một dòng ghi rõ skill lấy từ đâu.
- Mỗi kênh có hai thư mục tên `configure` và `access`. Trong gói, tên kênh được thêm vào đầu (ví dụ `discord-access`) để sáu skill không trùng tên nhau.

## Đọc trước khi dùng

- Các skill này chỉnh plugin kênh chat của Claude Code. Phần máy chủ của plugin (tệp `server.ts`) không nằm trong gói, nên muốn dùng thật thì phải cài plugin kênh đó trong Claude Code.
- Skill viết cho máy của tác giả gốc. Có skill cần một chương trình dòng lệnh hay một biến môi trường mà máy bạn chưa có. Đọc phần `## Prerequisites` của skill đó trước khi chạy.

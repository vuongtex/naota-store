# Gói `naota.hermes-apple` lấy từ đâu

Các skill trong gói này do **Nous Research** viết, thuộc dự án Hermes Agent.
Trang gốc: <https://github.com/NousResearch/hermes-agent>

Bản gốc dùng giấy phép **MIT**. Toàn văn giấy phép đi kèm gói, ở tệp `docs/LICENSE.txt`.

## Từng skill và chỗ của nó ở bản gốc

- `apple-notes`: thư mục `skills/apple/apple-notes`.
- `apple-reminders`: thư mục `skills/apple/apple-reminders`.
- `findmy`: thư mục `skills/apple/findmy`.
- `apple-imessage`: thư mục `skills/apple/imessage` (đổi tên thư mục, xem mục dưới).

## Naota đã chỉnh gì

- Phần ruột của skill giữ đúng như bản gốc, không dịch: lời hướng dẫn, `scripts/`, `references/`, `templates/`.
- Phần đầu `SKILL.md` có thêm ô `group`, để trang Kỹ năng xếp skill theo nhóm.
- Cuối mỗi `SKILL.md` có một dòng ghi rõ skill lấy từ đâu.
- Thư mục `imessage` mang tên mới `apple-imessage`, để hai skill không trùng tên trong cùng một bộ não.

## Đọc trước khi dùng

- Bốn skill này chỉ chạy trên macOS. Máy Windows hay Linux, kể cả máy chủ, không dùng được.
- Skill viết cho máy của tác giả gốc. Có skill cần một chương trình dòng lệnh hay một biến môi trường mà máy bạn chưa có. Đọc phần `## Prerequisites` của skill đó trước khi chạy.

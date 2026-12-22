# Gói `naota.hermes-productivity` lấy từ đâu

Các skill trong gói này do **Nous Research** viết, thuộc dự án Hermes Agent.
Trang gốc: <https://github.com/NousResearch/hermes-agent>

Bản gốc dùng giấy phép **MIT**. Toàn văn giấy phép đi kèm gói, ở tệp `docs/LICENSE.txt`.

## Từng skill và chỗ của nó ở bản gốc

- `airtable`: lúc lấy về nằm ở `skills/productivity/airtable`; bản gốc hiện không còn skill này.
- `box`: thư mục `optional-skills/productivity/box` (lúc lấy về nằm trong `skills/`).
- `notion`: lúc lấy về nằm ở `skills/productivity/notion`; bản gốc hiện không còn skill này.
- `obsidian`: thư mục `skills/note-taking/obsidian`.
- `google-workspace`: thư mục `optional-skills/productivity/google-workspace` (lúc lấy về nằm trong `skills/`).
- `teams-meeting-pipeline`: thư mục `skills/productivity/teams-meeting-pipeline`.
- `maps`: thư mục `skills/productivity/maps`.
- `weekly-review-planning`: thư mục `skills/productivity/weekly-review-planning`.

## Naota đã chỉnh gì

- Phần ruột của skill giữ đúng như bản gốc, không dịch: lời hướng dẫn, `scripts/`, `references/`, `templates/`.
- Phần đầu `SKILL.md` có thêm ô `group`, để trang Kỹ năng xếp skill theo nhóm.
- Cuối mỗi `SKILL.md` có một dòng ghi rõ skill lấy từ đâu.

## Đọc trước khi dùng

- Skill viết cho máy của tác giả gốc. Có skill cần một chương trình dòng lệnh hay một biến môi trường mà máy bạn chưa có. Đọc phần `## Prerequisites` của skill đó trước khi chạy.

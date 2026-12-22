# Gói `naota.hermes-dev` lấy từ đâu

Các skill trong gói này do **Nous Research** viết, thuộc dự án Hermes Agent.
Trang gốc: <https://github.com/NousResearch/hermes-agent>

Bản gốc dùng giấy phép **MIT**. Toàn văn giấy phép đi kèm gói, ở tệp `docs/LICENSE.txt`.

## Từng skill và chỗ của nó ở bản gốc

- `github`: thư mục `skills/software-development/github`.
- `test-driven-development`: thư mục `skills/software-development/test-driven-development`.
- `systematic-debugging`: thư mục `skills/software-development/systematic-debugging`.
- `requesting-code-review`: thư mục `skills/software-development/requesting-code-review`.
- `simplify-code`: thư mục `skills/software-development/simplify-code`.
- `spike`: thư mục `skills/software-development/spike`.
- `codebase-inspection`: thư mục `skills/software-development/codebase-inspection`.
- `sdlc-review`: thư mục `skills/devops/sdlc-review`.

## Naota đã chỉnh gì

- Phần ruột của skill giữ đúng như bản gốc, không dịch: lời hướng dẫn, `scripts/`, `references/`, `templates/`.
- Phần đầu `SKILL.md` có thêm ô `group`, để trang Kỹ năng xếp skill theo nhóm.
- Cuối mỗi `SKILL.md` có một dòng ghi rõ skill lấy từ đâu.

## Đọc trước khi dùng

- Skill viết cho máy của tác giả gốc. Có skill cần một chương trình dòng lệnh hay một biến môi trường mà máy bạn chưa có. Đọc phần `## Prerequisites` của skill đó trước khi chạy.

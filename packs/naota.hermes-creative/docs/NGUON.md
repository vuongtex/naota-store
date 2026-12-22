# Gói `naota.hermes-creative` lấy từ đâu

Các skill trong gói này do **Nous Research** viết, thuộc dự án Hermes Agent, trừ `claude-design` là do Naota tự viết.
Trang gốc: <https://github.com/NousResearch/hermes-agent>

Bản gốc dùng giấy phép **MIT**. Toàn văn giấy phép đi kèm gói, ở tệp `docs/LICENSE.txt`.

## Từng skill và chỗ của nó ở bản gốc

- `architecture-diagram`: thư mục `skills/creative/architecture-diagram`.
- `ascii-video`: thư mục `skills/creative/ascii-video`.
- `baoyu-infographic`: thư mục `skills/creative/baoyu-infographic`.
- `claude-design`: từ bản 2.0.0 là skill của Naota, không lấy từ Hermes. Chỉ giữ tên cũ để việc đang dùng không bị đứt. Skill này không phải sản phẩm Claude Design của Anthropic. Bản quyền Hoàng Ngọc Vương, giấy phép MIT của gói không áp dụng cho skill này.
- `design-md`: thư mục `optional-skills/creative/design-md` (lúc lấy về nằm trong `skills/`).
- `humanizer`: thư mục `skills/creative/humanizer` (có giấy phép MIT riêng trong thư mục skill).
- `manim-video`: thư mục `skills/creative/manim-video`.
- `p5js`: thư mục `skills/creative/p5js`.
- `popular-web-designs`: thư mục `skills/creative/popular-web-designs`.
- `songwriting-and-ai-music`: thư mục `skills/creative/songwriting-and-ai-music`.

## Naota đã chỉnh gì

- Trừ `claude-design`, phần ruột của skill giữ đúng như bản gốc, không dịch: lời hướng dẫn, `scripts/`, `references/`, `templates/`.
- Phần đầu `SKILL.md` có thêm ô `group`, để trang Kỹ năng xếp skill theo nhóm.
- Cuối mỗi `SKILL.md` có một dòng ghi rõ skill lấy từ đâu.

## Đọc trước khi dùng

- Skill viết cho máy của tác giả gốc. Có skill cần một chương trình dòng lệnh hay một biến môi trường mà máy bạn chưa có. Đọc phần `## Prerequisites` của skill đó trước khi chạy.

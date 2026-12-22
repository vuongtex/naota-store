# Gói `naota.hermes-research` lấy từ đâu

Các skill trong gói này do **Nous Research** viết, thuộc dự án Hermes Agent.
Trang gốc: <https://github.com/NousResearch/hermes-agent>

Bản gốc dùng giấy phép **MIT**. Toàn văn giấy phép đi kèm gói, ở tệp `docs/LICENSE.txt`.

## Từng skill và chỗ của nó ở bản gốc

- `arxiv`: thư mục `skills/research/arxiv`.
- `competitor-news-monitor`: thư mục `skills/research/competitor-news-monitor`.
- `grounded-citations`: thư mục `skills/research/grounded-citations`.
- `llm-wiki`: thư mục `optional-skills/research/llm-wiki` (lúc lấy về nằm trong `skills/`).
- `product-price-monitor`: thư mục `skills/productivity/product-price-monitor`.

## Naota đã chỉnh gì

- Phần ruột của skill giữ đúng như bản gốc, không dịch: lời hướng dẫn, `scripts/`, `references/`, `templates/`.
- Phần đầu `SKILL.md` có thêm ô `group`, để trang Kỹ năng xếp skill theo nhóm.
- Cuối mỗi `SKILL.md` có một dòng ghi rõ skill lấy từ đâu.

## Đọc trước khi dùng

- Skill viết cho máy của tác giả gốc. Có skill cần một chương trình dòng lệnh hay một biến môi trường mà máy bạn chưa có. Đọc phần `## Prerequisites` của skill đó trước khi chạy.

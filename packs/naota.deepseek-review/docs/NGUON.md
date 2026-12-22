# Gói `naota.deepseek-review` lấy từ đâu

Các skill trong gói này do **DeepSeek** viết, thuộc dự án deepseek-harness, thư mục `.agents/skills`.
Trang gốc: <https://github.com/deepseek-ai/deepseek-harness>

Bản gốc dùng giấy phép **MIT**. Toàn văn giấy phép đi kèm gói, ở tệp `docs/LICENSE.txt`.

## Từng skill và chỗ của nó ở bản gốc

- `dsh-code-review`: thư mục `.agents/skills/dsh-code-review`.
- `dsh-prose-standard`: thư mục `.agents/skills/dsh-prose-standard`.
- `dsh-find-simplifications`: thư mục `.agents/skills/dsh-find-simplifications`.
- `record-browser-gif`: thư mục `.agents/skills/record-browser-gif`.

## Naota đã chỉnh gì

- Phần ruột của skill giữ đúng như bản gốc, không dịch: lời hướng dẫn và các tệp đi kèm.
- Mô tả nào dài quá 150 ký tự thì được viết ngắn lại, vì Naota chỉ đọc chừng đó để chọn skill. Mô tả gốc vẫn được giữ ở cuối tệp.
- Phần đầu `SKILL.md` có thêm ô `group`, để trang Kỹ năng xếp skill theo nhóm.
- Cuối mỗi `SKILL.md` có một dòng ghi rõ skill lấy từ đâu.

## Đọc trước khi dùng

- Skill viết cho máy của tác giả gốc. Có skill cần một chương trình dòng lệnh hay một biến môi trường mà máy bạn chưa có. Đọc phần `## Prerequisites` của skill đó trước khi chạy.

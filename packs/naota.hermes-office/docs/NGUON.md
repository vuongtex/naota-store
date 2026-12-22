# Gói `naota.hermes-office` lấy từ đâu

Các skill trong gói này do **Nous Research** viết, thuộc dự án Hermes Agent.
Trang gốc: <https://github.com/NousResearch/hermes-agent>

Bản gốc dùng giấy phép **MIT**. Toàn văn giấy phép đi kèm gói, ở tệp `docs/LICENSE.txt`.

## Từng skill và chỗ của nó ở bản gốc

- `docx`: thư mục `skills/productivity/microsoft-office` (lúc lấy về là `skills/productivity/docx`).
- `xlsx`: thư mục `skills/productivity/microsoft-office` (lúc lấy về là `skills/productivity/xlsx`).
- `powerpoint`: thư mục `skills/productivity/microsoft-office` (lúc lấy về là `skills/productivity/powerpoint`).
- `pdf`: thư mục `skills/productivity/pdf`.
- `document-to-action-items`: thư mục `skills/productivity/document-to-action-items`.
- `meeting-action-items`: thư mục `skills/productivity/meeting-action-items`.

## Naota đã chỉnh gì

- Phần ruột của skill giữ đúng như bản gốc, không dịch: lời hướng dẫn, `scripts/`, `references/`, `templates/`.
- Phần đầu `SKILL.md` có thêm ô `group`, để trang Kỹ năng xếp skill theo nhóm.
- Cuối mỗi `SKILL.md` có một dòng ghi rõ skill lấy từ đâu.
- Ba skill `docx`, `xlsx`, `powerpoint` vẫn là ba skill riêng như lúc lấy về. Bản gốc sau đó đã gộp chúng thành một skill tên `microsoft-office`; gói này chưa đổi theo.

## Đọc trước khi dùng

- Bốn skill `docx`, `xlsx`, `powerpoint`, `pdf` có giấy phép MIT riêng nằm ngay trong thư mục skill.
- Skill viết cho máy của tác giả gốc. Có skill cần một chương trình dòng lệnh hay một biến môi trường mà máy bạn chưa có. Đọc phần `## Prerequisites` của skill đó trước khi chạy.

# Gói `naota.ecc-backend-web` lấy từ đâu

Các skill trong gói này do **Affaan Mustafa** viết, thuộc dự án ECC (Everything Claude Code), commit `76aaa77df6ad` (bản 2.2.3).
Trang gốc: <https://github.com/affaan-m/ECC>

Bản gốc dùng giấy phép **MIT**. Toàn văn giấy phép đi kèm gói, ở tệp `docs/LICENSE.txt`.

## Từng skill và chỗ của nó ở bản gốc

- `api-design`: thư mục `skills/api-design`.
- `backend-patterns`: thư mục `skills/backend-patterns`.
- `frontend-patterns`: thư mục `skills/frontend-patterns`.
- `python-patterns`: thư mục `skills/python-patterns`.
- `python-testing`: thư mục `skills/python-testing`.
- `postgres-patterns`: thư mục `skills/postgres-patterns`.
- `database-migrations`: thư mục `skills/database-migrations`.
- `deployment-patterns`: thư mục `skills/deployment-patterns`.
- `docker-patterns`: thư mục `skills/docker-patterns`.
- `e2e-testing`: thư mục `skills/e2e-testing`.
- `mcp-server-patterns`: thư mục `skills/mcp-server-patterns`.

## Naota đã chỉnh gì

- Phần ruột của skill giữ đúng như bản gốc, không dịch: lời hướng dẫn và các tệp đi kèm.
- Mô tả của từng skill được viết lại cho gọn trong 150 ký tự, vì Naota chỉ đọc chừng đó để chọn skill. Mô tả gốc vẫn được giữ ở cuối tệp.
- Có thêm ô `group` để trang Kỹ năng xếp nhóm. Khối `metadata` riêng của ECC được bỏ đi.
- Cuối mỗi `SKILL.md` có một dòng ghi rõ skill lấy từ đâu.

## Đọc trước khi dùng

- ECC viết cho Claude Code. Vì thế có chỗ nhắc tới lệnh `/...`, hook, thư mục `~/.claude`, hay một MCP như Exa, firecrawl, fal.ai, Context7 mà bộ não của bạn chưa có.
- Thiếu thứ nào thì bỏ qua bước đó, hoặc nối MCP tương ứng ở trang Kết nối. Cách làm trong skill vẫn dùng được với mọi bộ não của Naota.

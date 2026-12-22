# Gói `naota.ecc-business` lấy từ đâu

Các skill trong gói này do **Affaan Mustafa** viết, thuộc dự án ECC (Everything Claude Code), commit `76aaa77df6ad` (bản 2.2.3).
Trang gốc: <https://github.com/affaan-m/ECC>

Bản gốc dùng giấy phép **MIT**. Toàn văn giấy phép đi kèm gói, ở tệp `docs/LICENSE.txt`.

## Từng skill và chỗ của nó ở bản gốc

- `market-research`: thư mục `skills/market-research`.
- `competitive-platform-analysis`: thư mục `skills/competitive-platform-analysis`.
- `benchmark-methodology`: thư mục `skills/benchmark-methodology`.
- `competitive-report-structure`: thư mục `skills/competitive-report-structure`.
- `product-lens`: thư mục `skills/product-lens`.
- `investor-materials`: thư mục `skills/investor-materials`.
- `investor-outreach`: thư mục `skills/investor-outreach`.
- `lead-intelligence`: thư mục `skills/lead-intelligence`.
- `council`: thư mục `skills/council`.
- `customer-billing-ops`: thư mục `skills/customer-billing-ops`.
- `inventory-demand-planning`: thư mục `skills/inventory-demand-planning`.
- `returns-reverse-logistics`: thư mục `skills/returns-reverse-logistics`.

## Naota đã chỉnh gì

- Phần ruột của skill giữ đúng như bản gốc, không dịch: lời hướng dẫn và các tệp đi kèm.
- Mô tả của từng skill được viết lại cho gọn trong 150 ký tự, vì Naota chỉ đọc chừng đó để chọn skill. Mô tả gốc vẫn được giữ ở cuối tệp.
- Có thêm ô `group` để trang Kỹ năng xếp nhóm. Khối `metadata` riêng của ECC được bỏ đi.
- Cuối mỗi `SKILL.md` có một dòng ghi rõ skill lấy từ đâu.

## Đọc trước khi dùng

- ECC viết cho Claude Code. Vì thế có chỗ nhắc tới lệnh `/...`, hook, thư mục `~/.claude`, hay một MCP như Exa, firecrawl, fal.ai, Context7 mà bộ não của bạn chưa có.
- Thiếu thứ nào thì bỏ qua bước đó, hoặc nối MCP tương ứng ở trang Kết nối. Cách làm trong skill vẫn dùng được với mọi bộ não của Naota.

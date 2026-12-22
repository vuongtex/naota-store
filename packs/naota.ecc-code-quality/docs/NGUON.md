# Gói `naota.ecc-code-quality` lấy từ đâu

Các skill trong gói này do **Affaan Mustafa** viết, thuộc dự án ECC (Everything Claude Code), commit `76aaa77df6ad` (bản 2.2.3).
Trang gốc: <https://github.com/affaan-m/ECC>

Bản gốc dùng giấy phép **MIT**. Toàn văn giấy phép đi kèm gói, ở tệp `docs/LICENSE.txt`.

## Từng skill và chỗ của nó ở bản gốc

- `coding-standards`: thư mục `skills/coding-standards`.
- `error-handling`: thư mục `skills/error-handling`.
- `ecc-security-review`: thư mục `skills/security-review`.
- `verification-loop`: thư mục `skills/verification-loop`.
- `tdd-workflow`: thư mục `skills/tdd-workflow`.
- `production-audit`: thư mục `skills/production-audit`.
- `search-first`: thư mục `skills/search-first`.
- `codebase-onboarding`: thư mục `skills/codebase-onboarding`.
- `git-workflow`: thư mục `skills/git-workflow`.

## Naota đã chỉnh gì

- Phần ruột của skill giữ đúng như bản gốc, không dịch: lời hướng dẫn và các tệp đi kèm.
- Mô tả của từng skill được viết lại cho gọn trong 150 ký tự, vì Naota chỉ đọc chừng đó để chọn skill. Mô tả gốc vẫn được giữ ở cuối tệp.
- Có thêm ô `group` để trang Kỹ năng xếp nhóm. Khối `metadata` riêng của ECC được bỏ đi.
- Skill `security-review` mang tên mới `ecc-security-review`, để không trùng với lệnh `/security-review` mà Claude Code đã có sẵn.
- Cuối mỗi `SKILL.md` có một dòng ghi rõ skill lấy từ đâu.

## Đọc trước khi dùng

- ECC viết cho Claude Code. Vì thế có chỗ nhắc tới lệnh `/...`, hook, thư mục `~/.claude`, hay một MCP như Exa, firecrawl, fal.ai, Context7 mà bộ não của bạn chưa có.
- Thiếu thứ nào thì bỏ qua bước đó, hoặc nối MCP tương ứng ở trang Kết nối. Cách làm trong skill vẫn dùng được với mọi bộ não của Naota.

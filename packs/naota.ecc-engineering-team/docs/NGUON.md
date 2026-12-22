# Gói `naota.ecc-engineering-team` lấy từ đâu

Các agent trong gói này do **Affaan Mustafa** viết, thuộc dự án ECC (Everything Claude Code), commit `76aaa77df6ad` (bản 2.2.3).
Trang gốc: <https://github.com/affaan-m/ECC>

Bản gốc dùng giấy phép **MIT**. Toàn văn giấy phép đi kèm gói, ở tệp `docs/LICENSE.txt`.

## Từng agent và chỗ của nó ở bản gốc

- `ecc-planner`, tên trong Naota là "Người lập kế hoạch": tệp `agents/planner.md`.
- `ecc-architect`, tên trong Naota là "Kiến trúc sư phần mềm": tệp `agents/architect.md`.
- `ecc-code-reviewer`, tên trong Naota là "Người review code": tệp `agents/code-reviewer.md`.
- `ecc-security-reviewer`, tên trong Naota là "Người soát bảo mật": tệp `agents/security-reviewer.md`.
- `ecc-build-error-resolver`, tên trong Naota là "Người sửa lỗi build": tệp `agents/build-error-resolver.md`.
- `ecc-code-simplifier`, tên trong Naota là "Người đơn giản hoá code": tệp `agents/code-simplifier.md`.
- `ecc-silent-failure-hunter`, tên trong Naota là "Người săn lỗi bị nuốt": tệp `agents/silent-failure-hunter.md`.
- `ecc-performance-optimizer`, tên trong Naota là "Người tối ưu hiệu năng": tệp `agents/performance-optimizer.md`.
- `ecc-database-reviewer`, tên trong Naota là "Người review database": tệp `agents/database-reviewer.md`.
- `ecc-python-reviewer`, tên trong Naota là "Người review Python": tệp `agents/python-reviewer.md`.
- `ecc-typescript-reviewer`, tên trong Naota là "Người review TypeScript": tệp `agents/typescript-reviewer.md`.
- `ecc-react-reviewer`, tên trong Naota là "Người review React": tệp `agents/react-reviewer.md`.
- `ecc-tdd-guide`, tên trong Naota là "Người dẫn TDD": tệp `agents/tdd-guide.md`.
- `ecc-refactor-cleaner`, tên trong Naota là "Người dọn code chết": tệp `agents/refactor-cleaner.md`.
- `ecc-doc-updater`, tên trong Naota là "Người cập nhật tài liệu": tệp `agents/doc-updater.md`.
- `ecc-e2e-runner`, tên trong Naota là "Người chạy test E2E": tệp `agents/e2e-runner.md`.
- `ecc-docs-lookup`, tên trong Naota là "Người tra tài liệu": tệp `agents/docs-lookup.md`.

## Naota đã chỉnh gì

- Phần lời dặn chính của từng agent giữ đúng như bản gốc, không dịch.
- Phần đầu tệp được viết lại theo mẫu agent của Naota: tên và vai trò bằng tiếng Việt, thêm `tags`, và `skills` chỉ tới skill trong các gói ECC khác của kho. Bộ não chưa cài skill đó thì agent vẫn làm tiếp.
- Tên mỗi agent có thêm chữ `ecc-` ở đầu, để không đè lên agent cùng tên bạn đã có.
- Hai ô `tools` và `model` của Claude Code được bỏ đi. Trong Naota, agent dùng chung bộ công cụ và chạy trên bộ não bạn đang chọn.
- Cuối mỗi agent có một đoạn ngắn của Naota: ghi nguồn, cách trình bày câu trả lời, và nên làm gì khi thiếu skill.

## Đọc trước khi dùng

- ECC viết cho Claude Code. Vì thế có chỗ nhắc tới lệnh `/...`, hook, thư mục `~/.claude`, hay một MCP như Exa, firecrawl, fal.ai, Context7 mà bộ não của bạn chưa có.
- Thiếu thứ nào thì bỏ qua bước đó, hoặc nối MCP tương ứng ở trang Kết nối. Cách làm trong skill vẫn dùng được với mọi bộ não của Naota.

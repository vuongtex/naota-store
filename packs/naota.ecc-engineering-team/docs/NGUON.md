# Nguồn của gói naota.ecc-engineering-team

Các agent trong gói này không phải do NAOTA viết. Trang này cho bạn biết chúng của ai, bạn có được dùng không, NAOTA đã đổi gì và bạn cần gì trước khi dùng.

## Của ai

- Tác giả: Affaan Mustafa. Dự án: ECC (Everything Claude Code), bản 2.2.3.
- Giấy phép: MIT.
- Giấy phép MIT cho bạn dùng, sửa và phát lại, kể cả để kinh doanh. Điều kiện: giữ dòng bản quyền và nội dung giấy phép đi kèm.
- Dòng bản quyền của tác giả: Copyright (c) 2026 Affaan Mustafa
- Toàn văn giấy phép nằm ngay trong gói: `docs/LICENSE.txt`. Mấy dòng tóm tắt ở trên không thay cho toàn văn.

## Lấy từ bản nào

- Kho mã công khai của tác giả: https://github.com/affaan-m/ECC
- Gói lấy đúng một bản, mã bản (commit) là `76aaa77df6adc5b889e689007bf99b9a4f74af34`, ngày 15/10/2026.
- Xem bản đó: https://github.com/affaan-m/ECC/tree/76aaa77df6adc5b889e689007bf99b9a4f74af34
- Tệp đính kèm giống bản đó từng chữ. Phần thân của từng tệp lời dặn cũng vậy. Chỗ khác bản gốc được kể ở dưới.

## Từng mục và chỗ của nó trong kho của tác giả

Đường dẫn tính từ gốc kho của tác giả, ở đúng bản nói trên.

- `ecc-planner`: ở `agents/planner.md`.
  NAOTA đổi: tên trong gói khác tên gốc `planner`; phần đầu tệp do NAOTA viết; các ô name, description, tools, model của tác giả không còn; thêm khối ghi nguồn ở cuối tệp, kèm lời dặn khi chạy trong NAOTA.
  Skill gợi ý: `codebase-onboarding` (gói naota.ecc-code-quality), `search-first` (gói naota.ecc-code-quality).
- `ecc-architect`: ở `agents/architect.md`.
  NAOTA đổi: tên trong gói khác tên gốc `architect`; phần đầu tệp do NAOTA viết; các ô name, description, tools, model của tác giả không còn; thêm khối ghi nguồn ở cuối tệp, kèm lời dặn khi chạy trong NAOTA.
  Tác giả có nhắc tới: hook.
  Skill gợi ý: `api-design` (gói naota.ecc-backend-web), `backend-patterns` (gói naota.ecc-backend-web).
- `ecc-code-reviewer`: ở `agents/code-reviewer.md`.
  NAOTA đổi: tên trong gói khác tên gốc `code-reviewer`; phần đầu tệp do NAOTA viết; các ô name, description, tools, model của tác giả không còn; thêm khối ghi nguồn ở cuối tệp, kèm lời dặn khi chạy trong NAOTA.
  Skill gợi ý: `coding-standards` (gói naota.ecc-code-quality), `ecc-security-review` (gói naota.ecc-code-quality).
- `ecc-security-reviewer`: ở `agents/security-reviewer.md`.
  NAOTA đổi: tên trong gói khác tên gốc `security-reviewer`; phần đầu tệp do NAOTA viết; các ô name, description, tools, model của tác giả không còn; thêm khối ghi nguồn ở cuối tệp, kèm lời dặn khi chạy trong NAOTA.
  Skill gợi ý: `ecc-security-review` (gói naota.ecc-code-quality).
- `ecc-build-error-resolver`: ở `agents/build-error-resolver.md`.
  NAOTA đổi: tên trong gói khác tên gốc `build-error-resolver`; phần đầu tệp do NAOTA viết; các ô name, description, tools, model của tác giả không còn; thêm khối ghi nguồn ở cuối tệp, kèm lời dặn khi chạy trong NAOTA.
  Tác giả có nhắc tới: hook.
  Skill gợi ý: `verification-loop` (gói naota.ecc-code-quality).
- `ecc-code-simplifier`: ở `agents/code-simplifier.md`.
  NAOTA đổi: tên trong gói khác tên gốc `code-simplifier`; phần đầu tệp do NAOTA viết; các ô name, description, tools, model của tác giả không còn; thêm khối ghi nguồn ở cuối tệp, kèm lời dặn khi chạy trong NAOTA.
  Skill gợi ý: `coding-standards` (gói naota.ecc-code-quality).
- `ecc-silent-failure-hunter`: ở `agents/silent-failure-hunter.md`.
  NAOTA đổi: tên trong gói khác tên gốc `silent-failure-hunter`; phần đầu tệp do NAOTA viết; các ô name, description, tools, model của tác giả không còn; thêm khối ghi nguồn ở cuối tệp, kèm lời dặn khi chạy trong NAOTA.
  Skill gợi ý: `error-handling` (gói naota.ecc-code-quality).
- `ecc-performance-optimizer`: ở `agents/performance-optimizer.md`.
  NAOTA đổi: tên trong gói khác tên gốc `performance-optimizer`; phần đầu tệp do NAOTA viết; các ô name, description, tools, model của tác giả không còn; thêm khối ghi nguồn ở cuối tệp, kèm lời dặn khi chạy trong NAOTA.
  Tác giả có nhắc tới: hook.
- `ecc-database-reviewer`: ở `agents/database-reviewer.md`.
  NAOTA đổi: tên trong gói khác tên gốc `database-reviewer`; phần đầu tệp do NAOTA viết; các ô name, description, tools, model của tác giả không còn; thêm khối ghi nguồn ở cuối tệp, kèm lời dặn khi chạy trong NAOTA.
  Skill gợi ý: `database-migrations` (gói naota.ecc-backend-web), `postgres-patterns` (gói naota.ecc-backend-web).
- `ecc-python-reviewer`: ở `agents/python-reviewer.md`.
  NAOTA đổi: tên trong gói khác tên gốc `python-reviewer`; phần đầu tệp do NAOTA viết; các ô name, description, tools, model của tác giả không còn; thêm khối ghi nguồn ở cuối tệp, kèm lời dặn khi chạy trong NAOTA.
  Skill gợi ý: `python-patterns` (gói naota.ecc-backend-web), `python-testing` (gói naota.ecc-backend-web).
- `ecc-typescript-reviewer`: ở `agents/typescript-reviewer.md`.
  NAOTA đổi: tên trong gói khác tên gốc `typescript-reviewer`; phần đầu tệp do NAOTA viết; các ô name, description, tools, model của tác giả không còn; thêm khối ghi nguồn ở cuối tệp, kèm lời dặn khi chạy trong NAOTA.
  Tác giả có nhắc tới: hook.
  Skill gợi ý: `backend-patterns` (gói naota.ecc-backend-web), `coding-standards` (gói naota.ecc-code-quality).
- `ecc-react-reviewer`: ở `agents/react-reviewer.md`.
  NAOTA đổi: tên trong gói khác tên gốc `react-reviewer`; phần đầu tệp do NAOTA viết; các ô name, description, tools, model của tác giả không còn; thêm khối ghi nguồn ở cuối tệp, kèm lời dặn khi chạy trong NAOTA.
  Tác giả có nhắc tới: hook.
  Skill gợi ý: `frontend-patterns` (gói naota.ecc-backend-web).
- `ecc-tdd-guide`: ở `agents/tdd-guide.md`.
  NAOTA đổi: tên trong gói khác tên gốc `tdd-guide`; phần đầu tệp do NAOTA viết; các ô name, description, tools, model của tác giả không còn; thêm khối ghi nguồn ở cuối tệp, kèm lời dặn khi chạy trong NAOTA.
  Skill gợi ý: `python-testing` (gói naota.ecc-backend-web), `tdd-workflow` (gói naota.ecc-code-quality).
- `ecc-refactor-cleaner`: ở `agents/refactor-cleaner.md`.
  NAOTA đổi: tên trong gói khác tên gốc `refactor-cleaner`; phần đầu tệp do NAOTA viết; các ô name, description, tools, model của tác giả không còn; thêm khối ghi nguồn ở cuối tệp, kèm lời dặn khi chạy trong NAOTA.
  Skill gợi ý: `verification-loop` (gói naota.ecc-code-quality).
- `ecc-doc-updater`: ở `agents/doc-updater.md`.
  NAOTA đổi: tên trong gói khác tên gốc `doc-updater`; phần đầu tệp do NAOTA viết; các ô name, description, tools, model của tác giả không còn; thêm khối ghi nguồn ở cuối tệp, kèm lời dặn khi chạy trong NAOTA.
  Skill gợi ý: `codebase-onboarding` (gói naota.ecc-code-quality).
- `ecc-e2e-runner`: ở `agents/e2e-runner.md`.
  NAOTA đổi: tên trong gói khác tên gốc `e2e-runner`; phần đầu tệp do NAOTA viết; các ô name, description, tools, model của tác giả không còn; thêm khối ghi nguồn ở cuối tệp, kèm lời dặn khi chạy trong NAOTA.
  Skill gợi ý: `e2e-testing` (gói naota.ecc-backend-web).
- `ecc-docs-lookup`: ở `agents/docs-lookup.md`.
  NAOTA đổi: tên trong gói khác tên gốc `docs-lookup`; phần đầu tệp do NAOTA viết; các ô name, description, tools, model của tác giả không còn; thêm khối ghi nguồn ở cuối tệp, kèm lời dặn khi chạy trong NAOTA.
  Tác giả có nhắc tới: Context7.

"Tác giả có nhắc tới" là những thứ lời dặn gọi tên. Thiếu chúng chưa chắc mục đó không chạy được.

## NAOTA đã làm gì với gói

- Chọn mục nào vào gói và xếp nhóm cho chúng.
- Ở từng tệp lời dặn: những thay đổi ghi theo từng mục ở trên. Chữ trong phần thân vẫn là của tác giả.
- Đổi dấu xuống dòng kiểu Windows thành kiểu Unix cho mọi tệp chữ.

## Cần gì trước khi dùng

- Tác giả viết các mục này cho Claude Code. Công cụ, lệnh, hook hay MCP được nhắc tới có thể không có trên máy bạn. Thiếu thì bỏ qua bước đó, hoặc nối MCP tương ứng ở trang Kết nối.

## Gói không tự đổi theo tác giả

Gói đứng yên ở bản nói trên. Tác giả sửa gì về sau thì gói chưa có, cho tới khi NAOTA ra bản mới của gói.

Lần gần nhất NAOTA xem kho của tác giả là ngày 22/12/2026, ở bản `40de59afeb0e`. Lúc đó:

- Tác giả đã sửa tiếp: `ecc-code-reviewer`, `ecc-security-reviewer`, `ecc-typescript-reviewer`, `ecc-react-reviewer`, `ecc-e2e-runner`.

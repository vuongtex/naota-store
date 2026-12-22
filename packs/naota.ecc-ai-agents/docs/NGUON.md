# Gói `naota.ecc-ai-agents` lấy từ đâu

Các skill trong gói này do **Affaan Mustafa** viết, thuộc dự án ECC (Everything Claude Code), commit `76aaa77df6ad` (bản 2.2.3).
Trang gốc: <https://github.com/affaan-m/ECC>

Bản gốc dùng giấy phép **MIT**. Toàn văn giấy phép đi kèm gói, ở tệp `docs/LICENSE.txt`.

## Từng skill và chỗ của nó ở bản gốc

- `agentic-os`: thư mục `skills/agentic-os`.
- `continuous-agent-loop`: thư mục `skills/continuous-agent-loop`.
- `loop-design-check`: thư mục `skills/loop-design-check`.
- `agent-introspection-debugging`: thư mục `skills/agent-introspection-debugging`.
- `agent-harness-construction`: thư mục `skills/agent-harness-construction`.
- `agent-security-hardening`: thư mục `skills/agent-security-hardening`.
- `cost-aware-llm-pipeline`: thư mục `skills/cost-aware-llm-pipeline`.
- `prompt-caching-strategy`: thư mục `skills/prompt-caching-strategy`.
- `eval-harness`: thư mục `skills/eval-harness`.
- `santa-method`: thư mục `skills/santa-method`.
- `iterative-retrieval`: thư mục `skills/iterative-retrieval`.
- `token-budget-advisor`: thư mục `skills/token-budget-advisor`.

## Naota đã chỉnh gì

- Phần ruột của skill giữ đúng như bản gốc, không dịch: lời hướng dẫn và các tệp đi kèm.
- Mô tả của từng skill được viết lại cho gọn trong 150 ký tự, vì Naota chỉ đọc chừng đó để chọn skill. Mô tả gốc vẫn được giữ ở cuối tệp.
- Có thêm ô `group` để trang Kỹ năng xếp nhóm. Khối `metadata` riêng của ECC được bỏ đi.
- Cuối mỗi `SKILL.md` có một dòng ghi rõ skill lấy từ đâu.

## Đọc trước khi dùng

- ECC viết cho Claude Code. Vì thế có chỗ nhắc tới lệnh `/...`, hook, thư mục `~/.claude`, hay một MCP như Exa, firecrawl, fal.ai, Context7 mà bộ não của bạn chưa có.
- Thiếu thứ nào thì bỏ qua bước đó, hoặc nối MCP tương ứng ở trang Kết nối. Cách làm trong skill vẫn dùng được với mọi bộ não của Naota.

# Gói `naota.ecc-business-agents` lấy từ đâu

Các agent trong gói này do **Affaan Mustafa** viết, thuộc dự án ECC (Everything Claude Code), commit `76aaa77df6ad` (bản 2.2.3).
Trang gốc: <https://github.com/affaan-m/ECC>

Bản gốc dùng giấy phép **MIT**. Toàn văn giấy phép đi kèm gói, ở tệp `docs/LICENSE.txt`.

## Từng agent và chỗ của nó ở bản gốc

- `ecc-marketing`, tên trong Naota là "Chiến lược gia marketing": tệp `agents/marketing-agent.md`.
- `ecc-seo`, tên trong Naota là "Chuyên gia SEO": tệp `agents/seo-specialist.md`.
- `ecc-chanh-van-phong`, tên trong Naota là "Chánh văn phòng": tệp `agents/chief-of-staff.md`.
- `ecc-cham-chat-luong`, tên trong Naota là "Người chấm chất lượng": tệp `agents/agent-evaluator.md`.

## Naota đã chỉnh gì

- Phần lời dặn chính của từng agent giữ đúng như bản gốc, không dịch.
- Phần đầu tệp được viết lại theo mẫu agent của Naota: tên và vai trò bằng tiếng Việt, thêm `tags`, và `skills` chỉ tới skill trong các gói ECC khác của kho. Bộ não chưa cài skill đó thì agent vẫn làm tiếp.
- Tên mỗi agent có thêm chữ `ecc-` ở đầu, để không đè lên agent cùng tên bạn đã có.
- Hai ô `tools` và `model` của Claude Code được bỏ đi. Trong Naota, agent dùng chung bộ công cụ và chạy trên bộ não bạn đang chọn.
- Cuối mỗi agent có một đoạn ngắn của Naota: ghi nguồn, cách trình bày câu trả lời, và nên làm gì khi thiếu skill.

## Đọc trước khi dùng

- ECC viết cho Claude Code. Vì thế có chỗ nhắc tới lệnh `/...`, hook, thư mục `~/.claude`, hay một MCP như Exa, firecrawl, fal.ai, Context7 mà bộ não của bạn chưa có.
- Thiếu thứ nào thì bỏ qua bước đó, hoặc nối MCP tương ứng ở trang Kết nối. Cách làm trong skill vẫn dùng được với mọi bộ não của Naota.

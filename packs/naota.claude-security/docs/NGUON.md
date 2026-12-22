# Gói Claude Security: công cụ đến từ đâu

`claude-security` là plugin quét bảo mật do **Anthropic** làm cho Claude Code. Trang gốc:
<https://github.com/anthropics/claude-plugins-official/tree/main/plugins/claude-security>

Gói này của kho Naota **không chứa tệp nào của Anthropic**. Trong gói chỉ có tờ khai `naota-pack.yaml` và trang này.

## Lúc bạn bấm Cài

- Naota hiện điều khoản giấy phép của Anthropic. Bạn đọc rồi tick ô đồng ý thì mới cài được.
- Sau đó Naota nhờ Claude Code trên máy của bạn tự cài plugin `claude-security` từ kho plugin chính thức của Anthropic (`anthropics/claude-plugins-official`).
- Máy chạy Naota phải có Claude Code. Chưa có thì cài Claude Code ở trang Chọn Models trước, rồi bấm Cài lại.
- Plugin nằm trong Claude Code, không nằm trong bộ não của bạn. Nó chỉ chạy khi Naota dùng Claude Code làm bộ não.

## Giấy phép

Plugin theo giấy phép độc quyền của Anthropic:
<https://github.com/anthropics/claude-plugins-official/blob/main/plugins/claude-security/LICENSE>

- Anthropic chỉ cho cài, chạy và sửa plugin để dùng nội bộ, cùng sản phẩm của Anthropic như Claude Code.
- Không được đưa plugin cho người khác, không bán, không phát lại.
- Không được dùng nó với sản phẩm không phải của Anthropic.

Vì vậy Naota không phát lại plugin này. Khi Naota chạy bằng bộ não khác (ChatGPT, Gemini...), đừng dùng plugin này.

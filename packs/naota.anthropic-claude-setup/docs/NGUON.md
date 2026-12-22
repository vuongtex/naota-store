# Gói `naota.anthropic-claude-setup` lấy từ đâu

Các skill trong gói này do **Anthropic** viết, thuộc kho plugin chính thức claude-plugins-official.
Trang gốc: <https://github.com/anthropics/claude-plugins-official>

Bản gốc dùng giấy phép **Apache-2.0**. Toàn văn giấy phép đi kèm gói, ở tệp `docs/LICENSE.txt`.

## Từng skill và chỗ của nó ở bản gốc

- `skill-creator`: thư mục `plugins/skill-creator/skills/skill-creator`.
- `claude-automation-recommender`: thư mục `plugins/claude-code-setup/skills/claude-automation-recommender`.
- `claude-md-improver`: thư mục `plugins/claude-md-management/skills/claude-md-improver`.
- `writing-hookify-rules`: thư mục `plugins/hookify/skills/writing-rules` (đổi tên thư mục, xem mục dưới).

## Naota đã chỉnh gì

- Phần ruột của skill giữ đúng như bản gốc, không dịch: lời hướng dẫn và các tệp đi kèm.
- Mô tả nào dài quá 150 ký tự thì được viết ngắn lại. Naota chỉ đọc 150 ký tự đầu để chọn skill, phần thừa sẽ bị bỏ mất. Mô tả gốc vẫn được giữ ở cuối tệp.
- Phần đầu `SKILL.md` có thêm ô `group`, để trang Kỹ năng xếp skill theo nhóm.
- Cuối mỗi `SKILL.md` có một dòng ghi rõ skill lấy từ đâu.
- Thư mục `writing-rules` của hookify mang tên mới `writing-hookify-rules`, cho rõ nó thuộc hookify.

## Công cụ quét bảo mật `claude-security` đã sang gói riêng

Bản cũ của gói này có thêm skill `claude-security`. Skill đó nay đã bỏ khỏi gói. Cả 4 skill còn lại đều theo giấy phép Apache-2.0.

Lý do: plugin `claude-security` của Anthropic không theo Apache-2.0. Đó là phần mềm độc quyền, chỉ được dùng cùng sản phẩm của Anthropic, và cấm phát lại. Muốn dùng nó thì cài gói riêng **Claude Security** (`naota.claude-security`) trong Kho. Gói đó không chứa tệp nào của Anthropic: Claude Code trên máy bạn tự cài plugin từ kho chính thức của Anthropic.

## Đọc trước khi dùng

- Skill viết cho máy của tác giả gốc. Có skill cần một chương trình dòng lệnh hay một biến môi trường mà máy bạn chưa có. Đọc phần `## Prerequisites` của skill đó trước khi chạy.

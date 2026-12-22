# Naota Gate (gói `naota.gate`)

Gói này mở một cổng để **ChatGPT, Claude và các AI khác** làm việc cùng Naota.

Bạn vẫn chat trên chatgpt.com hay claude.ai như mọi ngày. Khi cần, AI bên đó tự gọi sang Naota: xem số liệu bán hàng, đọc brain, đặt nhắc lịch, gửi tin Zalo...

AI bên đó còn **đọc được hội thoại trên Naota và nhắn vào khung chat** giống như bạn gõ (có từ bản 2.0.0). Ví dụ bạn nói với ChatGPT:

> "Đọc hội thoại Viết Web trên Naota, rồi khuyên anh nên làm gì tiếp."

ChatGPT đọc rồi cho bạn lời khuyên. Bạn gật đầu ngay trong ChatGPT, nó nhắn vào đúng hội thoại "Viết Web" để Naota làm tiếp. Mở Naota ra, bạn thấy tin đó có nhãn **từ ChatGPT**. Bạn xem Naota trả lời từng chữ, muốn dừng thì bấm **Dừng**. Lần sau Naota vẫn nhớ việc này.

> Gói này trước đây tên là **Naota trong ChatGPT** (`naota.naota-trong-chatgpt`). Máy nào đang có gói cũ sẽ thấy Naota Gate là bản cập nhật. Kết nối cũ, mức quyền và địa chỉ đã dán vào ChatGPT vẫn giữ nguyên, bạn không phải nối lại.

---

## Gói gồm những gì

Gói có một plugin tên `naota-gate`. Plugin này lo phần đăng nhập OAuth, cấp địa chỉ MCP cho ChatGPT và Claude, và có một trang cài đặt riêng.

AI bên ngoài dùng được mọi công cụ Naota đang có (các kết nối, brain, nhắc lịch, việc trên bảng Kanban, plugin). Ngoài ra nó có thêm năm công cụ chỉ cổng này mới có:

| Công cụ | Dùng để | Mức quyền cần có |
|---|---|---|
| `naota_chat_find` | Tìm hội thoại theo tên hay theo nội dung | Mức nào cũng được |
| `naota_chat_read` | Đọc mấy tin mới nhất của một hội thoại | Mức nào cũng được |
| `naota_chat_send` | Nhắn vào hội thoại cho Naota làm, rồi chờ Naota trả lời | Chỉ Toàn quyền |
| `naota_chat_result` | Lấy câu trả lời khi Naota làm lâu | Mức nào cũng được |
| `naota_chat_note` | Ghi vào Naota những gì bạn vừa hỏi và vừa chốt bên ChatGPT hay Claude | Tự làm có giới hạn, hoặc Toàn quyền |

## Trước khi bắt đầu, bạn cần

- **Naota bản 1.1.0 trở lên.** Bản cũ hơn sẽ tự tắt gói và ghi rõ lý do lúc cài.
- **Gói trả tiền** của ChatGPT (Plus, Pro, Business, Enterprise, Edu) hoặc của Claude (Pro, Max, Team, Enterprise).
- **Một máy tính** để cài lần đầu.
- **Địa chỉ https cho Naota.** ChatGPT và Claude không nhận địa chỉ dạng `http://12.34.56.78:7777`. Bạn gắn tên miền riêng trước, ở Cài đặt, mục Giọng nói, thương hiệu và truy cập.
- **Mật khẩu quản trị cho Naota.** Bước cho phép cần bạn đăng nhập. Chưa đặt mật khẩu thì cổng này đóng.

---

## Bước 1: Cài gói và chép địa chỉ

1. Mở **Naota Store**, tìm **Naota Gate**, bấm cài và đồng ý cho chạy mã.
2. Vào trang **Plugin**, tìm thẻ **Naota Gate**, bấm **Mở trang**.
3. Bấm **Chép** để chép địa chỉ. Địa chỉ trông như `https://ten-mien-cua-ban/ext/naota-gate/mcp`.

## Bước 2a: Nối với ChatGPT

1. Nếu dùng gói **Business**: người quản trị vào **Workspace settings, Permissions & roles, Connected data** và bật **Create custom MCP connectors**.
2. Trên chatgpt.com (dùng máy tính), vào **Settings, Apps & Connectors, Advanced settings** và bật **Developer mode**.
3. Quay lại **Apps & Connectors**, bấm **Create**, rồi điền:

| Ô | Bạn điền |
|---|---|
| Name | `Naota` |
| MCP Server URL | địa chỉ vừa chép ở bước 1 |
| Authentication | chọn **OAuth** |

4. Tích ô xác nhận bạn tin connector này, rồi bấm **Create**.

## Bước 2b: Nối với Claude

1. Trên claude.ai hoặc app Claude Desktop, vào **Settings, Connectors**, bấm **Add custom connector**.
2. Đặt tên là `Naota`, dán địa chỉ đã chép ở bước 1, bấm **Add**.
3. Bấm **Connect** ở connector vừa tạo.

Với gói Team hoặc Enterprise, chủ tổ chức thêm connector trong phần quản trị trước. Sau đó mỗi thành viên chỉ cần bấm Connect.

> Tên các mục có thể khác một chút tùy bản ChatGPT hay Claude. Bạn cứ tìm chữ "Connectors" trong Settings.

## Bước 3: Bấm Cho phép

ChatGPT hoặc Claude sẽ mở một trang của Naota.

- Nếu trình duyệt chưa đăng nhập Naota, trang đó hiện ô đăng nhập luôn. Bạn đã bật mã 2 lớp thì có thêm ô nhập mã.
- Trang tiếp theo ghi rõ AI đó được làm gì và đang ở mức quyền nào. Bạn bấm **Cho phép**.

## Bước 4: Bắt đầu dùng

Bật connector Naota trong khung chat:

- ChatGPT: bấm dấu **+**, chọn **Developer mode**, bật **Naota**.
- Claude: bấm nút công cụ, bật **Naota**.

Rồi thử nói:

- "Trên Naota mấy hôm nay có những hội thoại nào?"
- "Đọc hội thoại Viết Web trên Naota, rồi khuyên anh nên làm gì tiếp."
- "Được, bảo Naota làm theo phương án 2."
- "Ghi lại vào Naota những gì mình vừa chốt."

### Để Naota biết bạn đã bàn gì bên ChatGPT, Claude (cần Naota 1.2.0)

Naota không xem được lịch sử chat trên chatgpt.com hay claude.ai. Vì vậy AI bên đó **tự ghi lại** phần quan trọng: bạn hỏi gì, đã chốt gì, vì sao chốt. Nó chỉ ghi khi bạn vừa quyết một việc, không ghi sau từng câu.

- Mỗi cuộc chat bên đó có một hội thoại riêng trong Lịch sử của Naota, ví dụ **Từ ChatGPT: Kế hoạch Tết**.
- Phần ghi này **không tốn hạn mức** bộ não của Naota, nhưng vẫn vào trí nhớ của Naota. Lần sau bạn hỏi, Naota nhớ bạn đã quyết gì.
- Muốn ghi vào một hội thoại đã có trên Naota (ví dụ "Viết Web"), bạn bảo AI đó: "ghi vào hội thoại Viết Web trên Naota".
- Muốn có đủ lịch sử chat nguyên văn thì xuất dữ liệu ra: ChatGPT ở Settings, Data controls, Export; Claude ở Settings, Privacy, Export data. Rồi đưa tệp đó cho Naota đọc.

Khi Naota làm lâu, AI bên kia sẽ báo là kết quả hiện trên khung chat của Naota. Lúc nào muốn nó đọc lại, bạn nhắn nó **"xem tiếp"**.

---

## Mức quyền

Bạn chọn mức quyền trên trang của gói (trang Plugin, bấm **Mở trang**). Đổi xong là có hiệu lực ngay, không cần nối lại.

| Mức | AI bên ngoài được làm gì |
|---|---|
| **Toàn quyền** (mặc định) | Đọc dữ liệu, nhắn vào khung chat cho Naota làm, và làm việc thật như gửi tin, tạo đơn, đăng bài |
| **Tự làm có giới hạn** | Đọc dữ liệu, đọc hội thoại, ghi lại và viết bản nháp. Không nhắn vào khung chat, không làm việc gì ra bên ngoài |
| **Chỉ đọc và gợi ý** | Chỉ đọc, kể cả đọc hội thoại. Không ghi file, không ghi lại, không nhắn vào khung chat |

Naota tự chặn theo mức bạn chọn. AI bên ngoài không tự nâng quyền lên được.

## Ngắt kết nối

- **Tạm nghỉ:** tắt gói **Naota Gate** trong Naota Store. Kết nối vẫn còn đó, bật lại là dùng tiếp.
- **Ngắt hẳn:** bấm **Ngắt mọi kết nối** trên trang của gói. Muốn dùng lại thì làm lại từ bước 2.
- **Gỡ gói:** gỡ trong Naota Store. Mọi địa chỉ của gói mất luôn cùng lúc.

---

## Nên biết trước

- **AI bên ngoài không tự quay lại tìm bạn.** Nó chỉ đọc được câu trả lời của Naota trong lúc nó đang trả lời bạn. Việc dài thì kết quả luôn nằm trên khung chat của Naota. Khi cần, bạn nhắn AI kia "xem tiếp".
- **Tin nhắn vào khung chat tốn hạn mức bộ não của Naota.** Lượt đó chạy bằng model bạn đã chọn cho Naota (Claude Code, Codex...), giống như khi bạn tự gõ. Phần trò chuyện, tư vấn bên ChatGPT hay Claude thì tính vào gói bên đó.
- **AI chỉ nhắn được vào hội thoại của chính bạn** (khung Trò chuyện, chat với Cộng sự). Hội thoại với khách và nhóm chat thì AI bên ngoài không đọc được, không nhắn được.
- **Các công cụ khác (ngoài khung chat) làm trên brain bạn mở gần nhất.** Kết quả mỗi lần đều ghi rõ là brain nào. Còn tin nhắn vào khung chat thì chạy trên brain của chính hội thoại đó.

## Khi gặp trục trặc

| Bạn thấy gì | Vì sao | Cách xử lý |
|---|---|---|
| Không thấy mục Developer mode (ChatGPT) | Đang dùng gói miễn phí, hoặc đang ở app điện thoại | Dùng gói trả tiền, mở chatgpt.com trên máy tính |
| Không thấy nút Add custom connector (Claude) | Đang dùng gói miễn phí, hoặc tổ chức chưa cho phép | Dùng gói trả tiền, hoặc hỏi chủ tổ chức |
| Báo không kết nối được server | Địa chỉ chưa phải https, gói đang tắt, hoặc Naota chưa có mật khẩu | Xem lại mục "Trước khi bắt đầu" và bước 1 |
| AI báo cần Toàn quyền khi nhắn vào khung chat | Gói đang ở mức thấp hơn | Nâng mức quyền trên trang của gói |
| Trang Naota báo "Yêu cầu này đã quá hạn" | Trang Cho phép để mở quá 10 phút | Nối lại từ ChatGPT hoặc Claude |
| Đang dùng tốt, tự nhiên bắt nối lại | 30 ngày không dùng, hoặc đã bấm Ngắt mọi kết nối | Nối lại |

## An toàn

- Mã đăng nhập (token) chỉ lưu ở dạng đã băm, trong thư mục riêng của gói, không nằm trong brain. Ai lấy được tệp đó cũng không dùng được.
- Cổng chỉ gửi mã cho đúng máy của OpenAI (`chatgpt.com`, `*.openai.com`), của Anthropic (`claude.ai`, `claude.com`), hoặc máy của chính bạn (`localhost`, cho Claude Code và Claude Desktop). Kẻ gian tự đăng ký một kết nối trỏ về máy của họ thì không nhận được mã.
- Token của gói này khác hẳn token mà Claude Code và Codex dùng. Ngắt bên này không ảnh hưởng bên kia.
- Token làm mới được đổi sau mỗi lần dùng. Nếu một token cũ bị dùng lại, Naota thu hồi cả chuỗi và bắt bạn cho phép lại.

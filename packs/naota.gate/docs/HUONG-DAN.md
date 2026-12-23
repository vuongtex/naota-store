# Cho ChatGPT và Claude dùng NAOTA của bạn

Nối xong, bạn vẫn ngồi trong ChatGPT hoặc Claude như mọi ngày, còn AI dùng được công cụ trong NAOTA. NAOTA đã nối với đâu thì AI dùng được tới đó. Dữ liệu AI đọc được sẽ sang bên ChatGPT hoặc Claude.

Bạn không phải chép mã bí mật nào. Chỉ dán một địa chỉ và bấm đồng ý một lần.

## Cần có trước

- **Mật khẩu cho NAOTA.** Đặt ở trang **Tài khoản**. Nhờ nó, NAOTA biết người bấm đồng ý đúng là bạn.
- **Tên miền có `https://`.** Gắn trong phần cài đặt của NAOTA. ChatGPT và Claude không vào được địa chỉ kiểu `http://localhost`.

Thiếu thứ nào, trang Naota Gate báo ngay ở đầu trang.

## Lấy địa chỉ

1. Trong NAOTA, mở trang Kết nối, tìm thẻ Naota Gate, bấm biểu tượng mở trang ở góc thẻ.
2. Bấm **Chép địa chỉ**.

Địa chỉ có dạng này, chỉ khác phần tên miền:

```
https://ten-mien-cua-ban/ext/naota-gate/mcp
```

Người khác biết địa chỉ cũng chưa vào được. Phải có bạn đăng nhập và đồng ý.

## Chọn mức quyền trước khi nối

Lúc mới cài, mức đang bật là **Được làm hết**. Đổi ngay trên trang Naota Gate:

| Mức | AI làm được gì |
|---|---|
| **Chỉ xem** | Đọc rồi trả lời bạn. Không ghi, không gửi, không sửa |
| **Viết nháp** | Thêm ghi chép, soạn sẵn. Không gửi, không đăng ra ngoài |
| **Được làm hết** | Làm thật: gửi tin cho khách, đăng bài, sửa, xoá |

Tin đã gửi cho khách thì không lấy lại được. Mới dùng thì chọn **Chỉ xem** vài hôm rồi hãy nâng lên.

Mức này áp dụng chung cho mọi AI đã nối, có hiệu lực từ lần AI gọi tiếp theo.

## Nối với Claude

Gói nào của Claude cũng nối được. Gói miễn phí thêm được một kết nối.

1. Mở [claude.ai/customize/connectors](https://claude.ai/customize/connectors).
2. Bấm **Add**, rồi **Add custom connector**.
3. Dán địa chỉ, bấm **Continue**. Phần đăng nhập để nguyên **OAuth**, bấm **Add**.
4. Bấm **Connect**. Trang NAOTA hiện ra, đăng nhập nếu được hỏi, đọc kỹ rồi bấm **Đồng ý cho vào**.

Khi chat, bấm dấu **+** ở góc dưới, chọn **Connectors** và bật NAOTA.

Gói Team hoặc Enterprise: người quản lý thêm địa chỉ ở **Organization settings**, mục **Connectors**. Sau đó từng người bấm **Connect**.

## Nối với ChatGPT

Làm trên máy tính, không làm trên điện thoại.

1. Mở [chatgpt.com/plugins](https://chatgpt.com/plugins).
2. Bấm dấu cộng, chọn **Add custom MCP server**.
3. Đặt tên là NAOTA. Dán địa chỉ vào ô **Server URL**.
4. Phần đăng nhập chọn **OAuth**.
5. Đọc cảnh báo, đánh dấu **I understand and want to continue**, bấm **Create as a plugin**.
6. Trang NAOTA hiện ra, bấm **Đồng ý cho vào**. ChatGPT bảo cài thì bấm cài.

Khi chat, gõ `@` rồi chọn NAOTA.

**Không thấy nút Add custom MCP server?** OpenAI ghi tính năng này dành cho gói Business, Enterprise và Edu. Gói Plus, Pro thì chưa chắc có. Đọc [trang trợ giúp của OpenAI](https://help.openai.com/en/articles/12584461-developer-mode-and-mcp-apps-in-chatgpt-beta) trước khi nâng gói.

*Tên nút và gói của Claude, ChatGPT được xem lại ngày 23/12/2026, sau đó có thể đổi.*

## Nối với Claude Code

Phần này cho người viết phần mềm. Chạy lệnh dưới đây với tên miền của bạn:

```
claude mcp add --transport http naota https://ten-mien-cua-ban/ext/naota-gate/mcp
```

Mở Claude Code, gõ `/mcp`, chọn naota rồi đăng nhập trên trình duyệt.

Claude Code có thể hỏi bạn có bật Naota Sync không. Bật thì các cuộc trò chuyện ở đó tự lưu về NAOTA. Việc này cần mức **Viết nháp** trở lên.

## Trước khi bấm Đồng ý cho vào

- Chỉ đồng ý khi **chính bạn** vừa bấm kết nối. Ai gửi đường dẫn xin phép cho bạn thì bấm **Từ chối**.
- Tên ứng dụng do nó tự khai, đừng tin. Nhìn dòng **Quyền sẽ gửi tới**: ChatGPT phải là chatgpt.com hoặc openai.com, Claude phải là claude.ai hoặc claude.com.
- Dòng đó ghi `localhost` là một phần mềm trên máy bạn đang xin. Bạn không mở phần mềm nào như Claude Code thì từ chối.

## Thử vài câu

- "Dùng NAOTA tìm cuộc trò chuyện về đổi hàng, tóm tắt ba ý chính."
- "Dùng NAOTA lưu lại điều vừa chốt: đổi hàng trong 7 ngày, khách chịu phí gửi." Cần mức **Viết nháp** trở lên.
- "Nhắn vào NAOTA nhờ soạn lịch đăng bài tuần tới." Cần mức **Được làm hết**.

**Có tốn hạn mức AI của NAOTA không?** AI nhắn vào khung chat của NAOTA thì tốn, như chính bạn nhắn. Lưu ghi chép hay đọc lại cuộc trò chuyện thì không.

**Mọi cuộc chat có tự sang NAOTA không?** Với ChatGPT và Claude thì không. Muốn giữ điều gì, hãy bảo AI lưu.

**Có nhiều bộ não?** Chọn bộ não mặc định ở thẻ Naota Gate trong trang Kết nối, hoặc nói tên bộ não trong câu nhờ.

## Ngắt mọi AI

Mở trang Naota Gate, bấm **Ngắt tất cả**, rồi **Ngắt hết**.

- Mọi AI đã nối mất quyền vào NAOTA ngay, kể cả đang mở ở máy khác. Lời xin phép đang chờ cũng bị bỏ.
- NAOTA vẫn chạy, dữ liệu và mức quyền còn nguyên.
- Việc AI đã làm, như tin đã gửi, không tự rút lại.

Hãy ngắt khi mất điện thoại, bán máy cũ, có người dùng chung tài khoản nghỉ việc, hoặc thấy gì lạ. Muốn dùng lại, xoá kết nối cũ bên ChatGPT hoặc Claude rồi thêm lại.

## Khi bị kẹt

| Đang gặp | Làm gì |
|---|---|
| ChatGPT hoặc Claude không gọi được địa chỉ | Tắt wifi trên điện thoại rồi mở NAOTA bằng tên miền. Không mở được là tên miền hoặc máy chủ có lỗi |
| **Cửa đang đóng vì NAOTA chưa có mật khẩu** | Đặt mật khẩu ở trang **Tài khoản** |
| **NAOTA không nhận ra ứng dụng này** | Có thể bạn đã ngắt hết trước đó. Xoá kết nối cũ bên AI rồi thêm lại |
| **Lượt xin phép này đã hết hạn** | Mỗi lượt có hạn 10 phút, dùng một lần. Quay lại ChatGPT hoặc Claude bấm kết nối lại |
| AI đòi kết nối lại | Hơn 30 ngày không dùng thì hết hạn. Bấm kết nối và đồng ý lần nữa |
| AI nói không có công cụ để gửi hay ghi | Xem lại mức quyền trên trang Naota Gate |
| AI trả lời mà không dùng NAOTA | Bật NAOTA trong cuộc chat đó và viết rõ "dùng NAOTA" |
| Vừa đổi tên miền | Thêm lại kết nối bằng địa chỉ mới |

## Từ bản cũ "Naota trong ChatGPT"

Bạn không phải nối lại. Địa chỉ cũ, kết nối và mức quyền giữ nguyên. Khi thêm AI mới thì dùng địa chỉ mới.

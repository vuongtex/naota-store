# Cho ChatGPT và Claude dùng NAOTA của bạn

Bạn đang hỏi ChatGPT cách trả lời một khách khó tính. Nó viết hay, nhưng nó không biết khách đó đã mua gì của bạn. NAOTA thì biết.

Naota Gate nối hai bên lại. Bạn vẫn ngồi trong ChatGPT hoặc Claude như mọi ngày, còn AI thì dùng được những công cụ có trong NAOTA. NAOTA đã nối với đâu thì AI dùng được tới đó.

Bạn không phải mua khoá hay chép mã bí mật nào. Chỉ có một địa chỉ để dán và một lần bấm đồng ý.

## Xem trước khi nối: máy bạn đủ hai thứ này chưa?

**Mật khẩu cho NAOTA.** Nhờ mật khẩu, NAOTA biết người bấm đồng ý đúng là bạn. Chưa có thì mở NAOTA, vào trang **Tài khoản của bạn** để đặt.

**Địa chỉ web bắt đầu bằng `https://`.** ChatGPT và Claude ở trên mạng, nên chúng cần một địa chỉ an toàn để tìm tới NAOTA. Bạn gắn tên miền ở trang **Tuỳ chỉnh**. Địa chỉ kiểu `http://localhost` chỉ máy bạn mở được, hai bên kia thì không.

Thiếu thứ nào, trang Naota Gate sẽ báo ngay ở đầu trang.

## Lấy địa chỉ

1. Trong NAOTA, mở trang **Kết nối dữ liệu**, tìm thẻ Naota Gate, bấm **Mở trang Naota Gate**.
2. Bấm **Chép địa chỉ**.

Địa chỉ có dạng như sau, chỉ khác phần tên miền:

```
https://ten-mien-cua-ban/ext/naota-gate/mcp
```

Biết địa chỉ thôi thì chưa vào được. Phải có bạn đăng nhập và đồng ý.

## Nối với Claude

Theo trang trợ giúp của Claude, tính năng này có ở mọi gói. Gói miễn phí thêm được một kết nối.

1. Mở [claude.ai/customize/connectors](https://claude.ai/customize/connectors).
2. Bấm **Add**, rồi **Add custom connector**.
3. Dán địa chỉ, bấm **Continue**. Phần đăng nhập để nguyên là **OAuth**, rồi bấm **Add**.
4. Bấm **Connect**. Trang của NAOTA hiện ra. Bạn đăng nhập nếu được hỏi, đọc kỹ, rồi bấm **Đồng ý cho vào**.

Trong khung chat, bấm dấu **+** ở góc dưới, chọn **Connectors** và bật NAOTA lên.

Bạn dùng gói Team hoặc Enterprise? Người quản lý phải thêm địa chỉ trong **Organization settings**, mục **Connectors**. Sau đó từng người mới bấm **Connect**.

## Nối với ChatGPT

Bạn làm trên máy tính, không làm trên điện thoại.

1. Mở [chatgpt.com/plugins](https://chatgpt.com/plugins).
2. Bấm dấu cộng, chọn **Add custom MCP server**.
3. Gõ tên, ví dụ NAOTA. Dán địa chỉ vào ô **Server URL**.
4. Phần đăng nhập chọn **OAuth**.
5. Đọc cảnh báo của ChatGPT, đánh dấu **I understand and want to continue**, rồi bấm **Create as a plugin**.
6. Khi trang NAOTA hiện ra, bấm **Đồng ý cho vào**. Nếu ChatGPT bảo cài thì bạn bấm cài.

Trong khung chat, gõ `@` rồi chọn NAOTA.

**Không thấy nút Add custom MCP server?** Trang trợ giúp của OpenAI ghi tính năng này dành cho gói Business, Enterprise và Edu. Với các gói cá nhân như Plus hay Pro, chúng tôi chưa chắc, vì OpenAI đã đổi nhiều lần. Trước khi nâng gói, bạn hãy đọc [trang trợ giúp của OpenAI](https://help.openai.com/en/articles/12584461-developer-mode-and-mcp-apps-in-chatgpt-beta).

*Tên nút và gói ở hai phần trên được xem lại ngày 23/12/2026. Hai bên có thể đổi sau đó.*

## Nối với Claude Code

Phần này cho người viết phần mềm. Chạy lệnh dưới đây với địa chỉ của bạn:

```
claude mcp add --transport http naota https://ten-mien-cua-ban/ext/naota-gate/mcp
```

Mở Claude Code, gõ `/mcp`, chọn naota rồi đăng nhập trên trình duyệt. Nối xong, Claude Code có thể hỏi bạn có muốn bật Naota Sync không. Bật lên thì các cuộc trò chuyện ở đó tự lưu về NAOTA. Muốn bật được, mức quyền phải là **Viết nháp** hoặc **Được làm hết**. Đang để **Chỉ xem** thì bạn nâng mức trước (xem phần dưới).

## Quyết định AI được làm tới đâu

Đây là phần quan trọng nhất. Lúc mới cài, mức đang bật là **Được làm hết**.

| Mức | AI làm được gì | Hợp với ai |
|---|---|---|
| **Được làm hết** | Làm việc thật: gửi tin cho khách, đăng bài, sửa, xoá | Bạn đã quen và muốn giao hẳn việc |
| **Viết nháp** | Xem dữ liệu, ghi chép, soạn sẵn. Không gửi ra ngoài | Bạn muốn tự tay bấm gửi |
| **Chỉ xem** | Đọc rồi trả lời bạn | Bạn mới dùng thử |

Tin đã gửi cho khách thì không lấy lại được. Nếu còn lo, hãy chọn **Chỉ xem** vài hôm rồi nâng lên.

Bạn đổi mức ngay trên trang Naota Gate. Mức mới áp dụng từ lần AI gọi tiếp theo và áp dụng cho mọi AI đã nối.

## Bạn có thể nhờ những gì?

Vài câu mẫu, bạn sửa theo việc của mình:

- "Dùng NAOTA tìm cuộc trò chuyện về đổi hàng, rồi tóm tắt ba ý chính cho tôi."
- "Dùng NAOTA lưu lại những gì mình vừa chốt: đổi hàng trong 7 ngày, khách chịu phí gửi." Câu này cần mức **Viết nháp** trở lên.
- "Nhắn vào NAOTA nhờ nó soạn lịch đăng bài tuần tới." Câu này cần mức **Được làm hết**.

**Việc nào tốn hạn mức của NAOTA?** Khi AI nhắn vào khung chat, NAOTA phải suy nghĩ và trả lời, nên tốn hạn mức AI của NAOTA giống như chính bạn nhắn. Lưu ghi chép hay đọc lại cuộc trò chuyện thì không tốn.

**ChatGPT và Claude có tự gửi mọi cuộc chat sang NAOTA không?** Không. NAOTA chỉ nhận những gì AI chủ động gửi qua công cụ. Muốn giữ điều gì, bạn hãy bảo nó lưu.

**Bạn có nhiều bộ não?** Ở thẻ Naota Gate trong trang **Kết nối dữ liệu**, hãy chọn bộ não mặc định. Bạn cũng có thể nói luôn tên bộ não trong câu nhờ.

## Trước khi bấm Đồng ý

Người lạ biết địa chỉ cũng có thể gửi lời xin phép. Vì vậy:

- Chỉ đồng ý khi **chính bạn** vừa bấm kết nối. Ai gửi đường dẫn xin phép cho bạn thì hãy từ chối.
- Đừng chỉ nhìn tên ứng dụng, vì tên do nó tự khai. Hãy nhìn dòng **Quyền sẽ gửi tới**. ChatGPT thì phải là địa chỉ của chatgpt.com hoặc openai.com. Claude thì là claude.ai hoặc claude.com.
- Dòng đó ghi `localhost` nghĩa là một phần mềm trên chính máy bạn đang xin. Không mở phần mềm nào như Claude Code thì hãy từ chối.

## Đóng cửa với mọi AI, chỉ hai lần bấm

Mở trang Naota Gate, bấm **Ngắt tất cả**, rồi **Ngắt hết**. Sau đó:

- ChatGPT, Claude và mọi AI đã nối không xem hay làm được gì trong NAOTA nữa, kể cả khi chúng đang mở ở máy khác.
- Lời xin phép nào còn đang chờ cũng bị bỏ.
- NAOTA của bạn vẫn chạy như thường. Dữ liệu còn nguyên, mức quyền bạn chọn cũng còn nguyên.
- Việc AI đã làm trước đó, như tin đã gửi, thì không tự rút lại.

Hãy ngắt khi bạn mất điện thoại, bán máy cũ, có người nghỉ việc từng dùng chung tài khoản, hoặc thấy có gì lạ. Muốn dùng lại, bạn xoá kết nối cũ bên ChatGPT hoặc Claude rồi thêm lại.

## Đang bị kẹt? Tìm đúng câu của bạn

| Chuyện đang gặp | Làm ngay việc này |
|---|---|
| ChatGPT hoặc Claude báo không gọi được địa chỉ | Mở NAOTA bằng tên miền trên điện thoại, tắt wifi. Không mở được thì tên miền hoặc máy chủ đang có lỗi |
| Trang báo **Cửa đang đóng vì NAOTA chưa có mật khẩu** | Đặt mật khẩu ở trang **Tài khoản của bạn** |
| **NAOTA không nhận ra ứng dụng này** | Bạn đã ngắt hết trước đó. Xoá kết nối cũ bên AI rồi thêm lại |
| **Lượt xin phép này đã hết hạn** | Mỗi lượt có hạn 10 phút và dùng một lần. Quay lại ChatGPT hoặc Claude bấm kết nối lại |
| AI đòi kết nối lại | Hơn 30 ngày không dùng thì kết nối tự hết hạn. Bạn bấm kết nối và đồng ý lần nữa |
| AI nói không có công cụ để gửi hay để ghi | Xem lại mức quyền trên trang Naota Gate |
| AI trả lời mà không đụng tới NAOTA | Bật NAOTA trong cuộc chat đó và viết rõ "dùng NAOTA" trong câu nhờ |
| Vừa đổi tên miền | Kết nối đã lưu còn giữ địa chỉ cũ. Thêm lại bằng địa chỉ mới |

## Bạn đang dùng bản cũ "Naota trong ChatGPT"?

Bạn không phải nối lại. Địa chỉ cũ, các kết nối đang có và mức quyền đều được giữ nguyên khi lên bản này. Chỉ lần sau thêm một AI mới thì bạn mới cần địa chỉ mới.

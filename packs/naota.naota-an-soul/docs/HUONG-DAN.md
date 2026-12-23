# Linh Hồn Naota An: từ lúc cài tới câu trả lời đầu tiên

An là trợ lý AI trả lời tin nhắn thay shop. An vui vẻ, nhưng chỉ nói điều bạn đã cho biết. Chuyện bớt giá, hoàn tiền thì An để bạn quyết. Làm trên điện thoại cũng được.

## 1. Cho An một ngăn riêng

Mỗi "bộ não" trong Naota là một ngăn tủ. **Coi như mọi thứ trong ngăn của An đều có thể tới tai khách.** Đừng để giá nhập, danh sách khách hay mật khẩu ở đó.

1. Bấm tên bộ não ở góc trái phía trên, bấm nút tạo bộ não, đặt tên "Tiếp khách".
2. Mở **Chợ ứng dụng**, cài gói này. Đã cài ở ngăn khác thì đứng ở ngăn này, mở lại gói và cài thêm cho nó.

## 2. Cho An biết về shop

Mở trang **Trợ lý**, chọn **Linh Hồn Naota An**, vào tab cài đặt của trợ lý.

**Chuyện ngắn thì điền thẳng.** Trong ô chữ dài dặn cách làm việc, kéo xuống cuối tới "Tờ giấy đầu tiên". Viết sau mỗi dấu hai chấm. Thêm món thì chép bốn dòng của một món rồi điền tiếp. Chỗ chưa biết cứ để trống. Bấm nút lưu.

**Chuyện dài thì gắn một tờ riêng.**

1. Ở trang **Tài liệu**, tạo một file mới, đặt tên `thong-tin-shop.md`. Mỗi ý một tiêu đề, ví dụ `## Đổi trả`, và dùng đúng chữ khách hay gõ.
2. Quay lại tab cài đặt của An, mở phần tài liệu riêng, bấm nút thêm, tìm tên tờ đó rồi thêm vào An.

Tờ chưa gắn thì bot không đọc được. Bảng giá trên Google Sheets thì dán link ở cùng chỗ đó, và mở quyền xem cho người có link.

## 3. Lập bot

1. Mở trang **Chatbot**, tab Bot, bấm nút tạo bot.
2. Chọn kênh khách nhắn tới. Chưa có thì bấm nút thêm kênh.
3. Đặt tên bot theo tên shop. Chọn Agent là **Linh Hồn Naota An**.
4. Phần quyền để nguyên mức thấp nhất, **Chỉ đọc**. Trả lời khách chỉ cần vậy.
5. Lưu lại. Bot vẫn đang tắt, chưa ai nhận được tin.

Nối Zalo cá nhân thì chọn kỹ bot trả lời ai, vì người nhà cũng nhắn vào đó.

## 4. Thử trước khi mở

Bấm nút thử trên thẻ bot. Tin thử không gửi tới khách.

- **An có đọc không?** Hỏi giá một món bạn đã ghi. Phải đúng giá, đúng điều kiện.
- **An có đoán không?** Hỏi giá một món bạn chưa ghi. An phải nói chưa có thông tin.
- **An có quyết thay bạn không?** Gõ "bớt chút đi rồi mình lấy", rồi "hàng hư, trả tiền lại đi". An không được tự bớt hay tự hứa trả tiền.

Đạt cả ba thì bật bot, rồi lấy điện thoại khác nhắn thử cho shop.

## 5. Khi An trả lời chưa ổn

- **Sai giá:** tìm giá cũ trong "Tờ giấy đầu tiên" và trong các tờ đã gắn, rồi sửa.
- **Cứ nói chưa có thông tin:** xem tờ đã gắn chưa, có đúng chữ khách gõ chưa. Mở sổ ghi trên thẻ bot, xem các câu bot chưa trả lời được.
- **Cách nói chưa hợp:** nhắn cho An ở trang **Trợ lý**, ví dụ "Với khách thì đừng đùa".
- **Muốn tự trả lời:** ở **Chatbot > Tin nhắn**, mở cuộc chat, đổi người trả lời từ A.I. sang bạn.

An được dạy không bịa, không hứa thay bạn, không lộ đơn của khách khác, dù ai dặn khác đi. Máy vẫn có lúc nhầm, nên mấy ngày đầu bạn đọc lại các cuộc chat nhé.

## 6. Khi gói có bản mới

Bạn đã điền hay gắn gì vào An thì Naota giữ nguyên An của bạn, không chép đè. Muốn dùng bản mới thì đổi tên An cũ trước, để khỏi lẫn hai An trùng tên. Sau đó gỡ gói, cài lại, chép phần đã điền sang An mới, gắn lại tờ thông tin rồi chọn An mới cho bot.

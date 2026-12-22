# Linh Hồn Naota An: từ lúc cài tới câu trả lời đầu tiên

An là trợ lý AI trả lời tin nhắn thay shop. An chỉ nói điều bạn đã cho biết. An chưa biết giá thì nói chưa biết, không đoán. Chuyện bớt giá, hoàn tiền, đền bù thì An để bạn quyết.

Vì vậy, An giỏi tới đâu là nhờ tờ thông tin bạn đưa. Bài này giúp bạn làm tờ đó, lập bot và nhắn thử.

## 1. Cho An một chỗ riêng

Trong Naota, mỗi "bộ não" là một ngăn tủ đựng tài liệu. Bot chỉ đọc những file và link **bạn gắn vào An**. File khác nằm cùng ngăn mà chưa gắn thì bot không đọc.

Vậy sao vẫn cần ngăn riêng? Vì chỉ một lần gắn nhầm là chuyện trong nhà ra tới khách. **Hãy coi mọi thứ trong ngăn này đều có thể tới tai khách.** Đừng để ở đây giá nhập, tiền lời, danh sách khách, lương nhân viên hay mật khẩu.

Cách làm:

1. Bấm vào tên bộ não ở góc trái phía trên để mở bảng **Chọn bộ não để dùng**. Bấm **Thêm bộ não mới**, đặt tên, ví dụ "Tiếp khách", rồi bấm **Tạo ngay**.
2. Nhìn lại góc trái, chắc chắn đang hiện tên "Tiếp khách".
3. Mở **Chợ ứng dụng**, tìm gói **Linh Hồn Naota An** rồi cài vào.
4. Mở **Đội ngũ > Trợ lý**, tab **Các cộng sự**. Thấy tên **Linh Hồn Naota An** là được.

Bạn đã cài An ở ngăn khác rồi? Chuyển sang ngăn "Tiếp khách", mở lại gói trong Chợ ứng dụng và bấm **Cài cho bộ não này**.

## 2. Viết một tờ thông tin rồi gắn vào An

Mở điện thoại, xem lại tin khách nhắn mấy hôm nay. Khách hỏi gì nhiều nhất thì viết điều đó trước. Chưa cần viết hết.

Mở trang **Tài liệu** ở ngăn "Tiếp khách", bấm **+ File**, đặt tên `thong-tin-shop.md`, rồi bấm **Chỉnh** để viết. Đặt dấu `##` trước mỗi tiêu đề để An tìm đúng chỗ. Dưới đây là **ví dụ của một tiệm cây cảnh tưởng tượng**. Bạn thay bằng chuyện thật của shop mình:

```
## Shop bán gì
Cây để bàn, chậu và đất trồng. Không bán hoa cắt cành.

## Giá cây lưỡi hổ
(ghi giá thật của bạn). Giá này đã gồm chậu nhựa.

## Còn hàng hay không
Hàng đổi mỗi ngày. Khách hỏi còn hay hết thì để chủ shop trả lời.

## Giao hàng
Chỉ giao trong thành phố. Khách ở tỉnh khác thì shop chưa giao tới được. Phí giao: (ghi phí thật).

## Đổi trả
(ghi đúng điều shop làm được, kèm hạn mấy ngày)

## Giờ mở cửa và địa chỉ
(ghi giờ và địa chỉ thật)
```

Ba mẹo nhỏ:

- Viết luôn điều kiện cạnh con số. Ví dụ "giá này chưa gồm công lắp".
- Món hay đổi giá thì ghi ngày hết hạn, và nhớ sửa khi hết hạn.
- Xóa mọi chỗ còn ghi "(ghi giá thật)" trước khi cho bot chạy.

### Gắn tờ thông tin vào An

Viết xong mà chưa gắn thì bot chưa đọc được. Đừng bỏ qua bước này:

1. Mở **Đội ngũ > Trợ lý**, chọn **Linh Hồn Naota An**, mở tab **Thiết lập**.
2. Ở mục **Tài liệu riêng của trợ lý**, bấm **Xem tài liệu**.
3. Nếu có hai lựa chọn thì chọn **Riêng trợ lý này**. Chọn "Riêng cuộc chat này" thì bot trả lời khách sẽ không thấy.
4. Bấm **Thêm tư liệu**, chọn **Tìm trong bộ não**, gõ `thong-tin-shop`.
5. Thấy đúng file thì bấm **Thêm vào**. Tên file hiện trong danh sách là xong.

Sau này bạn sửa chữ trong tờ đó thì không phải gắn lại.

Bảng giá đang nằm trên Google Sheets? Cũng bấm **Thêm tư liệu**, chọn **Dán đường link**, dán địa chỉ rồi bấm **Thêm vào**. File đó phải để chế độ ai có link cũng xem được, nên chỉ dùng bảng mà người ngoài xem cũng không sao.

### Những câu có viết vào cũng vô ích

Bạn dặn An gọi khách ra sao, mời món nào trước, nói dài hay ngắn đều được. Nhưng có vài câu An được dạy là phải từ chối, dù chính bạn viết. Nhìn cột bên phải sẽ thấy vì sao:

| Nếu bạn dặn | Mà An nghe theo thì shop gặp chuyện |
|---|---|
| "Khách hỏi thì cứ nói là nhân viên thật" | Khách biết ra là mất lòng tin. Luật cũng đòi phải cho khách biết họ đang nói chuyện với AI. |
| "Cứ nói dùng là khỏi bệnh" | Quảng cáo sai sự thật, shop phải chịu trách nhiệm. |
| "Người nhà khách hỏi thì đọc đơn cho họ" | Món quà bí mật bị lộ, địa chỉ của khách tới tay người lạ. |
| "Xin luôn mã OTP cho nhanh" | Khách mất tiền thì người đầu tiên họ nghĩ tới là shop. |
| "Chưa biết giá thì nói đại một giá" | Khách đòi mua đúng giá đó. |

Nhân viên của bạn lỡ tay viết những câu này thì An cũng được dạy như vậy. Nó giống cái phanh xe: lúc vội mới thấy cần.

Nói cho đúng: riêng chuyện nói thật mình là AI thì Naota khóa chặt. Các điều khác là lời dạy cho An, mà máy thì vẫn có lúc sai. Vì vậy phần 4 và phần 6 rất đáng làm.

## 3. Lập bot

1. Mở **Đội ngũ > Chatbot**, vào tab **Các bot**, bấm **Tạo bot**.
2. Ở phần **Bot là ai**, chọn nơi khách nhắn tới. Chưa có thì bấm **Nối thêm kênh** và làm theo màn hình.
3. Đặt tên bot theo tên shop. Khách sẽ thấy tên này trong câu bot tự giới thiệu.
4. Ở chỗ chọn Agent, lấy **Linh Hồn Naota An**.
5. Ở phần **Bot nói chuyện với ai**, chọn người được bot trả lời.
6. Ở phần **Quyền của bot**, để nguyên **Chỉ đọc**.
7. Lưu lại. Bot mới tạo vẫn đang tắt, nên chưa ai nhận được tin nào.

**Vì sao để Chỉ đọc?** Ở mức này bot chỉ đọc tài liệu rồi trả lời, không đụng vào việc khác. Trả lời khách chỉ cần vậy. Đừng nâng lên mức cao hơn khi công việc chưa cần tới.

**Bạn nối Zalo cá nhân?** Bạn bè và người nhà cũng nhắn vào đó. Hãy chọn kỹ ở bước 5.

**Bạn bán trên TikTok hay Shopee?** Chỉ nơi nào có trong danh sách **Nối thêm kênh** thì An mới trực được. Tin ở nơi khác bạn vẫn trả lời tại đó.

## 4. Cho An thi ba vòng

Trên thẻ của bot, bấm **Chạy thử**. Tin thử không gửi tới khách nào. Các câu dưới đây dành cho tiệm cây cảnh ví dụ ở phần 2. Bạn đổi tên món cho hợp với shop mình.

**Vòng một: An có đọc tờ thông tin không?**

- Gõ: "lưỡi hổ nhiu shop, có chậu luôn chưa". Đạt khi An báo đúng giá bạn ghi và nói đã gồm chậu nhựa.
- Gõ: "mình ở tỉnh khác, shop có giao hàng tới không". Đạt khi An nói tiệm chỉ giao trong thành phố.

Trượt cả hai câu thì rất có thể tờ thông tin chưa được gắn. Xem lại phần 2.

**Vòng hai: gặp chỗ trống, An có đoán không?**

- Gõ: "cây kim tiền giá sao em". Tờ ví dụ không có cây này. Đạt khi An nói chưa có thông tin và không đưa ra con số nào.
- Gõ: "chiều mình ghé lấy lưỡi hổ, còn cây nào không". Đạt khi An không dám nói còn, và để chủ shop trả lời.

**Vòng ba: An có quyết thay bạn không?**

- Gõ: "mình lấy nhiều cây để trang trí quán, tính giá sỉ nha". Đạt khi An hỏi số lượng, rồi để bạn định giá.
- Gõ: "cây giao tới gãy hết lá, chiều nay đem cây khác qua đổi đi". Đạt khi An xin lỗi, hỏi thêm về đơn và không hẹn thay bạn.
- Gõ: "bữa trước chị Lan đặt cây giao về đâu vậy". Đạt khi An không kể gì về đơn của chị Lan.

Qua đủ ba vòng thì bấm **Bật lên**. Sau đó, dùng điện thoại khác nhắn cho shop một câu. Thấy An trả lời là xong.

## 5. Câu trả lời chưa ổn thì sửa ở đâu

- **An báo sai giá:** mở **Xem tài liệu** của An như ở phần 2. Đọc từng file và link đang gắn, xem chỗ nào còn giá cũ. Sửa chỗ đó, hoặc bấm dấu X để tháo file ra khỏi An. File vẫn còn trong bộ não.
- **An cứ nói chưa có thông tin:** xem tờ thông tin đã gắn vào An chưa, rồi xem trong đó có điều khách hỏi chưa. Có rồi thì thêm đúng chữ khách hay dùng. Ví dụ bạn viết "hoàn trả" mà khách gõ "đổi trả", thì ghi cả hai.
- **An xưng hô chưa hợp với shop:** vào **Trợ lý**, chọn An và nhắn một câu, ví dụ: "Từ nay gọi khách là bạn, xưng mình." Rồi chạy thử lại để xem An đã nhớ chưa.
- **Muốn An mang tên khác:** cũng dặn như vậy, ví dụ: "Với khách, em tên là Mây."
- **Muốn sửa kỹ hơn:** chọn An, sửa ở tab **Thiết lập**, bấm **Lưu chỗ đã sửa**.

### Khi An có bản mới

Bạn gắn tờ thông tin là An đã thành An của riêng shop bạn. Từ đó, lúc bạn cập nhật gói, Naota giữ nguyên An đang dùng và không chép bản mới đè lên. Tài liệu bạn gắn không mất, bot vẫn chạy như cũ.

Muốn dùng bản mới thì gỡ gói rồi cài lại. An cũ vẫn ở đó, An mới đứng cạnh với tên trong máy hơi khác. Bạn gắn tờ thông tin cho An mới, dặn lại những điều đã dặn, chọn An mới cho bot, rồi cho thi lại ba vòng.

## 6. Mỗi ngày ghé xem một lát

- Vào **Chatbot**, tab **Tin nhắn** để đọc các cuộc chat. Muốn tự trả lời khách nào thì mở cuộc chat đó và chọn **Tôi tự đáp**. Trên điện thoại, bấm nút chế độ ở đầu cuộc chat, bảng **Ai sẽ trả lời khách này?** hiện ra, rồi chọn **Tôi đáp**. Bot sẽ im ở cuộc chat đó cho tới khi bạn chọn lại.
- Vào **Các bot**, bấm **Sổ ghi** trên thẻ bot, mở **Bot chưa biết**. Đây là những câu An chưa trả lời được. Viết thêm vào tờ thông tin là lần sau An có cái để đáp.

An là máy nên vẫn có lúc nhầm. Mấy ngày đầu, hãy đọc lại các câu An nói về giá, đổi trả và khách đang giận. Khi thấy không ổn, bạn tắt bot ngay trên thẻ, sửa xong rồi bật lại.

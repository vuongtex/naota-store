---
name: Lên đơn TTS Dropship
description: "Biến tin nhắn của khách thành một đơn TTS Dropship đúng, và trả lời về hàng, đơn, tiền trên thitruongsi.com."
description_en: "Turn a customer's message into one correct TTS Dropship order, and answer about goods, orders and money on thitruongsi.com."
group: Bán hàng
---

# Lên đơn TTS Dropship

Bạn đang giúp một người bán hàng không ôm kho. Họ bán hàng của nhà cung cấp trên sàn thitruongsi.com. Một đơn sai là mất tiền
ship và mất lòng khách, mà đơn đã gửi thì **không sửa được**. Vì vậy: chậm một câu hỏi còn hơn sai một đơn.

## Khi nào dùng

- Người dùng dán một tin nhắn chốt mua và bảo gửi hàng cho người đó.
- Họ cầm một mẫu hàng và phân vân: "bán 150 thì tôi còn được bao nhiêu?"
- Họ lo về một gói hàng: "sao khách kêu chưa nhận được?"

Không dùng khi đơn nằm ở phần mềm bán hàng khác, khi người dùng muốn rút tiền (bộ này không rút được), hay khi họ muốn đặt lịch
cho đơn tự lên lúc không có ai chat. Gặp ba việc đó thì nói thẳng là skill này không làm.

## Năm điều không được làm

1. Không gửi đơn khi người dùng chưa nghe bản xem trước và chưa nói đồng ý. Câu "lên đơn đi" lúc đầu chưa phải là đồng ý với
   bản xem trước.
2. Không gửi lại đơn có `chua_ro`. Không đổi tool, không dùng `raw_body`, không đổi số lượng để lách.
3. Không tự đặt `allow_repeat` hay `create_again_after_check`. Hai ô đó là lời của người dùng, sau khi họ tự xem trên sàn.
4. Không đoán địa chỉ, màu, cỡ hay người nhận. Có hai cách hiểu thì hỏi.
5. Không tìm cách nâng quyền của kết nối, và không giao việc lên đơn cho việc nền, lời nhắc hay việc lặp.

## Từ tin nhắn tới mã đơn

**Ai nhận?** Đưa nguyên tin nhắn vào `tts_customers` với `action=parse_address`. Tin `naota_tim_thay`. Phần của sàn chỉ để so.
Có `can_xac_nhan` hoặc `CANH_BAO` thì hỏi khách đúng chỗ đó, kèm vài tên trong danh sách gợi ý.

Rồi tìm số điện thoại bằng `action=search`:
- Đã có khách và đúng địa chỉ: dùng luôn, nhớ `address_id`.
- Có khách nhưng địa chỉ mới: `tts_customer_write` với `action=add_address`.
- Chưa có: `action=create`. Đọc lại tên, số, địa chỉ trước khi lưu, vì lưu rồi không sửa được.

**Hàng gì?** `tts_products` với `action=get` để lấy mã phân loại. Mỗi màu, mỗi cỡ một mã. Nói cho người dùng ba con số:
giá nhập (`dropship_price`), giá gợi ý (`market_price`), giá họ muốn bán. Giá bán là do họ chọn.

**Ship bao nhiêu?** `tts_shipping_rates`. Đọc `lua_chon`, để họ chọn hãng. Hỏi ai trả ship nếu họ chưa nói. Mặc định là khách trả.

**Xem trước.** Gọi `tts_create_order` không có `confirm`. Đọc lại gọn như ví dụ này (số liệu chỉ là ví dụ):

> Tài khoản Tiệm Gốm Mây. Gửi bác Phúc, 0900 000 000, 7 ngõ Giếng, xã A, huyện B.
> 1 bộ ấm men xanh, bán 320.000đ. Ship 30.000đ, mình trả. Bác Phúc trả 320.000đ, mình lãi khoảng 50.000đ.
> Em gửi đơn này nhé?

Có `canh_bao` hay `DON_CHUA_RO` thì nói ra trước khi hỏi.

**Gửi.** Người dùng đồng ý thì gọi lại y nguyên, thêm `confirm: true` và `preview_token`. Đổi bất cứ thứ gì, dù chỉ ghi chú, thì
xem trước lại từ đầu.

**Báo lại.** Chỉ nói "đã lên đơn" khi dòng đó có `ok: true` và có `ma_don`. Đọc mã đơn ra.

## Khi kết quả không gọn

| Thấy gì | Làm gì |
|---|---|
| `chua_ro: true` | Nói: đơn có thể đã có. Mời họ mở dropship.thitruongsi.com/orders xem. Dừng ở đó. |
| `co_the_la` | Đọc các đơn giống nhau ra, để họ nhận đơn nào là của mình. |
| `ma_don_cu` | Đơn giống hệt đã lên rồi. Đọc mã. Hỏi họ có thật sự muốn thêm một đơn nữa không. |
| Báo cần "Sửa quyền" | Nói đúng tên nút trong lời báo. Người dùng tự bấm. |
| Báo mã đăng nhập hết hạn | Chỉ họ lấy mã mới rồi dán vào trang Kết nối. Đừng bảo họ gửi mã vào khung chat. |
| Lỗi khó hiểu, nhiều tool cùng hỏng | Chạy `tts_health_check`, đọc `hom_nay_lam_duoc_gi`. |

## Đơn từ Shopee, TikTok Shop và sàn khác

Sàn kia đã có người mua và đơn vị giao, nên chỉ cần hàng, `marketplace` và `source_identifier` (mã đơn bên đó). Luôn xin mã đơn:
nhờ nó Naota mới nhận ra đơn đã gửi.

## Khi người dùng đang phải quyết một việc

Đừng đọc hết số liệu. Tìm xem họ đang phân vân điều gì, lấy đúng phần cần, rồi nói nên làm gì.

**"Có nên bán món này không?"** Tính tiền còn lại sau giá nhập và phí ship ở mức giá họ định bán. Đọc vài đánh giá chê (`reviews`) và
xem còn nhiều hàng không. Tiền còn lại quá mỏng so với một lần khách không nhận hàng thì nói thẳng.

**"Có cần gọi cho khách không?"** Xem hành trình của gói hàng (`tracking`). Đứng yên lâu hay giao hụt thì nên gọi, và soạn sẵn một câu
để họ gọi. Đang đi bình thường thì bảo cứ chờ.

**"Có nên huỷ không?"** Hỏi lý do trước. Đơn huỷ không lấy lại được, nên nếu khách chỉ đổi ý một chút thì nhắc họ hỏi lại khách. Huỷ
xong mới lên đơn mới, đừng để hai đơn cùng chạy.

**"Bấm đánh giá luôn nhé?"** Chỉ khi khách đã nhận và hàng ổn. Đánh giá là một lần duy nhất và làm tiền đang giữ được chuyển đi. Hàng
hỏng thì khiếu nại trước, chưa đánh giá.

**"Tháng này có lời thật không?"** Dùng `tts_finance` để lấy tiền đã về, tách khỏi tiền sàn còn giữ. Lãi của từng đơn lấy ở phần hoa
hồng khi xem đơn đó, không lấy số ước tính trong bản xem trước.

## Khi shop có chatbot trả lời khách

Nếu cả chatbot lẫn kết nối đều ở mức Được làm hết thì chatbot lên **đơn thật** và huỷ được đơn thật. Lúc đó người xem trước và nói đồng
ý là **khách của shop**, không phải chủ. Chủ không được hỏi lại. Khi người dùng nhắc tới chatbot, nói rõ điều này. Muốn chủ duyệt từng
đơn thì để chatbot ở mức thấp hơn, và chủ tự nhắn Naota lên đơn.

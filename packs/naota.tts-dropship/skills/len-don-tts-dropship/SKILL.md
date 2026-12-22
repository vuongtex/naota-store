---
name: Lên đơn TTS Dropship
description: "Lên đơn trên sàn TTS Dropship: tìm hàng, đọc địa chỉ trong tin khách, không tạo khách trùng, báo phí ship, xem trước rồi mới tạo đơn, xem tiền về."
description_en: "TTS dropship orders: find products, read the address in a customer message, no duplicate customers, ship quotes, preview before ordering, payouts."
group: Bán hàng
---

# Lên đơn TTS Dropship

## Dùng khi nào

Người dùng dán tin nhắn của khách, ví dụ "Trần Thị B 0987654321, 45 Nguyễn Huệ, P. Bến Nghé,
Q.1, Sài Gòn, lấy 1 áo khoác đen size M", và muốn lên đơn trên dropship.thitruongsi.com.

Cũng dùng cho các câu như: "tìm mẫu váy nào lãi cao", "bỏ mẫu này vào giỏ", "đơn của anh Hùng
đi tới đâu rồi", "món này lời được bao nhiêu", "tuần này tiền về bao nhiêu".

Sàn khác (Pancake POS, Shopify, TikTok Shop) có kết nối riêng, không dùng skill này.

## Bốn điều phải nhớ trước

1. **Đơn đã tạo thì không sửa được.** Sai một chữ trong địa chỉ là phải huỷ rồi lên lại, mà
   huỷ nhiều thì tài khoản bán bị mất uy tín. Vì vậy công sức dồn hết vào bước kiểm trước khi
   tạo.
2. **Khách cũng không sửa, không xoá được.** Tool tự chặn tạo hai khách trùng số điện thoại.
3. **Một nhà cung cấp là một đơn.** Giỏ có hàng của 2 shop thì ra 2 đơn và 2 lần phí ship. Báo
   cho người dùng biết từ đầu.
4. **Ba loại giá.** `dropship_price` là giá nhập (bạn trả sàn). `market_price` là giá gợi ý bán
   cho khách. `dropship_profit` là lãi gợi ý, bằng giá gợi ý trừ giá nhập.

Riêng tên trường địa chỉ: trên sàn này `city` là tỉnh, `province` là quận. Tool đã tự đổi.
Khi gọi `tts_customer_write`, cứ đưa `province` = tỉnh, `district` = quận, `ward` = phường.

## Lên đơn từ một tin nhắn: bảy bước

**Bước 1. Đọc địa chỉ.** Đưa nguyên tin nhắn vào `tts_customers` với `action=parse_address`.
Tin phần `naota_tim_thay`, vì nó so cả cụm từ với danh mục tỉnh, quận, phường của chính sàn.
Phần `san_tach_duoc` là của bộ đọc trên sàn, chỉ để tham khảo: nó từng đọc "Quận 1" thành
"Q. 12".
- Có `chac_chan=true`: dùng y nguyên các tên đó.
- Có `can_xac_nhan`, `ung_vien_quan` hoặc `ung_vien_phuong`: hỏi lại khách, không tự chọn.
- Số nhà và tên đường thì tự đọc trong tin. Nhớ rằng tên đường trùng tên phường rất hay gặp.

**Bước 2. Tìm khách cũ.** Gọi `tts_customers action=search` với `query` là số điện thoại. Đã có
thì lấy `customer_id` và `address_id` trong `dia_chi_mac_dinh` (hoặc trong `cac_dia_chi`). Lần
này giao chỗ khác thì thêm địa chỉ bằng `tts_customer_write action=add_address`.

**Bước 3. Chưa có thì tạo khách.** Gọi `tts_customer_write action=create` với `name`, `phone`,
`address1` (số nhà, đường), `province`, `district`, `ward`. Tool tự so địa chỉ với danh mục
của sàn, tự từ chối khi số điện thoại đã có khách, và trả về `address_id` cho các bước sau.

**Bước 4. Chọn đúng hàng, đúng phân loại.** Tìm bằng `tts_products action=search` (muốn lãi cao
thì thêm `sort_by=dropship_profit`). Sau đó gọi `action=get` với `product_id` để xem từng
variant: màu, size, giá nhập, tồn kho. Lấy đúng `variants[].id` khách muốn, không đoán. Sai
variant là giao nhầm màu, nhầm size.

**Bước 5. Bỏ vào giỏ.** Gọi `tts_cart_update` với `items: [{product_id, variant_id, quantity,
dropship_selling_price}]`. Để trống giá bán thì tool lấy giá gợi ý; giá bán thấp hơn giá nhập
thì tool chặn. Đọc lại giỏ trả về để chắc số lượng đúng.

**Bước 6. Hỏi phí ship.** Gọi `tts_shipping_rates` với `customer_address_id` (từ bước 2 hoặc
3), `shop_id` và `items` như bước 5. Chọn một mục trong `rates`; trang web của sàn mặc định
chọn mục đầu.

**Bước 7. Xem trước, rồi mới tạo.** Gọi `tts_create_order` KHÔNG kèm `confirm`, với `shop_id`,
`customer_phone` (thêm `customer_address_id` nếu khách có nhiều địa chỉ), `line_items` như bước
5 và `shipping_rate` là nguyên mục đã chọn ở bước 6. Tool tự lấy `cart_token`, tự kiểm variant,
giá, tồn kho, rồi trả về bản xem trước. Đọc to bản đó cho người dùng: tên người nhận, số điện
thoại, địa chỉ đầy đủ, từng món, phí ship, tổng khách trả, lãi ước tính. Người dùng đồng ý thì
gọi lại với đúng các tham số cũ và thêm `confirm=true`.

## Mấy tình huống riêng khi lên đơn

- **Tên người nhận bị thiếu họ hoặc sai** (khách tạo trước bản 1.1.1, hoặc tạo trên web sàn):
  thêm `recipient_name` với tên đầy đủ rồi xem trước lại. Không cần tạo lại khách.
- **Giỏ nhiều shop:** đưa mảng `orders`, mỗi phần tử một shop. Kết quả báo riêng từng đơn. Đơn
  nào lỗi thì chỉ lên lại đúng đơn đó, sau khi xem `tts_orders action=list`, vì các đơn đã tạo
  là đơn thật.
- **Gọi lại y hệt một đơn vừa tạo:** tool tự chặn. Chỉ khi khách thật sự đặt thêm mới đưa
  `allow_repeat=true`.
- **Ai trả ship:** mặc định khách trả, phí ship cộng vào tiền thu hộ. Người dùng muốn bao ship
  cho khách thì thêm `dropshipper_pays_shipping=true`; phí ship trừ vào lãi.

## Việc hằng ngày khác

- **Đơn đang chờ:** `tts_orders action=list` với `buyer_status=wait_confirm` (hoặc
  `wait_pickup`, `in_transit`, `delivered`, `wait_rate`, `cancelled`). Tìm theo mã đơn hay tên
  khách bằng `query`.
- **Đơn đi tới đâu:** `tts_orders action=tracking order_id=...`.
- **Lãi thật của một đơn:** `tts_orders action=get`. Khối hoa hồng trong đó có tổng giá bán,
  tổng giá nhà cung cấp, thưởng, phí ship đã tài trợ và tổng lợi nhuận. Trả lời bằng đúng con số
  đó, không tự nhân chia.
- **Tiền về:** `tts_finance action=income` để xem tổng, `action=escrow` để xem từng đơn kèm ngày
  giải ngân. Tiền của đơn đã giao còn bị giữ tới khi đơn được đánh giá; mở khoá bằng
  `tts_order_action action=rate`, mỗi đơn chỉ đánh giá một lần.
- **Khuyến mãi của shop:** `tts_suppliers action=promotions`. Đưa `id` của khuyến mãi vào
  `price_rule_ids` khi lên đơn.

Gói này không có lệnh rút tiền, và cố ý như vậy. Muốn rút thì vào ví trên web của sàn.

## Lỗi hay gặp

- **Tin bộ đọc địa chỉ của sàn.** Không nên. Dùng `naota_tim_thay`, có ứng viên thì hỏi lại.
- **Đưa `confirm=true` ngay lần gọi đầu.** Không được, kể cả khi người dùng bảo "cứ lên đơn
  đi". Đọc bản xem trước và hỏi một câu: mất năm giây, đỡ một đơn phải huỷ.
- **Tạo khách mà chưa tìm.** Tool có chặn trùng số, nhưng vẫn nên tìm trước để dùng lại đúng
  địa chỉ cũ.
- **Đoán `variant_id`.** Luôn lấy từ `tts_products action=get`.
- **Gửi lại lệnh tạo đơn sau lỗi mạng.** Câu lỗi có chữ "KHÔNG BIẾT sàn đã nhận lệnh hay chưa"
  nghĩa là đơn có thể đã nằm trên sàn. Xem `tts_orders action=list` trước, đừng gọi lại ngay.
- **Vội kết luận "sàn đổi API".** Chạy `tts_health_check` trước. Nó cho biết lỗi là do token,
  do sàn đổi tên trường GraphQL, hay do sàn đổi hẳn đường gọi.

Khi sàn đổi tên trường, phần lớn sẽ tự khỏi: gói tự hỏi sàn hình dạng dữ liệu hiện tại, bỏ
trường không còn, lồng lại lớp bọc nếu cần, thử lại và lưu bản sửa bên ngoài gói. Kết quả khi đó
có dòng `_naota_tu_sua` nói đã sửa gì; hãy báo lại người dùng một câu. Nếu không tự khỏi, gọi
`tts_graphql` với `action=introspect` để thấy sàn đang có trường nào, rồi `action=set` để lưu
truy vấn mới.

## Token

Token của sàn dùng được khoảng 3 ngày. Kết nối có `@refreshToken` thì gói tự gia hạn, kể cả khi
sàn bất ngờ báo token hỏng. Thấy `canh_bao` nói về token trong kết quả thì nhắc người dùng chép
thêm refresh token theo hướng dẫn:
https://github.com/vuongtex/naota-store/blob/main/huong-dan/tts-dropship.md

## Việc chạy nền

Một loop không bao giờ được tự gọi `tts_create_order`, `tts_cancel_order` hay
`tts_order_action`, kể cả khi kết nối đang ở Toàn quyền. Loop chỉ được đọc: theo dõi đường đi
của đơn, báo đơn nằm quá lâu ở `wait_confirm`, báo tiền sắp về. Lên đơn thì luôn phải có người
nhìn bản xem trước.

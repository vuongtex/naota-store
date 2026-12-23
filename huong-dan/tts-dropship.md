# Nhập đơn TTS Dropship ngay trong ô chat

Khách nhắn tên, địa chỉ, món cần mua. Bạn chép tin đó cho Naota. Naota tìm hàng trên [dropship.thitruongsi.com](https://dropship.thitruongsi.com), hỏi phí giao, soạn đơn cho bạn xem. Bạn đồng ý thì đơn mới được tạo.

## Đọc trước một phút

**Đây không phải đường nối chính thức.** Sàn không phát API key (mật khẩu riêng dành cho phần mềm). Gói này dùng lại lần đăng nhập trên trình duyệt của bạn. Sàn đổi cách làm lúc nào thì gói có thể ngưng chạy lúc đó. Vì vậy NAOTA ghi kết nối này là bản thử (beta). Chúng tôi không biết chắc sàn có đồng ý với cách nối này hay không, bạn tự cân nhắc.

**Có việc làm rồi không sửa lại được:**

- Đơn đã tạo thì không sửa được. Sai là phải huỷ rồi nhập đơn khác.
- Đơn đã huỷ thì không lấy lại được.
- Khách đã thêm thì gói này không sửa, không xoá được.
- Mỗi đơn chỉ được chấm điểm một lần.

Gói không có công cụ rút tiền. Muốn rút, bạn tự vào trang của sàn.

## Cài gói

Trong NAOTA, mở **Chợ ứng dụng**, tìm TTS Dropship, bấm **Cài vào máy**.

Gói có mã Python chạy trong NAOTA, nên màn hình xem trước sẽ kể tên các file mã và để nút **Cài xong thì bật luôn** ở trạng thái tắt. Tin gói thì gạt nút đó sang bật, rồi bấm **Cài ngay**. Để tắt cũng cài được, nhưng Naota chưa có công cụ nào để làm đơn cho tới khi bạn bật gói.

## Nối tài khoản của bạn

Lần đăng nhập của bạn được trình duyệt cất thành hai dòng chữ. Naota cần cả hai:

- `@publicToken` là vé vào cửa, dùng được khoảng 3 ngày.
- `@refreshToken` là phiếu đổi vé. Có nó, Naota tự lấy vé mới. Thiếu nó, vài ngày một lần bạn phải làm lại phần này.

> **Ai có hai dòng này là vào được tài khoản của bạn.** Đừng gửi cho ai, đừng chụp màn hình, đừng dán vào ô chat, kể cả chat với Naota. Chỗ duy nhất để dán là mẫu kết nối của NAOTA.

Bạn cần một máy tính có Chrome.

1. Trong NAOTA, vào **Kết nối dữ liệu**, chọn **TTS Dropship (thitruongsi.com)**. Để đó, lát nữa quay lại điền.
2. Mở thẻ mới, vào [dropship.thitruongsi.com](https://dropship.thitruongsi.com) và đăng nhập.
3. Bấm phím `F12`. Một khung mở ra ở cạnh trang. Trên máy Mac, bấm Cmd + Option + J.
4. Ở hàng tên trên cùng của khung, chọn **Application**. Không thấy thì bấm dấu `>>` ở cuối hàng. Firefox gọi mục này là **Storage**.
5. Cột bên trái có **Local Storage**. Mở nó ra, bấm vào địa chỉ của sàn. Bên phải hiện một bảng hai cột: tên và giá trị.
6. Tìm dòng `@publicToken`, bấm đúp vào giá trị của nó, bấm Ctrl + C. Sang mẫu điền của NAOTA, dán vào ô thứ nhất, ô có chữ `@publicToken` trong tên.
7. Làm y vậy với dòng `@refreshToken`. Dán vào ô thứ hai, ô có chữ `@refreshToken` trong tên.
8. Ô thứ ba để trống, đúng như lời ghi ở ô đó. Bấm **Nối vào**.

Để biết đã xong thật chưa, hãy hỏi Naota một điều chỉ tài khoản của bạn mới có:

> Đơn mới nhất của tôi trên TTS Dropship là đơn nào?

- **Đúng đơn của bạn:** xong rồi. Shop mới, chưa có đơn nào, thì hỏi trong giỏ hàng đang có gì.
- **Ra đơn lạ:** bạn chép mã lúc trình duyệt đang đăng nhập tài khoản khác. Đăng nhập đúng tài khoản rồi chép lại.
- **Báo lỗi hoặc đòi đăng nhập:** chép chưa đúng, xem ba điểm bên dưới.

Hỏi thêm một câu nữa: "Kết nối TTS có tự gia hạn được không?" Naota nói chưa thì ô thứ hai còn thiếu hoặc sai. Hôm nay vẫn dùng được, nhưng vài ngày nữa sẽ đứt.

Ba điểm hay sai khi chép:

- Bảng không có hai dòng trên: thẻ đó chưa đăng nhập, hoặc bạn chọn nhầm địa chỉ ở cột trái.
- Ô thứ nhất không bắt đầu bằng `eyJ`: có thể hai ô bị dán ngược.
- Dán ra ngắn ngủn: bạn mới chép được một khúc. Bấm đúp lại vào giá trị.

Xong thì đóng khung F12. Cứ để trang sàn đăng nhập, vì bấm đăng xuất có thể làm phiếu đổi vé hết dùng. NAOTA cất hai mã ở dạng đã khoá.

<details>
<summary>Không chép được từ bảng? Dùng lệnh</summary>

Vẫn trong khung F12 ở thẻ của sàn, chọn **Console**. Dán từng dòng rồi bấm Enter. Mỗi dòng chép một mã, nên dán mã sang NAOTA xong mới chạy dòng sau.

```js
copy(localStorage.getItem('@publicToken'))
```

```js
copy(localStorage.getItem('@refreshToken'))
```

Chrome chặn dán thì gõ tay `allow pasting`, bấm Enter, rồi thử lại.

Chỉ dán hai dòng này. Người lạ nhờ bạn dán đoạn khác vào Console thì từ chối: đoạn đó có thể lấy mất tài khoản.

</details>

## Naota được đụng vào tới đâu

Mới nối xong, Naota chỉ nhìn chứ không đụng. Bạn mở thêm tuỳ câu mình hay nhờ:

- "Có bình giữ nhiệt nào dưới 100 nghìn không?", "Đơn hôm qua giao tới đâu rồi?": **Chỉ xem** là đủ.
- "Lưu khách này vào sổ", "Bỏ 3 cái vào giỏ": cần **Viết nháp**.
- "Lên đơn đi", "Huỷ đơn đó": cần **Được làm hết**. Đây là mức đụng tới tiền thật, nên NAOTA bắt bạn đánh dấu vào ô chịu rủi ro.

Muốn đổi thì vào **Kết nối dữ liệu**, mở menu của kết nối TTS, bấm **Sửa quyền**. Phải đổi ở đúng chỗ này. Mức của cuộc trò chuyện để cao tới đâu cũng không thay được. Chưa từng đổi thì kết nối của bạn đang ở **Chỉ xem**.

**Có dùng chatbot trả lời khách thì đọc kỹ dòng này:** bot được đặt ở **Được làm hết** cũng tạo được đơn. Không muốn vậy thì đừng cho bot mức đó.

## Đi một đơn từ đầu tới cuối

Nhắn cho Naota tin của khách, kèm giá bán bạn đã chốt. Dưới đây là ví dụ, không phải khách thật:

> Lên đơn TTS giúp tôi: chị Khách Mẫu, số điện thoại (dán số của khách), giao tới (dán địa chỉ đủ số nhà, phường xã, tỉnh thành). 2 bình giữ nhiệt màu xanh, bán 150.000đ một cái. Cho tôi xem trước, chưa tạo vội.

Naota sẽ dừng lại hỏi khi có chỗ chưa rõ:

- **Địa chỉ khớp nhiều nơi.** Sàn có danh sách địa chỉ riêng. Naota đưa vài nơi gần đúng, bạn chọn một.
- **Số điện thoại đã có.** Naota không thêm khách trùng số. Hãy dùng khách đã lưu, và xem lại tên, địa chỉ.
- **Giá bán thấp hơn giá vốn.** Đơn bị chặn để bạn khỏi bán lỗ vì gõ nhầm.

Rồi Naota đưa bản xem trước. Đây là lúc đọc chậm nhất. Soát người nhận, số điện thoại, địa chỉ, màu và cỡ, số lượng, giá bán, phí giao. Soát cả dòng **tài khoản bán**, nhất là khi bạn có hai shop. Hàng của nhiều nhà cung cấp bị tách thành nhiều đơn, mỗi nhà cung cấp một phí giao, nên tổng phí có thể cao hơn bạn nghĩ.

Đúng hết thì trả lời "Đúng rồi, tạo đơn". Sai chỗ nào thì nói chỗ đó, chưa có đơn nào được tạo cả.

Mỗi bản xem trước dùng được một lần, trong 30 phút. Đổi hàng, số lượng, giá, địa chỉ, phí giao, ghi chú hay tài khoản thì phải xem bản mới. Đang làm mà thay mã đăng nhập cũng vậy.

Khi có mã đơn là đơn đã lên. Bạn xem lại được ở [trang đơn hàng của sàn](https://dropship.thitruongsi.com/orders).

Huỷ đơn, chấm điểm và khiếu nại cũng cho xem trước rồi mới làm. Khiếu nại qua Naota không kèm ảnh được. Cần gửi ảnh hàng hỏng thì mở khiếu nại trên trang của sàn.

### Mạng đứt đúng lúc tạo đơn

Lúc này không ai chắc đơn đã lên hay chưa. Naota sẽ nói rõ là chưa biết, và **không tự gửi lại**, vì gửi lại có thể thành hai đơn.

1. Mở trang đơn hàng của sàn, tìm đơn đó.
2. Nhờ Naota: "Xem lại giúp tôi đơn vừa rồi đã có chưa". Nó tìm trong danh sách đơn của sàn. Thấy thì nó đưa mã đơn, thế là xong.
3. Vẫn không thấy thì đợi đủ 15 phút, vì sàn có thể hiện đơn chậm. Xem trang đơn hàng thêm lần nữa.
4. Chắc chắn chưa có thì chính bạn nói: "Tôi đã xem, chưa có đơn, tạo lại đi". Naota cho xem trước lại rồi mới tạo.

### Khách mua thêm món vừa mua

Cùng khách, cùng hàng, cùng số lượng trong vòng 30 phút thì Naota coi là đơn lặp và chặn, dù bạn đổi giá hay ghi chú. Khách mua thêm thật thì nói rõ: "Đây là đơn đặt thêm, không phải lặp".

Đơn mang mã từ sàn khác thì chặn lâu hơn: cùng mã, cùng hàng là 30 ngày.

## Hỏi nhanh khi có chuyện

**Hôm qua còn chạy, nay báo hết đăng nhập?**
Vé hết hạn mà không tự đổi được. Đăng nhập lại trên trang sàn, chép lại **cả hai** mã như lúc nối. Trong menu của kết nối, bấm **Đăng nhập lại hoặc đổi key**, dán vào, bấm **Lưu và thử ngay**. Ô nào bỏ trống thì NAOTA giữ mã cũ của ô đó, nên nhớ thay đủ hai ô.

**Đã nối mà Naota bảo không có công cụ TTS?**
Gói đang tắt. Vào **Chợ ứng dụng**, tìm TTS Dropship và bật gói lên.

**Naota xem được đơn mà không tạo được?**
Tìm theo thứ tự này:

1. Kết nối TTS chưa ở **Được làm hết**. Xem phần [Naota được đụng vào tới đâu](#naota-được-đụng-vào-tới-đâu).
2. Bạn đặt việc cho Naota tự làm. Tạo đơn, huỷ đơn, chấm điểm, khiếu nại chỉ chạy khi có người đang trò chuyện. Việc lặp lại, nhắc hẹn, việc đã giao và việc của đội đều bị chặn, dù ở mức cao nhất. Hãy mở **Trò chuyện** và nhờ trực tiếp.
3. Naota đang dùng bộ não Grok Build. Với bộ não này, Naota không nhận ra ai đang trò chuyện nên cũng chặn. Đổi sang bộ não khác rồi xem trước lại.

**Mọi thứ hỏng cùng lúc dù mã còn mới?**
Có thể sàn vừa đổi hệ thống. Cứ nhập đơn trên trang sàn như thường. Vào **Chợ ứng dụng** xem gói có nút **Lên bản mới** chưa.

**Muốn ngắt hẳn?**
Chọn **Gỡ kết nối** ở trang **Kết nối dữ liệu**, rồi **Gỡ khỏi máy** ở gói trong **Chợ ứng dụng**.

**Sợ mã đã lộ?**
Gỡ kết nối, đăng xuất khỏi trang sàn, đổi mật khẩu, và nhờ bên hỗ trợ của sàn ngắt mọi nơi đang đăng nhập. Chúng tôi chưa kiểm được là đổi mật khẩu đã đủ làm mã cũ hết dùng hay chưa.

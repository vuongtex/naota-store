# Nhập đơn TTS Dropship ngay trong ô chat

Khách nhắn tên, địa chỉ, món cần mua. Bạn chép tin đó cho Naota. Naota tìm hàng trên [dropship.thitruongsi.com](https://dropship.thitruongsi.com), hỏi phí giao, soạn đơn cho bạn xem. Bạn đồng ý thì đơn mới được tạo.

## Đọc trước một phút

**Đây là bản thử (beta), không phải đường nối chính thức.** Sàn đổi hệ thống là gói có thể ngưng chạy. Chúng tôi không biết chắc sàn có đồng ý với cách nối này không, bạn tự cân nhắc.

**Làm rồi là không sửa lại được:**

- Đơn đã tạo: không sửa được, chỉ huỷ được.
- Đơn đã huỷ: không lấy lại được.
- Khách đã lưu: Naota không sửa, không xoá được.
- Chấm điểm: mỗi đơn một lần, xong là tiền đang giữ được chuyển đi.

Naota không rút được tiền. Muốn rút, bạn vào trang của sàn.

## Cài gói

Mở **Chợ ứng dụng**, tìm TTS Dropship, bấm nút cài. Gói có mã chạy trong NAOTA nên nút **Cài xong thì bật luôn** đang tắt. Tin gói thì bật nút đó, rồi bấm nút cài lần nữa. Chưa bật gói thì Naota chưa làm đơn được.

## Lấy hai mã và nối tài khoản

- `@publicToken`: mã đăng nhập, dùng được khoảng 3 ngày.
- `@refreshToken`: mã gia hạn, giúp Naota tự lấy mã mới. Thiếu nó thì vài ngày bạn phải dán lại một lần.

> **Ai có hai mã này là vào được tài khoản của bạn.** Đừng gửi cho ai, đừng chụp màn hình, đừng dán vào ô chat. Chỉ dán vào mẫu kết nối của NAOTA.

Làm trên máy tính, dùng Chrome:

1. Trong NAOTA, vào trang Kết nối, chọn **TTS Dropship (thitruongsi.com)**. Để đó.
2. Mở thẻ mới, vào [dropship.thitruongsi.com](https://dropship.thitruongsi.com) và đăng nhập.
3. Bấm phím `F12` (máy Mac: Cmd + Option + J).
4. Ở hàng trên cùng của khung vừa hiện, chọn **Application**. Không thấy thì bấm `>>`.
5. Ở cột trái, mở **Local Storage**, bấm vào địa chỉ của sàn.
6. Tìm dòng `@publicToken`, bấm đúp vào giá trị bên cạnh, bấm Ctrl + C (Mac: Cmd + C). Dán vào ô thứ nhất của NAOTA.
7. Làm y vậy với `@refreshToken`, dán vào ô thứ hai.
8. Để trống ô thứ ba, bấm **Nối vào**. Đừng đăng xuất khỏi trang sàn, kẻo mã gia hạn hết dùng.

Thử bằng cách hỏi Naota: "Đơn mới nhất của tôi trên TTS Dropship là đơn nào?" Ra đơn lạ là bạn chép mã của tài khoản khác. Báo lỗi thì xem lại:

- Không có hai dòng trên: bạn chưa đăng nhập, hoặc chọn nhầm địa chỉ ở cột trái.
- Ô thứ nhất không bắt đầu bằng `eyJ`: có thể hai ô bị dán ngược.
- Mã ngắn ngủn: chép thiếu, bấm đúp rồi chép lại.

**Cách khác:** trong khung F12, chọn **Console**, dán từng dòng rồi bấm Enter. Dán mã thứ nhất sang NAOTA xong mới chạy dòng sau.

```js
copy(localStorage.getItem('@publicToken'))
```

```js
copy(localStorage.getItem('@refreshToken'))
```

Chrome chặn dán thì gõ `allow pasting`, bấm Enter. Đừng dán đoạn nào khác do người lạ đưa: bạn có thể mất tài khoản.

## Naota được đụng vào tới đâu

- **Chỉ xem** (mức lúc mới nối): xem hàng, khách, đơn, tiền, phí giao.
- **Mức giữa**: tạo, sửa bài đăng trên sàn (bài thật, không phải nháp), lưu khách, lưu hàng, theo dõi nhà cung cấp, đổi giỏ hàng.
- **Mức cao nhất**: đụng tới tiền thật, gồm tạo đơn, chấm điểm, huỷ đơn, khiếu nại. Xoá được cả bài đăng.

Đổi mức: vào trang Kết nối, mở menu của kết nối TTS, bấm **Sửa quyền**. Mức của cuộc trò chuyện không thay được mức này.

**Có chatbot trả lời khách thì chú ý:** cả bot lẫn kết nối ở **mức cao nhất** thì khách gật đầu là bot tạo hoặc huỷ đơn thật, không hỏi lại bạn. Không muốn vậy thì để bot ở mức thấp hơn.

## Lên một đơn

Nhắn cho Naota, ví dụ:

> Lên đơn TTS: chị Khách Mẫu, số điện thoại (số của khách), giao tới (số nhà, phường xã, tỉnh thành). 2 bình giữ nhiệt màu xanh, bán 150.000đ một cái. Cho tôi xem trước.

1. Naota hỏi lại nếu địa chỉ khớp nhiều nơi. Số điện thoại đã lưu thì dùng khách cũ. Giá bán thấp hơn giá vốn thì đơn bị chặn.
2. Đọc kỹ bản xem trước: người nhận, số điện thoại, địa chỉ, màu, cỡ, số lượng, giá, phí giao, **tài khoản bán**. Hàng của nhiều nhà cung cấp thành nhiều đơn, mỗi đơn một phí giao.
3. Đúng thì trả lời "Đúng rồi, tạo đơn". Sai thì nói chỗ sai, vì chưa có đơn nào được tạo.
4. Có mã đơn là đơn đã lên. Xem ở [trang đơn hàng của sàn](https://dropship.thitruongsi.com/orders).

Khách nghĩ quá nửa tiếng, hay đổi món, đổi giá? Nhờ Naota soạn lại cho bạn xem. Huỷ đơn, chấm điểm, khiếu nại cũng được xem trước.

### Mạng đứt đúng lúc tạo đơn

Đơn có thể đã lên rồi. Naota báo chưa rõ và **không tự gửi lại**, để khỏi thành hai đơn.

1. Tìm đơn trên trang đơn hàng của sàn, hoặc nhờ Naota: "Xem lại đơn vừa rồi đã có chưa".
2. Không thấy thì đợi đủ 15 phút rồi xem lại, vì sàn có thể hiện đơn chậm.
3. Chắc chắn chưa có thì nhắn: "Tôi đã xem, chưa có đơn, tạo lại đi". Naota cho xem trước lại rồi mới tạo.

### Khách mua thêm món vừa mua

Đơn y hệt trong 30 phút (đơn có mã sàn khác: 30 ngày) bị chặn vì sợ lặp. Mua thêm thật thì nhắn: "Đây là đơn đặt thêm, không phải lặp".

## Khi có chuyện

**Báo hết đăng nhập?** Đăng nhập lại trang sàn, chép lại **cả hai** mã. Trong menu của kết nối, bấm **Đăng nhập lại hoặc đổi key**, dán vào, bấm **Lưu và thử ngay**.

**Naota bảo không có công cụ TTS?** Vào **Chợ ứng dụng**, bật gói lên.

**Xem được mà không tạo được đơn?** Kiểm kết nối đã ở **mức cao nhất** chưa ([xem các mức](#naota-được-đụng-vào-tới-đâu)). Phải nhờ trực tiếp trong khung chat: việc chạy nền và lời nhắc không được đụng tới đơn. Đang dùng bộ não Grok Build thì đổi sang bộ não khác.

**Mã còn mới mà hỏng hết?** Có thể sàn vừa đổi. Tạm nhập đơn trên trang sàn, rồi xem **Chợ ứng dụng** có nút **Lên bản mới** chưa.

**Muốn ngắt, hoặc sợ lộ mã?** Bấm **Gỡ kết nối** ở trang Kết nối. Sợ lộ mã thì đăng xuất khỏi sàn, đổi mật khẩu, và nhờ sàn ngắt mọi nơi đang đăng nhập. Chúng tôi chưa chắc chỉ đổi mật khẩu là đủ.

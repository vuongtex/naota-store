# Nối TTS Dropship vào Naota

Bạn chỉ làm một lần, chừng 3 phút. Sau đó cứ nhắn Naota bằng lời thường là nó tìm hàng, bỏ vào
giỏ, tạo khách và lên đơn trên dropship.thitruongsi.com giúp bạn.

Sàn TTS không cấp API key. Vì vậy Naota dùng chính lần đăng nhập của bạn trên trình duyệt. Bạn
chép **2 chuỗi** trong trình duyệt rồi dán vào Naota:

| Chuỗi cần chép | Dán vào ô nào | Dùng để làm gì |
|---|---|---|
| `@publicToken` | Token đăng nhập | Cho Naota vào được tài khoản của bạn |
| `@refreshToken` | Refresh token | Cho Naota **tự gia hạn**, bạn khỏi chép lại sau mỗi 3 ngày |

Bạn cần một máy tính có Chrome, Edge hoặc Cốc Cốc. Bước này không làm trên điện thoại được.

---

## 1. Đăng nhập sàn

Vào [dropship.thitruongsi.com](https://dropship.thitruongsi.com) và đăng nhập như mọi ngày.

## 2. Chép token đăng nhập

1. Vẫn ở trang dropship.thitruongsi.com, bấm phím **F12** (máy Mac: `Cmd + Option + J`).
2. Trong khung vừa hiện ra, bấm vào thẻ **Console**.
3. Dán dòng này vào, rồi bấm **Enter**:

   ```
   copy(localStorage.getItem('@publicToken'))
   ```

   Chrome báo không cho dán? Gõ tay chữ `allow pasting`, bấm Enter, rồi dán lại dòng trên.

4. Màn hình không hiện gì cả là **đúng rồi**. Chuỗi đã được chép vào bộ nhớ của máy.

## 3. Dán vào Naota

1. Mở Naota, vào trang **Kết nối**, chọn **TTS Dropship (thitruongsi.com)**. Nếu đã nối từ
   trước thì bấm **Sửa**.
2. Bấm vào ô **Token đăng nhập (@publicToken)** rồi dán (`Ctrl + V`). Chuỗi này rất dài và bắt
   đầu bằng `eyJ`. Dán đủ, đừng cắt bớt.

## 4. Chép refresh token (đừng bỏ bước này)

1. Quay về tab TTS Dropship, vẫn ở thẻ **Console**, dán dòng dưới rồi bấm **Enter**:

   ```
   copy(localStorage.getItem('@refreshToken'))
   ```

2. Sang Naota, dán vào ô **Refresh token (@refreshToken)**.

Token đăng nhập của sàn chỉ dùng được khoảng 3 ngày. Có refresh token thì Naota tự xin token
mới trước khi hết hạn, giống như trang web của sàn vẫn làm. Không có thì cứ 3 ngày bạn lại phải
làm lại từ mục 2.

## 5. Lưu rồi kiểm tra

1. Ô **Địa chỉ gia hạn token**: bỏ trống. Naota đã biết sẵn địa chỉ này.
2. Bấm **Lưu** (hoặc **Kết nối**).
3. Nhắn Naota: **"Kiểm tra kết nối TTS Dropship"**.

Naota sẽ thử từng phần: hồ sơ, giỏ hàng, khách hàng, tìm hàng, đơn hàng. Rồi nó báo phần nào
chạy, phần nào hỏng, token còn dùng được bao lâu và có tự gia hạn được không.

---

## Chọn mức quyền cho Naota

Trên trang Kết nối có 3 mức. Chọn theo việc bạn muốn giao:

| Mức | Naota được làm gì |
|---|---|
| Chỉ xem (mặc định) | Tìm hàng, xem giỏ, khách, đơn và tiền về |
| Viết nháp | Như trên, thêm: sửa giỏ hàng, tạo khách mới |
| Được làm hết | Như trên, thêm: **tạo đơn thật**, huỷ đơn, đánh giá đơn |

Muốn Naota lên đơn giúp thì bấm **Sửa quyền** ở TTS Dropship rồi chọn **Được làm hết**. Kể cả ở mức này, đơn nào Naota cũng đọc bản
xem trước cho bạn nghe, và chỉ tạo khi bạn gật đầu.

---

## Nhắn gì cho Naota mỗi ngày

Cứ nhắn như nhắn cho người phụ việc. Một vài câu mẫu:

**Tìm hàng**
- "Tìm váy đi biển lãi cao trên TTS"
- "Mẫu này có mấy màu, mấy size, còn bao nhiêu cái?"

**Lên đơn từ tin nhắn của khách** (dán nguyên tin)
- "Lên đơn: Trần Thị B 0987654321, 45 Nguyễn Huệ, P. Bến Nghé, Q.1, Sài Gòn, lấy 1 váy xanh size M"

**Theo dõi**
- "Có đơn nào đang chờ xác nhận không?"
- "Đơn của anh Hùng đi tới đâu rồi?"
- "Đơn #DS5001 lời bao nhiêu?"
- "Tuần này tiền về bao nhiêu, bao giờ rút được?"

### Naota lên một đơn ra sao

1. **Đọc địa chỉ** trong tin nhắn và so với danh mục tỉnh, quận, phường của chính sàn. Chỗ nào
   chưa chắc thì Naota hỏi lại chứ không đoán. Ví dụ tin chỉ ghi "Thủ Đức", trong khi sàn có cả
   TP. Thủ Đức lẫn Q. Thủ Đức.
2. **Tìm khách theo số điện thoại.** Có rồi thì dùng lại, chưa có mới tạo. Sàn không cho xoá
   khách, nên Naota tự chặn tạo trùng.
3. **Tìm hàng** và lấy đúng mã của màu, của size.
4. **Bỏ vào giỏ**, kiểm giá bán không thấp hơn giá nhập.
5. **Hỏi phí ship** tới địa chỉ của khách.
6. **Đọc bản xem trước** cho bạn: tên, số điện thoại, địa chỉ, từng món, phí ship, tổng khách
   trả, lãi ước tính. Bạn đồng ý thì Naota mới tạo đơn thật.

Sàn **không cho sửa** đơn đã tạo: sai là phải huỷ rồi lên lại. Nên bạn hãy đọc kỹ bản xem trước.
Nếu lỡ yêu cầu tạo lại y hệt một đơn vừa tạo, Naota tự chặn để không ra hai đơn.

Giỏ có hàng của 3 nhà cung cấp thì ra 3 đơn và 3 lần phí ship. Sàn tính như vậy, không phải lỗi.

---

## Khi gặp lỗi

**Naota báo không đọc được hạn dùng của token**
Bạn dán thiếu, hoặc dán nhầm ô. Làm lại mục 2 và mục 3.

**Naota báo sàn không nhận token, hoặc token đã quá hạn**
Có thể bạn chưa dán refresh token, hoặc đã đăng xuất, đổi mật khẩu trên sàn. Đăng nhập lại sàn
rồi làm lại từ mục 2 tới mục 5, nhớ dán đủ cả hai chuỗi.

**Tìm hàng không ra gì**
Nhắn "Kiểm tra kết nối TTS Dropship". Nếu phần tìm hàng báo lỗi về tên trường, thường Naota tự
sửa được ở lần gọi sau. Sàn TTS không có tài liệu chính thức cho cách gọi này nên có thể đổi bất
cứ lúc nào; gói được làm để tự theo kịp khi sàn đổi.

**Không dùng được thẻ Console**
Làm cách khác: bấm F12, chọn thẻ **Application** (trên Firefox là **Storage**), mở **Local
Storage** > `https://dropship.thitruongsi.com`. Tìm hai dòng `@publicToken` và `@refreshToken`,
bấm vào từng dòng rồi chép giá trị ở khung bên dưới.

---

## Giữ an toàn

- Hai chuỗi này mở được tài khoản bán hàng của bạn. Giữ như mật khẩu, **không đưa cho ai**, kể
  cả người xưng là nhân viên hỗ trợ của sàn.
- Naota mã hoá token trước khi lưu và không ghi token vào nhật ký.
- Gói này **không rút tiền được**. Muốn rút tiền thì vào ví trên web của sàn.
- Muốn lấy lại quyền: xoá kết nối TTS Dropship trong trang Kết nối của Naota. Nghi token bị lộ
  thì đổi mật khẩu tài khoản sàn.

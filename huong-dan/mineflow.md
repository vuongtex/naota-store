# Giao việc trên Mineflow cho NAOTA

Nối xong, bạn nhắn cho NAOTA là nó vào Mineflow xem giúp, hoặc sửa giúp nếu bạn cho phép. Ví dụ: "Shop mình đang có những trang nào?" hay "Thêm mục giờ mở cửa vào trang này".

[Mineflow](https://mineflow.vn) là phần mềm của một công ty khác, có tài khoản và bảng giá riêng. Shop dùng nó để gom hồ sơ khách về một chỗ, chia nhóm khách, làm trang bán hàng, mini app trên Zalo, biểu mẫu, và cho vài việc lặp lại tự chạy.

**Bạn chưa dùng Mineflow?** Vậy chưa cần nối. NAOTA vẫn làm các việc khác bình thường.

## Đọc trước khi cho NAOTA sửa

NAOTA có một mức quyền tên là **Viết nháp**. Với Mineflow, tên này dễ gây hiểu nhầm:

- Trang nào đang mở cho khách xem thì **sửa là khách thấy**, chỉ sau khoảng một phút. Không có bước chờ bạn duyệt.
- Mineflow không giữ các bản cũ trong trình sửa trang. Sửa sai thì có thể phải làm lại bằng tay.
- Quy trình đang chạy mà bị đổi một bước thì khách thật bị ảnh hưởng.

Mới nối xong, NAOTA luôn ở mức **Chỉ xem**. Nó chưa sửa được gì cho tới khi bạn tự đổi mức.

## Nối lần đầu

Bạn cần một tài khoản vào được [app.mineflow.vn](https://app.mineflow.vn) và đã có **tổ chức** trong đó. Tổ chức là chỗ chứa toàn bộ dữ liệu của một shop.

1. Trong NAOTA, mở **Chợ ứng dụng** và tìm Mineflow. Bấm **Cài vào máy**, xem qua thông tin rồi bấm **Cài ngay**.
2. Sang trang **Kết nối dữ liệu**, mở tab **Kết nối có sẵn**. Ở thẻ Mineflow, bấm **Nối thêm tài khoản**.
3. Bấm **Mở ra trang đăng nhập**. Một tab mới hiện ra. Đăng nhập Mineflow, chọn đúng tổ chức, rồi bấm **Cho phép**.
4. Quay về tab NAOTA và tải lại trang. Mineflow nằm trong tab **Đã nối** là được.

Bạn không phải tạo khóa hay chép mật khẩu sang NAOTA.

Giờ hỏi thử một câu. Câu này chỉ để xem, không đổi gì:

> Bên Mineflow của shop mình đang có quy trình nào tự chạy không? Nó làm gì với khách?

Rồi mở Mineflow, vào **Luồng tự động**, chọn **Quy trình**. Quy trình nào ghi **Đang hoạt động** thì phải có trong câu trả lời. Không có cái nào đang chạy thì NAOTA cũng phải nói là không có. Nếu NAOTA kể ra quy trình của shop khác, bạn đã chọn nhầm tổ chức: gỡ kết nối rồi nối lại.

## Nên cho quyền tới đâu?

Tìm việc bạn muốn nhờ trong bảng này:

| Bạn muốn NAOTA | Chọn mức | Khách có bị ảnh hưởng không? |
|---|---|---|
| Xem trang, mini app, bảng dữ liệu, quy trình | **Chỉ xem** | Không |
| Sửa chữ, ảnh, màu của trang; tạo trang, tạo bảng | **Viết nháp** | Có, nếu sửa trang đang mở |
| Soạn hoặc sửa các bước của quy trình | **Viết nháp** | Có, nếu quy trình đang chạy |
| Đổi cách ghép dữ liệu vào hồ sơ khách | **Viết nháp** | Có thể làm sai hồ sơ khách |
| Mở trang cho khách xem, ẩn trang, đổi trang chủ, tên miền | **Được làm hết** | Có |
| Bật, tắt quy trình, đổi lúc nào thì nó chạy | **Được làm hết** | Có, và có thể tốn tiền |
| Xóa | **Được làm hết** | Có, và có thể mất luôn |

Ở mức **Viết nháp**, NAOTA cũng gửi được báo lỗi cho bên Mineflow. Khi Mineflow thêm việc mới mà NAOTA chưa biết, việc đó cũng làm được ngay từ mức này.

Ở mức **Được làm hết**, mọi việc Mineflow mở cho NAOTA đều làm được, không chừa việc nào. Khi chọn mức này, bạn phải đánh dấu là đã hiểu rủi ro rồi bấm **Cho làm hết**.

Đổi mức ở trang **Kết nối dữ liệu**: mở menu của kết nối Mineflow, chọn **Sửa quyền**. Việc xong thì nên đưa về **Chỉ xem**.

### Vì sao bật quy trình lại tốn tiền?

Quy trình là chuỗi việc tự chạy. Ví dụ: khách điền biểu mẫu thì gửi tin Zalo cho khách, rồi phát một voucher. Mỗi voucher phát ra **trừ tiền thật trong ví của tổ chức**. Quy trình sai mà nhiều khách cùng kích hoạt thì bạn vừa nhắn nhầm nhiều người, vừa mất tiền.

## Cách giao việc cho đỡ lo

**Muốn sửa lớn một trang:** vào Mineflow, tự bấm **Nhân bản** để có bản sao. Bản sao chưa mở cho khách. Rồi nhắn:

> Chỉ sửa trang bản sao mình vừa tạo. Không đụng vào trang gốc.

**Muốn làm quy trình mới:** quy trình mới luôn ở trạng thái **Tạm dừng**. Cứ để NAOTA soạn, còn việc bật thì bạn tự làm trong Mineflow sau khi xem từng bước:

> Soạn quy trình cảm ơn khách điền biểu mẫu. Để tạm dừng, rồi kể lại từng bước cho mình.

**Quy trình đang chạy cần sửa:** tạm dừng nó trong Mineflow trước. Sửa xong, xem lại, rồi mới bật.

**Không dùng một quy trình nữa:** tạm dừng là đủ. Xóa quy trình thì lịch sử chạy của nó cũng mất hẳn.

## Bạn có nhiều shop

Một kết nối chỉ gắn với một tổ chức. Muốn thêm shop, bấm **Nối thêm tài khoản** ở thẻ Mineflow lần nữa và chọn tổ chức khác khi đăng nhập.

Từ đó, mỗi lần nhờ việc hãy nói rõ tên shop. Quyền cũng chỉnh riêng cho từng kết nối, nên shop này sửa được mà shop kia vẫn **Chỉ xem**.

## Khi bị kẹt

**Đăng nhập xong mà NAOTA chưa thấy gì.** Tải lại trang NAOTA. Vẫn chưa có thì mở menu của kết nối và chọn **Đăng nhập lại hoặc đổi key**.

**Tab đăng nhập báo không mở được trang.** Chuyện này hay gặp khi NAOTA chạy trên máy khác, như máy chủ thuê. Đừng đóng tab đó:

1. Chép toàn bộ địa chỉ trên thanh địa chỉ của tab bị lỗi.
2. Về NAOTA, dán vào ô **Địa chỉ trang hiện ra sau khi đăng nhập**.
3. Bấm **Xong bước này**.

Địa chỉ ấy có mã đăng nhập dùng một lần. Đừng gửi cho ai, kể cả người đang hỗ trợ bạn.

**Đang dùng được thì ngừng.** Trong menu của kết nối, bấm **Thử kết nối**. Nếu báo lỗi thì đăng nhập lại. Cũng nên hỏi người cùng quản lý shop: ai trong tổ chức cũng có thể đã cắt kết nối từ phía Mineflow.

**NAOTA nói không được phép làm.** Xem lại bảng ở trên coi việc đó cần mức nào. Chỉ nâng mức khi bạn hiểu việc đó ảnh hưởng tới khách ra sao.

**Làm nhiều việc liền nhau thì bị từ chối.** Mineflow nhận nhiều nhất 120 lượt gọi mỗi phút cho một khóa. Chờ một lát rồi bảo NAOTA làm tiếp.

## Không muốn nối nữa

Cắt ở cả hai nơi cho chắc:

- **Ở NAOTA:** trang **Kết nối dữ liệu**, mở menu của kết nối Mineflow, chọn **Gỡ kết nối**.
- **Ở Mineflow:** chọn đúng tổ chức, mở **Hồ sơ cá nhân**, tab **Khóa API**. Tìm dòng ứng với lần nối NAOTA và thu hồi nó. Mineflow bắt gõ lại tên của khóa để xác nhận.

Chưa chắc dòng nào là của NAOTA thì xem ngày tạo và lần dùng gần nhất, rồi hỏi những người cùng quản lý. Đừng thu hồi bừa: việc này không làm lại được, và công cụ khác đang dùng khóa đó sẽ ngừng ngay.

Gỡ kết nối không xóa trang hay hồ sơ khách. Quy trình đang bật trong Mineflow **vẫn chạy tiếp**. Muốn dừng thì vào Mineflow tạm dừng nó.

## Xem thêm ở Mineflow

- [Tài liệu cách dùng](https://docs.mineflow.vn/docs)
- [Quy trình chạy ra sao](https://docs.mineflow.vn/docs/quy-trinh/tong-quan)
- [Khóa API: ai đang được vào dữ liệu của shop](https://docs.mineflow.vn/docs/ho-so/khoa-api)
- [Bảng giá và giới hạn từng gói](https://mineflow.vn/bang-gia)

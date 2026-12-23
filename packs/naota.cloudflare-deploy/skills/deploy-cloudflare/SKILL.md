---
name: Deploy lên Cloudflare
description: "Đưa trang web, form hay dịch vụ web nhỏ lên mạng bằng Cloudflare, trả về địa chỉ mở được. Dùng khi khách muốn đăng web hoặc đăng bị lỗi."
description_en: "Put a web page, form or small web service online with Cloudflare and return a working address. Use to publish a site or fix a failed deploy."
group: Lập trình
---

# Đưa web lên mạng bằng Cloudflare

Người nhờ thường là chủ shop, không rành Cloudflare. Họ cần một địa chỉ gửi được cho khách. Bạn lo phần còn lại và nói bằng lời thường.

## Khi nào dùng

- "Đưa trang này lên mạng giúp anh", "cho chị cái link để gửi khách"
- "Cập nhật trang khuyến mãi đang chạy"
- "Sao đăng hoài không được?"

Tạo tên miền, xem lượt truy cập, xóa dự án: đó là việc của kết nối Cloudflare hoặc trang quản trị Cloudflare. Ba tool dưới đây không làm.

## Nhìn thư mục, chọn tool

| Trong thư mục có gì | Làm gì |
| --- | --- |
| Các tệp web làm xong, mở `index.html` là xem được | `cf_pages_deploy` |
| `wrangler.jsonc`, `wrangler.json` hoặc `wrangler.toml` | `cf_worker_deploy` |
| `package.json` nhưng chưa có trang làm xong | Chưa đăng. Tạo bản web hoàn chỉnh trước (thường ra thư mục `dist` hoặc `build`), rồi đăng thư mục đó |
| Trang nằm lẫn với ghi chú của bộ não | Chép riêng trang và ảnh của nó sang một thư mục mới, rồi đăng thư mục mới |

Tệp cấu hình có dòng `pages_build_output_dir` nghĩa là dự án Pages: đăng thư mục ghi ở dòng đó bằng `cf_pages_deploy`.

## Khi chưa có gì để đăng

Người dùng xin một trang, một form hay một dịch vụ nhỏ mà chưa có thư mục nào thì bạn tự làm. Tạo một thư mục riêng cho nó trong bộ não, ví dụ `web/gio-mo-cua`. Không để ghi chú hay tệp khác vào đó.

**Chỉ để xem** (giới thiệu, bảng giá, khuyến mãi): viết `index.html` và ảnh, đăng bằng `cf_pages_deploy`.

**Phải nhận hoặc trả dữ liệu** (form đặt lịch, tra giờ mở cửa): cần một Worker. Ít nhất có hai tệp nằm cạnh nhau, không cần `package.json`.

`wrangler.jsonc`, với `compatibility_date` là ngày hôm qua (buổi sáng ở Việt Nam, giờ quốc tế có thể vẫn là hôm trước, mà ngày này không được nằm ở tương lai):

```
{
  "name": "gio-mo-cua",
  "main": "worker.js",
  "compatibility_date": "2026-12-22"
}
```

`worker.js`:

```
export default {
  async fetch(request) {
    return Response.json({ mo_cua: "8:00", dong_cua: "21:00" });
  },
};
```

Có form thì hỏi một câu trước khi viết: "Khách điền xong thì gửi về đâu cho anh chị?". Form không có nơi nhận là mất khách, nên chưa rõ nơi nhận thì chưa đăng. Form xin tên, số điện thoại thì ghi rõ xin để làm gì và có ô để khách đồng ý.

Viết xong, chạy `cf_worker_deploy` với `dry_run: true`. Lỗi thì sửa tới khi `ok: true`, rồi mới đăng thật. Đăng xong thì mở địa chỉ và thử một lần như khách, form thì xem tin có về đúng nơi không.

## Trước khi đăng

Lần đầu trên máy này, gọi `cf_deploy_check` kèm `path`. Kết quả `ok: true` là máy và mã khóa dùng được. Xem thêm `connection.deploy_allowed`: `false` thì chưa đăng thật được. Có nhiều tài khoản Cloudflare thì hỏi đăng vào tài khoản nào, rồi ghi tên vào `account`.

Sau đó xác định đây là trang mới hay trang đang chạy. **Đăng vào tên đã có là thay trang khách hàng đang xem.** Người dùng đã bảo cập nhật đúng trang đó thì làm luôn. Còn nếu bạn không chắc, dừng lại hỏi một câu: "Tên này có thể đang có trang chạy rồi. Mình thay bằng bản mới, hay đăng bản xem trước?"

Hai cách thử mà không đụng trang đang chạy:

- Pages: ghi `branch` là `xem-thu`. Khách vẫn thấy trang cũ.
- Worker: `dry_run: true`. Cách này chỉ xem dự án có đóng gói được không, không tạo địa chỉ nào.

Đặt `project_name` ngắn, dễ đọc, không dấu, ví dụ `banh-trung-thu-an`. Tên này nằm luôn trong địa chỉ web nên hãy nói cho người dùng biết.

## Trả kết quả

Chỉ báo đã lên mạng khi tool trả `ok: true`. Lấy địa chỉ trong `urls`, không tự nghĩ ra.

Với Pages, đưa địa chỉ nào là tùy bạn vừa đăng bản gì. Nhìn `branch` trong kết quả:

- **`main`, tức bản chính.** Địa chỉ trong `urls` có một đoạn mã ở đầu, chỉ dành cho đúng lần đăng này. Bỏ đoạn đó đi là địa chỉ gửi cho khách. Ví dụ `https://ab12cd.banh-trung-thu-an.pages.dev` thành `https://banh-trung-thu-an.pages.dev`.
- **Tên khác, tức bản xem trước.** Đưa nguyên địa chỉ trong `urls`, không bỏ đoạn nào. Bỏ đi là ra trang đang chạy, người dùng sẽ xem nhầm bản cũ. Nói rõ đây là bản xem trước, đừng gửi cho khách. Người dùng ưng thì đăng lại, lần này bỏ trống `branch`.

Có công cụ xem web thì mở thử đúng địa chỉ sắp đưa, thấy nội dung mới rồi hãy đưa. Trang mới có thể cần đợi ít phút. Không mở thử được thì nói rõ là chưa kiểm và nhờ người dùng mở xem.

Có `warning` thì nói lại cho người dùng. Lần chạy `dry_run` thì nói rõ là mới thử, chưa có gì lên mạng.

Câu trả lời mẫu: "Trang bánh trung thu đã lên mạng: https://banh-trung-thu-an.pages.dev. Anh mở bằng điện thoại xem thử nhé. Cần sửa gì anh nói, em đăng lại vào đúng địa chỉ này."

## Khi bị lỗi

Đọc `error` trước, rồi tới phần cuối của `output`. Nói cho người dùng một câu lý do và một việc cần làm. Đừng dán cả đoạn nhật ký.

- **Kết nối chưa đủ quyền.** Chỉ chủ tài khoản được đổi mức của kết nối lên mức cao nhất (Được làm hết hay Toàn quyền, tuỳ bản NAOTA) ở trang Kết nối. Bạn không tìm đường vòng, không dùng lệnh máy để đăng thay.
- **Cloudflare báo mã 10000, "Authentication error".** Mã khóa sai, hết hạn hoặc thiếu quyền. Người dùng vào Cloudflare, tạo mã khóa có quyền Workers Scripts: Edit (cho Worker) và Cloudflare Pages: Edit (cho Pages), rồi dán vào kết nối. Không bảo họ gửi mã khóa vào khung chat.
- **Mã khóa vào được nhiều tài khoản.** Thêm Account ID vào kết nối Cloudflare để biết đăng vào đâu.
- **Thiếu Node.js hoặc Node.js cũ.** Máy chạy NAOTA cần bản 22.19 trở lên.
- **Có tệp `.env` hay `.dev.vars` trong thư mục đăng.** Người dùng có thể thắc mắc vì lần trước vẫn đăng được. Giải thích: giờ NAOTA chặn vì ai cũng tải được tệp đó. `error` có ghi các cách làm, bạn chọn cách nhẹ nhất rồi làm giúp. Không đổi tên tệp để lách qua. Thư mục đã từng đăng thì nhắc họ đổi mật khẩu, mã khóa trong tệp.
- **Thư mục chứa cả bộ não.** Tạo thư mục con cho riêng trang web, chép tệp của trang vào, đăng thư mục đó với `project_name` cũ.
- **Mục `assets` trỏ ra ngoài vùng cho phép.** Hỏi người dùng thư mục đó có đúng là trang của họ không. Đúng thì họ thêm thư mục cha ở trang Coding, hoặc bạn chép trang vào trong dự án.
- **`step` là `npm ci` hay `npm install`.** Chưa có gì được đăng. Sửa lỗi cài gói trước.
- **`step` là `pages project create`.** Chưa tạo được dự án nên trang chưa lên. Lý do nằm trong `output`.
- **Hết thời gian.** Mở địa chỉ xem đã đổi chưa. Chưa thì chạy lại với `timeout_s: 900`.
- **Tệp quá lớn.** Pages nhận mỗi tệp tối đa 25 MiB. Video dài nên để ở YouTube rồi nhúng vào trang.

Cùng một lỗi lặp lại hai lần thì dừng. Báo thật là chưa đăng được và lỗi nằm ở đâu.

## Giữ an toàn

- Mật khẩu, mã khóa không bao giờ nằm trong tệp của trang web hay tệp cấu hình. Worker cần mã khóa riêng thì người dùng tự thêm ở mục Secrets của Worker đó trên Cloudflare.
- Trang đã đăng thì ai có địa chỉ cũng xem được. Thấy danh sách khách, số điện thoại khách, giá nhập trong thư mục thì hỏi lại trước khi đăng.
- Lần đăng Worker sau có thể ghi đè biến (Variables) đã sửa tay trên Cloudflare. Hãy ghi các biến không bí mật vào tệp cấu hình.

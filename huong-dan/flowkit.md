# FlowKit và Naota: làm video AI bằng Google Flow

FlowKit ([trang mã nguồn](https://github.com/crisng95/flowkit)) giúp bạn làm video AI trên Google Flow
(Veo 3, Omni). Nó lo trọn đường đi: ý tưởng, kịch bản, nhân vật, ảnh từng cảnh, các đoạn clip 8 giây,
giọng đọc, nhạc nền, ghép thành phim, làm ảnh bìa và đăng lên YouTube.

Khi cài gói **FlowKit** trong Kho cài đặt, Naota chỉ nhận thêm **41 skill** (các công thức làm việc).
Những skill này gọi tới máy chủ FlowKit chạy ngay trên máy bạn. Vì vậy bạn phải tự cài FlowKit một lần,
theo các bước bên dưới. Nếu chưa cài, skill vẫn hiện trong Naota nhưng không làm ra ảnh hay video nào.

## Trước khi bắt đầu, bạn cần có

- Máy Mac hoặc máy Linux. Dùng Windows thì cài thêm [WSL](https://learn.microsoft.com/vi-vn/windows/wsl/install).
- Python bản 3.10 trở lên, ffmpeg và trình duyệt Chrome.
- Một tài khoản Google vào được [Google Flow](https://flow.google.com/).

## 1. Đưa FlowKit về máy

Chạy hai lệnh này trong cửa sổ dòng lệnh. Lệnh đầu tải mã về thư mục `~/flowkit`, lệnh sau chạy
`setup.sh`: nó tự kiểm tra rồi cài Python, ffmpeg, môi trường ảo và các thư viện còn thiếu.

```bash
git clone https://github.com/crisng95/flowkit.git ~/flowkit
cd ~/flowkit && ./setup.sh
```

## 2. Gắn tiện ích vào Chrome

1. Gõ `chrome://extensions` vào thanh địa chỉ, rồi bật **Developer mode** (Chế độ nhà phát triển).
2. Bấm **Load unpacked** (Tải tiện ích đã giải nén) và chọn thư mục `~/flowkit/extension`.
3. Vào [flow.google.com](https://flow.google.com/), đăng nhập, rồi **giữ tab đó luôn mở** trong lúc làm
   video. Chỉ có trang Flow mới ký được các yêu cầu gửi đi, nên đóng tab là FlowKit ngừng chạy.

## 3. Tạo dự án trên Flow và bật máy chủ

1. Trên giao diện Flow, tạo một dự án mới. Nhìn lên thanh địa chỉ và chép mã dự án, là chuỗi có dạng
   `xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx`.
2. Bật máy chủ FlowKit, thay `<mã dự án>` bằng mã vừa chép:

```bash
cd ~/flowkit && source venv/bin/activate && FLOW_PROJECT_ID=<mã dự án> python -m agent.main
```

3. Mở thêm một cửa sổ dòng lệnh nữa để kiểm tra:

```bash
curl http://127.0.0.1:8100/health
```

Kết quả có dòng `"extension_connected": true` là máy chủ đã sẵn sàng.

## 4. Cài gói trong Naota

1. Trong Naota, mở **Kỹ năng**, chọn thẻ **Kho cài đặt**, kéo tới mục **Repo khuyên dùng**.
2. Tìm **FlowKit: Làm video AI bằng Google Flow** và bấm **Cài đặt**.
3. Lúc làm việc, để Naota chạy lệnh **ngay trong thư mục `~/flowkit`**. Nhiều skill dùng các script đã có
   sẵn trong thư mục đó (như `scripts/`, `youtube/`).

Sau đó bạn cứ nói chuyện bình thường với Naota. Ví dụ: "Làm giúp mình một video 3 cảnh về chú mèo bay
vào vũ trụ, khung dọc, kiểu hoạt hình 3D". Naota sẽ dùng `fk-pipeline` để đi hết các bước. Bạn cũng có
thể gọi riêng từng skill, như `fk-create-project`, `fk-gen-images`, `fk-gen-videos`, `fk-concat`.

Nếu gặp lỗi, bảo Naota dùng `fk-doctor`. Skill này biết các lỗi hay gặp và cách sửa từng lỗi.

## Cẩn thận với tài khoản Google

Người làm ra FlowKit có ghi lại: một vài tài khoản đã bị Google chặn tạo video trong Flow sau khi dùng
thử FlowKit. Vì vậy:

- Hãy dùng **một tài khoản Google phụ**, đừng dùng tài khoản chính.
- Nếu thấy lỗi `PUBLIC_ERROR_UNUSUAL_ACTIVITY`, hãy **ngừng ngay**, đừng cố chạy tiếp. FlowKit sẽ tự
  nghỉ 1 giờ.

## Khi có bản mới

Gói này đi theo kho mã gốc của FlowKit. Mỗi ngày Kho so lại với bản gốc; có bản mới thì Naota báo ở
biểu tượng chuông, bạn chỉ cần bấm **Cập nhật**. Riêng máy chủ FlowKit trên máy bạn thì bạn tự cập nhật
bằng lệnh:

```bash
cd ~/flowkit && git pull && ./setup.sh
```

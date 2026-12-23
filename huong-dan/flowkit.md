# Làm video AI bằng FlowKit

FlowKit là phần mềm miễn phí của [một tác giả bên ngoài](https://github.com/crisng95/flowkit). Nó thay bạn bấm trên Google Flow để tạo ảnh và video. Gói trong NAOTA chỉ dạy Naota ra lệnh cho FlowKit. Phần mềm thì bạn phải tự cài, có gõ lệnh.

> **Có thể mất quyền tạo video của tài khoản Google.** Đã có người [báo như vậy](https://github.com/crisng95/flowkit/issues/67) sau khi thử FlowKit, tự bấm tay cũng không tạo được nữa. FlowKit không phải của Google hay NAOTA. Đừng dùng tài khoản giữ email khách, Drive hay kênh YouTube của shop. Dùng tài khoản khác cũng không chắc an toàn.

Bạn cần NAOTA chạy ngay trên máy tính của mình (máy chủ thuê không dùng được) và tài khoản Google tạo được video ở Google Flow. Mỗi đoạn dài 8 giây, FlowKit nối lại. Làm nét video hiện không chạy. Nhạc, giọng đọc, đăng YouTube phải cài riêng.

## Cài lần đầu

**1. Cài đồ nghề:** [Chrome](https://www.google.com/chrome/), [Python](https://www.python.org/downloads/) từ 3.10, [ffmpeg](https://ffmpeg.org/download.html), [git](https://git-scm.com/downloads). Máy Windows thì cài [WSL](https://learn.microsoft.com/vi-vn/windows/wsl/install) (một máy Linux nhỏ trong Windows) và làm trong đó, đừng dùng Git Bash. NAOTA chạy thẳng trên Windows có thể không thấy thư mục trong WSL, nên nhờ người rành máy.

**2. Tải FlowKit.** Mở cửa sổ dòng lệnh, chạy từng dòng:

```bash
git clone https://github.com/crisng95/flowkit.git
cd flowkit
bash setup.sh
```

Báo thiếu gì thì cài rồi chạy lại dòng cuối. Có thêm thư mục `venv` là được.

**3. Gắn vào Chrome.** Mở `chrome://extensions`, bật **Chế độ dành cho nhà phát triển**, bấm **Tải tiện ích đã giải nén**, chọn thư mục `extension` trong `flowkit`. Dùng WSL thì tìm thư mục từ `\\wsl$`.

**4. Tạo dự án.** Mở [flow.google.com](https://flow.google.com/) trong Chrome đó, đăng nhập, tự tạo dự án. Chép mã dự án: dãy chữ số dài trên ô địa chỉ. Để nguyên thẻ này.

**5. Bật FlowKit.** Trong thư mục `flowkit`, thay mã của bạn rồi chạy:

```bash
source venv/bin/activate
export FLOW_PROJECT_ID=ma-du-an-vua-chep
python -m agent.main
```

Đừng đóng cửa sổ này. Mở [127.0.0.1:8100/health](http://127.0.0.1:8100/health), thấy `"extension_connected": true` là được. Thấy `false` thì xem lại bước 3 và 4.

**6. Thêm gói.** Trong NAOTA, mở **Chợ ứng dụng**, tìm `FlowKit`, bấm nút cài.

## Video đầu tiên

Nhắn lần lượt, thay đường dẫn:

> FlowKit nằm ở /home/toi/flowkit. Xem đã sẵn sàng chưa, chưa tạo gì cả.

> Tạo dự án 2 cảnh, video dọc: khay bánh mì mới ra lò, rồi người bán gói bánh. Làm ảnh trước rồi dừng cho tôi xem.

Tạo video có thể trừ credit trong tài khoản Google Flow, nên ưng ảnh rồi hãy nhắn:

> Ảnh được rồi. Chuyển thành video rồi ghép lại.

Muốn gọi đích danh kỹ năng: `fk-create-project` mở dự án, `fk-gen-images` tạo ảnh, `fk-gen-videos` tạo video, `fk-concat` ghép, `fk-pipeline` làm nốt mọi bước, `fk-status` xem tiến độ, `fk-doctor` tìm lỗi.

Lần sau chỉ mở thẻ Google Flow, làm lại bước 5. Cập nhật FlowKit: chạy `git pull`, `bash setup.sh`, tải lại tiện ích.

## Khi bị kẹt

- **`PUBLIC_ERROR_UNUSUAL_ACTIVITY`:** Google thấy hoạt động lạ. Dừng tạo ngay. FlowKit tự khoá 1 giờ. Sau đó tự tạo thử trên Google Flow, không được thì đừng dùng FlowKit nữa.
- **`NO_FLOW_PROJECT`:** bấm Ctrl + C, làm lại bước 5 với đúng mã.
- **Trang health không mở được:** FlowKit chưa chạy, xem cửa sổ dòng lệnh.
- **Lỗi khác:** nhắn "Dùng fk-doctor xem FlowKit bị gì, giải thích trước khi sửa".

Không dùng nữa thì gỡ tiện ích trong Chrome, xoá thư mục `flowkit`, gỡ gói trong **Chợ ứng dụng**.

# Làm video AI bằng FlowKit

FlowKit là phần mềm miễn phí, mã mở, do [một tác giả bên ngoài](https://github.com/crisng95/flowkit) viết. Nó thay bạn bấm trên trang Google Flow để tạo ảnh và video. Gói FlowKit trong NAOTA dạy Naota cách ra lệnh cho phần mềm đó.

Nói cách khác, bạn cần hai thứ:

- **Gói FlowKit trong NAOTA**: vài cú bấm là có.
- **Phần mềm FlowKit trên máy tính**: phải tự cài, có gõ lệnh. Thiếu nó thì không ra được video nào.

## Quyết định trước khi cài

> **Có thể ảnh hưởng tới tài khoản Google.** Có người báo rằng sau khi thử FlowKit, Google không cho tài khoản của họ tạo video nữa, kể cả khi tự bấm tay. Tác giả ghi lại chuyện này ở [báo cáo số 67](https://github.com/crisng95/flowkit/issues/67). FlowKit không phải sản phẩm của Google, cũng không phải của NAOTA.

Đừng đăng nhập bằng tài khoản mà cửa hàng đang sống nhờ nó, ví dụ tài khoản giữ email khách, Drive hay kênh YouTube. Dùng tài khoản khác cũng không chắc là an toàn. Nếu mất quyền tạo video là chuyện lớn với bạn, hãy tự làm trên trang Google Flow và dừng ở đây.

FlowKit hợp với bạn khi cả bốn câu đều đúng:

1. Bạn có máy tính để bật trong lúc làm video.
2. NAOTA chạy ngay trên máy tính đó. NAOTA thuê chỗ trên mạng (VPS) không với tới FlowKit nằm ở máy nhà bạn.
3. Tài khoản Google của bạn vào được [Google Flow](https://flow.google.com/) và tạo được video ở đó.
4. Bạn dám gõ vài dòng lệnh, hoặc có người rành máy ngồi cùng.

Bạn sẽ nhận được từng đoạn dài 8 giây, rồi FlowKit nối chúng lại. Tính năng làm nét video hiện không chạy, do Google Flow đổi hệ thống từ tháng 9/2026. Nhạc nền, giọng đọc và đăng YouTube là phần thêm, phải cài riêng.

## Cài lần đầu

Làm lần lượt. Trạm nào chưa thấy dấu hiệu đúng thì chưa đi tiếp.

### Trạm 1. Máy có đủ đồ nghề

Cần có [Chrome](https://www.google.com/chrome/), [Python](https://www.python.org/downloads/) từ bản 3.10, [ffmpeg](https://ffmpeg.org/download.html) (đi kèm ffprobe) và [git](https://git-scm.com/downloads).

Máy Windows thì làm trong WSL, tức là một máy Linux nhỏ chạy bên trong Windows. Microsoft có [trang chỉ cách cài WSL](https://learn.microsoft.com/vi-vn/windows/wsl/install). Cài Python và ffmpeg ở trong WSL, còn Chrome vẫn là Chrome của Windows. Đừng dùng Git Bash: các lệnh ở Trạm 2 và Trạm 5 dễ hỏng ở đó.

FlowKit nằm trong WSL mà NAOTA chạy thẳng trên Windows thì Naota có thể không vào được thư mục FlowKit. Chỗ này nên nhờ người rành máy xem giúp.

### Trạm 2. Tải FlowKit về

Mở cửa sổ dòng lệnh (trên Windows là cửa sổ của WSL), chạy từng dòng:

```bash
git clone https://github.com/crisng95/flowkit.git
cd flowkit
bash setup.sh
```

File `setup.sh` xem máy còn thiếu gì. Thiếu Python, pip hay ffmpeg thì nó báo tên rồi dừng, chứ không cài thay bạn. Cài món đó xong, chạy lại dòng cuối.

**Đúng thì thấy:** lệnh chạy hết, không báo thiếu, và trong thư mục `flowkit` có thêm thư mục `venv`.

Ghi lại thư mục `flowkit` nằm ở đâu. Lát nữa Naota sẽ hỏi tới.

### Trạm 3. Gắn FlowKit vào Chrome

1. Gõ `chrome://extensions` vào ô địa chỉ của Chrome.
2. Bật **Chế độ dành cho nhà phát triển** (Developer mode).
3. Bấm **Tải tiện ích đã giải nén** (Load unpacked), chọn thư mục `extension` nằm trong `flowkit`. Nếu tải bằng WSL, gõ `\\wsl$` vào ô địa chỉ của File Explorer để tìm tới nó.

**Đúng thì thấy:** FlowKit hiện trong danh sách tiện ích và đang bật.

### Trạm 4. Tạo dự án trên Google Flow

Bằng chính Chrome đó, mở [flow.google.com](https://flow.google.com/), đăng nhập, rồi tự tạo một dự án mới. FlowKit không tạo dự án thay bạn được.

Nhìn lên ô địa chỉ khi dự án đang mở. Trong đó có một dãy chữ và số dài, ngăn bằng dấu gạch ngang. Đó là mã dự án, hãy chép lại. Để nguyên thẻ này, đừng đóng.

### Trạm 5. Bật máy FlowKit

Vẫn trong thư mục `flowkit`, thay phần chữ sau dấu bằng rồi chạy:

```bash
source venv/bin/activate
export FLOW_PROJECT_ID=ma-du-an-vua-chep
python -m agent.main
```

Để cửa sổ này mở. Đóng nó là FlowKit tắt.

**Đúng thì thấy:** mở [127.0.0.1:8100/health](http://127.0.0.1:8100/health) trong Chrome, trong dòng chữ hiện ra có `"extension_connected": true`. Nếu là `false`, xem lại Trạm 3 và thẻ Google Flow.

### Trạm 6. Thêm gói vào NAOTA

1. Trong NAOTA, mở trang **Chợ ứng dụng**, tìm `FlowKit`.
2. Bấm **Cài vào máy**. NAOTA cho xem trong gói có gì.
3. Đọc xong, bấm **Cài ngay**.

**Đúng thì thấy:** trang **Kỹ năng** có thêm các mục bắt đầu bằng `fk-`.

## Video đầu tiên

Vào trang **Trò chuyện**. Câu đầu tiên nên cho Naota biết FlowKit nằm ở đâu, vì nhiều việc phải chạy từ đúng thư mục đó. Ví dụ:

> FlowKit nằm ở thư mục /home/toi/flowkit. Hãy vào đó và xem FlowKit đã sẵn sàng chưa. Chưa tạo gì cả.

Khi Naota báo sẵn sàng, làm thử thật nhỏ:

> Tạo dự án FlowKit có 2 cảnh, video dọc. Cảnh 1: tiệm bánh lúc sáng sớm, khay bánh mì mới ra lò. Cảnh 2: người bán gói bánh vào túi giấy. Làm ảnh trước rồi dừng cho tôi xem.

Ưng ảnh rồi mới cho làm tiếp:

> Ảnh được rồi. Chuyển hai ảnh thành video, sau đó ghép lại.

Xem ảnh trước giúp bạn đỡ tốn lượt tạo video cho cảnh chưa ưng.

Muốn gọi đích danh kỹ năng thì dùng các tên này:

| Bạn cần | Kỹ năng |
|---|---|
| Mở dự án mới | `fk-create-project` |
| Tạo ảnh từng cảnh | `fk-gen-images` |
| Biến ảnh thành video | `fk-gen-videos` |
| Ghép các đoạn | `fk-concat` |
| Để Naota làm nốt mọi bước còn lại | `fk-pipeline` |
| Hỏi đang làm tới đâu | `fk-status` |
| Tìm nguyên nhân lỗi | `fk-doctor` |

## Những lần sau

Không phải cài lại. Chỉ cần mở thẻ Google Flow đã đăng nhập, làm lại Trạm 5, rồi nói chuyện với Naota. Giữ cả thẻ Flow lẫn cửa sổ dòng lệnh tới khi làm xong.

Gói trong NAOTA và phần mềm FlowKit có bản mới riêng:

- Gói: vào **Chợ ứng dụng**, bấm **Lên bản mới**.
- Phần mềm: mở dòng lệnh trong thư mục `flowkit`, chạy `git pull` rồi `bash setup.sh`. Sau đó vào `chrome://extensions` bấm nút tải lại ở FlowKit.

## Khi bị kẹt

**`PUBLIC_ERROR_UNUSUAL_ACTIVITY`.** Google thấy tài khoản có hoạt động lạ. Dừng lại, đừng ra lệnh tạo thêm. FlowKit tự khoá việc tạo mới trong 1 giờ, tắt mở lại cũng không mở khoá. Hết giờ, tự tạo thử một đoạn trên trang Google Flow. Tự tạo còn chưa được thì đừng dùng FlowKit tiếp.

**`NO_FLOW_PROJECT`.** FlowKit không biết dự án nào. Tắt nó bằng Ctrl + C, làm lại Trạm 5 với đúng mã dự án.

**Trang health không mở được.** FlowKit chưa chạy. Xem cửa sổ dòng lệnh còn mở không và có báo lỗi gì.

**Naota nói không tìm thấy file.** Nhắn lại cho nó đường dẫn đầy đủ của thư mục `flowkit`.

**Lỗi khác.** Nhắn: "Dùng fk-doctor xem FlowKit bị gì, giải thích cho tôi trước khi sửa." Lỗi của chính FlowKit thì xem [trang của tác giả](https://github.com/crisng95/flowkit).

Không dùng nữa thì gỡ FlowKit trong `chrome://extensions`, xoá thư mục `flowkit`, và bấm **Gỡ khỏi máy** ở gói trong **Chợ ứng dụng**.

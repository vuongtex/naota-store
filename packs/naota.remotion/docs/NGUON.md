# Gói Remotion: skill đến từ đâu

Gói này của kho Naota **không chứa tệp nào của Remotion**. Trong gói chỉ có tờ khai `naota-pack.yaml` và trang này.

## Lúc bạn bấm Cài

- Naota hiện điều khoản giấy phép của Remotion. Bạn đọc rồi tick ô đồng ý thì mới cài được.
- Sau đó chính máy chạy Naota của bạn tải 14 skill từ GitHub của Remotion: repo [remotion-dev/skills](https://github.com/remotion-dev/skills), thư mục `skills`. Đây là bộ skill Remotion tự phát hành.
- Naota tải đúng một commit đã ghim, ghi ở ô `fetch.ref` trong `naota-pack.yaml`. Ai cài cũng nhận cùng một bản.
- Skill tải về giữ y như Remotion viết. Naota không dịch, không sửa.

## Giấy phép

Remotion dùng giấy phép riêng tên **Remotion License**: <https://www.remotion.dev/license>

- Miễn phí cho cá nhân, tổ chức phi lợi nhuận, và công ty có từ 3 nhân viên trở xuống. Dùng thử để xem có hợp không cũng miễn phí.
- Công ty có hơn 3 nhân viên phải mua giấy phép công ty của Remotion trước khi dùng. Giá xem ở remotion.dev.
- Không được chép hay sửa mã Remotion để bán lại thành sản phẩm của mình.

Naota không bán giấy phép Remotion và không phát lại skill của Remotion. Remotion có báo giấy phép sẽ đổi một chút từ bản Remotion 5.0, nên đọc lại trang giấy phép khi nâng cấp.

## Khi Remotion ra bản mới

Kho Naota tự xem commit mới nhất ở nhánh `main` của Remotion. Có commit mới thì người giữ kho đọc lại trước, rồi mới dời ô `fetch.ref` và ra bản gói mới. Naota báo ở cái chuông, bạn bấm Cập nhật.

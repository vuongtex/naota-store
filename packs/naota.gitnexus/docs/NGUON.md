# Gói GitNexus: skill đến từ đâu

Gói này của kho Naota **không chứa tệp nào của GitNexus**. Trong gói chỉ có tờ khai `naota-pack.yaml` và trang này.

## Lúc bạn bấm Cài

- Naota hiện điều khoản giấy phép của GitNexus. Bạn đọc rồi tick ô đồng ý thì mới cài được.
- Sau đó chính máy chạy Naota của bạn tải 12 skill từ GitHub của tác giả: repo [abhigyanpatwari/GitNexus](https://github.com/abhigyanpatwari/GitNexus), thư mục `gitnexus-claude-plugin/skills`.
- Naota tải đúng một commit đã ghim, ghi ở ô `fetch.ref` trong `naota-pack.yaml`. Vì vậy ai cài cũng nhận cùng một bản, không bị đổi ngầm.
- Skill tải về giữ y như tác giả viết. Naota không dịch, không sửa.

## Giấy phép

GitNexus theo giấy phép **PolyForm Noncommercial 1.0.0**: <https://polyformproject.org/licenses/noncommercial/1.0.0>

- Chỉ được dùng cho việc phi thương mại.
- Không dùng cho việc kinh doanh, dự án có thu tiền, hay công việc làm cho công ty.
- Muốn dùng thương mại thì phải xin phép tác giả Abhigyan Patwari.

Naota không bán GitNexus và không phát lại bản sao nào của nó.

## Khi tác giả ra bản mới

Kho Naota tự xem commit mới nhất ở nhánh `main` của tác giả. Có commit mới thì người giữ kho đọc lại trước, rồi mới dời ô `fetch.ref` và ra bản gói mới. Naota báo ở cái chuông, bạn bấm Cập nhật.

## Cần thêm gì

Các skill dùng công cụ dòng lệnh của GitNexus. Trước khi dùng, chạy `npx gitnexus analyze` trong thư mục mã nguồn của bạn.

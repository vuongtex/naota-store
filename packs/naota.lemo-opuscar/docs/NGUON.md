# Gói này lấy từ đâu

Skill trong gói chép từ [lemomo-ai/lemo-opuscar](https://github.com/lemomo-ai/lemo-opuscar), đúng commit
`413a6bd6d78ebd3bdd5abaec9538a26867f890df`, thư mục `plugin/skills/lemo-opuscar`.

| Skill | Lấy từ thư mục |
|---|---|
| `lemo-opuscar` | `plugin/skills/lemo-opuscar` |

## Giấy phép

Ở commit `413a6bd6` trên, tác giả cấp giấy phép **MIT**. Bản giấy phép đó nằm ở `docs/LICENSE-goc.txt`.
Giấy phép MIT này áp dụng cho đúng commit đó, và gói chỉ dùng commit đó.

Các commit sau của repo đã đổi sang giấy phép **CC BY-NC 4.0**, tức là cấm dùng vào việc kinh doanh.
Vì vậy kho Naota không lấy bản mới của repo nữa:

- Gói đứng yên ở commit `413a6bd6`. Việc kho tự so với repo của tác giả mỗi ngày đã tắt cho gói này.
- Thư viện phong cách mà skill tải về máy bạn cũng được ghim vào đúng commit đó (xem mục dưới).

## Chỗ duy nhất kho Naota sửa

Tệp `skills/lemo-opuscar/scripts/setup.sh` là chữ của tác giả theo MIT, giấy phép MIT cho phép sửa.

- Bản gốc tải thư viện phong cách từ nhánh `main` của repo, và mỗi lần chạy lại kéo bản `main` mới nhất.
- Bản trong gói tải và giữ đúng commit `413a6bd6` (biến `PIN` ở đầu tệp). Thư viện đã tải trước đó từ `main` sẽ được đưa về commit này ở lần chạy sau.
- Mọi phần khác của tệp và của skill giữ y như tác giả viết.

## Cần biết thêm

- Lệnh `tools/fetch.sh` trong thư viện tải ảnh và tệp lớn từ trang phát hành (release) trên GitHub của tác giả. Các tệp đó có thể theo điều khoản riêng của tác giả, hãy đọc trang phát hành trước khi dùng cho việc kinh doanh.

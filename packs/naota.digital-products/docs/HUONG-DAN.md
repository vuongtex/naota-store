# Sản phẩm số & bán hàng (`naota.digital-products`)

Gói này giúp bạn biến kỹ năng sẵn có thành một sản phẩm số và bán nó cho đàng hoàng. Có 4 trợ lý và 3 quy trình. Lời hứa nào trên trang bán cũng bị soát lại xem sản phẩm có làm được không.

## Ba quy trình dùng khi nào

| Quy trình | Dùng khi | Các bước |
|---|---|---|
| `y-tuong-thanh-san-pham-so` (Từ kỹ năng ra sản phẩm số) | Biết mình giỏi việc gì nhưng chưa biết bán gì | bh-chien-luoc-offer, rồi bh-chien-luoc-offer lần nữa |
| `dung-trang-ban-hang` (Dựng trang bán hàng) | Đã có sản phẩm, cần trang bán | bh-chien-luoc-offer, rồi bh-viet-ban-hang |
| `cham-khach-sau-mua` (Chăm khách sau mua) | Đã có người mua, muốn họ có kết quả và để lại lời nhận xét | bh-cham-khach, rồi bh-cham-khach lần nữa |

Lúc chạy, bạn gõ những gì mình đang có, hoặc tả sản phẩm. Thứ bạn gõ vào chỗ `{{input}}` của bước đầu. Bước sau nhận kết quả bước trước qua `{{prev}}`. Bước cuối có `bh-kiem-chung` soát lại. Chưa đạt thì bước đó làm lại, tối đa số lần ghi ở `max_retries`.

## Bốn trợ lý

- `bh-chien-luoc-offer` (Chiến lược sản phẩm và offer): tìm sản phẩm bán được, gói thành lời chào sáu phần (điểm A, điểm B, con đường, vì sao tin, rào cản, giá).
- `bh-viet-ban-hang` (Người viết bài bán hàng): viết trang bán theo tám chặng. Không tự viết lời khách.
- `bh-cham-khach` (Chăm khách sau mua): đưa khách tới kết quả đầu tiên, rồi mới xin lời nhận xét.
- `bh-kiem-chung` (Kiểm chứng độc lập, bán hàng): soát bài cuối, chặn lời khách bịa, lời hứa quá tay và cảnh khan hiếm giả.

Bốn trợ lý này cũng gọi riêng được từ chat hay trang Trợ lý.

## Skill đi kèm

| Trợ lý | Skill | Lấy ở đâu |
|---|---|---|
| `bh-chien-luoc-offer` | `brainstorming` | gói `naota.superpowers` |
| | `query-wiki`, `notes` | có sẵn |
| `bh-viet-ban-hang` | `humanizer` | gói `naota.hermes-creative` |
| | `html-to-webcake` | có sẵn |
| `bh-cham-khach` | `humanizer` | gói `naota.hermes-creative` |
| | `notes` | có sẵn |
| `bh-kiem-chung` | `grounded-citations` | gói `naota.hermes-research` |
| | `verification-before-completion` | gói `naota.superpowers` |

"Có sẵn" là skill hệ thống, brain nào cũng có. Các skill còn lại nằm ở gói khác trong kho. Naota không tự cài gói kèm theo, nên chưa cài cũng không sao: trợ lý vẫn làm việc, và ghi một dòng cuối bài cho bạn biết thiếu skill nào.

## Vài điều nên biết

- Trợ lý và quy trình nằm chung một gói vì quy trình gọi trợ lý theo tên (slug). Thiếu trợ lý thì quy trình vẫn chạy nhưng bước đó không có lời dặn nào, và không ai báo. Gói mang đủ trợ lý để chuyện đó không xảy ra.
- Tên trợ lý có tiền tố `bh-` để không đụng trợ lý soát lỗi của các gói khác. Cài hay gỡ gói này không làm hỏng gói nào khác.
- Mọi trợ lý để `model: ""`, nghĩa là dùng model mặc định của bạn. Chỉ chọn model riêng khi chắc máy bạn chạy được model đó.
- Gói được cài vào brain đang mở lúc bạn bấm Cài. Mục nào bạn đã tự tạo trùng tên thì Naota giữ nguyên. Gỡ gói chỉ xoá những file bạn chưa sửa.

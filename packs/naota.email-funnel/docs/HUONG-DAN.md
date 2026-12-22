# Email & phễu (`naota.email-funnel`)

Gói này giúp bạn viết email bán hàng và xem phễu đang lọt khách ở đâu. Có 3 trợ lý và 3 quy trình. Thư nào cũng tặng được kiến thức, nhưng không tặng mất phần lõi của sản phẩm trả phí.

## Ba quy trình dùng khi nào

| Quy trình | Dùng khi | Các bước |
|---|---|---|
| `chuoi-email-sau-lead-magnet` (Chuỗi email sau tài liệu miễn phí) | Có quà miễn phí để thu email, cần chuỗi thư dẫn tới sản phẩm trả phí | em-chien-luoc-pheu, rồi em-viet-email |
| `kich-hoat-lai-danh-sach` (Kích hoạt lại danh sách nguội) | Nhiều người lâu rồi không mở thư | em-chien-luoc-pheu, rồi em-viet-email |
| `chan-doan-pheu` (Chẩn đoán phễu đang rò) | Có số liệu từng khâu, muốn biết khâu nào yếu nhất | em-chien-luoc-pheu |

Lúc chạy, bạn tả món quà và sản phẩm, tả danh sách, hoặc dán số liệu phễu. Thứ bạn gõ vào chỗ `{{input}}` của bước đầu. Bước sau nhận kết quả bước trước qua `{{prev}}`. Bước cuối có `em-kiem-chung` soát lại. Chưa đạt thì bước đó làm lại, tối đa số lần ghi ở `max_retries`.

## Ba trợ lý

- `em-chien-luoc-pheu` (Chiến lược phễu): vẽ đường đi từ quà miễn phí tới sản phẩm trả phí, kê lý do khách chưa mua, đọc số của phễu đang chạy.
- `em-viet-email` (Người viết email): viết từng thư như thư tay, mỗi thư một ý, ghi đủ ngày gửi, tiêu đề, dòng xem trước.
- `em-kiem-chung` (Kiểm chứng độc lập, email): soát chuỗi thư, chặn thư tặng quá tay hoặc hứa quá tay.

Ba trợ lý này cũng gọi riêng được từ chat hay trang Trợ lý.

## Skill đi kèm

| Trợ lý | Skill | Lấy ở đâu |
|---|---|---|
| `em-chien-luoc-pheu` | `brainstorming` | gói `naota.superpowers` |
| | `query-wiki`, `notes` | có sẵn |
| `em-viet-email` | `humanizer` | gói `naota.hermes-creative` |
| | `query-wiki` | có sẵn |
| `em-kiem-chung` | `grounded-citations` | gói `naota.hermes-research` |
| | `verification-before-completion` | gói `naota.superpowers` |

"Có sẵn" là skill hệ thống, brain nào cũng có. Các skill còn lại nằm ở gói khác trong kho. Naota không tự cài gói kèm theo, nên chưa cài cũng không sao: trợ lý vẫn làm việc, và ghi một dòng cuối bài cho bạn biết thiếu skill nào.

## Vài điều nên biết

- Trợ lý và quy trình nằm chung một gói vì quy trình gọi trợ lý theo tên (slug). Thiếu trợ lý thì quy trình vẫn chạy nhưng bước đó không có lời dặn nào, và không ai báo. Gói mang đủ trợ lý để chuyện đó không xảy ra.
- Tên trợ lý có tiền tố `em-` để không đụng trợ lý soát lỗi của các gói khác. Cài hay gỡ gói này không làm hỏng gói nào khác.
- Mọi trợ lý để `model: ""`, nghĩa là dùng model mặc định của bạn. Chỉ chọn model riêng khi chắc máy bạn chạy được model đó.
- Gói được cài vào brain đang mở lúc bạn bấm Cài. Mục nào bạn đã tự tạo trùng tên thì Naota giữ nguyên. Gỡ gói chỉ xoá những file bạn chưa sửa.

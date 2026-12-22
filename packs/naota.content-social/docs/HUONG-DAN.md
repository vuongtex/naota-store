# Nội dung & mạng xã hội (`naota.content-social`)

Gói này giúp bạn làm bài đăng mạng xã hội từ đầu tới cuối. Có 4 trợ lý và 3 quy trình. Trước khi viết luôn có bước chọn góc tiếp cận. Sau khi viết luôn có bước cắt chữ thừa.

## Ba quy trình dùng khi nào

| Quy trình | Dùng khi | Các bước |
|---|---|---|
| `y-tuong-thanh-bai-dang` (Từ ý tưởng ra bài đăng) | Có một ý tưởng, cần một bài đăng xong xuôi | nd-goc-nhin, nd-viet-bai, nd-bien-tap |
| `bai-dai-thanh-chuoi-post` (Bẻ bài dài thành chuỗi post) | Có một bài dài hay một tài liệu, muốn đăng dần thành nhiều bài | nd-goc-nhin, nd-viet-bai |
| `lich-noi-dung-thang` (Lịch nội dung một tháng) | Đầu tháng, cần biết mỗi tuần đăng gì | nd-goc-nhin, nd-bien-tap |

Lúc chạy, bạn gõ ý tưởng, dán bài dài, hoặc ghi chủ đề và sản phẩm. Thứ bạn gõ vào chỗ `{{input}}` của bước đầu. Bước sau nhận kết quả bước trước qua `{{prev}}`. Bước cuối có `nd-kiem-chung` soát lại. Chưa đạt thì bước đó làm lại, tối đa số lần ghi ở `max_retries`.

## Bốn trợ lý

- `nd-goc-nhin` (Người tìm góc tiếp cận): chốt bài nói với ai, hứa gì, vào bài bằng cách nào. Chưa viết bài.
- `nd-viet-bai` (Người viết nội dung): viết bài cho người đọc trên điện thoại, câu ngắn, chuyện cụ thể.
- `nd-bien-tap` (Biên tập viên): cắt chữ thừa, thay câu sáo, giữ giọng người viết, kèm danh sách chỗ đã sửa.
- `nd-kiem-chung` (Kiểm chứng độc lập, nội dung): soát bài cuối. Không viết thêm gì.

Bốn trợ lý này cũng gọi riêng được từ chat hay trang Trợ lý.

## Skill đi kèm

| Trợ lý | Skill | Lấy ở đâu |
|---|---|---|
| `nd-goc-nhin` | `brainstorming` | gói `naota.superpowers` |
| | `query-wiki`, `notes` | có sẵn |
| `nd-viet-bai` | `humanizer` | gói `naota.hermes-creative` |
| | `query-wiki` | có sẵn |
| `nd-bien-tap` | `humanizer` | gói `naota.hermes-creative` |
| | `dsh-prose-standard` | gói `naota.deepseek-review` |
| `nd-kiem-chung` | `grounded-citations` | gói `naota.hermes-research` |
| | `verification-before-completion` | gói `naota.superpowers` |

"Có sẵn" là skill hệ thống, brain nào cũng có. Các skill còn lại nằm ở gói khác trong kho. Naota không tự cài gói kèm theo, nên chưa cài cũng không sao: trợ lý vẫn làm việc, và ghi một dòng cuối bài cho bạn biết thiếu skill nào.

## Vài điều nên biết

- Trợ lý và quy trình nằm chung một gói vì quy trình gọi trợ lý theo tên (slug). Thiếu trợ lý thì quy trình vẫn chạy nhưng bước đó không có lời dặn nào, và không ai báo. Gói mang đủ trợ lý để chuyện đó không xảy ra.
- Tên trợ lý có tiền tố `nd-` để không đụng trợ lý soát lỗi của các gói khác. Cài hay gỡ gói này không làm hỏng gói nào khác.
- Mọi trợ lý để `model: ""`, nghĩa là dùng model mặc định của bạn. Chỉ chọn model riêng khi chắc máy bạn chạy được model đó.
- Gói được cài vào brain đang mở lúc bạn bấm Cài. Mục nào bạn đã tự tạo trùng tên thì Naota giữ nguyên. Gỡ gói chỉ xoá những file bạn chưa sửa.

# Trợ lý nghiên cứu & ngôn ngữ (`naota.research-assistants`)

Ba trợ lý cho việc tìm hiểu và viết hai thứ tiếng. Gói không có quy trình. Bạn gọi trợ lý ngay trong chat, hoặc mở trang Trợ lý.

## Ba trợ lý

| Trợ lý | Nhờ khi | Skill đi kèm |
|---|---|---|
| `tl-nghien-cuu` (Trợ lý nghiên cứu) | Cần hiểu kỹ một chủ đề để ra quyết định | `grounded-citations` (gói `naota.hermes-research`), `ingest-source`, `query-wiki` và `notes` (có sẵn) |
| `tl-dich-ban-dia` (Dịch và bản địa hoá) | Cần đưa bài bán hàng từ tiếng Anh sang tiếng Việt hoặc ngược lại | `humanizer` (gói `naota.hermes-creative`), `notes` (có sẵn) |
| `tl-giai-thich` (Người giải thích) | Gặp một khái niệm khó mà sắp phải dùng | `grounded-citations` (gói `naota.hermes-research`), `query-wiki` (có sẵn) |

Người nghiên cứu tra trong brain trước, câu nào cũng ghi nguồn, và luôn có mục "Điều còn chưa biết". Người dịch kèm danh sách chỗ đã cố ý viết khác bản gốc. Người giải thích kết bằng vài câu hỏi để bạn tự kiểm xem mình hiểu chưa.

## Skill đi kèm

"Có sẵn" là skill hệ thống, brain nào cũng có. Các skill còn lại nằm ở gói khác trong kho. Naota không tự cài gói kèm theo, nên chưa cài cũng không sao: trợ lý vẫn làm việc, và ghi một dòng cuối bài cho bạn biết thiếu skill nào.

## Vài điều nên biết

- Mọi trợ lý để `model: ""`, nghĩa là dùng model mặc định của bạn. Chỉ chọn model riêng khi chắc máy bạn chạy được model đó.
- Gói được cài vào brain đang mở lúc bạn bấm Cài. Trợ lý nào bạn đã tự tạo trùng tên thì Naota giữ nguyên. Gỡ gói chỉ xoá những file bạn chưa sửa.

# Trợ lý hàng ngày (`naota.everyday-assistants`)

Ba trợ lý cho việc vặt mỗi ngày. Gói không có quy trình. Bạn gọi trợ lý ngay trong chat, hoặc mở trang Trợ lý.

## Ba trợ lý

| Trợ lý | Nhờ khi | Skill đi kèm |
|---|---|---|
| `tl-thu-ky` (Thư ký) | Hộp thư đầy, cần biết hôm nay làm gì trước | `email-inbox-triage` (gói `naota.hermes-inbox-web`), `weekly-review-planning` (gói `naota.hermes-productivity`), `query-wiki` và `notes` (có sẵn) |
| `tl-tom-tat` (Người tóm tắt) | Có tài liệu dài, biên bản họp hay chuỗi tin nhắn | `document-to-action-items` và `meeting-action-items` (gói `naota.hermes-office`), `notes` (có sẵn) |
| `tl-phan-bien` (Người phản biện) | Sắp bỏ tiền hay thời gian vào một kế hoạch | `grounded-citations` (gói `naota.hermes-research`), `verification-before-completion` (gói `naota.superpowers`), `query-wiki` (có sẵn) |

Thư ký chỉ chuẩn bị. Nó không tự gửi thư, không tự nhận lời hẹn. Người tóm tắt trả về bốn phần cố định: một câu, điều đã quyết, việc cần làm, câu hỏi còn bỏ ngỏ. Người phản biện kết bằng một trong ba lời: làm, sửa rồi làm, hoặc bỏ.

## Skill đi kèm

"Có sẵn" là skill hệ thống, brain nào cũng có. Các skill còn lại nằm ở gói khác trong kho. Naota không tự cài gói kèm theo, nên chưa cài cũng không sao: trợ lý vẫn làm việc, và ghi một dòng cuối bài cho bạn biết thiếu skill nào.

## Vài điều nên biết

- Mọi trợ lý để `model: ""`, nghĩa là dùng model mặc định của bạn. Chỉ chọn model riêng khi chắc máy bạn chạy được model đó.
- Gói được cài vào brain đang mở lúc bạn bấm Cài. Trợ lý nào bạn đã tự tạo trùng tên thì Naota giữ nguyên. Gỡ gói chỉ xoá những file bạn chưa sửa.

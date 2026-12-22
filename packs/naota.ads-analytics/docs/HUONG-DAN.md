# Quảng cáo & số liệu (`naota.ads-analytics`)

Gói này giúp chủ shop đọc số quảng cáo mà không phải ngồi soi từng bảng. Có 3 trợ lý và 3 quy trình. Con số nào cũng phải nói được lấy từ đâu, và bước cuối luôn có người soát lại.

## Ba quy trình dùng khi nào

| Quy trình | Dùng khi | Các bước |
|---|---|---|
| `bao-cao-quang-cao-tuan` (Báo cáo quảng cáo tuần) | Cuối tuần, muốn biết tiền quảng cáo đi đâu và tuần sau làm gì | qc-phan-tich-so-lieu, rồi qc-phan-tich-quang-cao |
| `san-ngan-sach-lang-phi` (Săn ngân sách lãng phí) | Thấy tiền tiêu nhiều mà đơn ít, muốn biết nhóm nào nên tắt | qc-phan-tich-so-lieu, rồi qc-phan-tich-quang-cao |
| `doc-search-console-thang` (Đọc Search Console hàng tháng) | Đầu tháng, muốn biết trang nào, từ khoá nào nên làm tiếp | qc-phan-tich-so-lieu, rồi qc-phan-tich-quang-cao |

Lúc chạy, bạn gõ kỳ cần xem, ví dụ "tuần 14-20/12". Câu đó vào chỗ `{{input}}` của bước đầu. Mỗi bước sau nhận kết quả của bước trước qua `{{prev}}`. Bước cuối có `qc-kiem-chung` soát lại. Chưa đạt thì bước đó làm lại, tối đa số lần ghi ở `max_retries`.

## Ba trợ lý

- `qc-phan-tich-so-lieu` (Chuyên viên số liệu): gom số vào một bảng, ghi rõ chỗ thiếu, thêm ba dòng nhận xét. Không bàn chiến lược.
- `qc-phan-tich-quang-cao` (Chuyên viên quảng cáo): đọc bảng số, nói chỗ mất tiền trước, rồi đưa việc làm được ngay.
- `qc-kiem-chung` (Kiểm chứng độc lập, quảng cáo): soát bài của hai trợ lý kia. Không viết thêm gì.

Ba trợ lý này cũng gọi riêng được từ chat hay trang Trợ lý.

## Skill đi kèm

| Trợ lý | Skill | Lấy ở đâu |
|---|---|---|
| `qc-phan-tich-so-lieu` | `xlsx` | gói `naota.hermes-office` |
| | `notes` | có sẵn |
| `qc-phan-tich-quang-cao` | `grounded-citations` | gói `naota.hermes-research` |
| | `query-wiki`, `notes` | có sẵn |
| `qc-kiem-chung` | `grounded-citations` | gói `naota.hermes-research` |
| | `verification-before-completion` | gói `naota.superpowers` |

"Có sẵn" là skill hệ thống, brain nào cũng có. Các skill còn lại nằm ở gói khác trong kho. Naota không tự cài gói kèm theo, nên chưa cài cũng không sao: trợ lý vẫn làm việc, và ghi một dòng cuối bài cho bạn biết thiếu skill nào.

## Vài điều nên biết

- Trợ lý và quy trình nằm chung một gói vì quy trình gọi trợ lý theo tên (slug). Thiếu trợ lý thì quy trình vẫn chạy nhưng bước đó không có lời dặn nào, và không ai báo. Gói mang đủ trợ lý để chuyện đó không xảy ra.
- Tên trợ lý có tiền tố `qc-` để không đụng trợ lý soát lỗi của các gói khác. Cài hay gỡ gói này không làm hỏng gói nào khác.
- Mọi trợ lý để `model: ""`, nghĩa là dùng model mặc định của bạn. Chỉ chọn model riêng khi chắc máy bạn chạy được model đó.
- Gói được cài vào brain đang mở lúc bạn bấm Cài. Mục nào bạn đã tự tạo trùng tên thì Naota giữ nguyên. Gỡ gói chỉ xoá những file bạn chưa sửa.

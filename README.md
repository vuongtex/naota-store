# Kho cài đặt Naota

Đây là nơi chứa đồ cài thêm cho [NAOTA](https://github.com/vuongtex/naota): trợ lý, kỹ năng, quy trình,
công cụ và kết nối đã làm sẵn.

Naota đọc thẳng tệp `index.json` ở đây. Thêm một gói vào tệp này là **mọi máy Naota thấy gói đó ở lần
làm mới kế tiếp**, không phải chờ Naota ra bản mới. Kho tách thành một repo riêng chính là vì điều này.

## Bạn dùng Naota

Bạn không cần đụng tới repo này. Trong Naota, mở một trang năng lực bất kỳ (Trợ lý, Kỹ năng, Quy trình,
Plugin hay Kết nối), chọn tab **Kho cài đặt**, rồi bấm **Cài đặt** ở gói bạn muốn.

Trước khi cài, Naota tải gói về và **cho bạn xem trong gói có những gì**. Nếu gói có mã Python, màn
hình hỏi sẽ có một khung đỏ báo rõ điều đó và kể tên từng tệp mã. Gói như vậy cài xong vẫn tắt, bạn
tự bật khi đã yên tâm.

Mất kết nối tới kho cũng không sao. Gói đã cài vẫn chạy, và bạn vẫn cài được từ một tệp `.zip`.

## Trong repo có gì

| Chỗ | Dùng để làm gì |
|---|---|
| `index.json` | Danh mục gói. Naota đọc tệp này. |
| `packs/<id>/` | Mã nguồn của từng gói, ai cũng đọc được trước khi cài. |
| `packs/<id>/assets/` | Logo của gói. Thẻ trong Kho và trang Kết nối dùng chung tệp này. |
| `dist/<id>-<bản>.zip` | Tệp Naota tải về khi cài. |
| `huong-dan/<tên>.md` | Hướng dẫn cho người dùng, trang Kết nối có link tới đây. |
| `mcp/` | MCP của bên thứ 3 chưa có trên npm, kho tự đóng từ một commit đã ghim (xem `mcp/nguon.json`). |
| `mcp-nguon/<tên>/` | MCP do kho tự viết khi không có MCP nào dùng được. |
| `chinh-chu/<id>.json` | Nối khuôn kết nối với danh sách tool mà bên làm MCP công bố. |
| `theo-goc/<id>.json` | Gói đi theo repo gốc: repo GitHub của tác giả và thư mục kỹ năng chép về. |
| `plan-names.json` | Bảng tên gói thuê bao (Claude, ChatGPT, Grok, Antigravity). Naota đọc như `index.json`. |
| `tools/kiem-tra.py` | Trình kiểm cả kho. CI chạy nó ở mọi Pull Request. |
| `tools/dong-goi.py` | Đóng một gói thành `.zip` và in dấu vân tay. |
| `tools/ra-ban.py` | Ra bản mới cho một hay nhiều gói: tăng số bản, đóng zip, sửa `index.json`. |
| `tools/theo-goc.py` | Chép kỹ năng từ repo gốc. CI chạy lại mỗi ngày để lấy bản mới. |

Mã nguồn để ngay cạnh tệp phát hành là cố ý. Gói **chạy được mã Python trong máy chủ Naota của bạn**,
nên bạn phải đọc được mã đó mà không cần tải gì về.

## Gói đi theo repo gốc

Có những gói không phải bản chụp một lần, mà **đi theo repo gốc**: kỹ năng được chép đúng từng chữ từ
repo GitHub của tác giả, không dịch, không sửa. Mỗi ngày job `Theo repo gốc` so lại với repo đó. Thấy
repo gốc đổi thì gói lên một bản vá, và Naota báo trong chuông. Thay đổi chỉ là chữ thì vào kho luôn.
Thay đổi có tệp mã (script) thì thành một Pull Request chờ chủ kho đọc. Trong Naota, các gói này nằm ở
mục **Repo khuyên dùng** của Kho.

Muốn thêm một repo:

1. Viết `theo-goc/<id>.json`, nhìn các tệp có sẵn để làm theo.
2. Chạy `python tools/theo-goc.py <id>`.
3. Chạy `python tools/kiem-tra.py`.

Chỉ sửa tệp `theo-goc/<id>.json` hay tệp dịch mà không cần tải lại repo gốc thì chạy
`python tools/theo-goc.py --offline <id>`: lệnh này không dùng mạng, chỉ áp lại cấu hình vào gói có sẵn
trong `packs/` và giữ nguyên số phiên bản.

Hai trường hợp đặc biệt:

- Repo để mỗi kỹ năng là một tệp `.md` nằm phẳng (không có thư mục chứa `SKILL.md`), như FlowKit: khai
  `"tep_phang": true` trong mục `lay`. Mẫu: `theo-goc/naota.flowkit.json`.
- Repo chứa **agent** chứ không phải kỹ năng, như agency-agents: khai `"kieu": "agents"`. Mẫu:
  `theo-goc/naota.agency-agents.json`. Nội dung prompt giữ nguyên, chỉ thêm vài khoá ở đầu tệp để Naota
  đọc được. Tên và mô tả tiếng Việt lấy từ `theo-goc/dich/<id>.json`. Khai thêm `"tach"` thì mỗi agent
  còn thành một gói lẻ trong tab Agent của Kho, cài riêng từng cái, và cập nhật cùng lúc với gói gộp.

## Gửi gói của bạn

Đọc [CONTRIBUTING.md](CONTRIBUTING.md). Nói ngắn: mở một Pull Request có mã nguồn, tệp `.zip` và một
mục trong `index.json`. **Người phát hành kho đọc mã của mọi gói trước khi trộn vào.**

## Định dạng

Cách viết `index.json` và cách làm một gói nằm ở
[docs/dev/pack-store-index.md](https://github.com/vuongtex/naota/blob/main/docs/dev/pack-store-index.md)
trong repo NAOTA.

## Bảng tên gói thuê bao

CLI của mỗi nhà cung cấp chỉ gửi cho Naota một mã gói, ví dụ Codex gửi `prolite`. `plan-names.json`
đổi mã đó ra tên mà nhà cung cấp đang bán. Naota dùng tên theo thứ tự này: tên do chính nhà cung cấp
gửi (Claude Code có gửi), rồi tới bảng này, cuối cùng mới tự viết lại mã cho dễ đọc. Nhà cung cấp đổi
tên gói thì chỉ cần sửa một dòng ở đây, mọi máy thấy ở lần làm mới sau, không cần Naota ra bản mới.

Mỗi tuần, một lịch chạy trên cloud tìm tin đổi tên gói của bốn nhà và mở Pull Request nếu thấy khác.
Mã nào chưa chắc tên thì để ở `pending` kèm lý do, không đoán vào `providers`. Luật đầy đủ nằm ở
`tools/ten_goi.py`, và `tools/kiem-tra.py` kiểm theo luật đó.

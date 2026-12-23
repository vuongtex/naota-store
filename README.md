# Kho gói của NAOTA

**Chỉ muốn cài gói?** Bạn không cần trang này. Mở [NAOTA](https://github.com/vuongtex/naota), vào **Chợ ứng dụng**, bấm **Cài vào máy** ở gói mình thích. Chợ chưa mở được thì đặt mật khẩu ở trang **Tài khoản của bạn** trước đã.

**Đang phân vân có nên tin một gói không?** Đọc phần ngay dưới.

**Muốn góp hoặc sửa gói?** Sang [CONTRIBUTING.md](CONTRIBUTING.md).

## Tin một gói tới đâu

Hãy bấm **Cài vào máy** rồi dừng ở màn hình xem trước. Chưa có gì được cài cả. Nhìn vào đó và trả lời ba câu:

**1. Gói có mã chạy không?** Màn hình sẽ nói gói này chạy Python thật và kể tên từng file. Nếu có, coi như bạn đưa chìa khoá nhà: mã đó đọc được cả key và tệp mà NAOTA đọc được. Không cần tới nó thì bỏ qua. Vẫn cần thì cài mà chưa bật, nhờ người biết code xem hộ các file vừa kể.

**2. Gói nối ra ngoài tới đâu?** Kết nối mới luôn ở mức **Chỉ xem**, nên cứ dùng thử ở mức đó. Bạn chỉ nên nâng khi biết rõ mình cần việc gì.

**3. Thứ sắp cài có đúng là thứ đang công bố ở đây không?** Tự đối chiếu được:

1. Mở [index.json](index.json), tìm id của gói. Xem 20 ký tự đầu của `sha256` có giống dòng **Mã kiểm tra của file** trên màn hình không.
2. Mở thư mục cùng tên trong [packs](packs) để đọc bên trong gói có gì.

Không giống nhau thì đừng cài, và [báo cho chúng tôi](https://github.com/vuongtex/naota-store/issues). Mã giống nhau chỉ cho biết file không bị tráo, chứ không cho biết gói tốt hay xấu.

Những lần có bản mới, chuông trong NAOTA sẽ báo, và bạn lại qua đúng màn hình này. Gói không tự đổi sau lưng bạn.

Có ba gói phải chuẩn bị thêm bên ngoài, nên đọc bài trước khi cài: [Zernio](huong-dan/zernio.md) để đăng bài nhiều trang, [TTS Dropship](huong-dan/tts-dropship.md) để nhập đơn, [FlowKit](huong-dan/flowkit.md) để làm video AI.

Khi báo lỗi, ghi tên gói và số bản. Đừng dán key, token hay tin nhắn của khách.

## Ai làm, ai đọc

Trong kho có gói do chúng tôi viết, và có gói theo kho của người khác. Loại thứ hai có luật riêng.

**Gói theo kho của tác giả khác.** Công làm ra thuộc về tác giả đó. Trong app chúng nằm ở mục **Nên dùng**, có đường dẫn về kho gốc. Chúng tôi có thể dịch, thêm file hoặc thay một số chỗ. Chỗ nào bị thay được liệt kê trong `docs/NGUON.md` của gói.

Mỗi ngày, máy so các gói này với kho của tác giả. Máy tìm ra thay đổi, còn người quyết định:

| Tác giả đổi gì | Đường đi tới chợ |
|---|---|
| Chữ, giấy phép, dữ liệu hoặc mã | Thành một Pull Request. Có người đọc rồi mới nhập |
| Chỉ hình ảnh thật (loại lưu bằng điểm ảnh) trong một kỹ năng đã có sẵn | Tự ra |
| Không đổi gì, kho chỉ đóng lại gói | Tự ra |

Được người đọc không có nghĩa là chắc chắn hết lỗi. Bước xem gói trước khi cài vẫn là của bạn.

**Giấy phép đi theo từng gói.** Kho này không có một giấy phép chung. Có gói MIT hay Apache-2.0, có gói cấm dùng để kinh doanh, có gói theo điều khoản riêng của hãng, có gói chưa ghi. Muốn chép, sửa hoặc bán lại thứ gì thì xem file giấy phép và mục `license` của đúng gói đó. Chưa ghi giấy phép thì hãy hỏi tác giả trước.

## Làm việc trong kho

Muốn góp gói hoặc sửa gói, đọc [CONTRIBUTING.md](CONTRIBUTING.md). Trang đó có một gói mẫu làm được ngay.

NAOTA đọc [index.json](index.json) trên nhánh `main` và nhớ kết quả trong 6 giờ. Vì thế gói mới lên chợ mà không cần ra bản NAOTA mới, và máy khách có thể thấy chậm vài giờ.

| Bạn muốn | Mở chỗ này |
|---|---|
| Sửa một gói | `packs/<id>/`, logo ở `assets/` bên trong |
| Sửa chữ trên thẻ ngoài chợ | `packs/<id>/naota-pack.yaml`, rồi chạy `python tools/ra-ban.py --danh-muc` để chép sang `index.json` |
| Lấy file .zip của một bản | `dist/`, tên file là id (dấu chấm đổi thành gạch ngang) cộng số bản |
| Sửa bài hướng dẫn | `huong-dan/` |
| Đổi cách theo kho của một tác giả | `theo-goc/<id>.json`; bản dịch ở `theo-goc/dich/`, file thêm vào ở `theo-goc/kem/` |
| Sửa máy chủ MCP do kho tự viết | `mcp-nguon/<tên>/` |
| Xem file MCP đã dựng sẵn từ đâu ra | `mcp/nguon.json` |
| Duyệt lại công cụ của MCP chính hãng | `chinh-chu/<id>.json` |
| Sửa tên gói thuê bao Claude, ChatGPT, Grok, Antigravity | `plan-names.json`; mã chưa chắc để ở `pending` kèm lý do |
| Viết bài kiểm | `tests/` |

Các lệnh chạy ở thư mục gốc của kho. Máy mới thì cài thư viện đọc YAML trước:

```bash
pip install pyyaml

# Kho có đúng luật không. Không cần mạng, nên chạy trước mỗi lần gửi
python tools/kiem-tra.py

# Xem thử việc ra bản cho gói đã sửa, chưa ghi gì
python tools/ra-ban.py --lech --thu

# Các gói theo tác giả có gì mới không, chỉ báo
python tools/theo-goc.py --check

# Đóng lại MCP tự viết
python tools/mcp_dong_goi.py <tên>
```

`tools/soi-ban-moi.py` thử bản mới nhất của các MCP bên ngoài và cần thêm mã nguồn NAOTA. Cách dùng nằm trong CONTRIBUTING.

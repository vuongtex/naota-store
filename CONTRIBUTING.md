# Cách gửi một gói vào kho

Gói trong kho **sẽ chạy trên máy của người khác**. Gói bậc `code` còn chạy Python thật bên trong máy chủ
Naota của họ, nên nó đọc được mọi khoá API và mọi tệp mà Naota đọc được. Vì thế mã của mọi Pull Request
đều được đọc trước khi trộn. Phần lớn trang này là để việc đọc đó nhanh và chắc.

## Sáu bước

1. Fork repo này.
2. Tạo thư mục `packs/<id>/` và đặt `naota-pack.yaml` ở gốc thư mục đó. Luật cho `id`:
   - **giống hệt tên thư mục**;
   - chỉ dùng chữ thường, số và các dấu `.`, `-`, `_`;
   - **viết bằng tiếng Anh**, ví dụ `naota.crm` chứ không phải `naota.khach-hang-crm`. Tên thương hiệu
     như `naota.kiotviet` thì giữ nguyên. Tên hiện cho người dùng vẫn có cả tiếng Việt và tiếng Anh.
3. Đóng gói:

       python tools/dong-goi.py <id>

   Lệnh tạo tệp `.zip` trong `dist/` và in ra `sha256` cùng kích thước.
4. Thêm một mục vào `packs[]` của `index.json`. `download.url` là đường dẫn **tương đối**
   (`dist/<tên tệp>.zip`), `sha256` là đúng chuỗi lệnh trên vừa in. Gói kết nối còn cần `icon` trỏ vào
   logo **nằm trong gói** (`packs/<id>/assets/<tên>.png`). Khuôn kết nối cũng trỏ vào chính tệp đó qua
   `assets/<tên>.png`, nên logo trên thẻ Kho và logo trên trang Kết nối luôn là một.
5. Chạy trình kiểm trên máy mình:

       python tools/kiem-tra.py

   Nó kiểm cấu trúc gói, cách xếp quyền của tool, và so tệp `.zip` với thư mục nguồn. CI chạy đúng lệnh
   này ở mọi Pull Request, chạy trước thì biết lỗi sớm.
6. Mở Pull Request. Phần mô tả nói rõ **gói làm gì** và **vì sao gói cần những quyền nó xin**.

Pull Request phải có cả mã nguồn lẫn tệp `.zip`: mã để đọc, `.zip` để cài thử.

## Người review sẽ xem kỹ những gì

- **Mọi tệp `.py`.** Không có tệp `.py` chưa chắc là không chạy mã: `transport: stdio` làm Naota chạy
  `npx` với toàn bộ biến môi trường của máy chủ. Gói khai `command`, `args` hay `env` là gói bậc `code`.
- **Những địa chỉ gói gọi tới.** Kết nối nào ghép URL từ dữ liệu người dùng thì phải giải thích.
- **`id` trùng với kết nối có sẵn.** Luôn bị từ chối: một gói trùng `id` mà khác `url_template` sẽ lặng lẽ
  đổi hướng một kết nối **đang đăng nhập thật** sang chỗ khác.
- **Icon.** Phải nằm trong gói. Icon tải từ máy khác giống một cái đèn báo: mỗi lần trang vẽ ra, máy đó
  biết IP và giờ dùng của người cài. Dùng `.png`, `.webp` hoặc `.jpg` (256x256 là vừa). Không dùng `.svg`,
  đường phục vụ ảnh của gói cố ý không trả SVG.
- **Mô tả của tool.** Chữ này đi thẳng vào danh sách công cụ của mô hình đang có quyền chạy lệnh. Mô tả
  nào cài lời dặn cho mô hình là bị từ chối.

## Xếp quyền cho tool: chỗ dễ sai nhất

Trong `tool_meta` của khuôn kết nối, mỗi tool thuộc một trong ba nhóm: `read` (đọc), `write` (ghi),
`danger` (nguy hiểm). Ở mức **Ghi nháp**, Naota tự chạy mọi tool nhóm `write` mà không hỏi.

Cần nhớ: **Naota không bao giờ tự đoán ra `danger`.** Tool bạn không khai thì cùng lắm bị xếp vào `write`
theo tên. Một tool xoá dữ liệu hay tiêu tiền mà bạn quên khai sẽ tự chạy ở mức Ghi nháp, không ai hay,
cho tới lúc nó xoá thật.

Trình kiểm chặn hai loại tên (luật nằm ở `tools/luat_ten_tool.py`):

- **Dính tới tiền** (mua, trả tiền, hoàn tiền, gia hạn, chuyển khoản...): luôn phải là `danger`.
- **Xoá hoặc làm việc ra bên ngoài** (xoá, huỷ, gửi, đăng, chạy, khởi động lại...): mặc định cũng phải là
  `danger`. Nếu bạn đã xem kỹ và thấy trong dịch vụ này nó nhẹ, ví dụ xoá một dòng trong ghi chú riêng hay
  huỷ một việc chạy lại được, thì ghi tên tool vào `ghi_da_can_nhac` ở gốc khuôn:

      "ghi_da_can_nhac": ["delete_note_line", "restore_draft"]

  Naota không đọc trường này. Nó chỉ để lại dấu vết rằng đây là quyết định có cân nhắc, cho người review
  sau thấy. Đừng dùng nó chỉ để qua được trình kiểm; nếu vậy thì khai `danger` còn hơn.

Các từ ngắn (`run`, `post`, `order`, `drop`, `pay`, `buy`) chỉ bị bắt khi đứng riêng thành một chữ trong
tên: `run_report` bị bắt, `runtime_info` thì không.

Khuôn có tool `danger` thì phải có câu `risk`, viết bằng lời thường, nói rõ có thể mất gì.

## MCP của bên thứ 3 phải đi theo bản chính thức

Luật của kho: **bên thứ 3 đã có bản phát hành chính thức thì gói phải dùng bản đó.** Với kết nối chạy MCP
bằng `npx` hoặc `uvx`, luật này có nghĩa là:

- Lấy MCP từ nơi phát hành chính thức (npm, PyPI). Không chạy mã thẳng từ GitHub (`git+https://...`), vì
  mã trên nhánh `main` là mã chưa ai phát hành.
- Ghi tên gói kèm `@latest`, ví dụ `npx -y hostinger-api-mcp@latest` hay `uvx google-ads-mcp@latest`. Bỏ
  trống phiên bản là chưa đủ: `npx` và `uvx` dùng lại bản đã tải, nên máy nào tải lần đầu ở bản nào thì
  mắc ở bản đó.

Nhờ vậy, bên thứ 3 ra bản mới là mọi máy dùng bản đó ở lần khởi động sau, không cần ra bản gói. Có hai
ngoại lệ. Khai ngoại lệ bằng `ngoai_le_ban_chinh_thuc` ở gốc khuôn, một câu nói rõ vì sao:

- Bên thứ 3 chưa phát hành bản nào, chỉ có mã trên GitHub.
- Naota không đi theo bản gốc nữa mà giữ một bản riêng. Ví dụ duy nhất hiện nay là Zalo trong app: từ
  Naota 1.0.0, app chạy [`naota-zalo`](https://github.com/vuongtex/naota-zalo), một CLI riêng ghim theo tag
  phát hành; chỉ thư viện `zca-js` bên dưới là còn theo bản chính thức.

`tools/kiem-tra.py` chặn mọi kết nối `npx`/`uvx` sai luật này (luật nằm ở `tools/ban_chinh_thuc.py`).

### Khi bên thứ 3 chưa lên npm

Có MCP chưa lên npm, mà `npx -y github:...` cũng không chạy được vì phải build lúc cài (KiotViet, Haravan).
Khi đó kho build **một lần** từ một commit đã ghim và giữ tệp `.tgz` trong `mcp/`. Kết nối chạy
`npx -y --package=<URL tệp trong mcp/> <lệnh>` và có `ngoai_le_ban_chinh_thuc`. Repo gốc, commit, sha256 và
mọi chỗ kho sửa được ghi trong `mcp/nguon.json`. Build lại bằng `python tools/mcp_dong_goi.py <tên>`.
Không bao giờ ghi đè tệp cũ: đổi commit là ra tệp mới và bản gói mới. Lý do đầy đủ ở đầu
`tools/mcp_dong_goi.py`.

### Khi không có MCP nào dùng được

Nếu không có MCP nào dùng được, kể cả bản cộng đồng (không có giấy phép, lấy token từ trình duyệt, hay gửi
token sang máy khác), kho tự viết một MCP nhỏ trong `mcp-nguon/<tên>/`, như `pancake-chat-mcp`. Luật riêng
cho loại này:

- không dùng thư viện phụ thuộc nào, để đọc hết được trong một lần;
- chỉ gọi đúng máy chủ của dịch vụ;
- không ghi token ra log.

`tools/mcp_dong_goi.py <tên>` đóng thành `.tgz` với đúng một sha256. Trình kiểm so từng tệp trong `.tgz`
với thư mục nguồn. Test của MCP đặt ở `tests/<id gói>/` và chạy chính tệp đã đóng.

### Soi bản mới mỗi ngày

Đi theo bản mới nhất thì có cái giá: bản mới có thể thêm **tool chưa ai xếp quyền**. Tool không được khai,
tên lại không có chữ nào gợi ý việc ghi, sẽ bị Naota xếp vào nhóm **đọc**. Vụ thật lúc đặt luật:
`workspace-mcp` 2.x thêm `run_script_function`. Vì thế CI có job `soi-ban-moi` chạy mỗi ngày. Job chạy thử
bản mới nhất thật của từng MCP, xếp quyền tool thật bằng đúng hàm của Naota, và đỏ khi có tool xoá hay tiêu
tiền chưa nằm ở `danger`. Thấy đỏ thì khai tool đó trong `tool_meta` rồi ra bản gói mới. Chạy tay:

    NAOTA_OS_DIR=../naota python tools/soi-ban-moi.py

MCP **chính chủ chạy từ xa** (`transport: http`, như GitHub) cần đăng nhập nên không chạy thử được. Nếu bên
đó công bố danh sách tool trong mã nguồn mỗi bản phát hành, hãy nối khuôn với nguồn đó bằng một tệp
`chinh-chu/<id>.json` (mẫu: `chinh-chu/github.json`, lý do ở `tools/chinh_chu.py`). Khi ấy job
`soi-ban-moi` đọc bộ tool của bản phát hành mới nhất mỗi ngày, áp cùng luật tên và nhãn đọc/ghi/xoá của
chính bên đó, và đỏ khi bộ tool khác với bộ kho đã soát. Đọc ghi chú phát hành, sửa `tool_meta` nếu cần,
rồi ghi lại bộ đã soát:

    NAOTA_OS_DIR=../naota python tools/soi-ban-moi.py --chi-chinh-chu --ghi-da-soat

Việc ghi lại bộ đã soát không cần ra bản gói, vì `chinh-chu/` nằm ngoài `packs/`.

MCP dạng **cổng**, tức một tool chạy được mọi lệnh (như `execute` của Hostinger 2.x), thì xếp quyền theo
từng lệnh con bằng `call_rules`. Mẫu: khuôn trong `packs/naota.hostinger/`. Lệnh con không có trong danh
sách đọc phải rơi về `danger`, để lệnh mà bên thứ 3 thêm sau này không tự chạy.

## Những gì bị từ chối

- `transport: internal` và `auth.type: qr`. Đây là hai đường riêng trong lõi Naota, không khai bằng gói.
- Gói làm lại việc mà một MCP chính chủ đã làm. Nối MCP đó vào thì tốt hơn.
- Gói tự gửi dữ liệu người dùng đi đâu đó, kể cả với lý do "để thống kê".

## Test cho gói có mã

Plugin chạy bên trong máy chủ Naota và gọi module của lõi, nên test của nó đặt ở `tests/<id gói>/test_*.py`
(nằm ngoài `packs/` nên không lọt vào `.zip`) và chạy trên một bản NAOTA đã tải về:

    NAOTA_OS_DIR=../naota python tests/naota.zalo/test_zalo_read_images.py

CI chạy mọi tệp đó trên nhánh `main` của NAOTA ở mỗi Pull Request và mỗi ngày một lần, để lõi đổi mà gói
gãy thì biết ngay. Xem `tests/naota.zalo/` làm mẫu. Test của chính các công cụ kho (`tests/tools/`) không
cần NAOTA:

    python tests/tools/test_kiem_tra.py

## Tính năng Zalo mới: thêm vào plugin `zalo-extras`

Chủ kho chốt ngày 08/11/2026: tính năng Zalo mới phải nằm trong plugin Zalo đã có, không tạo plugin mới.
Trước bản 2.0.0, mỗi tính năng Zalo lại thêm một plugin (gửi ảnh, nhóm, đọc ảnh, kết bạn), làm trang Plugin
rời rạc. Giờ gói `naota.zalo` chỉ có MỘT plugin: `packs/naota.zalo/plugins/zalo-extras/`.

- Tool Zalo mới: thêm hàm vào module đúng mảng (`send_media.py`, `group.py`, `read_images.py`,
  `friend.py`), hoặc tạo module mới cạnh đó rồi thêm tên module vào `_PARTS` trong `plugin.py`. Mỗi module
  tự `register(ctx)` các tool của mình.
- Thêm tên tool vào `tools` trong `plugin.yaml`. Tool khai mức quyền lúc đăng ký: chỉ đọc là `readonly`,
  ghi vào bộ não là `safe`, gửi hay đổi gì trên Zalo là `full`.
- Số bản của `plugin.yaml` phải bằng số bản của gói (test kiểm điều này). `tools/ra-ban.py` tăng cả hai.
- **Không** thêm thư mục plugin thứ hai, và không làm gói Zalo riêng cho một tính năng.
  `tests/naota.zalo/test_zalo_extras.py` đỏ khi có thêm thư mục plugin, khi mất một tool, hoặc khi mức quyền
  của một tool đổi mà danh sách mức quyền trong test chưa được sửa.

## Ra bản mới

Cách nhanh, làm hết trong một lệnh:

    python tools/ra-ban.py <id> [<id> ...]

Lệnh tăng số cuối của `version` trong manifest (ví dụ 1.2.0 thành 1.2.1), tăng luôn `plugin.yaml` nào đang
cùng số, đóng zip mới vào `dist/` và **giữ zip cũ**, rồi sửa mục của gói trong `index.json`: `version`,
`updated`, `download` (url, sha256, size), cùng `name` và `description` lấy từ manifest. Một số tuỳ chọn:

- `--thu`: chỉ in ra việc sẽ làm, chưa ghi gì.
- `--lech`: thêm mọi gói có thư mục nguồn khác với tệp zip hiện tại.
- `--khong-tang`: bạn đã tự đổi `version` rồi, chỉ cần đóng zip và sửa `index.json`.

Lệnh kiểm hết trước khi ghi. Nếu một gói có lỗi (không có mục trong `index.json`, zip của bản mới đã có...)
thì không ghi gì cả. Xong thì chạy `python tools/kiem-tra.py`.

Làm tay cũng được: tăng `version` ở **cả** manifest lẫn mục trong `index.json`, thêm `.zip` mới vào `dist/`
(không ghi đè tệp cũ, người dùng cần tải được bản trước), rồi sửa `download.url` và `sha256`.

**Đổi mã gói** (cần Naota 1.1.0 trở lên): đổi tên thư mục và `id`, tăng `version`, và khai mã cũ ở cả
manifest lẫn mục danh mục:

    replaces:
      - naota.ma-cu

Máy đang cài mã cũ sẽ thấy gói mới như một bản cập nhật. Cài lên thì Naota chuyển dữ liệu riêng của plugin,
năng lực trong bộ não và trạng thái bật sang mã mới, rồi gỡ gói cũ. Plugin đổi tên thì đường
`/ext/<tên cũ>/` vẫn dẫn tới plugin mới. Đặt `compat.app: ">=1.1.0"`, vì bản Naota cũ hơn không hiểu
`replaces`, nên sẽ đặt gói mới bên cạnh gói cũ.

Người đã cài sẽ thấy nút đổi thành **Có bản mới**. Naota **không tự cài đè một gói có mã**: khi mã Python hay
khuôn kết nối trong gói đổi, người dùng phải mở ra xem rồi mới cài, nếu không thì chữ ký nội dung chẳng còn
ý nghĩa. MCP của bên thứ 3 mà gói gọi tới thì khác: nó đi theo bản chính thức mới nhất của bên đó (xem mục
trên), không cần ra bản gói.

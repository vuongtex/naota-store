# Góp gói cho kho NAOTA

Từ máy bạn tới máy một chủ shop, gói đi qua ba cửa. Mỗi luật trong trang này gắn tên cửa sẽ chặn bạn:

1. **[máy]** `tools/kiem-tra.py`. Chạy ở máy bạn và chạy lại trên Pull Request. Đỏ thì chưa ai đọc gói cả.
2. **[người]** Chủ kho đọc Pull Request và quyết định có nhập không. Cửa này nhìn những thứ máy không hiểu: gói để làm gì, vì sao cần quyền đó.
3. **[app]** NAOTA trên máy khách. Gói sai luật ở đây thì đã lên chợ rồi mà vẫn không cài được.

Chuẩn bị: Python, và thư viện đọc YAML cho các công cụ của kho.

```bash
pip install pyyaml
```

## Có nên làm gói không

Trước khi viết, thử bốn câu này:

1. Hãng đã có MCP chính thức và kho đã có gói cho nó chưa? Có rồi thì sửa gói cũ, đừng làm thêm gói lặp lại. **[người]**
2. Đây là tính năng Zalo? Đọc riêng [phần Zalo](#tính-năng-zalo-mới).
3. Gói có gửi số liệu sử dụng hay dữ liệu người dùng về cho bạn không? Có thì không nhận. **[người]**
4. Chỉ cần chỉ cho AI cách làm bằng công cụ sẵn có? Vậy một kỹ năng là đủ, đừng viết Python.

## Gói mẫu: nối một dịch vụ có sẵn MCP

Giả sử có dịch vụ kho hàng tên Example Stock, địa chỉ `mcp.example.com`. Gói chỉ gồm ba file:

```text
packs/example.stock/
  naota-pack.yaml
  connectors/example-stock.json
  assets/logo.png
```

**`naota-pack.yaml`** nói gói là gì:

```yaml
format: naota-pack
spec: 1
id: example.stock
version: 1.0.0
name:
  vi: Kho hàng Example
  en: Example Stock
description:
  vi: Hỏi tồn kho và giữ hàng cho khách.
  en: Check stock and reserve items for customers.
author:
  name: Tên của bạn
license: MIT
homepage: https://example.com
provides:
  connectors:
    - connectors/example-stock.json
```

**`connectors/example-stock.json`** nói NAOTA nối thế nào và công cụ nào nặng tới đâu. File này phải là JSON **[máy]**:

```json
{
  "id": "example-stock",
  "name": "Example Stock",
  "category": "Khác",
  "description": "Tồn kho và giữ hàng ở Example Stock.",
  "icon": "assets/logo.png",
  "status": "beta",
  "transport": "http",
  "url": "https://mcp.example.com/mcp",
  "default_perm": "readonly",
  "auth": {
    "type": "apikey",
    "fields": [
      {
        "key": "api_key",
        "label": "API key của Example Stock",
        "header": "Authorization: Bearer {api_key}"
      }
    ]
  },
  "risk": "Ở mức Được làm hết, AI xoá được phiếu giữ hàng thật. Xoá rồi không lấy lại được.",
  "tool_meta": {
    "read": ["stock_find", "stock_history"],
    "write": ["stock_note_add", "*"],
    "danger": ["reservation_delete"]
  }
}
```

Key của người dùng đi vào header qua `auth.fields`, không bao giờ nằm trong `url`.

**Một mục trong `index.json`**, đặt vào danh sách `packs`:

```json
{
  "id": "example.stock",
  "name": {"vi": "Kho hàng Example", "en": "Example Stock"},
  "description": {"vi": "Hỏi tồn kho và giữ hàng cho khách.", "en": "Check stock and reserve items for customers."},
  "version": "1.0.0",
  "license": "MIT",
  "author": {"name": "Tên của bạn"},
  "kind": "connector",
  "tier": "data",
  "category": "Khác",
  "provides": {"connectors": ["example-stock"]},
  "homepage": "https://example.com",
  "icon": "packs/example.stock/assets/logo.png",
  "download": {
    "url": "dist/example-stock-1.0.0.zip",
    "sha256": "điền theo file zip",
    "size": 0
  }
}
```

Đóng gói:

```bash
python tools/dong-goi.py example.stock
```

Lệnh tạo file zip và in ra khối `download` đã đủ `sha256` và `size`. Chép khối đó đè lên khối trong mục trên, rồi kiểm:

```bash
python tools/kiem-tra.py
```

Gửi cả thư mục nguồn lẫn file zip trong cùng Pull Request. Máy so từng file trong zip với thư mục, nên sửa nguồn mà quên đóng lại là bị báo. **[máy]**

## Tra cứu: manifest và mục trong chợ

`format`, `spec`, `id`, `version`, `name` là bắt buộc. **[máy]** Các ý cần nhớ:

| Trường | Luật |
|---|---|
| `id` | Trùng tên thư mục. **[máy]** Tối đa 64 ký tự: chữ thường, số, `.` `_` `-`, mở đầu bằng chữ hoặc số. **[app]** Viết bằng tiếng Anh, máy nhận ra âm tiết tiếng Việt; vài id thương hiệu được miễn. **[máy]** |
| `compat.app` | Khoảng bản NAOTA chạy được, ví dụ `">=1.1.0"`. Ngoài khoảng đó thì không cài. **[app]** |
| `provides` | Những gì gói mang theo: `connectors`, `plugins`, `skills`, `agents`, `workflows`, `channels` |
| `replaces` | Các id cũ mà gói này thay, xem [đổi tên gói](#đổi-tên-gói) |
| `fetch` | File tải thêm lúc cài. Lấy từ GitHub thì phải ghi commit đủ 40 ký tự, không nhận tên nhánh; đường dẫn không được thoát ra ngoài gói. Loại `claude-plugin` chỉ nhận từ `anthropics/claude-plugins-official`. **[máy]** |
| `license_terms` | Điều khoản đặc biệt. Có thì phải đủ `name`, `vi`, `en`; kèm `url` thì phải là https. **[máy]** |

Zip tối đa 25 MB. Bung ra tối đa 40 MB và 500 file, mỗi file 5 MB, riêng manifest 256 KB. Không có liên kết tượng trưng (symlink), không có file trông như bí mật, kiểu `.env` hay `.pem`. **[app]**

Trong `index.json`:

- Thư mục gói nào cũng có đúng một mục, id không trùng. `download.url` trỏ tới zip nằm trong kho, `sha256` và `size` khớp. **[máy]**
- Gói có kết nối thì phải có `icon`: đường dẫn tương đối, nằm trong `packs/<id>/assets/`, đuôi png, webp, jpg, jpeg hoặc gif. **[máy]**
- `name`, `description`, `license`, `version`, tên tác giả và `provides` phải khớp manifest. **[máy]** Riêng `provides.connectors` ở đây ghi id của kết nối, còn manifest ghi đường dẫn file.
- `name` và `description` chia theo ngôn ngữ (`vi`, `en`), tối đa 120 và 300 ký tự. **[máy]**
- `license` nên có. Máy chỉ so hai chỗ có giống nhau không, nên thiếu ở cả hai thì nó im. Người duyệt sẽ hỏi. **[người]**
- `kind` là một trong `agent`, `skill`, `workflow`, `tool`, `connector`, `bundle`. **[app]**

Sửa tên, mô tả hay giấy phép trong manifest rồi thì đừng chép tay sang đây. Lệnh này chép giúp và không ra bản mới:

```bash
python tools/ra-ban.py --danh-muc
```

## Kết nối: điều gì làm gói bị trả lại

Kết nối cần đủ `id`, `name`, `category`, `description`, `transport`. `default_perm` là `readonly` hoặc `safe`, không được `full`. Icon không dùng địa chỉ ngoài hay file .svg. **[máy]** Dù bạn ghi mức nào, NAOTA vẫn cho kết nối mới bắt đầu ở mức chỉ xem.

- Không dùng lại `id` của một kết nối đang có. Trùng id nghĩa là có thể lái tài khoản người khác đã đăng nhập sang địa chỉ của bạn. **[app] [người]**
- `transport: internal` không dành cho gói. **[app]**
- Đăng nhập bằng mã QR chỉ nhận khi kết nối là `stdio` và gói tự mang lệnh ở `auth.login`. Điều kiện đầy đủ nằm trong [server/packs.py](https://github.com/vuongtex/naota/blob/main/server/packs.py) của NAOTA. **[app]**
- Mô tả công cụ được đưa thẳng cho AI đọc. Cài lời sai khiến vào đó là bị từ chối. **[người]**
- Gói liên lạc với địa chỉ nào thì Pull Request phải giải thích địa chỉ đó. **[người]**
- `command`, `args` hay `env` nghĩa là có chương trình chạy trên máy người dùng, dù gói không có file `.py` nào. Hãy nói rõ chương trình đó là gì. **[người]**

### Xếp loại công cụ trong `tool_meta`

Hãy hỏi: AI hiểu nhầm và gọi công cụ này thì chuyện gì xảy ra?

| Trả lời | Loại | Mức quyền bắt đầu gọi được |
|---|---|---|
| Không có gì đổi | `read` | Chỉ xem |
| Có thứ đổi, nhưng dọn lại được và người ngoài không thấy | `write` | Viết nháp, chạy luôn không hỏi |
| Mất tiền, mất dữ liệu, hoặc khách nhìn thấy | `danger` | Được làm hết |

Liệt kê **mọi** công cụ bạn biết. Rồi đặt `"*"` ở cuối danh sách `write` để hứng công cụ hãng thêm sau này: thứ chưa ai xem thì không được chạy ở mức chỉ xem. Muốn chặt hơn thì đặt `"*"` ở cuối `danger`. Thiếu cả hai là bị báo. **[máy]** Dấu sao không biết cái nào nguy hiểm, nên công cụ nguy hiểm vẫn phải được gọi tên trong `danger`.

Trong `read`, dấu sao phải đứng sau phần đầu của tên: `stock_*` được. `*_list` cũng được. Còn `*` một mình hay `*list*` thì không, vì chúng kéo cả công cụ lạ vào nhóm chỉ xem. **[máy]**

#### Bị báo đỏ vì một cái tên

Máy không biết công cụ làm gì, nó chỉ đọc tên. **[máy]** Tìm trong bảng tên giống trường hợp của bạn nhất:

| Tên ví dụ | Việc thật | Đường đi |
|---|---|---|
| `refund_create` | Hoàn tiền cho khách | Xếp vào `danger`. Tên dính tới tiền thì chỉ có đường này, bạn không tự miễn được |
| `note_delete` | Xoá ghi chú | Xếp vào `danger`. Gửi tin, chạy lệnh, đăng bài, đặt hàng thật cũng vậy |
| `post_count` | Chỉ đếm bài đã đăng | Tên nghe nặng hơn việc thật. Giữ ở `read`, thêm `"ghi_da_can_nhac": ["post_count"]` vào kết nối, rồi viết lý do trong Pull Request |

Có tên về tiền mà chỉ để đọc, ví dụ xem danh sách hoá đơn? Vài tên như vậy đã được chủ kho miễn sẵn. Tên của bạn chưa có thì tạm để ở `danger` và đề nghị trong Pull Request.

Kết nối có công cụ `danger` thì phải có `risk`, không thì máy lại báo đỏ. Viết một hai câu tiếng Việt đời thường kể điều xấu nhất có thể xảy ra.

Danh sách từ và các tên đã được miễn nằm ở [tools/luat_ten_tool.py](tools/luat_ten_tool.py).

Có công cụ nhận tên lệnh rồi làm đủ thứ. Xếp nó vào một loại thì hoặc quá chặt, hoặc quá lỏng. Dùng `call_rules` để xếp từng lệnh con, và để lệnh lạ rơi vào `danger`. Ví dụ công cụ `run_action` nhận tên lệnh ở tham số `action`:

```json
"call_rules": {
  "run_action": {
    "key": "action",
    "read_values": ["list_items", "get_item"],
    "write_values": ["rename_draft"],
    "else": "danger"
  }
}
```

Gói [naota.hostinger](packs/naota.hostinger) đang dùng cách này.

## Chọn chương trình MCP để chạy

Đi từ trên xuống, dừng ở dòng đầu tiên làm được:

1. **Hãng có MCP chạy sẵn trên mạng.** Khai địa chỉ như gói mẫu.
2. **Hãng hoặc tác giả đã phát hành lên npm hay PyPI.** Gọi bằng `npx` hoặc `uvx` với `@latest`, không lấy thẳng mã từ GitHub. Có lý do chính đáng để làm khác thì viết một câu vào `ngoai_le_ban_chinh_thuc`. **[máy]**
3. **Có mã nguồn nhưng không có bản phát hành dùng được.** Kho dựng một lần từ một commit cố định, cất vào `mcp/`, và ghi vào `mcp/nguon.json`: kho gốc, commit, sha256, giấy phép, đã sửa gì. Mã băm phải khớp, kết nối chỉ được trỏ tới file có trong danh sách đó. **[máy]**
4. **Không có gì dùng được.** Kho tự viết ở `mcp-nguon/<tên>/`. Không dùng thư viện ngoài, chỉ nói chuyện với đúng dịch vụ đó, không ghi token ra nhật ký. Đóng bằng `python tools/mcp_dong_goi.py <tên>`. File đóng ra phải khớp nguồn. **[máy]**

File đã phát hành trong `mcp/` thì không ghi đè, không xoá, vì máy khách còn trỏ tới nó. Có sửa thì ra file mới.

### Đổi lệnh chạy thì phải khai lệnh cũ

Người dùng nối dịch vụ hôm nay thì lệnh chạy của hôm nay được lưu lại trên máy họ. Tháng sau bạn đổi lệnh trong gói, máy họ vẫn giữ lệnh đã lưu. NAOTA chỉ dám thay khi nhận ra đó là lệnh do gói đặt, không phải do người dùng tự sửa. `lenh_cu` là danh sách để nó nhận ra.

Ví dụ kết nối vừa chuyển sang bản thứ ba của một chương trình. Đây chỉ là một khúc của file kết nối, có thêm câu xin miễn vì lệnh lấy chương trình ngoài npm:

```json
"command": "npx",
"args": ["-y", "https://example.com/stock-mcp-3.tgz"],
"ngoai_le_ban_chinh_thuc": "Hãng chỉ phát hành trên trang của họ, chưa đưa lên npm.",
"lenh_cu": [
  {"command": "npx", "args": ["-y", "https://example.com/stock-mcp-1.tgz"]},
  {"command": "npx", "args": ["-y", "https://example.com/stock-mcp-2.tgz"]}
]
```

Ghi đủ mọi lệnh từng phát hành, không chỉ lệnh ngay trước đó, vì có máy bỏ qua vài bản. Mục nào cũng cần cả `command` lẫn `args`. Đừng ghi lệnh đang dùng. Với file trong `mcp/`, máy tìm các file cũ cùng tên và báo nếu bạn bỏ sót. **[máy]**

### Sáng nay CI đỏ mà không ai sửa gì

Thường là do bên ngoài đổi. Kho chạy theo bản mới nhất của các chương trình ở mục 1 và 2, nên mỗi ngày `tools/soi-ban-moi.py` ra xem thử. Mở nhật ký của lần chạy đỏ rồi tìm xem mình gặp trường hợp nào:

- **Có công cụ nguy hiểm chưa nằm trong `danger`.** Khách đang dùng rồi, nên làm việc này trước. Đưa nó vào `danger`, sửa `risk` cho đúng, ra bản mới của gói.
- **Hãng thêm hay bớt công cụ trên MCP chạy sẵn của họ.** Danh sách đã duyệt trong `chinh-chu/` không còn khớp. Tìm ghi chú phát hành của hãng, xem từng công cụ mới làm gì, xếp loại nó trong gói. Sau cùng mới ghi nhận là đã duyệt:

  ```bash
  python tools/soi-ban-moi.py --chi-chinh-chu --ghi-da-soat
  ```

  Chạy lệnh này trước khi đọc thì CI xanh lại, nhưng chẳng ai đã xem cả.
- **Chương trình không khởi động được.** Thử lại ở máy bạn. Hãng hỏng thật thì báo cho hãng và ghi vào Issue của kho.

Chạy ở máy bạn cần có mạng, `npx`, `uvx`, và biến `NAOTA_OS_DIR` trỏ tới một bản mã nguồn NAOTA.

## Thử plugin

Bài kiểm của plugin nằm ở `tests/<id gói>/test_*.py`, ngoài `packs/` để không đi theo gói tới máy khách. Chúng nạp plugin bằng mã thật của NAOTA, nên cần `NAOTA_OS_DIR`. Bài kiểm cho công cụ của kho nằm ở `tests/tools/` và không cần NAOTA.

CI chạy cả hai nhóm trên Pull Request và mỗi ngày. Pull Request của bạn không có bí mật `NAOTA_TOKEN` thì nhóm cần NAOTA bị bỏ qua, nên hãy tự chạy ở máy và ghi kết quả vào Pull Request.

**Hàm của app phải có trong bản gói đã hứa.** Gói ghi `compat: app: ">=1.0.0"` thì không được gọi hàm mà NAOTA 1.25.0 mới có. `python tools/ham_cua_app.py` soát việc này, và CI soát lại. Bản đầu tiên của từng hàm nằm trong `tests/tools/ham-cua-app.json`. Gói vừa dùng một hàm chưa có trong đó thì người giữ kho chạy `python tools/ham_cua_app.py lam-moi <bản sao git của NAOTA>`. Có dò trước và vẫn chạy được khi thiếu hàm thì ghi tên hàm kèm lý do vào `tests/tools/ham-cua-app-da-xem.json`.

## Ra bản mới cho gói đã có

Sửa xong trong `packs/<id>/`, chạy:

```bash
python tools/ra-ban.py <id>
```

Lệnh này tăng số cuối của phiên bản, tăng luôn `plugin.yaml` nếu nó đang mang cùng số, tạo zip mới, giữ zip cũ và sửa `index.json`. Gặp lỗi thì nó không ghi gì.

- `--thu`: chỉ cho xem sẽ làm gì.
- `--lech`: mọi gói có nguồn khác với zip.
- `--khong-tang`: bạn đã tự nâng số bản.
- `--ngay NGAY`: đặt ngày ghi vào `updated`.

Gói mới tinh chưa có mục trong `index.json` thì chưa dùng được lệnh này, làm như gói mẫu.

Ra bản không đẩy gì xuống máy khách. Họ thấy chuông báo, xem lại gói và tự bấm. Vì vậy hãy ghi thay đổi cho người dùng hiểu.

### Chỉ đổi câu chữ của kho: đóng lại lặng lẽ

Có lúc thứ đổi chỉ là lời của kho, không phải thứ khách dùng: trang `docs/NGUON.md`, đoạn ghi nguồn ở cuối `SKILL.md` của tác giả khác, dòng ghi chú trong `naota-pack.yaml`, hoặc tên và mô tả trên thẻ. Khi đó đừng tăng số bản, vì app so số bản để báo cập nhật và khách sẽ bị gọi bấm cho một thay đổi họ không thấy gì. Hãy chạy:

```bash
python tools/ra-ban.py --dong-lai <id>
```

Số bản và ngày `updated` giữ nguyên. Zip mới mang tên `<id>-<số bản>-r2.zip` (lần sau là `-r3`), `index.json` trỏ sang nó, zip cũ vẫn nằm đó. Người cài mới nhận tệp mới, người đã cài không bị báo gì. Lần ra bản thật kế tiếp quay về tên thường.

Lệnh từ chối nếu gói còn khác ở bất kỳ tệp nào khác (kỹ năng, agent, workflow, kết nối, mã), hoặc manifest đổi `version`, `provides`, `compat`, `replaces`, `license` hay khoá nào ngoài `name`, `description`. Những thay đổi đó khách cần nhận, nên phải ra bản thường. Với gói theo kho của tác giả khác, `python tools/theo-goc.py --viet-lai-trang` làm đúng việc này cho trang nguồn.

### Đổi tên gói

Ví dụ gói mẫu đang ở bản 1.3.0 và muốn mang tên `example.warehouse`:

| | Trước | Sau |
|---|---|---|
| Thư mục | `packs/example.stock/` | `packs/example.warehouse/` |
| `id` | `example.stock` | `example.warehouse` |
| `version` | `1.3.0` | `1.4.0`, phải cao hơn |
| `replaces` | không có | `[example.stock]`, ở manifest và cả `index.json` |
| `compat.app` | không có | `">=1.1.0"` |

Giữ nguyên `id` của kết nối bên trong, ở đây là `example-stock`. Kết nối khách đã làm bám theo id đó.

Phía khách, gói họ đang dùng báo có bản mới như mọi lần. Màn hình xem trước nói thêm rằng gói cũ sẽ bị gỡ và dữ liệu chuyển sang gói mới. Quên `replaces` thì khách thấy hai gói gần giống nhau, và gói cũ nằm lại mãi không có bản mới.

## Gói theo kho của tác giả khác

Đừng sửa tay trong `packs/` với loại này, lần đồng bộ sau sẽ mất. Sửa ở `theo-goc/<id>.json`; các khoá được định nghĩa trong `tools/tg_cau_hinh.py`.

```bash
python tools/theo-goc.py <id> --check
python tools/theo-goc.py --offline <id>
```

Dòng đầu chỉ báo tác giả có gì mới. Dòng sau áp lại cấu hình của kho mà không cần mạng và không đổi số bản.

Mỗi ngày CI tự so với tác giả. Mọi thay đổi về chữ, giấy phép, dữ liệu hoặc mã đều thành Pull Request và chờ người đọc. Tự ra chỉ có hai trường hợp: ảnh điểm (raster) thật được đổi trong một kỹ năng đã có, và lần đóng lại mà phía tác giả không đổi gì. File kỹ năng tuy chỉ là chữ nhưng là lời dặn cho AI, nên người đọc cần soi như soi mã: có câu nào bảo AI gửi dữ liệu đi, chạy lệnh lạ hay bỏ qua lời chủ máy không.

Giữ nguyên giấy phép và tên tác giả. Chỗ kho thay khác bản gốc phải khai bằng `viet_lai` để hiện trong `docs/NGUON.md` của gói.

## Tính năng Zalo mới

Tính năng Zalo mới là một module của plugin `zalo-extras`, trong gói [packs/naota.zalo](packs/naota.zalo). Chủ kho đã chốt một plugin duy nhất cho mọi tính năng Zalo thêm, nên Pull Request mở plugin thứ hai hay gói Zalo riêng sẽ bị trả lại. **[người]**

Làm thử một tính năng: shop mở một cuộc chat và hỏi "khách này chờ mình trả lời bao lâu rồi?". Ta đặt tên công cụ là `zalo_waiting_time`.

**Chọn mức trước khi viết.** Công cụ này chỉ đọc tin, vậy là `readonly`. Nếu nó ghi kết quả thành ghi chú trong bộ não thì là `safe`. Nếu nó nhắn cho khách, thả cảm xúc hay đổi bất cứ thứ gì trên Zalo thì là `full`. Muốn vừa xem vừa nhắn thì tách thành hai công cụ, để người chỉ cần xem không phải mở mức cao.

**Viết module.** Trong `plugins/zalo-extras/viec_zalo/` có các thư mục theo mảng việc: `anh` cho ảnh, `ban_be` cho từng người, `nhom` cho nhóm. Việc này thuộc về từng người, nên tạo `ban_be/cho_tra_loi.py`:

```python
from ..khung.so_tool import chat_key, tool


@tool(
    "zalo_waiting_time",
    "readonly",
    "Cho biết khách trong một cuộc chat đã chờ shop trả lời bao nhiêu phút.",
    thread_id=chat_key("Id cuộc chat cần xem."),
)
async def waiting_time(session, given):
    minutes = await minutes_waiting(session, given.thread_id)
    return {"thread_id": given.thread_id, "minutes": minutes}
```

`minutes_waiting` là phần bạn viết: hỏi Zalo qua `session` rồi tính. Những việc còn lại đã có khung lo:

- `session` là tài khoản Zalo đã chọn xong. Khung lo cả lúc shop nối nhiều tài khoản, đừng tự thêm ô chọn tài khoản.
- `given` chứa các ô nhập đã kiểm. Ô sai hay thiếu thì hàm của bạn không được gọi. Các kiểu ô khác nằm ở `khung/o_nhap.py`.
- Hàm trả về một dict. Khung đổi nó thành chữ cho AI đọc, nên đừng tự đổi.

**Cho plugin biết có module.** Khung chỉ thấy công cụ khi file được nạp. Trong `viec_zalo/__init__.py`, thêm `cho_tra_loi` vào dòng `from .ban_be import ...`. Rồi thêm `zalo_waiting_time` vào danh sách `tools` của `plugin.yaml`.

**Chạy bài kiểm của gói**, với `NAOTA_OS_DIR` trỏ tới mã nguồn NAOTA:

```bash
python tests/naota.zalo/test_zalo_extras.py
```

Thêm vào `tests/naota.zalo/` một bài cho riêng công cụ mới: khách nhắn hai lần liền, khách đã được trả lời, cuộc chat trống. Dùng tên và tin nhắn tự đặt.

**Ra bản** bằng `python tools/ra-ban.py naota.zalo`. Số bản của gói và của `plugin.yaml` phải bằng nhau, lệnh này nâng cả hai cùng lúc.

## Trước khi bấm gửi

```bash
python tools/kiem-tra.py
```

Phần mô tả Pull Request nên trả lời được:

- Gói giúp ai làm việc gì?
- Vì sao nó cần những quyền đó? Công cụ nào nặng nhất?
- Nó gọi tới địa chỉ nào, chạy chương trình nào?
- Bạn đã thử ra sao? Đừng dán key hay dữ liệu khách thật.

Chữ trong gói viết cho người bán hàng đọc: câu ngắn, ít từ kỹ thuật. Không file nào dùng dấu gạch dài (ký tự U+2014), hãy dùng dấu gạch nối hoặc tách câu.

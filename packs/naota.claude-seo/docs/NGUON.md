# Gói này lấy từ đâu

Các skill trong gói chép từ [AgriciDaniel/claude-seo](https://github.com/AgriciDaniel/claude-seo), nhánh `main`.
Chữ trong skill giữ y như tác giả viết: không dịch, không cắt bớt, không đổi phần đầu tệp.

Mỗi ngày kho tự so với repo của tác giả bằng `tools/theo-goc.py`. Tác giả sửa thì gói
có bản mới. Naota báo ở cái chuông, bạn bấm Cập nhật là xong. Tệp nào bạn đã tự sửa
thì Naota giữ nguyên, không chép đè. Mã commit của bản đang phát hành ghi ở
`upstream.commit` trong `index.json`.

Giấy phép của tác giả: **MIT**. Bản gốc của giấy phép, nếu repo có, nằm ở `docs/LICENSE-goc*`.

| Skill | Lấy từ thư mục |
|---|---|
| `seo` | `skills/seo` |
| `seo-agentic` | `skills/seo-agentic` |
| `seo-audit` | `skills/seo-audit` |
| `seo-backlinks` | `skills/seo-backlinks` |
| `seo-cluster` | `skills/seo-cluster` |
| `seo-competitor-pages` | `skills/seo-competitor-pages` |
| `seo-content` | `skills/seo-content` |
| `seo-content-brief` | `skills/seo-content-brief` |
| `seo-drift` | `skills/seo-drift` |
| `seo-ecommerce` | `skills/seo-ecommerce` |
| `seo-flow` | `skills/seo-flow` |
| `seo-geo` | `skills/seo-geo` |
| `seo-google` | `skills/seo-google` |
| `seo-hreflang` | `skills/seo-hreflang` |
| `seo-images` | `skills/seo-images` |
| `seo-local` | `skills/seo-local` |
| `seo-maps` | `skills/seo-maps` |
| `seo-page` | `skills/seo-page` |
| `seo-plan` | `skills/seo-plan` |
| `seo-programmatic` | `skills/seo-programmatic` |
| `seo-schema` | `skills/seo-schema` |
| `seo-sitemap` | `skills/seo-sitemap` |
| `seo-sxo` | `skills/seo-sxo` |
| `seo-technical` | `skills/seo-technical` |

Vài tệp dùng chung của repo được chép thêm vào skill, đặt đúng chỗ bộ cài của
tác giả đặt chúng:

| Nằm trong gói | Lấy từ repo |
|---|---|
| `skills/seo/scripts` | `scripts` |
| `skills/seo/data` | `data` |
| `skills/seo/schema` | `schema` |
| `skills/seo/requirements.txt` | `requirements.txt` |
| `skills/seo/.claude-plugin/plugin.json` | `.claude-plugin/plugin.json` |

Chỗ duy nhất kho sửa chữ: trong tệp `.md`, các chuỗi dưới đây được thay, giống bộ
cài tay của tác giả. Lý do: trong Naota mỗi skill nằm riêng một thư mục, không có thư mục
chung của plugin Claude Code. `CLAUDE_SKILL_DIR` là thư mục của skill đang chạy.

| Chữ gốc | Chữ trong gói |
|---|---|
| `"${CLAUDE_PLUGIN_ROOT}/scripts/claude-seo"` | `bash "$(for s in "${CLAUDE_SKILL_DIR}" skills/seo; do [ -d "$s" ] && echo "$s" && break; done)/../seo/scripts/claude-seo"` |
| `${CLAUDE_PLUGIN_ROOT}/skills/` | `${CLAUDE_SKILL_DIR}/../` |

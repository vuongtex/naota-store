# Gói này là của ai?

Người làm ra nội dung gốc là **AgriciDaniel**. NAOTA không phải tác giả. NAOTA chỉ chép về và đóng thành gói để bạn cài cho dễ.

## Tôi có được dùng không?

Tác giả cho dùng theo giấy phép **MIT**. Bạn làm đúng điều ghi trong giấy phép đó. NAOTA không cho thêm hay bớt quyền nào.

Bản chép nguyên văn giấy phép của tác giả nằm trong gói, ở `docs/LICENSE-goc.txt`.

Tác giả còn để giấy phép ngay trong thư mục skill. Gói mang theo các tệp đó, ví dụ `skills/seo-agentic/LICENSE.txt`, `skills/seo-audit/LICENSE.txt`, `skills/seo-backlinks/LICENSE.txt` và 16 tệp nữa nằm trong các skill khác.

## Bản gốc ở đâu?

Trên GitHub, tại [AgriciDaniel/claude-seo](https://github.com/AgriciDaniel/claude-seo).

Gói lấy từ nhánh `main`: [mở đúng chỗ này](https://github.com/AgriciDaniel/claude-seo/tree/main). Nhánh là nơi tác giả còn sửa tiếp, nên trang đó có lúc mới hơn gói bạn đang có.

Muốn biết bản mới nhất trong Kho lấy đúng bản nào của tác giả: mở [danh mục của Kho](https://github.com/vuongtex/naota-store/blob/main/index.json), tìm mục `naota.claude-seo`, xem ô `upstream.commit`. Dãy chữ và số ở đó là mã của đúng bản đã lấy.

Từng skill được lấy từ chỗ sau:

| Trong gói (skill) | Trong bản gốc |
| --- | --- |
| `seo` | `skills/seo` |
| `seo-agentic` | `skills/seo-agentic` |
| `seo-audit` | `skills/seo-audit` |
| `seo-backlinks` | `skills/seo-backlinks` |
| `seo-bing` | `skills/seo-bing` |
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
| `seo-posthog` | `skills/seo-posthog` |
| `seo-programmatic` | `skills/seo-programmatic` |
| `seo-publish` | `skills/seo-publish` |
| `seo-schema` | `skills/seo-schema` |
| `seo-shopify` | `skills/seo-shopify` |
| `seo-sitemap` | `skills/seo-sitemap` |
| `seo-sxo` | `skills/seo-sxo` |
| `seo-technical` | `skills/seo-technical` |

## NAOTA đã làm gì thêm?

Tên gói, lời giới thiệu gói trong Kho và trang bạn đang đọc là do NAOTA viết.

Phần lấy của tác giả có những chỗ khác bản gốc như sau. Những chỗ này do NAOTA làm, có lỗi là lỗi của NAOTA.

**Chữ đã thay** trong các tệp `.md`:

- `"${CLAUDE_PLUGIN_ROOT}/scripts/claude-seo"` thay bằng `bash "$(for s in "${CLAUDE_SKILL_DIR}" skills/seo; do [ -d "$s" ] && echo "$s" && break; done)/../seo/scripts/claude-seo"`
- `${CLAUDE_PLUGIN_ROOT}/skills/` thay bằng `${CLAUDE_SKILL_DIR}/../`

**Tệp đã chép sang chỗ khác.** Đây vẫn là tệp của tác giả, nằm ở nơi khác trong bản gốc. NAOTA chép vào skill để skill có đủ đồ dùng:

- `scripts` chép vào `seo/scripts`
- `data` chép vào `seo/data`
- `schema` chép vào `seo/schema`
- `requirements.txt` chép vào `seo/requirements.txt`
- `.claude-plugin/plugin.json` chép vào `seo/.claude-plugin/plugin.json`

## Khi tác giả sửa bản gốc thì sao?

NAOTA theo dõi bản gốc. Tác giả sửa gì thì có người đọc từng chỗ sửa, đồng ý rồi mới đưa vào gói.

Chỉ có một việc không cần người đọc: ảnh trong skill mà gói đã có. Tác giả thay ảnh cũ hoặc thêm ảnh mới, và tệp đó đúng là ảnh, thì ảnh được đưa vào gói luôn.

## Máy tôi có tự đổi không? Tôi phải làm gì?

Máy bạn không tự đổi. Khi gói có bản mới, Kho trong NAOTA báo cho bạn. Bạn bấm cập nhật thì máy bạn mới nhận bản mới. Chưa bấm thì máy vẫn giữ bản đang có.

Tệp nào trong gói mà bạn đã tự sửa thì được giữ lại, không bị ghi đè.

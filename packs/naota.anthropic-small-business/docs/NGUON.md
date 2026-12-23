# Gói này là của ai?

Người làm ra nội dung gốc là **Anthropic**. NAOTA không phải tác giả. NAOTA chỉ chép về và đóng thành gói để bạn cài cho dễ.

## Tôi có được dùng không?

Tác giả cho dùng theo giấy phép **Apache-2.0**. Bạn làm đúng điều ghi trong giấy phép đó. NAOTA không cho thêm hay bớt quyền nào.

Bản chép nguyên văn giấy phép của tác giả nằm trong gói, ở `docs/LICENSE-goc.txt`.

## Bản gốc ở đâu?

Trên GitHub, tại [anthropics/knowledge-work-plugins](https://github.com/anthropics/knowledge-work-plugins).

Gói lấy từ nhánh `main`: [mở đúng chỗ này](https://github.com/anthropics/knowledge-work-plugins/tree/main). Nhánh là nơi tác giả còn sửa tiếp, nên trang đó có lúc mới hơn gói bạn đang có.

Muốn biết bản mới nhất trong Kho lấy đúng bản nào của tác giả: mở [danh mục của Kho](https://github.com/vuongtex/naota-store/blob/main/index.json), tìm mục `naota.anthropic-small-business`, xem ô `upstream.commit`. Dãy chữ và số ở đó là mã của đúng bản đã lấy.

Từng skill được lấy từ chỗ sau:

| Trong gói (skill) | Trong bản gốc |
| --- | --- |
| `ad-manager` | `small-business/skills/ad-manager` |
| `ap-processor` | `small-business/skills/ap-processor` |
| `brand-style` | `small-business/skills/brand-style` |
| `build-agent` | `small-business/skills/build-agent` |
| `build-connector` | `small-business/skills/build-connector` |
| `business-pulse` | `small-business/skills/business-pulse` |
| `call-list` | `small-business/skills/call-list` |
| `canva-creator` | `small-business/skills/canva-creator` |
| `cash-flow-snapshot` | `small-business/skills/cash-flow-snapshot` |
| `close-month` | `small-business/skills/close-month` |
| `content-strategy` | `small-business/skills/content-strategy` |
| `contract-review` | `small-business/skills/contract-review` |
| `crm-autopilot` | `small-business/skills/crm-autopilot` |
| `grant-rfp-writer` | `small-business/skills/grant-rfp-writer` |
| `grow-pipeline` | `small-business/skills/grow-pipeline` |
| `growth-pulse` | `small-business/skills/growth-pulse` |
| `hiring-screener` | `small-business/skills/hiring-screener` |
| `inbox-manager` | `small-business/skills/inbox-manager` |
| `inventory-planner` | `small-business/skills/inventory-planner` |
| `invoice-chase` | `small-business/skills/invoice-chase` |
| `job-post-builder` | `small-business/skills/job-post-builder` |
| `lead-finder` | `small-business/skills/lead-finder` |
| `lead-triage` | `small-business/skills/lead-triage` |
| `marketing-monday` | `small-business/skills/marketing-monday` |
| `monday-brief` | `small-business/skills/monday-brief` |
| `month-end-prep` | `small-business/skills/month-end-prep` |
| `outreach-composer` | `small-business/skills/outreach-composer` |
| `pay-the-bills` | `small-business/skills/pay-the-bills` |
| `payroll-prep` | `small-business/skills/payroll-prep` |
| `plan-payroll` | `small-business/skills/plan-payroll` |
| `proposal-builder` | `small-business/skills/proposal-builder` |
| `reactivate` | `small-business/skills/reactivate` |
| `report-builder` | `small-business/skills/report-builder` |
| `report-pack` | `small-business/skills/report-pack` |
| `restock` | `small-business/skills/restock` |
| `review-reputation` | `small-business/skills/review-reputation` |
| `seo-ai-visibility` | `small-business/skills/seo-ai-visibility` |
| `smb-onboard` | `small-business/skills/smb-onboard` |
| `smb-router` | `small-business/skills/smb-router` |
| `social-content-engine` | `small-business/skills/social-content-engine` |
| `speed-to-lead` | `small-business/skills/speed-to-lead` |
| `tax-prep` | `small-business/skills/tax-prep` |
| `tax-season-organizer` | `small-business/skills/tax-season-organizer` |
| `ticket-deflector` | `small-business/skills/ticket-deflector` |

## NAOTA đã làm gì thêm?

Tên gói, lời giới thiệu gói trong Kho và trang bạn đang đọc là do NAOTA viết.

Phần lấy của tác giả có những chỗ khác bản gốc như sau. Những chỗ này do NAOTA làm, có lỗi là lỗi của NAOTA.

**Chữ đã thay** trong các tệp `.md`:

- `../../shared/` thay bằng `../smb-router/shared/`

**Tệp đã chép sang chỗ khác.** Đây vẫn là tệp của tác giả, nằm ở nơi khác trong bản gốc. NAOTA chép vào skill để skill có đủ đồ dùng:

- `small-business/shared` chép vào `smb-router/shared`

## Khi tác giả sửa bản gốc thì sao?

NAOTA theo dõi bản gốc. Tác giả sửa gì thì có người đọc từng chỗ sửa, đồng ý rồi mới đưa vào gói.

Chỉ có một việc không cần người đọc: ảnh trong skill mà gói đã có. Tác giả thay ảnh cũ hoặc thêm ảnh mới, và tệp đó đúng là ảnh, thì ảnh được đưa vào gói luôn.

## Máy tôi có tự đổi không? Tôi phải làm gì?

Máy bạn không tự đổi. Khi gói có bản mới, Kho trong NAOTA báo cho bạn. Bạn bấm cập nhật thì máy bạn mới nhận bản mới. Chưa bấm thì máy vẫn giữ bản đang có.

Tệp nào trong gói mà bạn đã tự sửa thì được giữ lại, không bị ghi đè.

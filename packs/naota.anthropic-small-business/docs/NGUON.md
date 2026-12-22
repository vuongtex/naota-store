# Gói này lấy từ đâu

Các skill trong gói chép từ [anthropics/knowledge-work-plugins](https://github.com/anthropics/knowledge-work-plugins), nhánh `main`.
Chữ trong skill giữ y như tác giả viết: không dịch, không cắt bớt, không đổi phần đầu tệp.

Mỗi ngày kho tự so với repo của tác giả bằng `tools/theo-goc.py`. Tác giả sửa thì gói
có bản mới. Naota báo ở cái chuông, bạn bấm Cập nhật là xong. Tệp nào bạn đã tự sửa
thì Naota giữ nguyên, không chép đè. Mã commit của bản đang phát hành ghi ở
`upstream.commit` trong `index.json`.

Giấy phép của tác giả: **Apache-2.0**. Bản gốc của giấy phép, nếu repo có, nằm ở `docs/LICENSE-goc*`.

| Skill | Lấy từ thư mục |
|---|---|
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

Vài tệp dùng chung của repo được chép thêm vào skill, đặt đúng chỗ bộ cài của
tác giả đặt chúng:

| Nằm trong gói | Lấy từ repo |
|---|---|
| `skills/smb-router/shared` | `small-business/shared` |

Chỗ duy nhất kho sửa chữ: trong tệp `.md`, các chuỗi dưới đây được thay, giống bộ
cài tay của tác giả. Lý do: trong Naota mỗi skill nằm riêng một thư mục, không có thư mục
chung của plugin Claude Code. `CLAUDE_SKILL_DIR` là thư mục của skill đang chạy.

| Chữ gốc | Chữ trong gói |
|---|---|
| `../../shared/` | `../smb-router/shared/` |

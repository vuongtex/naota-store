# nhanh-mcp

NAOTA's own MCP server for a shop on Nhanh.vn. It only reads: nothing on the shop is created,
changed or deleted.

## Requirements

- Node.js 18 or newer. No npm dependencies. Speaks MCP over stdio.
- Three environment variables, all from Nhanh.vn's Open API (open.nhanh.vn):
  `NHANH_ACCESS_TOKEN`, `NHANH_APP_ID`, `NHANH_BUSINESS_ID`. A token lasts one year.
- The only host it talks to is `https://pos.open.nhanh.vn` (Open API v3.0).

## Tools

| Tool | What it returns |
| --- | --- |
| `check_token` | whether the access token still works |
| `get_orders` | orders created in a period, optionally by status code |
| `get_revenue_report` | goods value of all orders and of completed orders, by status and by day |
| `get_top_products` | best sellers by quantity in a period |
| `get_inventory` | products with their current stock, by name or category |
| `get_customers` | customers matched by name, phone or email |

Dates are written `dd/mm/yyyy` (Vietnam days). Nhanh.vn serves at most 31 days per order query,
so longer periods are fetched in windows of 31 days, newest first, and added up. One tool call
reads for at most 75 seconds and 200 pages of 100 orders. When that is not enough, the answer
starts with a warning (`CHƯA ĐỦ DỮ LIỆU`) and the revenue report says `complete: false`: such
numbers do not cover the whole period.

Revenue is the selling price times quantity over the order lines, before discounts, shipping and
VAT. `totalRevenue` counts every order, cancelled and returned ones included; `successRevenue`
counts completed orders only. The keys of `statusBreakdown` have no Vietnamese accents
(`Thanh cong`, `Don moi`, ...) because saved workflows match on them.

`get_inventory` returns `inventory` exactly as Nhanh.vn sends it, with the stock of each warehouse
under `depots`, plus `totalStock` as one number.

Nhanh.vn filters customers by full phone number only. For a name, an email or part of a number the
server reads up to 40 pages of 100 customers and matches them itself, ignoring accents and case.
Nhanh.vn gives the money a customer spent but not the number of orders (`totalOrders` is `N/A`).

API reference: https://developers.nhanh.group (order/list, product/list, customer/list, api-request).

## Packing

`python tools/mcp_dong_goi.py nhanh-mcp` builds `mcp/nhanh-mcp-<version>.tgz` from this folder.

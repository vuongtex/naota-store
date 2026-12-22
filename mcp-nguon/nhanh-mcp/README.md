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

Dates are written `dd/mm/yyyy` (Vietnam days). Nhanh.vn accepts at most 45 days per order
query, so longer periods are fetched in 45 day slices and added up. Revenue here is the sum of
price times quantity over the order lines; shipping fees and discounts are not included.

## Packing

`python tools/mcp_dong_goi.py nhanh-mcp` builds `mcp/nhanh-mcp-<version>.tgz` from this folder.

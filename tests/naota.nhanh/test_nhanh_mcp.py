"""Contract and request-shape test for the store's own Nhanh.vn MCP (mcp-nguon/nhanh-mcp).

    python tests/naota.nhanh/test_nhanh_mcp.py

`node index.js` is started directly (no shell, no npx), so this runs the same on Windows and Linux. A fake
Nhanh.vn Open API listens on 127.0.0.1 and records every request; nothing leaves the machine. When `node`
is missing the test prints a skip line and exits 0.

Sections:
  1. Contract: tool names, input schemas and annotations match what packs/naota.nhanh/connectors/nhanh.json
     expects (tool_meta.read, validate.tool), and every tool is marked read only.
  2. Request shape: POST to /v3.0/<route> with appId and businessId in the query, the token in the
     Authorization header, filters and paginator in the JSON body; cursor pages are followed by copying
     paginator.next back verbatim, and maxPages stops the walk.
  3. Dates: dd/mm/yyyy (and yyyy-mm-dd) are Vietnam days; a period longer than 31 days is asked in slices, and
     the fake API refuses anything wider.
  4. Reports: revenue totals, status and day breakdown keys; top products ranking.
  5. Errors: a refusal (code 0) and missing credentials come back as isError with the token masked; a
     non-loopback NHANH_API_BASE is ignored.
  6. Partial answers, status keys, stock per warehouse, customer search, revenue wording, stdin framing and
     rate limit codes.
  7. Packaging: the .tgz listed in mcp/nguon.json matches the source and the connector points at it.

NHANH_MCP_ENTRY=<path to another index.js> runs the same checks against that file (an older version, say).
"""
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

STORE = Path(__file__).resolve().parents[2]
SRC = STORE / "mcp-nguon" / "nhanh-mcp"
CONNECTOR_FILE = STORE / "packs" / "naota.nhanh" / "connectors" / "nhanh.json"
sys.path.insert(0, str(STORE / "tools"))
import mcp_dong_goi  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

NODE_BIN = shutil.which("node")
if not NODE_BIN:
    print("skip: node not found")
    sys.exit(0)

BAD = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  <<{str(detail)[:500]}>>"))
    if not cond:
        BAD.append(name)


VN = timezone(timedelta(hours=7))


def vn_midnight(y, m, d):
    return int(datetime(y, m, d, tzinfo=VN).timestamp())


# ------------------------------------------------------------------------------------------------ fake API
TOKEN = "nhanh-TOKEN-xyz-987"


class Log:
    def __init__(self):
        self.mutex = threading.Lock()
        self.seen = []

    def add(self, item):
        with self.mutex:
            self.seen.append(item)

    def take(self):
        with self.mutex:
            out, self.seen = self.seen, []
        return out


LOG = Log()

DAY = 86400
T0 = vn_midnight(2026, 11, 3)
ORDERS_PAGE_1 = [
    {"info": {"id": 1, "status": 60, "createdAt": T0 + 3600},
     "products": [{"productId": 7, "name": "Áo vàng", "price": "100000", "quantity": 2}]},
    {"info": {"id": 2, "status": 63, "createdAt": T0 + 3 * 3600},
     "products": [{"productId": 8, "productName": "Mũ", "price": 50000, "quantity": 1}]},
]
ORDERS_PAGE_2 = [
    {"info": {"id": 3, "status": 60, "createdAt": T0 + DAY + 60},
     "products": {"a": {"productId": 7, "name": "Áo vàng", "price": 100000, "quantity": 3}}},
]


def person(i, name, **more):
    return {"id": i, "name": name, "mobile": f"09{i:08d}", "email": "", **more}


def special_answer(shop, route, body):
    """Answers of the special shops, chosen by businessId. None falls through to the ordinary shop."""
    nxt = (body.get("paginator") or {}).get("next") or {}
    filters = body.get("filters") or {}
    if shop == "endless" and route == "/v3.0/order/list":
        # Never runs out of pages: one order per page, each an hour older than the one before.
        n = nxt.get("id", 0)
        return {"code": 1, "data": [{"info": {"id": n, "status": 60, "createdAt": filters["createdAtTo"] - n * 3600},
                                     "products": [{"name": "Áo", "price": 1000, "quantity": 1}]}],
                "paginator": {"next": {"id": n + 1}}}
    if shop == "stuck":
        return {"code": 1, "data": [{"id": 1, "name": "Áo"}], "paginator": {"next": {"id": 5}}}
    if shop == "status":
        return {"code": 1, "data": [{"info": {"id": i, "status": st, "createdAt": T0}, "products": []}
                                    for i, st in enumerate([*OLD_STATUS_KEYS, 99])], "paginator": {"next": None}}
    if shop == "stock":
        return {"code": 1, "data": STOCK_ROWS, "paginator": {"next": []}}
    if shop == "empty":
        return {"code": 1, "data": {}}
    if shop in ("crowd", "hugecrowd"):
        # Pages of three; "crowd" has 12 pages with the wanted people on page 11, "hugecrowd" never ends.
        page = nxt.get("id", 1)
        data = [person(page * 10 + k, f"Người {page}-{k}") for k in range(3)]
        if page == 11 and shop == "crowd":
            data[0] = person(900, "Nguyễn Đức Ánh", totalAmount=1250000.0)
            data[1] = person(901, "NGUYEN DUC ANH", email="Duc.Anh@Example.com", totalAmount=0)
        more = shop == "hugecrowd" or page < 12
        return {"code": 1, "data": data, "paginator": {"next": {"id": page + 1} if more else None}}
    if shop.startswith("limit-"):
        # The shape of the documented rate limit answer: `message`, not `messages`.
        return {"code": 0, "errorCode": {"limit-429": 429, "limit-html": "", "limit-http": ""}.get(shop, shop[6:]),
                "message": "Your app exceeded the API Rate Limit",
                "data": {"lockedSeconds": 10, "unlockedAt": 1733387520}}
    return None


OLD_STATUS_KEYS = {
    42: "Dang dong goi", 43: "Cho thu gom", 40: "Da dong goi", 54: "Don moi", 55: "Dang xac nhan",
    56: "Da xac nhan", 57: "Cho khach xac nhan", 58: "Hang van chuyen huy", 59: "Dang chuyen", 60: "Thanh cong",
    61: "That bai", 63: "Khach huy", 64: "He thong huy", 68: "Het hang", 71: "Dang chuyen hoan",
    72: "Da chuyen hoan", 73: "Doi kho xuat hang", 74: "Xac nhan hoan",
}
DEPOT_STOCK = {"remain": 12, "available": 10, "shipping": 2,
               "depots": [{"id": 1, "remain": 5, "available": 4}, {"id": 2, "remain": 7, "available": 6}]}
STOCK_ROWS = [
    {"id": 1, "name": "Áo", "prices": {"retail": 100000}, "inventory": DEPOT_STOCK},
    {"id": 2, "name": "Mũ", "inventory": {"depots": [{"id": 1, "remain": 3}, {"id": 2, "remain": 1}]}},
    {"id": 3, "name": "Tất", "inventory": 9},
    {"id": 4, "name": "Khăn", "remain": 6},
    {"id": 5, "name": "Dép"},
]


def answer_for(route, body, shop="55"):
    """Canned Nhanh.vn answers. order/list has two cursor pages; everything else one page."""
    filters = body.get("filters") or {}
    if route == "/v3.0/order/list" and "createdAtFrom" in filters:
        # Documented limit: 31 days per query.
        if filters["createdAtTo"] - filters["createdAtFrom"] >= 31 * DAY:
            return {"code": 0, "errorCode": "ERR_INVALID_FORM_FIELDS",
                    "messages": {"createdAtFrom": "chỉ hỗ trợ lấy đơn hàng trong 31 ngày"}}
    if shop == "dead-token" or (shop == "needs-secret" and route.endswith("checkaccesstoken")):
        return {"code": 0, "errorCode": "ERR_400", "messages": ["thiếu secretKey"]}
    special = special_answer(shop, route, body)
    if special is not None:
        return special
    if route == "/v3.0/app/checkaccesstoken":
        return {"code": 1, "data": {"businessId": 55, "name": "Shop Thử", "expiredAt": 1893456000}}
    if route == "/v3.0/order/list":
        nxt = (body.get("paginator") or {}).get("next")
        if (body.get("filters") or {}).get("statuses") == [999]:
            return {"code": 0, "errorCode": "ERR_400", "messages": [f"token {TOKEN} bị từ chối"]}
        if nxt == {"id": 2}:
            return {"code": 1, "data": ORDERS_PAGE_2}
        return {"code": 1, "data": ORDERS_PAGE_1, "paginator": {"next": {"id": 2}}}
    if route == "/v3.0/product/list":
        return {"code": 1, "data": [
            {"id": 7, "name": "Áo vàng", "code": "AV1", "price": 100000, "inventory": {"remain": 12}},
            {"idNhanh": 8, "name": "Mũ", "price": 0, "remain": 4},
        ], "paginator": {"next": {"id": 8}}}
    if route == "/v3.0/customer/list":
        return {"code": 1, "data": [
            {"id": 11, "name": "Lan Anh", "mobile": "0901234567", "email": "lan@example.com",
             "address": "HN", "totalOrder": 3, "totalAmount": 450000.0},
            {"id": 12, "name": "Minh", "mobile": "0912345678", "email": "", "totalMoney": 0},
        ]}
    return {"code": 0, "errorCode": "NOT_FOUND", "messages": ["no route"]}


class FakeNhanh(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        url = urlparse(self.path)
        body = json.loads(raw) if raw else {}
        LOG.add({"method": "POST", "route": url.path, "query": {k: v[0] for k, v in parse_qs(url.query).items()},
                 "auth": self.headers.get("Authorization"), "ctype": self.headers.get("Content-Type", ""),
                 "body": body})
        shop = parse_qs(url.query).get("businessId", [""])[0]
        blob = json.dumps(answer_for(url.path, body, shop)).encode("utf-8")
        if shop == "limit-html":
            blob = b"<html>Too Many Requests</html>"
        self.send_response(429 if shop in ("limit-html", "limit-http") else 200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(blob)))
        self.end_headers()
        self.wfile.write(blob)

    def do_GET(self):
        LOG.add({"method": "GET", "route": urlparse(self.path).path})
        self.send_response(405)
        self.end_headers()


class WideBacklogServer(ThreadingHTTPServer):
    # Tool calls run concurrently; Windows refuses connections beyond the default backlog of 5.
    request_queue_size = 128
    daemon_threads = True


SERVER = WideBacklogServer(("127.0.0.1", 0), FakeNhanh)
threading.Thread(target=SERVER.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{SERVER.server_port}"
ENV_OK = {"NHANH_ACCESS_TOKEN": TOKEN, "NHANH_APP_ID": "7001", "NHANH_BUSINESS_ID": "55", "NHANH_API_BASE": BASE,
          "NHANH_TEST_SPACING_MS": "0"}


def shop_env(shop, **more):
    return {**ENV_OK, "NHANH_BUSINESS_ID": shop, **more}


def session(entry, env_extra, tool_calls, base=True):
    """Run one server process through initialize, tools/list and `tool_calls` in order.
    Returns (tools by name, initialize result, [tool results], stderr)."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("NHANH_")}
    env.update(env_extra)
    msgs = [
        {"jsonrpc": "2.0", "id": "init", "method": "initialize",
         "params": {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": "list", "method": "tools/list"},
    ]
    msgs += [{"jsonrpc": "2.0", "id": f"c{i}", "method": "tools/call", "params": {"name": n, "arguments": a}}
             for i, (n, a) in enumerate(tool_calls)]
    done = subprocess.run([NODE_BIN, str(entry)], input="\n".join(json.dumps(m) for m in msgs) + "\n",
                          capture_output=True, text=True, encoding="utf-8", env=env, timeout=120)
    by_id = {}
    for row in done.stdout.splitlines():
        try:
            obj = json.loads(row)
        except ValueError:
            continue
        by_id[obj.get("id")] = obj
    tools = {t["name"]: t for t in ((by_id.get("list") or {}).get("result") or {}).get("tools", [])}
    init = (by_id.get("init") or {}).get("result") or {}
    results = [(by_id.get(f"c{i}") or {}).get("result") or {} for i in range(len(tool_calls))]
    return tools, init, results, done.stderr


def body_text(res):
    return "".join(part.get("text", "") for part in res.get("content") or [])


def json_tail(text):
    """The JSON block that follows the summary line of a list tool."""
    start = min([i for i in (text.find("["), text.find("{")) if i >= 0] or [0])
    end = max(text.rfind("]"), text.rfind("}"))
    return json.loads(text[start:end + 1])


ENTRY = Path(os.environ.get("NHANH_MCP_ENTRY") or SRC / "index.js")
CONNECTOR = json.loads(CONNECTOR_FILE.read_text(encoding="utf-8"))

# ------------------------------------------------------------------------------------------------ 1. contract
tools, init, _, err = session(ENTRY, ENV_OK, [])
check("initialize answers with server name, version and tools capability",
      init.get("serverInfo", {}).get("name") == "nhanh-mcp" and init.get("protocolVersion") == "2025-03-26"
      and "tools" in init.get("capabilities", {}), (init, err[-300:]))

EXPECTED = {
    "check_token": ({}, []),
    "get_orders": ({"fromDate": "string", "toDate": "string", "statuses": "array", "maxPages": "number"}, []),
    "get_revenue_report": ({"fromDate": "string", "toDate": "string"}, ["fromDate", "toDate"]),
    "get_top_products": ({"fromDate": "string", "toDate": "string", "top": "number"}, ["fromDate", "toDate"]),
    "get_inventory": ({"keyword": "string", "categoryId": "number", "maxPages": "number"}, []),
    "get_customers": ({"keyword": "string", "maxPages": "number"}, []),
}
check("tools/list offers exactly the six tools", set(tools) == set(EXPECTED), sorted(tools))
check("connector tool_meta.read names exactly these tools", set(CONNECTOR["tool_meta"]["read"]) == set(EXPECTED),
      CONNECTOR["tool_meta"])
check("connector validate tool is offered with no arguments",
      CONNECTOR["validate"]["tool"] in tools and CONNECTOR["validate"].get("args") == {})
for name, (props, required) in EXPECTED.items():
    sch = (tools.get(name) or {}).get("inputSchema") or {}
    types = {k: v.get("type") for k, v in (sch.get("properties") or {}).items()}
    check(f"{name}: schema properties, types and required",
          sch.get("type") == "object" and types == props and sorted(sch.get("required") or []) == sorted(required)
          and sch.get("additionalProperties") is False, sch)
    hint = (tools.get(name) or {}).get("annotations") or {}
    check(f"{name}: annotated read only", hint.get("readOnlyHint") is True and hint.get("destructiveHint") is False,
          hint)
check("statuses items are numbers",
      tools["get_orders"]["inputSchema"]["properties"]["statuses"].get("items") == {"type": "number"})
auth_envs = {f["env"] for f in CONNECTOR["auth"]["fields"]}
check("connector env names are the ones the server reads",
      auth_envs == {"NHANH_ACCESS_TOKEN", "NHANH_APP_ID", "NHANH_BUSINESS_ID"}, auth_envs)

# ------------------------------------------------------------------------------------------------ 2. requests
LOG.take()
_, _, res, err = session(ENTRY, ENV_OK, [("check_token", {})])
seen = LOG.take()
check("check_token posts once to /v3.0/app/checkaccesstoken", [r["route"] for r in seen] == ["/v3.0/app/checkaccesstoken"],
      seen)
first = seen[0] if seen else {}
check("credentials travel as appId/businessId query and Authorization header",
      first.get("method") == "POST" and first.get("query") == {"appId": "7001", "businessId": "55"}
      and first.get("auth") == TOKEN and first.get("ctype", "").startswith("application/json"), first)
check("check_token returns the data block", not res[0].get("isError") and json.loads(body_text(res[0]))["name"] == "Shop Thử",
      res)

_, _, res, _ = session(ENTRY, ENV_OK, [("get_orders", {"fromDate": "03/11/2026", "toDate": "04/11/2026",
                                                        "statuses": [60, 63]})])
seen = LOG.take()
check("get_orders follows the cursor: two pages", len(seen) == 2 and all(r["route"] == "/v3.0/order/list" for r in seen),
      seen)
if len(seen) == 2:
    f1, f2 = seen[0]["body"], seen[1]["body"]
    check("first page: filters with Vietnam day bounds and statuses, page size 50, no cursor",
          f1.get("filters") == {"createdAtFrom": T0, "createdAtTo": T0 + 2 * DAY - 1, "statuses": [60, 63]}
          and f1.get("paginator") == {"size": 50}, f1)
    check("second page copies paginator.next verbatim and keeps filters",
          f2.get("paginator") == {"size": 50, "next": {"id": 2}} and f2.get("filters") == f1.get("filters"), f2)
txt = body_text(res[0])
check("get_orders reports the count and lists the orders", txt.startswith("Có 3 đơn hàng")
      and [o["info"]["id"] for o in json_tail(txt)] == [1, 2, 3], txt[:300])

_, _, res, _ = session(ENTRY, ENV_OK, [("get_orders", {"maxPages": 1})])
seen = LOG.take()
check("maxPages 1 stops after one page and sends empty filters",
      len(seen) == 1 and seen[0]["body"] == {"filters": {}, "paginator": {"size": 50}}, seen)
check("a cut-short walk says so", body_text(res[0]).startswith("CHƯA ĐỦ DỮ LIỆU"), body_text(res[0])[:200])

_, _, res, _ = session(ENTRY, ENV_OK, [("get_inventory", {"keyword": "Áo", "categoryId": 9, "maxPages": 1})])
seen = LOG.take()
check("get_inventory posts product/list with name and categoryIds filters",
      len(seen) == 1 and seen[0]["route"] == "/v3.0/product/list"
      and seen[0]["body"] == {"filters": {"name": "Áo", "categoryIds": [9]}, "paginator": {"size": 50}}, seen)
rows = json_tail(body_text(res[0]))
check("get_inventory row keys and values", rows == [
    {"id": 7, "name": "Áo vàng", "code": "AV1", "totalStock": 12, "inventory": {"remain": 12}, "price": "100.000 VND"},
    {"id": 8, "name": "Mũ", "code": "", "totalStock": 4, "inventory": 4, "price": "N/A"},
], rows)

_, _, res, _ = session(ENTRY, ENV_OK, [("get_customers", {"keyword": "0901 234 567"}), ("get_customers", {"keyword": "lan"})])
seen = LOG.take()
by_body = sorted(json.dumps(r["body"], sort_keys=True) for r in seen)
check("get_customers posts customer/list, phone keyword becomes filters.mobile",
      all(r["route"] == "/v3.0/customer/list" for r in seen) and by_body == sorted([
          json.dumps({"filters": {"mobile": "0901234567"}, "paginator": {"size": 100}}, sort_keys=True),
          json.dumps({"filters": {}, "paginator": {"size": 100}}, sort_keys=True)]), seen)
named = json_tail(body_text(res[1]))
check("a name keyword is matched locally, row keys kept", named == [
    {"id": 11, "name": "Lan Anh", "phone": "0901234567", "email": "lan@example.com", "address": "HN",
     "totalOrders": 3, "totalMoney": "450.000 VND"}], named)

# ------------------------------------------------------------------------------------------------ 3. dates
_, _, res, _ = session(ENTRY, ENV_OK, [("get_revenue_report", {"fromDate": "2026-01-01", "toDate": "31/03/2026"})])
seen = LOG.take()
windows = sorted({(r["body"]["filters"]["createdAtFrom"], r["body"]["filters"]["createdAtTo"]) for r in seen})
start, stop = vn_midnight(2026, 1, 1), vn_midnight(2026, 4, 1) - 1
check("a 90 day period is asked in slices of at most 31 days that cover it exactly",
      not res[0].get("isError") and len(windows) == 3 and windows[0][0] == start and windows[-1][1] == stop
      and all(b - a < 31 * DAY for a, b in windows)
      and all(windows[i][1] + 1 == windows[i + 1][0] for i in range(len(windows) - 1)), (windows, body_text(res[0])[:200]))
check("revenue page size is 100", all(r["body"]["paginator"]["size"] == 100 for r in seen), seen[:1])

_, _, res, _ = session(ENTRY, ENV_OK, [("get_revenue_report", {"fromDate": "31/02/2026", "toDate": "01/03/2026"}),
                                       ("get_top_products", {"fromDate": "hôm qua", "toDate": "01/03/2026"})])
check("an impossible or unreadable date is refused before any request",
      all(r.get("isError") for r in res) and not LOG.take(), res)

# ------------------------------------------------------------------------------------------------ 4. reports
_, _, res, _ = session(ENTRY, ENV_OK, [("get_revenue_report", {"fromDate": "03/11/2026", "toDate": "04/11/2026"}),
                                       ("get_top_products", {"fromDate": "03/11/2026", "toDate": "04/11/2026", "top": 1})])
LOG.take()
rep = json.loads(body_text(res[0]))
check("revenue report keys", set(rep) >= {"period", "totalOrders", "totalRevenue", "successOrders", "successRevenue",
                                         "statusBreakdown", "dailyBreakdown"}, rep)
check("revenue numbers: all lines, completed orders only, status names",
      rep.get("totalOrders") == 3 and rep.get("totalRevenue") == "550.000 VND" and rep.get("successOrders") == 2
      and rep.get("successRevenue") == "500.000 VND"
      and rep.get("statusBreakdown") == {"Thanh cong": 2, "Khach huy": 1}, rep)
check("daily breakdown is per Vietnam day in date order", rep.get("dailyBreakdown") == [
    {"date": "03/11/2026", "revenue": "250.000 VND"}, {"date": "04/11/2026", "revenue": "300.000 VND"}], rep)
top = json_tail(body_text(res[1]))
check("top products ranks by quantity and keeps row keys",
      top == [{"rank": 1, "name": "Áo vàng", "quantity": 5, "revenue": "500.000 VND"}], top)

# ------------------------------------------------------------------------------------------------ 5. errors
_, _, res, _ = session(ENTRY, ENV_OK, [("get_orders", {"statuses": [999]})])
LOG.take()
msg = body_text(res[0])
check("a code 0 answer becomes isError with the reason and no token",
      res[0].get("isError") is True and "ERR_400" in msg and TOKEN not in msg and "***" in msg, msg)

_, _, res, _ = session(ENTRY, {"NHANH_APP_ID": "7001", "NHANH_API_BASE": BASE}, [("check_token", {})])
check("missing token and business id fail before any request",
      res[0].get("isError") is True and "NHANH_ACCESS_TOKEN" in body_text(res[0])
      and "NHANH_BUSINESS_ID" in body_text(res[0]) and not LOG.take(), res)

# Only the accepted side is exercised: a rejected base falls back to the live Nhanh.vn host, and this test
# must stay offline. The rejection rule is the loopback check in origin() of index.js.
_, _, res, _ = session(ENTRY, {**ENV_OK, "NHANH_API_BASE": f"http://localhost:{SERVER.server_port}/"},
                       [("check_token", {})])
check("a loopback base by name (with trailing slash) is honoured",
      not res[0].get("isError") and [r["route"] for r in LOG.take()] == ["/v3.0/app/checkaccesstoken"], res)
src_text = ENTRY.read_text(encoding="utf-8")
check("the base override is limited to plain http on loopback",
      "127\\.0\\.0\\.1|localhost|\\[::1\\]" in src_text and 'LIVE_ORIGIN = "https://pos.open.nhanh.vn"' in src_text)

# ------------------------------------------------------------------------------------------------ 6. fixes of 2.0.1
# 31 day windows at the edges: 31 days fit one query, 32 days need two.
_, _, res, _ = session(ENTRY, shop_env("status"), [
    ("get_revenue_report", {"fromDate": "01/01/2026", "toDate": "31/01/2026"})])
one = [r["body"]["filters"] for r in LOG.take()]
_, _, res2, _ = session(ENTRY, shop_env("status"), [
    ("get_revenue_report", {"fromDate": "01/01/2026", "toDate": "01/02/2026"})])
two = [r["body"]["filters"] for r in LOG.take()]
check("31 days fit one query, 32 days take two", len(one) == 1 and len(two) == 2
      and not res[0].get("isError") and not res2[0].get("isError"), (one, two, body_text(res2[0])[:200]))
check("the newest window is read first", len(two) == 2 and two[0]["createdAtFrom"] > two[1]["createdAtFrom"], two)
_, _, res, _ = session(ENTRY, ENV_OK, [("get_orders", {"toDate": "10/03/2026"})])
seen = LOG.take()
check("get_orders with only an end date asks the 31 days up to it and says so",
      seen[0]["body"]["filters"] == {"createdAtFrom": vn_midnight(2026, 2, 8), "createdAtTo": vn_midnight(2026, 3, 11) - 1}
      and "08/02/2026" in body_text(res[0]), (seen[0]["body"], body_text(res[0])[:200]))
_, _, res, _ = session(ENTRY, ENV_OK, [("get_orders", {})])
LOG.take()
check("get_orders without dates says it covers the latest 31 days", "31 ngày" in body_text(res[0]).split("\n")[0],
      body_text(res[0])[:200])
check("no text mentions 45 days", "45 ngày" not in json.dumps(tools, ensure_ascii=False)
      and "31 ngày" in tools["get_orders"]["description"], tools["get_orders"]["description"])

# Partial totals.
PERIOD = {"fromDate": "01/11/2026", "toDate": "30/11/2026"}
_, _, res, _ = session(ENTRY, shop_env("endless"), [("get_revenue_report", PERIOD), ("get_top_products", PERIOD),
                                                    ("get_orders", {**PERIOD, "maxPages": 2})])
LOG.take()
raw = body_text(res[0])
rep = json.loads(raw)
check("a cut-short revenue report opens with the warning and says complete: false",
      list(rep)[0] == "note" and "CHƯA ĐỦ" in rep["note"] and rep.get("complete") is False, raw[:400])
check("revenue reads far more than 20 pages", rep["totalOrders"] == 200, rep["totalOrders"])
check("the warning names the day before which orders are missing", "22/11/2026" in rep.get("note", ""), rep.get("note"))
check("cut-short top products and order lists open with the warning too",
      all(body_text(r).startswith("CHƯA ĐỦ") for r in res[1:]), [body_text(r)[:200] for r in res[1:]])
_, _, res, _ = session(ENTRY, shop_env("endless", NHANH_TEST_WALK_MS="300", NHANH_TEST_SPACING_MS="100"),
                       [("get_revenue_report", PERIOD)])
count = len(LOG.take())
check("the time limit stops the walk with a partial report, calls are spaced out",
      2 <= count <= 5 and json.loads(body_text(res[0])).get("complete") is False, count)
_, _, res, _ = session(ENTRY, shop_env("stuck"), [("get_inventory", {"maxPages": 30})])
count = len(LOG.take())
check("a cursor that does not move ends the walk as partial", count == 2 and "CHƯA ĐỦ" in body_text(res[0]), count)

# Status keys.
_, _, res, _ = session(ENTRY, shop_env("status"), [("get_revenue_report", PERIOD)])
LOG.take()
rep = json.loads(body_text(res[0]))
check("statusBreakdown keys are the unaccented names saved workflows match on",
      rep["statusBreakdown"] == {**{v: 1 for v in OLD_STATUS_KEYS.values()}, "Status 99": 1}, rep["statusBreakdown"])
check("a full report says complete: true and has no warning", rep.get("complete") is True and "note" not in rep, rep)
check("the report explains what its revenue is",
      all(w in rep.get("revenueMeaning", "") for w in ("chiết khấu", "vận chuyển", "VAT", "đơn huỷ")), rep)

# Stock per warehouse.
_, _, res, _ = session(ENTRY, shop_env("stock"), [("get_inventory", {})])
LOG.take()
rows = json_tail(body_text(res[0]))
check("inventory is the raw API value, per-warehouse detail included",
      [r["inventory"] for r in rows] == [STOCK_ROWS[0]["inventory"], STOCK_ROWS[1]["inventory"], 9, 6, 0], rows)
check("totalStock is a plain number", [r.get("totalStock") for r in rows] == [12, 4, 9, 6, None], rows)
_, _, res, _ = session(ENTRY, shop_env("empty"), [("get_inventory", {})])
LOG.take()
check("an empty object as data means no rows", body_text(res[0]).startswith("Có 0 "), body_text(res[0])[:200])

# Customers.
asks = ["nguyen duc anh", "NGUYỄN ĐỨC", "duc.anh@example.com", "0000 0901", "00 0901"]
_, _, res, _ = session(ENTRY, shop_env("crowd"), [("get_customers", {"keyword": k}) for k in asks])
LOG.take()
got = [[c["id"] for c in json_tail(body_text(r))] for r in res]
check("a customer on page 11 is found by name with or without accents, by email and by part of the phone number",
      got == [[900, 901], [900, 901], [901], [901], [901]], got)
rows = json_tail(body_text(res[0])) or [{}, {}]
check("money spent comes from totalAmount, zero included", [r.get("totalMoney") for r in rows] == ["1.250.000 VND", "0 VND"], rows)
check("an order count the API does not give is N/A and explained",
      [r.get("totalOrders") for r in rows] == ["N/A", "N/A"] and "chưa mua" in body_text(res[0]), body_text(res[0])[:300])
check("a full customer search carries no warning", got[0] == [900, 901] and "CHƯA ĐỦ" not in body_text(res[0]))
_, _, res, _ = session(ENTRY, shop_env("hugecrowd"), [("get_customers", {"keyword": "không có ai"})])
seen = LOG.take()
txt = body_text(res[0])
check("a name search reads 40 pages of 100", len(seen) == 40
      and all(r["body"]["paginator"]["size"] == 100 for r in seen), len(seen))
check("an unfinished search says the customer may still exist",
      txt.startswith("CHƯA ĐỦ") and "vẫn có thể có trên Nhanh.vn" in txt, txt[:300])
for typed in ("+84 901 234 567", "901234567"):
    session(ENTRY, ENV_OK, [("get_customers", {"keyword": typed})])
    asked = [r["body"]["filters"] for r in LOG.take()]
    check(f"{typed} is asked in its local form", asked == [{"mobile": "0901234567"}], asked)

# Rate limit codes.
for shop in ("limit-429", "limit-ERR_429", "limit-ERR_EXCEEDED_RATE_LIMIT", "limit-http", "limit-html"):
    _, _, res, _ = session(ENTRY, shop_env(shop), [("check_token", {})])
    msg = body_text(res[0])
    check(f"{shop}: explained as a rate limit", res[0].get("isError") is True and "gọi quá nhiều lần" in msg
          and (shop == "limit-html" or "15:32:00 ngày 05/12/2024" in msg), msg)
LOG.take()


# Nhanh.vn documents a secret key for checkaccesstoken: a refusal there alone must not fail a good token.
_, _, res, _ = session(ENTRY, shop_env("needs-secret"), [("check_token", {})])
asked = [r["route"] for r in LOG.take()]
check("check_token: refused without the secret key, proven by one small read", not res[0].get("isError")
      and json.loads(body_text(res[0]))["tokenWorks"] is True and asked[-1] == "/v3.0/product/list", (asked, res))
_, _, res, _ = session(ENTRY, shop_env("dead-token"), [("check_token", {})])
check("check_token: a token that reads nothing is reported as refused", res[0].get("isError") is True, res)
LOG.take()
session(ENTRY, shop_env("limit-429"), [("check_token", {})])
check("check_token: a rate limit is not followed by more calls", len(LOG.take()) == 1)
guide = json.dumps(json.loads((STORE / "packs/naota.nhanh/connectors/nhanh.json").read_text(encoding="utf-8")), ensure_ascii=False)
check("the guide sends nobody to a third party token page", "resproxy" not in guide)

# Input framing.
def raw_session(chunks):
    """Feed raw byte chunks to a server, with a short pause between them; return the parsed output lines."""
    import time
    env = {k: v for k, v in os.environ.items() if not k.startswith("NHANH_")}
    env.update(shop_env("stock"))
    proc = subprocess.Popen([NODE_BIN, str(ENTRY)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, env=env)
    for chunk in chunks:
        proc.stdin.write(chunk)
        proc.stdin.flush()
        time.sleep(0.15)
    out, _ = proc.communicate(timeout=60)
    return [json.loads(row) for row in out.split(b"\n") if row.strip()], out


def call(i, keyword):
    return json.dumps({"jsonrpc": "2.0", "id": i, "method": "tools/call",
                       "params": {"name": "get_inventory", "arguments": {"keyword": keyword}}}, ensure_ascii=False)


ODD = "Áo\u2028vàng\u2029x"
rows, _ = raw_session([(call(1, ODD) + "\n").encode("utf-8")])
seen = LOG.take()
check("U+2028 and U+2029 inside a message do not split it",
      [r.get("id") for r in rows] == [1] and seen and seen[0]["body"]["filters"]["name"] == ODD, (rows, seen))
rows, out = raw_session([(json.dumps({"jsonrpc": "2.0", "id": 2, "method": "a\u2028b"}, ensure_ascii=False) + "\n").encode()])
check("they are escaped on the way out", len(rows) == 1 and "\u2028" in rows[0]["error"]["message"]
      and "\u2028".encode() not in out, out)
wire = (call(3, "Mũ đỏ") + "\r\n\r\n" + call(4, "Đầm") + "\n" + call(5, "Ví")).encode("utf-8")
at = wire.index("đ".encode()) + 1  # in the middle of a two byte character
rows, _ = raw_session([wire[:at], wire[at:at + 1], wire[at + 1:]])
names = sorted(r["body"]["filters"]["name"] for r in LOG.take())
check("split characters, CRLF, blank lines and a last line without newline are all read",
      sorted(r.get("id") or 0 for r in rows) == [3, 4, 5] and names == sorted(["Mũ đỏ", "Đầm", "Ví"]), (rows, names))

# ------------------------------------------------------------------------------------------------ 7. packaging
entry = next(m for m in mcp_dong_goi.doc_nguon() if m.get("thu_muc") == "mcp-nguon/nhanh-mcp")
tgz = STORE / "mcp" / mcp_dong_goi.ten_tep(entry)
pkg = json.loads((SRC / "package.json").read_text(encoding="utf-8"))
check("nguon.json version matches package.json and the file name", entry["phien_ban"] == pkg["version"]
      and tgz.name == f"nhanh-mcp-{pkg['version']}.tgz", (entry, pkg.get("version")))
check("package has no dependencies and a nhanh-mcp bin",
      not pkg.get("dependencies") and pkg.get("bin") == {"nhanh-mcp": "index.js"}, pkg)
check("the .tgz is the packed source with the recorded sha256",
      tgz.is_file() and mcp_dong_goi.sha256(tgz) == entry["sha256"] and not mcp_dong_goi._lech_voi_nguon(entry, tgz))
check("the connector runs that .tgz", mcp_dong_goi.tep_tu_args(CONNECTOR["args"]) == tgz.name
      and CONNECTOR["args"][-1] == "nhanh-mcp", CONNECTOR["args"])
if tgz.is_file():
    with tempfile.TemporaryDirectory() as tmp:
        with tarfile.open(tgz, "r:gz") as tar:
            tar.extractall(tmp, filter="data")
        packed = Path(tmp) / "package" / "index.js"
        packed_tools, _, _, _ = session(packed, ENV_OK, [])
        check("the packed index.js lists the same tools", set(packed_tools) == set(EXPECTED), sorted(packed_tools))

SERVER.shutdown()
print()
print(f"{len(BAD)} failed" if BAD else "all passed")
sys.exit(1 if BAD else 0)

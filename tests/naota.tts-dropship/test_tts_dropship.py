"""Contract test for the TTS Dropship pack (naota.tts-dropship). No network.

    NAOTA_OS_DIR=../naota python tests/naota.tts-dropship/test_tts_dropship.py

The plugin is registered through NAOTA's real PluginContext, then driven against a fake
marketplace: `httpx` and `mcp_store` are replaced by small in-memory stand-ins, so every request
the plugin would send is recorded instead of leaving the machine. Covered:
  1. manifests agree: pack, plugin.yaml, connector tool_meta and the tools actually registered;
  2. tool levels, input schemas and required arguments (the contract engines rely on);
  3. graphql.json: four operations, parseable, matching the tts_graphql operation enum;
  4. pure helpers: query string encoding, phone numbers, text folding, token scrubbing;
  5. behaviour: address matching against the location catalogue, two-step confirmation for
     orders and cancellations, duplicate guards, retry rules for reads and writes, token renewal;
  6. order safety (cases named A to F): the connection's permission, background runs, unknown
     outcomes, the preview rule, account switches, and which orders count as the same order.

NAOTA_TTS_PACK_DIR points the test at another copy of the pack, for example an older one, to show
which safety cases it fails.
"""
import asyncio
import base64
import copy
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

STORE = Path(__file__).resolve().parents[2]
PACK = Path(os.environ.get("NAOTA_TTS_PACK_DIR") or STORE / "packs" / "naota.tts-dropship")
PLUGIN_DIR = PACK / "plugins" / "tts-dropship"
ROOT = Path(os.environ.get("NAOTA_OS_DIR") or (STORE.parent / "naota")).resolve()
if not (ROOT / "server" / "plugins_host.py").is_file():
    raise SystemExit(f"NAOTA checkout not found at {ROOT} (set NAOTA_OS_DIR)")
os.environ["NAOTA_OS_DIR"] = str(ROOT)
os.environ.setdefault("NAOTA_STATE_DIR", tempfile.mkdtemp(prefix="naota-test-tts-"))
sys.path.insert(0, str(ROOT / "server"))

import plugins_host  # noqa: E402
import turn_context  # noqa: E402
import yaml  # noqa: E402

# Orders need a person behind the call: run everything as the owner's dashboard chat.
turn_context.bind(turn_context.make("dashboard", chat_id="s1", la_chu=True, session_id="s1"))
# One base time for every token, so two connects in one run give the same credentials.
NOW = int(time.time())

fails = []


def check(label, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + label + (f"  [{detail}]" if detail and not cond else ""))
    if not cond:
        fails.append(label)


# ---------------------------------------------------------------------------
# In-memory stand-ins for the connection store and the HTTP client
# ---------------------------------------------------------------------------
def make_jwt(exp):
    def part(obj):
        return base64.urlsafe_b64encode(json.dumps(obj).encode()).decode().rstrip("=")
    return part({"alg": "HS256", "typ": "JWT"}) + "." + part({"exp": exp}) + ".signature"


class FakeStore(types.ModuleType):
    def __init__(self):
        super().__init__("mcp_store")
        self.rows, self.secrets, self.updates = [], {}, []

    def connect(self, token_left=10 * 86400, refresh="refresh-1", present=True, token=True):
        self.rows = [{"id": "c1", "connector_id": "tts-dropship", "enabled": True,
                      "is_default": True, "label": "Shop", "perm": "full"}] if present else []
        self.secrets = {"c1": {"access_token": make_jwt(NOW + token_left)
                               if token else "", "refresh_token": refresh}}
        self.updates = []

    def list_connections(self):
        return copy.deepcopy(self.rows)

    def connection_secrets(self, cid):
        return dict(self.secrets.get(cid) or {})

    def update_connection(self, cid, patch):
        self.updates.append(patch)
        self.secrets.setdefault(cid, {}).update(patch.get("fields") or {})


class Reply:
    def __init__(self, status, data):
        self.status_code, self._data = status, data
        self.text = json.dumps(data)
        self.content = self.text.encode()

    def json(self):
        return self._data


class ConnectError(Exception):
    pass


AUTH = []          # the bearer token of every marketplace request
SITE = {}          # the marketplace's state in section 6: its orders, profile, order behaviour
SENT = []          # every request: (method, path, params, json body, multipart files)
QUEUE = []         # forced outcomes consumed before routing: an int status or an exception
CATALOGUE = {"locations": [
    {"TP Hồ Chí Minh": {"Q. 1": ["Phường Bến Nghé", "Phường Bến Thành"],
                        "Q. 12": ["Phường Tân Chánh Hiệp"],
                        "Q. Tân Bình": ["Phường 2", "Phường 12"],
                        "H. Củ Chi": ["Xã Tân Thông Hội"]},
     "Hà Nội": {"Q. Hoàn Kiếm": ["Phường Tràng Tiền", "Phường Trần Phú"],
                "H. Tân Bình": ["Xã Một"]}},
    {"Đà Nẵng": {"Q. Hải Châu": ["Phường Thạch Thang"], "Q. Thanh Khê": ["Phường Hải Châu"]}},
]}
PRODUCT = {"id": "P1", "title": "Áo thun", "shop_id": "S1", "shop": {"name": "Shop Một"},
           "variants": [{"id": "V1", "title": "Trắng L", "dropship_price": 50000,
                         "market_price": 90000, "inventory_quantity": 3}]}
CUSTOMER = {"id": "C1", "name": "Lê Văn Tư", "phone": "0912345678",
            "default_address": {"id": "A1", "customer_id": "C1", "name": "Lê Văn Tư",
                                "phone": "0912345678", "address1": "8 Lý Tự Trọng",
                                "ward": "Phường Bến Nghé", "province": "Q. 1",
                                "city": "TP Hồ Chí Minh"},
            "addresses": []}


def route(method, path, params, body):
    if path.endswith("/dropship-profile/me") and SITE.get("profile"):
        return Reply(200, {"data": SITE["profile"]})
    if path == "/graphql" and "orders" in SITE and body["operationName"] == "OrderListQuery":
        page = int(parse_qs(body["variables"]["query"].lstrip("?"))["page"][0])
        rows = SITE["orders"][(page - 1) * 100:page * 100]
        return Reply(200, {"data": {"orders": {"items": copy.deepcopy(rows), "extensions": {
            "totalItems": len(SITE["orders"]), "currentPage": page,
            "totalPages": max(1, -(-len(SITE["orders"]) // 100))}}}})
    if path == "/v2/order/api/orders.json" and method == "POST" and SITE.get("on_order"):
        return SITE["on_order"](body["order"])
    if path == "/v1/user/api/token/refresh":
        return Reply(200, {"data": {"access_token": make_jwt(int(time.time()) + 3 * 86400),
                                    "refresh_token": "refresh-2"}})
    if path == "/graphql":
        op = body["operationName"]
        if op == "ProductById":
            return Reply(200, {"data": {"product": PRODUCT}})
        root = {"searchProductsQuery": "searchProducts", "searchShopQuery": "searchShops",
                "OrderListQuery": "orders"}.get(op)
        if root:
            listing = {"total": 1, "products": [{"id": "P1"}]} if root == "searchProducts" \
                else {"total": 0}
            return Reply(200, {"data": {root: listing}})
        return Reply(200, {"errors": [{"message": "unknown operation"}]})
    if path.endswith("/locations.json"):
        return Reply(200, CATALOGUE)
    if path.endswith("/customers/search.json"):
        return Reply(200, {"customers": [CUSTOMER] if params.get("query") == "0912345678" else []})
    if path.endswith("/customers.json") and method == "POST":
        return Reply(200, {"customer": dict(CUSTOMER, id="C2")})
    if path.endswith("/carts.json"):
        return Reply(200, {"carts": {"token": "CART-1", "items": [
            {"variant_id": "V1", "shop_id": "S1", "quantity": 1, "internal": "x"}]}})
    if path.endswith("/orders.json") and method == "POST":
        return Reply(200, {"order": {"id": 501, "name": "#DS501", "status_label": "Chờ xác nhận"}})
    return Reply(200, {"path": path})


class FakeClient:
    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def _answer(self, method, url, params, body, files):
        SENT.append((method, urlsplit(url).path, copy.deepcopy(params or {}),
                     copy.deepcopy(body), copy.deepcopy(files)))
        if QUEUE:
            outcome = QUEUE.pop(0)
            if isinstance(outcome, Exception):
                raise outcome
            return Reply(outcome, {"message": "forced"})
        return route(method, urlsplit(url).path, params or {}, body)

    async def request(self, method, url, params=None, json=None, files=None, headers=None):
        AUTH.append((headers or {}).get("authorization", "").removeprefix("Bearer "))
        got = self._answer(method, url, params, json, files)
        return await got if asyncio.iscoroutine(got) else got

    async def get(self, url, params=None, headers=None):
        return self._answer("GET", url, params, None, None)


fake_httpx = types.ModuleType("httpx")
fake_httpx.AsyncClient = FakeClient
fake_httpx.ConnectError = ConnectError
store = FakeStore()
sys.modules["httpx"] = fake_httpx
sys.modules["mcp_store"] = store


async def _instant(*args, **kwargs):
    return None


real_sleep = asyncio.sleep
asyncio.sleep = _instant   # back-off and pacing waits become no-ops


def start_plugin():
    """Import plugin.py from scratch, as a server restart does. Returns (module, ctx, tools)."""
    spec = importlib.util.spec_from_file_location("tts_dropship_plugin", PLUGIN_DIR / "plugin.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module._GAP_SECONDS = 0
    context = plugins_host.PluginContext("tts-dropship", "store", PLUGIN_DIR, None)
    module.register(context)
    return module, context, {row["name"]: row for row in context._tools}


plugin, ctx, TOOLS = start_plugin()


def forget_tokens(module):
    module._fresh.clear()
    if not hasattr(module, "_account_key"):      # packs up to 1.1.3 kept one token for everybody
        module._fresh.update(token="", at=0.0)


def call(tool, args=None, **connect):
    """Run one tool with a fresh connection; returns (raw reply, parsed JSON or None)."""
    store.connect(**connect)
    forget_tokens(plugin)
    SENT.clear()
    raw = asyncio.run(TOOLS[tool]["handler"](copy.deepcopy(args or {}), ctx))
    parsed = None if raw.startswith("ERROR: ") else json.loads(raw)
    return raw, parsed


def sent_paths():
    return [(m, p) for m, p, *_ in SENT]


# ---------------------------------------------------------------------------
# 1. Manifests agree with each other and with what the plugin registers
# ---------------------------------------------------------------------------
pack = yaml.safe_load((PACK / "naota-pack.yaml").read_text(encoding="utf-8"))
manifest = yaml.safe_load((PLUGIN_DIR / "plugin.yaml").read_text(encoding="utf-8"))
card = json.loads((PACK / "connectors" / "tts-dropship.json").read_text(encoding="utf-8"))
meta = card["tool_meta"]
READ, WRITE, DANGER = set(meta["read"]), set(meta["write"]), set(meta["danger"])

check("pack id", pack.get("id") == "naota.tts-dropship", pack.get("id"))
for kind, paths in (pack.get("provides") or {}).items():
    for rel in paths:
        check(f"pack provides {kind} {rel} exists", (PACK / rel).exists())
host_manifest, host_problem = plugins_host._read_manifest(PLUGIN_DIR)
check("NAOTA's own manifest reader accepts plugin.yaml", not host_problem
      and host_manifest.get("tools") == manifest.get("tools"), host_problem)
check("plugin.yaml slug", manifest.get("slug") == "tts-dropship")
check("plugin.yaml min_mode is full (it has order tools)", manifest.get("min_mode") == "full")
check("20 tools registered", len(TOOLS) == 20, sorted(TOOLS))
check("plugin.yaml lists exactly the registered tools", set(manifest["tools"]) == set(TOOLS),
      set(manifest["tools"]) ^ set(TOOLS))
check("tool_meta groups do not overlap", not (READ & WRITE or READ & DANGER or WRITE & DANGER))
check("tool_meta covers exactly the registered tools, plus the catch-all", READ | WRITE | DANGER == set(TOOLS) | {"*"},
      (READ | WRITE | DANGER) ^ set(TOOLS) ^ {"*"})
check("order, cancel, rating and delete are danger",
      DANGER == {"tts_create_order", "tts_cancel_order", "tts_order_action",
                 "tts_listing_delete"}, DANGER)
check("connector id", card["id"] == "tts-dropship")
check("connector defaults to read only", card.get("default_perm") == "readonly")
check("connector has no MCP url (token holder only)", card.get("url") == "")
check("ghi_da_can_nhac only names read tools", set(card.get("ghi_da_can_nhac") or []) <= READ)
fields = {f["key"]: f for f in card["auth"]["fields"]}
check("auth field keys", list(fields) == ["access_token", "refresh_token", "refresh_url"],
      list(fields))
check("access token is required, the other two optional",
      not fields["access_token"].get("optional") and fields["refresh_token"].get("optional")
      and fields["refresh_url"].get("optional"))
check("connector icon exists", (PACK / card["icon"]).is_file())

skill_text = (PACK / "skills" / "len-don-tts-dropship" / "SKILL.md").read_text(encoding="utf-8")
front = yaml.safe_load(skill_text.split("---")[1])
check("skill name", front.get("name") == "Lên đơn TTS Dropship")
check("skill description at most 150 chars", len(front.get("description") or "") <= 150,
      len(front.get("description") or ""))
check("skill has a group", bool(front.get("group")))

# ---------------------------------------------------------------------------
# 2. Levels and input schemas
# ---------------------------------------------------------------------------
LEVEL = {**{t: "readonly" for t in READ}, **{t: "safe" for t in WRITE},
         **{t: "full" for t in DANGER}}
for name, row in sorted(TOOLS.items()):
    check(f"{name} level matches tool_meta", row["min_mode"] == LEVEL[name], row["min_mode"])
    check(f"{name} has a readiness check", callable(row["check_fn"]))
    check(f"{name} schema is an object", row["schema"].get("type") == "object")

EXPECTED_PROPS = {
    "tts_products": {"action", "keyword", "product_id", "shop_id", "collection_id", "sort_by",
                     "ascending", "category_lv1", "category_lv2", "province", "limit", "offset"},
    "tts_suppliers": {"action", "shop_id", "keyword", "province", "limit", "offset"},
    "tts_cart": set(),
    "tts_customers": {"action", "query", "address", "province", "district", "ward", "limit",
                      "page"},
    "tts_shipping_rates": {"customer_address_id", "items", "shop_id", "payment_method",
                           "raw_body"},
    "tts_orders": {"action", "order_id", "buyer_status", "query", "page", "limit"},
    "tts_finance": {"action", "limit", "page", "from", "to", "month", "year"},
    "tts_listings": {"product_id"},
    "tts_wishlist": {"action", "product_id", "limit", "offset"},
    "tts_health_check": set(),
    "tts_cart_update": {"items", "raw_body"},
    "tts_customer_write": {"action", "name", "phone", "address1", "province", "district", "ward",
                           "customer_id", "address_id", "allow_duplicate", "raw_body"},
    "tts_listing_write": {"action", "product_id", "post_id", "post", "raw_body"},
    "tts_wishlist_write": {"action", "product_id"},
    "tts_supplier_follow": {"shop_id"},
    "tts_graphql": {"action", "type", "operation", "doc", "root"},
    "tts_create_order": {"shop_id", "customer_phone", "customer_address_id", "customer_id",
                         "recipient_name", "shipping_address", "line_items", "shipping_rate",
                         "dropshipper_pays_shipping", "payment_method", "note", "price_rule_ids",
                         "cart_token", "source_name", "marketplace", "source_identifier",
                         "orders", "confirm", "allow_repeat", "raw_body", "preview_token",
                         "create_again_after_check"},
    "tts_cancel_order": {"order_id", "reason", "confirm"},
    "tts_order_action": {"action", "order_id", "rating", "content", "description", "type",
                         "confirm", "raw_body"},
    "tts_listing_delete": {"post_id", "confirm"},
}
EXPECTED_REQUIRED = {"tts_listings": ["product_id"], "tts_wishlist_write": ["product_id"],
                     "tts_supplier_follow": ["shop_id"],
                     "tts_cancel_order": ["order_id", "reason"],
                     "tts_order_action": ["action", "order_id"], "tts_listing_delete": ["post_id"]}
for name, props in EXPECTED_PROPS.items():
    schema = TOOLS[name]["schema"]
    check(f"{name} properties", set(schema["properties"]) == props,
          set(schema["properties"]) ^ props)
    check(f"{name} required", schema.get("required") == EXPECTED_REQUIRED.get(name, []),
          schema.get("required"))


def enum_of(tool, prop):
    return (TOOLS[tool]["schema"]["properties"].get(prop) or {}).get("enum")


check("products actions", enum_of("tts_products", "action") ==
      ["search", "get", "reviews", "recent", "collections"])
check("products sort keys", set(enum_of("tts_products", "sort_by")) ==
      {"_score", "created_at", "total_sales", "dropship_profit", "price"})
check("orders buyer statuses", enum_of("tts_orders", "buyer_status") ==
      ["any", "wait_confirm", "wait_checkout", "wait_pickup", "in_transit", "delivered",
       "wait_rate", "rated", "cancelled"])
check("finance actions", enum_of("tts_finance", "action") ==
      sorted(["income", "wallet", "wallet_types", "escrow", "escrow_statuses", "tax", "banks",
              "withdraw_fee", "affiliate", "profile", "streak", "notifications"]))
check("no withdrawal action anywhere",
      not any("withdraw" == a for t in TOOLS for a in (enum_of(t, "action") or []))
      and not any("withdraw" in t for t in TOOLS))
check("customer_write actions", enum_of("tts_customer_write", "action") ==
      ["create", "add_address", "set_default"])
check("order_action actions", enum_of("tts_order_action", "action") == ["rate", "ticket"])
for tool in ("tts_create_order", "tts_cancel_order", "tts_order_action", "tts_listing_delete"):
    check(f"{tool} takes confirm as boolean",
          TOOLS[tool]["schema"]["properties"]["confirm"]["type"] == "boolean")

# ---------------------------------------------------------------------------
# 3. GraphQL documents
# ---------------------------------------------------------------------------
docs = plugin._bundled_ops()
OPS = {"searchProductsQuery": "searchProducts", "ProductById": "product",
       "searchShopQuery": "searchShops", "OrderListQuery": "orders"}
check("graphql.json has a revision", bool(docs.get("revision")))
check("tts_graphql operation enum matches graphql.json",
      set(enum_of("tts_graphql", "operation")) == set(OPS) ==
      {k for k, v in docs.items() if isinstance(v, dict)})
for op, root in OPS.items():
    entry = docs.get(op) or {}
    parsed = plugin._split_document(entry.get("doc") or "")
    check(f"{op} root is {root}", entry.get("root") == root)
    check(f"{op} parses", parsed is not None)
    if parsed:
        header, nodes = parsed
        check(f"{op} header names the operation", header.startswith(f"query {op}("), header)
        check(f"{op} selects its root field", [n[0] for n in nodes] == [root])
        rebuilt = f"{header} {{ {plugin._render(nodes)} }}"
        check(f"{op} renders back to an equal document",
              plugin._split_document(rebuilt) == parsed)
check("aliases are refused by the selection parser",
      plugin._split_document("query X { a { b: c } }") is None)
check("validation errors are recognised", plugin._is_shape_error(
    [{"message": 'Cannot query field "x" on type "Y".'}]))
check("value errors are not shape errors", not plugin._is_shape_error([{"message": "bad id"}]))

# ---------------------------------------------------------------------------
# 4. Pure helpers
# ---------------------------------------------------------------------------
check("query string percent-encodes accents and spaces",
      plugin._query_string({"keyword": "áo thun", "limit": 5, "empty": "", "none": None,
                            "flag": True}) == "?keyword=%C3%A1o%20thun&limit=5&flag=true")
check("phone +84 becomes 0", plugin._phone("+84 912.345.678") == "0912345678")
check("phone keeps a normal number", plugin._phone("0912 345 678") == "0912345678")
check("folding strips accents and splits shorthand",
      plugin._fold("Q1, P.12, Đường Lê Lợi, F7") == "q 1 p 12 duong le loi p 7")
check("unit prefix split", plugin._split_kind("Q. 1") == ("q", "1")
      and plugin._split_kind("TP Hồ Chí Minh") == ("tp", "ho chi minh"))
token = make_jwt(1900000000)
check("token expiry read from the JWT", plugin._token_expiry(token) == 1900000000)
check("unreadable token gives -1 seconds left", plugin._seconds_left("not-a-token") == -1)
check("scrubbing hides tokens", "<token>" in plugin._scrub("bad " + token)
      and token not in plugin._scrub("bad " + token))
check("scrubbing cuts long text", len(plugin._scrub("x" * 1000)) == 400)
line = plugin._rate_to_line({"service_name": "GHN - Nhanh", "total_price": 30000,
                             "service_code": "ghn"}, "0912345678", True)
check("shipping quote becomes a shipping line",
      line["code"] == "ghn" and line["source"] == "GHN" and line["title"] == "GHN - Nhanh"
      and line["price"] == 30000 and line["pay_by"] == "dropshipper"
      and line["__pay_amount"] == 30000 and line["phone"] == "0912345678")
check("a ready shipping line is kept as is",
      plugin._rate_to_line({"code": "x", "price": 1}, "", False) == {"code": "x", "price": 1})

# ---------------------------------------------------------------------------
# 5. Behaviour against the fake marketplace
# ---------------------------------------------------------------------------
raw, out = call("tts_cart")
check("reply envelope has ok and data", out and out["ok"] is True and "data" in out, raw[:200])
check("cart grouped by supplier with its token",
      out and out["data"]["cart_token"] == "CART-1"
      and out["data"]["theo_nha_cung_cap"] == {"S1": [{"variant_id": "V1", "shop_id": "S1",
                                                       "quantity": 1}]})
check("dropship flag on REST calls", SENT and SENT[0][2].get("dropship") == "true")

store.connect(present=False)
check("readiness check explains a missing connection", bool(TOOLS["tts_cart"]["check_fn"]()))
raw, _ = call("tts_cart", present=False)
check("no connection: error and no request", raw.startswith("ERROR: ") and not SENT)
store.connect()
check("readiness check passes when connected", TOOLS["tts_cart"]["check_fn"]() is None)


async def scan(text):
    return await plugin._scan_address(text)


store.connect()
found = asyncio.run(scan("Lê Văn Tư 0912345678, 8 Lý Tự Trọng, P. Bến Nghé, Q.1, TPHCM"))
check("address with prefixes is certain",
      found.get("tinh") == "TP Hồ Chí Minh" and found.get("quan") == "Q. 1"
      and found.get("phuong") == "Phường Bến Nghé" and found.get("chac_chan") is True, found)
found = asyncio.run(scan("nhà 3 quận 12 tp hcm"))
check("q 12 is not read as q 1", found.get("quan") == "Q. 12", found)
found = asyncio.run(scan("15 Trần Phú, Hoàn Kiếm, Hà Nội"))
check("street name is not taken as the ward",
      found.get("quan") == "Q. Hoàn Kiếm" and found.get("phuong") is None, found)
found = asyncio.run(scan("Tân Bình nhé"))
check("ambiguous bare district asks back",
      found.get("quan") is None and len(found.get("ung_vien_quan") or []) == 2, found)
found = asyncio.run(scan("Hải Châu, Đà Nẵng"))
check("words used for the district are not reused for the ward",
      found.get("quan") == "Q. Hải Châu", found)
checked = asyncio.run(plugin._verify_address("sài gòn", "q1", "ben thanh"))
check("aliases and shorthand verify",
      checked == {"ok": True, "tinh": "TP Hồ Chí Minh", "quan": "Q. 1",
                  "phuong": "Phường Bến Thành"}, checked)
checked = asyncio.run(plugin._verify_address("hcm", "Q9", ""))
check("unknown district asks back with the district list",
      checked.get("ok") is False and checked.get("can_hoi_lai") == "quận/huyện"
      and "Q. 1" in (checked.get("ung_vien_quan") or []), checked)

raw, out = call("tts_customer_write", {"name": "Lê Văn Tư", "phone": "0912345678",
                                       "address1": "1 A", "province": "hcm", "district": "Q1",
                                       "ward": "Bến Nghé"})
check("duplicate phone is not created",
      out and out["data"]["da_tao"] is False
      and ("POST", "/v2/order/api/customers.json") not in sent_paths(), raw[:200])
raw, out = call("tts_customer_write", {"name": "Phạm Thị Năm", "phone": "0987654321",
                                       "address1": "1 A", "province": "hcm", "district": "Q1",
                                       "ward": "Bến Nghé"})
posted = [b for m, p, _, b, _ in SENT if m == "POST" and p.endswith("/customers.json")]
check("new customer created", out and out["data"]["da_tao"] is True, raw[:200])
check("new customer body: city is province, province is district",
      posted and posted[0]["customer"]["addresses"][0]["city"] == "TP Hồ Chí Minh"
      and posted[0]["customer"]["addresses"][0]["province"] == "Q. 1"
      and posted[0]["customer"]["first_name"] == "Phạm" and posted[0]["customer"]["dropship"])

ORDER = {"shop_id": "S1", "customer_phone": "0912345678",
         "line_items": [{"product_id": "P1", "variant_id": "V1", "quantity": 2,
                         "dropship_selling_price": 90000}],
         "shipping_rate": {"service_name": "GHN - Nhanh", "total_price": 30000,
                           "service_code": "ghn"}}
raw, out = call("tts_create_order", ORDER)
preview = (out or {}).get("data") or {}
check("first call is only a preview", preview.get("da_thuc_thi") is False
      and ("POST", "/v2/order/api/orders.json") not in sent_paths(), raw[:200])
first = (preview.get("cac_don") or [{}])[0]
check("preview has the numbers to read back",
      first.get("tien_hang") == "180,000" and first.get("phi_ship") == "30,000"
      and first.get("khach_tra_uoc_tinh") == "210,000" and first.get("lai_uoc_tinh") == "80,000"
      and first.get("nguoi_nhan") == "Lê Văn Tư", first)
raw, out = call("tts_create_order", dict(ORDER, confirm=True))
bodies = [b for m, p, _, b, _ in SENT if m == "POST" and p == "/v2/order/api/orders.json"]
order = bodies[0]["order"] if bodies else {}
check("confirm creates exactly one order", len(bodies) == 1 and out
      and out["data"]["thanh_cong"] == 1 and out["data"]["chi_tiet"][0]["ma_don"] == "#DS501",
      raw[:300])
check("order body in the web app's shape",
      order.get("payment_method") == "cod" and order.get("cart_token") == "CART-1"
      and order.get("customer") == {"id": "C1"} and order["shipping_lines"][0]["code"] == "ghn"
      and order["line_items"][0]["dropship"] is True and order.get("dropship") is True)
raw, out = call("tts_create_order", dict(ORDER, confirm=True))
check("an identical order right after is refused",
      out and out["data"]["that_bai"] == 1 and not any(
          p == "/v2/order/api/orders.json" for _, p, *_ in SENT), raw[:300])
raw, out = call("tts_create_order", dict(ORDER, line_items=[{"product_id": "P1",
                                                             "variant_id": "V1",
                                                             "dropship_selling_price": 1}]))
check("selling below cost is refused", raw.startswith("ERROR: "))

raw, out = call("tts_cancel_order", {"order_id": "501", "reason": "khách đổi ý"})
check("cancel preview sends nothing", out and out["data"]["da_thuc_thi"] is False and not SENT)
raw, out = call("tts_cancel_order", {"order_id": "501", "reason": "khách đổi ý", "confirm": True})
check("cancel with confirm posts the cancellation",
      ("POST", "/v2/order/api/orders/501/confirmed_cancelled.json") in sent_paths())
raw, out = call("tts_order_action", {"action": "ticket", "order_id": "501",
                                     "description": "hàng vỡ", "confirm": True})
check("complaint goes as multipart text fields",
      SENT and SENT[-1][4] == {"order_id": (None, "501"), "type": (None, "other"),
                               "description": (None, "hàng vỡ")})
raw, out = call("tts_listing_delete", {"post_id": "9"})
check("listing delete preview sends nothing", out and not SENT)

QUEUE[:] = [503, 503]
raw, out = call("tts_orders", {"action": "get", "order_id": "1"})
check("reads are retried after 5xx", out is not None and len(SENT) == 3, len(SENT))
QUEUE[:] = [503]
raw, out = call("tts_supplier_follow", {"shop_id": "S1"})
check("writes are not retried after 5xx", raw.startswith("ERROR: ") and len(SENT) == 1)
QUEUE[:] = [TimeoutError("read")]
raw, out = call("tts_supplier_follow", {"shop_id": "S1"})
check("a write cut off mid-flight is not resent", raw.startswith("ERROR: ") and len(SENT) == 1)
QUEUE[:] = [ConnectError("refused")]
raw, out = call("tts_supplier_follow", {"shop_id": "S1"})
check("a write that never connected may go again", out is not None and len(SENT) == 2)
QUEUE[:] = [429]
raw, out = call("tts_supplier_follow", {"shop_id": "S1"})
check("a write refused with 429 is retried", out is not None and len(SENT) == 2)
QUEUE[:] = []

QUEUE[:] = [401]
raw, out = call("tts_orders", {"action": "get", "order_id": "1"})
check("401 renews the token and resends", out is not None
      and ("GET", "/v1/user/api/token/refresh") in sent_paths(), sent_paths())
check("renewed tokens are saved to the connection",
      store.updates and store.updates[0]["fields"].get("refresh_token") == "refresh-2"
      and store.updates[0]["fields"]["access_token"].count(".") == 2)
raw, out = call("tts_cart", token_left=3600)
check("token near expiry renews before the call",
      sent_paths()[0] == ("GET", "/v1/user/api/token/refresh") and out is not None)
raw, out = call("tts_cart", token_left=3600, refresh="")
check("near expiry without refresh token still works, with a warning",
      out is not None and bool(out.get("canh_bao")))
raw, out = call("tts_cart", token_left=-7200, refresh="")
check("expired token without refresh token stops", raw.startswith("ERROR: ") and not SENT)
raw, out = call("tts_cart", token_left=-7200, refresh=make_jwt(int(time.time()) - 60))
check("an expired refresh token is not sent", raw.startswith("ERROR: ") and not SENT)

raw, out = call("tts_graphql", {"action": "set", "operation": "ProductById",
                                "doc": "query ProductById($id: String!) { product(id: $id) { id } }"})
check("graphql override saved", out and out["data"]["da_luu"] == "ProductById")
merged = plugin._ops(ctx)
check("override applies on top of the bundled document",
      merged["ProductById"]["doc"].endswith("{ id } }")
      and merged["ProductById"]["root"] == "product")
(ctx.data_dir / "graphql.json").write_text(json.dumps(
    {"ProductById": {"doc": "query Old { product { id } }", "_ban": "0.9"}}), encoding="utf-8")
skipped = []
merged = plugin._ops(ctx, skipped)
check("override from an older revision is ignored", skipped == ["ProductById"]
      and "Old" not in merged["ProductById"]["doc"])
raw, out = call("tts_graphql", {"action": "reset"})
check("reset removes the override", not (ctx.data_dir / "graphql.json").exists())

raw, out = call("tts_products", {"keyword": "váy xanh", "limit": 999})
gql = [b for m, p, _, b, _ in SENT if p == "/graphql"]
check("product search goes through GraphQL with an encoded, clamped query",
      gql and gql[0]["operationName"] == "searchProductsQuery"
      and "keyword=v%C3%A1y%20xanh" in gql[0]["variables"]["query"]
      and "limit=100" in gql[0]["variables"]["query"]
      and "filter_only_dropship=true" in gql[0]["variables"]["query"])
check("GraphQL calls do not carry the REST dropship flag", SENT and SENT[0][2] == {})

# ---------------------------------------------------------------------------
# 6. Order safety. Every case starts from a clean machine and a clean marketplace.
# ---------------------------------------------------------------------------
ORDERS = "/v2/order/api/orders.json"


class Clock:
    """Stands in for the plugin's `time` module, so a case can jump ahead."""
    monotonic = staticmethod(time.monotonic)
    sleep = staticmethod(time.sleep)

    def __init__(self):
        self.ahead = 0.0

    def time(self):
        return time.time() + self.ahead


class ReadTimeout(Exception):
    pass


clock = Clock()


def restart():
    """Import the plugin again: everything it kept in memory is gone, its files stay."""
    global plugin, ctx, TOOLS
    plugin, ctx, TOOLS = start_plugin()
    plugin.time = clock


def reset(**connect):
    shutil.rmtree(ctx.data_dir, ignore_errors=True)
    restart()
    clock.ahead = 0.0
    QUEUE.clear()
    SITE.clear()
    SITE.update(orders=[], made=[], profile={"id": 77, "shop_name": "Shop A"}, next=501,
                on_order=accept)
    store.connect(**connect)
    SENT.clear()
    AUTH.clear()


def accept(order, listed=True, answer=True):
    """The marketplace takes the order. listed: it shows up in the order list at once."""
    number, SITE["next"] = SITE["next"], SITE["next"] + 1
    row = {"id": number, "name": f"#DS{number}", "shop_id": order["shop_id"],
           "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(clock.time())),
           "source_identifier": order.get("source_identifier") or "",
           "customer": ({"id": order["customer"]["id"], "phone": "0912345678"}
                        if order.get("customer") else None),
           "line_items": [{"variant_id": ln["variant_id"], "quantity": ln["quantity"]}
                          for ln in order["line_items"]]}
    SITE["made"].append(row)
    if listed:
        SITE["orders"].insert(0, row)
    if not answer:
        raise ReadTimeout("read timed out")
    return Reply(200, {"order": {"id": number, "name": f"#DS{number}"}})


def lost_answer(order):
    return accept(order, answer=False)


def run(tool, args=None):
    """(raw reply, parsed reply or {}, number of order requests sent by this call)."""
    before = len(SENT)
    raw = asyncio.run(TOOLS[tool]["handler"](copy.deepcopy(args or {}), ctx))
    body = {} if raw.startswith("ERROR: ") else json.loads(raw)
    return raw, body, sum(1 for m, p, *_ in SENT[before:] if m == "POST" and p == ORDERS)


def approve(args, **more):
    """Preview, then confirm exactly that. Returns what `run` returns for the second call."""
    _, body, _ = run("tts_create_order", args)
    token = (body.get("data") or {}).get("preview_token")
    return run("tts_create_order",
               {**args, "confirm": True, **({"preview_token": token} if token else {}), **more})


def writes():
    """Requests sent so far that change something on the marketplace."""
    quiet = ("/graphql", "/v2/order/api/shipping_rates.json", "/v2/order/api/address_parse.json")
    return [(m, p) for m, p, *_ in SENT if m != "GET" and p not in quiet]


def rows_of(body):
    return (body.get("data") or {}).get("chi_tiet") or [{}]


def case(name):
    def wrap(fn):
        reset()
        try:
            fn(lambda label, cond, detail="": check(f"{name}: {label}", cond, detail))
        except Exception as exc:  # an older pack may lack what the case relies on
            check(f"{name}: runs to the end", False, f"{type(exc).__name__}: {exc}")
        return fn
    return wrap


CODED = {"shop_id": "S1", "marketplace": "TikTok Shop", "source_identifier": "TT-1",
         "line_items": ORDER["line_items"]}
WRITES = {
    "tts_cart_update": {"items": [{"variant_id": "V1", "quantity": 1,
                                   "dropship_selling_price": 90000}]},
    "tts_customer_write": {"name": "Phạm Thị Năm", "phone": "0987654321", "address1": "1 A",
                           "province": "hcm", "district": "Q1", "ward": "Bến Nghé"},
    "tts_listing_write": {"product_id": "P1", "post": {"title": "x"}},
    "tts_wishlist_write": {"product_id": "P1"},
    "tts_supplier_follow": {"shop_id": "S1"},
}
MONEY = {
    "tts_cancel_order": {"order_id": "501", "reason": "khách đổi ý", "confirm": True},
    "tts_order_action": {"action": "rate", "order_id": "501", "confirm": True},
    "tts_listing_delete": {"post_id": "9", "confirm": True},
}


# --- A. the connection's own permission ---
@case("A readonly connection")
def _(ok):
    store.rows[0]["perm"] = "readonly"
    for tool, args in {**WRITES, **MONEY}.items():
        SENT.clear()
        raw, _, _ = run(tool, args)
        ok(f"{tool} is refused", raw.startswith("ERROR: ") and not writes(), (raw[:80], writes()))
    raw, _, posts = approve(ORDER)
    ok("no order is created", raw.startswith("ERROR: ") and not posts, raw[:120])
    ok("the refusal says what to change and where",
       all(w in raw for w in ("Kết nối", "TTS Dropship", "Sửa quyền", "Được làm hết", "Chỉ xem")),
       raw[:200])
    raw, body, _ = run("tts_orders", {"action": "list"})
    ok("reading still works", body.get("ok") is True, raw[:120])
    raw, body, _ = run("tts_customers", {"action": "parse_address", "address": "Q1 hcm"})
    ok("reading an address still works", body.get("ok") is True
       and isinstance(body["data"]["san_tach_duoc"], dict), raw[:200])
    ok("the graphql documents can be shown", run("tts_graphql")[1].get("ok") is True)


@case("A middle connection")
def _(ok):
    store.rows[0]["perm"] = "safe"
    for tool, args in WRITES.items():
        SENT.clear()
        raw, body, _ = run(tool, args)
        ok(f"{tool} works", body.get("ok") is True and writes(), raw[:120])
    SENT.clear()
    for tool, args in MONEY.items():
        raw, _, _ = run(tool, args)
        ok(f"{tool} is refused", raw.startswith("ERROR: ") and not writes(), raw[:80])
    raw, _, posts = approve(ORDER)
    ok("no order is created", raw.startswith("ERROR: ") and not posts, raw[:120])


@case("A missing or unknown permission")
def _(ok):
    for perm in (None, "", "admin", "FULL", 2, ["full"]):
        reset()
        store.rows[0]["perm"] = perm
        raw, _, posts = approve(ORDER)
        ok(f"{perm!r} counts as readonly", raw.startswith("ERROR: ") and not posts, raw[:80])
    reset()
    del store.rows[0]["perm"]
    ok("no permission field counts as readonly", not approve(ORDER)[2])


@case("A permission lowered between the check and the request")
def _(ok):
    run("tts_create_order", ORDER)
    real, asked = plugin._run_query, []

    async def lower(*args):
        asked.append(1)
        store.rows[0]["perm"] = "readonly"
        return await real(*args)

    plugin._run_query = lower
    raw, _, posts = run("tts_create_order", dict(ORDER, confirm=True))
    ok("the order is not sent", asked and not posts, raw[:120])


@case("A through NAOTA's own dispatcher")
def _(ok):
    def go(args, mode="full"):
        SENT.clear()
        tool = plugins_host._make_call(TOOLS["tts_create_order"], ctx, mode)
        return asyncio.run(tool(copy.deepcopy(args))), writes()
    store.rows[0]["perm"] = "readonly"
    out, sent = go(dict(ORDER, confirm=True))
    ok("full chat, readonly connection", out.startswith("ERROR: ") and not sent, out[:100])
    store.rows[0]["perm"] = "full"
    out, sent = go(dict(ORDER, confirm=True), "auto")
    ok("auto chat, full connection", out.startswith("ERROR: ") and not sent, out[:100])
    go(ORDER)
    out, sent = go(dict(ORDER, confirm=True))
    ok("full chat, full connection", ("POST", ORDERS) in sent, out[:100])


@case("A no other road to an order")
def _(ok):
    mutation = "mutation OrderListQuery { createOrder(id: 1) { id } }"
    for doc in (mutation, "query A { a } " + mutation, "# query\n" + mutation,
                'query A { a(x: "}") } ' + mutation, "subscription S { orders }"):
        raw, _, _ = run("tts_graphql", {"action": "set", "operation": "OrderListQuery",
                                        "doc": doc})
        ok(f"cannot store {doc[:22]!r}", raw.startswith("ERROR: "), raw[:80])
    # A document already on disk (written by hand or by an older pack) is not trusted either.
    (ctx.data_dir / "graphql.json").write_text(json.dumps({"OrderListQuery": {
        "doc": mutation, "revision": plugin._bundled_ops()["revision"]}}), encoding="utf-8")
    SENT.clear()
    run("tts_orders", {"action": "list"})
    ok("a stored mutation is not sent",
       not any("mutation" in str(b) for _, _, _, b, _ in SENT), SENT)
    store.rows[0]["perm"] = "safe"
    for verb, path in (("POST", ORDERS), ("post", "v2/order/api/orders.json"),
                       ("PUT", "/v2/order/api/orders/9.json"), ("POST", "/v1/review/ratings"),
                       ("POST", "/v2/order/api/orders-tickets.json"),
                       ("DELETE", "/v2/order/api/product-posts/9.json"),
                       ("POST", "/v2/order/api/carts/../orders.json"),
                       ("POST", "/v2/order/api//orders.json"),
                       ("POST", "/v2/order/api/%6frders.json")):
        SENT.clear()
        _, problem = asyncio.run(plugin._call(verb, path, body={"order": {}}))
        ok(f"{verb} {path} is refused", problem and not SENT, problem)


# --- B. background runs ---
@case("B origin of the call")
def _(ok):
    make = turn_context.make
    turns = {
        "loop": make("loop"), "reminder": make("reminder", job="rem:1"),
        "kanban": make("kanban", job="kanban:1"), "webhook": make("background"),
        "team": make("team"), "assistant pulse": make("pulse", job="pulse:1"),
        "owner turn reused by a team step": make("dashboard", la_chu=True, job="team:1"),
        "no turn at all": None,
    }
    for name, turn in turns.items():
        reset()
        run("tts_create_order", ORDER)
        token = turn_context.bind(turn)
        try:
            raw, _, posts = run("tts_create_order", dict(ORDER, confirm=True))
            ok(f"{name}: no order", raw.startswith("ERROR: ") and not posts, raw[:100])
            SENT.clear()
            raw, _, _ = run("tts_cancel_order", MONEY["tts_cancel_order"])
            ok(f"{name}: no cancellation", raw.startswith("ERROR: ") and not writes(), raw[:100])
            raw, body, _ = run("tts_orders", {"action": "list"})
            ok(f"{name}: reading works", body.get("ok") is True, raw[:100])
        finally:
            turn_context.reset(token)
    for name, turn in {"dashboard": make("dashboard", la_chu=True),
                       "owner on Telegram": make("telegram", "9", la_chu=True)}.items():
        reset()
        token = turn_context.bind(turn)
        try:
            ok(f"{name}: orders work", approve(ORDER)[2] == 1)
        finally:
            turn_context.reset(token)


# --- C. unknown outcomes ---
def answers(status, data):
    return lambda order: Reply(status, data)


def raises(exc):
    def outcome(order):
        raise exc
    return outcome


class Garbage(Reply):
    def json(self):
        raise ValueError("not JSON")


def unknown_outcome(ok, outcome):
    SITE["on_order"] = outcome
    raw, body, posts = approve(ORDER)
    ok("one request, no blind retry", posts == 1, posts)
    ok("reported as not done, order may exist", body.get("ok") is False
       and rows_of(body)[0].get("ok") is False and "CÓ THỂ ĐÃ CÓ" in rows_of(body)[0]["loi"],
       raw[:300])
    SITE["on_order"] = accept
    raw, body, posts = approve(ORDER)
    ok("a repeat is not sent", not posts, raw[:200])


for title, outcome in {
    "read timeout": raises(ReadTimeout("read")),
    "dropped connection": raises(type("RemoteProtocolError", (Exception,), {})("gone")),
    "HTTP 500": answers(500, {}), "HTTP 502": answers(502, {}), "HTTP 504": answers(504, {}),
    "HTTP 408": answers(408, {}), "HTTP 409": answers(409, {}),
    "a redirect": answers(307, {}),
    "a page instead of JSON": lambda order: Garbage(200, {}),
    "a 200 without an order": answers(200, {"message": "ok"}),
    "an order without a code": answers(200, {"order": {"status": "new"}}),
    "a 200 that says 401": answers(200, {"errors": [{"message": "401"}]}),
}.items():
    case(f"C {title}")(lambda ok, outcome=outcome: unknown_outcome(ok, outcome))


@case("C repeat finds the order on the marketplace")
def _(ok):
    SITE["on_order"] = lost_answer
    approve(ORDER)
    SITE["on_order"] = accept
    raw, body, posts = approve(ORDER)
    row = rows_of(body)[0]
    ok("the found order is reported", not posts and row.get("tim_thay_tren_san") is True
       and row.get("ma_don") == "#DS501", raw[:300])
    raw, body, posts = approve(ORDER)
    ok("after that it counts as made", not posts and "#DS501" in raw, raw[:200])
    ok("the marketplace has one order", len(SITE["made"]) == 1)


@case("C the order appears late in the list")
def _(ok):
    SITE["on_order"] = lambda order: accept(order, listed=False, answer=False)
    approve(ORDER)
    SITE["on_order"] = accept
    raw, _, posts = approve(ORDER, create_again_after_check=True)
    ok("an empty list right away is no proof", not posts, raw[:200])
    clock.ahead = 16 * 60
    raw, body, posts = approve(ORDER)
    ok("after the wait it still asks the person", not posts
       and "create_again_after_check" in rows_of(body)[0].get("loi", ""), raw[:300])
    raw, _, posts = approve(ORDER, create_again_after_check="true")
    ok("the text 'true' is not the person's word", not posts, raw[:200])
    raw, _, posts = approve(ORDER, allow_repeat=True)
    ok("allow_repeat does not open it", not posts, raw[:200])
    SITE["orders"].insert(0, SITE["made"][0])
    raw, body, posts = approve(ORDER, create_again_after_check=True)
    ok("the fresh look finds it even with the argument", not posts
       and rows_of(body)[0].get("ma_don") == "#DS501", raw[:300])


@case("C a new attempt after waiting")
def _(ok):
    SITE["on_order"] = raises(ReadTimeout("lost before the server"))
    approve(ORDER)
    SITE["on_order"] = accept
    clock.ahead = 16 * 60
    SITE["orders"] = "broken"
    raw, _, posts = approve(ORDER, create_again_after_check=True)
    ok("needs a readable order list", not posts, raw[:200])
    SITE["orders"] = []
    raw, _, posts = run("tts_create_order", dict(ORDER, confirm=True, preview_token="0" * 16,
                                                 create_again_after_check=True))
    ok("needs its own preview", not posts, raw[:200])
    raw = run("tts_create_order", ORDER)[0]
    ok("the preview warns about the first sending", "KHÔNG RÕ" in raw, raw[:200])
    raw, body, posts = approve(ORDER, create_again_after_check=True)
    ok("then one new order goes out", posts == 1 and body.get("ok") is True, raw[:300])
    raw, _, posts = approve(ORDER, create_again_after_check=True)
    ok("and only one", not posts, raw[:200])


@case("C similar orders in the list")
def _(ok):
    def stamp(moment):
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(moment))
    base = {"id": 900, "name": "#DS900", "shop_id": "S1", "customer": {"id": "C1"},
            "created_at": stamp(time.time()), "line_items": [{"variant_id": "V1", "quantity": 2}]}
    SITE["on_order"] = raises(ReadTimeout("x"))
    approve(ORDER)
    SITE.update(on_order=accept, orders=[
        dict(base, line_items=[{"variant_id": "V1", "quantity": 5}]),
        dict(base, id=901, customer={"id": "C9"}), dict(base, id=902, shop_id="S2"),
        dict(base, id=903, created_at="2020-01-01T00:00:00Z")])
    raw, body, posts = approve(ORDER)
    ok("other orders are not taken for ours", not posts and "chưa kết luận" in raw, raw[:300])
    clock.ahead = 16 * 60
    SITE["orders"] = [{k: v for k, v in base.items() if k != "line_items"}]
    raw, body, posts = approve(ORDER, create_again_after_check=True)
    ok("an unclear match stops", not posts and rows_of(body)[0].get("co_the_la"), raw[:300])
    # 700 newer orders of other customers: the list cannot be read back to the sending time.
    SITE["orders"] = [dict(base, id=5000 + i, created_at=stamp(clock.time()),
                           customer={"id": "C9"}) for i in range(700)]
    raw, body, posts = approve(ORDER, create_again_after_check=True)
    ok("a list that is too long proves nothing", not posts and body.get("ok") is False, raw[:200])


@case("C restart")
def _(ok):
    SITE["on_order"] = lambda order: accept(order, listed=False, answer=False)
    approve(ORDER)
    restart()
    SITE["on_order"] = accept
    raw, _, posts = approve(ORDER)
    ok("an unknown order is still blocked", not posts, raw[:200])


@case("C server killed while sending")
def _(ok):
    class Killed(BaseException):
        pass
    SITE["on_order"] = raises(Killed())
    try:
        approve(ORDER)
    except Killed:
        pass
    ok("the record was on disk before the request",
       len(list((ctx.data_dir / "orders").glob("*.json"))) == 1)
    restart()
    SITE["on_order"] = accept
    raw, _, posts = approve(ORDER)
    ok("the order is not sent again", not posts, raw[:200])


@case("C damaged record")
def _(ok):
    approve(ORDER)
    SITE["orders"] = []
    for path in (ctx.data_dir / "orders").glob("*.json"):
        path.write_text("", encoding="utf-8")
    clock.ahead = 3600
    raw, _, posts = approve(ORDER)
    ok("an empty record counts as unknown", not posts, raw[:200])


@case("C restart after success")
def _(ok):
    ok("made once", approve(ORDER)[2] == 1)
    restart()
    raw, _, posts = approve(ORDER)
    ok("the same order is still refused", not posts and "#DS501" in raw, raw[:200])


@case("C no record, no order")
def _(ok):
    run("tts_create_order", ORDER)

    def full(*_):
        raise OSError("disk full")
    plugin._write_new = full
    raw, _, posts = run("tts_create_order", dict(ORDER, confirm=True))
    ok("a full disk stops the order", not posts, raw[:200])


@case("C clear refusals")
def _(ok):
    for status in (400, 422, 403, 429):
        SITE["on_order"] = answers(status, {"message": "no"})
        raw, body, posts = approve(ORDER)
        ok(f"HTTP {status}: one request, reported as failed", posts == 1
           and body.get("ok") is False and "CÓ THỂ ĐÃ CÓ" not in raw, (posts, raw[:200]))
    SITE["on_order"] = raises(ConnectError("refused"))
    raw, body, posts = approve(ORDER)
    ok("no connection: tried once", posts == 1 and body.get("ok") is False, posts)
    SITE["on_order"] = accept
    ok("the order may go afterwards", approve(ORDER)[2] == 1)


@case("C expired token while creating")
def _(ok):
    def first_401(order):
        SITE["on_order"] = accept
        return Reply(401, {})
    SITE["on_order"] = first_401
    raw, body, posts = approve(ORDER)
    ok("401 renews and sends again", posts == 2 and body.get("ok") is True, raw[:200])
    ok("one order exists", len(SITE["made"]) == 1)
    raw, _, posts = approve(ORDER)
    ok("a renewed token is still the same account", not posts, raw[:200])


@case("C two calls at the same time")
def _(ok):
    async def slow(order):
        await real_sleep(0.05)
        return accept(order)

    async def both(more):
        handler = TOOLS["tts_create_order"]["handler"]
        args = dict(ORDER, confirm=True, **more)
        return await asyncio.gather(handler(dict(args), ctx), handler(dict(args), ctx))

    for title, more in (("plain", {}), ("with allow_repeat", {"allow_repeat": True})):
        reset()
        SITE["on_order"] = slow
        run("tts_create_order", ORDER)
        asyncio.run(both(more))
        ok(f"{title}: one order", len(SITE["made"]) == 1, len(SITE["made"]))


@case("C two servers on one data folder")
def _(ok):
    def slow(order):
        time.sleep(0.2)
        return accept(order)
    SITE["on_order"] = slow
    tokens = [run("tts_create_order", ORDER)[1]["data"].get("preview_token") for _ in range(2)]
    sides = [start_plugin(), start_plugin()]
    gate = threading.Barrier(2)

    def go(side, token):
        turn_context.bind(turn_context.make("dashboard", la_chu=True))
        args = dict(ORDER, confirm=True, **({"preview_token": token} if token else {}))
        gate.wait()
        asyncio.run(side[2]["tts_create_order"]["handler"](args, side[1]))
    pair = [threading.Thread(target=go, args=both) for both in zip(sides, tokens)]
    for thread in pair:
        thread.start()
    for thread in pair:
        thread.join()
    ok("one order", len(SITE["made"]) == 1, len(SITE["made"]))


@case("C several processes claim one record")
def _(ok):
    target = ctx.data_dir / "claim.json"
    code = ("import sys, importlib.util as u, pathlib\n"
            "s = u.spec_from_file_location('p', sys.argv[1]); m = u.module_from_spec(s)\n"
            "s.loader.exec_module(m); print(m._write_new(pathlib.Path(sys.argv[2]), {'a': 1}))")
    runs = [subprocess.Popen([sys.executable, "-c", code, str(PLUGIN_DIR / "plugin.py"),
                              str(target)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             text=True) for _ in range(5)]
    wins = sorted(proc.communicate()[0].strip() for proc in runs)
    ok("exactly one wins", wins == ["False"] * 4 + ["True"], wins)


@case("C several shops in one go")
def _(ok):
    SITE["on_order"] = raises(ReadTimeout("x"))
    raw, body, posts = approve({"orders": [CODED, dict(CODED, source_identifier="TT-2")]})
    ok("stops after an unknown outcome", posts == 1 and body["data"]["that_bai"] == 2, raw[:300])
    reset()
    raw, body, posts = approve({"orders": [CODED, CODED]})
    ok("the same order twice in one list is refused", not posts, raw[:200])


# --- D. confirm and the preview rule ---
@case("D confirm must be true")
def _(ok):
    for value in ("true", "false", "True", "yes", 1, 1.0, [True], {"a": 1}):
        reset()
        run("tts_create_order", ORDER)
        raw, body, posts = run("tts_create_order", dict(ORDER, confirm=value))
        ok(f"create, confirm={value!r}", not posts, raw[:100])
        for tool, args in MONEY.items():
            SENT.clear()
            run(tool, dict(args, confirm=value))
            ok(f"{tool}, confirm={value!r}", not writes(), writes())
    raw, _, _ = run("tts_create_order", dict(ORDER, dropshipper_pays_shipping="false"))
    ok("who pays shipping is not guessed from text", raw.startswith("ERROR: "), raw[:100])


@case("D no order without a preview")
def _(ok):
    raw, _, posts = run("tts_create_order", dict(ORDER, confirm=True))
    ok("first call with confirm=true", raw.startswith("ERROR: ") and not posts, raw[:200])


@case("D an old preview")
def _(ok):
    run("tts_create_order", ORDER)
    clock.ahead = 31 * 60
    raw, _, posts = run("tts_create_order", dict(ORDER, confirm=True))
    ok("does not count", not posts, raw[:200])


@case("D any change needs a new preview")
def _(ok):
    line = ORDER["line_items"][0]
    changes = {
        "quantity": {"line_items": [dict(line, quantity=3)]},
        "price": {"line_items": [dict(line, dropship_selling_price=95000)]},
        "recipient": {"recipient_name": "Người Khác"},
        "shipping fee": {"shipping_rate": dict(ORDER["shipping_rate"], total_price=45000)},
        "who pays shipping": {"dropshipper_pays_shipping": True},
        "payment": {"payment_method": "bank"},
        "note": {"note": "giao giờ hành chính"},
    }
    for title, change in changes.items():
        for with_token in (False, True):
            reset()
            token = run("tts_create_order", ORDER)[1]["data"].get("preview_token")
            extra = {"preview_token": token} if with_token else {}
            raw, _, posts = run("tts_create_order", {**ORDER, **change, "confirm": True, **extra})
            ok(f"{title}{' with the old token' if extra else ''}", not posts, raw[:150])
    ok("the refusal names the part that changed", "ghi chú" in raw, raw[:200])
    for title, spot, name, value in (("cost at the marketplace", PRODUCT["variants"][0],
                                      "dropship_price", 60000),
                                     ("saved address", CUSTOMER["default_address"],
                                      "address1", "9 Khác")):
        reset()
        run("tts_create_order", ORDER)
        kept, spot[name] = spot[name], value
        try:
            raw, _, posts = run("tts_create_order", dict(ORDER, confirm=True))
        finally:
            spot[name] = kept
        ok(title, not posts, raw[:150])


@case("D a preview confirms once")
def _(ok):
    raw, body, posts = approve(ORDER)
    ok("goes out", posts == 1 and body["ok"] is True, raw[:200])
    raw, _, posts = run("tts_create_order", dict(ORDER, confirm=True, allow_repeat=True))
    ok("a second order needs a second preview", not posts, raw[:200])
    raw, _, posts = approve(ORDER, allow_repeat="true")
    ok("allow_repeat as text does not count", not posts, raw[:200])


@case("D allow_repeat")
def _(ok):
    approve(ORDER)
    raw, _, posts = approve(ORDER, allow_repeat=True)
    ok("works with its own preview", posts == 1, raw[:200])


# --- E. switching accounts ---
def become_b(same_row=True):
    """The owner replaces the connection's tokens, or the connection, by those of Shop B."""
    row = dict(store.rows[0], label="Shop B")
    if not same_row:
        row["id"] = "c2"
    store.rows = [row]
    secret = {"access_token": make_jwt(NOW + 9 * 86400) + "B", "refresh_token": ""}
    store.secrets = {row["id"]: secret}
    SITE["profile"] = {"id": 88, "shop_name": "Shop B"}
    return secret["access_token"]


@case("E account switch")
def _(ok):
    for same_row in (True, False):
        how = "new tokens in the same connection" if same_row else "another connection"
        reset(token_left=3600)
        run("tts_cart")          # renews A's token and keeps it
        run("tts_create_order", ORDER)
        become_b(same_row)
        raw, _, posts = run("tts_create_order", dict(ORDER, confirm=True))
        ok(f"{how}: A's preview does not confirm for B", not posts, raw[:200])
        reset(token_left=3600)
        run("tts_cart")
        token_b = become_b(same_row)
        AUTH.clear()
        raw, _, posts = approve(ORDER)
        ok(f"{how}: B's order goes with B's token", posts == 1 and set(AUTH) == {token_b},
           [t[-6:] for t in AUTH])


@case("E switch in the middle of a call")
def _(ok):
    run("tts_create_order", ORDER)
    real = plugin._build_order

    async def switch(*args):
        built = await real(*args)
        become_b()
        return built
    plugin._build_order = switch
    raw, _, posts = run("tts_create_order", dict(ORDER, confirm=True))
    ok("nothing is sent", not posts, raw[:200])


@case("E switch while the token is renewed")
def _(ok):
    reset(token_left=3600)
    client_get = FakeClient.get

    async def switch(self, url, params=None, headers=None):
        SITE["b"] = become_b()
        return await client_get(self, url, params, headers)
    FakeClient.get = switch
    try:
        run("tts_cart")
    finally:
        FakeClient.get = client_get
    ok("A's new token does not replace B's", store.secrets["c1"]["access_token"] == SITE["b"])


@case("E caches")
def _(ok):
    def lists():
        return len([p for _, p, *_ in SENT if p.endswith("locations.json")])
    for _ in range(2):
        asyncio.run(plugin._verify_address("hcm", "Q1", "Bến Nghé"))
    ok("the location list is kept", lists() == 1, lists())
    become_b()
    asyncio.run(plugin._verify_address("hcm", "Q1", "Bến Nghé"))
    ok("but not for another account", lists() == 2, lists())


@case("E unknown order and account")
def _(ok):
    SITE["on_order"] = raises(ReadTimeout("x"))
    approve(CODED)
    SITE["on_order"] = accept
    store.secrets["c1"]["access_token"] = make_jwt(NOW + 8 * 86400)
    raw, _, posts = approve(CODED)
    ok("new tokens of the same account keep the block", not posts, raw[:200])
    become_b()
    ok("another account has its own orders", approve(CODED)[2] == 1)


@case("E preview shows the account")
def _(ok):
    raw, body, _ = run("tts_create_order", ORDER)
    ok("connection and shop name", body["data"].get("tai_khoan") == "Shop (Shop A)", raw[:200])


# --- F. results, order codes, numbers, ids ---
@case("F order codes")
def _(ok):
    ok("first code", approve(CODED)[2] == 1)
    ok("another code with the same goods", approve(dict(CODED, source_identifier="TT-2"))[2] == 1)
    raw, _, posts = approve(CODED)
    ok("the same code again", not posts, raw[:200])
    bare = {k: v for k, v in CODED.items() if k != "source_identifier"}
    ok("without a code", approve(bare)[2] == 1)
    raw, _, posts = approve(bare)
    ok("without a code the guard stays", not posts, raw[:200])
    clock.ahead = 3 * 3600
    raw, _, posts = approve(CODED)
    ok("the same code hours later", not posts, raw[:200])


@case("F ok means created")
def _(ok):
    approve(ORDER)
    raw, body, _ = approve(ORDER)
    ok("a refused repeat is not ok", body.get("ok") is False, raw[:100])
    ok("result keys are kept", {"da_thuc_thi", "thanh_cong", "that_bai", "chi_tiet"}
       <= set(body["data"]), sorted(body["data"]))


@case("F quantity and price")
def _(ok):
    line = ORDER["line_items"][0]
    for value in (-3, 0, 1.5, "hai", "", True, "-2", [2], float("inf")):
        reset()
        raw, _, posts = approve(dict(ORDER, line_items=[dict(line, quantity=value)]))
        ok(f"quantity {value!r}", raw.startswith("ERROR: ") and not posts, raw[:120])
        reset()
        raw, _, posts = approve({"raw_body": {"shop_id": "S1",
                                              "line_items": [dict(line, quantity=value)]}})
        ok(f"raw_body quantity {value!r}", raw.startswith("ERROR: ") and not posts, raw[:120])
    for value in (float("nan"), float("inf"), "abc", True):
        reset()
        raw, _, posts = approve(dict(ORDER, line_items=[dict(line,
                                                             dropship_selling_price=value)]))
        ok(f"price {value!r}", raw.startswith("ERROR: ") and not posts, raw[:120])
    raw, _, _ = run("tts_cart_update", {"items": [{"variant_id": "V1", "quantity": -1,
                                                   "dropship_selling_price": 1}]})
    ok("negative cart quantity", raw.startswith("ERROR: "), raw[:100])
    ok("a number given as text still works",
       approve(dict(ORDER, line_items=[dict(line, quantity="2")]))[2] == 1)


@case("F ids in addresses")
def _(ok):
    shots = {
        "tts_wishlist_write": ({"action": "remove"}, ("product_id",)),
        "tts_wishlist": ({"action": "check"}, ("product_id",)),
        "tts_listings": ({}, ("product_id",)),
        "tts_products": ({"action": "collections"}, ("collection_id",)),
        "tts_suppliers": ({"action": "get"}, ("shop_id",)),
        "tts_supplier_follow": ({}, ("shop_id",)),
        "tts_listing_write": ({"action": "update", "post": {"a": 1}}, ("post_id",)),
        "tts_listing_delete": ({"confirm": True}, ("post_id",)),
        "tts_customer_write": ({"action": "set_default", "customer_id": "1", "address_id": "2"},
                               ("customer_id", "address_id")),
        "tts_orders": ({"action": "get"}, ("order_id",)),
        "tts_cancel_order": ({"reason": "x", "confirm": True}, ("order_id",)),
    }
    for tool, (base, names) in shots.items():
        for name in names:
            for value in ("../../../v2/order/api/orders/9", "9?x=1", "9#", "..", "%2e%2e", "a/b",
                          "9\\..\\8"):
                SENT.clear()
                raw, _, _ = run(tool, {**base, name: value})
                ok(f"{tool} {name}={value!r}", raw.startswith("ERROR: ") and not SENT,
                   (raw[:60], sent_paths()))
    ok("a normal id passes", run("tts_wishlist", {"action": "check",
                                                  "product_id": "65f-a_9"})[1].get("ok") is True)


# --- text shown to the owner ---
check("card says who must raise the permission",
      "Sửa quyền" in card["risk"] and "chưa từng đổi" in card["risk"])
check("card promise about background work matches the code",
      "không có người đang chat" in card["risk"])
reset()
SITE.clear()

raw, out = call("tts_health_check")
check("health check reports REST and GraphQL parts",
      out and set(out["data"]["rest"]) and set(out["data"]["graphql"]) == set(OPS), raw[:300])

# No em dash or en dash anywhere in the pack or its guide.
texts = [p for p in PACK.rglob("*") if p.is_file() and p.suffix in (".py", ".json", ".md",
                                                                       ".yaml")]
texts.append(STORE / "huong-dan" / "tts-dropship.md")
dashed = [p.name for p in texts if "\u2014" in p.read_text(encoding="utf-8")
          or "\u2013" in p.read_text(encoding="utf-8")]
check("no em dash or en dash in pack text", not dashed, dashed)

print()
if fails:
    print(f"{len(fails)} FAILED")
    sys.exit(1)
print("all passed")

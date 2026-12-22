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
     orders and cancellations, duplicate guards, retry rules for reads and writes, token renewal.
"""
import asyncio
import base64
import copy
import importlib.util
import json
import os
import sys
import tempfile
import time
import types
from pathlib import Path
from urllib.parse import urlsplit

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

STORE = Path(__file__).resolve().parents[2]
PACK = STORE / "packs" / "naota.tts-dropship"
PLUGIN_DIR = PACK / "plugins" / "tts-dropship"
ROOT = Path(os.environ.get("NAOTA_OS_DIR") or (STORE.parent / "naota")).resolve()
if not (ROOT / "server" / "plugins_host.py").is_file():
    raise SystemExit(f"NAOTA checkout not found at {ROOT} (set NAOTA_OS_DIR)")
os.environ["NAOTA_OS_DIR"] = str(ROOT)
os.environ.setdefault("NAOTA_STATE_DIR", tempfile.mkdtemp(prefix="naota-test-tts-"))
sys.path.insert(0, str(ROOT / "server"))

import plugins_host  # noqa: E402
import yaml  # noqa: E402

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
        self.secrets = {"c1": {"access_token": make_jwt(int(time.time()) + token_left)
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
        return self._answer(method, url, params, json, files)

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


asyncio.sleep = _instant   # back-off and pacing waits become no-ops

spec = importlib.util.spec_from_file_location("tts_dropship_plugin", PLUGIN_DIR / "plugin.py")
plugin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plugin)
plugin._GAP_SECONDS = 0

ctx = plugins_host.PluginContext("tts-dropship", "store", PLUGIN_DIR, None)
plugin.register(ctx)
TOOLS = {row["name"]: row for row in ctx._tools}


def call(tool, args=None, **connect):
    """Run one tool with a fresh connection; returns (raw reply, parsed JSON or None)."""
    store.connect(**connect)
    plugin._fresh.update(token="", at=0.0)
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
check("tool_meta covers exactly the registered tools", READ | WRITE | DANGER == set(TOOLS),
      (READ | WRITE | DANGER) ^ set(TOOLS))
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
                         "orders", "confirm", "allow_repeat", "raw_body"},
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

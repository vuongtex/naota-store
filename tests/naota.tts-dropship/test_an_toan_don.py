"""Money and key safety of the TTS Dropship pack. Nothing leaves this machine.

    NAOTA_OS_DIR=<naota checkout> python tests/naota.tts-dropship/test_an_toan_don.py

A small shop stands in for the marketplace. Each check asks one question: could the owner pay twice, be
told something untrue, or lose working keys?"""
import asyncio
import base64
import importlib.util
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
import types
from urllib.parse import parse_qs, urlsplit

HERE = pathlib.Path(__file__).resolve()
PACK = pathlib.Path(os.environ.get("NAOTA_TTS_PACK_DIR") or HERE.parents[2] / "packs" / "naota.tts-dropship")
PLUGIN = PACK / "plugins" / "tts-dropship"
CORE = pathlib.Path(os.environ.get("NAOTA_OS_DIR") or HERE.parents[2].parent / "naota").resolve()
os.environ.setdefault("NAOTA_STATE_DIR", tempfile.mkdtemp(prefix="an-toan-tts-"))
sys.path.insert(0, str(CORE / "server"))
import plugins_host  # noqa: E402
import turn_context  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
BORN = int(time.time())
bad = []


def hoi(question, fine, seen=""):
    print("dat " if fine else "HONG", question, "" if fine else f"=> {str(seen)[:400]}")
    if not fine:
        bad.append(question)


# --- keys and connection -------------------------------------------------------------------------------------
def key(name, days=5, who="u1"):
    parts = [{"alg": "HS256"}, {"exp": BORN + int(days * 86400), "user_id": who, "n": name}]
    return ".".join(base64.urlsafe_b64encode(json.dumps(p).encode()).decode().rstrip("=") for p in parts) + "." + name


class Connections(types.ModuleType):
    def __init__(self):
        super().__init__("mcp_store")
        self.level, self.keys, self.saved = "full", {}, []

    def list_connections(self):
        return [{"id": "k", "connector_id": "tts-dropship", "enabled": True, "is_default": True, "label": "Tiệm",
                 "perm": self.level}]

    def connection_secrets(self, _):
        return dict(self.keys)

    def update_connection(self, _, change):
        self.saved.append(change["fields"])
        self.keys.update(change["fields"])


conn = sys.modules["mcp_store"] = Connections()

# --- the shop --------------------------------------------------------------------------------------------------
NHA = {"id": "nha1", "customer_id": 41, "name": "Phúc", "phone": "0901112223", "address1": "7 Giếng", "ward": "Xã A",
       "province": "H. B", "city": "Tỉnh C"}
shop = types.SimpleNamespace()
wire = []           # (method, path, query, body)


def empty_shop():
    wire.clear()
    shop.orders, shop.made, shop.on = [], 0, {}   # on: path -> function(body) giving an answer
    shop.guest = {"id": 41, "name": "Phúc", "phone": "0901112223", "default_address": dict(NHA)}
    shop.cart = {"carts": {"token": "gio", "items": []}}
    shop.renewed = lambda: (200, {"data": {"access_token": key("moi"), "refresh_token": "lam-moi-hai"}})


class Answer:
    def __init__(self, status, body, headers=None):
        self.status_code, self.headers = status, headers or {}
        self.content = b"" if body is None else body if isinstance(body, bytes) else json.dumps(body).encode()
        self.text = self.content.decode()

    def json(self):
        return json.loads(self.content)


class ReadTimeout(Exception):
    pass


def take_order(order):
    shop.made += 1
    return Answer(200, {"order": {"id": 700 + shop.made, "name": f"#M{shop.made}"}})


def serve(method, path, query, body):
    if path in shop.on:
        given = shop.on[path](body)
        return given if isinstance(given, Answer) else Answer(*given)
    if path == ORDERS and method == "POST":
        return take_order(body["order"])
    if path == "/graphql":
        if body["operationName"] == "OrderListQuery":
            return Answer(200, {"data": {"orders": {"items": shop.orders, "extensions": {"totalItems": len(shop.orders)}}}})
        if body["operationName"] == "ProductById":
            return Answer(200, {"data": {"product": {"id": "am", "title": "Ấm", "shop_id": "gom", "variants": [
                {"id": "am-xanh", "title": "Xanh", "dropship_price": 200000, "market_price": 320000}]}}})
        return Answer(200, {"data": {"searchProducts": {"products": []}, "searchShops": {"shops": []}}})
    if path.endswith("customers/search.json"):
        return Answer(200, {"customers": [shop.guest]})
    if path.endswith("carts.json"):
        return Answer(200, shop.cart)
    if path.endswith("dropship-profile/me"):
        return Answer(200, {"data": {"profile": {"user_id": 9, "id": 1234, "full_name": "Gốm Mây"}}})
    return Answer(200, {"xong": path})


class Client:
    def __init__(self, **_):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return False

    async def request(self, method, url, params=None, json=None, files=None, headers=None):
        path = urlsplit(url).path
        wire.append((method, path, dict(params or {}), json, headers["authorization"]))
        return serve(method, path, params, json)

    async def get(self, url, params=None, headers=None):
        wire.append(("GET", "renew", dict(params or {}), None, ""))
        return Answer(*shop.renewed())


sys.modules["httpx"] = types.ModuleType("httpx")
sys.modules["httpx"].AsyncClient = Client
ORDERS = "/v2/order/api/orders.json"


# --- running the plugin --------------------------------------------------------------------------------------------
class Clock:
    ahead = 0
    monotonic, sleep = staticmethod(time.monotonic), staticmethod(time.sleep)

    @staticmethod
    def time():
        return time.time() + Clock.ahead


class Plugin:
    def __init__(self):
        spec = importlib.util.spec_from_file_location("tts_an_toan", PLUGIN / "plugin.py")
        self.code = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.code)
        self.code._GAP_SECONDS, self.code.time = 0, Clock
        self.ctx = plugins_host.PluginContext("tts-dropship", "store", PLUGIN, None)
        self.code.register(self.ctx)
        self.tools = {t["name"]: t["handler"] for t in self.ctx._tools}

    async def ask(self, tool, args):
        raw = await self.tools[tool](args, self.ctx)
        return raw if raw.startswith("ERROR: ") else json.loads(raw)


me = None


def start(keep_disk=False):
    global me
    me = Plugin()
    if not keep_disk:
        shutil.rmtree(me.ctx.data_dir, ignore_errors=True)
        empty_shop()
        Clock.ahead = 0
        conn.level, conn.saved = "full", []
        conn.keys = {"access_token": key("cu"), "refresh_token": "lam-moi-mot"}


def do(tool, **args):
    return asyncio.run(me.ask(tool, args))


def sent(path=ORDERS):
    return [w for w in wire if w[0] != "GET" and w[1] == path]


AM = {"product_id": "am", "variant_id": "am-xanh", "quantity": 1, "dropship_selling_price": 320000}
DON = {"shop_id": "gom", "customer_phone": "0901112223", "line_items": [AM],
       "shipping_rate": {"service_code": "s1", "service_name": "Xe - Thường", "total_price": 30000}}
SHOPEE = {"shop_id": "gom", "source_identifier": "SP9", "line_items": [AM]}


def token(don=DON):
    return do("tts_create_order", **don)["data"]["preview_token"]


def confirm(don=DON, **more):
    ticket = token(don)
    return do("tts_create_order", **don, confirm=True, preview_token=ticket, **more)


def lose(_):
    raise ReadTimeout


def lost_order():
    """An order whose answer never came, sixteen minutes ago."""
    shop.on[ORDERS] = lose
    confirm()
    del shop.on[ORDERS]
    Clock.ahead += 16 * 60
    wire.clear()


def files():
    return sorted((me.ctx.data_dir / "orders").glob("*.json"))


# --- worker: one of two real server processes -----------------------------------------------------------------------
turn_context.bind(turn_context.make("dashboard", chat_id="c", la_chu=True))
if sys.argv[1:2] == ["--worker"]:
    ticket, folder, ahead, extra = sys.argv[2], pathlib.Path(sys.argv[3]), float(sys.argv[4]), json.loads(sys.argv[5])
    empty_shop()
    conn.keys = {"access_token": key("cu"), "refresh_token": ""}
    start(keep_disk=True)
    Clock.ahead = ahead

    def note(order):
        (folder / f"don-{os.getpid()}").write_text("1")
        time.sleep(0.3)
        return take_order(order["order"])
    shop.on[ORDERS] = note
    (folder / f"san-{os.getpid()}").write_text("1")
    while len(list(folder.glob("san-*"))) < 2:
        time.sleep(0.005)
    do("tts_create_order", **DON, confirm=True, preview_token=ticket, **extra)
    raise SystemExit

# === 1. two at once ===================================================================================================
AGAIN = {"create_again_after_check": True}


async def together(tickets, **more):
    return await asyncio.gather(*[me.ask("tts_create_order", {**DON, "confirm": True, "preview_token": t, **more})
                                  for t in tickets])


for title, before, more in (("a new order", lambda: None, {}), ("a new order, allow_repeat", lambda: None, {"allow_repeat": True}),
                            ("a lost order, sent again", lost_order, AGAIN)):
    start()
    before()

    real_request = Client.request

    async def yielding(self, *a, **k):
        await asyncio.sleep(0.01)
        return await real_request(self, *a, **k)
    Client.request = yielding
    out = asyncio.run(together([token(), token(), token()], **more))
    Client.request = real_request
    hoi(f"three confirms at once, {title}: one request", len(sent()) == 1, (len(sent()), out))

for title, before, more in (("a new order", lambda: None, {}), ("a lost order, sent again", lost_order, AGAIN)):
    start()
    before()
    tickets, meet = [token(), token()], pathlib.Path(tempfile.mkdtemp(prefix="gap-"))
    pair = [subprocess.Popen([sys.executable, "-B", str(HERE), "--worker", t, str(meet), str(Clock.ahead), json.dumps(more)],
                             env={**os.environ, "PYTHONUTF8": "1"}, stderr=subprocess.PIPE) for t in tickets]
    errors = [p.communicate(timeout=60)[1].decode("utf-8", "replace") for p in pair]
    hoi(f"two server processes, {title}: at most one request, and it is written down",
        len(list(meet.glob("don-*"))) <= 1 and files() and [p.returncode for p in pair] == [0, 0],
        (list(meet.iterdir()), errors))

# A rival's file turns up around each look into the folder, just before or just after it.
real_iterdir = pathlib.Path.iterdir
for title, before, more in (("new", lambda: None, {}), ("lost", lost_order, AGAIN)):
    for when in ("before", "after"):
        for step in (1, 2):      # the rival takes the very next number, or the one after it
            look, looks = 0, 99
            while look < looks:
                look += 1
                start()
                before()
                ticket, count, planted = token(), [0], []
                name = me.code._cho["len_don"].so_don.content_name("gom", "41", [("am-xanh", 1)], "")
                taken = len(files())

                def spy(self):
                    rows = list(real_iterdir(self))
                    if self.name != "orders":
                        return iter(rows)
                    count[0] += 1
                    if count[0] == look:
                        rival = self / f"{name}-{taken + step:04d}.json"
                        if not rival.exists():
                            planted.append(rival)
                            rival.write_text(json.dumps({"state": "sending", "at": Clock.time()}), "utf-8")
                        if when == "before":
                            rows = list(real_iterdir(self))
                    return iter(rows)
                (me.ctx.data_dir / "orders").mkdir(parents=True, exist_ok=True)
                pathlib.Path.iterdir = spy
                try:
                    out = do("tts_create_order", **DON, confirm=True, preview_token=ticket, **more)
                finally:
                    pathlib.Path.iterdir = real_iterdir
                looks = min(looks, count[0]) if look > 1 else count[0]
                # After our last look the rival itself finds our file, so there we may go on.
                # If our file has that number already, there is no rival: only one can create it.
                if planted and not (when == "after" and look == count[0]):
                    hoi(f"rival file {when} look {look} ({title}, +{step}): nothing sent", not sent(), (count, out))

# === 2. an unknown order is never forgotten ==============================================================================
start()
lost_order()
ticket = token()


def full(*_):
    raise OSError("disk full")


real_new, me.code._write_new = me.code._write_new, full
out = do("tts_create_order", **DON, confirm=True, preview_token=ticket, **AGAIN)
me.code._write_new = real_new
hoi("full disk: nothing sent", not sent() and not out["ok"], out)
out = confirm()
hoi("full disk: the lost order still blocks", not sent() and out["data"]["chi_tiet"][0].get("chua_ro"), out)
for status in (400, 422, 429):
    shop.on[ORDERS] = lambda _, s=status: (s, {"message": "khong"})
    out = confirm(**AGAIN)
    hoi(f"HTTP {status} to the second sending: refused", len(sent()) == 1 and not out["ok"], out)
    del shop.on[ORDERS]
    wire.clear()
    out = confirm()
    hoi(f"HTTP {status}: the first one blocks as before", not sent() and out["data"]["chi_tiet"][0].get("chua_ro"), out)
ticket, real_claim = token(), me.code._cho["so_don"].Ledger.claim


def lowered(self, *a):
    got = real_claim(self, *a)
    conn.level = "safe"
    return got


me.code._cho["so_don"].Ledger.claim = lowered
do("tts_create_order", **DON, confirm=True, preview_token=ticket, **AGAIN)
me.code._cho["so_don"].Ledger.claim, conn.level = real_claim, "full"
out = confirm()
hoi("stopped after the claim: the first one blocks as before", not sent() and out["data"]["chi_tiet"][0].get("chua_ro"), out)
wire.clear()
out = confirm(**AGAIN)
hoi("and with the person's word one goes out", len(sent()) == 1 and out["ok"], out)
out = confirm(**AGAIN)
hoi("then it counts as made", len(sent()) == 1 and out["data"]["chi_tiet"][0].get("ma_don_cu") == "#M1", out)

start()
real_rewrite, me.code._cho["so_don"]._rewrite = me.code._cho["so_don"]._rewrite, full
shop.on[ORDERS] = lose
out = confirm()
hoi("full disk right after a lost answer: said so", out["data"]["chi_tiet"][0].get("chua_ro"), out)
me.code._cho["so_don"]._rewrite = real_rewrite
del shop.on[ORDERS]
wire.clear()
start(keep_disk=True)
confirm()
hoi("and it still blocks after a restart", not sent())
start()
me.code._cho["so_don"]._rewrite = full
out = confirm()
me.code._cho["so_don"]._rewrite = real_rewrite
hoi("made but not written down: still told as made, with a warning", out["ok"] and out["data"]["chi_tiet"][0].get("canh_bao"), out)
wire.clear()
confirm(allow_repeat=True)
hoi("and it still blocks", not sent())

# === 3. the same order, written another way ================================================================================
LINE = {"variant_id": "am-xanh", "quantity": 1, "product_id": "am", "dropship_selling_price": 320000}
HAND = {"customer.id": {"customer": {"id": 41}}, "address only": {"shipping_address": dict(NHA)},
        "phone only": {"shipping_address": {"phone": "+84 901 112 223", "name": "Phúc"}}}
for title, who in HAND.items():
    for state in ("made", "lost"):
        for first, second in ((DON, "raw"), ("raw", DON)):
            raw = {"raw_body": {"shop_id": "gom", "line_items": [LINE], **who}}
            start()
            if state == "lost":
                shop.on[ORDERS] = lose
            confirm(raw if first == "raw" else first)
            shop.on.clear()
            wire.clear()
            out = confirm(raw if second == "raw" else second)
            hoi(f"hand-made by {title}, {state}, {'fields first' if second == 'raw' else 'hand-made first'}: no second order",
                not sent() and not out["ok"], out)
start()
confirm(SHOPEE)
wire.clear()
out = confirm({"raw_body": {"shop_id": "gom", "line_items": [LINE], "customer": {"id": 41}, "source_identifier": "sp9"}})
hoi("same foreign code with a buyer written in: no second order", not sent(), out)
for title, person, don in (("a phone", "0901112223", DON), ("no buyer", "", {"raw_body": {
        "shop_id": "gom", "line_items": [LINE], "customer": {"id": 41}, "source_identifier": "SP9"}})):
    start()
    name = me.code._cho["so_don"].content_name("gom", person, [("am-xanh", 1)], "" if person else "SP9")
    me.code._write_new(me.ctx.data_dir / "orders" / f"{name}-0001.json", {"state": "unknown", "at": Clock.time()})
    out = confirm(don)
    hoi(f"a lost order of the earlier version kept under {title}: blocks", not sent() and not out["ok"], out)
# Records of the version customers run today: shop and code, but no `sale`.
BY_HAND = {"raw_body": {"shop_id": "gom", "line_items": [LINE], "customer": {"id": 41}, "source_identifier": "SP9"}}


def old_record(first, state, **change):
    """What that version left behind after sending `first`."""
    start()
    if state == "unknown":
        shop.on[ORDERS] = lose
    confirm(first)
    shop.on.clear()
    path = files()[0]
    record = {k: v for k, v in json.loads(path.read_text("utf-8")).items() if k != "sale"}
    path.write_text(json.dumps({**record, **change}), "utf-8")
    wire.clear()


OTHER_GOODS = {**SHOPEE, "line_items": [{**AM, "quantity": 3}]}
for way, first, second in (("by hand, then by fields", BY_HAND, SHOPEE), ("by fields, then by hand", SHOPEE, BY_HAND),
                           ("by hand, then other goods", BY_HAND, OTHER_GOODS)):
    old_record(first, "done")
    warned = do("tts_create_order", **second)["data"]["cac_don"][0].get("canh_bao")
    out = confirm(second)
    row = out["data"]["chi_tiet"][0]
    hoi(f"old record, done, {way}: stops, names the first order, warned in the preview",
        not sent() and not out["ok"] and row.get("ma_don_cu") == "#M1" and "#M1" in str(warned), out)
    if first is BY_HAND:
        hoi(f"old record, done, {way}: not called identical", "giống hệt" not in row["loi"], row)
    out = confirm(second, allow_repeat=True)
    hoi(f"old record, done, {way}: the person may go on", len(sent()) == 1 and out["ok"], out)
    old_record(first, "unknown")
    card = do("tts_create_order", **second)["data"]["cac_don"][0]
    out = confirm(second, allow_repeat=True)
    hoi(f"old record, unknown, {way}: blocks, allow_repeat does not open it", not sent() and card.get("DON_CHUA_RO")
        and out["data"]["chi_tiet"][0].get("chua_ro"), out)
    Clock.ahead += 16 * 60
    out = confirm(second)
    hoi(f"old record, unknown, {way}: later it still asks", not sent() and "create_again_after_check" in str(out), out)
    out = confirm(second, **AGAIN)
    hoi(f"old record, unknown, {way}: goes out on the person's word", len(sent()) == 1 and out["ok"], out)
for title, change, fine in (("another supplier", {"shop": "khac"}, True), ("another code", {"code": "sp8"}, True),
                            ("another seller", {"account": {"id": "77", "claims": {"user_id": "u7"}}}, True),
                            ("a seller nobody can name", {"account": {}}, False)):
    old_record(BY_HAND, "done", **change)
    out = confirm(SHOPEE)
    hoi(f"old record of {title}: {'no reason to stop' if fine else 'stops'}", len(sent()) == fine, out)
old_record(BY_HAND, "unknown")
ON_SITE = {"id": 8, "name": "#S8", "shop_id": "gom", "source_identifier": "SP9", "created_at": Clock.time()}
for quantity, sure in ((1, True), (3, False)):
    shop.orders = [{**ON_SITE, "line_items": [{"variant_id": "am-xanh", "quantity": quantity}]}]
    if not sure:
        old_record(BY_HAND, "unknown")
        shop.orders = [{**ON_SITE, "line_items": [{"variant_id": "am-xanh", "quantity": quantity}]}]
    row = confirm(SHOPEE)["data"]["chi_tiet"][0]
    hoi(f"old record, unknown, the site has the code with {'the same' if sure else 'other'} goods: "
        f"{'found' if sure else 'shown, not claimed'}", not sent() and bool(row.get("tim_thay_tren_san")) == sure
        and bool(row.get("co_the_la")) != sure, row)
start()
shop.guest = {"id": 41, "name": "x", "phone": "0999999999"}
out = do("tts_create_order", raw_body={"shop_id": "gom", "line_items": [LINE], "shipping_address": {"phone": "0901112223"}})
hoi("a phone the site does not know: refused", isinstance(out, str), out)

# === 4. "done" only when it is done ==========================================================================================
STEPS = {
    "tts_cancel_order": ({"order_id": "5", "reason": "x"}, "/v2/order/api/orders/5/confirmed_cancelled.json"),
    "tts_order_action": ({"action": "rate", "order_id": "5"}, "/v1/review/ratings"),
    "tts_listing_delete": ({"post_id": "5"}, "/v2/order/api/product-posts/5.json")}
for tool, (args, path) in STEPS.items():
    for title, body in {"errors": {"errors": ["da giao"]}, "success false": {"success": False}, "nested": {"data": {"success": False}},
                        "error": {"error": {"message": "x"}}, "empty": None, "{}": {}, "a page": b"<html>"}.items():
        start()
        shop.on[path] = lambda _, b=body: (200, b)
        out = do(tool, **args, confirm=True)
        hoi(f"{tool}, 200 with {title}: not told as done, not repeated", isinstance(out, str) and len(sent(path)) == 1, out)
    for title, first in {"200 saying 401": (200, {"message": "401"}), "401": (401, {}), "403": (403, {})}.items():
        start()
        answers = [first, (200, {"xong": 1})]
        shop.on[path] = lambda _: answers.pop(0)
        out = do(tool, **args, confirm=True)
        hoi(f"{tool}, {title}: renew, once more, done", isinstance(out, dict) and len(sent(path)) == 2
            and sent(path)[1][4] == "Bearer " + key("moi"), out)
    start()
    shop.on[path] = lambda _: (403, {"message": "cam"})
    out = do(tool, **args, confirm=True)
    hoi(f"{tool}, always 403: two sendings at most, an error", isinstance(out, str) and len(sent(path)) == 2, out)
start()
shop.on[STEPS["tts_cancel_order"][1]] = lambda _: (200, {"order": {"id": 5, "confirm_status": "confirmed"}})
hoi("cancel, the order still says confirmed: not told as done", isinstance(do("tts_cancel_order", order_id="5", reason="x", confirm=True), str))
start()
shop.on[ORDERS] = lambda _: (403, {})
out = confirm()
hoi("creating, 403: not made, one request, no renewal", len(sent()) == 1 and not out["data"]["chi_tiet"][0].get("chua_ro")
    and not conn.saved, out)
start()
shop.on[ORDERS] = lambda _: (200, {"message": "401"})
out = confirm()
hoi("creating, 200 saying 401: unknown, one request", len(sent()) == 1 and out["data"]["chi_tiet"][0].get("chua_ro"), out)

# === 5 to 7. keys ================================================================================================================
old = key("cu", days=0.2)
for title, body in {"a scrap": {"access_token": "x"}, "over already": {"access_token": key("het", days=-1)}, "a page": b"<html>",
                    "two parts": {"access_token": "a.b"}, "another seller": {"access_token": key("la", who="u2")},
                    "nothing": {}, "a number": {"access_token": 5}}.items():
    start()
    conn.keys["access_token"] = old
    shop.renewed = lambda b=body: (200, b)
    out = do("tts_cart")
    hoi(f"renewal answers {title}: the working key stays and works", conn.keys == {
        "access_token": old, "refresh_token": "lam-moi-mot"} and out["ok"] and out.get("canh_bao"), (conn.keys, out))
for status in (200, 201):
    for a_name in ("access_token", "accessToken", "token", "publicToken", "public_token"):
        for r_name in ("refresh_token", "refreshToken"):
            for wrap in (False, True):
                start()
                conn.keys["access_token"] = old
                pair = {a_name: key("moi"), r_name: "lam-moi-hai"}
                shop.renewed = lambda: (status, {"data": pair} if wrap else pair)
                do("tts_cart")
                if conn.keys != {"access_token": key("moi"), "refresh_token": "lam-moi-hai"}:
                    hoi(f"renewal names {a_name}, {r_name}, wrapped {wrap}", False, conn.keys)
for title, pasted in {"both keys": {"access_token": key("chu"), "refresh_token": "cua-chu-dan"},
                      "only the refresh key": {"access_token": old, "refresh_token": "cua-chu-dan"},
                      "only the access key": {"access_token": key("chu"), "refresh_token": "lam-moi-mot"}}.items():
    start()
    conn.keys["access_token"] = old

    def paste():
        conn.keys = dict(pasted)
        return 200, {"access_token": key("moi"), "refresh_token": "lam-moi-hai"}
    shop.renewed = paste
    out = do("tts_cart")
    hoi(f"owner pastes {title} during a renewal: theirs stay and are used", conn.keys == pasted and out["ok"]
        and wire[-1][4] == "Bearer " + pasted["access_token"], (conn.keys, wire[-1]))

# === the wire, where it can cost an order ===========================================================================================
for title, cart in {"null": {"carts": None}, "no token": {"carts": {"items": []}}, "unreadable": b"<html>"}.items():
    start()
    shop.cart = cart
    out = confirm()
    hoi(f"cart {title}: the order goes, without the field", out["ok"] and "cart_token" not in sent()[0][3]["order"], out)
start()
shop.cart = {"token": "tran", "items": []}
shop.guest["default_address"].pop("customer_id")
confirm()
body = sent()[0][3]["order"]
hoi("body: bare cart token, text id, owner of the address, properties null", (body["cart_token"], body["customer"], body[
    "shipping_address"]["customer_id"], body["line_items"][0]["properties"]) == ("tran", {"id": "41"}, 41, None), body)
hoi("the ledger holds user_id of a nested profile", json.loads(files()[0].read_text("utf-8"))["account"]["id"] == "9")
start()
confirm(SHOPEE)
hoi("foreign order without a name: carrier marketplace", sent()[0][3]["order"]["shipping"]["carrier"] == "marketplace")
GO = "/v2/order/api/orders/5.json"
for title, place, fine in (("on the site", "https://api.thitruongsi.com/v2/order/api/orders/6.json?a=1", True),
                           ("elsewhere", "https://la.example/v2/order/api/orders/6.json", False),
                           ("plain http", "http://api.thitruongsi.com/v2/order/api/orders/6.json", False)):
    start()
    shop.on[GO] = lambda _, p=place: Answer(302, None, {"location": p})
    out = do("tts_orders", action="get", order_id="5")
    hoi(f"a read redirected {title}", (isinstance(out, dict) and wire[-1][1].endswith("/6.json") and wire[-1][2] == {
        "dropship": "true", "a": "1"}) if fine else isinstance(out, str) and all(w[1] == GO for w in wire), out)
start()
shop.on[GO] = lambda _: Answer(302, None, {"location": GO})
out = do("tts_orders", action="get", order_id="5")
hoi("a redirect in a circle ends", isinstance(out, str) and len(wire) <= 5, len(wire))
CANCEL = STEPS["tts_cancel_order"][1]
start()
shop.on[CANCEL] = lambda _: Answer(307, None, {"location": CANCEL})
do("tts_cancel_order", order_id="5", reason="x", confirm=True)
hoi("a write is never redirected", len(sent(CANCEL)) == 1)
start()
out = do("tts_health_check")["data"]
hoi("health: no product found, ProductById is skipped and said", "chưa thử" in out["graphql"]["ProductById"]
    and not any(w[3] and w[3].get("operationName") == "ProductById" for w in wire), out)
asked = next(w[3]["variables"]["query"] for w in wire if w[3])
hoi("health: asks like a real search", {"keyword", "sort_by", "filter_only_dropship"} <= set(parse_qs(asked[1:])), asked)
start()
do("tts_products", keyword="a")
hoi("search: ascending only when true", "ascending" not in wire[-1][3]["variables"]["query"])

print(f"\n{len(bad)} hong" if bad else "\ntat ca dat")
sys.exit(1 if bad else 0)

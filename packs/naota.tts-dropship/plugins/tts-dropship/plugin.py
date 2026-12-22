"""NAOTA plugin for dropship selling on the TTS marketplace (dropship.thitruongsi.com).

Why this file talks to the marketplace directly
----------------------------------------------
TTS publishes no MCP server and hands out no public API key. The only door is the session token
the seller's browser keeps in Local Storage (`@publicToken`, plus `@refreshToken` for renewal).
The owner pastes those into the connection card "tts-dropship". That card is a token holder only:
it has no MCP URL to open, and every call below goes straight to api.thitruongsi.com with the
token taken from it (stored encrypted by the app's secret store).

Facts learned from the live marketplace that shape the code
------------------------------------------------------------
* Almost every request must carry `dropship=true`. Without it the API answers as an ordinary
  wholesale buyer account: plausible looking but wrong numbers. `_call` adds it by default.
* The API is internal and undocumented. The four GraphQL documents therefore live in
  `graphql.json` as data, can be overridden at run time (tool `tts_graphql`), and are repaired
  automatically from the server's own introspection when a selected field disappears. Most
  writing tools also accept `raw_body` to send a hand-made request body.
* A string inside the GraphQL `$query` variable is a URL query string and must be fully
  percent-encoded. A raw accent or space makes the server fail with an empty error message.
* In this marketplace `city` holds the PROVINCE and `province` holds the DISTRICT.
* The marketplace's own address splitter once turned "Quan 1" into "Q. 12", so addresses are
  checked against the marketplace's location catalogue before a customer is created.
* Cart lines are `{variant_id, quantity, dropship_selling_price, note}`; a shipping quote takes
  `destination: {customer_address_id}`; an order takes lowercase `payment_method` and
  `shipping_lines` in the web app's own shape (see `_rate_to_line`). A new order comes back
  under the top level key `order`.
* Expired tokens: REST answers 401/403, GraphQL answers HTTP 200 with `errors[0].message` equal
  to "401". Either way the web app renews through GET /v1/user/api/token/refresh and resends.

Safety rules enforced in code, not in prose
-------------------------------------------
* The connection's own permission counts (Ket noi page, "Sua quyen"), whatever the chat level:
  readonly refuses every write, safe allows the `safe` tools, only full may touch orders. It is
  read again right before each request (`_send_block`), keyed on the request itself, so no tool
  can reach an order endpoint by another road. A missing or unknown permission is readonly.
* Creating, cancelling, rating and complaining need a person in the chat. Loops, reminders,
  Kanban jobs and team steps are refused, and so is a call whose origin the app cannot name.
* Orders cannot be edited once created. `tts_create_order`, `tts_cancel_order`,
  `tts_order_action` and `tts_listing_delete` return a preview first and touch nothing until
  they are called again with `confirm` set to the boolean true (text such as "true" is refused).
  An order also needs a stored preview of exactly the same content, account included.
* A create request is written to disk BEFORE it is sent (`orders/` in the plugin data folder).
  When the outcome is unknown the record stays and blocks: the marketplace's order list is read
  first, and a new attempt needs a waiting time plus `create_again_after_check=true`.
* A write is never resent after it may have reached the server (5xx or a dropped connection
  after sending), because a resent order is a second real order. A create request is never
  resent at all, except after a 401, which says that the server did not process it.
* There is no money withdrawal and no bank account editing. Image search, TikTok Shop sync and
  waybill download are left out on purpose: their request bodies were never verified.
"""
from __future__ import annotations

import json
import math
import os
import re
import time
from base64 import urlsafe_b64decode
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone
from functools import wraps
from hashlib import sha256
from pathlib import Path
from unicodedata import category as _char_category
from unicodedata import normalize as _unicode_normalize
from urllib.parse import quote
from uuid import uuid4

CONNECTOR_ID = "tts-dropship"
API_BASE = "https://api.thitruongsi.com"
WEB_ORIGIN = "https://dropship.thitruongsi.com"
# Renewal endpoint used by the marketplace web app when it meets a 401.
REFRESH_ENDPOINT = API_BASE + "/v1/user/api/token/refresh"

# Politeness towards an internal API with no published limits: about four requests a second,
# exponential back-off on 429 and 5xx.
_GAP_SECONDS = 0.25
_RETRYABLE = (429, 500, 502, 503, 504)
_RETRY_LIMIT = 3
# Renew the access token when it has less than this many seconds left.
_RENEW_WINDOW = 24 * 3600
# A token renewed in this process is reused for this long, so two calls close together do not
# both spend the same (possibly rotating) refresh token.
_FRESH_TTL = 300
# Upper bound on one tool reply; product lists can otherwise flood the model context.
_REPLY_CAP = 40000
# Repeating an identical order within this window is refused unless allow_repeat=true.
_REPEAT_WINDOW = 1800
# The same rule for an order that carries another marketplace's order code: such a code is one
# sale, so the same code with the same goods stays refused much longer.
_REPEAT_WINDOW_CODED = 30 * 24 * 3600
# A stored preview may be confirmed for this long.
_PREVIEW_TTL = 1800
# After an unknown outcome, a new attempt is possible only this long after the last sending. The
# marketplace may list a new order late, so an empty list right away proves nothing.
_UNKNOWN_WAIT = 900
# Finished order records are deleted after this long. Records of unknown outcome are kept.
_RECORD_KEEP = 90 * 24 * 3600
# The location catalogue is cached this long.
_CATALOGUE_TTL = 12 * 3600

# A JWT: three base64url chunks joined by dots; the header always starts with "eyJ".
_JWT_PATTERN = re.compile(r"eyJ[\w-]{4,}\.[\w-]{4,}\.[\w-]*", re.ASCII)

_pace = {"last": 0.0}
# Every cache below is keyed by (connection id, hash of that connection's credentials), so a value
# learned with one account can never serve another one.
_fresh: dict = {}             # account key -> (renewed token, time)
_type_cache: dict = {}        # (account key, type name) -> fields
_catalogue_cache: dict = {}   # account key -> (location tree, time)
_account_cache: dict = {}     # account key -> (name and marketplace id, time)
# Account key after a renewal -> account key before it. Renewing changes the stored tokens but not
# the account; anything else that changes them (the owner pastes new ones) starts a new account.
_same_account: dict = {}
_sending_now: set = set()     # order records this process is sending at the moment
# The account a multi-request tool call is tied to; None = whatever connection is active.
_pinned: ContextVar = ContextVar("naota_tts_account", default=None)


# ---------------------------------------------------------------------------
# Argument and formatting helpers
# ---------------------------------------------------------------------------
def _arg_int(args, key, default, low=1, high=200):
    """Integer argument clamped to [low, high]; unreadable input falls back to `default`."""
    raw = args.get(key)
    try:
        value = int(default if raw is None else raw)
    except (TypeError, ValueError):
        return default
    return min(high, max(low, value))


def _arg_str(args, key, default=""):
    raw = args.get(key)
    if raw is None or raw == "":
        raw = default
    return str(raw).strip()


def _arg_json(args, key):
    """Object or array argument. Models often send it as a JSON string, so accept both."""
    raw = args.get(key)
    if isinstance(raw, str) and raw.strip():
        try:
            raw = json.loads(raw)
        except Exception:
            return None
    if isinstance(raw, (dict, list)):
        return raw
    return None


def _num(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _money(value):
    try:
        return "{:,.0f}".format(float(value))
    except (TypeError, ValueError):
        return str(value)


def _phone(value) -> str:
    """Digits only, with a leading 84 country code turned into 0, as the web app does."""
    digits = re.sub(r"\D", "", str(value or ""))
    if len(digits) == 11 and digits.startswith("84"):
        digits = "0" + digits[2:]
    return digits


def _blank(value) -> bool:
    return value is None or value == ""


class _Problem(str):
    """Error text that also says what became of the request: "not_sent" (nothing left this
    machine), "refused" (the server answered that it did not do it) or "unknown"."""
    outcome = "not_sent"

    def __new__(cls, text, outcome="not_sent"):
        made = super().__new__(cls, text)
        made.outcome = outcome
        return made


def _is_true(value) -> bool:
    """Only the JSON boolean counts. "false", "true", 1 and "yes" are all no."""
    return value is True


_PATH_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}", re.ASCII)


def _id_problem(name, value) -> str:
    """Why `value` may not be used as an id inside a URL path, or an empty string. Without this
    check an id such as "../../orders/9" would turn a harmless call into another endpoint."""
    if _PATH_ID.fullmatch(str(value)):
        return ""
    return (f"'{name}' không đúng dạng mã của sàn. Mã chỉ gồm chữ không dấu, số, dấu gạch ngang "
            "và gạch dưới. Hãy lấy lại mã từ kết quả tìm kiếm. Chưa gửi gì lên sàn.")


def _whole_number(value):
    """A whole number given as 2, 2.0 or "2"; None for anything else (True, 1.5, "hai")."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if value.is_integer() else None
    if isinstance(value, str) and re.fullmatch(r"-?[0-9]{1,9}", value.strip()):
        return int(value)
    return None


def _positive_quantity(value):
    """Order quantity: 1 when left out, None when it is not a whole number above zero."""
    if value is None:
        return 1
    number = _whole_number(value)
    return number if number and number > 0 else None


def _price_or_none(value):
    """A finite price above zero, else None. NaN would slip past every `<` comparison."""
    if isinstance(value, bool):
        return None
    number = _num(value, math.nan)
    return number if math.isfinite(number) and number > 0 else None


# ---------------------------------------------------------------------------
# Who may do what: the connection's permission and the origin of the call
# ---------------------------------------------------------------------------
_RANK = {"readonly": 0, "safe": 1, "full": 2}
# Names as the Ket noi page shows them, with the older names this pack's guide still uses.
_PERM_NAMES = {"readonly": "Chỉ xem (Chỉ đọc)", "safe": "Viết nháp (Ghi nháp)",
               "full": "Được làm hết (Toàn quyền)"}


def _conn_perm(conn) -> str:
    perm = (conn or {}).get("perm")
    return perm if isinstance(perm, str) and perm in _RANK else "readonly"


def _perm_problem(conn, needed) -> str:
    """Empty when the connection itself allows `needed`, else what to change and where."""
    has = _conn_perm(conn)
    if _RANK[has] >= _RANK[needed]:
        return ""
    label = str((conn or {}).get("label") or "TTS Dropship")
    what = "tạo đơn, huỷ đơn và các việc không làm lại được" if needed == "full" \
        else "sửa giỏ, tạo khách, viết bài và các việc ghi khác"
    return (f"Kết nối '{label}' đang ở mức '{_PERM_NAMES[has]}' nên Naota không được phép {what}. "
            "Chưa gửi gì lên sàn. Muốn cho phép: mở trang Kết nối, tới TTS Dropship, bấm Sửa "
            f"quyền rồi chọn '{_PERM_NAMES[needed]}'. Mức mặc định khi mới nối là "
            f"'{_PERM_NAMES['readonly']}', nên ai chưa từng đổi thì phải đổi một lần. Đổi mức "
            "của cuộc chat không thay được mức của kết nối. Chỉ chủ tài khoản mới nên đổi.")


# Channels of turns that Naota runs by itself (server/turn_context.py in the app).
_SELF_RUN = frozenset({"background", "kanban", "loop", "pulse", "reminder", "scout", "team"})
_NO_PERSON = ("Naota không lên đơn, huỷ đơn, đánh giá hay khiếu nại khi không có người đang chat, "
              "kể cả khi kết nối cho làm hết. Chưa gửi gì lên sàn. ")


def _origin_problem() -> str:
    """Empty when a person is behind this call, else why orders are off limits here.

    The app stamps every turn (turn_context). A turn it cannot name is refused as well: some
    engines do not pass the stamp yet, and a background job on such an engine looks the same as
    the owner chatting on it."""
    try:
        import turn_context
        turn = turn_context.current()
    except Exception:
        turn = None
    if not isinstance(turn, dict):
        return (_NO_PERSON + "Lần gọi này không cho biết ai đang chat nên Naota dừng lại cho "
                "chắc. Hay gặp khi bộ não đang chọn là Grok Build, hoặc lệnh đến từ một ứng dụng "
                "ngoài. Hãy chat trên Naota với bộ não khác (Claude, ChatGPT hay loại dùng API "
                "key) rồi làm lại từ bước xem trước.")
    if turn.get("job") or turn.get("execution") or turn.get("kenh") in _SELF_RUN:
        return (_NO_PERSON + "Đây là việc chạy nền. Hãy báo lại cho chủ, để chủ xem trước và đồng "
                "ý ngay trong cuộc chat.")
    if turn.get("la_chu") or turn.get("bot_id"):
        return ""
    return _NO_PERSON + "Lần gọi này không đến từ cuộc chat của chủ."


# ---------------------------------------------------------------------------
# Connection card and token lifecycle
# ---------------------------------------------------------------------------
def _store():
    try:
        import mcp_store
    except Exception:
        return None
    return mcp_store


def _active_connection():
    """The enabled tts-dropship connection, the default one first. None when absent."""
    store = _store()
    if store is None:
        return None
    mine = [row for row in store.list_connections()
            if row.get("connector_id") == CONNECTOR_ID and row.get("enabled", True)]
    preferred = [row for row in mine if row.get("is_default")]
    return (preferred or mine or [None])[0]


def _connection_secrets(conn) -> dict:
    store = _store()
    if store is None:
        return {}
    return store.connection_secrets(conn["id"]) or {}


def _credential_key(conn, secrets) -> tuple:
    """(connection id, hash of the credentials exactly as stored now)."""
    cid = str(conn.get("id") or "")
    blob = json.dumps([cid, str(secrets.get("access_token") or "").strip(),
                       str(secrets.get("refresh_token") or "").strip()])
    return cid, sha256(blob.encode()).hexdigest()


def _account_key(conn, secrets) -> tuple:
    """`_credential_key`, followed back through renewals to the credentials the owner pasted, so
    it changes only when somebody replaces them."""
    key = _credential_key(conn, secrets)
    return _same_account.get(key, key)


def _active_key():
    """Account key of the connection in use now, None when nothing is connected."""
    conn = _active_connection()
    return _account_key(conn, _connection_secrets(conn)) if conn else None


def _fresh_token(key) -> str:
    token, at = _fresh.get(key) or ("", 0.0)
    return token if token and time.time() - at < _FRESH_TTL else ""


def _token_expiry(token: str) -> int:
    """`exp` claim of a JWT as a Unix time, 0 when unreadable. The signature is not checked:
    the value only tells us when to ask for a new token."""
    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        claims = json.loads(urlsafe_b64decode(payload.encode()))
        return int(claims.get("exp") or 0)
    except Exception:
        return 0


def _seconds_left(token: str) -> int:
    """Seconds until expiry, negative when expired, -1 when the expiry cannot be read."""
    exp = _token_expiry(token)
    if not exp:
        return -1
    return int(exp - time.time())


def _expiry_advice(left: int) -> str:
    if left == -1:
        return ("Naota không đọc được hạn dùng của token. Hay gặp nhất là dán thiếu một đoạn "
                "hoặc dán vào sai ô. Mở trang Kết nối, chọn TTS Dropship, bấm Sửa và dán lại "
                "đủ giá trị @publicToken.")
    hours = abs(left) // 3600
    return (f"Token TTS đã quá hạn khoảng {hours} giờ và Naota không tự xin được token mới. "
            f"Hãy đăng nhập lại {WEB_ORIGIN}, bấm F12, mở thẻ Console, chạy "
            "copy(localStorage.getItem('@publicToken')) và dán vào trang Kết nối > TTS "
            "Dropship > Sửa. Chép luôn @refreshToken theo cách đó để lần sau Naota tự gia hạn.")


async def _renew(conn, secrets):
    """Trade the refresh token for a new access token. Returns (token or None, problem text)."""
    key = _account_key(conn, secrets)
    if _fresh_token(key):
        return _fresh_token(key), ""
    endpoint = (secrets.get("refresh_url") or "").strip() or REFRESH_ENDPOINT
    refresh = (secrets.get("refresh_token") or "").strip()
    if not refresh:
        return None, "kết nối chưa có @refreshToken nên không có gì để đổi"
    if not endpoint.lower().startswith("https://"):
        return None, "ô 'Địa chỉ gia hạn token' chỉ nhận địa chỉ https"
    if refresh.startswith("eyJ"):
        exp = _token_expiry(refresh)
        if exp and exp <= time.time():
            return None, "refresh token cũng đã quá hạn, cần chép lại cả hai chuỗi"
    try:
        import httpx
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(endpoint, params={"refresh_token": refresh},
                                    headers={"accept": "application/json",
                                             "origin": WEB_ORIGIN,
                                             "referer": WEB_ORIGIN + "/"})
        payload = resp.json() if resp.content else {}
    except Exception as exc:
        return None, f"gọi địa chỉ gia hạn bị lỗi {type(exc).__name__}"
    if resp.status_code >= 400:
        return None, (f"sàn không nhận refresh token (HTTP {resp.status_code}). Có thể nó đã "
                      "quá hạn hoặc bạn đã đăng xuất trên trình duyệt; hãy chép lại cả hai chuỗi")
    if not isinstance(payload, dict):
        return None, "địa chỉ gia hạn không trả về một object JSON"
    layer = payload["data"] if isinstance(payload.get("data"), dict) else payload
    access = next((layer[k].strip() for k in
                   ("access_token", "accessToken", "token", "publicToken", "public_token")
                   if isinstance(layer.get(k), str) and layer[k].count(".") == 2), "")
    if not access:
        return None, "câu trả lời của địa chỉ gia hạn không có access token"
    rotated = next((layer[k].strip() for k in ("refresh_token", "refreshToken")
                    if isinstance(layer.get(k), str) and layer[k].strip()), "")
    fields = {"access_token": access}
    if rotated and rotated != refresh:
        fields["refresh_token"] = rotated
    # The owner may have pasted another account's tokens while the request was out. Writing now
    # would put this account's token over theirs.
    now = _connection_secrets(conn)
    if _account_key(conn, now) != key:
        return None, "token của kết nối vừa được thay trong lúc Naota đang gia hạn"
    _fresh[key] = (access, time.time())
    renewed_key = _credential_key(conn, {**now, **fields})
    if renewed_key != key:
        _same_account[renewed_key] = key
    try:
        _store().update_connection(conn["id"], {"fields": fields})
    except Exception as exc:
        # The new token still serves this call; only the next call has to renew again. Better
        # than leaving the connection record half written.
        return access, f"đã có token mới nhưng chưa ghi lại được ({type(exc).__name__})"
    return access, ""


async def _bearer(force=False):
    """(token, account key, error). Renews ahead of expiry; `force` renews at once because the
    server just refused a token whose own expiry still looked fine (logout, password change)."""
    conn = _active_connection()
    if not conn:
        return None, None, (
            "Bạn chưa nối TTS Dropship. Mở trang Kết nối, chọn 'TTS Dropship "
            "(thitruongsi.com)', làm theo các bước chép token từ trình duyệt rồi bấm "
            "Kết nối. Xong thì gọi lại tool này.")
    secrets = _connection_secrets(conn)
    key = _account_key(conn, secrets)
    token = (secrets.get("access_token") or "").strip()
    if not token:
        return None, key, ("Kết nối TTS Dropship còn trống token. Mở trang Kết nối > TTS "
                           "Dropship > Sửa rồi dán giá trị @publicToken.")
    if not force and _fresh_token(key):
        return _fresh_token(key), key, None
    left = _seconds_left(token)
    if not force and left > _RENEW_WINDOW:
        return token, key, None
    renewed, why = await _renew(conn, secrets)
    if renewed:
        return renewed, key, None
    if force:
        return None, key, (f"Sàn TTS không nhận token và Naota không tự gia hạn được ({why}). "
                           + _expiry_advice(left if left <= 0 else 0))
    if left <= 0:
        return None, key, _expiry_advice(left) + f" (lý do không tự gia hạn: {why})"
    # Close to expiry but still valid: carry on; _expiry_warning() adds a notice to the reply.
    return token, key, None


def _expiry_warning() -> str:
    """Notice attached to replies when the token is near expiry and cannot renew itself."""
    conn = _active_connection()
    if not conn:
        return ""
    secrets = _connection_secrets(conn)
    token = (secrets.get("access_token") or "").strip()
    if not token or _fresh_token(_account_key(conn, secrets)):
        return ""
    left = _seconds_left(token)
    if 0 < left <= _RENEW_WINDOW and not (secrets.get("refresh_token") or "").strip():
        hours = max(1, left // 3600)
        return (f"Token TTS chỉ còn khoảng {hours} giờ. Kết nối chưa có @refreshToken nên "
                "Naota không tự gia hạn được. Mở trang Kết nối > TTS Dropship > Sửa và dán "
                "thêm @refreshToken, để khỏi phải chép lại token sau mỗi 3 ngày.")
    return ""


def _ready():
    """check_fn shared by every tool: answers early when nothing is connected. No network."""
    conn = _active_connection()
    if not conn:
        return ("Bạn chưa nối TTS Dropship. Mở trang Kết nối, chọn 'TTS Dropship "
                "(thitruongsi.com)' và làm theo các bước chép token từ trình duyệt.")
    if not (_connection_secrets(conn).get("access_token") or "").strip():
        return "Kết nối TTS Dropship còn trống token. Mở trang Kết nối > TTS Dropship > Sửa."
    return None


# ---------------------------------------------------------------------------
# Transport
# ---------------------------------------------------------------------------
async def _wait_turn():
    """Space requests out. No asyncio.Lock on purpose: a lock bound to another event loop
    would break, and a few milliseconds of drift here change nothing."""
    import asyncio
    delay = _pace["last"] + _GAP_SECONDS - time.monotonic()
    if delay > 0:
        await asyncio.sleep(delay)
    _pace["last"] = time.monotonic()


def _scrub(text) -> str:
    """Hide tokens, then shorten. Shortening first could leave half a token visible."""
    return _JWT_PATTERN.sub("<token>", str(text or ""))[:400]


def _graphql_auth_failure(payload) -> bool:
    """GraphQL reports a bad token as an error whose message is "401" (or "403") under HTTP 200."""
    errors = payload.get("errors") if isinstance(payload, dict) else None
    if not isinstance(errors, list):
        return False
    return any(isinstance(err, dict) and str(err.get("message")) in ("401", "403")
               for err in errors)


_UNKNOWN_STATE = ("KHÔNG BIẾT sàn đã nhận lệnh hay chưa. Hãy xem lại trên sàn trước, đừng gửi "
                  "lại ngay.")
_SWITCHED = ("Kết nối TTS Dropship vừa bị đổi, tắt hoặc thay token trong lúc đang làm, nên Naota "
             "dừng lại để không gửi nhầm tài khoản. Hãy làm lại từ đầu.")

_SAFE_PATH = re.compile(r"/[A-Za-z0-9_-]+(\.json)?(/[A-Za-z0-9_-]+(\.json)?)*", re.ASCII)
# Requests that use a writing verb but change nothing on the marketplace.
_READING_PATHS = frozenset({"/graphql", "/v2/order/api/shipping_rates.json",
                            "/v2/order/api/address_parse.json"})
# Orders, ratings and complaints: money or a step that cannot be taken back.
_ORDER_PATHS = re.compile(r"/v2/order/api/orders(\.json|/.+)|/v2/order/api/orders-tickets\.json|"
                          r"/v1/review/ratings")


def _request_level(verb, path) -> tuple:
    """(connection permission this request needs, whether a person must be behind it). Decided
    from the request itself, not from the tool that makes it."""
    if verb in ("GET", "HEAD") or path in _READING_PATHS:
        return "readonly", False
    if _ORDER_PATHS.fullmatch(path):
        return "full", True
    if verb == "DELETE" and path.startswith("/v2/order/api/product-posts/"):
        return "full", False
    return "safe", False


def _send_block(verb, path, key) -> str:
    """The last check, made right before each request goes out: same account, enough permission,
    and for orders a person in the chat. Empty when the request may be sent."""
    conn = _active_connection()
    if not conn or _account_key(conn, _connection_secrets(conn)) != key:
        return _SWITCHED
    pinned = _pinned.get()
    if pinned is not None and pinned != key:
        return _SWITCHED
    needed, needs_person = _request_level(verb, path)
    return _perm_problem(conn, needed) or (_origin_problem() if needs_person else "")


# Answers that do not prove the server left the order alone: request timeout, conflict (perhaps
# with the very order just made), too early, client closed request.
_UNCLEAR_4XX = (408, 409, 425, 499)


async def _call(method, path, *, query=None, body=None, form=None, dropship=True, timeout=45,
                keep_error_body=False, repeatable=None, once=False):
    """One request to api.thitruongsi.com. Returns (data, error): exactly one is not None.

    `repeatable` says whether sending twice is harmless; by default only GET and HEAD are.
    `once` is for creating orders: no retry of any kind and no redirect, except one resend after a
    401. An error is a `_Problem`, so the caller can tell "refused" from "unknown".
    `form` sends multipart/form-data text fields. `keep_error_body` hands a 4xx JSON body with
    `errors` back to the caller (GraphQL reports query mistakes that way)."""
    import asyncio

    verb = method.upper()
    if repeatable is None:
        repeatable = verb in ("GET", "HEAD")
    path = "/" + str(path).lstrip("/")
    if not _SAFE_PATH.fullmatch(path):
        return None, _Problem("đường gọi có ký tự lạ, thường do một mã bị sai. Chưa gửi gì lên "
                              "sàn. Hãy lấy lại mã từ kết quả tìm kiếm.")
    if path == "/graphql" and not _is_read_document((body or {}).get("query")):
        return None, _Problem("gói này chỉ cho đọc qua GraphQL, không cho gửi lệnh ghi "
                              "(mutation). Chưa gửi gì lên sàn.")
    token, key, problem = await _bearer()
    if problem:
        return None, _Problem(problem)
    params = dict(query or {})
    if dropship:
        params.setdefault("dropship", "true")
    url = API_BASE + path
    # For orders, only a readable answer counts, and no redirect may repeat the request elsewhere.
    strict = once or _request_level(verb, path)[1]
    try:
        import httpx
    except Exception as exc:
        return None, _Problem(f"máy chủ Naota thiếu thư viện httpx ({type(exc).__name__})")

    # httpx only builds multipart when `files` is non-empty, so text fields go as (None, value).
    files = None
    if form:
        files = {str(k): (None, "" if v is None else str(v)) for k, v in form.items()}

    backoff, attempts, renewed = 1.0, 0, False
    while True:
        headers = {"authorization": f"Bearer {token}", "accept": "application/json",
                   "origin": WEB_ORIGIN, "referer": WEB_ORIGIN + "/"}
        await _wait_turn()
        blocked = _send_block(verb, path, key)
        if blocked:
            return None, _Problem(blocked)
        try:
            async with httpx.AsyncClient(timeout=timeout, follow_redirects=not strict) as client:
                resp = await client.request(verb, url, params=params, json=body, files=files,
                                            headers=headers)
        except Exception as exc:
            # A failed connect means nothing left this machine, so even a write may go again.
            never_sent = type(exc).__name__ in ("ConnectError", "ConnectTimeout")
            if attempts < _RETRY_LIMIT and not once and (repeatable or never_sent):
                attempts += 1
                await asyncio.sleep(backoff)
                backoff *= 2
                continue
            if not repeatable and not never_sent:
                return None, _Problem(f"Đường truyền tới sàn TTS bị đứt giữa chừng "
                                      f"({type(exc).__name__}). " + _UNKNOWN_STATE, "unknown")
            return None, _Problem(f"không gọi tới được sàn TTS ({type(exc).__name__}: "
                                  f"{_scrub(exc)})")

        status = resp.status_code
        if status in _RETRYABLE and attempts < _RETRY_LIMIT and not once \
                and (repeatable or status == 429):
            attempts += 1
            await asyncio.sleep(backoff)
            backoff *= 2
            continue
        try:
            data = resp.json() if resp.content else {}
        except Exception:
            data = None
        refused = status in (401, 403) or _graphql_auth_failure(data)
        if refused and not renewed and (status == 401 or not once):
            # Same as the web app: renew, then resend. A request refused for its token did
            # nothing, so resending it is safe even for a write.
            renewed = True
            token, now_key, problem = await _bearer(force=True)
            if problem:
                return None, _Problem(problem, "refused")
            if now_key != key:
                return None, _Problem(_SWITCHED, "refused")
            continue
        if strict and (300 <= status < 400 or data is None or status in _UNCLEAR_4XX
                       or (refused and status not in (401, 403))):
            return None, _Problem(f"Sàn TTS trả lời không rõ ràng (HTTP {status}). "
                                  + _UNKNOWN_STATE, "unknown")
        if refused and not renewed:
            return None, _Problem(f"sàn TTS từ chối lệnh này (HTTP {status}). Tài khoản có thể "
                                  "đang bị sàn giới hạn; hãy thử trên web của sàn.", "refused")
        if refused:
            return None, _Problem("Đã gia hạn mà sàn TTS vẫn không nhận token. "
                                  + _expiry_advice(_seconds_left(token)), "refused")
        if status >= 400:
            if keep_error_body and isinstance(data, dict) and data.get("errors"):
                return data, None
            if not repeatable and (status >= 500 or (status == 429 and not once)):
                return None, _Problem(f"Sàn TTS báo lỗi HTTP {status} lúc đang ghi. "
                                      + _UNKNOWN_STATE, "unknown")
            detail = json.dumps(data, ensure_ascii=False) if data is not None else resp.text
            return None, _Problem(f"sàn TTS trả về HTTP {status}: {_scrub(detail)}", "refused")
        return data, None


# ---------------------------------------------------------------------------
# GraphQL documents: bundled in graphql.json, overridable in the plugin data folder
# ---------------------------------------------------------------------------
# Key of the revision stamp. Overrides written by pack 1.1.x used "_ban"; both are honoured.
_REV_KEY = "revision"
_LEGACY_REV_KEY = "_ban"


def _encode_value(value) -> str:
    """Percent-encode one query string value completely, like `qs.stringify` in the web app."""
    if isinstance(value, bool):
        return "true" if value else "false"
    return quote(str(value), safe="")


def _query_string(pairs: dict) -> str:
    """`?a=1&b=2` for the GraphQL `$query` variable. Empty and None values are left out."""
    kept = [f"{key}={_encode_value(val)}" for key, val in pairs.items() if not _blank(val)]
    return "?" + "&".join(kept)


def _normalise_ops(raw: dict) -> dict:
    """Join a document stored as a list of lines into one string."""
    for value in raw.values():
        if isinstance(value, dict) and isinstance(value.get("doc"), list):
            value["doc"] = " ".join(str(part).strip() for part in value["doc"])
    return raw


_GQL_NOISE = re.compile(r'"""(?:\\"""|.)*?"""|"(?:\\.|[^"\\\n])*"|#[^\n]*', re.DOTALL)


def _is_read_document(doc) -> bool:
    """True for a GraphQL document holding exactly one `query` operation. A document can carry
    several operations and a mutation can place an order, so everything else is refused."""
    if not isinstance(doc, str):
        return False
    depth, outside = 0, []
    for ch in _GQL_NOISE.sub(" ", doc):
        if ch == "{":
            depth += 1
            if depth == 1:
                outside.append("{")
        elif ch == "}":
            depth -= 1
            if depth < 0:
                return False
        elif depth == 0:
            outside.append(ch)
    top = "".join(outside).strip()
    return (depth == 0 and top.count("{") == 1 and top.endswith("{")
            and re.match(r"query\b", top) is not None)


def _bundled_ops() -> dict:
    try:
        text = (Path(__file__).parent / "graphql.json").read_text(encoding="utf-8")
        raw = json.loads(text)
    except Exception:
        return {}
    return _normalise_ops(raw) if isinstance(raw, dict) else {}


def _entry_rev(entry: dict) -> str:
    return str(entry.get(_REV_KEY, entry.get(_LEGACY_REV_KEY, "")))


def _override_file(ctx) -> Path:
    # Kept OUTSIDE the pack on purpose: a pack update replaces the plugins/ folder, which would
    # wipe a fix stored inside it at the very moment the owner presses Update.
    return ctx.data_dir / "graphql.json"


def _read_overrides(ctx) -> dict:
    try:
        raw = json.loads(_override_file(ctx).read_text(encoding="utf-8"))
    except Exception:
        return {}
    return raw if isinstance(raw, dict) else {}


def _save_override(ctx, op, patch) -> str:
    """Store a fix for ONE operation, stamped with the current pack revision. Returns the
    failure reason, or an empty string."""
    current = _read_overrides(ctx)
    entry = dict(current.get(op) or {})
    entry.pop(_LEGACY_REV_KEY, None)
    entry.update(patch)
    entry[_REV_KEY] = str(_bundled_ops().get(_REV_KEY, ""))
    current[op] = entry
    try:
        _override_file(ctx).write_text(json.dumps(current, ensure_ascii=False, indent=2),
                                       encoding="utf-8")
    except Exception as exc:
        return f"{type(exc).__name__}: {exc}"
    return ""


def _ops(ctx, skipped=None) -> dict:
    """Bundled documents with same-revision overrides applied on top.

    An override saved under an older revision is ignored (and listed in `skipped`): otherwise an
    automatic patch made against an old server shape would mask the rewritten bundled query."""
    merged = _bundled_ops()
    revision = str(merged.get(_REV_KEY, ""))
    for op, entry in _normalise_ops(_read_overrides(ctx)).items():
        if not isinstance(entry, dict):
            continue
        if _entry_rev(entry) != revision:
            if skipped is not None:
                skipped.append(op)
            continue
        base = merged.get(op)
        if not isinstance(base, dict) or not _is_read_document({**base, **entry}.get("doc")):
            if skipped is not None:
                skipped.append(op)
            continue
        merged[op] = {**base, **entry}
    return merged


# ---------------------------------------------------------------------------
# Schema introspection and query self-repair
# ---------------------------------------------------------------------------
_OBJECT_KINDS = ("OBJECT", "INTERFACE", "UNION")
_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_GAP = " \t\r\n,"
_TYPE_PROBE = ("query NaotaTypeFields($n: String!) { __type(name: $n) { name kind fields { "
               "name type { kind name ofType { kind name ofType { kind name ofType { kind name "
               "} } } } } } }")


async def _type_fields(type_name):
    """Fields of one GraphQL type as {field: (named type, kind, is_list)}, cached per process.

    The server is the only reliable description of an undocumented API, so ask it."""
    known = _type_cache.get((_active_key(), type_name))
    if known is not None:
        return known, None
    data, problem = await _call(
        "POST", "/graphql", dropship=False, keep_error_body=True, repeatable=True,
        body={"operationName": "NaotaTypeFields", "variables": {"n": type_name},
              "query": _TYPE_PROBE})
    if problem:
        return None, problem
    if isinstance(data, dict) and data.get("errors"):
        return None, ("sàn không cho xem lược đồ GraphQL: "
                      + json.dumps(data["errors"], ensure_ascii=False)[:200])
    described = ((data or {}).get("data") or {}).get("__type")
    if not isinstance(described, dict) or not described.get("fields"):
        return None, f"sàn không có type nào tên '{type_name}'"
    fields = {}
    for field in described["fields"]:
        node, is_list = field.get("type") or {}, False
        while isinstance(node, dict) and node.get("kind") in ("NON_NULL", "LIST") \
                and node.get("ofType"):
            is_list = is_list or node.get("kind") == "LIST"
            node = node["ofType"]
        node = node or {}
        fields[field.get("name")] = (node.get("name"), node.get("kind"), is_list)
    _type_cache[(_active_key(), type_name)] = fields
    return fields, None


def _skip_gap(text, pos):
    while pos < len(text) and text[pos] in _GAP:
        pos += 1
    return pos


def _parse_selection(text, pos):
    """Parse the `{ ... }` block opening at text[pos]. Returns (nodes, next position) or
    (None, position) when the block uses anything beyond plain fields with optional arguments
    (aliases, fragments). Each node is [name, raw arguments, children or None].

    Deliberately not a full GraphQL parser: every bundled document is a flat query, and refusing
    an unusual one is safer than rewriting it wrongly."""
    nodes, pos, end = [], pos + 1, len(text)
    while True:
        pos = _skip_gap(text, pos)
        if pos >= end:
            return None, pos
        if text[pos] == "}":
            return nodes, pos + 1
        match = _IDENT.match(text, pos)
        if not match:
            return None, pos
        name = match.group(0)
        pos = _skip_gap(text, match.end())
        if pos < end and text[pos] == ":":
            return None, pos
        arguments = ""
        if pos < end and text[pos] == "(":
            depth, scan = 1, pos + 1
            while scan < end and depth:
                if text[scan] == "(":
                    depth += 1
                elif text[scan] == ")":
                    depth -= 1
                scan += 1
            if depth:
                return None, pos
            arguments, pos = text[pos:scan], _skip_gap(text, scan)
        children = None
        if pos < end and text[pos] == "{":
            children, pos = _parse_selection(text, pos)
            if children is None:
                return None, pos
        nodes.append([name, arguments, children])


def _split_document(doc):
    """(operation header, nodes) for a document, or None when it cannot be parsed."""
    brace = doc.find("{")
    if brace < 0:
        return None
    nodes, after = _parse_selection(doc, brace)
    if nodes is None or doc[after:].strip():
        return None
    return doc[:brace].strip(), nodes


def _render(nodes) -> str:
    parts = []
    for name, arguments, children in nodes:
        piece = name + arguments
        if children is not None:
            piece += " { " + _render(children) + " }"
        parts.append(piece)
    return " ".join(parts)


async def _prune(nodes, type_name, dropped):
    """Keep only fields that `type_name` really has; drop vanished fields and object fields
    left without a sub-selection. Returns (nodes, error)."""
    fields, problem = await _type_fields(type_name)
    if problem:
        return None, problem
    kept = []
    for name, arguments, children in nodes:
        if name.startswith("__"):
            kept.append([name, arguments, children])
            continue
        if name not in fields:
            dropped.append(f"{type_name}.{name}")
            continue
        inner_type, kind, _ = fields[name]
        if kind not in _OBJECT_KINDS:
            kept.append([name, arguments, None])
            continue
        if children is None:
            dropped.append(f"{type_name}.{name} (thiếu khối con)")
            continue
        inner, problem = await _prune(children, inner_type, dropped)
        if problem:
            return None, problem
        if not inner:
            dropped.append(f"{type_name}.{name} (không còn trường con nào)")
            continue
        kept.append([name, arguments, inner])
    return kept, None


_SHAPE_ERROR = re.compile(r"Cannot query field|must have a selection of subfields|"
                          r"must not have a selection")
_WRAPPER_PREFERENCE = ("products", "items", "shops", "orders", "data", "nodes", "results")


def _is_shape_error(errors) -> bool:
    """True when the server rejected the field selection itself (not the query's values)."""
    for err in errors or []:
        if not isinstance(err, dict):
            continue
        code = (err.get("extensions") or {}).get("code")
        if code == "GRAPHQL_VALIDATION_FAILED" or _SHAPE_ERROR.search(str(err.get("message") or "")):
            return True
    return False


async def _repair(spec, errors):
    """Rewrite a document to fit the live schema. Returns (new doc, what changed, why not).

    Step 1, wrapper: if none of the selected fields exists on the root type but the root type
    has a list of objects, the results moved into a wrapper. A wrongly named wrapper is renamed,
    otherwise the selection is nested into the best candidate.
    Step 2, pruning: every vanished field and every object field without children is dropped.
    Fields are only ever removed, never guessed: a smaller query still runs."""
    if not _is_shape_error(errors):
        return None, "", "lỗi này không phải do truy vấn chọn sai trường"
    parsed = _split_document(spec.get("doc") or "")
    if not parsed:
        return None, "", "không đọc được tài liệu truy vấn đang dùng"
    header, nodes = parsed
    if len(nodes) != 1:
        return None, "", "tài liệu truy vấn có hơn một trường gốc"
    root_name, root_args, selection = nodes[0]
    query_fields, problem = await _type_fields("Query")
    if problem:
        return None, "", problem
    if root_name not in query_fields:
        return None, "", (f"sàn đã bỏ trường gốc '{root_name}'. Trường gốc sàn đang có: "
                          + ", ".join(sorted(query_fields)))
    root_type = query_fields[root_name][0]
    root_fields, problem = await _type_fields(root_type)
    if problem:
        return None, "", problem
    changes = []
    selection = selection or []
    if selection and not any(name in root_fields for name, _, _ in selection):
        wrappers = [name for name, (_, kind, is_list) in root_fields.items()
                    if is_list and kind in _OBJECT_KINDS]
        favourite = next((w for w in _WRAPPER_PREFERENCE if w in wrappers), None)
        if favourite:
            wrappers = [favourite] + [w for w in wrappers if w != favourite]
        if wrappers:
            if len(selection) == 1 and selection[0][2] is not None:
                changes.append(f"đổi lớp bọc '{selection[0][0]}' thành '{wrappers[0]}'")
                selection = [[wrappers[0], "", selection[0][2]]]
            else:
                changes.append(f"lồng kết quả vào lớp '{wrappers[0]}'")
                selection = [[wrappers[0], "", selection]]
    dropped = []
    pruned, problem = await _prune(selection, root_type, dropped)
    if problem:
        return None, "", problem
    if not pruned:
        return None, "", "bỏ hết trường sai rồi thì không còn trường nào để hỏi"
    if dropped:
        changes.append("bỏ trường sàn không còn: " + ", ".join(dropped[:15]))
    rebuilt = f"{header} {{ {root_name}{root_args} {{ {_render(pruned)} }} }}"
    if rebuilt == spec.get("doc"):
        return None, "", "lược đồ không cho thấy chỗ nào cần sửa"
    return rebuilt, "; ".join(changes), ""


def _errors_text(errors, limit):
    return json.dumps(errors, ensure_ascii=False)[:limit]


async def _run_query(ctx, op, variables):
    """POST /graphql for a named operation. Returns (unwrapped data, error).

    On a field selection error the document is repaired from the live schema and tried ONCE
    more; a repair that works is saved outside the pack for later calls."""
    spec = _ops(ctx).get(op) or {}
    doc = str(spec.get("doc") or "").strip()
    if not doc:
        return None, (f"chưa có tài liệu truy vấn cho '{op}'. Xem bằng tool tts_graphql "
                      "action=show, sửa bằng action=set.")
    data, problem = await _call("POST", "/graphql", dropship=False, keep_error_body=True,
                                repeatable=True,
                                body={"operationName": op, "variables": variables, "query": doc})
    if problem:
        return None, problem

    repaired_note = ""
    if isinstance(data, dict) and data.get("errors") and not data.get("data"):
        errors = data["errors"]
        if not _is_shape_error(errors):
            return None, (f"Sàn TTS báo lỗi khi chạy truy vấn '{op}': {_errors_text(errors, 300)}. "
                          "Tên trường vẫn đúng. Thường là do bộ lọc có giá trị sai (mã sản phẩm, "
                          "mã shop) hoặc sàn đang trục trặc; hãy thử lại với ít bộ lọc hơn.")
        fixed, changes, why = await _repair(spec, errors)
        if not fixed:
            return None, (f"Sàn TTS không nhận truy vấn GraphQL '{op}': {_errors_text(errors, 400)}"
                          "\n\nNguyên nhân là tên trường trong graphql.json đã lệch với sàn, không "
                          f"phải token hay mạng. Naota tự sửa không được ({why}). Dùng tts_graphql "
                          "action=introspect để xem hình dạng thật, rồi action=set để ghi lại. "
                          "Không cần cài lại gói.")
        retry, problem = await _call("POST", "/graphql", dropship=False, keep_error_body=True,
                                     repeatable=True,
                                     body={"operationName": op, "variables": variables,
                                           "query": fixed})
        if problem or (isinstance(retry, dict) and retry.get("errors") and not retry.get("data")):
            detail = problem or _errors_text(retry.get("errors"), 300)
            return None, (f"Sàn TTS không nhận truy vấn GraphQL '{op}'. Naota đã tự sửa "
                          f"({changes}) và thử lại nhưng vẫn lỗi: {detail}. Dùng tts_graphql "
                          "action=introspect để xem, rồi action=set để ghi lại.")
        _save_override(ctx, op, {"doc": fixed})
        data = retry
        repaired_note = (f"Sàn vừa đổi hình dạng dữ liệu. Naota đã tự sửa truy vấn ({changes}), "
                         "chạy lại thấy được và đã lưu bản sửa bên ngoài gói, lần sau dùng luôn.")

    body = data.get("data") if isinstance(data, dict) else None
    root = spec.get("root") or ""
    if isinstance(body, dict) and root and root in body:
        result = {root: body[root]}
    elif isinstance(body, dict) and len(body) == 1:
        result = dict(body)
    else:
        result = data
    if repaired_note and isinstance(result, dict):
        result["_naota_tu_sua"] = repaired_note
    return result, None


# ---------------------------------------------------------------------------
# Reply envelope
# ---------------------------------------------------------------------------
def _reply(data, note="", ok=True):
    """JSON reply for the model, cut at _REPLY_CAP characters."""
    envelope = {"ok": ok, "data": data}
    if note:
        envelope["ghi_chu"] = note
    warning = _expiry_warning()
    if warning:
        envelope["canh_bao"] = warning
    text = json.dumps(envelope, ensure_ascii=False, default=str)
    if len(text) > _REPLY_CAP:
        text = text[:_REPLY_CAP] + ("... [ĐÃ CẮT BỚT: kết quả dài quá. Giảm limit, hoặc hỏi "
                                    "một mục cụ thể thay vì cả danh sách.]")
    return text


def _fail(message):
    return "ERROR: " + str(message)


async def _answer(result, note=""):
    """Turn a (data, error) pair from _call/_run_query into a tool reply."""
    data, problem = result
    return _fail(problem) if problem else _reply(data, note)


# ---------------------------------------------------------------------------
# Locations: matched against the marketplace's OWN catalogue
# ---------------------------------------------------------------------------
# The marketplace compares addresses by the exact strings of its catalogue ("TP Hồ Chí Minh",
# "Q. 1", "Phường Bến Nghé"). Reminder: `city` = province, `province` = district here.
_ALIAS_GROUPS = (
    ("ho chi minh", ("hcm", "tphcm", "tp hcm", "sai gon", "saigon", "sg")),
    ("ha noi", ("hn",)),
    ("da nang", ("dn",)),
    ("hai phong", ("hp",)),
    ("can tho", ("ct",)),
    ("thua thien hue", ("hue",)),
    ("ba ria vung tau", ("vung tau", "brvt")),
    ("dak lak", ("daklak",)),
    ("dak nong", ("daknong",)),
)
# Folded nickname -> folded core of the catalogue's province name.
_PROVINCE_ALIASES = {nick: full for full, nicks in _ALIAS_GROUPS for nick in nicks}
# Spelled-out or short unit prefix -> one code per unit kind.
_UNIT_KIND = {
    "thanh pho": "tp", "tp": "tp", "tinh": "tinh",
    "quan": "q", "q": "q", "huyen": "h", "h": "h", "thi xa": "tx", "tx": "tx",
    "phuong": "p", "p": "p", "xa": "x", "x": "x", "thi tran": "tt", "tt": "tt",
}
_UNIT_PREFIXES = sorted(_UNIT_KIND, key=len, reverse=True)
# Words that, right before a bare name, mean the name is a street, not a ward.
_STREET_WORDS = {"duong", "pho", "ngo", "ngach", "hem", "kiet", "so", "d", "dg"}


def _fold(text) -> str:
    """Lowercase ASCII words for comparison: accents removed, punctuation turned into spaces,
    and chat shorthand such as "Q1", "P12", "quan1", "F7" split into "q 1", "p 12", "p 7"."""
    lowered = str(text or "").lower().replace("đ", "d")
    stripped = "".join(ch for ch in _unicode_normalize("NFD", lowered)
                       if _char_category(ch) != "Mn")
    words = re.sub(r"[^a-z0-9]+", " ", stripped)
    words = re.sub(r"\b(quan|phuong|huyen|q|p|h|f)(\d+)\b", r"\1 \2", words)
    words = re.sub(r"\bf (\d+)\b", r"p \1", words)
    return " ".join(words.split())


def _split_kind(name) -> tuple:
    """("q", "1") for "Q. 1", ("tp", "ho chi minh") for "TP Hồ Chí Minh", ("", text) otherwise."""
    folded = _fold(name)
    for prefix in _UNIT_PREFIXES:
        if folded.startswith(prefix + " "):
            return _UNIT_KIND[prefix], folded[len(prefix) + 1:].strip()
    return "", folded


async def _catalogue():
    """{province: {district: [ward]}} from the marketplace, cached. Returns (data, error)."""
    cached, at = _catalogue_cache.get(_active_key()) or (None, 0.0)
    if cached and time.time() - at < _CATALOGUE_TTL:
        return cached, None
    data, problem = await _call("GET", "/v1/user/api/vi/locations.json")
    if problem:
        return None, problem
    rows = data.get("locations") if isinstance(data, dict) else data
    tree = {}
    for row in rows or []:
        if isinstance(row, dict):
            tree.update({key: val for key, val in row.items() if isinstance(val, dict)})
    if not tree:
        return None, "danh mục tỉnh, quận, phường của sàn đang trống"
    _catalogue_cache[_active_key()] = (tree, time.time())
    return tree, None


def _pick(raw, names, aliases=None):
    """Find `raw` among catalogue names. Returns (matched name or None, candidates)."""
    wanted = _fold(raw)
    if not wanted:
        return None, []
    if aliases:
        wanted = aliases.get(wanted, wanted)
    kind, core = _split_kind(wanted)
    if aliases:
        core = aliases.get(core, core)
    exact = [name for name in names if _fold(name) == wanted]
    if len(exact) == 1:
        return exact[0], exact
    same = [name for name in names
            if _split_kind(name)[1] == core and (not kind or _split_kind(name)[0] == kind)]
    if len(same) == 1:
        return same[0], same
    if same:
        return None, same
    # No exact hit: offer a few look-alikes for a human to choose. Never choose one here, two
    # similar ward names mean a parcel at the wrong door.
    if core.isdigit() or not core:
        return None, []
    near = [name for name in names
            if core in _split_kind(name)[1] or _split_kind(name)[1] in core]
    return None, near[:8]


async def _verify_address(province, district, ward):
    """Check province, district and ward against the catalogue. The result always has `ok`."""
    tree, problem = await _catalogue()
    if problem:
        return {"ok": False, "loi": f"không tải được danh mục địa chỉ của sàn: {problem}"}
    out = {"ok": False}
    prov, options = _pick(province, list(tree), _PROVINCE_ALIASES)
    if not prov:
        out["can_hoi_lai"] = "tỉnh/thành"
        out["ung_vien_tinh"] = options or "không thấy tên nào gần giống, hãy hỏi lại khách"
        return out
    out["tinh"] = prov
    dist, options = _pick(district, list(tree[prov]))
    if not dist:
        out["can_hoi_lai"] = "quận/huyện"
        out["ung_vien_quan"] = options or list(tree[prov])
        return out
    out["quan"] = dist
    wrd, options = _pick(ward, list(tree[prov][dist]))
    if not wrd:
        out["can_hoi_lai"] = "phường/xã"
        out["ung_vien_phuong"] = options or list(tree[prov][dist])
        return out
    out.update(ok=True, phuong=wrd)
    return out


def _last_at(text, phrase):
    """Index of the last whole-word occurrence of `phrase` in padded `text`, or -1."""
    return text.rfind(" " + phrase + " ")


def _erase(text, pos, phrase):
    """Blank out a phrase already used, keeping the length so other positions stay valid.

    Words used for the province or district cannot serve a lower level again: "Hải Châu, Đà
    Nẵng" names the district Hải Châu, not also a ward of that name."""
    if pos < 0:
        return text
    width = len(phrase) + 2
    return text[:pos] + " " * width + text[pos + width:]


def _locate_unit(text, name):
    """Find one administrative unit in folded, padded text. Returns (score, pos, phrase) or None.

    Score 2: found with its prefix ("q 1", "phuong ben nghe"). Score 1: bare name only. A purely
    numeric name needs its prefix, because a lone number in a chat is often a house number, and
    whole-word search keeps "q 1" from matching "q 12"."""
    kind, core = _split_kind(name)
    best_pos, best_phrase = -1, ""
    if kind:
        for prefix, code in _UNIT_KIND.items():
            if code != kind:
                continue
            phrase = prefix + " " + core
            pos = _last_at(text, phrase)
            if pos > best_pos:
                best_pos, best_phrase = pos, phrase
    if best_pos >= 0:
        return 2, best_pos, best_phrase
    if core.isdigit() or len(core) < 3:
        return None
    pos = _last_at(text, core)
    if pos < 0:
        return None
    # A bare name right after a house number or a street word is the STREET: "15 Trần Phú" is
    # not ward Trần Phú. Streets and wards share names all over the country.
    before = text[:pos].split()[-1:]
    if before and (before[0][0].isdigit() or before[0] in _STREET_WORDS):
        return None
    return 1, pos, core


async def _scan_address(message):
    """Find province, district and ward inside a whole chat message, using the catalogue."""
    tree, problem = await _catalogue()
    if problem:
        return {"loi": problem}
    padded = " " + _fold(message) + " "
    provinces = {}
    for prov in tree:
        core = _split_kind(prov)[1]
        spellings = [core] + [alias for alias, full in _PROVINCE_ALIASES.items() if full == core]
        best_pos, best_phrase = -1, ""
        for phrase in spellings:
            pos = _last_at(padded, phrase)
            if pos > best_pos:
                best_pos, best_phrase = pos, phrase
        if best_pos >= 0:
            provinces[prov] = _erase(padded, best_pos, best_phrase)
    # No province named: search districts nationwide. A bare district name is accepted only
    # when exactly one district in the country matches it (many provinces have a "Tân Bình").
    scope = provinces or {prov: padded for prov in tree}
    hits = []
    for prov, text in scope.items():
        for dist, wards in tree[prov].items():
            found = _locate_unit(text, dist)
            if not found:
                continue
            rest = _erase(text, found[1], found[2])
            ward_hits = [(wrd, _locate_unit(rest, wrd)) for wrd in wards]
            hits.append((prov, dist, found[0], [(w, f) for w, f in ward_hits if f]))
    if not hits:
        return {"tinh": next(iter(provinces)) if len(provinces) == 1 else None,
                "ung_vien_tinh": list(provinces) if len(provinces) > 1 else None,
                "quan": None, "phuong": None, "chac_chan": False}
    top = max(hit[2] for hit in hits)
    hits = [hit for hit in hits if hit[2] == top]
    # Prefer districts whose ward was named with its prefix, then districts with any ward hit.
    for keep in (lambda h: any(f[0] >= 2 for _, f in h[3]), lambda h: bool(h[3])):
        narrowed = [hit for hit in hits if keep(hit)]
        if narrowed:
            hits = narrowed
            break
    if not provinces and top < 2 and len(hits) > 1:
        return {"tinh": None, "quan": None, "phuong": None, "chac_chan": False,
                "ung_vien_quan": [f"{dist}, {prov}" for prov, dist, _, _ in hits][:12]}
    out = {"chac_chan": False}
    if len(hits) > 1:
        out["ung_vien_quan"] = [f"{dist}, {prov}" for prov, dist, _, _ in hits]
        return out
    prov, dist, _, ward_hits = hits[0]
    out.update(tinh=prov, quan=dist)
    ward_score = max((f[0] for _, f in ward_hits), default=0)
    wards = [w for w, f in ward_hits if f[0] == ward_score]
    if len(wards) == 1:
        # Certain only when the message spelled out "phường/xã"; a bare name is filled in but
        # flagged so the customer is asked once.
        out.update(phuong=wards[0], chac_chan=ward_score >= 2)
        if ward_score < 2:
            out["can_xac_nhan"] = (f"'{wards[0]}' được đoán từ một cái tên không kèm chữ "
                                   "phường/xã, nên hỏi lại khách cho chắc")
    else:
        out["phuong"] = None
        out["ung_vien_phuong"] = wards or list(tree[prov][dist])
    return out


# ---------------------------------------------------------------------------
# Product lookups shared by the cart and order tools
# ---------------------------------------------------------------------------
async def _fetch_product(ctx, product_id, memo):
    """One product through GraphQL, memoised for the duration of a tool call."""
    product_id = str(product_id or "").strip()
    if not product_id:
        return None, "chưa có product_id"
    if product_id in memo:
        return memo[product_id], None
    data, problem = await _run_query(ctx, "ProductById", {"id": product_id})
    if problem:
        return None, problem
    product = data.get("product") if isinstance(data, dict) else None
    if not isinstance(product, dict):
        return None, f"sàn không trả về thông tin sản phẩm {product_id}"
    memo[product_id] = product
    return product, None


def _find_variant(product, variant_id):
    wanted = str(variant_id)
    return next((v for v in (product or {}).get("variants") or [] if str(v.get("id")) == wanted),
                None)


def _variant_menu(product):
    return [{"variant_id": v.get("id"), "ten": v.get("title"), "gia_nhap": v.get("dropship_price"),
             "gia_ban_goi_y": v.get("market_price"), "ton_kho": v.get("inventory_quantity")}
            for v in (product or {}).get("variants") or []]


def _need(what):
    return _fail(f"chưa có '{what}'.")


def _bad_action(choices, extra=""):
    return _fail("action chỉ nhận: " + " | ".join(choices) + (". " + extra if extra else ""))


# ---------------------------------------------------------------------------
# Tools: products, suppliers, sales posts, saved products
# ---------------------------------------------------------------------------
_SORT_KEYS = {"_score", "created_at", "total_sales", "dropship_profit", "price"}
_PRICE_NOTE = ("Ba loại giá: dropship_price là giá bạn trả sàn cho mỗi món (giá nhập), "
               "market_price là giá gợi ý bán cho khách, dropship_profit = market_price - "
               "dropship_price là lãi gợi ý. Lãi thật còn tùy phí ship và khuyến mãi của shop.")


async def _tool_products(args, ctx):
    args = args or {}
    action = _arg_str(args, "action", "search").lower()
    if action == "search":
        sort = _arg_str(args, "sort_by", "_score")
        if sort not in _SORT_KEYS:
            return _fail("sort_by chỉ nhận: " + ", ".join(sorted(_SORT_KEYS)))
        qs = _query_string({
            "filter_only_dropship": "true",
            "keyword": _arg_str(args, "keyword"),
            "limit": _arg_int(args, "limit", 20, 1, 100),
            "offset": _arg_int(args, "offset", 0, 0, 100000),
            "sort_by": sort,
            "ascending": "true" if args.get("ascending") else None,
            "filter_category_lv1": _arg_str(args, "category_lv1"),
            "filter_category_lv2": _arg_str(args, "category_lv2"),
            "filter_province": _arg_str(args, "province"),
            "filter_shop_id": _arg_str(args, "shop_id"),
        })
        return await _answer(await _run_query(ctx, "searchProductsQuery", {"query": qs}),
                             _PRICE_NOTE + " Chọn được mẫu thì gọi action=get với product_id "
                             "để lấy đúng variant_id của từng màu, từng size.")
    if action == "get":
        product_id = _arg_str(args, "product_id")
        if not product_id:
            return _fail("chưa có 'product_id' (mã số hay id dài của sàn đều được).")
        return await _answer(await _run_query(ctx, "ProductById", {"id": product_id}),
                             _PRICE_NOTE + " Mỗi màu, mỗi size là một variant: dùng đúng "
                             "variants[].id khi thêm vào giỏ, không đoán.")
    if action == "reviews":
        query = {"limit": _arg_int(args, "limit", 20, 1, 100),
                 "offset": _arg_int(args, "offset", 0, 0, 10000)}
        for key in ("product_id", "shop_id"):
            if _arg_str(args, key):
                query[key] = _arg_str(args, key)
        return await _answer(await _call("GET", "/v1/review/reviews", query=query))
    if action == "recent":
        return await _answer(await _call("GET", "/v1/analytics/user/recent_products"))
    if action == "collections":
        collection = _arg_str(args, "collection_id")
        if not collection:
            return await _answer(await _call("GET", "/v2/order/api/collection_screens/home.json"))
        if _id_problem("collection_id", collection):
            return _fail(_id_problem("collection_id", collection))
        return await _answer(await _call(
            "GET", f"/v2/order/api/smart_collections/{collection}.json",
            query={"limit": _arg_int(args, "limit", 20, 1, 100),
                   "offset": _arg_int(args, "offset", 0, 0, 10000)}))
    return _bad_action(["search", "get", "reviews", "recent", "collections"])


async def _tool_suppliers(args, ctx):
    args = args or {}
    action = _arg_str(args, "action", "search").lower()
    shop = _arg_str(args, "shop_id")
    if action == "search":
        qs = _query_string({"keyword": _arg_str(args, "keyword"),
                            "limit": _arg_int(args, "limit", 20, 1, 100),
                            "offset": _arg_int(args, "offset", 0, 0, 10000),
                            "filter_province": _arg_str(args, "province")})
        return await _answer(await _run_query(ctx, "searchShopQuery", {"query": qs}))
    if action == "following":
        return await _answer(await _call("GET", "/v1/user/api/v4/me/shops/following"))
    if action not in ("get", "promotions", "check"):
        return _bad_action(["search", "get", "promotions", "following", "check"])
    if not shop:
        return _need("shop_id")
    if _id_problem("shop_id", shop):
        return _fail(_id_problem("shop_id", shop))
    if action == "get":
        return await _answer(await _call("GET", f"/v1/user/api/shop/{shop}"))
    if action == "check":
        return await _answer(await _call("GET", f"/v1/user/api/shops/{shop}/is-following"))
    return await _answer(
        await _call("GET", "/v2/order/api/price_rules.json", query={"shop_id": shop}),
        "price_rules là các chương trình freeship và thưởng theo đơn của shop. Cộng chúng vào "
        "mới ra lãi thật của một đơn. Khi lên đơn, đưa id của chúng vào 'price_rule_ids'.")


async def _tool_listings(args, ctx):
    product_id = _arg_str(args or {}, "product_id")
    if not product_id:
        return _need("product_id")
    if _id_problem("product_id", product_id):
        return _fail(_id_problem("product_id", product_id))
    return await _answer(await _call("GET", f"/v2/order/api/products/{product_id}/posts.json"))


async def _tool_listing_write(args, ctx):
    args = args or {}
    action = _arg_str(args, "action", "create").lower()
    raw = _arg_json(args, "raw_body")
    content = raw or _arg_json(args, "post") or {}
    payload = content if raw else {"post": content}
    if action == "create":
        product_id = _arg_str(args, "product_id")
        if not product_id:
            return _need("product_id")
        if _id_problem("product_id", product_id):
            return _fail(_id_problem("product_id", product_id))
        if not content:
            return _fail("chưa có nội dung bài: đưa vào 'post' (object) hoặc 'raw_body'.")
        return await _answer(await _call(
            "POST", f"/v2/order/api/products/{product_id}/posts.json", body=payload))
    if action == "update":
        post_id = _arg_str(args, "post_id")
        if not post_id:
            return _need("post_id")
        if _id_problem("post_id", post_id):
            return _fail(_id_problem("post_id", post_id))
        if not content:
            return _fail("chưa có nội dung cần sửa: đưa vào 'post' (object) hoặc 'raw_body'.")
        return await _answer(await _call(
            "PUT", f"/v2/order/api/product-posts/{post_id}.json", body=payload))
    return _bad_action(["create", "update"], "Muốn xoá bài thì dùng tool tts_listing_delete.")


async def _tool_listing_delete(args, ctx):
    args = args or {}
    post_id = _arg_str(args, "post_id")
    if not post_id:
        return _need("post_id")
    if _id_problem("post_id", post_id):
        return _fail(_id_problem("post_id", post_id))
    if not _is_true(args.get("confirm")):
        return _reply({"se_xoa_bai_dang": post_id, "da_thuc_thi": False},
                      "Chưa xoá gì, đây chỉ là bản xem trước. Bài đã xoá thì không lấy lại được. "
                      "Chắc chắn rồi thì gọi lại tool này với confirm=true.")
    return await _answer(await _call("DELETE", f"/v2/order/api/product-posts/{post_id}.json"),
                         "Bài đăng đã được xoá.")


async def _tool_wishlist(args, ctx):
    args = args or {}
    action = _arg_str(args, "action", "list").lower()
    if action == "list":
        return await _answer(await _call(
            "GET", "/v1/marketing/wishlists/products",
            query={"limit": _arg_int(args, "limit", 50, 1, 200),
                   "offset": _arg_int(args, "offset", 0, 0, 10000)}))
    if action == "check":
        product_id = _arg_str(args, "product_id")
        if not product_id:
            return _need("product_id")
        if _id_problem("product_id", product_id):
            return _fail(_id_problem("product_id", product_id))
        return await _answer(await _call("GET", f"/v1/marketing/wishlists/{product_id}/is_added"))
    return _bad_action(["list", "check"])


async def _tool_wishlist_write(args, ctx):
    args = args or {}
    action = _arg_str(args, "action", "add").lower()
    product_id = _arg_str(args, "product_id")
    if not product_id:
        return _need("product_id")
    if _id_problem("product_id", product_id):
        return _fail(_id_problem("product_id", product_id))
    if action == "add":
        return await _answer(await _call("POST", "/v1/marketing/wishlists",
                                         body={"product_id": product_id, "dropship": True}))
    if action == "remove":
        return await _answer(await _call("DELETE", f"/v1/marketing/wishlists/{product_id}"))
    return _bad_action(["add", "remove"])


async def _tool_supplier_follow(args, ctx):
    shop = _arg_str(args or {}, "shop_id")
    if not shop:
        return _need("shop_id")
    if _id_problem("shop_id", shop):
        return _fail(_id_problem("shop_id", shop))
    return await _answer(await _call("POST", f"/v1/user/api/shops/{shop}/follow"),
                         "Theo dõi và bỏ theo dõi dùng chung một lệnh trên sàn: gọi thêm lần "
                         "nữa là đảo lại. Xem trạng thái bằng tts_suppliers action=check.")


# ---------------------------------------------------------------------------
# Tools: cart
# ---------------------------------------------------------------------------
_CART_LINE_KEYS = ("variant_id", "product_id", "shop_id", "vendor", "product_title",
                   "variant_title", "quantity", "dropship_selling_price", "dropship_price",
                   "market_price", "properties", "note", "image_src", "inventory_quantity")


def _cart_by_supplier(cart):
    """Cart lines grouped by supplier, with the cart `token` needed to place orders."""
    if not isinstance(cart, dict):
        return cart
    groups = {}
    for line in cart.get("items") or cart.get("line_items") or []:
        if isinstance(line, dict):
            slim = {key: line[key] for key in _CART_LINE_KEYS if key in line}
            groups.setdefault(str(line.get("shop_id") or "?"), []).append(slim)
    return {"cart_token": cart.get("token"), "so_nha_cung_cap": len(groups),
            "theo_nha_cung_cap": groups}


async def _load_cart():
    data, problem = await _call("GET", "/v2/order/api/carts.json")
    if problem:
        return None, problem
    cart = data["carts"] if isinstance(data, dict) and "carts" in data else data
    return (cart if isinstance(cart, dict) else {}), None


async def _tool_cart(args, ctx):
    cart, problem = await _load_cart()
    if problem:
        return _fail(problem)
    return _reply(_cart_by_supplier(cart),
                  "Mỗi nhà cung cấp là MỘT đơn riêng: giỏ có hàng của 3 shop thì ra 3 đơn và 3 "
                  "phí ship. Khi lên đơn, chỉ đưa các dòng của một shop vào tts_create_order.")


async def _clean_cart_line(ctx, line, memo, notes):
    """Validate one requested cart line. Returns (clean line, error)."""
    if not isinstance(line, dict):
        return None, "mỗi phần tử của 'items' phải là object."
    variant = str(line.get("variant_id") or "").strip()
    if not variant:
        return None, "dòng nào cũng cần 'variant_id' (lấy từ tts_products action=get)."
    qty = 1 if line.get("quantity") is None else _whole_number(line.get("quantity"))
    if qty is None or qty < 0:
        return None, (f"quantity của variant {variant} phải là số nguyên từ 0 trở lên "
                      "(0 là xoá dòng).")
    price = line.get("dropship_selling_price")
    # With a product_id the line is checked against the product: the variant must exist, the
    # selling price may not be below cost (the web app blocks that too), and a missing selling
    # price is filled with the suggested one.
    if qty > 0 and line.get("product_id"):
        product, problem = await _fetch_product(ctx, line["product_id"], memo)
        if problem:
            return None, problem
        found = _find_variant(product, variant)
        if not found:
            return None, (f"sản phẩm {line['product_id']} không có variant {variant}. Variant "
                          "hiện có: " + json.dumps(_variant_menu(product), ensure_ascii=False))
        if _blank(price):
            price = found.get("market_price")
            notes.append(f"{found.get('title')}: chưa có giá bán nên lấy giá gợi ý "
                         f"{_money(price)}")
        if _num(price) < _num(found.get("dropship_price")):
            return None, (f"giá bán {_money(price)} thấp hơn giá nhập "
                          f"{_money(found.get('dropship_price'))} của '{found.get('title')}'. "
                          "Sàn không cho bán dưới giá nhập.")
        stock = found.get("inventory_quantity")
        if stock is not None and qty > _num(stock):
            notes.append(f"{found.get('title')}: đặt {qty} mà kho chỉ còn {stock}")
    if qty > 0 and not _blank(price) and _price_or_none(price) is None:
        return None, f"giá bán của variant {variant} phải là một số lớn hơn 0."
    if qty > 0 and _blank(price):
        return None, (f"variant {variant} chưa có 'dropship_selling_price' (giá bán cho khách). "
                      "Đưa kèm product_id thì Naota tự điền giá gợi ý.")
    clean = {"variant_id": variant, "quantity": qty,
             "dropship_selling_price": 0 if _blank(price) else _num(price),
             "note": str(line.get("note") or "")}
    if line.get("properties"):
        clean["properties"] = line["properties"]
    return clean, None


async def _tool_cart_update(args, ctx):
    args = args or {}
    raw = _arg_json(args, "raw_body")
    notes = []
    if raw is not None:
        payload = dict(raw) if isinstance(raw, dict) else {"items": raw}
    else:
        lines = _arg_json(args, "items")
        if not isinstance(lines, list) or not lines:
            return _fail("chưa có 'items': một mảng các dòng {product_id, variant_id, quantity, "
                         "dropship_selling_price}. Muốn xoá một dòng thì để quantity=0.")
        memo, cleaned = {}, []
        for line in lines:
            clean, problem = await _clean_cart_line(ctx, line, memo, notes)
            if problem:
                return _fail(problem)
            cleaned.append(clean)
        payload = {"items": cleaned}
    payload.setdefault("dropship", True)
    data, problem = await _call("POST", "/v2/order/api/carts/update.json", body=payload)
    if problem:
        return _fail(problem)
    cart = data["cart"] if isinstance(data, dict) and "cart" in data else data
    notes.append("Lệnh này dùng chung cho thêm mới, đổi số lượng, đổi giá bán và xoá dòng "
                 "(quantity=0). Xem lại giỏ ở trên cho chắc số lượng, vì sàn có thể cộng dồn "
                 "khi variant đã nằm sẵn trong giỏ.")
    return _reply(_cart_by_supplier(cart) if isinstance(cart, dict) else cart, "; ".join(notes))


# ---------------------------------------------------------------------------
# Tools: customers and addresses
# ---------------------------------------------------------------------------
async def _search_customers(query, limit=20):
    data, problem = await _call("GET", "/v2/order/api/customers/search.json",
                                query={"query": query, "limit": limit})
    if problem:
        return None, problem
    rows = data.get("customers") if isinstance(data, dict) else data
    return (rows if isinstance(rows, list) else []), None


def _slim_address(addr):
    if not isinstance(addr, dict):
        return addr
    return {"address_id": addr.get("id"), "customer_id": addr.get("customer_id"),
            "ten": addr.get("name"), "sdt": addr.get("phone"),
            "so_nha_duong": addr.get("address1"), "phuong_xa": addr.get("ward"),
            "quan_huyen": addr.get("province"), "tinh_thanh": addr.get("city"),
            "mac_dinh": addr.get("default")}


def _slim_customer(cust):
    if not isinstance(cust, dict):
        return cust
    full_name = cust.get("name") or " ".join(
        part for part in (cust.get("first_name"), cust.get("last_name")) if part)
    return {"customer_id": cust.get("id"), "ten": full_name, "sdt": cust.get("phone"),
            "dia_chi_mac_dinh": _slim_address(cust.get("default_address")),
            "cac_dia_chi": [_slim_address(a) for a in cust.get("addresses") or []]}


_PHONE_IN_TEXT = re.compile(r"(?:\+?84|0)[\d .]{8,12}\d")


async def _parse_address_action(args):
    message = _arg_str(args, "address")
    if not message:
        return _fail("chưa có 'address' (dán nguyên tin nhắn của khách vào đây).")
    ours = await _scan_address(message)
    theirs, their_problem = await _call("PUT", "/v2/order/api/address_parse.json",
                                        query={"address": message})
    out = {"naota_tim_thay": ours,
           "san_tach_duoc": f"lỗi: {their_problem}" if their_problem else theirs,
           "sdt_trong_tin": [_phone(hit) for hit in _PHONE_IN_TEXT.findall(message)]}
    if isinstance(theirs, dict) and isinstance(ours, dict) and ours.get("quan") \
            and theirs.get("province") and theirs.get("province") != ours.get("quan"):
        out["CANH_BAO"] = (f"Hai cách đọc ra hai quận khác nhau: Naota thấy '{ours.get('quan')}', "
                           f"sàn thấy '{theirs.get('province')}'. Hãy hỏi lại khách.")
    return _reply(out,
                  "Tin 'naota_tim_thay' trước: nó so cả cụm từ với danh mục của sàn, còn bộ đọc "
                  "của sàn từng biến 'Quận 1' thành 'Q. 12'. Trên sàn này tinh_thanh đi vào "
                  "trường city, quan_huyen đi vào trường province. Thấy chac_chan=false hay có "
                  "ung_vien thì hỏi lại khách, không tự chọn. Số nhà và tên đường lấy từ tin "
                  "nhắn. Luôn đọc lại địa chỉ cho khách xác nhận, vì đơn đã tạo thì không sửa "
                  "được.")


async def _tool_customers(args, ctx):
    args = args or {}
    action = _arg_str(args, "action", "search").lower()
    if action == "list":
        data, problem = await _call("GET", "/v2/order/api/customers.json",
                                    query={"limit": _arg_int(args, "limit", 20, 1, 100),
                                           "page": _arg_int(args, "page", 1, 1, 10000)})
        if problem:
            return _fail(problem)
        rows = data.get("customers") if isinstance(data, dict) else None
        if not isinstance(rows, list):
            return _reply(data)
        return _reply({"total": (data or {}).get("total"),
                       "customers": [_slim_customer(c) for c in rows]})
    if action == "search":
        text = _arg_str(args, "query")
        if not text:
            return _fail("chưa có 'query' (tên hoặc số điện thoại của khách).")
        if len(re.sub(r"\D", "", text)) >= 9:
            text = _phone(text)
        rows, problem = await _search_customers(text, _arg_int(args, "limit", 20, 1, 100))
        if problem:
            return _fail(problem)
        return _reply({"so_khach": len(rows), "customers": [_slim_customer(c) for c in rows]},
                      "Luôn tìm trước khi tạo khách mới, vì sàn không cho sửa hay xoá khách. Lên "
                      "đơn cần address_id của địa chỉ giao: lấy trong dia_chi_mac_dinh hoặc "
                      "cac_dia_chi.")
    if action == "parse_address":
        return await _parse_address_action(args)
    if action == "check_address":
        result = await _verify_address(_arg_str(args, "province"), _arg_str(args, "district"),
                                       _arg_str(args, "ward"))
        return _reply(result, "ok=true nghĩa là địa chỉ đã khớp đúng tên trong danh mục của sàn: "
                              "dùng y nguyên các tên đó. ok=false thì cùng khách chọn trong "
                              "ung_vien.")
    if action == "locations":
        tree, problem = await _catalogue()
        if problem:
            return _fail(problem)
        province = _arg_str(args, "province")
        if not province:
            return _reply({"tinh_thanh": sorted(tree)},
                          "Đưa thêm province (tên tỉnh) để xem quận và phường của tỉnh đó.")
        match, options = _pick(province, list(tree), _PROVINCE_ALIASES)
        return _reply({match: tree[match]} if match else {"ung_vien_tinh": options})
    return _bad_action(["search", "list", "parse_address", "check_address", "locations"])


async def _create_customer(args, address):
    name, phone = _arg_str(args, "name"), _phone(_arg_str(args, "phone"))
    if not name or len(phone) < 9:
        return None, _fail("cần 'name' và một 'phone' hợp lệ. Mới có tin nhắn thô của khách thì "
                           "cho qua tts_customers với action=parse_address trước đã.")
    # Customers cannot be deleted on this marketplace, so the duplicate guard lives in code:
    # an existing phone number stops here unless the owner explicitly wants a second customer.
    if not _is_true(args.get("allow_duplicate")):
        rows, problem = await _search_customers(phone)
        if problem:
            return None, _fail(f"chưa tạo gì vì không kiểm được khách trùng: {problem}")
        same = [c for c in rows if _phone(c.get("phone")) == phone]
        if same:
            return None, _reply(
                {"da_tao": False, "khach_da_co": [_slim_customer(c) for c in same]},
                "Số điện thoại này đã thuộc về một khách, nên KHÔNG tạo mới. Dùng customer_id "
                "và address_id có sẵn; địa chỉ khác thì action=add_address. Thật sự cần khách "
                "thứ hai thì gọi lại với allow_duplicate=true.")
    first, *rest = name.split()
    # Name and phone go on the address too; without them the marketplace fills the recipient
    # from last_name alone and the parcel label loses the family name.
    return {"customer": {"name": name, "phone": phone, "first_name": first,
                         "last_name": " ".join(rest),
                         "addresses": [{**address, "name": name, "phone": phone}],
                         "dropship": True}}, None


async def _tool_customer_write(args, ctx):
    args = args or {}
    action = _arg_str(args, "action", "create").lower()
    raw = _arg_json(args, "raw_body")
    address = None
    if action in ("create", "add_address") and raw is None:
        result = await _verify_address(_arg_str(args, "province"), _arg_str(args, "district"),
                                       _arg_str(args, "ward"))
        if not result.get("ok"):
            return _fail("địa chỉ chưa khớp danh mục của sàn nên CHƯA tạo gì. Cùng khách chọn "
                         "lại rồi gọi lại: " + json.dumps(result, ensure_ascii=False)[:1500])
        if not _arg_str(args, "address1"):
            return _fail("chưa có 'address1' (số nhà, tên đường, thôn hoặc xóm).")
        # On TTS: city = province, province = district.
        address = {"address1": _arg_str(args, "address1"), "city": result["tinh"],
                   "province": result["quan"], "ward": result["phuong"]}

    if action == "create":
        payload = raw
        if payload is None:
            payload, early = await _create_customer(args, address)
            if early:
                return early
        data, problem = await _call("POST", "/v2/order/api/customers.json", body=payload)
        if problem:
            return _fail(problem)
        created = data.get("customer") if isinstance(data, dict) else None
        return _reply({"da_tao": True, "khach": _slim_customer(created) if created else data},
                      "Đã tạo khách. Khi lên đơn, dùng address_id trong dia_chi_mac_dinh. Sàn "
                      "không cho sửa hay xoá khách: sai địa chỉ thì add_address rồi set_default.")

    if action == "add_address":
        customer = _arg_str(args, "customer_id")
        if not customer:
            return _need("customer_id")
        if _id_problem("customer_id", customer):
            return _fail(_id_problem("customer_id", customer))
        payload = raw if raw is not None else {"address": {
            **address, "customer_id": customer, "name": _arg_str(args, "name"),
            "phone": _phone(_arg_str(args, "phone")), "dropship": True}}
        data, problem = await _call("POST", f"/v2/order/api/customers/{customer}/addresses.json",
                                    body=payload)
        if problem:
            return _fail(problem)
        added = data.get("customer_address") if isinstance(data, dict) else None
        return _reply(_slim_address(added) if added else data,
                      "Muốn đặt làm địa chỉ giao mặc định thì gọi action=set_default với "
                      "address_id này.")

    if action == "set_default":
        customer, addr_id = _arg_str(args, "customer_id"), _arg_str(args, "address_id")
        if not customer or not addr_id:
            return _fail("cần cả 'customer_id' và 'address_id'.")
        wrong = _id_problem("customer_id", customer) or _id_problem("address_id", addr_id)
        if wrong:
            return _fail(wrong)
        data, problem = await _call(
            "PUT", f"/v2/order/api/customers/{customer}/addresses/{addr_id}/default.json",
            body={})
        if problem:
            return _fail(problem)
        updated = data.get("customer_address") if isinstance(data, dict) else None
        return _reply(_slim_address(updated) if updated else data)

    return _bad_action(["create", "add_address", "set_default"])


# ---------------------------------------------------------------------------
# Tools: shipping quotes, creating and cancelling orders
# ---------------------------------------------------------------------------
_QUANTITY_RULE = ("quantity phải là số nguyên từ 1 trở lên, ví dụ 2. Không nhận 0, số âm, số lẻ "
                  "hay chữ.")


def _rate_to_line(rate, phone, seller_pays=False):
    """One shipping quote entry -> one `shipping_lines` item, in the web app's own shape.
    An entry that already looks like a shipping line (has `code`, no `service_code`) is kept."""
    if not isinstance(rate, dict):
        return None
    if "code" in rate and "service_code" not in rate:
        return rate
    title = str(rate.get("service_name") or "")
    price = rate.get("total_price")
    return {"carrier_identifier": None, "code": rate.get("service_code"),
            "delivery_category": None, "discounted_price": 0, "id": "", "phone": phone,
            "price": price, "requested_fulfillment_service_id": None,
            "source": title.split(" - ")[0], "title": title,
            "pay_by": "dropshipper" if seller_pays else None,
            "__pay_amount": price if seller_pays else None}


async def _tool_shipping_rates(args, ctx):
    args = args or {}
    payload = _arg_json(args, "raw_body")
    if payload is None:
        addr_id = _arg_str(args, "customer_address_id")
        lines = _arg_json(args, "items")
        shop = _arg_str(args, "shop_id")
        if not addr_id:
            return _fail("chưa có 'customer_address_id' (address_id của địa chỉ giao). Lấy ở "
                         "dia_chi_mac_dinh.address_id trong kết quả của tts_customers.")
        if not isinstance(lines, list) or not lines:
            return _fail("chưa có 'items': một mảng {product_id, variant_id, quantity, "
                         "dropship_selling_price}.")
        if not shop:
            return _fail("chưa có 'shop_id' (nhà cung cấp, cũng là kho gửi hàng).")
        if any(_positive_quantity(ln.get("quantity")) is None
               for ln in lines if isinstance(ln, dict)):
            return _fail(_QUANTITY_RULE)
        payload = {"rate": {
            "destination": {"customer_address_id": addr_id},
            "items": [{"product_id": ln.get("product_id"), "variant_id": ln.get("variant_id"),
                       "quantity": _positive_quantity(ln.get("quantity")),
                       "dropship_selling_price": ln.get("dropship_selling_price"),
                       "dropship": True} for ln in lines if isinstance(ln, dict)],
            "origin": {"shop_id": shop},
            "cod": _arg_str(args, "payment_method", "cod").lower() == "cod"}}
    # A quote writes nothing, so it may be resent.
    data, problem = await _call("POST", "/v2/order/api/shipping_rates.json", body=payload,
                                repeatable=True)
    if problem:
        return _fail(problem)
    rates = data.get("rates") if isinstance(data, dict) else None
    if rates is None and isinstance(data, dict) and isinstance(data.get("data"), dict):
        rates = data["data"].get("rates")
    if not isinstance(rates, list):
        return _reply(data)
    choices = [{"stt": idx, "hang_van_chuyen": r.get("service_name"), "phi": r.get("total_price"),
                "service_code": r.get("service_code")} for idx, r in enumerate(rates)]
    return _reply({"lua_chon": choices, "rates": rates},
                  "Chọn một mục trong 'rates' và đưa nguyên mục đó vào tham số 'shipping_rate' "
                  "của tts_create_order; Naota tự đổi sang dạng shipping_lines mà sàn cần. Web "
                  "của sàn mặc định lấy mục đầu tiên.")


async def _priced_lines(ctx, shop, requested, memo):
    """Check every requested line with the marketplace. Returns (lines, preview rows, sale
    total, cost total, warnings, error)."""
    lines, rows, warnings = [], [], []
    sale_total = cost_total = 0.0
    for item in requested:
        product_id = str(item.get("product_id") or "")
        variant_id = str(item.get("variant_id") or "")
        if not product_id or not variant_id:
            return None, None, 0, 0, None, "dòng hàng nào cũng cần product_id và variant_id."
        product, problem = await _fetch_product(ctx, product_id, memo)
        if problem:
            return None, None, 0, 0, None, problem
        variant = _find_variant(product, variant_id)
        if not variant:
            return None, None, 0, 0, None, (
                f"sản phẩm {product_id} không có variant {variant_id}. Variant hiện có: "
                + json.dumps(_variant_menu(product), ensure_ascii=False))
        owner = str(product.get("shop_id") or shop)
        if owner != shop:
            return None, None, 0, 0, None, (
                f"'{product.get('title')}' là hàng của shop {product.get('shop_id')}, không "
                f"phải shop {shop}. Mỗi shop phải lên một đơn riêng.")
        qty = _positive_quantity(item.get("quantity"))
        if qty is None:
            return None, None, 0, 0, None, f"dòng '{variant.get('title')}': {_QUANTITY_RULE}"
        price = item.get("dropship_selling_price")
        if _blank(price):
            return None, None, 0, 0, None, (
                f"dòng '{variant.get('title')}' chưa có dropship_selling_price.")
        if _price_or_none(price) is None:
            return None, None, 0, 0, None, (
                f"dòng '{variant.get('title')}': dropship_selling_price phải là một số lớn hơn 0.")
        cost = variant.get("dropship_price")
        if _num(price) < _num(cost):
            return None, None, 0, 0, None, (
                f"giá bán {_money(price)} thấp hơn giá nhập {_money(cost)} của "
                f"'{product.get('title')} - {variant.get('title')}'.")
        stock = variant.get("inventory_quantity")
        if stock is not None and qty > _num(stock):
            warnings.append(f"'{variant.get('title')}' đặt {qty} mà kho còn {stock}")
        sale_total += qty * _num(price)
        cost_total += qty * _num(cost)
        rows.append({"san_pham": product.get("title"), "phan_loai": variant.get("title"),
                     "so_luong": qty, "gia_ban": _money(price), "gia_nhap": _money(cost)})
        lines.append({"quantity": qty, "variant_id": variant_id, "product_id": product_id,
                      "dropship_selling_price": _num(price), "dropship": True,
                      "properties": item.get("properties")})
    return lines, rows, sale_total, cost_total, warnings, None


async def _resolve_recipient(spec):
    """Saved shipping address for an order spec. Returns (address, error)."""
    phone = _phone(spec.get("customer_phone"))
    wanted = str(spec.get("customer_address_id") or "")
    if not phone:
        return None, ("chưa biết người nhận. Đưa 'customer_phone' (thêm 'customer_address_id' "
                      "nếu khách có nhiều địa chỉ), hoặc đưa nguyên object 'shipping_address' "
                      "lấy từ tts_customers.")
    rows, problem = await _search_customers(phone)
    if problem:
        return None, problem
    matches = [c for c in rows if _phone(c.get("phone")) == phone]
    if spec.get("customer_id"):
        matches = [c for c in matches if str(c.get("id")) == str(spec["customer_id"])] or matches
    if not matches:
        return None, (f"chưa có khách nào mang số {phone}. Tạo khách bằng tts_customer_write "
                      "action=create trước.")
    if len(matches) > 1 and not spec.get("customer_id"):
        return None, ("số này thuộc về nhiều khách, hãy đưa thêm 'customer_id': "
                      + json.dumps([_slim_customer(c) for c in matches], ensure_ascii=False))
    customer = matches[0]
    addresses = list(customer.get("addresses") or [])
    if isinstance(customer.get("default_address"), dict):
        addresses.insert(0, customer["default_address"])
    chosen = next((a for a in addresses if not wanted or str(a.get("id")) == wanted), None)
    if not chosen:
        return None, (f"khách {phone} không có địa chỉ {wanted}. Địa chỉ hiện có: "
                      + json.dumps([_slim_address(a) for a in addresses], ensure_ascii=False))
    chosen = dict(chosen)
    chosen.setdefault("customer_id", customer.get("id"))
    return chosen, None


async def _build_order(ctx, spec, cart_token, memo):
    """Order body exactly as the web app sends it. Returns (order, preview, error)."""
    if not isinstance(spec, dict):
        return None, None, "mỗi đơn phải là một object"
    if isinstance(spec.get("raw_body"), dict):
        order = dict(spec["raw_body"])
        own_lines = order.get("line_items")
        if isinstance(own_lines, list) and any(
                not isinstance(ln, dict) or _positive_quantity(ln.get("quantity")) is None
                for ln in own_lines):
            return None, None, "raw_body có dòng hàng sai: " + _QUANTITY_RULE
        return order, {"raw_body": True, "shop_id": order.get("shop_id"),
                       "canh_bao": "thân đơn do bạn tự dựng, Naota không kiểm tra được gì"}, None
    if not isinstance(spec.get("dropshipper_pays_shipping"), (bool, type(None))):
        return None, None, ("'dropshipper_pays_shipping' phải là true hoặc false, không phải chữ. "
                            "Giá trị này quyết định ai trả phí ship nên Naota không đoán.")
    shop = str(spec.get("shop_id") or "").strip()
    if not shop:
        return None, None, ("đơn nào cũng cần 'shop_id'. Mỗi nhà cung cấp là MỘT đơn; giỏ "
                            "nhiều shop thì đưa mảng 'orders'.")
    requested = [ln for ln in (spec.get("line_items") or []) if isinstance(ln, dict)]
    if not requested:
        return None, None, f"đơn của shop {shop} chưa có 'line_items'."
    lines, rows, sale_total, cost_total, warnings, problem = await _priced_lines(
        ctx, shop, requested, memo)
    if problem:
        return None, None, problem

    payment = str(spec.get("payment_method") or "cod").lower()
    discounts = [{"price_rule": rid} for rid in (spec.get("price_rule_ids") or [])] or \
        [d for d in (spec.get("discount_codes") or []) if isinstance(d, dict)]
    order = {"dropship": True, "note": str(spec.get("note") or ""), "shop_id": shop,
             "line_items": lines, "payment_method": payment, "discount_codes": discounts}
    token = spec.get("cart_token") or cart_token
    if token:
        order["cart_token"] = token
    if spec.get("source_name"):
        order["source_name"] = spec["source_name"]

    supplier = ((memo.get(lines[0]["product_id"]) or {}).get("shop") or {}).get("name")
    preview = {"shop_id": shop, "nha_cung_cap": supplier, "hang": rows,
               "thanh_toan": payment, "ghi_chu": order["note"]}

    if spec.get("marketplace") or spec.get("source_identifier"):
        # An order coming from another marketplace (TikTok Shop...) has customer=null and the
        # other marketplace's order code.
        order.update(customer=None, source_identifier=str(spec.get("source_identifier") or ""),
                     shipping={"method": "marketplace", "pay_by": "buyer", "price": 0,
                               "carrier": str(spec.get("marketplace") or "marketplace")})
        preview.update(nguoi_nhan="đơn từ sàn khác", ma_don_san_kia=order["source_identifier"],
                       tien_hang=_money(sale_total), lai_uoc_tinh=_money(sale_total - cost_total))
        if warnings:
            preview["canh_bao"] = warnings
        return order, preview, None

    address = spec.get("shipping_address") if isinstance(spec.get("shipping_address"), dict) \
        else None
    if not address:
        address, problem = await _resolve_recipient(spec)
        if problem:
            return None, None, problem
    customer_id = str(spec.get("customer_id") or address.get("customer_id") or "")
    if not customer_id or not address.get("id"):
        return None, None, ("địa chỉ giao phải là một địa chỉ ĐÃ LƯU của khách, có đủ id và "
                            "customer_id. Hãy chép nguyên object đó từ kết quả tts_customers.")
    recipient = str(spec.get("recipient_name") or "").strip()
    if recipient:
        # A saved address with a wrong name (made before pack 1.1.1 or on the web app) gets the
        # right recipient for THIS order, without recreating the customer.
        address = {**address, "name": recipient}
    order.update(customer={"id": customer_id}, shipping_address=address)

    seller_pays = _is_true(spec.get("dropshipper_pays_shipping"))
    if isinstance(spec.get("shipping_rate"), dict):
        candidates = [spec["shipping_rate"]]
    elif isinstance(spec.get("shipping_lines"), list):
        candidates = spec["shipping_lines"]
    else:
        candidates = []
    shipping = [ln for ln in (_rate_to_line(c, address.get("phone"), seller_pays)
                              for c in candidates) if ln]
    if not shipping:
        return None, None, (f"đơn của shop {shop} chưa có phí ship. Hỏi phí bằng "
                            "tts_shipping_rates, chọn một mục trong 'rates' và đặt vào "
                            "tham số 'shipping_rate'.")
    order["shipping_lines"] = shipping
    fee = sum(_num(ln.get("price")) for ln in shipping)
    street = (address.get("address1"), address.get("ward"), address.get("province"),
              address.get("city"))
    preview.update(
        nguoi_nhan=address.get("name"), sdt=address.get("phone"),
        dia_chi=", ".join(str(part) for part in street if part),
        van_chuyen=shipping[0].get("title"), phi_ship=_money(fee),
        ai_tra_ship="bạn (trừ vào lãi)" if seller_pays else "khách (cộng vào tiền thu hộ)",
        tien_hang=_money(sale_total),
        khach_tra_uoc_tinh=_money(sale_total + (0 if seller_pays else fee)),
        tien_nhap=_money(cost_total),
        lai_uoc_tinh=_money(sale_total - cost_total - (fee if seller_pays else 0)))
    if warnings:
        preview["canh_bao"] = warnings
    return order, preview, None


def _created_order(data):
    """The new order from the create response: top level `order` (what the web app reads),
    with `data.order` as a fallback."""
    if not isinstance(data, dict):
        return None
    found = data.get("order")
    if not isinstance(found, dict) and isinstance(data.get("data"), dict):
        found = data["data"].get("order")
    return found if isinstance(found, dict) else None


# --- the account behind the connection --------------------------------------------------------
_ACCOUNT_TTL = 600
_PROFILE_LAYERS = ("data", "user", "profile", "dropship_profile")
_ID_CLAIMS = ("user_id", "userId", "uid")


def _token_claims(token) -> dict:
    """The user id claims of a JWT, only used to tell two accounts apart."""
    try:
        payload = str(token).split(".")[1]
        claims = json.loads(urlsafe_b64decode((payload + "=" * (-len(payload) % 4)).encode()))
    except Exception:
        return {}
    if not isinstance(claims, dict):
        return {}
    return {name: str(claims[name]) for name in _ID_CLAIMS if not _blank(claims.get(name))}


async def _account_info(key) -> dict:
    """{"ten": name to show, "id": marketplace id or "", "claims": ...} of the active account."""
    kept, at = _account_cache.get(key) or (None, 0.0)
    if kept and time.time() - at < _ACCOUNT_TTL:
        return kept
    conn = _active_connection() or {}
    label = str(conn.get("label") or conn.get("id") or "TTS Dropship")
    info = {"ten": label, "id": "",
            "claims": _token_claims(_connection_secrets(conn).get("access_token") if conn else "")}
    data, problem = await _call("GET", "/v1/user/dropship-profile/me")
    layers = [data] if isinstance(data, dict) else []
    for layer in layers:   # grows while it is walked: data -> data.data -> data.data.user ...
        layers.extend(layer[name] for name in _PROFILE_LAYERS if isinstance(layer.get(name), dict))
    for names in (_ID_CLAIMS, ("id",)):
        info["id"] = info["id"] or next(
            (str(layer[n]) for layer in layers for n in names if not _blank(layer.get(n))), "")
    name = next((str(layer[n]) for n in ("shop_name", "full_name", "name", "display_name",
                                         "username", "phone")
                 for layer in layers if isinstance(layer.get(n), (str, int)) and layer[n]), "")
    if name and name != label:
        info["ten"] = f"{label} ({name})"
    if problem:
        return info   # shown now, asked again next time
    _account_cache[key] = (info, time.time())
    return info


def _other_account(one, two) -> bool:
    """True only when two orders provably belong to different marketplace accounts. In doubt they
    count as the same account, because then the duplicate guard stays on."""
    one, two = one if isinstance(one, dict) else {}, two if isinstance(two, dict) else {}
    if one.get("id") and two.get("id"):
        return one["id"] != two["id"]
    left, right = one.get("claims") or {}, two.get("claims") or {}
    return any(name in left and name in right and left[name] != right[name]
               for name in _ID_CLAIMS)


# --- files: previews and order records --------------------------------------------------------
def _digest(value) -> str:
    return sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def _folder(ctx, name) -> Path:
    folder = Path(ctx.data_dir) / name
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _write_new(path, record) -> bool:
    """Create `path` with `record` and force it to disk. False when the file already exists: the
    operating system lets exactly one creator win, across tasks, threads and processes."""
    try:
        handle = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        return False
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            json.dump(record, out, ensure_ascii=False)
            out.flush()
            os.fsync(out.fileno())
        if os.name == "posix":   # there the new file name has to be flushed too
            folder = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(folder)
            finally:
                os.close(folder)
    except BaseException:
        # Nothing has been sent yet, so a half written record may go.
        path.unlink(missing_ok=True)
        raise
    return True


def _rewrite(path, record) -> bool:
    """Replace a record in one step. False when the disk refuses; the old record then stays."""
    draft = path.with_name(f"{path.name}.{uuid4().hex}.tmp")
    try:
        with open(draft, "w", encoding="utf-8") as out:
            json.dump(record, out, ensure_ascii=False)
            out.flush()
            os.fsync(out.fileno())
        for left in range(4, -1, -1):
            try:
                os.replace(draft, path)
                return True
            except PermissionError:   # Windows: somebody is reading the file right now
                if not left:
                    raise
                time.sleep(0.02)
    except OSError:
        draft.unlink(missing_ok=True)
    return False


def _read_records(folder, pattern) -> list:
    """[(path, record)]. An unreadable file counts as an order of unknown outcome."""
    rows = []
    for path in sorted(folder.glob(pattern)):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            continue
        except (OSError, ValueError):
            record = None
        if not isinstance(record, dict):
            try:
                record = {"state": "unknown", "at": path.stat().st_mtime}
            except OSError:
                continue
        rows.append((path, record))
    return rows


def _tidy(ctx):
    """Delete old previews and old finished orders. Orders of unknown outcome are never deleted."""
    now = time.time()
    old = [path for path, rec in _read_records(_folder(ctx, "previews"), "*.json")
           if now - _num(rec.get("at")) > 24 * 3600]
    old += [path for path, rec in _read_records(_folder(ctx, "orders"), "*.json")
            if rec.get("state") in _CLOSED and now - _num(rec.get("at"), now) > _RECORD_KEEP]
    for path in old:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass


# --- previews -----------------------------------------------------------------------------------
_MONEY_KEYS = ("hang", "tien_hang", "phi_ship", "khach_tra_uoc_tinh", "tien_nhap", "lai_uoc_tinh")
_SHIP_KEYS = ("shipping_lines", "shipping", "discount_codes")
_PEOPLE_KEYS = ("customer", "shipping_address")


def _preview_parts(key, orders, previews) -> dict:
    """Hashes of what the owner approves, by part, so a refusal can name the part that changed.
    The cart token is left out: it says nothing about the order and changes with the cart."""
    def pick(order, names):
        return {n: ({k: v for k, v in order[n].items() if k not in ("created_at", "updated_at")}
                    if isinstance(order[n], dict) else order[n]) for n in names if n in order}

    used = {"line_items", "cart_token", *_SHIP_KEYS, *_PEOPLE_KEYS}
    return {
        "tài khoản": _digest(key),
        "hàng, số lượng hoặc giá": _digest([[o.get("line_items"), {k: p.get(k) for k in _MONEY_KEYS}]
                                            for o, p in zip(orders, previews)]),
        "người nhận hoặc địa chỉ": _digest([pick(o, _PEOPLE_KEYS) for o in orders]),
        "phí ship hoặc khuyến mãi": _digest([pick(o, _SHIP_KEYS) for o in orders]),
        "nhà cung cấp, cách trả tiền hoặc ghi chú": _digest(
            [{k: v for k, v in o.items() if k not in used} for o in orders]),
    }


def _save_preview(ctx, parts) -> str:
    token = uuid4().hex[:16]
    _write_new(_folder(ctx, "previews") / f"{token}.json",
               {"digest": _digest(parts), "parts": parts, "at": time.time()})
    return token


def _use_preview(ctx, parts, token) -> str:
    """Spend the stored preview of exactly this order. Returns why it cannot be spent, or an empty
    string. Deleting the file is the act of spending, so one preview confirms one time only."""
    how = (" Gọi lại tts_create_order KHÔNG có confirm để xem trước, đọc lại cho người dùng, họ "
           "đồng ý thì mới gọi với confirm=true.")
    now, want = time.time(), _digest(parts)
    live = [(path, rec) for path, rec in _read_records(_folder(ctx, "previews"), "*.json")
            if 0 <= now - _num(rec.get("at")) < _PREVIEW_TTL]
    if token:
        chosen = next(((p, r) for p, r in live if p.stem == str(token)), None)
        if chosen is None:
            return "mã xem trước (preview_token) không có, đã dùng rồi hoặc đã quá 30 phút." + how
        if chosen[1].get("digest") != want:
            before = chosen[1].get("parts") or {}
            changed = [name for name in parts if parts[name] != before.get(name)]
            return "đơn đã khác bản xem trước ở phần: " + "; ".join(changed) + "." + how
    else:
        same = [(p, r) for p, r in live if r.get("digest") == want]
        if not same:
            return ("chưa có bản xem trước nào khớp đúng đơn này trong 30 phút qua (chưa xem, hoặc "
                    "hàng, giá, địa chỉ, phí ship hay tài khoản đã đổi)." + how)
        chosen = max(same, key=lambda item: _num(item[1].get("at")))
    try:
        chosen[0].unlink()
    except OSError:
        return "bản xem trước này vừa được dùng ở một lần gọi khác." + how
    for path, rec in live:
        if rec.get("digest") == want:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
    return ""


# --- order records: one file per attempt, written before the order is sent -----------------------
# State of a record: sending -> done | refused | unknown; unknown -> done | closed (the owner let a
# new attempt go). A crash leaves "sending" behind, which is read as unknown.
_CLOSED = ("done", "refused", "closed")
_LOOK_PAGES = 5
# How far before the sending time an order may be dated and still be taken for ours (clocks differ).
_CLOCK_SLACK = 1800


def _order_code(order) -> str:
    return str(order.get("source_identifier") or "").strip().lower()


def _line_counts(lines):
    """{variant id: quantity}, or None when some line does not say."""
    counts = {}
    for line in lines if isinstance(lines, list) else []:
        variant = str((line or {}).get("variant_id") or "") if isinstance(line, dict) else ""
        qty = _positive_quantity(line.get("quantity")) if variant else None
        if qty is None:
            return None
        counts[variant] = counts.get(variant, 0) + qty
    return counts or None


def _order_facts(order) -> dict:
    """What makes two orders the same order: supplier, customer, goods and the order code of the
    other marketplace. Price, shipping and note are left out on purpose: after a lost answer, the
    same order with another shipping fee is still a second order."""
    address = order.get("shipping_address") if isinstance(order.get("shipping_address"), dict) \
        else {}
    buyer = order.get("customer") if isinstance(order.get("customer"), dict) else {}
    facts = {"shop": str(order.get("shop_id") or ""), "code": _order_code(order),
             "customer": str(buyer.get("id") or address.get("customer_id") or ""),
             "phone": _phone(address.get("phone") or buyer.get("phone")),
             "lines": _line_counts(order.get("line_items"))}
    person = facts["customer"] or facts["phone"]
    if facts["lines"]:
        same = [facts["shop"], person, sorted(facts["lines"].items()), facts["code"]]
    else:
        same = {k: v for k, v in order.items() if k != "cart_token"}
    facts["content"] = _digest(same)[:40]
    facts["who"] = _digest([facts["shop"], person])[:40] if person else ""
    return facts


def _attempts(ctx, facts) -> list:
    """[(number, path, record)] of every earlier attempt at the same order."""
    return [(int(path.stem.rpartition("-")[2]), path, rec) for path, rec in
            _read_records(_folder(ctx, "orders"), f"{facts['content']}-[0-9][0-9][0-9][0-9].json")]


def _moments(value) -> list:
    """Possible Unix times of a date from the marketplace. A date without a time zone could be
    either Vietnam time or UTC, so both readings are returned."""
    if isinstance(value, bool) or _blank(value):
        return []
    number = _num(value, math.nan)
    if math.isfinite(number):
        return [number / 1000 if number > 1e11 else number]
    try:
        moment = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
        if moment.tzinfo:
            return [moment.timestamp()]
        return [moment.replace(tzinfo=timezone(timedelta(hours=h))).timestamp() for h in (0, 7)]
    except (ValueError, OverflowError, OSError):
        return []


def _match_order(row, facts, floor) -> str:
    """Is this order from the marketplace's list the one we sent? "yes", "no" or "maybe"."""
    sure = True
    shop = str(row.get("shop_id") or "")
    if shop and facts["shop"] and shop != facts["shop"]:
        return "no"
    if not shop:
        sure = False
    buyer = row.get("customer") if isinstance(row.get("customer"), dict) else {}
    address = row.get("shipping_address") if isinstance(row.get("shipping_address"), dict) else {}
    if facts["code"]:
        code = _order_code(row)
        if code:
            if code != facts["code"]:
                return "no"
            return "yes" if sure else "maybe"
        if "source_identifier" in row and buyer.get("id"):
            return "no"     # a direct order: it has a customer and no foreign code
        sure = False
    moments = _moments(row.get("created_at"))
    if moments and max(moments) < floor:
        return "no"
    if not moments:
        sure = False
    phones = {_phone(p) for p in (buyer.get("phone"), address.get("phone")) if p}
    if facts["customer"] and buyer.get("id"):
        if str(buyer["id"]) != facts["customer"]:
            return "no"
    elif facts["phone"] and phones:
        if facts["phone"] not in phones:
            return "no"
    elif not facts["code"]:
        sure = False
    counts = _line_counts(row.get("line_items"))
    if counts is None or facts["lines"] is None:
        sure = False
    elif counts != facts["lines"]:
        return "no"
    return "yes" if sure else "maybe"


async def _look_up(ctx, facts, since):
    """Search the marketplace's own order list for an order sent at `since` or later. Returns
    ({"found", "maybe"}, error). An error means the list could not be read far enough back, so
    nothing may be concluded from it."""
    floor = since - _CLOCK_SLACK
    ours = {str(rec[name]) for _, rec in _read_records(_folder(ctx, "orders"), "*.json")
            if rec.get("state") == "done" for name in ("order_id", "ma_don") if rec.get(name)}
    seen, hits = set(), {"yes": [], "maybe": [], "no": []}
    newest_first, previous = True, math.inf
    for page in range(1, _LOOK_PAGES + 1):
        data, problem = await _run_query(ctx, "OrderListQuery", {"query": _query_string(
            {"buyer_status": "any", "page": page, "limit": 100, "dropship": "true"})})
        if problem:
            return None, problem
        box = data.get("orders") if isinstance(data, dict) else None
        rows = box.get("items") if isinstance(box, dict) else None
        paging = box.get("extensions") if isinstance(box, dict) else None
        paging = paging if isinstance(paging, dict) else {}
        if rows is None and _whole_number(paging.get("totalItems")) == 0:
            rows = []
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            return None, "sàn trả về danh sách đơn không đúng dạng"
        fresh = [row for row in rows if str(row.get("id")) not in seen]
        too_old = bool(rows)
        for row in fresh:
            seen.add(str(row.get("id")))
            moments = _moments(row.get("created_at"))
            if not moments or max(moments) >= floor:
                too_old = False
            if moments:
                newest_first = newest_first and max(moments) <= previous
                previous = max(moments)
            if str(row.get("id")) in ours or str(row.get("name")) in ours:
                continue
            hits[_match_order(row, facts, floor)].append(row)
        pages = _whole_number(paging.get("totalPages"))
        ended = not rows or (pages is not None and page >= pages) or (too_old and newest_first)
        if hits["yes"] or ended:
            return {"found": hits["yes"], "maybe": hits["maybe"]}, None
        if not fresh:
            break
    return None, "danh sách đơn quá dài, Naota chưa xem lùi được tới lúc gửi đơn"


def _slim_found(row) -> dict:
    return {"ma_don": row.get("name") or row.get("id"), "order_id": row.get("id"),
            "tao_luc": row.get("created_at"), "trang_thai": row.get("status_label"),
            "tong_tien": row.get("total_price")}


def _clock(moment) -> str:
    """Hour and date in Vietnam time, whatever the server's own time zone is."""
    return datetime.fromtimestamp(moment, timezone(timedelta(hours=7))).strftime("%H:%M ngày %d/%m")


_CHECK_FIRST = ("Hãy mở https://dropship.thitruongsi.com/orders để xem đơn đó có chưa. ")


async def _check_previous(ctx, facts, info, args):
    """Decide whether this order may be sent. Returns (result row or None, attempt number, records
    to close when it is sent). A row means: do not send."""
    attempts = _attempts(ctx, facts)
    number = max((n for n, _, _ in attempts), default=0) + 1
    mine = [(path, rec) for _, path, rec in attempts
            if not _other_account(rec.get("account"), info)]

    def stop(text, **extra):
        return {"shop_id": facts["shop"], "ok": False, "loi": text, **extra}, number, []

    if any(str(path) in _sending_now for path, _ in mine):
        return stop("đúng đơn này đang được gửi ở một lần gọi khác. Chờ kết quả lần đó, đừng gọi "
                    "lại.")
    pending = [(path, rec) for path, rec in mine if rec.get("state") not in _CLOSED]
    if pending:
        first = min(_num(rec.get("at")) for _, rec in pending)
        last = max(_num(rec.get("at")) for _, rec in pending)
        sent = f"Đơn này đã được gửi lúc {_clock(last)} mà không rõ sàn có nhận không. "
        looked, problem = await _look_up(ctx, facts, first)
        if problem:
            return stop(sent + f"Naota chưa xem lại được danh sách đơn trên sàn ({problem}) nên "
                        "KHÔNG gửi lại, để khỏi ra hai đơn. " + _CHECK_FIRST, chua_ro=True)
        if looked["found"]:
            order = looked["found"][0]
            for path, rec in pending:
                _rewrite(path, {**rec, "state": "done", "done_at": time.time(),
                                "ma_don": order.get("name"), "order_id": order.get("id")})
            slim = _slim_found(order)
            row = {"shop_id": facts["shop"], "ok": True, **slim, "tim_thay_tren_san": True,
                   "giai_thich": sent + "Naota vừa xem lại và thấy đơn đã có trên sàn, nên không "
                                        "gửi thêm.", "order": order}
            if len(looked["found"]) > 1:
                row["CANH_BAO"] = ("Trên sàn có NHIỀU đơn giống nhau, hãy xem có đơn nào thừa "
                                   "không: " + ", ".join(str(_slim_found(o)["ma_don"])
                                                         for o in looked["found"]))
            return row, number, []
        if looked["maybe"]:
            return stop(sent + "Trên sàn có đơn trông giống nhưng Naota không chắc, nên KHÔNG gửi "
                        "lại. " + _CHECK_FIRST + "Nếu thật sự chưa có thì lên đơn này trên web của "
                        "sàn.", chua_ro=True,
                        co_the_la=[_slim_found(o) for o in looked["maybe"][:5]])
        ready = last + _UNKNOWN_WAIT
        if time.time() < ready:
            return stop(sent + "Naota vừa xem lại mà chưa thấy đơn, nhưng sàn có thể hiện đơn mới "
                        "chậm, nên chưa kết luận được và KHÔNG gửi lại. " + _CHECK_FIRST
                        + f"Sau {_clock(ready)} hãy thử lại.", chua_ro=True)
        if not _is_true(args.get("create_again_after_check")):
            return stop(sent + "Đã chờ đủ lâu và vừa xem lại, trong danh sách vẫn chưa có đơn này. "
                        "Naota KHÔNG tự gửi lại. " + _CHECK_FIRST + "Người dùng tự xem, thấy chưa "
                        "có và muốn gửi thêm lần nữa thì xem trước lại, rồi gọi với confirm=true "
                        "và create_again_after_check=true.", chua_ro=True)
        return None, number, pending

    window = _REPEAT_WINDOW_CODED if facts["code"] else _REPEAT_WINDOW
    done = [rec for _, rec in mine if rec.get("state") == "done"
            and time.time() - _num(rec.get("done_at") or rec.get("at")) < window]
    if done and not _is_true(args.get("allow_repeat")):
        rec = done[-1]
        when = _clock(_num(rec.get("done_at") or rec.get("at")))
        code = rec.get("ma_don") or rec.get("order_id")
        why = "Mã đơn bên sàn kia đã được lên đơn rồi" if facts["code"] \
            else "đơn giống hệt (cùng khách, cùng hàng) đã được tạo cách đây ít phút"
        return stop(f"{why} (mã {code}, lúc {when}), nên bỏ qua để khỏi ra hai đơn. Khách thật sự "
                    "đặt thêm thì xem trước lại rồi gọi với allow_repeat=true.", ma_don_cu=code)
    return None, number, []


async def _send_order(ctx, order, facts, info, number, closing) -> dict:
    """Write the record, then send the order once. Returns the result row."""
    row = {"shop_id": order.get("shop_id"), "ok": False}
    path = _folder(ctx, "orders") / f"{facts['content']}-{number:04d}.json"
    record = {"state": "sending", "at": time.time(), "shop": facts["shop"], "who": facts["who"],
              "code": facts["code"], "account": {"id": info["id"], "claims": info["claims"]}}
    _sending_now.add(str(path))
    try:
        try:
            claimed = _write_new(path, record)
        except OSError as exc:
            return {**row, "loi": f"không ghi được sổ đơn trên máy ({type(exc).__name__}) nên Naota "
                                  "CHƯA gửi đơn. Hãy kiểm ổ đĩa còn chỗ và cho phép ghi."}
        if not claimed:
            return {**row, "loi": "đúng đơn này vừa được gửi ở một lần gọi khác nên bỏ qua, để khỏi "
                                  "ra hai đơn. Xem tts_orders action=list."}
        for old_path, old in closing:
            _rewrite(old_path, {**old, "state": "closed"})
        try:
            data, problem = await _call("POST", "/v2/order/api/orders.json", body={"order": order},
                                        once=True)
        except Exception as exc:
            data, problem = None, _Problem(f"Lỗi lúc đang gửi đơn ({type(exc).__name__}). "
                                           + _UNKNOWN_STATE, "unknown")
        made = _created_order(data) or {}
        code = made.get("name") or made.get("id")
        if not problem and not code:
            problem = _Problem("Sàn trả lời nhưng không kèm mã đơn. " + _UNKNOWN_STATE, "unknown")
        if not problem:
            _rewrite(path, {**record, "state": "done", "done_at": time.time(), "ma_don": code,
                            "order_id": made.get("id")})
            return {"shop_id": order.get("shop_id"), "ok": True, "ma_don": code,
                    "order_id": made.get("id"), "trang_thai": made.get("status_label"),
                    "tong_tien": made.get("total_price"), "order": made}
        unclear = getattr(problem, "outcome", "unknown") == "unknown"
        _rewrite(path, {**record, "state": "unknown" if unclear else "refused"})
        row["loi"] = str(problem)
        if unclear:
            row["chua_ro"] = True
            row["loi"] += (" ĐƠN CÓ THỂ ĐÃ CÓ TRÊN SÀN. " + _CHECK_FIRST + "Naota đã ghi nhớ và sẽ "
                           "không gửi lại đơn này khi chưa xem lại danh sách đơn.")
        return row
    finally:
        _sending_now.discard(str(path))


def _standing_warnings(ctx, facts, info) -> list:
    """What the owner should know before approving: an order that may already exist."""
    out = []
    for path, rec in _read_records(_folder(ctx, "orders"), "*.json"):
        if rec.get("state") in _CLOSED or _other_account(rec.get("account"), info):
            continue
        if path.stem.rpartition("-")[0] == facts["content"]:
            out.append(f"Đơn này đã gửi lúc {_clock(_num(rec.get('at')))} mà KHÔNG RÕ sàn có nhận "
                       "không. " + _CHECK_FIRST)
        elif facts["who"] and rec.get("who") == facts["who"]:
            out.append(f"Khách này có một đơn khác của cùng shop, gửi lúc "
                       f"{_clock(_num(rec.get('at')))}, chưa rõ sàn có nhận không. " + _CHECK_FIRST)
    return out


async def _tool_create_order(args, ctx):
    args = args or {}
    # Every request of this call must go to one account, even if the owner changes the connection
    # halfway: _send_block stops at the first request that would go elsewhere.
    key = _active_key()
    pin = _pinned.set(key)
    try:
        return await _create_orders(args, ctx, key)
    finally:
        _pinned.reset(pin)


async def _create_orders(args, ctx, key):
    confirmed = _is_true(args.get("confirm"))
    if confirmed and _origin_problem():
        return _fail(_origin_problem())
    many = _arg_json(args, "orders")
    specs = many if isinstance(many, list) and many else [args]
    cart_token = ""
    if not all(isinstance(s, dict) and (s.get("cart_token") or s.get("raw_body")) for s in specs):
        # The web app always sends the cart token; fetch it so the model need not.
        cart, problem = await _load_cart()
        if not problem and isinstance(cart, dict):
            cart_token = cart.get("token") or ""
    memo, orders, previews = {}, [], []
    for spec in specs:
        order, preview, problem = await _build_order(ctx, spec, cart_token, memo)
        if problem:
            return _fail(problem + " Chưa có đơn nào được tạo.")
        orders.append(order)
        previews.append(preview)
    facts = [_order_facts(order) for order in orders]
    if len({f["content"] for f in facts}) < len(facts):
        return _fail("trong lượt này có hai đơn giống hệt nhau (cùng shop, cùng khách, cùng hàng). "
                     "Hãy gộp thành một đơn và tăng số lượng. Chưa có đơn nào được tạo.")
    info = await _account_info(key)
    parts = _preview_parts(key, orders, previews)

    if not confirmed:
        for preview, fact in zip(previews, facts):
            notices = _standing_warnings(ctx, fact, info)
            if notices:
                preview["DON_CHUA_RO"] = notices
        try:
            _tidy(ctx)
            token = _save_preview(ctx, parts)
        except OSError as exc:
            return _fail(f"không ghi được bản xem trước xuống máy ({type(exc).__name__}). Hãy kiểm "
                         "ổ đĩa còn chỗ và cho phép ghi. Chưa có đơn nào được tạo.")
        hint = "" if isinstance(args.get("confirm"), (bool, type(None))) else (
            " Lần này confirm được gửi dạng chữ hoặc số nên không tính; phải là true thật.")
        return _reply({"so_don_se_tao": len(orders), "tai_khoan": info["ten"], "cac_don": previews,
                       "da_thuc_thi": False, "preview_token": token,
                       "xem_truoc_dung_toi": _clock(time.time() + _PREVIEW_TTL)},
                      "ĐÂY CHỈ LÀ BẢN XEM TRƯỚC, chưa tạo đơn nào. Hãy đọc lại cho người dùng: "
                      "tài khoản bán, tên, số điện thoại, địa chỉ đủ, từng món, phí ship, tổng "
                      "khách trả và lãi. Sàn không cho sửa đơn đã tạo, chỉ có huỷ rồi lên lại. "
                      "Người dùng đồng ý thì gọi lại với ĐÚNG các tham số này, thêm confirm=true "
                      "và preview_token ở trên. Đổi bất cứ gì, hoặc để quá 30 phút, thì phải xem "
                      "trước lại." + hint)

    checks = [await _check_previous(ctx, fact, info, args) for fact in facts]
    results = [row for row, _, _ in checks]
    sent_any = False
    if None in results:
        try:
            problem = _use_preview(ctx, parts, args.get("preview_token"))
        except OSError as exc:
            problem = f"không đọc được bản xem trước trên máy ({type(exc).__name__})."
        if problem and all(row is None for row in results):
            return _fail(problem + " Chưa có đơn nào được tạo.")
        for idx, (row, number, closing) in enumerate(checks):
            if row is not None:
                continue
            if problem:
                results[idx] = {"shop_id": facts[idx]["shop"], "ok": False, "loi": problem}
                continue
            results[idx] = await _send_order(ctx, orders[idx], facts[idx], info, number, closing)
            sent_any = True
            if results[idx].get("chua_ro"):
                problem = ("chưa gửi, vì đơn ngay trước nó không rõ kết quả. Xem lại đơn trước đã, "
                           "rồi xem trước và lên riêng đơn này.")
    done = sum(1 for r in results if r["ok"])
    if done == len(results) and not any(r.get("tim_thay_tren_san") for r in results):
        note = "Đã tạo xong mọi đơn. Muốn xem lãi thật thì dùng tts_orders action=get."
    elif done == len(results):
        note = ("Mọi đơn đều đã có trên sàn. Đơn có tim_thay_tren_san là đơn của lần gửi trước, "
                "Naota tìm thấy chứ không gửi thêm.")
    elif any(r.get("chua_ro") for r in results):
        note = ("CÓ ĐƠN KHÔNG RÕ KẾT QUẢ: đơn có thể ĐÃ nằm trên sàn. TUYỆT ĐỐI không tạo lại bằng "
                "cách khác. Báo người dùng mở trang đơn hàng của sàn để xem, và đọc nguyên phần "
                "'loi' cho họ.")
    else:
        note = ("CÓ ĐƠN BỊ LỖI. Những đơn đã tạo là đơn THẬT và không tự huỷ, nên đừng gọi lại cả "
                "lượt. Xem lỗi của từng shop, kiểm tts_orders action=list, rồi chỉ lên lại shop "
                "nào báo ok=false.")
    return _reply({"da_thuc_thi": sent_any, "tai_khoan": info["ten"], "thanh_cong": done,
                   "that_bai": len(results) - done, "chi_tiet": results}, note,
                  ok=done == len(results))


async def _tool_cancel_order(args, ctx):
    args = args or {}
    order_id, reason = _arg_str(args, "order_id"), _arg_str(args, "reason")
    if not order_id:
        return _need("order_id")
    if _id_problem("order_id", order_id):
        return _fail(_id_problem("order_id", order_id))
    if not reason:
        return _fail("chưa có 'reason' (sàn bắt buộc ghi lý do huỷ).")
    if not _is_true(args.get("confirm")):
        return _reply({"se_huy_don": order_id, "ly_do": reason, "da_thuc_thi": False},
                      "Chưa huỷ gì, đây chỉ là bản xem trước. Huỷ rồi thì không khôi phục được, "
                      "và huỷ nhiều sẽ làm giảm uy tín tài khoản bán. Chắc chắn rồi thì gọi lại "
                      "với confirm=true.")
    return await _answer(await _call(
        "POST", f"/v2/order/api/orders/{order_id}/confirmed_cancelled.json",
        body={"order": {"id": order_id, "confirm_status": "cancelled",
                        "confirm_cancelled_reason": reason}}), "Đã gửi lệnh huỷ đơn.")


# ---------------------------------------------------------------------------
# Tools: reading orders, rating and complaints
# ---------------------------------------------------------------------------
_BUYER_STATUSES = ("any", "wait_confirm", "wait_checkout", "wait_pickup", "in_transit",
                   "delivered", "wait_rate", "rated", "cancelled")


async def _tool_orders(args, ctx):
    args = args or {}
    action = _arg_str(args, "action", "list").lower()
    if action == "list":
        status = _arg_str(args, "buyer_status", "any")
        if status not in _BUYER_STATUSES:
            return _fail("buyer_status chỉ nhận: " + ", ".join(_BUYER_STATUSES))
        qs = _query_string({"buyer_status": status, "query": _arg_str(args, "query"),
                            "page": _arg_int(args, "page", 1, 1, 10000),
                            "limit": _arg_int(args, "limit", 20, 1, 100), "dropship": "true"})
        return await _answer(await _run_query(ctx, "OrderListQuery", {"query": qs}),
                             "total_price là số tiền khách trả, dropship_profit là lãi của đơn. "
                             "Muốn xem chi tiết và hoa hồng thì dùng action=get.")
    if action not in ("get", "tracking"):
        return _bad_action(["list", "get", "tracking"])
    order_id = _arg_str(args, "order_id")
    if not order_id:
        return _need("order_id")
    if _id_problem("order_id", order_id):
        return _fail(_id_problem("order_id", order_id))
    if action == "get":
        return await _answer(await _call("GET", f"/v2/order/api/orders/{order_id}.json"),
                             "Khối hoa hồng trong đơn có: tổng giá bán, tổng giá nhà cung cấp, "
                             "lãi bán hàng, tổng thưởng, phí ship bạn tài trợ và tổng lợi nhuận. "
                             "Đó mới là lãi thật của đơn.")
    return await _answer(await _call("GET",
                                     f"/v2/order/api/orders/{order_id}/fulfillment_events.json"))


async def _tool_order_action(args, ctx):
    args = args or {}
    action = _arg_str(args, "action").lower()
    order_id = _arg_str(args, "order_id")
    if not order_id:
        return _need("order_id")
    if _id_problem("order_id", order_id):
        return _fail(_id_problem("order_id", order_id))
    if action == "rate":
        stars = _arg_int(args, "rating", 5, 1, 5)
        text = _arg_str(args, "content")
        if not _is_true(args.get("confirm")):
            return _reply({"se_danh_gia_don": order_id, "so_sao": stars, "noi_dung": text,
                           "da_thuc_thi": False},
                          "Chưa gửi gì, đây chỉ là bản xem trước. Mỗi đơn chỉ đánh giá được MỘT "
                          "lần, không sửa lại được, và đánh giá sẽ mở khoá tiền đối soát của đơn. "
                          "Chắc chắn rồi thì gọi lại với confirm=true.")
        payload = _arg_json(args, "raw_body") or {"order_id": order_id, "rating": stars,
                                                  "content": text}
        return await _answer(await _call("POST", "/v1/review/ratings", body=payload),
                             "Đã gửi đánh giá.")
    if action == "ticket":
        problem_text = _arg_str(args, "description")
        kind = _arg_str(args, "type", "other")
        if not problem_text:
            return _fail("chưa có 'description' (đơn này gặp chuyện gì).")
        if not _is_true(args.get("confirm")):
            return _reply({"se_mo_khieu_nai_cho_don": order_id, "loai": kind,
                           "mo_ta": problem_text, "da_thuc_thi": False},
                          "Chưa gửi gì, đây chỉ là bản xem trước. Khiếu nại đã gửi thì cả sàn lẫn "
                          "nhà cung cấp đều thấy. Chắc chắn rồi thì gọi lại với confirm=true. Gói "
                          "này chưa đính kèm được ảnh; cần ảnh thì mở khiếu nại trên web của sàn.")
        return await _answer(await _call(
            "POST", "/v2/order/api/orders-tickets.json",
            form={"order_id": order_id, "type": kind, "description": problem_text}),
            "Đã mở khiếu nại.")
    return _bad_action(["rate", "ticket"], "Muốn huỷ đơn thì dùng tool tts_cancel_order.")


# ---------------------------------------------------------------------------
# Tools: money and account (read only)
# ---------------------------------------------------------------------------
_FINANCE_PATHS = {
    "affiliate": "/v1/marketing/api/affiliate/statistic",
    "banks": "/v1/pay/api/banks/my_accounts",
    "escrow": "/v1/pay/api/finance/escrow/transactions",
    "escrow_statuses": "/v1/pay/api/finance/escrow/transaction_statuses",
    "income": "/v1/pay/api/finance/income_summary",
    "notifications": "/v3/notification/notifications/count_unseen",
    "profile": "/v1/user/dropship-profile/me",
    "streak": "/v2/order/api/user/streak/stats.json",
    "tax": "/v1/pay/api/finance/tax_payments",
    "wallet": "/v1/pay/api/finance/wallet_transactions",
    "wallet_types": "/v1/pay/api/finance/transaction_types",
    "withdraw_fee": "/v1/pay/api/wallet/withdrawal_fee",
}
_FINANCE_FILTERS = ("limit", "page", "offset", "from", "to", "status", "month", "year")
_FINANCE_NOTES = {
    "withdraw_fee": ("Gói này cố ý KHÔNG có lệnh rút tiền; Naota chỉ đọc biểu phí rút. Muốn rút "
                     "thì vào ví trên web của sàn."),
    "escrow": ("Tiền của từng đơn kèm ngày giải ngân. Đơn chưa được đánh giá thì tiền vẫn còn "
               "bị giữ."),
}


async def _tool_finance(args, ctx):
    args = args or {}
    action = _arg_str(args, "action", "income").lower()
    if action not in _FINANCE_PATHS:
        return _fail("action chỉ nhận: " + " | ".join(sorted(_FINANCE_PATHS)))
    filters = {key: _arg_str(args, key) for key in _FINANCE_FILTERS if _arg_str(args, key)}
    return await _answer(await _call("GET", _FINANCE_PATHS[action], query=filters or None),
                         _FINANCE_NOTES.get(action, ""))


# ---------------------------------------------------------------------------
# Tools: diagnostics and GraphQL maintenance
# ---------------------------------------------------------------------------
_REST_PROBES = (
    ("hồ sơ tài khoản", "/v1/user/dropship-profile/me"),
    ("tiền chờ đối soát", "/v1/pay/api/finance/income_summary"),
    ("giỏ hàng", "/v2/order/api/carts.json"),
    ("danh sách khách", "/v2/order/api/customers.json"),
    ("danh mục tỉnh/quận/phường", "/v1/user/api/vi/locations.json"),
)


def _graphql_probes():
    return {
        "searchProductsQuery": {"query": _query_string(
            {"filter_only_dropship": "true", "keyword": "áo thun", "limit": 1, "offset": 0,
             "sort_by": "_score"})},
        "searchShopQuery": {"query": _query_string({"keyword": "thời trang", "limit": 1,
                                                    "offset": 0})},
        "OrderListQuery": {"query": _query_string({"page": 1, "limit": 1, "dropship": "true"})},
    }


def _status(problem, width):
    return "ok" if not problem else f"LỖI: {problem[:width]}"


async def _tool_health(args, ctx):
    conn = _active_connection()
    if not conn:
        return _fail(_ready())
    secrets = _connection_secrets(conn)
    left = _seconds_left((secrets.get("access_token") or "").strip())
    skipped = []
    _ops(ctx, skipped)
    # -1 means "expiry unreadable" and also satisfies <= 0, so test it first.
    if left == -1:
        token_state = "không đọc được hạn"
    elif left <= 0:
        token_state = "hết hạn"
    else:
        token_state = f"khoảng {left // 3600} giờ"
    report = {
        "ket_noi": conn.get("label") or conn.get("id"),
        "muc_quyen_ket_noi": conn.get("perm"),
        "token_con_lai": token_state,
        "tu_gia_han": ("có (đã dán @refreshToken)" if (secrets.get("refresh_token") or "").strip()
                       else "KHÔNG: chưa dán @refreshToken nên token hết hạn sau khoảng 3 ngày"),
        "rest": {},
        "graphql": {},
    }
    if skipped:
        report["ban_sua_cu_bi_bo_qua"] = skipped
    for label, path in _REST_PROBES:
        _, problem = await _call("GET", path,
                                 query={"limit": 1} if "customers" in path else None)
        report["rest"][label] = _status(problem, 180)
    for op, variables in _graphql_probes().items():
        data, problem = await _run_query(ctx, op, variables)
        report["graphql"][op] = _status(problem, 220)
        if op == "searchProductsQuery" and not problem:
            first = (((data or {}).get("searchProducts") or {}).get("products") or [{}])[0]
            if first.get("id"):
                _, problem = await _run_query(ctx, "ProductById", {"id": str(first["id"])})
                report["graphql"]["ProductById"] = _status(problem, 220)
    broken = [name for name, state in {**report["rest"], **report["graphql"]}.items()
              if str(state).startswith("LỖI")]
    if not broken:
        note = ("Mọi phần đều chạy: tìm hàng, giỏ hàng, khách hàng và đơn hàng dùng được.")
    else:
        note = ("Phần đang hỏng: " + ", ".join(broken) + ". Lỗi GraphQL về tên trường thường tự "
                "khỏi ở lần gọi sau; nếu còn thì dùng tts_graphql. Lỗi token thì chép lại "
                "@publicToken và @refreshToken. Đây là API nội bộ của sàn, không có tài liệu "
                "chính thức, sàn có thể đổi bất cứ lúc nào.")
    if _perm_problem(conn, "full"):
        note += " LÊN ĐƠN ĐANG TẮT: " + _perm_problem(conn, "full")
    return _reply(report, note)


async def _tool_graphql(args, ctx):
    args = args or {}
    action = _arg_str(args, "action", "show").lower()
    path = _override_file(ctx)
    if action == "show":
        skipped = []
        return _reply({"dang_dung": _ops(ctx, skipped), "co_ban_sua_rieng": path.exists(),
                       "ban_sua_cu_bi_bo_qua": skipped, "duong_dan_ban_sua": str(path)},
                      "Sửa bằng action=set (đưa 'operation' và 'doc', thêm 'root' nếu tên trường "
                      "gốc đã đổi). Về lại bản gốc của gói bằng action=reset.")
    if action == "introspect":
        type_name = _arg_str(args, "type", "Query")
        fields, problem = await _type_fields(type_name)
        if problem:
            return _fail(problem)
        shown = {}
        for name, (inner, kind, is_list) in fields.items():
            label = f"[{inner}]" if is_list else str(inner)
            if kind in _OBJECT_KINDS:
                label += " (đối tượng, cần khối con)"
            shown[name] = label
        return _reply({"type": type_name, "truong": shown},
                      "Đây là hình dạng THẬT mà sàn đang khai. Không đưa 'type' thì thấy các "
                      "trường gốc của Query. Muốn ghi truy vấn mới thì dùng action=set.")
    if action == "set":
        op, doc = _arg_str(args, "operation"), _arg_str(args, "doc")
        if not op or not doc:
            return _fail("cần cả 'operation' và 'doc'.")
        known = [name for name, entry in _bundled_ops().items() if isinstance(entry, dict)]
        if op not in known:
            return _fail("operation chỉ nhận: " + ", ".join(sorted(known)))
        if not _is_read_document(doc):
            return _fail("'doc' phải là ĐÚNG MỘT truy vấn GraphQL để đọc, mở đầu bằng chữ query. "
                         "Naota không nhận lệnh ghi (mutation), vì lệnh ghi có thể tạo đơn thật. "
                         "Chưa lưu gì.")
        patch = {"doc": doc}
        if _arg_str(args, "root"):
            patch["root"] = _arg_str(args, "root")
        why = _save_override(ctx, op, patch)
        if why:
            return _fail(f"không lưu được bản sửa: {why}")
        return _reply({"da_luu": op, "duong_dan": str(path)},
                      "Bản sửa nằm ngoài gói nên lần cập nhật gói sau không xoá nó (nhưng gói bản "
                      "mới hơn sẽ bỏ qua nó). Chạy tts_health_check để xem truy vấn đã chạy chưa.")
    if action == "reset":
        try:
            if path.exists():
                path.unlink()
        except Exception as exc:
            return _fail(f"không xoá được bản sửa: {type(exc).__name__}: {exc}")
        return _reply({"da_quay_ve_mac_dinh": True})
    return _bad_action(["show", "introspect", "set", "reset"])


# ---------------------------------------------------------------------------
# Tool table and registration
# ---------------------------------------------------------------------------
def _s(desc=None):
    return {"type": "string", **({"description": desc} if desc else {})}


def _i(desc=None):
    return {"type": "integer", **({"description": desc} if desc else {})}


def _b(desc=None):
    return {"type": "boolean", **({"description": desc} if desc else {})}


def _o(desc=None):
    return {"type": "object", **({"description": desc} if desc else {})}


def _objects(desc):
    return {"type": "array", "items": {"type": "object"}, "description": desc}


def _choice(values, desc=None):
    return {"type": "string", "enum": list(values), **({"description": desc} if desc else {})}


_RAW = "Gửi nguyên thân request này khi sàn đổi hình dạng"
_LINE_SHAPE = "[{product_id, variant_id, quantity, dropship_selling_price}]"

# (name, handler, min_mode, emoji, description, properties, required)
TOOLS = (
    ("tts_products", _tool_products, "readonly", "🔎",
     "TTS Dropship: tìm và xem hàng để bán dropship. action=search (gõ tiếng Việt có dấu được, "
     "có lọc, sort_by=dropship_profit để lên hàng lãi cao trước) | get (một sản phẩm với từng "
     "variant màu/size, giá nhập, giá gợi ý, tồn kho) | reviews | recent | collections. "
     "dropship_price là giá nhập, market_price là giá gợi ý bán cho khách.",
     {"action": _choice(["search", "get", "reviews", "recent", "collections"], "Mặc định search"),
      "keyword": _s("Từ cần tìm (action=search)"),
      "product_id": _s("Cần cho action=get. Mã số hay id đều được"),
      "shop_id": _s("Chỉ lấy hàng của nhà cung cấp này"),
      "collection_id": _s("Để trống là lấy bộ sưu tập ở trang chủ"),
      "sort_by": _choice(["_score", "created_at", "total_sales", "dropship_profit", "price"],
                         "Mặc định _score. dropship_profit = hàng lãi cao lên trước"),
      "ascending": _b("Xếp từ nhỏ tới lớn"),
      "category_lv1": _s(), "category_lv2": _s(),
      "province": _s("Chỉ lấy hàng có kho ở tỉnh này"),
      "limit": _i("Mặc định 20, nhiều nhất 100"),
      "offset": _i()}, None),
    ("tts_suppliers", _tool_suppliers, "readonly", "🏪",
     "TTS Dropship: xem nhà cung cấp. action=search | get (hồ sơ của shop) | promotions "
     "(freeship, thưởng theo đơn: cộng vào mới ra lãi thật) | following | check (bạn đã theo "
     "dõi shop này chưa).",
     {"action": _choice(["search", "get", "promotions", "following", "check"]),
      "shop_id": _s(), "keyword": _s(), "province": _s(), "limit": _i(), "offset": _i()}, None),
    ("tts_cart", _tool_cart, "readonly", "🧺",
     "TTS Dropship: xem giỏ hàng, chia sẵn theo nhà cung cấp, kèm cart_token. Lúc lên đơn, mỗi "
     "nhà cung cấp thành một đơn riêng.",
     {}, None),
    ("tts_customers", _tool_customers, "readonly", "👤",
     "TTS Dropship: xem khách và địa chỉ (chỉ đọc). action=search (theo số điện thoại hay tên; "
     "LUÔN chạy trước khi tạo khách; trả customer_id và address_id) | list | parse_address (dán "
     "nguyên tin nhắn khách, tự tìm tỉnh, quận, phường theo danh mục của sàn) | check_address "
     "(tỉnh/quận/phường có đúng tên sàn dùng không) | locations.",
     {"action": _choice(["search", "list", "parse_address", "check_address", "locations"]),
      "query": _s("Số điện thoại hoặc tên (action=search)"),
      "address": _s("Nguyên tin nhắn của khách (action=parse_address)"),
      "province": _s("Tỉnh/thành (check_address, locations)"),
      "district": _s("Quận/huyện (check_address)"),
      "ward": _s("Phường/xã (check_address)"),
      "limit": _i(), "page": _i()}, None),
    ("tts_shipping_rates", _tool_shipping_rates, "readonly", "🚚",
     "TTS Dropship: báo phí ship cho một đơn sắp lên, tới một địa chỉ khách đã lưu. Trả về các "
     "hãng vận chuyển và phí. Lấy nguyên một mục trong 'rates' đưa vào 'shipping_rate' của "
     "tts_create_order.",
     {"customer_address_id": _s("address_id của địa chỉ giao, lấy từ tts_customers"),
      "items": _objects(_LINE_SHAPE),
      "shop_id": _s("Nhà cung cấp, cũng là kho gửi hàng"),
      "payment_method": _s("Mặc định cod"),
      "raw_body": _o(_RAW)}, None),
    ("tts_orders", _tool_orders, "readonly", "📦",
     "TTS Dropship: đọc đơn hàng. action=list (lọc buyer_status: wait_confirm, wait_pickup, "
     "in_transit, delivered, wait_rate, cancelled; tìm theo mã đơn hay tên khách) | get (một "
     "đơn KÈM khối hoa hồng, đó mới là lãi thật) | tracking (hành trình và mã vận đơn). Chỉ đọc, "
     "không đổi gì.",
     {"action": _choice(["list", "get", "tracking"]),
      "order_id": _s(),
      "buyer_status": _choice(_BUYER_STATUSES, "Mặc định any"),
      "query": _s("Mã đơn hoặc tên khách"),
      "page": _i(), "limit": _i()}, None),
    ("tts_finance", _tool_finance, "readonly", "💰",
     "TTS Dropship: xem tiền và tài khoản. action=income (tiền đang chờ đối soát, thuế tạm giữ, "
     "số rút được) | escrow (tiền từng đơn và ngày giải ngân) | wallet | tax | banks | "
     "withdraw_fee | affiliate | profile | streak | notifications. Không có lệnh rút tiền.",
     {"action": _choice(sorted(_FINANCE_PATHS)),
      "limit": _s(), "page": _s(), "from": _s(), "to": _s(), "month": _s(), "year": _s()}, None),
    ("tts_listings", _tool_listings, "readonly", "📝",
     "TTS Dropship: xem các bài 'Đăng bán' đã soạn cho một sản phẩm. Đọc trước khi viết bài mới "
     "để khỏi trùng. Viết bài mới bằng tts_listing_write.",
     {"product_id": _s()}, ["product_id"]),
    ("tts_wishlist", _tool_wishlist, "readonly", "⭐",
     "TTS Dropship: hàng đã lưu. action=list | check (sản phẩm này đã được lưu chưa).",
     {"action": _choice(["list", "check"]), "product_id": _s(), "limit": _i(), "offset": _i()},
     None),
    ("tts_health_check", _tool_health, "readonly", "🩺",
     "TTS Dropship: kiểm tra kết nối. Gọi thử các phần đọc chính (hồ sơ, giỏ, khách, tìm hàng, "
     "đơn), báo phần nào hỏng, token còn bao lâu và có tự gia hạn không. Chạy tool này trước khi "
     "kết luận sàn đã đổi API.",
     {}, None),
    ("tts_cart_update", _tool_cart_update, "safe", "🧺",
     "TTS Dropship: thêm hàng vào giỏ, đổi số lượng, đổi giá bán hoặc xoá dòng (quantity=0). Đưa "
     "kèm product_id để Naota kiểm variant có thật và giá bán không dưới giá nhập.",
     {"items": _objects("[{product_id, variant_id, quantity, dropship_selling_price, note}]"),
      "raw_body": _o(_RAW)}, None),
    ("tts_customer_write", _tool_customer_write, "safe", "👤",
     "TTS Dropship: tạo khách và địa chỉ. action=create | add_address | set_default. Trước khi "
     "tạo, Naota tự kiểm số điện thoại đã có khách chưa và so tỉnh, quận, phường với danh mục "
     "của sàn. Sàn KHÔNG cho sửa hay xoá khách.",
     {"action": _choice(["create", "add_address", "set_default"]),
      "name": _s("Tên người nhận"),
      "phone": _s(),
      "address1": _s("Số nhà, tên đường, thôn hoặc xóm"),
      "province": _s("Tỉnh/thành"),
      "district": _s("Quận/huyện"),
      "ward": _s("Phường/xã"),
      "customer_id": _s(), "address_id": _s(),
      "allow_duplicate": _b("true = vẫn tạo dù số điện thoại đã có khách"),
      "raw_body": _o()}, None),
    ("tts_listing_write", _tool_listing_write, "safe", "📝",
     "TTS Dropship: soạn bài đăng bán cho một sản phẩm. action=create (cần product_id) | update "
     "(cần post_id). Nội dung bài đưa vào tham số 'post'.",
     {"action": _choice(["create", "update"]),
      "product_id": _s(), "post_id": _s(),
      "post": _o("Nội dung bài đăng"),
      "raw_body": _o()}, None),
    ("tts_wishlist_write", _tool_wishlist_write, "safe", "⭐",
     "TTS Dropship: action=add để lưu một sản phẩm, action=remove để bỏ lưu.",
     {"action": _choice(["add", "remove"]), "product_id": _s()}, ["product_id"]),
    ("tts_supplier_follow", _tool_supplier_follow, "safe", "🏪",
     "TTS Dropship: theo dõi một nhà cung cấp. Theo dõi và bỏ theo dõi là cùng một lệnh: gọi "
     "thêm lần nữa là đảo lại.",
     {"shop_id": _s()}, ["shop_id"]),
    ("tts_graphql", _tool_graphql, "safe", "🛠️",
     "TTS Dropship: xem, SOI LƯỢC ĐỒ và sửa các truy vấn GraphQL của gói. Ít khi cần, vì gói tự "
     "sửa khi sàn đổi tên trường. action=show | introspect (type có những trường gì THẬT) | set "
     "(cần operation và doc) | reset.",
     {"action": _choice(["show", "introspect", "set", "reset"]),
      "type": _s("Tên type GraphQL cần xem, để trống là Query"),
      "operation": _choice(["searchProductsQuery", "ProductById", "searchShopQuery",
                            "OrderListQuery"]),
      "doc": _s("Tài liệu GraphQL đầy đủ"),
      "root": _s("Tên trường gốc trong kết quả")}, None),
    ("tts_create_order", _tool_create_order, "full", "🧾",
     "TTS Dropship: TẠO ĐƠN HÀNG THẬT trên sàn. Bắt buộc hai bước: lần đầu gọi KHÔNG có confirm "
     "để nhận bản xem trước (tài khoản, người nhận, địa chỉ, từng món, phí ship, tổng khách trả, "
     "lãi), đọc lại cho người dùng duyệt, rồi gọi lại đúng các tham số đó với confirm=true và "
     "preview_token. Chưa rõ sàn có nhận đơn không thì KHÔNG tạo lại. Sàn KHÔNG cho sửa đơn đã "
     "tạo. Mỗi nhà cung cấp là một đơn: nhiều shop thì đưa mảng 'orders'.",
     {"shop_id": _s("Nhà cung cấp của đơn"),
      "customer_phone": _s("Số điện thoại khách đã lưu; Naota tự lấy địa chỉ giao"),
      "customer_address_id": _s("Chọn địa chỉ khi khách có nhiều địa chỉ"),
      "customer_id": _s(),
      "recipient_name": _s("Tên người nhận đầy đủ, dùng khi tên trên địa chỉ đã lưu bị thiếu"),
      "shipping_address": _o("Hoặc nguyên object địa chỉ đã lưu của khách"),
      "line_items": _objects(_LINE_SHAPE),
      "shipping_rate": _o("Nguyên một mục trong 'rates' của tts_shipping_rates"),
      "dropshipper_pays_shipping": _b("true = bạn trả ship (trừ vào lãi). Mặc định khách trả"),
      "payment_method": _s("Mặc định cod"),
      "note": _s("Lời nhắn cho nhà cung cấp"),
      "price_rule_ids": {"type": "array", "items": {"type": "string"},
                         "description": "id khuyến mãi của shop, lấy từ tts_suppliers promotions"},
      "cart_token": _s("Để trống, Naota tự lấy"),
      "source_name": _s(),
      "marketplace": _s("Đơn đến từ sàn khác, ví dụ TikTok Shop"),
      "source_identifier": _s("Mã đơn bên sàn kia"),
      "orders": _objects("Nhiều đơn trong một lần, mỗi mục một shop, cùng tham số như trên"),
      "confirm": _b("Để trống hoặc false = chỉ xem trước. true = tạo đơn THẬT, chỉ được khi đã "
                    "xem trước đúng đơn này trong 30 phút qua"),
      "preview_token": _s("Mã preview_token trong bản xem trước, gửi kèm confirm=true"),
      "allow_repeat": _b("true = cho phép tạo lại một đơn giống hệt đơn vừa tạo"),
      "create_again_after_check": _b(
          "CHỈ dùng khi lần gửi trước không rõ kết quả, tool đã báo chờ đủ lâu mà vẫn chưa thấy "
          "đơn, và NGƯỜI DÙNG đã tự xem trên sàn rồi bảo gửi thêm lần nữa"),
      "raw_body": _o()}, None),
    ("tts_cancel_order", _tool_cancel_order, "full", "🚫",
     "TTS Dropship: HUỶ một đơn. Hai bước: lần đầu gọi không có confirm để xem trước, rồi gọi "
     "lại với confirm=true. Huỷ rồi thì không khôi phục được.",
     {"order_id": _s(), "reason": _s("Lý do huỷ, sàn bắt buộc"), "confirm": _b()},
     ["order_id", "reason"]),
    ("tts_order_action", _tool_order_action, "full", "⭐",
     "TTS Dropship: việc làm trên một đơn đã giao. action=rate (đánh giá, chỉ một lần, mở khoá "
     "tiền đối soát) | ticket (mở khiếu nại với sàn). Cả hai đều cần confirm=true ở lần gọi thứ "
     "hai.",
     {"action": _choice(["rate", "ticket"]),
      "order_id": _s(),
      "rating": _i("Từ 1 tới 5 sao (action=rate)"),
      "content": _s("Lời đánh giá"),
      "description": _s("Đơn gặp chuyện gì (action=ticket)"),
      "type": _s("Loại khiếu nại"),
      "confirm": _b(),
      "raw_body": _o()}, ["action", "order_id"]),
    ("tts_listing_delete", _tool_listing_delete, "full", "🗑️",
     "TTS Dropship: xoá một bài đăng bán. Cần confirm=true ở lần gọi thứ hai.",
     {"post_id": _s(), "confirm": _b()}, ["post_id"]),
)


def _checked(name, handler, min_mode):
    """Put the connection's own permission in front of a tool that changes something. The app only
    compares `min_mode` with the chat level; it never looks at this connection for plugin tools."""
    if min_mode == "readonly":
        return handler

    @wraps(handler)
    async def run(args, ctx):
        only_reads = name == "tts_graphql" and \
            _arg_str(args or {}, "action", "show").lower() in ("show", "introspect")
        conn = _active_connection()
        if conn and not only_reads and _perm_problem(conn, min_mode):
            return _fail(_perm_problem(conn, min_mode))
        return await handler(args, ctx)
    return run


def register(ctx):
    for name, handler, min_mode, emoji, description, properties, required in TOOLS:
        ctx.register_tool(name=name, description=description,
                          handler=_checked(name, handler, min_mode),
                          min_mode=min_mode, emoji=emoji, check_fn=_ready,
                          schema={"type": "object", "properties": properties,
                                  "required": list(required or [])})

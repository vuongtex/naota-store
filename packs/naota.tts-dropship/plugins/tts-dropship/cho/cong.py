"""The only door to the marketplace.

What a request needs is read from the request itself, so no tool can ask for less. Every request
ends in one of the named outcomes; only "unsent", "busy" and a bad token allow the same write again."""

import asyncio
import json
import re
import threading
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qsl, urljoin, urlsplit

from . import ngu_phap, tai_khoan
from .mang import Stop, san, text
from .tai_khoan import SITE

HOST = "https://api.thitruongsi.com"
GRAPHQL = "/graphql"
ORDERS = "/v2/order/api/orders.json"
_ONE_REQUEST = 40     # seconds, whole request
_READ_TRIES, _WRITE_TRIES = 4, 3

# --- what a request needs ----------------------------------------------------------------------------
_ASKS_ONLY = {("POST", "/v2/order/api/shipping_rates.json"), ("PUT", "/v2/order/api/address_parse.json")}
_ORDER_BUSINESS = re.compile(r"/v2/order/api/orders([./-]|$)|/v1/review/", re.I)
_POST_ITEM = re.compile(r"/v2/order/api/product-posts/", re.I)
_VERBS = {"GET", "POST", "PUT", "DELETE", "PATCH"}
_CLEAN = re.compile(r"(/[A-Za-z0-9_-]+(\.[A-Za-z0-9_-]+)*)+")


@dataclass(frozen=True)
class Need:
    level: str
    person: bool = False
    reads: bool = False


def need_of(method, path, body=None):
    if method not in _VERBS or not _CLEAN.fullmatch(path):
        raise Stop("Địa chỉ gửi lên sàn không đúng dạng nên đã bị chặn. Chưa gửi gì.")
    if path == GRAPHQL:
        if method != "POST" or not ngu_phap.split_document((body or {}).get("query")):
            raise Stop("Chỉ được gửi một câu truy vấn đọc dữ liệu. Chưa gửi gì.")
        return Need("readonly", reads=True)
    if method == "GET" or (method, path) in _ASKS_ONLY:
        return Need("readonly", reads=True)
    if _ORDER_BUSINESS.match(path):
        return Need("full", person=True)
    if method == "DELETE" and _POST_ITEM.match(path):
        return Need("full")
    return Need("safe")


# --- what became of it -----------------------------------------------------------------------------------
@dataclass(frozen=True)
class Outcome:
    """kind: done | denied (the site said no) | busy (429) | login (bad token) | unsent (never got
    through) | unclear (it may have been carried out) | moved (a read now lives at `goes_to`)."""

    kind: str
    status: int = 0
    data: Any = None
    said: str = ""
    goes_to: "tuple | None" = None

    @property
    def bad_token(self):
        """The site did nothing because of the token. It says so with 401 or with 403."""
        return self.kind == "login" or self.kind == "denied" and self.status == 403

    @property
    def done(self):
        return self.kind == "done"

    def sentence(self, writing=False):
        said = f" Sàn trả lời: {self.said}" if self.said else ""
        code = f" (mã {self.status})" if self.status else ""
        if self.kind == "login":
            return "Sàn không nhận mã đăng nhập TTS Dropship. " + tai_khoan.HOW_TO_RENEW
        if self.kind == "busy":
            return "Sàn báo đang bị gọi quá nhiều (mã 429). Hãy chờ vài phút rồi thử lại." + said
        if self.kind == "unsent":
            return "Không kết nối được tới sàn nên chưa gửi được gì. Kiểm tra mạng của máy chạy Naota rồi thử lại."
        if self.kind == "unclear" and writing:
            return (f"KHÔNG RÕ sàn đã làm việc này hay chưa{code}, vì không nhận được câu trả lời trọn vẹn. Naota không gửi "
                    f"lại. Hãy mở trang của sàn kiểm tra trước khi làm lần nữa.{said}")
        if self.kind == "unclear":
            return f"Sàn không trả lời được lúc này{code}. Hãy thử lại sau ít phút.{said}"
        return f"Sàn từ chối{code}.{said}"


def _site_words(data):
    """The reason the site gives, wherever it put it."""
    if isinstance(data, str):
        return data
    if isinstance(data, list):
        return "; ".join(filter(None, map(_site_words, data[:3])))
    if isinstance(data, dict):
        for key in ("message", "error", "errors", "detail"):
            if data.get(key):
                return _site_words(data[key]) or text(data[key])
        return "; ".join(f"{k}: {v if isinstance(v, str) else _site_words(v)}" for k, v in list(data.items())[:3]
                         if isinstance(v, (str, list)))
    return ""


def _signs(data):
    """The short messages and codes an answer carries about itself."""
    if not isinstance(data, dict):
        return
    for key in ("message", "status", "code", "statusCode"):
        yield text(data.get(key))
    for key in ("error", "errors"):
        given = data.get(key)
        for item in given if isinstance(given, list) else [given]:
            yield text(item.get("message")) if isinstance(item, dict) else text(item)


def _says_no(data):
    """A 2xx answer may still be a refusal: the body decides."""
    layers = [data, data.get("data")] if isinstance(data, dict) else []
    return any(layer.get("errors") or layer.get("error") or layer.get("success") in (False, "false")
               or text(layer.get("status")).lower() in ("error", "fail", "failed")
               for layer in layers if isinstance(layer, dict))


def _new_address(answer, method, path):
    """Where a redirected read may be followed to: only GET, only this site, only a clean path."""
    if method != "GET" or answer.status_code not in (301, 302, 307, 308):
        return None
    headers = getattr(answer, "headers", None) or {}
    there = urlsplit(urljoin(HOST + path, text(headers.get("location"))))
    if f"{there.scheme}://{there.netloc}" != HOST or not _CLEAN.fullmatch(there.path):
        return None
    return there.path, dict(parse_qsl(there.query))


def _name_it(answer, method, path):
    status = answer.status_code
    try:
        data = answer.json() if answer.content else None
        readable = True
    except Exception:  # noqa: BLE001 - a page, half a reply...
        data, readable = None, False
    said = tai_khoan.scrub(_site_words(data)) if data else ""
    if 200 <= status < 300:
        if not readable:
            return Outcome("unclear", status)
        if {"401", "403"} & set(_signs(data)):
            return Outcome("login", status, data, said)
        if path != GRAPHQL and _says_no(data):   # GraphQL errors are read where the query is known
            return Outcome("denied", status, data, said)
        return Outcome("done", status, data, said)
    goes_to = _new_address(answer, method, path)
    if goes_to:
        return Outcome("moved", status, goes_to=goes_to)
    if status == 401:
        return Outcome("login", status, data, said)
    if status == 429:
        return Outcome("busy", status, data, said)
    if 400 <= status < 500 and status not in (408, 409, 425, 499):
        return Outcome("denied", status, data, said)
    return Outcome("unclear", status, data, said)


# --- sending ----------------------------------------------------------------------------------------------
_slot_lock = threading.Lock()
_next_slot = [0.0]


async def _wait_turn():
    gap = float(san.get("_GAP_SECONDS") or 0)
    with _slot_lock:
        now = san.ticks()
        start = max(now, min(_next_slot[0], now + 30))
        _next_slot[0] = start + gap
    if start > now:
        await asyncio.sleep(start - now)


async def _once(visit, need, method, path, query, body, files):
    import httpx

    params = None
    if path != GRAPHQL:
        params = {"dropship": "true", **{k: v for k, v in (query or {}).items() if v not in (None, "")}}
    async with httpx.AsyncClient(timeout=25, follow_redirects=False) as client:
        # Last look, with nothing to wait for between it and the request.
        keys = tai_khoan.current_keys(visit)
        tai_khoan.demand(keys, need.level, need.person)
        headers = {"accept": "application/json", "origin": SITE, "referer": SITE + "/",
                   "authorization": "Bearer " + keys.access}
        try:
            answer = await asyncio.wait_for(client.request(
                method, HOST + path, params=params, json=body, files=files, headers=headers), _ONE_REQUEST)
        except Exception as exc:  # noqa: BLE001 - every kind of failure is named, none is hidden
            never_left = type(exc).__name__ in ("ConnectError", "ConnectTimeout")
            return keys, Outcome("unsent" if never_left else "unclear")
    return keys, _name_it(answer, method, path)


async def send(method, path, query=None, body=None, files=None, creating=False):
    """One request with the repeats that are safe for it. creating=True is for a new order: only a plain
    HTTP 401 may be followed by a second sending. Raises Stop only when nothing was carried out."""
    need = need_of(method, path, body)
    if body is not None:
        try:
            json.dumps(body, allow_nan=False)
        except (TypeError, ValueError):
            raise Stop("Nội dung gửi có giá trị không hợp lệ. Chưa gửi gì.") from None
    tries = 1 if creating else _READ_TRIES if need.reads else _WRITE_TRIES
    repeatable = {"unsent", "busy", "unclear"} if need.reads else {"unsent", "busy"}
    with tai_khoan.visiting() as visit:
        tai_khoan.demand(tai_khoan.current_keys(visit), need.level, need.person)
        used = hops = 0
        while True:
            await tai_khoan.ready_keys(visit)
            await _wait_turn()
            keys, outcome = await _once(visit, need, method, path, query, body, files)
            if outcome.kind == "moved":
                hops += 1
                if hops > 3:
                    return Outcome("unclear", outcome.status)
                path, query = outcome.goes_to
                need = need_of(method, path)
                continue
            renewable = outcome.status == 401 if creating else outcome.bad_token
            if renewable and not visit.renewed:
                if await tai_khoan.renew(visit, keys) is not None:
                    continue
            used += 1
            lost_cause = outcome.kind == "unclear" and 300 <= outcome.status < 400 or outcome.status == 200
            if outcome.kind not in repeatable or lost_cause or used >= tries:
                return outcome
            await asyncio.sleep(0.6 * 2 ** used)


async def fetch(method, path, query=None, body=None, files=None):
    """`send` for tools that only need the data. A failure becomes a sentence for the person."""
    outcome = await send(method, path, query, body, files)
    if not outcome.done:
        raise Stop(outcome.sentence(writing=not need_of(method, path, body).reads))
    return outcome.data


async def attempt(method, path, params=None, body=None, files=None):
    """(data, problem) instead of an exception."""
    try:
        return await fetch(str(method), str(path), params, body, files), None
    except Stop as stop:
        return None, str(stop)

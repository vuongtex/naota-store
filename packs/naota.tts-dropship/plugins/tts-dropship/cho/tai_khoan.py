"""Which connection, whose keys, how much it may do, and who is asking.

One tool call is a "visit". The visit pins the account at its start; if the stored keys belong to
somebody else later on, the visit is over."""

import asyncio
import base64
import contextlib
import contextvars
import hashlib
import json
import os
import re
import threading
from dataclasses import dataclass, field, replace

from .mang import Stop, inside, san, text

CONNECTOR = "tts-dropship"
SITE = "https://dropship.thitruongsi.com"
RENEW_URL = "https://api.thitruongsi.com/v1/user/api/token/refresh"
RANK = {"readonly": 0, "safe": 1, "full": 2}
SCREEN_NAME = {"readonly": "Chỉ xem", "safe": "Viết nháp (hay Ghi nháp)", "full": "Được làm hết (hay Toàn quyền)"}
RENEW_BEFORE = 24 * 3600
_OWNERS = ("user_id", "userId", "uid")
_NOT_A_CHAT = {"background", "kanban", "loop", "pulse", "reminder", "scout", "team"}

# digest of an access token -> {"account": key, "next": (access, refresh) or None, "after": refresh}.
# Links a renewed token to the account of the one it replaced, and holds the new pair if saving it
# failed. The held pair counts only while the refresh token it came from ("after") is still stored.
fresh = {}
_visit = contextvars.ContextVar("tts_visit", default=None)


@dataclass(frozen=True)
class Keys:
    conn: str
    label: str
    perm: str
    access: str
    refresh: str
    refresh_url: str


@dataclass
class Visit:
    account: str
    renewed: bool = False
    warnings: list = field(default_factory=list)

    def warn(self, sentence):
        if sentence not in self.warnings:
            self.warnings.append(sentence)


# --- tokens --------------------------------------------------------------------------------------
def _digest(value):
    return hashlib.sha256(value.encode("utf-8", "replace")).hexdigest()


def _payload(token):
    try:
        middle = token.split(".")[1]
        body = json.loads(base64.urlsafe_b64decode(middle + "=" * (-len(middle) % 4)))
        return body if isinstance(body, dict) else {}
    except (AttributeError, IndexError, ValueError):
        return {}


def token_expiry(token):
    """`exp` of the token, 0 when it cannot be read."""
    value = _payload(token).get("exp")
    return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0


def seconds_left(token):
    expiry = token_expiry(token)
    return int(expiry - san.now()) if expiry else -1


def claims_of(token):
    body = _payload(token)
    return {name: str(body[name]) for name in _OWNERS if body.get(name) not in (None, "")}


def _tidy(value):
    """What people paste often still has quotes or the word Bearer around it."""
    return re.sub(r"^Bearer\s+", "", text(value).strip("\"' \t\r\n"))


# --- the stored connection -----------------------------------------------------------------------
def _rows():
    import mcp_store

    rows = [r for r in mcp_store.list_connections() or [] if r.get("connector_id") == CONNECTOR and r.get("enabled")]
    return sorted(rows, key=lambda r: not r.get("is_default"))


def stored_keys():
    rows = _rows()
    if not rows:
        return None
    import mcp_store

    row = rows[0]
    kept = mcp_store.connection_secrets(row["id"]) or {}
    perm = row.get("perm")
    return Keys(conn=str(row["id"]), label=text(row.get("label")),
                perm=perm if isinstance(perm, str) and perm in RANK else "readonly",
                access=_tidy(kept.get("access_token")), refresh=_tidy(kept.get("refresh_token")),
                refresh_url=text(kept.get("refresh_url")))


def account_key(keys):
    """Same key means proven to be the same seller through the same connection."""
    known = fresh.get(_digest(keys.access))
    if known:
        return known["account"]
    who = claims_of(keys.access) or {"token": _digest(keys.access)}
    return _digest(json.dumps([keys.conn, who], sort_keys=True))


def missing_setup():
    """None when ready, else what the owner should do. Also the readiness check of every tool."""
    try:
        keys = stored_keys()
    except Exception as exc:  # noqa: BLE001 - the store may be locked or half written
        return f"Chưa đọc được trang Kết nối ({type(exc).__name__}). Hãy thử lại sau ít phút."
    if keys is None:
        return "Chưa nối TTS Dropship. Mở trang Kết nối, chọn TTS Dropship rồi làm theo hướng dẫn trên thẻ."
    if not keys.access:
        return "Kết nối TTS Dropship chưa có access_token. Mở trang Kết nối, chọn TTS Dropship rồi dán lại mã."
    return None


def current_keys(visit):
    """The keys to use right now, only if they still belong to this visit's account."""
    problem = missing_setup()
    if problem:
        raise Stop(problem)
    keys = stored_keys()
    if account_key(keys) != visit.account:
        raise Stop("Tài khoản TTS Dropship vừa bị đổi giữa chừng nên việc này đã dừng. Chưa gửi gì bằng tài khoản mới. "
                   "Hãy làm lại từ đầu.")
    entry = fresh.get(_digest(keys.access)) or {}
    newer = entry.get("next") if entry.get("after") == keys.refresh else None
    return replace(keys, access=newer[0], refresh=newer[1]) if newer else keys


@contextlib.contextmanager
def visiting():
    """Joins the running visit, or opens one for a direct call."""
    running = _visit.get()
    if running is not None:
        yield running
        return
    problem = missing_setup()
    if problem:
        raise Stop(problem)
    visit = Visit(account_key(stored_keys()))
    mark = _visit.set(visit)
    try:
        yield visit
    finally:
        _visit.reset(mark)


# --- permission ------------------------------------------------------------------------------------
def person_in_chat():
    try:
        import turn_context

        turn = turn_context.current()
    except Exception:  # noqa: BLE001 - cannot tell who asks: same as nobody
        return False
    if not isinstance(turn, dict) or turn.get("job") or turn.get("execution"):
        return False
    if text(turn.get("kenh")).lower() in _NOT_A_CHAT:
        return False
    return turn.get("la_chu") is True or bool(text(turn.get("bot_id")))


def demand(keys, level, person):
    if RANK[keys.perm] < RANK[level]:
        raise Stop(f"Kết nối đang ở mức {SCREEN_NAME[keys.perm]}, việc này cần mức {SCREEN_NAME[level]}. Chưa làm gì cả. "
                   f"Nếu chủ tài khoản muốn cho phép: mở trang Kết nối, chọn TTS Dropship, bấm Sửa quyền rồi chọn "
                   f"{SCREEN_NAME[level]}. Naota không tự nâng quyền được.")
    if person and not person_in_chat():
        raise Stop("Chưa làm gì cả, vì không có người đang chat ở lượt này. Lên đơn, huỷ đơn, đánh giá và khiếu nại chỉ chạy "
                   "khi có người nhắn trực tiếp, không chạy trong việc nền, lời nhắc hay việc lặp. Nếu bạn đang nhắn mà vẫn "
                   "thấy câu này (hay gặp với Grok Build), hãy sang trang Models chọn bộ não khác rồi nhắn lại.")


# --- renewal ------------------------------------------------------------------------------------------
class _Turnstile:
    """One renewal at a time, in this process and across processes sharing the data folder.

    The waiting happens in a worker thread: calls may come from different event loops."""

    def __init__(self):
        self._gate = threading.Lock()

    def _enter(self, path):
        if not self._gate.acquire(timeout=60):
            return None
        try:
            for _ in range(200):
                try:
                    os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
                    return True
                except FileExistsError:
                    with contextlib.suppress(OSError):
                        # Real time on purpose: file times do not follow a replaced clock.
                        import time
                        if time.time() - os.stat(path).st_mtime > 90:
                            os.unlink(path)
                            continue
                san.nap(0.2)
        except OSError:
            pass   # no folder to lock in: the lock of this process still holds
        return False

    def _leave(self, path, made):
        if made:
            with contextlib.suppress(OSError):
                os.unlink(path)
        if made is not None:
            self._gate.release()

    @contextlib.asynccontextmanager
    async def hold(self, name):
        path = str(san.data_dir() / f"renew-{_digest(name)[:16]}.lock")
        waiting = asyncio.ensure_future(asyncio.to_thread(self._enter, path))
        try:
            made = await asyncio.shield(waiting)
        except asyncio.CancelledError:
            waiting.add_done_callback(lambda done: self._leave(path, done.result()))
            raise
        try:
            yield made is not None
        finally:
            self._leave(path, made)


_turnstile = _Turnstile()
_failed = {}   # digest of a refresh token -> when renewing with it last failed


def _usable(refresh):
    expiry = token_expiry(refresh)
    return bool(refresh) and (not expiry or expiry > san.now())


async def renew(visit, used):
    """New keys, or None when they cannot be had. Somebody else's renewal counts too."""
    asked = san.ticks()
    visit.renewed = True
    async with _turnstile.hold(used.conn) as inside_alone:
        keys, before = current_keys(visit), stored_keys()
        if keys.access != used.access:
            return keys
        if not inside_alone or not _usable(keys.refresh) or _failed.get(_digest(keys.refresh), -1) > asked:
            return None
        pair = await _exchange(keys)
        if pair is None:
            _failed[_digest(keys.refresh)] = san.ticks()
            return None
        # The owner may have pasted keys while we waited, of this seller or another: theirs win.
        after, now = current_keys(visit), stored_keys()
        if (now.conn, now.access, now.refresh) != (before.conn, before.access, before.refresh):
            return after if after.access != used.access else None
        fresh[_digest(pair[0])] = {"account": visit.account, "next": None}
        fresh[_digest(now.access)] = {"account": visit.account, "next": pair, "after": now.refresh}
        fields = {"access_token": pair[0]}
        if pair[1] != now.refresh:
            fields["refresh_token"] = pair[1]
        try:
            import mcp_store

            saved = mcp_store.update_connection(now.conn, {"fields": fields}) is not False
        except Exception:  # noqa: BLE001 - the new pair stays in memory
            saved = False
        if not saved:
            visit.warn("Đã gia hạn mã đăng nhập nhưng chưa lưu lại được. Nếu Naota khởi động lại, có thể phải dán mã mới.")
        return replace(keys, access=pair[0], refresh=pair[1])


_ACCESS_NAMES = ("access_token", "accessToken", "token", "publicToken", "public_token")
_REFRESH_NAMES = ("refresh_token", "refreshToken")


def _named(body, names):
    return next((_tidy(value) for value in (inside(body, name) for name in names) if isinstance(value, str) and _tidy(value)),
                "")


def _good_token(token):
    """Three parts, and not over yet. Anything else must not replace a key that works."""
    expiry = token_expiry(token)
    return bool(re.fullmatch(r"[\w-]+\.[\w-]+\.[\w-]+", token)) and (not expiry or expiry > san.now())


async def _exchange(keys):
    import httpx

    url = keys.refresh_url if keys.refresh_url.lower().startswith("https://") else RENEW_URL
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            answer = await asyncio.wait_for(client.get(
                url, params={"refresh_token": keys.refresh},
                headers={"accept": "application/json", "origin": SITE, "referer": SITE + "/"}), 30)
        body = answer.json() if 200 <= answer.status_code < 300 else None
    except Exception:  # noqa: BLE001 - any failure means "no new keys"
        return None
    access = _named(body, _ACCESS_NAMES)
    if not _good_token(access):
        return None
    before, after = claims_of(keys.access), claims_of(access)
    if any(after[name] != before[name] for name in before.keys() & after.keys()):
        return None
    return access, _named(body, _REFRESH_NAMES) or keys.refresh


HOW_TO_RENEW = ("Hãy đăng nhập lại dropship.thitruongsi.com, lấy mã mới rồi dán vào trang Kết nối, thẻ TTS Dropship.")


async def ready_keys(visit):
    """Keys good enough to send with, renewed ahead of time when less than a day is left."""
    keys = current_keys(visit)
    if not token_expiry(keys.access) or seconds_left(keys.access) >= RENEW_BEFORE:
        return keys
    if not visit.renewed and _usable(keys.refresh):
        newer = await renew(visit, keys)
        if newer and (not token_expiry(newer.access) or seconds_left(newer.access) > 0):
            return newer
        keys = current_keys(visit)
    if seconds_left(keys.access) <= 0:
        raise Stop("Mã đăng nhập TTS Dropship đã hết hạn và không tự gia hạn được. Chưa gửi gì. " + HOW_TO_RENEW)
    visit.warn(f"Mã đăng nhập TTS Dropship chỉ còn khoảng {time_text(seconds_left(keys.access))} và chưa gia hạn được. "
               + HOW_TO_RENEW)
    return keys


def time_text(seconds):
    if seconds <= 0:
        return "0 phút (đã hết hạn)"
    days, hours, minutes = seconds // 86400, seconds % 86400 // 3600, seconds % 3600 // 60
    return f"{days} ngày {hours} giờ" if days else f"{hours} giờ {minutes} phút" if hours else f"{max(1, minutes)} phút"


# --- keeping keys out of what people read ---------------------------------------------------------------
_LOOKS_SECRET = re.compile(r"eyJ[A-Za-z0-9_-]{5,}(?:\.[A-Za-z0-9_-]*){0,2}|(?<=Bearer )[^\s\"',}]{8,}"
                           r"|(?<=refresh_token=)[^\s&\"']+")


def hide_keys(sentence):
    known = set()
    try:
        import mcp_store

        for row in _rows():
            kept = mcp_store.connection_secrets(row["id"]) or {}
            known |= {_tidy(kept.get("access_token")), _tidy(kept.get("refresh_token"))}
    except Exception:  # noqa: BLE001 - the pattern below still applies
        pass
    for entry in list(fresh.values()):
        known |= set(entry["next"] or ())
    for secret in sorted((s for s in known if len(s) >= 8), key=len, reverse=True):
        sentence = sentence.replace(secret, "<token>")
    return _LOOKS_SECRET.sub("<token>", sentence)


def scrub(value):
    return hide_keys(str(value))[:400]

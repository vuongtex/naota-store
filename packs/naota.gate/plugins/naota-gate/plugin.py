"""Naota Gate: lets ChatGPT, Claude and other outside AIs reach Naota as an MCP connector.

What this plugin adds
---------------------
Naota already speaks MCP internally (the hub that Claude Code and Codex use). This plugin opens
a public door to that hub for AIs that live on someone else's website. They connect with the
"custom connector" feature of chatgpt.com or claude.ai, which needs a small OAuth 2.1 server:

  * discovery documents (RFC 9728 protected resource, RFC 8414 authorization server)
  * dynamic client registration (RFC 7591), so nobody has to paste a client id
  * authorization code with PKCE, S256 only
  * refresh tokens that rotate on every use; replaying a spent one kills the whole family
  * token revocation (RFC 7009)

The owner approves a connection on a consent page that relies on the normal dashboard login
(password plus optional 2FA). No extra secret is introduced.

Since 2.0.0 (Naota 1.1.0) the hub also gives this door its own chat tools, so the outside AI can
read Naota chats and post into one as if the owner typed it. The turn then runs on Naota like any
other: the owner watches it stream, can press Stop, and Naota learns from it.

This is a pack rather than a core feature on purpose: Naota keeps every chat on one platform,
and someone who still wants to talk from chatgpt.com or claude.ai opts in by installing this.

Safety rules kept by this file
------------------------------
* No admin password set: every OAuth door answers 404, because consent depends on a login.
* A redirect_uri must point at OpenAI, Anthropic, or the owner's own machine (localhost, for
  Claude Code and Claude Desktop). A client registered by a stranger that points elsewhere
  never receives a code, even if the owner is tricked into approving it.
* Tokens and codes are stored only as SHA-256 hashes, so a leaked file cannot be replayed.
* These tokens are unrelated to the `hub_token` used by Claude Code and Codex.
* The permission level (full / auto / suggest) is chosen on the pack page and re-read on every
  call, so lowering it takes effect at once. The hub enforces it like for any engine.
* Doors that OpenAI or Anthropic servers call are registered with `no_cookie`: the core strips
  cookies before the request reaches us, so no foreign page can ride the owner's session.

Core hooks used: `ctx.register_http`, `ctx.register_well_known`, `ctx.data_dir`, `ctx.slug`.
"""
from __future__ import annotations

import html
import json
import os
import re
import secrets
import threading
import time
from base64 import urlsafe_b64encode
from hashlib import sha256
from urllib.parse import urlencode, urlparse

# ---- lifetimes and limits (seconds / counts) ----
ACCESS_LIFETIME = 60 * 60              # the connector refreshes on its own
REFRESH_LIFETIME = 30 * 24 * 60 * 60   # unused for a month: the owner must approve again
CODE_LIFETIME = 5 * 60                 # one-time authorization code
PENDING_LIFETIME = 10 * 60             # consent page left open longer than this: start over
CLIENT_LIMIT = 20                      # approved AIs remembered after their tokens ran out
STRANGER_LIMIT = 100                   # registrations nobody approved; a flood only pushes out these
REDIRECT_LIMIT, REDIRECT_LENGTH = 10, 1000
PENDING_LIMIT = 100

LEVELS = ("full", "auto", "suggest")
DEFAULT_LEVEL = "full"

# Where an authorization code may be sent.
_EXACT_HOSTS = frozenset(("chatgpt.com", "chat.openai.com", "claude.ai", "claude.com"))
_HOST_SUFFIXES = (".chatgpt.com", ".openai.com", ".claude.ai", ".claude.com", ".anthropic.com")
# Desktop apps on the owner's computer receive the code on a loopback address (RFC 8252). Only
# the machine running the browser can read it, so a remote attacker gains nothing.
_LOOPBACK_HOSTS = frozenset(("localhost", "127.0.0.1", "::1"))

# Before 2.0.0 the plugin slug was this. The core forwards /ext/<old>/ here, and discovery must
# answer for the old address too, or connectors pasted into ChatGPT back then would stop working.
SLUG_CU = "naota-trong-chatgpt"

HUONG_DAN = ("https://github.com/vuongtex/naota-store/blob/main/packs/"
             "naota.gate/docs/HUONG-DAN.md")

# On-disk files inside ctx.data_dir. Their names and keys are the stored format of existing
# installs (and survive the pack rename), so they must not change.
_BOOK_FILE = "kho.json"
_SETTINGS_FILE = "cai-dat.json"
_BOOK_SECTIONS = ("clients", "tokens", "yeu_cau", "ma")
_EXPIRING_SECTIONS = ("tokens", "yeu_cau", "ma")

_LOCK = threading.Lock()


# ============================================================
# Small helpers
# ============================================================

def _route(ctx, tail: str = "", slug: str = "") -> str:
    """Absolute path of one of our routes: /ext/<slug>/<tail>."""
    return "/ext/" + (slug or ctx.slug) + "/" + tail


def _slug_in_use(ctx, request) -> str:
    """The slug the caller used in its URL. A connector saved under the 1.x address must get
    that same address back as `resource`, or it treats the answer as another server."""
    path = str(request.url.path or "") + "/"
    return SLUG_CU if ("/ext/" + SLUG_CU + "/") in path else ctx.slug


def _public_base(request) -> str:
    """Public origin of this Naota, without a trailing slash.

    The custom domain from the branding settings wins because it never changes. Proxy headers
    depend on how the request came in, and an OAuth issuer that changes looks like a new server."""
    try:
        import config as cfgmod
        domain = (cfgmod.read_settings().get("domain") or {}).get("custom") or ""
        domain = domain.strip().lower()
    except Exception:
        domain = ""
    if domain:
        return "https://" + domain
    import web_security
    base = web_security.external_base(
        request.url.scheme, request.url.netloc,
        request.headers.get("x-forwarded-proto", ""),
        request.headers.get("x-forwarded-host", ""))
    return base.rstrip("/")


def _password_set() -> bool:
    try:
        from config import auth_enabled
        return bool(auth_enabled())
    except Exception:
        return False


def _logged_in(request) -> bool:
    import config as cfgmod
    return bool(cfgmod.valid_session(request.cookies.get("naota_session", "")))


def _sha(text: str) -> str:
    # A JSON body may hold a lone surrogate, which plain UTF-8 refuses to encode.
    return sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


_CHALLENGE = re.compile(r"[A-Za-z0-9_-]{43}")   # base64url of a SHA-256, RFC 7636


def _pkce_s256(verifier: str) -> str:
    # Any text may arrive here; one with accents simply hashes to something that does not match.
    digest = sha256(verifier.encode("utf-8", "surrogatepass")).digest()
    return urlsafe_b64encode(digest).decode().rstrip("=")


def _with_query(uri: str, params: dict) -> str:
    joiner = "&" if "?" in uri else "?"
    return uri + joiner + urlencode(params)


def redirect_hop_le(uri: str) -> bool:
    """True when an authorization code may be sent to `uri`."""
    try:
        parts = urlparse(uri)
    except Exception:
        return False
    host = (parts.hostname or "").lower()
    if not host:
        return False
    if host in _LOOPBACK_HOSTS:
        return parts.scheme in ("http", "https")
    if parts.scheme != "https":
        return False
    if host in _EXACT_HOSTS:
        return True
    return any(host.endswith(suffix) for suffix in _HOST_SUFFIXES)


def ten_ai(client_name: str) -> str:
    """Short label of the calling AI, shown on the Naota chat as "from ChatGPT" / "from Claude"."""
    name = str(client_name or "").strip()
    low = name.lower()
    for label, hints in (("ChatGPT", ("chatgpt", "openai")), ("Claude", ("claude", "anthropic"))):
        if any(h in low for h in hints):
            return label
    return name[:40] or "AI"


# ============================================================
# Discovery documents
# ============================================================

def _server_metadata(ctx, base: str) -> dict:
    """RFC 8414 document."""
    endpoint = lambda tail: base + _route(ctx, "oauth/" + tail)  # noqa: E731
    return {
        "issuer": base,
        "scopes_supported": ["naota"],
        "authorization_endpoint": endpoint("authorize"),
        "response_types_supported": ["code"],
        "code_challenge_methods_supported": ["S256"],
        "response_modes_supported": ["query"],
        "token_endpoint": endpoint("token"),
        "token_endpoint_auth_methods_supported": ["none"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "registration_endpoint": endpoint("register"),
        "revocation_endpoint": endpoint("revoke"),
    }


def _resource_metadata(ctx, base: str, slug: str = "") -> dict:
    """RFC 9728 document for the MCP address."""
    return {
        "resource": base + _route(ctx, "mcp", slug),
        "authorization_servers": [base],
        "scopes_supported": ["naota"],
        "bearer_methods_supported": ["header"],
        "resource_name": "Naota",
    }


def _challenge_header(ctx, base: str, reason: str = "", slug: str = "") -> str:
    """WWW-Authenticate value sent with a 401; the connector follows `resource_metadata`.
    HTTP headers are Latin-1 only, so the reason is reduced to ASCII (Vietnamese would 500)."""
    reason = reason.encode("ascii", "ignore").decode()
    fields = ['Bearer realm="naota"', 'error="invalid_token"']
    if reason:
        fields.append('error_description="' + reason + '"')
    doc = base + "/.well-known/oauth-protected-resource" + _route(ctx, "mcp", slug)
    fields.append('resource_metadata="' + doc + '"')
    return ", ".join(fields)


# ============================================================
# Storage: settings file and the book of clients / tokens / pending / codes
# ============================================================

def _read_json(path, fallback: dict) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return fallback
    return value if isinstance(value, dict) else fallback


def _write_json(path, value: dict) -> None:
    """Atomic write, owner-only permissions where the OS supports them."""
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
    try:
        os.chmod(temp, 0o600)
    except OSError:
        pass
    os.replace(temp, path)


def _level(ctx) -> str:
    chosen = _read_json(ctx.data_dir / _SETTINGS_FILE, {}).get("muc_quyen")
    return chosen if chosen in LEVELS else DEFAULT_LEVEL


def dat_muc_quyen(ctx, level: str) -> bool:
    """Store the permission level for outside AIs. False when the value is not a known level."""
    if level not in LEVELS:
        return False
    path = ctx.data_dir / _SETTINGS_FILE
    with _LOCK:
        current = _read_json(path, {})
        current["muc_quyen"] = level
        _write_json(path, current)
    return True


def _load_book(ctx) -> dict:
    """The book lives on disk, not in memory: the core reloads plugins whenever any plugin is
    toggled, and a pending consent lost that way would greet the owner with "expired"."""
    book = _read_json(ctx.data_dir / _BOOK_FILE, {})
    for section in _BOOK_SECTIONS:
        if not isinstance(book.get(section), dict):
            book[section] = {}
    return book


def _save_book(ctx, book: dict) -> None:
    # Drop only what has EXPIRED. A revoked token stays until its own expiry: a rotated refresh
    # token that shows up again means someone holds a copy, and spotting that needs the record.
    now = time.time()
    for section in _EXPIRING_SECTIONS:
        book[section] = {key: rec for key, rec in book[section].items() if rec.get("het", 0) > now}
    _write_json(ctx.data_dir / _BOOK_FILE, book)


def _revoke_family(book: dict, family) -> None:
    for rec in book["tokens"].values():
        if rec.get("ho") == family:
            rec["thu_hoi"] = True


# ============================================================
# OAuth steps (pure functions over the book; HTTP wrappers are in register())
# ============================================================

def _approved_clients(book: dict) -> set:
    """Ids the owner said yes to: marked at approval, or holding a token or a fresh code (books
    written before the mark existed)."""
    used = {rec.get("client") for section in ("tokens", "ma") for rec in book[section].values()}
    return used | {cid for cid, client in book["clients"].items() if client.get("duyet")}


def _mark_approved(book: dict, client_id: str) -> None:
    """Remember the owner's yes. Old approvals without any live token are trimmed here, on the
    owner's own action, never because a stranger registered."""
    client = book["clients"].get(client_id)
    if client:
        client["duyet"] = time.time()
    now = time.time()
    live = {rec.get("client") for section in ("tokens", "ma") for rec in book[section].values()
            if rec.get("het", 0) > now and not rec.get("thu_hoi")}
    spent = sorted((c for c in book["clients"].values() if c.get("duyet") and c["id"] not in live),
                   key=lambda c: c["duyet"])
    for old in spent[:max(0, len(spent) - CLIENT_LIMIT)]:
        book["clients"].pop(old["id"], None)


def _register_client(ctx, body: dict) -> tuple:
    """RFC 7591, only the part the connectors use: public clients, no secret.
    Returns (status, json)."""
    uris = body.get("redirect_uris") if isinstance(body, dict) else None
    valid = (isinstance(uris, list) and bool(uris)
             and len(uris) <= REDIRECT_LIMIT
             and all(isinstance(u, str) and len(u) <= REDIRECT_LENGTH and u.isascii() and redirect_hop_le(u)
                     for u in uris))
    if not valid:
        return 400, {"error": "invalid_redirect_uri",
                     "error_description": "every redirect_uri must be an https address of "
                                          "ChatGPT or Claude, or a localhost address"}
    name = str(body.get("client_name") or "AI")[:120].encode("utf-8", "replace").decode("utf-8")
    with _LOCK:
        book = _load_book(ctx)
        # Anyone may register, so a registration only ever makes room among the unapproved ones.
        # One whose consent page the owner has open right now stays too.
        approved = _approved_clients(book) | {r["client"] for r in book["yeu_cau"].values() if r.get("chu")}
        strangers = sorted((c for c in book["clients"].values() if c["id"] not in approved),
                           key=lambda c: c.get("tao", 0))
        for old in strangers[:max(0, len(strangers) - STRANGER_LIMIT + 1)]:
            book["clients"].pop(old["id"], None)
        client_id = "gate-" + secrets.token_urlsafe(16)
        book["clients"][client_id] = {"id": client_id, "ten": name, "redirect_uris": uris,
                                      "tao": time.time()}
        _save_book(ctx, book)
    return 201, {
        "client_id": client_id,
        "client_name": name,
        "redirect_uris": uris,
        "token_endpoint_auth_method": "none",
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
    }


def _open_consent(ctx, query: dict, owner: bool = False) -> tuple:
    """Validate an authorization request. Returns one of:

    ("error_page", text)   redirect_uri cannot be trusted, so show an error here instead
    ("redirect", url)      an OAuth error reported back to the client
    ("ok", pending)        show the consent page for this pending request
    """
    client_id = str(query.get("client_id") or "")
    with _LOCK:
        book = _load_book(ctx)
        client = book["clients"].get(client_id)
        if not client:
            return "error_page", ("Naota không nhận ra kết nối này. Bạn mở lại ChatGPT hoặc "
                                  "Claude rồi bấm kết nối lại nhé.")
        back = str(query.get("redirect_uri") or "")
        if back not in client["redirect_uris"]:
            return "error_page", "Địa chỉ quay về khác với địa chỉ lúc đăng ký."
        state = str(query.get("state") or "")
        if query.get("response_type") != "code":
            return "redirect", _with_query(back, {
                "error": "unsupported_response_type",
                "error_description": "only response_type=code is supported", "state": state})
        if not _CHALLENGE.fullmatch(str(query.get("code_challenge") or "")) \
                or query.get("code_challenge_method") != "S256":
            return "redirect", _with_query(back, {
                "error": "invalid_request",
                "error_description": "PKCE with S256 is required", "state": state})
        pending = {
            "id": secrets.token_urlsafe(24),
            "client": client_id,
            "ten": client["ten"],
            "redirect_uri": back,
            "state": state,
            "challenge": str(query["code_challenge"])[:128],
            "het": time.time() + PENDING_LIFETIME,
            "chu": owner,     # opened in the owner's signed-in browser
        }
        waiting = book["yeu_cau"]
        while len(waiting) >= PENDING_LIMIT:
            # Requests opened by strangers go first, so they cannot close the owner's consent page.
            soonest = min(waiting, key=lambda key: (bool(waiting[key].get("chu")), waiting[key]["het"]))
            waiting.pop(soonest, None)
        waiting[pending["id"]] = pending
        _save_book(ctx, book)
    return "ok", pending


def _close_consent(ctx, pending_id: str, approved: bool):
    """The owner pressed Allow or Deny. Returns the URL back to the client, or None when the
    pending request is unknown or too old."""
    with _LOCK:
        book = _load_book(ctx)
        pending = book["yeu_cau"].pop(pending_id or "", None)
        if not pending or pending.get("het", 0) < time.time():
            _save_book(ctx, book)
            return None
        if approved:
            code = secrets.token_urlsafe(32)
            book["ma"][_sha(code)] = {"client": pending["client"],
                                      "redirect_uri": pending["redirect_uri"],
                                      "challenge": pending["challenge"],
                                      "het": time.time() + CODE_LIFETIME}
            _mark_approved(book, pending["client"])
            params = {"code": code}
        else:
            params = {"error": "access_denied",
                      "error_description": "the Naota owner declined"}
        if pending["state"]:
            params["state"] = pending["state"]
        _save_book(ctx, book)
    return _with_query(pending["redirect_uri"], params)


def _mint_pair(book: dict, client_id: str, family: str) -> dict:
    """New access + refresh token. `family` links every refresh generation of one approval."""
    now = time.time()
    access, refresh = secrets.token_urlsafe(32), secrets.token_urlsafe(40)
    book["tokens"][_sha(access)] = {"loai": "access", "client": client_id, "ho": family,
                                    "het": now + ACCESS_LIFETIME}
    book["tokens"][_sha(refresh)] = {"loai": "refresh", "client": client_id, "ho": family,
                                     "het": now + REFRESH_LIFETIME}
    return {"access_token": access, "token_type": "Bearer", "expires_in": ACCESS_LIFETIME,
            "refresh_token": refresh, "scope": "naota"}


def _redeem_code(ctx, form: dict, client_id: str) -> tuple:
    code, verifier = str(form.get("code") or ""), str(form.get("code_verifier") or "")
    if not (code and verifier and client_id):
        return 400, {"error": "invalid_request"}
    with _LOCK:
        book = _load_book(ctx)
        # Spend the code first and persist that, so it is single-use even if a check below fails.
        grant = book["ma"].pop(_sha(code), None)
        _save_book(ctx, book)
        if not grant or grant["client"] != client_id or grant.get("het", 0) < time.time():
            return 400, {"error": "invalid_grant"}
        back = form.get("redirect_uri")
        if back and back != grant["redirect_uri"]:
            return 400, {"error": "invalid_grant", "error_description": "redirect_uri mismatch"}
        if not secrets.compare_digest(_pkce_s256(verifier), grant["challenge"]):
            return 400, {"error": "invalid_grant", "error_description": "PKCE verification failed"}
        if client_id not in book["clients"]:
            return 400, {"error": "invalid_client"}
        pair = _mint_pair(book, client_id, secrets.token_urlsafe(12))
        _save_book(ctx, book)
    return 200, pair


def _rotate_refresh(ctx, form: dict, client_id: str) -> tuple:
    old = str(form.get("refresh_token") or "")
    if not (old and client_id):
        return 400, {"error": "invalid_request"}
    with _LOCK:
        book = _load_book(ctx)
        rec = book["tokens"].get(_sha(old))
        if not rec or rec.get("loai") != "refresh" or rec.get("client") != client_id:
            return 400, {"error": "invalid_grant"}
        if rec.get("thu_hoi"):
            # A refresh token that was already rotated came back: a copy exists somewhere.
            # Cut the whole family so the owner approves again, instead of two parties sharing it.
            _revoke_family(book, rec.get("ho"))
            _save_book(ctx, book)
            return 400, {"error": "invalid_grant", "error_description": "refresh token already used"}
        if rec.get("het", 0) < time.time():
            return 400, {"error": "invalid_grant"}
        rec["thu_hoi"] = True
        pair = _mint_pair(book, client_id, rec["ho"])
        _save_book(ctx, book)
    return 200, pair


def _token_endpoint(ctx, form: dict) -> tuple:
    """POST oauth/token. Public clients: no client_secret, PKCE instead. Returns (status, json)."""
    client_id = str(form.get("client_id") or "")
    grant = form.get("grant_type")
    if grant == "authorization_code":
        return _redeem_code(ctx, form, client_id)
    if grant == "refresh_token":
        return _rotate_refresh(ctx, form, client_id)
    return 400, {"error": "unsupported_grant_type"}


def _live_access(ctx, raw: str):
    """Record of an unexpired, unrevoked access token, else None."""
    if not raw:
        return None
    rec = _load_book(ctx)["tokens"].get(_sha(raw))
    if not rec or rec.get("loai") != "access" or rec.get("thu_hoi"):
        return None
    return rec if rec.get("het", 0) >= time.time() else None


def _caller_label(ctx, rec) -> str:
    """AI label for a token, from the name its client registered with."""
    client_id = str((rec or {}).get("client") or "")
    client = _load_book(ctx)["clients"].get(client_id) or {}
    return ten_ai(client.get("ten") or "")


def _revoke(ctx, raw: str) -> None:
    """RFC 7009: revoke a token and its family. Silent whether or not the token exists."""
    if not raw:
        return
    with _LOCK:
        book = _load_book(ctx)
        rec = book["tokens"].get(_sha(raw))
        if rec:
            _revoke_family(book, rec.get("ho"))
            _save_book(ctx, book)


def _disconnect_everything(ctx) -> int:
    """The "disconnect all" button: wipe clients, tokens, pending requests and codes.
    Returns how many clients were removed."""
    with _LOCK:
        removed = len(_load_book(ctx)["clients"])
        _save_book(ctx, {section: {} for section in _BOOK_SECTIONS})
    return removed


def _active_connections(ctx) -> int:
    """Approvals still alive: one per family that holds a usable refresh token."""
    now = time.time()
    families = set()
    for rec in _load_book(ctx)["tokens"].values():
        if rec.get("loai") == "refresh" and not rec.get("thu_hoi") and rec.get("het", 0) > now:
            families.add(rec.get("ho"))
    return len(families)


# ============================================================
# Pages (text at least 16px: the owner often approves on a phone)
# ============================================================

_STYLE = """
:root { color-scheme: light dark; --bg:#f4f3ef; --card:#ffffff; --ink:#0e1116; --muted:#5f6368;
        --line:#dad7cf; --accent:#fccb1d; --accent-hover:#ffb100; --on-accent:#0e1116;
        --link:#006b9e; --bad:#c62828; --good:#2e7d32; }
@media (prefers-color-scheme: dark) {
  :root { --bg:#121314; --card:#1d1e20; --ink:#ececec; --muted:#a7a9ad; --line:#38393c;
          --link:#009fe3; --bad:#ef7676; --good:#6fd38a; }
}
* { box-sizing: border-box; }
body { margin:0; min-height:100vh; padding:16px; display:flex; align-items:center;
       justify-content:center; background:var(--bg); color:var(--ink); font-size:17px;
       line-height:1.55; font-family:"Be Vietnam Pro",-apple-system,"Segoe UI",Roboto,sans-serif; }
.card { width:100%; max-width:480px; background:var(--card); border:1px solid var(--line);
        border-radius:16px; padding:26px 22px; }
h1 { font-size:22px; margin:0 0 10px; }
h2 { font-size:18px; margin:24px 0 8px; }
p { margin:0 0 14px; }
ul { margin:0 0 18px; padding-left:20px; }
li { margin-bottom:6px; }
.muted { color:var(--muted); font-size:16px; }
.bad { color:var(--bad); font-size:16px; margin-top:10px; }
.good { color:var(--good); font-size:16px; margin-top:10px; }
label { display:block; font-size:16px; margin:12px 0 6px; }
input, select { width:100%; font-size:17px; padding:12px; border:1px solid var(--line);
                border-radius:10px; background:transparent; color:inherit; }
button { width:100%; margin-top:12px; padding:13px; font-size:17px; border:0; border-radius:10px;
         cursor:pointer; }
.primary { background:var(--accent); color:var(--on-accent); font-weight:600; }
.primary:hover { background:var(--accent-hover); }
.plain { background:transparent; color:var(--ink); border:1px solid var(--line); }
code { font-size:16px; word-break:break-all; }
a { color:var(--link); }
.row { display:flex; gap:8px; align-items:stretch; }
.row input { flex:1; }
.row button { width:auto; margin:0; padding:0 16px; }
"""

_LEVEL_TEXT = {
    "full": "Toàn quyền: đọc dữ liệu, nhắn vào khung chat để Naota làm, và làm việc thật như gửi tin, tạo đơn, đăng bài",
    "auto": "Tự làm có giới hạn: đọc dữ liệu và viết bản nháp, không làm việc gì ra bên ngoài",
    "suggest": "Chỉ đọc và gợi ý: không ghi file, không làm việc gì ra bên ngoài",
}


def _page(body: str, status: int = 200):
    # Referrer policy is `same-origin`. The consent URL carries state and code_challenge, which
    # must not leak to other sites; both `same-origin` and `no-referrer` stop that. But with
    # `no-referrer` the browser sends `Origin: null` on form submit, and Naota's CSRF guard
    # rejects that, so the Allow button would fail.
    from starlette.responses import HTMLResponse
    document = (
        '<!doctype html><html lang="vi"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta name="referrer" content="same-origin">'
        '<title>Naota Gate</title><style>' + _STYLE + '</style></head>'
        '<body><div class="card">' + body + '</div></body></html>'
    )
    return HTMLResponse(document, status_code=status, headers={
        "Cache-Control": "no-store",
        "X-Frame-Options": "DENY",
        "Content-Security-Policy": "frame-ancestors 'none'",
    })


def _error_page(text: str, status: int = 400):
    return _page("<h1>Chưa kết nối được</h1><p>" + html.escape(text) + "</p>", status)


_LOGIN_BODY = """
<h1>Đăng nhập Naota</h1>
<p class="muted">Có một AI (ChatGPT, Claude...) đang xin dùng Naota của bạn. Bạn đăng nhập để xem và quyết định.</p>
<form id="login">
  <label for="user">Tài khoản</label>
  <input id="user" name="username" autocomplete="username" required>
  <label for="pass">Mật khẩu</label>
  <input id="pass" name="password" type="password" autocomplete="current-password" required>
  <div id="otp-box" hidden>
    <label for="otp">Mã xác thực 2 lớp</label>
    <input id="otp" name="code" inputmode="numeric" autocomplete="one-time-code">
  </div>
  <div id="msg" class="bad" role="alert"></div>
  <button class="primary" type="submit">Đăng nhập</button>
</form>
<script>
(function () {
  var form = document.getElementById("login");
  var msg = document.getElementById("msg");
  form.addEventListener("submit", function (event) {
    event.preventDefault();
    msg.textContent = "";
    fetch("/auth/login", {method: "POST", body: new FormData(form), credentials: "same-origin"})
      .then(function (res) { return res.json(); })
      .then(function (data) {
        if (data.ok) { window.location.reload(); return; }
        if (data.needs_2fa) { document.getElementById("otp-box").hidden = false; }
        msg.textContent = data.error || "Đăng nhập chưa được. Bạn thử lại nhé.";
      })
      .catch(function () { msg.textContent = "Chưa gọi được Naota. Bạn thử lại nhé."; });
  });
})();
</script>"""


def _login_page():
    """The browser has no dashboard session: sign in right here, then the page reloads."""
    return _page(_LOGIN_BODY)


def _consent_page(ctx, pending: dict):
    level = _level(ctx)
    label = html.escape(ten_ai(pending["ten"]))
    name = html.escape(pending["ten"])
    host = html.escape(urlparse(pending["redirect_uri"]).hostname or "")
    level_text = html.escape(_LEVEL_TEXT.get(level, level))
    action = html.escape(_route(ctx, "oauth/authorize"))
    pending_id = html.escape(pending["id"])
    return _page(
        "<h1>Cho " + label + " dùng Naota của bạn?</h1>"
        "<p><b>" + name + "</b> ở <code>" + host + "</code> xin gọi các công cụ của Naota.</p>"
        "<p>Nếu bạn cho phép, AI này sẽ:</p><ul>"
        "<li>Dùng các kết nối bạn đã bật trong Naota (bán hàng, quảng cáo, lịch, Zalo...)</li>"
        "<li>Đọc hội thoại của Naota. Ở mức Toàn quyền, nó còn nhắn vào khung chat để Naota làm tiếp</li>"
        "<li>Đọc và ghi trong brain đang mở, tạo việc và đặt nhắc lịch</li>"
        "<li>Mức quyền hiện tại: " + level_text + "</li></ul>"
        '<p class="muted">Bạn đổi mức quyền hay ngắt kết nối lúc nào cũng được: vào trang Plugin, '
        "tìm thẻ Naota Gate, bấm Mở trang.</p>"
        '<form method="post" action="' + action + '">'
        '<input type="hidden" name="yeu_cau" value="' + pending_id + '">'
        '<button class="primary" name="hanh_dong" value="cho_phep" type="submit">Cho phép</button>'
        '<button class="plain" name="hanh_dong" value="tu_choi" type="submit">Từ chối</button>'
        "</form>")


_SETTINGS_SCRIPT = """
<script>
(function () {
  var note = document.getElementById("note");
  function say(kind, text) { note.className = kind; note.textContent = text; }
  function post(path, payload) {
    return fetch(path, {method: "POST", credentials: "same-origin",
                        headers: {"Content-Type": "application/json"},
                        body: JSON.stringify(payload || {})})
      .then(function (res) {
        return res.json().catch(function () { return {}; }).then(function (data) {
          if (!res.ok || !data.ok) { throw new Error(data.error || ("Lỗi " + res.status)); }
          return data;
        });
      });
  }
  document.getElementById("copy").addEventListener("click", function (event) {
    var field = document.getElementById("address");
    var button = event.currentTarget;
    var done = function () {
      button.textContent = "Đã chép";
      setTimeout(function () { button.textContent = "Chép"; }, 1500);
    };
    if (navigator.clipboard) {
      navigator.clipboard.writeText(field.value).then(done, function () {
        field.select(); document.execCommand("copy"); done();
      });
    } else { field.select(); document.execCommand("copy"); done(); }
  });
  document.getElementById("level").addEventListener("change", function (event) {
    say("muted", "Đang lưu...");
    post(__LEVEL_URL__, {muc_quyen: event.target.value})
      .then(function () { say("good", "Đã lưu. Từ lần gọi sau là dùng mức mới."); })
      .catch(function (err) { say("bad", err.message); });
  });
  document.getElementById("cut").addEventListener("click", function () {
    if (!window.confirm("Ngắt hết mọi kết nối? Muốn dùng lại thì phải kết nối lại từ ChatGPT hoặc Claude.")) { return; }
    post(__CUT_URL__)
      .then(function () {
        document.getElementById("count").textContent = "0";
        say("good", "Đã ngắt hết mọi kết nối.");
      })
      .catch(function (err) { say("bad", err.message); });
  });
})();
</script>"""


def _settings_page(ctx, request):
    base = _public_base(request)
    intro = (
        "<h1>Naota Gate</h1>"
        '<p class="muted">Cổng để ChatGPT, Claude và AI khác làm việc cùng Naota. AI đó đọc được '
        "hội thoại của Naota và nhắn vào khung chat giống như bạn gõ. Bạn xem tiến độ ngay trên Naota. "
        '<a href="' + HUONG_DAN + '" target="_blank" rel="noopener">Xem hướng dẫn từng bước</a></p>')
    if not _password_set():
        return _page(intro + (
            '<p class="bad">Naota chưa có mật khẩu quản trị. Bước Cho phép cần đăng nhập, nên cổng '
            "này đang đóng. Bạn đặt mật khẩu trong Cài đặt rồi quay lại đây.</p>"))
    level = _level(ctx)
    options = "".join(
        '<option value="' + key + '"' + (" selected" if key == level else "") + ">"
        + html.escape(_LEVEL_TEXT[key]) + "</option>"
        for key in LEVELS)
    https_note = "" if base.startswith("https://") else (
        '<p class="bad">ChatGPT và Claude chỉ nhận địa chỉ https. Bạn gắn tên miền riêng cho Naota '
        "(Cài đặt, mục Giọng nói, thương hiệu và truy cập) rồi tải lại trang này.</p>")
    script = (_SETTINGS_SCRIPT
              .replace("__LEVEL_URL__", json.dumps(_route(ctx, "cai-dat")))
              .replace("__CUT_URL__", json.dumps(_route(ctx, "ngat"))))
    body = (
        intro
        + "<h2>1. Dán địa chỉ này vào ChatGPT hoặc Claude</h2>"
        '<p class="muted"><b>ChatGPT:</b> vào Settings, Apps &amp; Connectors, bật Developer mode, '
        'rồi bấm Create. Dán vào ô "MCP Server URL" và chọn OAuth.</p>'
        '<p class="muted"><b>Claude:</b> vào Settings, Connectors, bấm Add custom connector, '
        "dán địa chỉ rồi bấm Add.</p>"
        '<div class="row"><input id="address" readonly value="'
        + html.escape(base + _route(ctx, "mcp")) + '">'
        '<button class="plain" id="copy" type="button">Chép</button></div>'
        + https_note
        + "<h2>2. AI bên ngoài được làm tới đâu</h2>"
        '<select id="level">' + options + "</select>"
        '<div id="note" class="muted" role="status"></div>'
        + '<h2>3. Số kết nối đang dùng: <span id="count">' + str(_active_connections(ctx))
        + "</span></h2>"
        '<button class="plain" id="cut" type="button">Ngắt mọi kết nối</button>'
        + script)
    return _page(body)


# ============================================================
# HTTP plumbing
# ============================================================

_NO_CACHE = {"Cache-Control": "no-store", "Pragma": "no-cache"}


def _json(payload, status: int = 200):
    from starlette.responses import JSONResponse as Reply
    return Reply(content=payload, status_code=status, headers=dict(_NO_CACHE))


def _closed():
    # 404 rather than 403: without a password this door does not exist and advertises nothing.
    from starlette.responses import JSONResponse
    return JSONResponse({"error": "not_found"}, status_code=404)


async def _read_body(request) -> dict:
    """POST body as a dict. OAuth sends forms; some clients send JSON instead."""
    kind = (request.headers.get("content-type") or "").lower()
    try:
        if "application/json" in kind:
            data = await request.json()
            return data if isinstance(data, dict) else {}
        return dict(await request.form())
    except Exception:
        return {}


def _bearer(request) -> str:
    header = str(request.headers.get("authorization") or "")
    if header[:7].lower() != "bearer ":
        return ""
    return header[7:].strip()


def register(ctx):
    # ---- discovery: must sit at the domain root, hence register_well_known ----
    resource_prefix = "/.well-known/oauth-protected-resource"

    def resource_doc(request, ctx):
        if not _password_set():
            return _closed()
        tail = request.url.path[len(resource_prefix):].rstrip("/")
        old_address = _route(ctx, "mcp", SLUG_CU)
        if tail not in ("", _route(ctx, "mcp"), old_address):
            return _closed()
        slug = SLUG_CU if tail == old_address else ""
        return _json(_resource_metadata(ctx, _public_base(request), slug))

    def server_doc(request, ctx):
        if not _password_set():
            return _closed()
        return _json(_server_metadata(ctx, _public_base(request)))

    ctx.register_well_known("oauth-protected-resource", resource_doc)
    ctx.register_well_known("oauth-authorization-server", server_doc)
    ctx.register_well_known("openid-configuration", server_doc)

    # ---- dynamic client registration ----
    async def register_client(request, ctx):
        if not _password_set():
            return _closed()
        try:
            body = await request.json()
        except Exception:
            body = {}
        status, payload = _register_client(ctx, body if isinstance(body, dict) else {})
        return _json(payload, status)

    ctx.register_http("oauth/register", register_client, methods=("POST",),
                      public=True, no_cookie=True)

    # ---- consent ----
    # GET is public but KEEPS cookies, so a signed-out browser can log in on the spot.
    # POST is not public: the core demands a real browser session and checks CSRF.
    def consent_get(request, ctx):
        from starlette.responses import RedirectResponse
        if not _password_set():
            return _error_page("Naota chưa có mật khẩu quản trị, nên chưa nối được với AI bên ngoài.", 404)
        outcome, value = _open_consent(ctx, dict(request.query_params), _logged_in(request))
        if outcome == "error_page":
            return _error_page(value)
        if outcome == "redirect":
            return RedirectResponse(value, status_code=302)
        if not _logged_in(request):
            return _login_page()
        return _consent_page(ctx, value)

    async def consent_post(request, ctx):
        from starlette.responses import RedirectResponse
        if not _password_set():
            return _error_page("Naota chưa có mật khẩu quản trị.", 404)
        form = await _read_body(request)
        target = _close_consent(ctx, str(form.get("yeu_cau") or ""),
                                form.get("hanh_dong") == "cho_phep")
        if not target:
            return _error_page("Yêu cầu này đã quá hạn. Bạn mở lại ChatGPT hoặc Claude rồi kết nối lại nhé.")
        return RedirectResponse(target, status_code=302)

    ctx.register_http("oauth/authorize", consent_get, public=True)
    ctx.register_http("oauth/authorize", consent_post, methods=("POST",))

    # ---- token exchange and revocation ----
    async def token(request, ctx):
        if not _password_set():
            return _closed()
        status, payload = _token_endpoint(ctx, await _read_body(request))
        return _json(payload, status)

    async def revoke(request, ctx):
        if not _password_set():
            return _closed()
        form = await _read_body(request)
        _revoke(ctx, str(form.get("token") or ""))
        return _json({})

    ctx.register_http("oauth/token", token, methods=("POST",), public=True, no_cookie=True)
    ctx.register_http("oauth/revoke", revoke, methods=("POST",), public=True, no_cookie=True)

    # ---- MCP (stateless Streamable HTTP) ----
    async def mcp_post(request, ctx):
        if not _password_set():
            return _closed()
        rec = _live_access(ctx, _bearer(request))
        if not rec:
            from starlette.responses import JSONResponse
            header = _challenge_header(ctx, _public_base(request),
                                       "missing, invalid or expired token",
                                       _slug_in_use(ctx, request))
            return JSONResponse(
                {"error": "unauthorized", "error_description": "reconnect from ChatGPT or Claude"},
                status_code=401, headers={"WWW-Authenticate": header})
        import mcp_hub
        # The level is read per call, never baked into the token, so lowering it bites at once.
        # include_ambient=False: the Claude account's own native tools do not belong here.
        # raw_vault=None: Naota picks the brain itself; no header from outside chooses it.
        # gate: unlocks the core's chat tools for this door and names the caller, so the Naota
        # chat shows "from ChatGPT" / "from Claude".
        return await mcp_hub.tra_loi_jsonrpc(
            request, _level(ctx), include_plugins=True, include_ambient=False,
            raw_vault=None, gate={"source": _caller_label(ctx, rec)})

    def mcp_other(request, ctx):
        # No server-initiated stream and no session to delete: only POST is meaningful.
        if not _password_set():
            return _closed()
        from starlette.responses import JSONResponse
        return JSONResponse(
            {"jsonrpc": "2.0", "id": None,
             "error": {"code": -32000, "message": "Only POST is accepted."}},
            status_code=405, headers={"Allow": "POST"})

    ctx.register_http("mcp", mcp_post, methods=("POST",), public=True, no_cookie=True)
    ctx.register_http("mcp", mcp_other, methods=("GET", "DELETE"), public=True, no_cookie=True)

    # ---- the pack's own page (the core requires a real browser session for these) ----
    def settings_get(request, ctx):
        return _settings_page(ctx, request)

    async def settings_post(request, ctx):
        form = await _read_body(request)
        if not dat_muc_quyen(ctx, str(form.get("muc_quyen") or "")):
            return _json({"ok": False, "error": "Mức quyền này không có."}, 400)
        return _json({"ok": True, "muc_quyen": _level(ctx)})

    def disconnect_post(request, ctx):
        return _json({"ok": True, "da_ngat": _disconnect_everything(ctx)})

    ctx.register_http("", settings_get)
    ctx.register_http("cai-dat", settings_post, methods=("POST",))
    ctx.register_http("ngat", disconnect_post, methods=("POST",))

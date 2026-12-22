"""The HTTP side of Naota Gate: read a request, ask the rules, build the answer.

Specifications followed: MCP authorization 2025-11-25, OAuth 2.1 draft, RFC 7009, 7591, 7636, 8414, 9728.
"""
import asyncio
import json
import re
import time
from urllib.parse import parse_qsl, urlencode

from starlette.responses import JSONResponse, Response

from . import addresses, grants, pages, passport
from .store import LEVELS, Store

SCOPE = "naota"
BODY_MAX = 64 * 1024
STATE_MAX = 8192
QUIET = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
_S256 = re.compile(r"[A-Za-z0-9_-]{43}")


# --- small tools

def _has_password() -> bool:
    import config

    return config.auth_enabled()


def _session_of(request) -> str:
    """The dashboard session of this browser if it is signed in, else ''."""
    import config

    cookie = request.cookies.get("naota_session", "")
    return cookie if cookie and config.valid_session(cookie) else ""


def _json(data, status=200, **headers) -> JSONResponse:
    return JSONResponse(data, status_code=status, headers={**QUIET, **headers})


def _closed() -> JSONResponse:
    """Without an admin password nobody can approve anything, so the door is not there at all."""
    return _json({"error": "not_found"}, 404)


def _refusal(error: str, why: str) -> JSONResponse:
    return _json({"error": error, "error_description": why}, 400)


def _from_other_site(request) -> bool:
    # Second lock behind the core's Origin check. Older browsers do not send this header.
    return request.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none")


async def _body(request) -> bytes:
    """The request body, b'' when it is bigger than any honest client would send."""
    got = bytearray()
    async for piece in request.stream():
        got += piece
        if len(got) > BODY_MAX:
            return b""
    return bytes(got)


def _object(raw: bytes):
    try:
        return json.loads(raw)
    except (ValueError, RecursionError):
        return None


async def _fields(request) -> dict:
    """Text fields of a form or JSON body. Anything that is not text counts as not sent."""
    raw = await _body(request)
    if "json" in request.headers.get("content-type", "").lower():
        sent = _object(raw)
        sent = sent if isinstance(sent, dict) else {}
        return {key: value for key, value in sent.items() if isinstance(value, str)}
    try:
        return dict(parse_qsl(raw.decode("utf-8", "replace"), keep_blank_values=True, max_num_fields=60))
    except ValueError:
        return {}


# --- discovery

def resource_document(request, ctx):
    if not _has_password():
        return _closed()
    below = request.scope["path"].split("/.well-known/oauth-protected-resource", 1)[-1]
    slug = addresses.slug_of(below) if below.rstrip("/") else addresses.CURRENT
    if not slug or below.rstrip("/") not in ("", f"/ext/{slug}/mcp"):
        return _json({"error": "not_found"}, 404)
    origin = addresses.public_origin(request)
    return _json({"resource": addresses.door(origin, slug), "authorization_servers": [origin],
                  "scopes_supported": [SCOPE], "bearer_methods_supported": ["header"],
                  "resource_name": "Naota Gate"})


def server_document(request, ctx):
    if not _has_password():
        return _closed()
    origin = addresses.public_origin(request)
    oauth = f"{origin}/ext/{addresses.CURRENT}/oauth"
    return _json({
        "issuer": origin,
        "authorization_endpoint": f"{oauth}/authorize",
        "token_endpoint": f"{oauth}/token",
        "registration_endpoint": f"{oauth}/register",
        "revocation_endpoint": f"{oauth}/revoke",
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": ["none"],
        "revocation_endpoint_auth_methods_supported": ["none"],
        "scopes_supported": [SCOPE],
    })


# --- MCP

def source_name(registered_name: str) -> str:
    """How NAOTA labels this AI. Notes are filed under it, so the mapping must never change."""
    seen = registered_name.lower()
    if "chatgpt" in seen or "openai" in seen:
        return "ChatGPT"
    if "claude" in seen or "anthropic" in seen:
        return "Claude"
    return registered_name[:40].strip() or "AI"


def _who_calls(store: Store, token: str):
    """(name of the AI, level) for a good access token, else None."""
    book = store.read()
    row = grants.bearer_of(book, token, time.time())
    if not row:
        return None
    client = str(row.get("client") or "")
    app = book["clients"].get(client)
    if app is None and passport.is_passport(client):
        app = passport.read(store.signing_key(), client)
    return source_name(passport.tidy_name((app or {}).get("ten"))), store.level()


async def mcp(request, ctx):
    if not await asyncio.to_thread(_has_password):
        return _closed()
    origin = await asyncio.to_thread(addresses.public_origin, request)
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    token = token.strip()
    known = None
    if scheme.lower() == "bearer" and token:
        known = await asyncio.to_thread(_who_calls, Store(ctx.data_dir), token)
    if not known:
        return _challenge(request, origin, bool(token))
    import mcp_hub

    name, level = known
    return await mcp_hub.tra_loi_jsonrpc(request, level, include_plugins=True, include_ambient=False,
                                         raw_vault=None, gate={"source": name, "base_url": origin})


def _challenge(request, origin: str, had_token: bool):
    slug = addresses.slug_of(request.scope["path"]) or addresses.CURRENT
    says = [f'resource_metadata="{origin}/.well-known/oauth-protected-resource/ext/{slug}/mcp"', f'scope="{SCOPE}"']
    if had_token:
        says.insert(0, 'error="invalid_token"')
    return _json({"error": "invalid_token" if had_token else "unauthorized"}, 401,
                 **{"WWW-Authenticate": "Bearer " + ", ".join(says)})


def mcp_wrong_method(request, ctx):
    return _json({"error": "method_not_allowed"}, 405, Allow="POST") if _has_password() else _closed()


# --- registration

async def register_app(request, ctx):
    if not await asyncio.to_thread(_has_password):
        return _closed()
    sent = _object(await _body(request))
    sent = sent if isinstance(sent, dict) else {}
    uris = sent.get("redirect_uris")
    if not addresses.good_registration(uris):
        return _refusal("invalid_redirect_uri",
                        "redirect_uris must be a short list of ChatGPT, Claude or loopback addresses")
    name, now = passport.tidy_name(sent.get("client_name")), time.time()
    key = await asyncio.to_thread(Store(ctx.data_dir).signing_key)
    return _json({
        "client_id": passport.issue(key, name, uris, now),
        "client_id_issued_at": int(now),
        "client_name": name,
        "redirect_uris": uris,
        "token_endpoint_auth_method": "none",
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        "scope": SCOPE,
    }, 201)


def _find_app(store: Store, client_id: str):
    """The registration behind an id: a stored row (allowed before, or from an earlier version) or
    the one signed into the id itself."""
    if not client_id:
        return None
    row = store.read()["clients"].get(client_id)
    if row:
        return {**row, "id": client_id, "ten": passport.tidy_name(row.get("ten"))}
    return passport.read(store.signing_key(), client_id) if passport.is_passport(client_id) else None


# --- approval

def _go_back(uri: str, state, **answer) -> Response:
    """302 to the app. `uri` passed addresses.registered(), so it is plain ASCII on an allowed host."""
    if state is not None:
        answer["state"] = state
    joint = "" if uri.endswith(("?", "&")) else "&" if "?" in uri else "?"
    return Response(status_code=302, headers={**QUIET, "Location": uri + joint + urlencode(answer)})


def consent_page(request, ctx):
    if not _has_password():
        return _closed()
    asked, store = request.query_params, Store(ctx.data_dir)
    app = _find_app(store, asked.get("client_id", ""))
    if not app:
        return pages.stopped("NAOTA không nhận ra ứng dụng này",
                             "Có thể bạn đã ngắt mọi kết nối trước đó. Hãy xoá kết nối NAOTA cũ bên ChatGPT hoặc "
                             "Claude, rồi thêm lại từ đầu.")
    uri, state = asked.get("redirect_uri", ""), asked.get("state")
    back = addresses.registered(uri, app.get("redirect_uris"))
    if not back:
        return pages.stopped("Địa chỉ trả về không đúng",
                             "Ứng dụng muốn nhận chìa khoá ở một nơi nó chưa khai với NAOTA. Để an toàn, NAOTA đã "
                             "dừng lại. Hãy đóng trang này.")
    if asked.get("response_type") != "code":
        return _go_back(uri, state, error="unsupported_response_type")
    challenge = asked.get("code_challenge", "")
    if asked.get("code_challenge_method") != "S256" or not _S256.fullmatch(challenge) or len(state or "") > STATE_MAX:
        return _go_back(uri, state, error="invalid_request")
    session = _session_of(request)
    if not session:
        return pages.sign_in()
    with store.change() as book:
        consent = grants.open_consent(book, app, uri, state, challenge, session, time.time())
    return pages.consent(f"/ext/{ctx.slug}/oauth/authorize", consent, app.get("ten") or "", back, store.level())


async def consent_answer(request, ctx):
    if not await asyncio.to_thread(_has_password):
        return _closed()
    session = await asyncio.to_thread(_session_of, request)
    if not session or _from_other_site(request):
        return _json({"error": "forbidden"}, 403)
    sent = await _fields(request)
    return await asyncio.to_thread(_settle, Store(ctx.data_dir), sent, session)


def _settle(store: Store, sent: dict, session: str):
    choice, now, code = sent.get("tra_loi"), time.time(), ""
    with store.change() as book:
        consent = grants.close_consent(book, sent.get("yeu_cau", ""), session, now)
        # Checked again: the row may have been written by an older version with looser rules.
        if consent and not addresses.parse_back(consent.get("redirect_uri")):
            consent = None
        if consent and choice == "dong_y":
            code = grants.allow(book, consent, now)
    if not consent or choice not in ("dong_y", "tu_choi"):
        return pages.stopped("Lượt xin phép này đã hết hạn",
                             "Mỗi lượt chỉ dùng một lần và có hạn 10 phút. Hãy quay lại ChatGPT hoặc Claude rồi bấm "
                             "kết nối lại.")
    if code:
        return _go_back(consent["redirect_uri"], consent.get("state"), code=code)
    return _go_back(consent["redirect_uri"], consent.get("state"), error="access_denied")


# --- tokens

async def token(request, ctx):
    if not await asyncio.to_thread(_has_password):
        return _closed()
    sent = await _fields(request)
    return await asyncio.to_thread(_hand_out, Store(ctx.data_dir), sent)


def _hand_out(store: Store, sent: dict):
    kind, client, now = sent.get("grant_type"), sent.get("client_id"), time.time()
    if not kind:
        return _refusal("invalid_request", "grant_type is missing")
    if kind == "authorization_code":
        code, verifier = sent.get("code"), sent.get("code_verifier")
        with store.change() as book:
            grant = grants.burn_code(book, code) if code else None
            if not (code and client and verifier):
                pair, missing = None, True
            else:
                pair, missing = grants.exchange(book, grant, client, verifier, sent.get("redirect_uri"), now), False
    elif kind == "refresh_token":
        old = sent.get("refresh_token")
        pair, missing = None, not (old and client)
        if not missing:
            with store.change() as book:
                pair = grants.renew(book, old, client, now)
    else:
        return _refusal("unsupported_grant_type", "use authorization_code or refresh_token")
    if missing:
        return _refusal("invalid_request", "a required field is missing")
    return _json(pair) if pair else _refusal("invalid_grant", "unknown, expired or already used")


async def revoke(request, ctx):
    if not await asyncio.to_thread(_has_password):
        return _closed()
    held = (await _fields(request)).get("token")

    def end():
        with Store(ctx.data_dir).change() as book:
            grants.end_connection(book, held)

    if held:
        await asyncio.to_thread(end)
    return _json({})


# --- the owner's page

def owner_page(request, ctx):
    origin, store = addresses.public_origin(request), Store(ctx.data_dir)
    book = store.read()
    names: dict = {}
    for client in grants.living(book, time.time()).values():
        name = source_name(passport.tidy_name(book["clients"].get(client, {}).get("ten")))
        names[name] = names.get(name, 0) + 1
    return pages.owner(f"/ext/{ctx.slug}/", addresses.door(origin), store.level(), names, _has_password())


async def set_level(request, ctx):
    if _from_other_site(request):
        return _json({"ok": False, "error": "Yêu cầu đến từ một trang khác nên bị chặn."}, 403)
    level = (await _fields(request)).get("muc_quyen")
    if level not in LEVELS:
        return _json({"ok": False, "error": "Không có mức quyền này."}, 400)
    await asyncio.to_thread(Store(ctx.data_dir).set_level, level)
    return _json({"ok": True, "muc_quyen": level})


def cut_all(request, ctx):
    if _from_other_site(request):
        return _json({"ok": False, "error": "Yêu cầu đến từ một trang khác nên bị chặn."}, 403)
    store = Store(ctx.data_dir)
    # Connections first: if the second step fails, no token is left alive. The new key then ends ids
    # that were handed out but never allowed.
    with store.change() as book:
        count = grants.forget_everything(book)
    store.new_signing_key()
    return _json({"ok": True, "da_ngat": count})

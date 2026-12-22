"""End-to-end test of the naota.gate pack against a real NAOTA server (no network).

    NAOTA_OS_DIR=/path/to/naota python tests/naota.gate/test_gate.py

The pack goes in through NAOTA's real installer, after a fake 1.x "Naota trong ChatGPT" pack, so
the upgrade path is exercised too. The test then plays the outside AI: register a client, get the
owner's consent, swap the code for tokens, and call MCP on /ext/naota-gate/mcp. Naota's own model
is a stubbed OpenRouter reply, so a posted chat turn really runs.

What must hold:
  * manifests keep their ids, slug, replaces and compat
  * upgrade: a token minted under the old pack still works on the old address; discovery answers
    for both addresses with the matching resource
  * only ChatGPT, Claude and loopback redirect targets are accepted
  * OAuth: PKCE S256 only, codes are single-use, Deny returns access_denied, refresh tokens
    rotate and a replayed one revokes the family, revocation works
  * MCP: 401 with a resource_metadata challenge, 405 for GET; the core chat tools are listed and
    naota_chat_send only at Full access
  * naota_chat_send posts into a chat, Naota answers, and the message is tagged as from Claude
  * naota_chat_note (Naota 1.2.0+) files the decision into a "Từ Claude: <title>" chat
  * the pack page shows the MCP address, stores the level, and "disconnect all" cuts every token
"""
import _paths  # noqa: F401  (puts NAOTA's server/ on sys.path)
from _paths import PACK

import importlib.util
import io
import json
import os
import time
from base64 import urlsafe_b64encode
from hashlib import sha256
from pathlib import Path
from secrets import token_urlsafe
from tempfile import mkdtemp
from urllib.parse import parse_qs, urlparse
from zipfile import ZipFile

os.environ["NAOTA_STATE_DIR"] = mkdtemp(prefix="gate-test-state-")
os.environ["NAOTA_REQUIRE_LOGIN"] = "1"
os.environ["NAOTA_API_STREAM_TOOLS"] = "0"

import yaml  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import config  # noqa: E402
import engine  # noqa: E402
import main  # noqa: E402
import pack_install  # noqa: E402
import plugins_host  # noqa: E402
from config import STATE_DIR  # noqa: E402

PLUGIN_DIR = PACK / "plugins" / "naota-gate"
OLD_SLUG = "naota-trong-chatgpt"
NEW_MCP = "/ext/naota-gate/mcp"
OLD_MCP = f"/ext/{OLD_SLUG}/mcp"
CLAUDE_CB = "https://claude.ai/api/mcp/auth_callback"
CHAT_TOOLS = ("naota_chat_find", "naota_chat_read", "naota_chat_send", "naota_chat_result")
FROM_OUTSIDE = {"Origin": "https://chatgpt.com"}
FROM_DASHBOARD = {"Origin": "http://testserver"}

failures = []


def expect(label, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + label + (f"  [{detail}]" if detail and not ok else ""))
    if not ok:
        failures.append(label)


# ------------------------------------------------------------------ helpers

def pack_bytes(folder: Path) -> bytes:
    buf = io.BytesIO()
    with ZipFile(buf, "w") as archive:
        for item in sorted(folder.rglob("*")):
            if item.is_file() and "__pycache__" not in item.parts:
                archive.writestr(item.relative_to(folder).as_posix(), item.read_bytes())
    return buf.getvalue()


def install_pack(data: bytes) -> dict:
    staged = pack_install.soi(data, "pack.zip")
    assert staged.get("ok"), staged
    done = pack_install.cai(staged["staging_id"], staged["sha256"], enable=True)
    assert done.get("ok"), done
    plugins_host.invalidate()
    return done


def load_plugin_module():
    spec = importlib.util.spec_from_file_location("naota_gate_under_test", PLUGIN_DIR / "plugin.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def gate_ctx():
    """The PluginContext the server built for naota-gate. Current cores expose the route lookup
    `tim_http`; very old ones only had the private `_plugin_http` list."""
    finder = getattr(plugins_host, "tim_http", None)
    if finder is not None:
        hit = finder("naota-gate", "mcp", "POST")
        return hit[0].ctx if hit else None
    legacy = getattr(plugins_host, "_plugin_http")
    return next((p.ctx for p in legacy() if p.slug == "naota-gate"), None)


def pkce_pair():
    verifier = token_urlsafe(48)
    digest = sha256(verifier.encode()).digest()
    return verifier, urlsafe_b64encode(digest).decode().rstrip("=")


def query_of(url: str) -> dict:
    return {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}


def mcp_call(client, path, method, params=None, token="", call_id=1):
    body = {"jsonrpc": "2.0", "id": call_id, "method": method, "params": params or {}}
    headers = dict(FROM_OUTSIDE)
    if token:
        headers["Authorization"] = "Bearer " + token
    return client.post(path, json=body, headers=headers)


def tool_names(client, token):
    reply = mcp_call(client, NEW_MCP, "tools/list", token=token).json()
    return [tool["name"] for tool in reply["result"]["tools"]]


def tool_json(client, token, name, arguments):
    reply = mcp_call(client, NEW_MCP, "tools/call", {"name": name, "arguments": arguments}, token=token)
    text = reply.json()["result"]["content"][0]["text"]
    try:
        return json.loads(text), text
    except ValueError:
        return {}, text


def consent(owner, client_id, challenge, state="s", allow=True, redirect=CLAUDE_CB):
    """Open the consent page as the owner and press Allow or Deny. Returns (page, redirect)."""
    page = owner.get("/ext/naota-gate/oauth/authorize", params={
        "client_id": client_id, "redirect_uri": redirect, "response_type": "code", "state": state,
        "code_challenge": challenge, "code_challenge_method": "S256"})
    marker = 'name="yeu_cau" value="'
    if marker not in page.text:
        return page, None
    pending = page.text.split(marker, 1)[1].split('"', 1)[0]
    answer = owner.post("/ext/naota-gate/oauth/authorize",
                        data={"yeu_cau": pending, "hanh_dong": "cho_phep" if allow else "tu_choi"},
                        headers=FROM_DASHBOARD, follow_redirects=False)
    return page, answer


def exchange(client, client_id, code, verifier):
    return client.post("/ext/naota-gate/oauth/token", data={
        "grant_type": "authorization_code", "code": code, "code_verifier": verifier,
        "client_id": client_id, "redirect_uri": CLAUDE_CB}, headers=FROM_OUTSIDE)


# ------------------------------------------------------------------ stub model behind Naota

class _StubReply:
    def __init__(self, data):
        self.status_code, self.headers = 200, {}
        self._data, self.text = data, json.dumps(data)

    def json(self):
        return self._data


class _StubHttp:
    """Replaces httpx.AsyncClient in engine: answers "DONE: <last line the owner sent>"."""

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def post(self, url, headers=None, json=None):
        user_turns = [m.get("content") for m in (json or {}).get("messages") or [] if m.get("role") == "user"]
        last = str(user_turns[-1] if user_turns else "").strip()
        tail = last.splitlines()[-1] if last else ""
        usage = {"completion_tokens": 1, "prompt_tokens": 1}
        return _StubReply({"usage": usage, "choices": [{"message": {"content": "DONE: " + tail[:120]}}]})


# Naota answers with the stub, through a fixed OpenRouter card, and records no usage.
engine.httpx.AsyncClient = _StubHttp
main.usage_store.record = lambda *args, **kwargs: None
main._reasoning_level = lambda _settings: "off"
main._chat_provider = lambda _settings: ("openrouter", "api", "test-key", "test-model")

settings = config.read_settings()
pw_hash, pw_salt = config.hash_password("matkhau123")
settings["auth"] = {"username": "admin", "password_hash": pw_hash, "salt": pw_salt}
settings.setdefault("domain", {})["custom"] = "naota.example.com"
config.write_settings(settings)


# ------------------------------------------------------------------ 1. manifests

pack_manifest = yaml.safe_load((PACK / "naota-pack.yaml").read_text(encoding="utf-8"))
expect("pack id is naota.gate", pack_manifest.get("id") == "naota.gate")
expect("pack replaces the 1.x id", pack_manifest.get("replaces") == ["naota.naota-trong-chatgpt"])
expect("pack needs Naota 1.1.0+", (pack_manifest.get("compat") or {}).get("app") == ">=1.1.0")
expect("pack ships the plugin folder",
       (pack_manifest.get("provides") or {}).get("plugins") == ["plugins/naota-gate"])
for lang in ("vi", "en"):
    text = (pack_manifest.get("description") or {}).get(lang) or ""
    expect(f"pack description ({lang}) present, no em dash", bool(text) and "\u2014" not in text)
plugin_manifest = yaml.safe_load((PLUGIN_DIR / "plugin.yaml").read_text(encoding="utf-8"))
expect("plugin slug, readonly floor, no own tools or hooks",
       plugin_manifest.get("slug") == "naota-gate" and plugin_manifest.get("min_mode") == "readonly"
       and plugin_manifest.get("tools") == [] and plugin_manifest.get("hooks") == [])


# ------------------------------------------------------------------ 2. upgrade from the 1.x pack

legacy = Path(mkdtemp(prefix="gate-legacy-"))
legacy_plugin = legacy / "plugins" / OLD_SLUG
legacy_plugin.mkdir(parents=True)
(legacy / "naota-pack.yaml").write_text(
    "format: naota-pack\nspec: 1\nid: naota.naota-trong-chatgpt\nversion: 1.0.0\n"
    "name: Naota trong ChatGPT\nprovides:\n  plugins:\n    - plugins/naota-trong-chatgpt\n",
    encoding="utf-8")
(legacy_plugin / "plugin.py").write_text((PLUGIN_DIR / "plugin.py").read_text(encoding="utf-8"),
                                         encoding="utf-8")
(legacy_plugin / "plugin.yaml").write_text(
    f"name: Naota trong ChatGPT\nslug: {OLD_SLUG}\nversion: 1.0.0\nenabled: true\nmin_mode: readonly\n",
    encoding="utf-8")
install_pack(pack_bytes(legacy))

# A connection that already existed before the upgrade, in the stored format of 1.x.
legacy_token = token_urlsafe(32)
legacy_state = STATE_DIR / "plugin-data" / OLD_SLUG
legacy_state.mkdir(parents=True, exist_ok=True)
(legacy_state / "kho.json").write_text(json.dumps({
    "clients": {"chatgpt-x": {"id": "chatgpt-x", "ten": "ChatGPT",
                              "redirect_uris": ["https://chatgpt.com/cb"], "tao": time.time()}},
    "tokens": {sha256(legacy_token.encode()).hexdigest():
               {"loai": "access", "client": "chatgpt-x", "ho": "f1", "het": time.time() + 3600}},
    "yeu_cau": {}, "ma": {}}), encoding="utf-8")

result = install_pack(pack_bytes(PACK))
expect("naota.gate installs as the replacement of the 1.x pack",
       result.get("replaced") == ["naota.naota-trong-chatgpt"], result)
expect("stored tokens follow the plugin to its new slug",
       (STATE_DIR / "plugin-data" / "naota-gate" / "kho.json").is_file())

outsider = TestClient(main.app)
owner = TestClient(main.app)
expect("owner signs in", owner.post("/auth/login",
                                    data={"username": "admin", "password": "matkhau123"}).json().get("ok"))

reply = mcp_call(outsider, OLD_MCP, "tools/list", token=legacy_token)
expect("pre-upgrade token still works on the old address",
       reply.status_code == 200 and "naota_chat_find" in reply.text, reply.status_code)
for path, tail in ((OLD_MCP, OLD_MCP), (NEW_MCP, NEW_MCP)):
    reply = outsider.get("/.well-known/oauth-protected-resource" + path)
    expect(f"discovery for {path} names that same resource",
           reply.status_code == 200 and reply.json().get("resource") == "https://naota.example.com" + tail,
           reply.text[:200])


# ------------------------------------------------------------------ 3. pure helpers

gate = load_plugin_module()
redirects = {
    "https://claude.ai/api/mcp/auth_callback": True,
    "https://claude.com/api/mcp/auth_callback": True,
    "https://chatgpt.com/connector_platform_oauth_redirect": True,
    "https://chat.openai.com/aip/cb": True,
    "https://x.anthropic.com/cb": True,
    "http://localhost:33418/callback": True,
    "http://127.0.0.1:5000/cb": True,
    "http://claude.ai/cb": False,
    "https://evil.example/cb": False,
    "https://claude.ai.evil.example/cb": False,
    "https://notclaude.ai/cb": False,
    "ftp://localhost/cb": False,
    "javascript:alert(1)": False,
}
for uri, allowed in redirects.items():
    expect(f"redirect {uri} {'accepted' if allowed else 'refused'}", gate.redirect_hop_le(uri) is allowed)
labels = {"Claude": "Claude", "claude-code": "Claude", "ChatGPT Connector": "ChatGPT",
          "OpenAI": "ChatGPT", "Cursor": "Cursor", "": "AI"}
expect("AI label from client_name", all(gate.ten_ai(k) == v for k, v in labels.items()),
       {k: gate.ten_ai(k) for k in labels})


# ------------------------------------------------------------------ 4. discovery and MCP door

server_doc = outsider.get("/.well-known/oauth-authorization-server").json()
base = "https://naota.example.com/ext/naota-gate/oauth/"
expect("authorization server document",
       server_doc.get("issuer") == "https://naota.example.com"
       and server_doc.get("authorization_endpoint") == base + "authorize"
       and server_doc.get("token_endpoint") == base + "token"
       and server_doc.get("registration_endpoint") == base + "register"
       and server_doc.get("revocation_endpoint") == base + "revoke"
       and server_doc.get("code_challenge_methods_supported") == ["S256"]
       and server_doc.get("token_endpoint_auth_methods_supported") == ["none"], server_doc)
expect("openid-configuration mirrors it",
       outsider.get("/.well-known/openid-configuration").json() == server_doc)

reply = mcp_call(outsider, NEW_MCP, "tools/list")
challenge = reply.headers.get("www-authenticate", "")
expect("MCP without a token: 401 pointing at resource metadata",
       reply.status_code == 401 and 'resource_metadata="https://naota.example.com/.well-known/'
       'oauth-protected-resource/ext/naota-gate/mcp"' in challenge, challenge)
reply = mcp_call(outsider, OLD_MCP, "tools/list", token="nope")
expect("401 on the old address points at the old resource",
       reply.status_code == 401 and OLD_MCP + '"' in reply.headers.get("www-authenticate", ""))
reply = outsider.get(NEW_MCP)
expect("GET on MCP is 405, POST only", reply.status_code == 405 and reply.headers.get("allow") == "POST")


# ------------------------------------------------------------------ 5. OAuth with Claude's callback

reply = outsider.post("/ext/naota-gate/oauth/register",
                      json={"client_name": "Claude", "redirect_uris": ["https://evil.example/cb"]},
                      headers=FROM_OUTSIDE)
expect("registration with a foreign redirect is refused",
       reply.status_code == 400 and reply.json().get("error") == "invalid_redirect_uri")

reply = outsider.post("/ext/naota-gate/oauth/register",
                      json={"client_name": "Claude", "redirect_uris": [CLAUDE_CB]}, headers=FROM_OUTSIDE)
registered = reply.json()
expect("Claude registers itself (RFC 7591)",
       reply.status_code == 201 and registered.get("token_endpoint_auth_method") == "none"
       and registered.get("redirect_uris") == [CLAUDE_CB], reply.text[:200])
client_id = registered.get("client_id", "")

reply = owner.get("/ext/naota-gate/oauth/authorize", params={"client_id": "unknown", "redirect_uri": CLAUDE_CB})
expect("unknown client gets an error page, no redirect", reply.status_code == 400 and "<h1>" in reply.text)
reply = owner.get("/ext/naota-gate/oauth/authorize", follow_redirects=False, params={
    "client_id": client_id, "redirect_uri": CLAUDE_CB, "response_type": "code", "state": "p",
    "code_challenge": "abc", "code_challenge_method": "plain"})
expect("plain PKCE is bounced back as invalid_request",
       reply.status_code == 302 and query_of(reply.headers["location"]).get("error") == "invalid_request")

verifier, code_challenge = pkce_pair()
page, answer = consent(owner, client_id, code_challenge, state="st1")
expect("consent page names Claude and offers Allow",
       page.status_code == 200 and "Claude" in page.text and 'value="cho_phep"' in page.text, page.text[:300])
location = answer.headers.get("location", "") if answer is not None else ""
back = query_of(location)
expect("Allow sends a code and the state back to Claude",
       answer is not None and answer.status_code == 302 and location.startswith(CLAUDE_CB)
       and back.get("state") == "st1" and bool(back.get("code")), location)
reply = exchange(outsider, client_id, back.get("code", ""), verifier)
tokens = reply.json()
expect("code is exchanged for a Bearer pair",
       reply.status_code == 200 and tokens.get("token_type") == "Bearer"
       and tokens.get("access_token") and tokens.get("refresh_token"), reply.text[:200])
token = tokens.get("access_token", "")
reply = exchange(outsider, client_id, back.get("code", ""), verifier)
expect("the same code cannot be used twice", reply.status_code == 400 and reply.json().get("error") == "invalid_grant")

_, answer = consent(owner, client_id, code_challenge, state="st2")
reply = exchange(outsider, client_id, query_of(answer.headers["location"]).get("code", ""), "wrong-verifier")
expect("a wrong PKCE verifier is refused", reply.status_code == 400 and reply.json().get("error") == "invalid_grant")

_, answer = consent(owner, client_id, code_challenge, state="st3", allow=False)
denied = query_of(answer.headers.get("location", ""))
expect("Deny returns access_denied with the state",
       denied.get("error") == "access_denied" and denied.get("state") == "st3" and "code" not in denied)


# ------------------------------------------------------------------ 6. chat tools and levels

names = tool_names(outsider, token)
expect("Full access lists the core chat tools", all(n in names for n in CHAT_TOOLS), names)
ctx = gate_ctx()
expect("server has a context for naota-gate", ctx is not None)
gate.dat_muc_quyen(ctx, "suggest")
names = tool_names(outsider, token)
expect("suggest level hides naota_chat_send, keeps find",
       "naota_chat_send" not in names and "naota_chat_find" in names)
expect("unknown level is not stored", gate.dat_muc_quyen(ctx, "root") is False)

reply = owner.post("/ext/naota-gate/cai-dat", json={"muc_quyen": "bogus"}, headers=FROM_DASHBOARD)
expect("pack page refuses an unknown level", reply.status_code == 400 and reply.json().get("ok") is False)
reply = owner.post("/ext/naota-gate/cai-dat", json={"muc_quyen": "full"}, headers=FROM_DASHBOARD)
expect("pack page stores the level", reply.status_code == 200 and reply.json() == {"ok": True, "muc_quyen": "full"},
       reply.text[:200])
expect("Full again: naota_chat_send is back", "naota_chat_send" in tool_names(outsider, token))


# ------------------------------------------------------------------ 7. posting into a chat

store = main.get_store()
session_id = store.create_session(brain="brain", engine="test", model="test", title="Viết Web")
store.append_message(session_id, "user", "Làm trang web giúp anh")
store.append_message(session_id, "assistant", "Đã dựng bản nháp.")
_, raw = tool_json(outsider, token, "naota_chat_find", {"query": "viet web"})
expect("find locates the 'Viết Web' chat", session_id in raw, raw[:200])

sent, raw = tool_json(outsider, token, "naota_chat_send", {
    "id": session_id, "message": "Anh duyệt phương án 2. Làm trang giỏ hàng.", "wait_seconds": 15})
outcome = sent.get("result") or {}
expect("send gets Naota's answer in the same call",
       outcome.get("status") == "done" and "trang giỏ hàng" in outcome.get("answer", ""), raw[:300])
user_lines = [m["content"] for m in store.get_messages(session_id) if m["role"] == "user"]
expect("stored message is tagged as coming from Claude",
       bool(user_lines) and user_lines[-1].startswith("[GỬI QUA NAOTA GATE: Claude."),
       user_lines[-1][:80] if user_lines else "")


# ------------------------------------------------------------------ 8. notes (Naota 1.2.0+)

import chat_bridge  # noqa: E402

if "naota_chat_note" in chat_bridge.TOOLS:
    note, raw = tool_json(outsider, token, "naota_chat_note", {
        "title": "Tet plan", "asked": "Run ads for Tet?", "decided": "Plan 2, 5M a week"})
    expect("note lands in its own 'Từ Claude: <title>' chat", note.get("title") == "Từ Claude: Tet plan", raw[:200])
    kept = store.get_messages(note["id"]) if note.get("id") else []
    expect("the decision is readable in Naota", any("Plan 2" in (m.get("content") or "") for m in kept))
else:
    print("skip notes: this NAOTA predates 1.2.0")


# ------------------------------------------------------------------ 9. refresh rotation and revocation

def rotated_live():
    """A fresh access token for the client approved at the start."""
    _, said = consent(owner, client_id, code_challenge, state="again")
    return exchange(outsider, client_id, query_of(said.headers["location"]).get("code", ""), verifier).json()["access_token"]


def refresh(old):
    return outsider.post("/ext/naota-gate/oauth/token", data={
        "grant_type": "refresh_token", "refresh_token": old, "client_id": client_id}, headers=FROM_OUTSIDE)


reply = refresh(tokens["refresh_token"])
rotated = reply.json()
expect("refresh gives a new pair",
       reply.status_code == 200 and rotated.get("refresh_token") not in ("", None, tokens["refresh_token"]))
expect("rotated access token works", mcp_call(outsider, NEW_MCP, "tools/list", token=rotated["access_token"]).status_code == 200)
reply = refresh(tokens["refresh_token"])
expect("replaying the spent refresh token is refused", reply.status_code == 400 and reply.json().get("error") == "invalid_grant")
expect("...and the whole family is revoked",
       mcp_call(outsider, NEW_MCP, "tools/list", token=rotated["access_token"]).status_code == 401)
expect("unknown grant type", outsider.post("/ext/naota-gate/oauth/token", data={"grant_type": "password"},
                                           headers=FROM_OUTSIDE).json().get("error") == "unsupported_grant_type")

_, answer = consent(owner, client_id, code_challenge, state="st4")
fresh = exchange(outsider, client_id, query_of(answer.headers["location"]).get("code", ""), verifier).json()
reply = outsider.post("/ext/naota-gate/oauth/revoke", data={"token": fresh.get("refresh_token", "")}, headers=FROM_OUTSIDE)
expect("revoke answers 200", reply.status_code == 200)
expect("revoking the refresh token also stops its access token",
       mcp_call(outsider, NEW_MCP, "tools/list", token=fresh.get("access_token", "")).status_code == 401)


# ------------------------------------------------------------------ 10. the pack page

page = owner.get("/ext/naota-gate/")
expect("pack page shows the MCP address", page.status_code == 200
       and "https://naota.example.com/ext/naota-gate/mcp" in page.text, page.status_code)

# ------------------------------------------------ strangers and odd input
def register_as(name, uris=(CLAUDE_CB,)):
    return outsider.post("/ext/naota-gate/oauth/register", json={"client_name": name, "redirect_uris": list(uris)},
                         headers=FROM_OUTSIDE)


def book():
    return json.loads((gate_ctx().data_dir / "kho.json").read_text(encoding="utf-8"))


for odd in ("mật-khẩu-có-dấu", "é" * 50, "\ud800abc"):
    _, answer = consent(owner, client_id, code_challenge, state="odd")
    code = query_of(answer.headers["location"]).get("code", "")
    reply = outsider.post("/ext/naota-gate/oauth/token", headers=FROM_OUTSIDE, json={
        "grant_type": "authorization_code", "client_id": client_id, "code": code, "code_verifier": odd,
        "redirect_uri": CLAUDE_CB})
    expect(f"a verifier like {ascii(odd)[:20]} is refused with 400, not a crash",
           reply.status_code == 400 and reply.json().get("error") == "invalid_grant", reply.status_code)
reply = outsider.post("/ext/naota-gate/oauth/token", headers=FROM_OUTSIDE, json={
    "grant_type": "authorization_code", "client_id": "\ud800", "code": "\ud800", "code_verifier": "x"})
expect("odd text in every token field gives 400", reply.status_code == 400, reply.status_code)
for bad in ("có-dấu", "a" * 42, "a" * 44, ""):
    reply = owner.get("/ext/naota-gate/oauth/authorize", follow_redirects=False, params={
        "client_id": client_id, "redirect_uri": CLAUDE_CB, "response_type": "code", "state": "s",
        "code_challenge": bad, "code_challenge_method": "S256"})
    expect(f"code_challenge {bad[:8]!r} is refused at the start",
           reply.status_code == 302 and query_of(reply.headers["location"]).get("error") == "invalid_request")
expect("a name with a broken character still registers", register_as("AI \ud800").status_code == 201)
expect("too many or too long redirect addresses are refused",
       register_as("x", [CLAUDE_CB] * 11).status_code == 400
       and register_as("x", [CLAUDE_CB + "?" + "a" * 1000]).status_code == 400)

# The owner approved this one, then its tokens ran out: it must still be there after a flood.
lapsed = register_as("ChatGPT").json()["client_id"]
_, answer = consent(owner, lapsed, code_challenge, state="lapsed")
exchange(outsider, lapsed, query_of(answer.headers["location"]).get("code", ""), verifier)
stored = book()
stored["tokens"] = {k: r for k, r in stored["tokens"].items() if r["client"] != lapsed}
(gate_ctx().data_dir / "kho.json").write_text(json.dumps(stored), encoding="utf-8")
# This one has its consent page open in the owner's browser.
open_now = register_as("Claude").json()["client_id"]
page = owner.get("/ext/naota-gate/oauth/authorize", params={
    "client_id": open_now, "redirect_uri": CLAUDE_CB, "response_type": "code", "state": "open",
    "code_challenge": code_challenge, "code_challenge_method": "S256"})
waiting_id = next(k for k, r in book()["yeu_cau"].items() if r["client"] == open_now)
codes = {register_as(f"stranger {n}").status_code for n in range(130)}
expect("strangers can still try to register", codes == {201}, codes)
kept = book()["clients"]
expect("130 strangers push out nobody the owner approved", {client_id, lapsed, open_now} <= set(kept), len(kept))
expect("the file stays small", len(kept) <= 100 + 20 + 3, len(kept))
expect("the approved AI still works after the flood",
       mcp_call(outsider, NEW_MCP, "tools/list", token=rotated_live()).status_code == 200)
stranger = next(c for c, r in kept.items() if r["ten"].startswith("stranger"))
for n in range(120):
    outsider.get("/ext/naota-gate/oauth/authorize", headers=FROM_OUTSIDE, params={
        "client_id": stranger, "redirect_uri": CLAUDE_CB, "response_type": "code", "state": str(n),
        "code_challenge": code_challenge, "code_challenge_method": "S256"})
expect("a flood of consent requests does not close the owner's page", waiting_id in book()["yeu_cau"])
plugin = load_plugin_module()
many = {"clients": {str(n): {"id": str(n), "ten": "AI", "redirect_uris": [], "tao": n, "duyet": n + 1}
                    for n in range(30)}, "tokens": {"t": {"client": "0", "het": 9e12}}, "yeu_cau": {}, "ma": {}}
plugin._mark_approved(many, "29")
expect("old approvals are trimmed on approval, never one with a live token",
       "0" in many["clients"] and len(many["clients"]) == 21, sorted(many["clients"]))

expect("pack page is not frameable", page.headers.get("x-frame-options") == "DENY")
reply = owner.post("/ext/naota-gate/ngat", headers=FROM_DASHBOARD)
cut = reply.json() if reply.status_code == 200 else {}
expect("disconnect all reports what it removed", cut.get("ok") is True and cut.get("da_ngat", 0) >= 1, reply.text[:200])
expect("after disconnect the old token is dead",
       mcp_call(outsider, NEW_MCP, "tools/list", token=token).status_code == 401)

for path in (PLUGIN_DIR / "plugin.py", PLUGIN_DIR / "plugin.yaml", PACK / "naota-pack.yaml",
             PACK / "docs" / "HUONG-DAN.md"):
    expect(f"no em dash in {path.name}", "\u2014" not in path.read_text(encoding="utf-8"))

print()
print("ALL PASS" if not failures else f"{len(failures)} FAIL: {failures}")
raise SystemExit(1 if failures else 0)

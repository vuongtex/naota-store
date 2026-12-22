"""Tests for read_images.py of zalo-extras: the zalo_read_images tool.

    NAOTA_OS_DIR=../naota python tests/naota.zalo/test_zalo_read_images.py

Offline: the CLI history read, the MCP buffer, the inbox names, HTTP and ChatGPT are all fakes. What is pinned:

A. Parsing. A group photo is `msgType: "chat.photo"` with its link in `content.href` (an HD link may sit inside
   `params`). Text, stickers and shared links are not photos.
B. Links are untrusted (they come from chat messages): https on a host name only, no localhost, no raw IP, also
   after a redirect, and never above the size cap.
C. Files land in `attachments/zalo/<thread>/` of the brain, whatever the thread id contains.
D. Fallbacks. A private chat (no group history) or a failed CLI read uses the MCP buffer; a named message missing
   from the history is looked for there too; both failing is an ERROR, not an empty success. Issue 1221: Zalo's
   passing 404 on a group history gets one retry; if it still fails and the buffer is empty, the ERROR says the
   fault is on Zalo's side and will likely pass; photos from the buffer alone carry `history_error`.
E. ChatGPT describes the saved photos with one label each; `describe=false` skips it. (`image_vision` itself is
   tested in the NAOTA repo.)
"""
from _paths import PACK, ROOT, SERVER  # noqa: F401  (puts NAOTA server/ on sys.path)

from pathlib import Path
from types import SimpleNamespace
import asyncio
import json
import os
import sys
import tempfile
from importlib import util as import_util

os.environ.setdefault("NAOTA_STATE_DIR", tempfile.mkdtemp(prefix="naota-read-images-state-"))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

import yaml  # noqa: E402
import httpx  # noqa: E402

import image_vision  # noqa: E402
import zalo_cli  # noqa: E402

MODULE_FILE = PACK / "plugins" / "zalo-extras" / "read_images.py"
problems = []


def expect(label, passed, detail=""):
    print(("ok   " if passed else "FAIL ") + label + (f"  [{detail}]" if detail and not passed else ""))
    if not passed:
        problems.append(label)


def fresh_module(alias):
    spec = import_util.spec_from_file_location(alias, MODULE_FILE)
    module = import_util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


R = fresh_module("zalo_read_images_under_test")

JPEG_BYTES = b"\xff\xd8\xff\xe0" + b"z" * 256
START = 1_791_100_000_000      # a moment in ms


def group_photo(msg_id, uid, at, link="https://f21-zpc.zdn.vn/jpg/abc.jpg", title="", mine=False):
    content = {"title": title, "description": "", "href": link, "thumb": link.replace(".jpg", "_t.jpg"),
               "params": json.dumps({"hd": link.replace(".jpg", "_hd.jpg"), "width": 1280})}
    return {"msgId": msg_id, "fromUid": uid, "msgType": "chat.photo", "content": content, "timestamp": at,
            "isSelf": mine}


GROUP_HISTORY = {"groupId": "g1", "count": 5, "messages": [
    {"msgId": "100", "fromUid": "u1", "msgType": "webchat", "content": "chào cả nhà", "timestamp": START},
    group_photo("101", "u1", START + 1000, title="hoá đơn hôm nay"),
    {"msgId": "102", "fromUid": "u2", "msgType": "chat.sticker", "content": {"id": 5}, "timestamp": START + 2000},
    group_photo("103", "u2", START + 3000, link="https://f22-zpc.zdn.vn/jpg/def.jpg"),
    {"msgId": "104", "fromUid": "u2", "msgType": "chat.recommended", "content": {"href": "https://example.com/bai-viet"},
     "timestamp": START + 4000},
]}

DM_BUFFER = {"messages": [
    {"id": "201", "threadId": "dm1", "senderId": "u9", "senderName": "Hoa", "type": "chat.photo",
     "text": "https://f1.zdn.vn/sp1.jpg", "timestamp": START + 10,
     "attachment": {"type": "chat.photo", "url": "https://f1.zdn.vn/sp1.jpg", "description": "mẫu áo mới về"}},
    {"id": "202", "threadId": "dm1", "senderId": "u9", "type": "text", "text": "ok", "timestamp": START + 20,
     "attachment": None},
]}


def ids(records):
    return [r["message_id"] for r in records]


# ---- A. Parsing ---------------------------------------------------------------------------------------------------
def test_parsing():
    found = R.history_photos(GROUP_HISTORY)
    expect("only chat.photo counts (text, sticker and link are skipped)", ids(found) == ["101", "103"], ids(found))
    expect("the full-size href wins over thumb and HD", found[0]["url"] == "https://f21-zpc.zdn.vn/jpg/abc.jpg")
    expect("the title is kept as caption", found[0]["caption"] == "hoá đơn hôm nay")
    expect("record keys", set(found[0]) == {"message_id", "sender_id", "sender_name", "is_self", "ts", "caption", "url"})
    expect("odd answers give no photos and no crash",
           R.history_photos(None) == [] and R.history_photos({"messages": "x"}) == [] and R.history_photos([]) == [])
    expect("cliMsgId stands in when msgId is missing",
           ids(R.history_photos({"messages": [dict(group_photo("", "u1", START), cliMsgId="c7")]})) == ["c7"])
    shuffled = {"messages": [group_photo("b", "u1", START + 9), group_photo("a", "u1", START + 1)]}
    expect("history records come back oldest first", ids(R.history_photos(shuffled)) == ["a", "b"])
    expect("no href: the HD link inside params is used",
           R.best_link({"params": json.dumps({"hd": "https://x.zdn.vn/hd.jpg"})}) == "https://x.zdn.vn/hd.jpg")
    expect("nothing else: the thumbnail", R.best_link({"thumb": "https://x.zdn.vn/t.jpg"}) == "https://x.zdn.vn/t.jpg")
    expect("no link at all: empty", R.best_link({"title": "x"}) == "" and R.best_link("plain text") == "")
    expect("content given as JSON text is understood",
           R.best_link(json.dumps({"href": "https://x.zdn.vn/a.jpg"})) == "https://x.zdn.vn/a.jpg")
    expect("a link or JSON is not a caption",
           R.caption_of({"title": "https://x"}) == "" and R.caption_of({"description": "{\"a\":1}"}) == "")
    expect("captions are cut at 500 characters", len(R.caption_of({"title": "a" * 900})) == 500)
    expect("timestamps in seconds or ms both come out as ms",
           R.to_millis(1_791_100_000) == 1_791_100_000_000 and R.to_millis(START) == START and R.to_millis("x") == 0)
    expect("photo types", R.looks_like_photo("chat.photo") and R.looks_like_photo("IMAGE")
           and R.looks_like_photo("chat.image") and not R.looks_like_photo("chat.sticker"))

    buffered = R.buffer_photos(DM_BUFFER)
    expect("buffer photos keep sender name and caption",
           len(buffered) == 1 and buffered[0]["sender_name"] == "Hoa" and buffered[0]["caption"] == "mẫu áo mới về",
           buffered)
    expect("choose: the newest N, still in reading order", ids(R.choose(found, "", 1)) == ["103"])
    expect("choose: only the named message", ids(R.choose(found, "101", 1)) == ["101"])
    expect("choose: a limit of 0 gives nothing", R.choose(found, "", 0) == [])


# ---- B. Untrusted links -------------------------------------------------------------------------------------------
def test_links():
    expect("https on a Zalo host name is fine", R.link_is_safe("https://f21-zpc.zdn.vn/jpg/abc.jpg"))
    expect("plain http is refused", not R.link_is_safe("http://f21-zpc.zdn.vn/a.jpg"))
    expect("localhost, .local and .internal are refused",
           not R.link_is_safe("https://localhost/a.jpg") and not R.link_is_safe("https://nas.local/a.jpg")
           and not R.link_is_safe("https://db.internal/a.jpg"))
    expect("raw IPv4 and IPv6 are refused",
           not R.link_is_safe("https://127.0.0.1/a.jpg") and not R.link_is_safe("https://[::1]/a.jpg")
           and not R.link_is_safe("https://10.0.0.5/a.jpg"))
    expect("file: and other schemes are refused", not R.link_is_safe("file:///etc/passwd"))
    expect("suffix from content type, then the link, then .jpg",
           R.suffix_for("https://a/x", "image/png") == ".png" and R.suffix_for("https://a/x.webp?s=1") == ".webp"
           and R.suffix_for("https://a/x.JPEG") == ".jpg" and R.suffix_for("https://a/x") == ".jpg")


# ---- C. The brain fence -------------------------------------------------------------------------------------------
BRAIN = Path(tempfile.mkdtemp(prefix="naota-read-images-brain-"))


def test_fence():
    zalo_root = (BRAIN / "attachments" / "zalo").resolve()
    for hostile in ("../../etc", "..\\..\\win", "a/b", ""):
        _root, folder = R.target_folder(str(BRAIN), hostile)
        expect(f"thread id {hostile!r} stays one folder under attachments/zalo",
               folder.resolve().parent == zalo_root and ".." not in folder.name, folder)


# ---- Fake world ---------------------------------------------------------------------------------------------------
ACCOUNT = {"id": "z1", "label": "Zalo chính", "home": "/state/z1"}


class World:
    def __init__(self):
        self.history = (True, GROUP_HISTORY, "")
        self.history_calls = []
        self.buffer = (True, {"messages": []}, "")
        self.buffer_used = False
        self.requests = []
        self.descriptions = []
        self.signed_in = True
        self.names = {"u1": "Hoàng Ngọc Vương"}


W = World()
zalo_cli.check = lambda: None
zalo_cli.connections = lambda: [dict(ACCOUNT)]
R.RETRY_PAUSE = 0


async def _history(conn, thread_id, count):
    W.history_calls.append((thread_id, count))
    answer = W.history
    return answer(len(W.history_calls)) if callable(answer) else answer


async def _buffer(conn, thread_id, count):
    W.buffer_used = True
    return W.buffer


R.read_history = _history
R.read_buffer = _buffer
R.known_names = lambda conn, thread: dict(W.names)


def _web(request):
    W.requests.append(str(request.url))
    link = str(request.url)
    if "redirect" in link:
        return httpx.Response(302, headers={"location": "https://127.0.0.1/secret.jpg"})
    if "loop" in link:
        return httpx.Response(302, headers={"location": "https://f9.zdn.vn/loop.jpg"})
    if "big" in link:
        return httpx.Response(200, headers={"content-type": "image/jpeg"}, content=b"z" * (R.BYTE_CAP + 10))
    if "html" in link:
        return httpx.Response(200, headers={"content-type": "text/html"}, content=b"<p>not a photo</p>")
    if "gone" in link:
        return httpx.Response(404)
    return httpx.Response(200, headers={"content-type": "image/jpeg"}, content=JPEG_BYTES)


_mock = httpx.MockTransport(_web)
R._http_client = lambda **options: httpx.AsyncClient(transport=_mock, **options)


async def _describe(paths, question="", vault_root=None, labels=None, timeout_s=180.0):
    W.descriptions.append({"paths": list(paths), "question": question, "labels": list(labels or []),
                           "vault": vault_root})
    return {"ok": True, "text": "Ảnh 1: hoá đơn ghi 250.000đ", "count": len(paths)}


image_vision.connected = lambda: W.signed_in
image_vision.describe_images = _describe
CTX = SimpleNamespace(vault_root=str(BRAIN))


def call(**args):
    W.requests.clear()
    W.descriptions.clear()
    W.history_calls.clear()
    W.buffer_used = False
    return asyncio.run(R._read_images(args, CTX))


# ---- D/E. The tool, end to end ------------------------------------------------------------------------------------
def test_group_read():
    out = call(thread_id="g1")
    got = json.loads(out)
    expect("top-level keys of a good answer",
           {"ok", "thread_id", "account", "source", "scanned", "images", "note"} <= set(got), sorted(got))
    expect("the two newest group photos, oldest first", got["ok"] and ids(got["images"]) == ["101", "103"], out[:300])
    expect("image keys", set(got["images"][0]) == {"message_id", "sender", "sender_id", "time", "caption", "path",
                                                   "embed"}, got["images"][0])
    expect("saved inside the brain at attachments/zalo/g1",
           all(im["path"].startswith("attachments/zalo/g1/") and (BRAIN / im["path"]).read_bytes() == JPEG_BYTES
               for im in got["images"]), got["images"])
    expect("sender name from the inbox; the uid when unknown",
           [im["sender"] for im in got["images"]] == ["Hoàng Ngọc Vương", "u2"])
    expect("embed is Markdown with the path", got["images"][0]["embed"].startswith("![")
           and got["images"][0]["path"] in got["images"][0]["embed"])
    look = W.descriptions[0] if W.descriptions else {}
    expect("ChatGPT gets both photos in one look, one label each, caption in the label",
           len(W.descriptions) == 1 and len(look["labels"]) == 2 and "hoá đơn hôm nay" in look["labels"][0]
           and got.get("description") == "Ảnh 1: hoá đơn ghi 250.000đ", W.descriptions)
    expect("ChatGPT gets the brain root", look.get("vault") == str(BRAIN))
    expect("30 messages are asked for by default; scanned is what really came", W.history_calls == [("g1", 30)]
           and got["scanned"] == 5)
    expect("source is zalo, the buffer untouched", got["source"] == "zalo" and not W.buffer_used)

    got = json.loads(call(thread_id="g1", max_images=1, describe=False))
    expect("max_images=1 keeps only the newest", ids(got["images"]) == ["103"])
    expect("describe=false: ChatGPT is not asked", W.descriptions == [] and "description" not in got)
    expect("a photo saved before is reused, not fetched again", W.requests == [], W.requests)

    call(thread_id="g1", count=500)
    expect("count is capped at 100", W.history_calls == [("g1", 100)])
    call(thread_id="g1", count="abc", max_images=99)
    expect("a bad count falls back to 30", W.history_calls == [("g1", 30)])
    call(group_id="g1")
    expect("group_id is accepted for thread_id", W.history_calls == [("g1", 30)])

    mine = {"messages": [group_photo("301", "me", START + 5, link="https://f9.zdn.vn/mine.jpg", mine=True)]}
    W.history = (True, mine, "")
    got = json.loads(call(thread_id="g-self", describe=False))
    expect("a photo from the account itself is labelled as such", got["images"][0]["sender"] == "(chính tài khoản này)")
    W.history = (True, GROUP_HISTORY, "")


def test_chatgpt_state():
    W.signed_in = False
    got = json.loads(call(thread_id="g1", max_images=1))
    expect("ChatGPT not signed in: photos still come, no describe and no complaint",
           got["ok"] and W.descriptions == [] and "description_error" not in got)
    got = json.loads(call(thread_id="g1", max_images=1, describe=True))
    expect("describe asked for while signed out: says how to fix it", "ChatGPT" in got.get("description_error", ""))
    W.signed_in = True


def test_fallbacks():
    W.history = (False, None, "Get history failed: not a group")
    W.buffer = (True, DM_BUFFER, "")
    got = json.loads(call(thread_id="dm1"))
    expect("a private chat falls back to the MCP buffer",
           got["ok"] and got["source"] == "mcp" and ids(got["images"]) == ["201"] and got["images"][0]["sender"] == "Hoa",
           got)
    expect("a private chat is read once, no retry", len(W.history_calls) == 1 and "history_error" not in got)

    W.buffer = (False, None, "MCP not running")
    out = call(thread_id="dm1")
    expect("CLI and buffer both failing: ERROR naming both causes",
           out.startswith("ERROR") and "not a group" in out and "MCP not running" in out, out)

    # The first read gets a 404, the retry succeeds.
    W.history = lambda n: ((False, None, "Get history failed: Request failed with status code 404") if n == 1
                           else (True, GROUP_HISTORY, ""))
    W.buffer = (True, {"messages": []}, "")
    got = json.loads(call(thread_id="g1", describe=False))
    expect("a 404 is retried once", len(W.history_calls) == 2, W.history_calls)
    expect("the retry's photos come back from Zalo, no history_error",
           got["ok"] and got["source"] == "zalo" and "history_error" not in got and ids(got["images"]) == ["101", "103"],
           got)

    W.history = (False, None, "Get history failed: Request failed with status code 404")
    out = call(thread_id="g404")
    expect("a lasting 404 is tried twice, not more", len(W.history_calls) == 2, W.history_calls)
    expect("old CLI, empty buffer: ERROR says the address is closed, not that there are no photos, and what to do",
           out.startswith("ERROR") and all(bit in out for bit in ("CHƯA BIẾT", "đã đóng", "Cập nhật Naota", "2 giờ gần nhất",
                                                                 "gửi lại ảnh", "404")), out)
    W.history = (False, None, "socket hang up")
    out = call(thread_id="g404")
    expect("a network failure is told apart from the removed address", "thử lại sau ít phút" in out and "đã đóng" not in out, out)
    W.history = (False, None, "Get history failed: Request failed with status code 404")
    W.buffer = (True, DM_BUFFER, "")
    got = json.loads(call(thread_id="g404"))
    expect("photos from the buffer alone carry history_error",
           got["ok"] and got["source"] == "mcp" and "2 giờ" in got.get("history_error", ""), got)
    expect("a timeout is not a passing failure, a 404 is",
           not R.is_passing_failure("lệnh Zalo quá 60 giây (timeout)")
           and R.is_passing_failure("Request failed with status code 404")
           and R.is_passing_failure("socket hang up"))

    W.history = (True, GROUP_HISTORY, "")
    W.buffer = (True, DM_BUFFER, "")
    got = json.loads(call(thread_id="g1", message_id="201"))
    expect("a named message missing from history is found in the buffer",
           W.buffer_used and ids(got["images"]) == ["201"] and got["source"] == "zalo+mcp", got)
    got = json.loads(call(thread_id="g1", message_id="101", describe=False))
    expect("a named message present in history does not touch the buffer",
           not W.buffer_used and ids(got["images"]) == ["101"])
    W.buffer = (True, {"messages": []}, "")
    out = call(thread_id="g1", message_id="999")
    expect("a named message found nowhere: ERROR that suggests a larger count", out.startswith("ERROR") and "count" in out,
           out)

    W.history = (True, {"messages": [GROUP_HISTORY["messages"][0]]}, "")
    got = json.loads(call(thread_id="g1"))
    expect("no photos at all: ok, empty list, a plain note, exactly those keys",
           got["ok"] and got["images"] == [] and got["note"]
           and set(got) == {"ok", "thread_id", "account", "source", "scanned", "complete", "images", "note"}, got)
    W.history = (True, GROUP_HISTORY, "")


def test_both_cli_releases():
    """lich-su-nhom.json holds what naota-zalo 1.11.0 and 1.13.2 really print for each situation."""
    printed = json.loads((Path(__file__).parent / "lich-su-nhom.json").read_text(encoding="utf-8"))
    pause, R.RETRY_PAUSE = R.RETRY_PAUSE, 0
    since, two_hours = "từ lúc Zalo được kết nối ở đây", "2 giờ gần nhất"

    def ask(release, case, **args):
        W.history = R.zalo_cli.interpret(*printed[release][case])
        out = call(thread_id="7", count=3, describe=False, **args)
        return out if out.startswith("ERROR") else json.loads(out)

    W.buffer = (True, {"messages": []}, "")
    for release in ("1.11.0", "1.13.2"):
        got = ask(release, "zalo")
        expect(f"{release}: everything from Zalo is complete, no warning",
               ids(got["images"]) == ["2"] and got["complete"] is True and "missing" not in got and got["source"] == "zalo",
               got)
        got = ask(release, "zalo-khong-anh")
        expect(f"{release}: complete and no photo is said plainly", got["images"] == [] and got["complete"] is True
               and "THIẾU" not in got["note"] and "Trong 3 tin" in got["note"], got)
        got = ask(release, "zalo-thieu")
        expect(f"{release}: a short answer warns", ids(got["images"]) == ["3"] and got["complete"] is False
               and "CÓ THỂ THIẾU ẢNH" in got["missing"] and got["scanned"] == 1, got)
        got = ask(release, "thieu-khong-anh")
        expect(f"{release}: no photo in a short answer is not 'there are none'", got["images"] == []
               and "Trong 1 tin" in got["note"] and "CÓ THỂ THIẾU ẢNH" in got["note"], got)
        out = ask(release, "zalo-thieu", message_id="999")
        expect(f"{release}: a named photo not found may just be missing", str(out).startswith("ERROR") and "THIẾU" in out, out)
        out = ask(release, "mang")
        expect(f"{release}: a network failure: unknown, try later", str(out).startswith("ERROR") and "CHƯA BIẾT" in out
               and "thử lại sau ít phút" in out, out)
        W.buffer = (True, DM_BUFFER, "")
        got = ask(release, "404")
        expect(f"{release}: photos from the buffer alone say so", got["source"] == "mcp" and got["complete"] is False
               and two_hours in got["missing"] and since not in got["missing"], got)
        W.buffer = (True, {"messages": []}, "")
    got = ask("1.13.2", "luu-san")
    expect("1.13.2: photos saved on this machine, Zalo silent", ids(got["images"]) == ["1"] and got["source"] == "saved"
           and since in got["missing"] and "Zalo không trả lời" in got["missing"], got)
    got = ask("1.13.2", "ca-hai")
    expect("1.13.2: Zalo and saved together", ids(got["images"]) == ["1", "3"] and got["source"] == "zalo+saved"
           and since in got["missing"] and "Zalo không trả lời" not in got["missing"], got)
    out = ask("1.13.2", "trong")
    expect("1.13.2: nothing found is an error that states the limit, asked once", str(out).startswith("ERROR")
           and since in out and "CHƯA BIẾT" in out and two_hours not in out and len(W.history_calls) == 1, out)
    out = ask("1.13.2", "404")
    expect("1.13.2: a refusal does not ask the owner to update", "Cập nhật Naota" not in out and since in out, out)
    got = ask("1.11.0", "trong")
    expect("1.11.0: an empty answer is not 'there are none'", got["images"] == [] and "CÓ THỂ THIẾU ẢNH" in got["note"], got)
    lost = {"complete": False, "source": "local", "count": 1, "messages": [
        {"msgId": "5", "fromUid": "u1", "msgType": "chat.photo", "content": "[photo]", "timestamp": START}]}
    W.history = (True, lost, "")
    got = json.loads(call(thread_id="g1"))
    expect("a photo whose link is gone is mentioned, not dropped", "1 tin ảnh" in got["note"] and "đường dẫn" in got["note"], got)
    W.history = (True, GROUP_HISTORY, "")
    R.RETRY_PAUSE = pause


def test_bad_links():
    for tag, marker in (("redirect", "chuyển hướng"), ("loop", "quá nhiều lần"), ("big", "MB"),
                        ("html", "không phải ảnh"), ("gone", "404")):
        W.history = (True, {"messages": [group_photo("3" + tag, "u1", START, link=f"https://f9.zdn.vn/{tag}.jpg")]}, "")
        out = call(thread_id="g-" + tag, describe=False)
        expect(f"bad link '{tag}' is reported and nothing is saved",
               out.startswith("ERROR") and marker in out and not (BRAIN / "attachments" / "zalo" / ("g-" + tag)).exists(),
               out[:200])
        expect(f"bad link '{tag}' never reaches an internal address",
               not any("127.0.0.1" in u for u in W.requests), W.requests)
        if out.startswith("ERROR: {"):
            body = json.loads(out[len("ERROR: "):])
            expect(f"bad link '{tag}': the failure is listed with its reason",
                   body.get("error") and body.get("failed") and body["failed"][0]["message_id"] == "3" + tag)
    W.history = (True, {"messages": [group_photo("401", "u1", START, link="http://f9.zdn.vn/a.jpg")]}, "")
    out = call(thread_id="g-http", describe=False)
    expect("an http link is refused before any request", out.startswith("ERROR") and W.requests == [], W.requests)
    W.history = (True, GROUP_HISTORY, "")

    out = call()
    expect("no thread_id: the error points to zalo_search_threads", out.startswith("ERROR") and "zalo_search_threads" in out)


def test_redirect_hops():
    W.history = (True, {"messages": [group_photo("501", "u1", START, link="https://f9.zdn.vn/loop.jpg")]}, "")
    call(thread_id="g-hops", describe=False)
    expect("a redirect loop makes exactly 4 requests (first plus 3 hops)", len(W.requests) == 4, W.requests)
    W.history = (True, GROUP_HISTORY, "")


# ---- Registration -------------------------------------------------------------------------------------------------
class Recorder:
    def __init__(self):
        self.calls = []
        self.vault_root = str(BRAIN)

    def register_tool(self, **fields):
        self.calls.append(fields)


def test_registration():
    rec = Recorder()
    fresh_module("zalo_read_images_register").register(rec)
    manifest = yaml.safe_load((PACK / "plugins" / "zalo-extras" / "plugin.yaml").read_text(encoding="utf-8"))
    expect("one tool, zalo_read_images, listed in plugin.yaml",
           [c["name"] for c in rec.calls] == ["zalo_read_images"] and "zalo_read_images" in manifest["tools"])
    tool = rec.calls[0]
    expect("saving into the brain is level safe, never readonly", tool["min_mode"] == "safe")
    expect("the readiness check is the core's zalo_cli.check", callable(tool["check_fn"]))
    expect("the plugin is enabled inside the pack", manifest.get("enabled") is True)
    expect("the description steers away from zalo_view_media", "zalo_view_media" in tool["description"])
    schema = tool["schema"]
    props = schema.get("properties") or {}
    expect("schema contract: seven parameters with their types, thread_id required",
           schema.get("type") == "object" and schema.get("required") == ["thread_id"]
           and {k: v.get("type") for k, v in props.items()} == {
               "thread_id": "string", "message_id": "string", "count": "integer", "max_images": "integer",
               "question": "string", "describe": "boolean", "connection_id": "string"}, props)
    for path in (Path(__file__), MODULE_FILE, PACK / "plugins" / "zalo-extras" / "plugin.yaml"):
        expect(f"{path.name} has no em dash", "\u2014" not in path.read_text(encoding="utf-8"))


for step in (test_parsing, test_links, test_fence, test_group_read, test_chatgpt_state, test_fallbacks, test_both_cli_releases,
             test_bad_links,
             test_redirect_hops, test_registration):
    step()

if problems:
    print(f"\nFAIL - test_zalo_read_images: {len(problems)} lỗi: " + ", ".join(problems))
    sys.exit(1)
print("\nOK - test_zalo_read_images: tất cả pass")  # same last line as every pack test

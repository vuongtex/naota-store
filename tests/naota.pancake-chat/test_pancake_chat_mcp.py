"""Contract and behaviour test for the store's own Pancake inbox MCP (mcp-nguon/pancake-chat-mcp).

    python tests/naota.pancake-chat/test_pancake_chat_mcp.py

The server is started with `node` directly (no shell, no npx), so the test runs the same on Windows and Linux. It talks
to a fake Pancake API bound to 127.0.0.1; no network is used. Without `node` on PATH the test is skipped.

What is covered:
  A. Contract: the 16 tool names, their input schemas (properties, required keys, enums, limits) and annotations,
     and that the connector's tool_meta classifies every tool the same way the annotations do.
  B. Every tool calls the right Pancake route and API version, with the page token in the query and the body
     Pancake expects. Dates in "YYYY-MM-DD" are Vietnam days; staff and engagement reports get Pancake's
     "dd/mm/yyyy HH:MM:SS - dd/mm/yyyy HH:MM:SS" range.
  C. A Pancake error comes back as isError with the token masked; missing credentials fail before any request.
  D. Images: each file is uploaded to upload_contents (multipart, part "file"), the caption goes out as its own
     reply_inbox, then one reply_inbox per content id; a comment reply takes exactly one image plus text; a file
     that is not really an image, a relative path or a missing file stops the call before any byte is sent.
  E. Packaging: the .tgz named in mcp/nguon.json carries a runnable bin with the same tools, and its version
     matches package.json.
"""
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

STORE = Path(__file__).resolve().parents[2]
SOURCE_DIR = STORE / "mcp-nguon" / "pancake-chat-mcp"
CONNECTOR = STORE / "packs" / "naota.pancake-chat" / "connectors" / "pancake-chat.json"
sys.path.insert(0, str(STORE / "tools"))
import mcp_dong_goi  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

NODE = shutil.which("node")
if not NODE:
    print("skip: node is not installed on this machine")
    sys.exit(0)

FAILED = []


def expect(label, ok, info=""):
    if ok:
        print("ok   " + label)
    else:
        print("FAIL " + label + "  [" + str(info)[:400] + "]")
        FAILED.append(label)


# ----------------------------------------------------------------------------------------------------------------
# Fake Pancake
# ----------------------------------------------------------------------------------------------------------------
SECRET = "tok-SECRET-123"


class Recorder:
    def __init__(self):
        self.lock = threading.Lock()
        self.requests = []
        self.uploads = []

    def reset(self):
        with self.lock:
            self.requests.clear()
            self.uploads.clear()


REC = Recorder()


class FakePancake(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def _json(self, status, payload):
        data = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _handle(self, verb):
        size = int(self.headers.get("Content-Length") or 0)
        payload = self.rfile.read(size) if size else b""
        parsed = urlparse(self.path)
        query = {k: v[0] for k, v in parse_qs(parsed.query).items()}
        if parsed.path.endswith("/upload_contents"):
            with REC.lock:
                REC.uploads.append({"query": query, "ctype": self.headers.get("Content-Type", ""), "data": payload})
                REC.requests.append({"verb": verb, "path": parsed.path, "query": query, "body": None})
                n = len(REC.uploads)
            return self._json(200, {"success": True, "id": f"img{n}", "type": "PHOTO"})
        body = json.loads(payload) if payload else None
        with REC.lock:
            REC.requests.append({"verb": verb, "path": parsed.path, "query": query, "body": body})
        if "boom" in parsed.path:
            return self._json(400, {"success": False, "message": f"invalid page_access_token={SECRET}"})
        return self._json(200, {"success": True, "echo": parsed.path})

    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")


class RoomyServer(ThreadingHTTPServer):
    # The MCP runs tool calls concurrently. The stock listen backlog of 5 makes Windows refuse the extra connections
    # ("fetch failed"), which is why this test used to be red there.
    request_queue_size = 128
    daemon_threads = True


FAKE = RoomyServer(("127.0.0.1", 0), FakePancake)
threading.Thread(target=FAKE.serve_forever, daemon=True).start()
FAKE_URL = f"http://127.0.0.1:{FAKE.server_port}"

GOOD_ENV = {"PANCAKE_PAGE_ID": "pg1", "PANCAKE_PAGE_ACCESS_TOKEN": SECRET}


def run_mcp(entry, env_overrides, calls):
    """Start `node entry`, send initialize + tools/list + the given tool calls, return a dict id -> response."""
    env = dict(os.environ)
    env.update({"PANCAKE_API_BASE": FAKE_URL})
    env.update(env_overrides)
    lines = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "0"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    ]
    for offset, (tool, arguments) in enumerate(calls):
        lines.append({"jsonrpc": "2.0", "id": 100 + offset, "method": "tools/call",
                      "params": {"name": tool, "arguments": arguments}})
    proc = subprocess.run([NODE, str(entry)], input="".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lines),
                          capture_output=True, text=True, encoding="utf-8", env=env, timeout=120)
    replies = {}
    for raw in proc.stdout.split("\n"):
        try:
            obj = json.loads(raw)
        except ValueError:
            continue
        replies[obj.get("id")] = obj
    results = [(replies.get(100 + i) or {}).get("result") or {} for i in range(len(calls))]
    return replies, results, proc.stderr


def text_of(result):
    return ((result.get("content") or [{}])[0]).get("text", "")


def route(version, tail):
    return f"/api/public_api/{version}/pages/pg1{tail}"


def requests_to(path):
    return [r for r in REC.requests if r["path"] == path]


ENTRY = Path(os.environ.get("PANCAKE_MCP_ENTRY") or SOURCE_DIR / "index.js")

# ----------------------------------------------------------------------------------------------------------------
# A. contract
# ----------------------------------------------------------------------------------------------------------------
REC.reset()
replies, _none, stderr = run_mcp(ENTRY, GOOD_ENV, [])
init = (replies.get(1) or {}).get("result") or {}
expect("initialize echoes the protocol version and names the server",
       init.get("protocolVersion") == "2025-06-18" and init.get("serverInfo", {}).get("name") == "pancake-chat-mcp"
       and "tools" in init.get("capabilities", {}), init)
listed = {t["name"]: t for t in ((replies.get(2) or {}).get("result") or {}).get("tools") or []}

# name -> (properties, required)
SCHEMAS = {
    "pancake_conversations_list": ({"type", "tags", "unread_first", "since", "until", "last_conversation_id"}, []),
    "pancake_messages_get": ({"conversation_id", "current_count"}, ["conversation_id"]),
    "pancake_customers_list": ({"since", "until", "page_number", "page_size", "order_by"}, []),
    "pancake_tags_list": (set(), []),
    "pancake_posts_list": ({"since", "until", "page_number", "page_size", "type"}, []),
    "pancake_staff_list": (set(), []),
    "pancake_stats_page": ({"since", "until"}, []),
    "pancake_stats_tags": ({"since", "until"}, []),
    "pancake_stats_staff": ({"since", "until"}, []),
    "pancake_stats_engagement": ({"since", "until", "by_hour"}, []),
    "pancake_conversation_tag": ({"conversation_id", "tag_id", "action"}, ["conversation_id", "tag_id", "action"]),
    "pancake_conversation_mark_read": ({"conversation_id", "read"}, ["conversation_id", "read"]),
    "pancake_conversation_assign": ({"conversation_id", "assignee_ids"}, ["conversation_id", "assignee_ids"]),
    "pancake_customer_add_note": ({"page_customer_id", "message"}, ["page_customer_id", "message"]),
    "pancake_send_message": ({"conversation_id", "message", "reply_to_comment_id"}, ["conversation_id", "message"]),
    "pancake_send_image": ({"conversation_id", "paths", "message", "reply_to_comment_id"}, ["conversation_id", "paths"]),
}
expect("exactly the 16 expected tools are listed", set(listed) == set(SCHEMAS),
       (sorted(set(listed) ^ set(SCHEMAS)), stderr[-300:]))
for name, (props, required) in SCHEMAS.items():
    schema = (listed.get(name) or {}).get("inputSchema") or {}
    expect(f"schema of {name}",
           schema.get("type") == "object" and set(schema.get("properties") or {}) == props
           and sorted(schema.get("required") or []) == sorted(required)
           and schema.get("additionalProperties") is False, schema)


def prop(tool, key):
    return ((listed.get(tool) or {}).get("inputSchema") or {}).get("properties", {}).get(key) or {}


expect("enum and limit details are kept",
       prop("pancake_conversations_list", "type").get("enum") == ["INBOX", "COMMENT"]
       and prop("pancake_conversation_tag", "action").get("enum") == ["add", "remove"]
       and prop("pancake_posts_list", "type").get("enum") == ["video", "photo", "text", "livestream"]
       and prop("pancake_customers_list", "order_by").get("enum") == ["inserted_at", "updated_at"]
       and prop("pancake_customers_list", "page_size").get("maximum") == 100
       and prop("pancake_posts_list", "page_size").get("maximum") == 30
       and prop("pancake_send_image", "paths").get("maxItems") == 10
       and prop("pancake_send_image", "paths").get("minItems") == 1
       and prop("pancake_messages_get", "current_count").get("type") == "number"
       and prop("pancake_conversation_assign", "assignee_ids").get("items") == {"type": "string"}
       and prop("pancake_customer_add_note", "message").get("minLength") == 1
       and prop("pancake_send_message", "message").get("minLength") == 1)

meta = json.loads(CONNECTOR.read_text(encoding="utf-8"))["tool_meta"]
for name, tool in listed.items():
    hints = tool.get("annotations") or {}
    if name in meta["read"]:
        kind_ok = hints.get("readOnlyHint") is True and hints.get("destructiveHint") is False
    elif name in meta["write"]:
        kind_ok = hints.get("readOnlyHint") is False and hints.get("destructiveHint") is False
    elif name in meta["danger"]:
        kind_ok = hints.get("readOnlyHint") is False and hints.get("destructiveHint") is True
    else:
        kind_ok = False
    expect(f"annotations of {name} agree with connector tool_meta", kind_ok, hints)
expect("validate tool of the connector exists", meta and json.loads(CONNECTOR.read_text(encoding="utf-8"))
       ["validate"]["tool"] in listed)

# ----------------------------------------------------------------------------------------------------------------
# B. routes, versions, token, bodies
# ----------------------------------------------------------------------------------------------------------------
DAY0_VN = int(datetime(2026, 11, 3, tzinfo=timezone(timedelta(hours=7))).timestamp())
CALLS = [
    ("pancake_tags_list", {}),
    ("pancake_customers_list", {"since": "2026-11-03", "until": "2026-11-09"}),
    ("pancake_conversations_list", {"since": "2026-11-03", "type": "INBOX"}),
    ("pancake_messages_get", {"current_count": 60, "conversation_id": "pg1_42"}),
    ("pancake_posts_list", {"since": "2026-11-03", "until": "2026-11-09", "type": "video"}),
    ("pancake_staff_list", {}),
    ("pancake_stats_page", {"since": DAY0_VN, "until": DAY0_VN + 3600}),
    ("pancake_stats_tags", {"since": "2026-11-03", "until": "2026-11-03"}),
    ("pancake_stats_staff", {"since": "2026-11-03", "until": "2026-11-09"}),
    ("pancake_stats_engagement", {"since": "2026-11-03", "until": "2026-11-04", "by_hour": True}),
    ("pancake_conversation_tag", {"conversation_id": "pg1_42", "tag_id": "5", "action": "add"}),
    ("pancake_conversation_mark_read", {"conversation_id": "pg1_42", "read": False}),
    ("pancake_conversation_mark_read", {"conversation_id": "pg1_41", "read": True}),
    ("pancake_conversation_assign", {"conversation_id": "pg1_42", "assignee_ids": ["u1", "u2"]}),
    ("pancake_customer_add_note", {"page_customer_id": "kh55", "message": "khách mua sỉ"}),
    ("pancake_send_message", {"conversation_id": "pg1_42", "message": "Dạ shop chào chị ạ"}),
    ("pancake_send_message", {"conversation_id": "pg1_42", "message": "shop cảm ơn bạn", "reply_to_comment_id": "bl3"}),
    ("pancake_messages_get", {"conversation_id": "boom-1"}),
]
REC.reset()
_r, results, stderr = run_mcp(ENTRY, GOOD_ENV, CALLS)

expect("every request carries the page token", REC.requests and all(
    r["query"].get("page_access_token") == SECRET for r in REC.requests), REC.requests[:2])
expect("all calls but the last succeed", all(not r.get("isError") for r in results[:-1]),
       [text_of(r) for r in results[:-1] if r.get("isError")] or stderr[-300:])
expect("a tool result is the Pancake JSON as text",
       json.loads(text_of(results[0])) == {"success": True, "echo": route("v1", "/tags")}, text_of(results[0]))

conv = (requests_to(route("v2", "/conversations")) or [{}])[0].get("query", {})
expect("conversations: v2, type filter, since at Vietnam midnight, sorted by update",
       conv.get("type") == "INBOX" and conv.get("since") == str(DAY0_VN) and "until" not in conv
       and conv.get("order_by") == "updated_at", conv)
msgs = [r for r in requests_to(route("v1", "/conversations/pg1_42/messages")) if r["verb"] == "GET"]
expect("messages: v1 GET with current_count", len(msgs) == 1 and msgs[0]["query"].get("current_count") == "60", msgs)
cust = (requests_to(route("v1", "/page_customers")) or [{}])[0].get("query", {})
expect("customers: whole days, page 1, 50 rows, updated_at",
       cust.get("since") == str(DAY0_VN) and cust.get("until") == str(DAY0_VN + 7 * 86400 - 1)
       and cust.get("page_number") == "1" and cust.get("page_size") == "50" and cust.get("order_by") == "updated_at", cust)
posts = (requests_to(route("v1", "/posts")) or [{}])[0].get("query", {})
expect("posts: page 1, 30 rows, type passed on",
       posts.get("page_number") == "1" and posts.get("page_size") == "30" and posts.get("type") == "video", posts)
expect("staff list hits /users", len(requests_to(route("v1", "/users"))) == 1)
spage = (requests_to(route("v1", "/statistics/pages")) or [{}])[0].get("query", {})
expect("page stats: unix seconds pass through unchanged",
       spage.get("since") == str(DAY0_VN) and spage.get("until") == str(DAY0_VN + 3600), spage)
stags = (requests_to(route("v1", "/statistics/tags")) or [{}])[0].get("query", {})
expect("tag stats: a single day spans midnight to 23:59:59",
       stags.get("since") == str(DAY0_VN) and stags.get("until") == str(DAY0_VN + 86399), stags)
susers = (requests_to(route("v1", "/statistics/users")) or [{}])[0].get("query", {})
expect("staff stats: Pancake date_range format",
       susers.get("date_range") == "03/11/2026 00:00:00 - 09/11/2026 23:59:59", susers)
seng = (requests_to(route("v1", "/statistics/customer_engagements")) or [{}])[0].get("query", {})
expect("engagement stats: date_range plus by_hour",
       seng.get("date_range") == "03/11/2026 00:00:00 - 04/11/2026 23:59:59" and seng.get("by_hour") == "true", seng)
tag = (requests_to(route("v1", "/conversations/pg1_42/tags")) or [{}])[0]
expect("tag: POST action + tag_id", tag.get("verb") == "POST" and tag.get("body") == {"action": "add", "tag_id": "5"}, tag)
expect("mark unread goes to /unread, mark read to /read",
       len(requests_to(route("v1", "/conversations/pg1_42/unread"))) == 1
       and len(requests_to(route("v1", "/conversations/pg1_41/read"))) == 1)
assign = (requests_to(route("v1", "/conversations/pg1_42/assign")) or [{}])[0]
expect("assign: POST assignee_ids", assign.get("body") == {"assignee_ids": ["u1", "u2"]}, assign)
note = (requests_to(route("v1", "/page_customers/kh55/notes")) or [{}])[0]
expect("note: POST message", note.get("body") == {"message": "khách mua sỉ"}, note)
# Calls run in parallel, so sort the two sends by action before comparing.
sends = sorted((r["body"] for r in requests_to(route("v1", "/conversations/pg1_42/messages")) if r["verb"] == "POST"),
               key=lambda b: b.get("action"))
expect("send: reply_comment with message_id, and reply_inbox",
       sends == [{"action": "reply_comment", "message_id": "bl3", "message": "shop cảm ơn bạn"},
                 {"action": "reply_inbox", "message": "Dạ shop chào chị ạ"}], sends)

# ----------------------------------------------------------------------------------------------------------------
# C. errors
# ----------------------------------------------------------------------------------------------------------------
failed = results[-1]
expect("a Pancake error is returned as isError", failed.get("isError") is True, failed)
expect("the token is masked in the error text", SECRET not in text_of(failed) and "***" in text_of(failed), text_of(failed))

REC.reset()
_r, nocred, _e = run_mcp(ENTRY, {"PANCAKE_PAGE_ID": "", "PANCAKE_PAGE_ACCESS_TOKEN": ""},
                         [("pancake_tags_list", {}),
                          ("pancake_send_image", {"conversation_id": "x", "paths": [str(ENTRY)]})])
expect("missing credentials: clear error and no request",
       nocred[0].get("isError") and "PANCAKE_PAGE_ACCESS_TOKEN" in text_of(nocred[0]) and REC.requests == [],
       (nocred, REC.requests))

REC.reset()
# Text pasted from Word may carry U+2028/U+2029 (line and paragraph separators).
REC.reset()
pasted = "Dòng một\u2028dòng hai\u2029hết"
_r, sent, _e = run_mcp(ENTRY, GOOD_ENV, [("pancake_send_message", {"conversation_id": "pg1_77", "message": pasted})])
bodies = [r["body"] for r in REC.requests if r["verb"] == "POST"]
expect("a message with U+2028/U+2029 is sent whole", len(bodies) == 1 and bodies[0].get("message") == pasted
       and not sent[0].get("isError") and sent[0], (bodies, sent))
REC.reset()

replies, bad, _e = run_mcp(ENTRY, GOOD_ENV, [("pancake_no_such_tool", {}),
                                              ("pancake_stats_page", {"since": "1/10/2026"}),
                                              ("pancake_stats_page", {"since": "2026-11-12", "until": "2026-11-03"}),
                                              ("pancake_messages_get", {"conversation_id": "  "})])
expect("unknown tool is a JSON-RPC error", (replies.get(100) or {}).get("error", {}).get("code") == -32602, replies.get(100))
expect("a bad date, since after until, or an empty id are refused without a request",
       all(r.get("isError") for r in bad[1:]) and REC.requests == [], (bad, REC.requests))

# ----------------------------------------------------------------------------------------------------------------
# D. images
# ----------------------------------------------------------------------------------------------------------------
WORK = Path(tempfile.mkdtemp(prefix="naota-pancake-test-"))
PNG = b"\x89PNG\r\n\x1a\n" + bytes(64)
JPG = b"\xff\xd8\xff\xe0" + bytes(64)
(WORK / "mi.png").write_bytes(PNG)
(WORK / "sot.jpg").write_bytes(JPG)
(WORK / "khoa.jpg").write_text("-----BEGIN PRIVATE KEY----- this is not an image", encoding="utf-8")
CHAT = route("v1", "/conversations/pg1_77/messages")
UPLOAD = route("v1", "/upload_contents")

# One call per run here, so the order the fake sees is the order the tool sent.
REC.reset()
_r, inbox, _e = run_mcp(ENTRY, GOOD_ENV, [("pancake_send_image", {
    "conversation_id": "pg1_77", "message": "Dạ gửi chị ảnh mì và sốt",
    "paths": [str(WORK / "mi.png"), str(WORK / "sot.jpg")]})])
summary = json.loads(text_of(inbox[0]) or "{}") if not inbox[0].get("isError") else {}
expect("image to inbox: result reports 2 images and the caption",
       summary == {"ok": True, "sent_images": 2, "text_sent": True, "kind": "reply_inbox"}, inbox)
expect("both images go to upload_contents first, with the token",
       [r["path"] for r in REC.requests[:2]] == [UPLOAD, UPLOAD]
       and all(u["query"].get("page_access_token") == SECRET for u in REC.uploads), REC.requests)
expect("uploads are multipart with a 'file' part holding the image bytes",
       len(REC.uploads) == 2 and all("multipart/form-data" in u["ctype"] and b'name="file"' in u["data"] for u in REC.uploads)
       and PNG in REC.uploads[0]["data"] and JPG in REC.uploads[1]["data"], [u["ctype"] for u in REC.uploads])
expect("uploaded file names take the sniffed extension",
       len(REC.uploads) == 2 and b'filename="mi.png"' in REC.uploads[0]["data"]
       and b'filename="sot.jpg"' in REC.uploads[1]["data"])
expect("caption first on its own, then one reply_inbox per content id",
       [r["body"] for r in REC.requests if r["path"] == CHAT] == [
           {"action": "reply_inbox", "message": "Dạ gửi chị ảnh mì và sốt"},
           {"action": "reply_inbox", "content_ids": ["img1"]},
           {"action": "reply_inbox", "content_ids": ["img2"]}], REC.requests)

REC.reset()
_r, nocap, _e = run_mcp(ENTRY, GOOD_ENV, [("pancake_send_image", {"conversation_id": "pg1_77",
                                                                   "paths": str(WORK / "mi.png")})])
expect("a single path string works and no caption means no text message",
       json.loads(text_of(nocap[0]) or "{}").get("text_sent") is False
       and [r["body"] for r in REC.requests if r["path"] == CHAT] == [{"action": "reply_inbox", "content_ids": ["img1"]}],
       (nocap, REC.requests))

REC.reset()
_r, comment, _e = run_mcp(ENTRY, GOOD_ENV, [("pancake_send_image", {
    "conversation_id": "pg1_77", "message": "ảnh đây ạ", "reply_to_comment_id": "cm9", "paths": [str(WORK / "mi.png")]})])
expect("image as a comment reply: one reply_comment with message and content_ids",
       not comment[0].get("isError")
       and [r["body"] for r in REC.requests if r["path"] == CHAT] == [
           {"action": "reply_comment", "message_id": "cm9", "message": "ảnh đây ạ", "content_ids": ["img1"]}],
       (comment, REC.requests))

REC.reset()
_r, refused, _e = run_mcp(ENTRY, GOOD_ENV, [
    ("pancake_send_image", {"conversation_id": "pg1_77", "paths": [str(WORK / "mi.png"), str(WORK / "khoa.jpg")]}),
    ("pancake_send_image", {"conversation_id": "pg1_77", "paths": ["attachments/mi.png"]}),
    ("pancake_send_image", {"conversation_id": "pg1_77", "paths": [str(WORK / "khong-co.png")]}),
    ("pancake_send_image", {"conversation_id": "pg1_77", "reply_to_comment_id": "cm9", "message": "x",
                            "paths": [str(WORK / "mi.png"), str(WORK / "sot.jpg")]}),
    ("pancake_send_image", {"conversation_id": "pg1_77", "paths": [str(WORK / "mi.png")] * 11}),
    ("pancake_send_image", {"conversation_id": "pg1_77", "paths": [str(WORK)]}),
    ("pancake_send_image", {"conversation_id": "pg1_77", "paths": []}),
])
said = [text_of(r) for r in refused]
expect("CANARY: a fake .jpg is refused and nothing is uploaded, not even the real image with it",
       refused[0].get("isError") and "không phải ảnh" in said[0], said[0])
expect("a relative path is refused and the message explains Vault root",
       refused[1].get("isError") and "Vault root" in said[1], said[1])
expect("a missing file is reported", refused[2].get("isError") and "không thấy file" in said[2], said[2])
expect("a comment reply takes exactly one image", refused[3].get("isError") and "đúng 1 ảnh" in said[3], said[3])
expect("more than 10 images, a folder, or an empty list are refused", all(r.get("isError") for r in refused[4:]), said[4:])
expect("CANARY: no refused call sent any request", REC.requests == [] and REC.uploads == [], REC.requests)

shutil.rmtree(WORK, ignore_errors=True)

# ----------------------------------------------------------------------------------------------------------------
# E. packaging
# ----------------------------------------------------------------------------------------------------------------
entry_meta = next(x for x in mcp_dong_goi.doc_nguon() if x["ten"] == "pancake-chat-mcp")
package_json = json.loads((SOURCE_DIR / "package.json").read_text(encoding="utf-8"))
expect("package.json version matches mcp/nguon.json phien_ban (bump both, then rebuild the .tgz)",
       package_json.get("version") == entry_meta["phien_ban"], (package_json.get("version"), entry_meta["phien_ban"]))
expect("package.json has no dependencies and its bin is index.js",
       not package_json.get("dependencies") and package_json.get("bin") == {"pancake-chat-mcp": "index.js"})
expect("index.js starts with a node shebang", ENTRY.read_text(encoding="utf-8").startswith("#!/usr/bin/env node\n"))

TGZ = mcp_dong_goi.THU_MUC / mcp_dong_goi.ten_tep(entry_meta)
if not TGZ.is_file():
    expect("packed file exists", False, TGZ)
else:
    unpack = Path(tempfile.mkdtemp(prefix="naota-pancake-pack-"))
    with tarfile.open(TGZ, "r:gz") as tar:
        members = [m for m in tar.getmembers() if m.isfile() and m.name.startswith("package/") and ".." not in m.name]
        for member in members:
            target = unpack / member.name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(tar.extractfile(member).read())
    packed_pkg = json.loads((unpack / "package" / "package.json").read_text(encoding="utf-8"))
    packed_bin = unpack / "package" / (packed_pkg.get("bin") or {}).get("pancake-chat-mcp", "missing")
    expect("packed bin exists", packed_bin.is_file(), packed_bin)
    if packed_bin.is_file():
        REC.reset()
        replies, packed_results, _e = run_mcp(packed_bin, GOOD_ENV, [("pancake_tags_list", {})])
        packed_tools = {t["name"] for t in ((replies.get(2) or {}).get("result") or {}).get("tools") or []}
        expect("packed server lists the same tools and answers a call",
               packed_tools == set(SCHEMAS) and not packed_results[0].get("isError"), (packed_tools, packed_results))
    shutil.rmtree(unpack, ignore_errors=True)

FAKE.shutdown()
print()
if FAILED:
    print(f"FAIL {len(FAILED)}: {FAILED}")
    sys.exit(1)
print("OK")

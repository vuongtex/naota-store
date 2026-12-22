"""Tests for send_media.py of zalo-extras: the zalo_send_image tool (photos and files over Zalo).

    NAOTA_OS_DIR=../naota python tests/naota.zalo/test_zalo_image.py

No network and no real npx. The module's seams are replaced: the account list, the npx probe, the CLI runner, and
`zalo_cli.send_files` of NAOTA core. The tests then look at the exact command or call that would have gone out.

What matters most, in order:
1. The brain fence. The paths come from the chat and the output leaves the machine for good. A path outside the
   brain (a key file, /etc/passwd) must never be sent.
2. With two or more Zalo accounts and no connection_id, refuse and list them. A guess sends under someone else's name.
3. The CLI runs in the HOME of the chosen connection. The wrong HOME means no session, a fresh QR prompt, and a hang.
4. Files that are not photos never take the one-shot CLI path (it hangs); they go through NAOTA core's send_files.
"""
from _paths import PACK, ROOT, SERVER  # noqa: F401  (puts NAOTA server/ on sys.path)

from pathlib import Path
import asyncio
import json
import sys
import tempfile
from importlib import util as import_util

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

import fastyaml  # noqa: E402

problems = []


def expect(label, passed, detail=""):
    print(("ok   " if passed else "FAIL ") + label + (f"  [{detail}]" if detail and not passed else ""))
    if not passed:
        problems.append(label)


_spec = import_util.spec_from_file_location("zalo_send_media_under_test",
                                               PACK / "plugins" / "zalo-extras" / "send_media.py")
M = import_util.module_from_spec(_spec)
_spec.loader.exec_module(M)
CORE_SEND_FILES = getattr(M.zalo_cli, "send_files", None)

# ---- A throwaway brain with a few files, plus a secret just outside it -------------------------------------------
BRAIN = Path(tempfile.mkdtemp(prefix="naota-send-media-")) / "brain"
(BRAIN / "attachments").mkdir(parents=True)
for rel, data in {"attachments/anh.jpg": b"jpg", "attachments/anh2.png": b"png", "bao-cao.pdf": b"%PDF",
                  "danh-sach.xlsx": b"PK", "attachments/so-do.bmp": b"BM"}.items():
    (BRAIN / rel).write_bytes(data)
SECRET = BRAIN.parent / "bi-mat.txt"
SECRET.write_text("token", encoding="utf-8")


class Brain:
    vault_root = str(BRAIN)


MAIN = {"id": "c1", "label": "Zalo chính", "home": "/state/connector-home/zalo-a"}
SECOND = {"id": "c2", "label": "Zalo phụ", "home": "/state/connector-home/zalo-b"}


class World:
    """What the fakes saw, and what they answer."""

    def __init__(self):
        self.accounts = [MAIN]
        self.npx = True
        self.cli_answer = (0, '{"ok":true}', "")
        self.cli_runs = []
        self.file_answer = (True, {"success": True}, "")
        self.file_calls = []


W = World()
M._accounts = lambda: list(W.accounts)
M._npx_present = lambda: W.npx


async def _fake_cli(argv, home, timeout):
    W.cli_runs.append({"argv": list(argv), "home": home, "timeout": timeout})
    return W.cli_answer


async def _fake_send_files(conn_id, home, thread_id, files, thread_type=0, caption=""):
    W.file_calls.append({"conn": conn_id, "home": home, "thread": thread_id, "files": list(files),
                         "type": thread_type, "caption": caption})
    return W.file_answer


M._spawn_cli = _fake_cli
M.zalo_cli.send_files = _fake_send_files


def send(**args):
    W.cli_runs.clear()
    W.file_calls.clear()
    return asyncio.run(M._send(args, Brain()))


def nothing_went_out():
    return not W.cli_runs and not W.file_calls


def as_json(text):
    try:
        return json.loads(text)
    except ValueError:
        return {}


# ---- 1. The brain fence -------------------------------------------------------------------------------------------
def test_fence():
    out = send(thread_id="t1", paths=["../bi-mat.txt"])
    expect("CANARY: a relative path climbing out of the brain is refused", out.startswith("ERROR") and "NGOÀI brain" in out)
    expect("a refused path runs nothing", nothing_went_out())
    out = send(thread_id="t1", paths=[str(SECRET)])
    expect("CANARY: an absolute path outside the brain is refused, nothing runs",
           out.startswith("ERROR") and nothing_went_out())
    out = send(thread_id="t1", paths=["attachments/anh.jpg", "attachments/khong-co.jpg"])
    expect("a missing file is reported up front, nothing runs",
           out.startswith("ERROR") and "không thấy file" in out and nothing_went_out())
    out = asyncio.run(M._send({"thread_id": "t1", "paths": ["attachments/anh.jpg"]}, object()))
    expect("no brain known: refused, nothing runs", out.startswith("ERROR") and nothing_went_out())


# ---- 2. Missing or oversized input --------------------------------------------------------------------------------
def test_input():
    expect("no thread_id: the error points to zalo_search_threads",
           "zalo_search_threads" in send(paths=["attachments/anh.jpg"]))
    expect("no paths: error", send(thread_id="t1").startswith("ERROR"))
    expect("blank paths only: error", send(thread_id="t1", paths=["", "  "]).startswith("ERROR"))
    out = send(thread_id="t1", paths=["attachments/anh.jpg"] * 51)
    expect("51 photos are refused (Zalo's own cap is 50)", out.startswith("ERROR") and "50" in out and nothing_went_out())
    out = send(thread_id="t1", paths=["bao-cao.pdf"] * 11)
    expect("11 files are refused (files stay at 10)", out.startswith("ERROR") and "10 file" in out and nothing_went_out())
    out = send(thread_id="t1", paths=["attachments/anh.jpg", "bao-cao.pdf"])
    expect("photos mixed with files are refused, not guessed", out.startswith("ERROR") and nothing_went_out())


# ---- 3. The photo command -----------------------------------------------------------------------------------------
def test_photo_command():
    out = send(thread_id="t1", paths=["attachments/anh.jpg", "attachments/anh2.png"], caption="ảnh sản phẩm",
               thread_type=1)
    got = as_json(out)
    expect("success answers JSON with every receipt key",
           set(got) == {"ok", "sent", "kind", "thread_id", "thread_type", "account", "files", "caption"}, out)
    expect("receipt values", got.get("ok") is True and got["sent"] == 2 and got["kind"] == "image"
           and got["thread_id"] == "t1" and got["thread_type"] == 1 and got["account"] == "Zalo chính"
           and got["files"] == ["anh.jpg", "anh2.png"] and got["caption"] == "ảnh sản phẩm", got)
    expect("photos run exactly one CLI command and no file call", len(W.cli_runs) == 1 and not W.file_calls)
    run = W.cli_runs[0]
    argv = run["argv"]
    # Ask the core which package it pins instead of copying the string, so a CLI bump in core keeps this test right.
    expect("the pinned CLI package is used", M.zalo_cli.CLI_PACKAGE in argv)
    expect("the subcommand is msg send-image", argv[argv.index("msg") + 1] == "send-image")
    # --json is a global option of the CLI program; placed after the subcommand it would be read as a stray argument.
    expect("--json comes before the subcommand", argv.index("--json") < argv.index("msg"))
    expect("the thread id follows the subcommand", argv[argv.index("send-image") + 1] == "t1")
    sent_paths = [a for a in argv if a.endswith((".jpg", ".png"))]
    expect("photo paths are absolute (the CLI resolves against its own cwd)",
           len(sent_paths) == 2 and all(Path(a).is_absolute() for a in sent_paths), sent_paths)
    expect("chat kind 1 (group) is passed with -t", argv[argv.index("-t") + 1] == "1")
    expect("the caption is passed with -m", argv[argv.index("-m") + 1] == "ảnh sản phẩm")
    expect("CANARY: the command runs in the HOME of the chosen connection", run["home"] == MAIN["home"])
    expect("two photos wait the base time", run["timeout"] == M.zalo_cli.DEFAULT_TIMEOUT)

    send(thread_id="t1", paths=["attachments/anh.jpg"])
    expect("no caption: no -m flag", "-m" not in W.cli_runs[0]["argv"])

    out = send(thread_id="t1", paths=["attachments/anh.jpg"] * 50)
    expect("50 photos go in one command",
           as_json(out).get("sent") == 50 and len(W.cli_runs) == 1
           and sum(1 for a in W.cli_runs[0]["argv"] if a.endswith("anh.jpg")) == 50)
    expect("50 photos wait 6 seconds more for each photo past the tenth",
           W.cli_runs[0]["timeout"] == M.zalo_cli.DEFAULT_TIMEOUT + 40 * 6)

    expect("a single path given as a string is accepted", as_json(send(thread_id="t1", paths="attachments/anh.jpg"))
           .get("sent") == 1)
    for odd in (7, "abc", None):
        send(thread_id="t1", paths=["attachments/anh.jpg"], thread_type=odd)
        expect(f"odd thread_type {odd!r} becomes 0", W.cli_runs[0]["argv"][W.cli_runs[0]["argv"].index("-t") + 1] == "0")


# ---- 4. The file path (NAOTA core send_files, never the CLI) ------------------------------------------------------
def test_file_path():
    out = send(thread_id="t1", paths=["danh-sach.xlsx"], caption="Gửi chị danh sách", thread_type=0)
    expect("CANARY: an Excel file runs no CLI command (that path hangs)", not W.cli_runs)
    call = W.file_calls[0] if W.file_calls else {}
    expect("the file goes to send_files with the right account, HOME, chat, kind and caption",
           len(W.file_calls) == 1 and call["conn"] == "c1" and call["home"] == MAIN["home"] and call["thread"] == "t1"
           and call["type"] == 0 and call["caption"] == "Gửi chị danh sách"
           and call["files"] == [(BRAIN / "danh-sach.xlsx").resolve()], call)
    expect("success answers kind=file with the file name", as_json(out).get("kind") == "file"
           and as_json(out).get("files") == ["danh-sach.xlsx"])
    out = send(thread_id="t1", paths=["bao-cao.pdf"])
    expect("a PDF takes the same path", len(W.file_calls) == 1 and not W.cli_runs and as_json(out).get("kind") == "file")
    send(thread_id="t1", paths=["attachments/so-do.bmp"])
    expect("CANARY: a .bmp is a file to the Zalo library, so it takes the file path",
           len(W.file_calls) == 1 and not W.cli_runs)

    W.file_answer = (False, None, "Zalo did not confirm the upload of danh-sach.xlsx within 60s. Nothing was sent.")
    out = send(thread_id="t1", paths=["danh-sach.xlsx"])
    expect("an unconfirmed upload is an ERROR with the reason", out.startswith("ERROR") and "Nothing was sent" in out)
    W.file_answer = (False, None, "quá 120 " + M.zalo_cli.TIMEOUT_MARK)
    out = send(thread_id="t1", paths=["danh-sach.xlsx"])
    expect("a timed-out call says the file may have arrived: check the chat first",
           out.startswith("ERROR") and "xem lại cuộc chat" in out)
    W.file_answer = (True, {"success": True}, "")

    del M.zalo_cli.send_files
    try:
        out = send(thread_id="t1", paths=["danh-sach.xlsx"])
        expect("CANARY: a core without send_files asks for an update at once, runs nothing",
               out.startswith("ERROR") and "1.0.0" in out and nothing_went_out())
    finally:
        M.zalo_cli.send_files = _fake_send_files


# ---- 5. Choosing the account --------------------------------------------------------------------------------------
def test_accounts():
    W.accounts = [MAIN, SECOND]
    try:
        out = send(thread_id="t1", paths=["attachments/anh.jpg"])
        expect("CANARY: two accounts and no connection_id: refused, nothing sent",
               out.startswith("ERROR") and nothing_went_out())
        expect("the refusal lists both accounts", "Zalo chính" in out and "Zalo phụ" in out)
        out = send(thread_id="t1", paths=["attachments/anh.jpg"], connection_id="c2")
        expect("a named connection sends from that account and its HOME",
               as_json(out).get("account") == "Zalo phụ" and W.cli_runs[0]["home"] == SECOND["home"])
        out = send(thread_id="t1", paths=["attachments/anh.jpg"], connection_id="xxx")
        expect("an unknown connection_id is an error", out.startswith("ERROR") and nothing_went_out())
    finally:
        W.accounts = [MAIN]


# ---- 6. Not ready yet, and CLI failures ---------------------------------------------------------------------------
def test_readiness_and_failures():
    W.accounts = []
    expect("no Zalo account: points to the Connections page", "trang Kết nối" in send(thread_id="t1",
                                                                                      paths=["attachments/anh.jpg"]))
    W.accounts = [MAIN]
    W.npx = False
    out = send(thread_id="t1", paths=["attachments/anh.jpg"])
    expect("no Node.js: says where to get it", "nodejs.org" in out and nothing_went_out())
    W.npx = True

    W.cli_answer = (1, "", "Thread not found")
    out = send(thread_id="sai", paths=["attachments/anh.jpg"])
    expect("a CLI error surfaces as ERROR with its reason", out.startswith("ERROR") and "Thread not found" in out)
    W.cli_answer = (None, "", "quá 120 " + M.zalo_cli.TIMEOUT_MARK)
    out = send(thread_id="t1", paths=["attachments/anh.jpg"])
    expect("a killed CLI run is an ERROR that suggests one photo at a time",
           out.startswith("ERROR") and "từng ảnh" in out)
    W.cli_answer = (0, '{"ok":true}', "")


# ---- 7. Registration and manifest ---------------------------------------------------------------------------------
class Recorder:
    def __init__(self):
        self.calls = []

    def register_tool(self, **fields):
        self.calls.append(fields)


def test_registration():
    manifest = fastyaml.safe_load((PACK / "plugins" / "zalo-extras" / "plugin.yaml").read_text(encoding="utf-8"))
    expect("plugin.yaml: highest level full, lists zalo_send_image",
           manifest.get("min_mode") == "full" and "zalo_send_image" in (manifest.get("tools") or []))
    rec = Recorder()
    M.register(rec)
    expect("the module registers one tool, zalo_send_image", [c["name"] for c in rec.calls] == ["zalo_send_image"])
    tool = rec.calls[0]
    expect("CANARY: registered at level full, so a suggest-level job cannot send", tool["min_mode"] == "full")
    expect("it has a readiness check", callable(tool["check_fn"]))
    schema = tool["schema"]
    props = schema.get("properties") or {}
    expect("schema contract: the five parameters, their types, the required pair",
           schema.get("type") == "object" and set(props) == {"thread_id", "paths", "caption", "thread_type", "connection_id"}
           and props["thread_id"]["type"] == "string" and props["paths"]["type"] == "array"
           and props["paths"]["items"] == {"type": "string"} and props["caption"]["type"] == "string"
           and props["thread_type"]["type"] == "integer" and props["thread_type"]["enum"] == [0, 1]
           and props["connection_id"]["type"] == "string" and schema.get("required") == ["thread_id", "paths"], schema)
    expect("the description tells the model zalo_send_message is text only", "zalo_send_message" in tool["description"])
    W.accounts = []
    expect("the readiness check reports a missing account", "trang Kết nối" in (tool["check_fn"]() or ""))
    W.accounts = [MAIN]
    expect("the readiness check is quiet when ready", tool["check_fn"]() is None)


for step in (test_fence, test_input, test_photo_command, test_file_path, test_accounts, test_readiness_and_failures,
             test_registration):
    step()

if CORE_SEND_FILES is not None:
    M.zalo_cli.send_files = CORE_SEND_FILES

if problems:
    print(f"\nFAIL - test_zalo_image: {len(problems)} lỗi: " + ", ".join(problems))
    sys.exit(1)
print("\nOK - test_zalo_image: tất cả pass")  # same last line as every pack test

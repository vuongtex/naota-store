"""zalo-extras, media module: the `zalo_send_image` tool (photos, or any other file, into a Zalo chat).

The text tool of the Zalo MCP (`zalo_send_message`) carries words only. Naota can make a picture or export a report
and still had no way to hand it to a customer on Zalo. The naota-zalo CLI that Naota already runs for every Zalo
connection can do it, so this module drives that same CLI with the session the owner scanned on the Connections page.
Nothing logs in a second time: `zalo_cli.connections()` in NAOTA core says where each session folder lives, and this
module never works that path out on its own.

Two delivery paths, chosen by file type:

* Photos (jpg, png, gif, webp) go through the one-shot command `msg send-image`. Zalo hands back the photo link
  over plain HTTP, so a short-lived process is enough.
* Everything else, .bmp included (the Zalo library treats it as an ordinary file), goes through
  `zalo_cli.send_files` in NAOTA core. Zalo confirms a file upload only on its live connection, which a one-shot
  command never opens, so `msg send-file` would hang until it is killed and the file would never arrive. The core
  helper uses the MCP process that already holds that connection.

Level `full`: a message that left for Zalo cannot be taken back, the same class as `zalo_send_message`.
"""
from __future__ import annotations

import json
from pathlib import Path
import shutil

import zalo_cli  # NAOTA core, server/zalo_cli.py

TOOL_NAME = "zalo_send_image"

# Per-call caps. Photos follow the Zalo app itself, which lets a person pick up to 50 at once. Files stay at 10,
# because each file waits for Zalo to confirm the upload and that wait has its own limit in NAOTA core.
PHOTO_CAP = 50
FILE_CAP = 10

# Time allowed for one `msg send-image`. Each photo is uploaded on its own, so past the tenth one every extra
# photo earns a few more seconds: 50 photos may take up to 360 seconds.
BASE_WAIT = zalo_cli.DEFAULT_TIMEOUT
EXTRA_WAIT_PER_PHOTO = 6
PHOTOS_IN_BASE_WAIT = 10

# Suffixes the Zalo library uploads as photos. Any other suffix is a file and takes the file path.
PHOTO_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".gif", ".webp"})

# Oldest NAOTA core that ships `zalo_cli.send_files`.
CORE_WITH_FILE_SEND = "1.0.0"


# ---- Seams: everything that touches the real machine, so tests can swap it -------------------------------------

def _accounts() -> list:
    """Enabled Zalo connections as `{id, label, home}`."""
    return zalo_cli.connections()


def _npx_present() -> bool:
    return bool(shutil.which("npx"))


async def _spawn_cli(argv, home, timeout):
    """Run one CLI command inside the session folder of a Zalo connection."""
    return await zalo_cli.run(argv, home, timeout)


# ---- Small pure helpers ----------------------------------------------------------------------------------------

def _readiness():
    """Why the tool cannot run yet, in words the owner can act on; None when it can."""
    if not _npx_present():
        return ("Máy chạy Naota chưa có Node.js 20+ (lệnh npx), nên chưa gửi ảnh qua Zalo được. "
                "Cài Node.js ở nodejs.org rồi gọi lại.")
    if not _accounts():
        return ("Naota chưa nối tài khoản Zalo nào. Mở trang Kết nối, chọn 'Zalo Agent MCP', "
                "dùng app Zalo quét mã QR, xong thì gọi lại tool này.")
    return None


def _as_list(value) -> list:
    """`paths` as a clean list. Models often pass one path as a plain string."""
    if isinstance(value, str):
        value = [value]
    return [item for item in (value or []) if str(item or "").strip()]


def _inside_brain(given, brain):
    """Turn one path from the chat into `(absolute file, "")`, or `(None, reason)`.

    The path may be relative to the brain root (how Naota writes paths in chat, e.g. 'attachments/a.jpg') or
    absolute. Either way the file must live inside the brain. Without that fence a cleverly worded message could
    push a key file or a system file out to any Zalo chat, and a sent message cannot be recalled.
    """
    text = str(given or "").strip()
    if not text:
        return None, "có một đường dẫn để trống"
    if not brain:
        return None, "chưa rõ brain nào đang mở, nên không kiểm được đường dẫn"
    root = Path(brain).resolve()
    target = Path(text)
    if not target.is_absolute():
        target = root / target
    try:
        target = target.resolve()
    except OSError as exc:
        return None, f"đường dẫn '{text}' không dùng được ({exc})"
    if target != root and root not in target.parents:
        return None, f"'{text}' nằm NGOÀI brain. Tool này chỉ gửi file nằm trong brain"
    if not target.is_file():
        return None, f"không thấy file '{text}' trong brain"
    return target, ""


def _wait_for(photo_count: int) -> int:
    extra = max(0, int(photo_count) - PHOTOS_IN_BASE_WAIT)
    return BASE_WAIT + EXTRA_WAIT_PER_PHOTO * extra


def _chat_kind(value) -> int:
    """0 for a person, 1 for a group. Anything else falls back to 0 so no odd number reaches the CLI."""
    try:
        kind = int(value if value is not None else 0)
    except (TypeError, ValueError):
        return 0
    return kind if kind in (0, 1) else 0


def _receipt(files, kind, thread_id, chat_kind, account, caption) -> str:
    return json.dumps({
        "ok": True,
        "sent": len(files),
        "kind": kind,
        "thread_id": thread_id,
        "thread_type": chat_kind,
        "account": account,
        "files": [item.name for item in files],
        "caption": caption,
    }, ensure_ascii=False)


# ---- The two delivery paths ------------------------------------------------------------------------------------

async def _deliver_files(account, thread_id, files, chat_kind, caption):
    """Non-photo files, through the MCP of NAOTA core. Returns an error text, or "" on success."""
    sender = getattr(zalo_cli, "send_files", None)
    if sender is None:
        return (f"bản Naota này gửi file qua Zalo sẽ bị treo (lỗi đã biết). Hãy cập nhật Naota lên {CORE_WITH_FILE_SEND} "
                "hoặc mới hơn. Trong lúc chờ, có thể gửi nội dung đó dưới dạng ảnh.")
    ok, _answer, problem = await sender(account["id"], account["home"], thread_id, files, chat_kind, caption)
    if ok:
        return ""
    if zalo_cli.is_timeout(problem):
        return f"gửi Zalo {problem}. Có thể file đã tới rồi, hãy xem lại cuộc chat trước khi gửi lần nữa."
    return str(problem)


async def _deliver_photos(account, thread_id, photos, chat_kind, caption):
    """Photos, through the one-shot `msg send-image` command. Returns an error text, or "" on success."""
    flags = ["-t", str(chat_kind)]
    if caption:
        flags.extend(["-m", caption])
    argv = zalo_cli.build_argv(["msg", "send-image"], [thread_id, *[str(p) for p in photos]], flags)
    if argv is None:
        return "máy chưa có Node.js 20+ (lệnh npx)."
    risky = zalo_cli.unsafe_for_cmd(argv)
    if risky:
        return risky
    code, stdout, stderr = await _spawn_cli(argv, account["home"], _wait_for(len(photos)))
    if code is None:
        return f"gửi Zalo {stderr}. Nếu ảnh nặng, thử gửi từng ảnh một."
    # The CLI can exit with 0 even when Zalo refused, so success is read from its JSON answer, not the exit code.
    ok, _answer, problem = zalo_cli.interpret(code, stdout, stderr)
    return "" if ok else str(problem)


# ---- The tool --------------------------------------------------------------------------------------------------

async def _send(args, ctx):
    args = args or {}
    blocker = _readiness()
    if blocker:
        return "ERROR: " + blocker

    thread_id = str(args.get("thread_id") or "").strip()
    if not thread_id:
        return ("ERROR: chưa có thread_id. Tìm cuộc chat bằng zalo_search_threads hoặc zalo_list_threads, "
                "rồi đưa đúng threadId vào đây.")

    wanted = _as_list(args.get("paths"))
    if not wanted:
        return "ERROR: chưa có paths, tức danh sách file trong brain cần gửi (ví dụ attachments/anh.jpg)."
    if len(wanted) > PHOTO_CAP:
        return (f"ERROR: mỗi lần gửi được nhiều nhất {PHOTO_CAP} ảnh hoặc {FILE_CAP} file, lần này có {len(wanted)}. "
                "Hãy chia ra gửi nhiều lần.")

    files = []
    brain = getattr(ctx, "vault_root", None)
    for given in wanted:
        found, reason = _inside_brain(given, brain)
        if found is None:
            return "ERROR: " + reason
        files.append(found)

    # Photos and files mixed in one message show up wrong on Zalo, so one call carries one kind. Saying so beats
    # guessing and sending something the receiver sees differently from what was meant.
    photo_flags = {item.suffix.lower() in PHOTO_SUFFIXES for item in files}
    if len(photo_flags) > 1:
        return ("ERROR: mỗi lần chỉ gửi một loại: toàn ẢNH, hoặc toàn FILE. "
                "Hãy gọi tool hai lần, mỗi lần một nhóm.")
    all_photos = photo_flags == {True}
    if not all_photos and len(files) > FILE_CAP:
        return (f"ERROR: mỗi lần gửi được nhiều nhất {FILE_CAP} file (ảnh thì {PHOTO_CAP}), lần này có {len(files)}. "
                "Hãy chia ra gửi nhiều lần.")

    # Several accounts and no connection_id: asking back is cheap, sending under the wrong name is not.
    account, reason = zalo_cli.pick_connection(_accounts(), str(args.get("connection_id") or ""))
    if account is None:
        return "ERROR: " + reason

    chat_kind = _chat_kind(args.get("thread_type", 0))
    caption = str(args.get("caption") or "")

    if all_photos:
        problem = await _deliver_photos(account, thread_id, files, chat_kind, caption)
    else:
        problem = await _deliver_files(account, thread_id, files, chat_kind, caption)
    if problem:
        return "ERROR: " + problem
    return _receipt(files, "image" if all_photos else "file", thread_id, chat_kind, account["label"], caption)


_SCHEMA = {
    "type": "object",
    "properties": {
        "thread_id": {"type": "string",
                      "description": "threadId của cuộc chat Zalo, lấy từ zalo_search_threads"},
        "paths": {"type": "array", "items": {"type": "string"},
                  "description": ("Các file cần gửi, tính từ gốc brain (ví dụ attachments/anh.jpg). Phải nằm trong "
                                  f"brain. Nhiều nhất {PHOTO_CAP} ảnh hoặc {FILE_CAP} file.")},
        "caption": {"type": "string", "description": "Lời nhắn đi kèm, có thể bỏ trống"},
        "thread_type": {"type": "integer", "enum": [0, 1],
                        "description": "0 là chat với một người, 1 là nhóm. Bỏ trống thì là 0."},
        "connection_id": {"type": "string",
                          "description": "id kết nối Zalo, chỉ cần khi đã nối từ hai tài khoản trở lên"},
    },
    "required": ["thread_id", "paths"],
}


def register(ctx):
    ctx.register_tool(
        name=TOOL_NAME,
        description=(
            "Gửi ẢNH hoặc FILE kèm lời nhắn qua Zalo, bằng tài khoản Zalo đã nối ở trang Kết nối. "
            "Dùng để gửi ảnh vừa tạo, ảnh có sẵn trong brain hay file báo cáo, vì zalo_send_message chỉ gửi chữ. "
            "Tham số: thread_id (lấy từ zalo_search_threads hoặc zalo_list_threads), paths (các file trong brain), "
            "caption, thread_type (0 là chat riêng, 1 là nhóm). "
            f"Mỗi lần gửi một loại: toàn ảnh (nhiều nhất {PHOTO_CAP}) hoặc toàn file (nhiều nhất {FILE_CAP})."
        ),
        handler=_send, min_mode="full", check_fn=_readiness,
        schema=_SCHEMA,
    )

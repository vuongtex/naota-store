"""zalo-extras, image reading module: the `zalo_read_images` tool.

Problem. A model on Naota could not see the photos people post in a Zalo group, for several reasons at once:

* A group photo arrives as message type `chat.photo`. The Zalo MCP only auto-downloads a few other types, so the
  photo itself is never fetched; the buffered message holds just a CDN link.
* `zalo_view_media` saves into the CLI's own media folder (outside the brain, where brain file tools will not go),
  tries to open a viewer window on the server, and replies with a bare path.
* Tool results reach the API engines as text only, so even a path inside the brain shows them nothing.
* The MCP buffer keeps two hours of messages, and only since its process started.

What the tool does.

1. Reads the recent messages of the chat straight from Zalo with `group history` of the naota-zalo CLI (the same
   CLI and session as the other Zalo tools, see `server/zalo_cli.py`). From naota-zalo 1.13.2 on, that covers a group
   from the moment Zalo was connected here and says when messages may be missing (`complete`); older releases ask an
   address Zalo has closed. A private chat has no such command, and the command can fail, so the MCP buffer is the
   fallback. The answer passes `complete` on, because "no photo found" and "could not see everything" differ.
2. Saves every chosen photo under `attachments/zalo/<thread>/` in the brain, where every engine can open it and the
   chat can embed it.
3. Asks ChatGPT on the owner's signed-in plan to look at the saved photos (`server/image_vision.py`), so engines
   without eyes still learn what they show. Claude Code and Codex may skip that and open the files themselves.

Level `safe`: files are written into the brain (and ChatGPT quota may be spent); nothing is sent to Zalo.
"""
from __future__ import annotations

import asyncio
import ipaddress
import json
import re
from pathlib import Path
from urllib.parse import urlparse
from datetime import datetime
from typing import Any, Optional

# Modules of NAOTA core (server/ is on sys.path when a plugin runs), then the HTTP client NAOTA itself depends on.
import image_gen
import image_vision
import zalo_cli
import httpx

TOOL_NAME = "zalo_read_images"

SCAN_DEFAULT = 30             # how many recent messages are searched for photos
SCAN_MAX = 100                # a longer `group history -n` is slow and is rarely what the caller meant
PHOTOS_DEFAULT = 4
PHOTOS_MAX = 8
BYTE_CAP = image_gen.MAX_REF_BYTES      # the size ChatGPT accepts, so any saved photo can also be described
FETCH_TIMEOUT = 60
REDIRECT_LIMIT = 3
HISTORY_WAIT = 60
# Zalo has been removing the web address behind `group history` (zca-js issues 356, 367, 374), so a 404 may be for good.
# One retry after a short pause still helps where it is only a blip, and costs little.
RETRY_PAUSE = 3
# How far back a read can go, in words for the owner.
LIMIT_SINCE = ("Naota chỉ đọc được tin nhóm từ lúc Zalo được kết nối ở đây. Tin gửi trước đó, và có khi cả tin gửi lúc "
               "kết nối bị ngắt, thì không có.")
LIMIT_SHORT = "Zalo trả về ít tin hơn số cần xem, và không nói còn tin nào nữa không."
LIMIT_BUFFER = "Lần này Naota chỉ có tin nhận trong khoảng 2 giờ gần nhất, lúc Zalo đang kết nối."
# Words that mark a history failure as passing. A timeout is not among them: the read already waited HISTORY_WAIT,
# and a second wait would double it.
_PASSING_FAILURE_WORDS = ("404", "econnreset", "socket hang up", "network", "took too long")

_SUFFIX_FOR_TYPE = {"image/jpeg": ".jpg", "image/jpg": ".jpg", "image/png": ".png",
                    "image/webp": ".webp", "image/gif": ".gif"}
_SUFFIX_IN_PATH = re.compile(r"\.(jpe?g|png|webp|gif)$", re.IGNORECASE)
_UNSAFE_CHARS = re.compile(r"[^0-9A-Za-z_-]")
_REDIRECT_CODES = frozenset({301, 302, 303, 307, 308})
_BLOCKED_HOST_ENDINGS = (".localhost", ".local", ".internal")
_SELF_LABEL = "(chính tài khoản này)"


def _clean_id(value: Any, width: int) -> str:
    return _UNSAFE_CHARS.sub("_", str(value or ""))[:width]


# ---- Turning raw messages into photo records (pure, no network) ------------------------------------------------

def _as_mapping(raw: Any) -> dict:
    """Attachment content as a dict. Text messages carry a plain string; some payloads wrap the object in JSON text."""
    if isinstance(raw, dict):
        return raw
    if not (isinstance(raw, str) and raw.strip().startswith("{")):
        return {}
    try:
        decoded = json.loads(raw)
    except ValueError:
        return {}
    return decoded if isinstance(decoded, dict) else {}


def looks_like_photo(kind: Any) -> bool:
    name = str(kind or "").lower()
    return "photo" in name or name in ("image", "chat.image")


def _first_link(source: dict, keys) -> str:
    for key in keys:
        link = str(source.get(key) or "").strip()
        if link.startswith("http"):
            return link
    return ""


def best_link(content: Any) -> str:
    """Full-size link first (`href` and friends), then the HD link packed in `params`, the thumbnail last."""
    body = _as_mapping(content)
    return (_first_link(body, ("href", "hdUrl", "normalUrl", "url"))
            or _first_link(_as_mapping(body.get("params")), ("hd", "rawUrl", "url"))
            or _first_link(body, ("thumb",)))


def _usable_caption(text: Any) -> str:
    """A caption, unless it is empty, a link or JSON; at most 500 characters."""
    text = str(text or "").strip()
    if not text or text.startswith(("{", "http")):
        return ""
    return text[:500]


def caption_of(content: Any) -> str:
    body = _as_mapping(content)
    for key in ("title", "description"):
        found = _usable_caption(body.get(key))
        if found:
            return found
    return ""


def to_millis(value: Any) -> int:
    """Zalo timestamps come in seconds or in milliseconds; always answer milliseconds (0 when unreadable)."""
    try:
        number = int(float(value))
    except (TypeError, ValueError):
        return 0
    return number if number > 10 ** 11 else number * 1000


def _message_list(answer: Any) -> list:
    items = answer.get("messages") if isinstance(answer, dict) else None
    return items if isinstance(items, list) else []


def _record(message_id, sender_id, sender_name, mine, at_ms, caption, link) -> dict:
    return {"message_id": str(message_id or ""), "sender_id": str(sender_id or ""),
            "sender_name": str(sender_name or ""), "is_self": bool(mine), "ts": at_ms,
            "caption": caption, "url": link}


def _oldest_first(records: list) -> list:
    return sorted(records, key=lambda rec: rec["ts"])


def history_photos(answer: Any) -> list:
    """Photo records from a `group history --json` answer, oldest first."""
    found = []
    for msg in _message_list(answer):
        if not isinstance(msg, dict) or not looks_like_photo(msg.get("msgType")):
            continue
        link = best_link(msg.get("content"))
        if link:
            found.append(_record(msg.get("msgId") or msg.get("cliMsgId"), msg.get("fromUid"), "",
                                 msg.get("isSelf"), to_millis(msg.get("timestamp")),
                                 caption_of(msg.get("content")), link))
    return _oldest_first(found)


def buffer_photos(answer: Any) -> list:
    """Photo records from the MCP's `zalo_get_messages` answer (messages carry `attachment.url`), oldest first."""
    found = []
    for msg in _message_list(answer):
        if not isinstance(msg, dict):
            continue
        extra = msg.get("attachment")
        extra = extra if isinstance(extra, dict) else {}
        if not (looks_like_photo(msg.get("type")) or looks_like_photo(extra.get("type"))):
            continue
        link = str(extra.get("url") or "").strip()
        if link.startswith("http"):
            found.append(_record(msg.get("id"), msg.get("senderId"), msg.get("senderName"), False,
                                 to_millis(msg.get("timestamp")), _usable_caption(extra.get("description")), link))
    return _oldest_first(found)


def choose(records: list, message_id: str, how_many: int) -> list:
    """The one named message, or else the newest `how_many` records, still in reading order."""
    if message_id:
        return [rec for rec in records if rec["message_id"] == message_id]
    if how_many <= 0:
        return []
    return records[-how_many:]


def link_is_safe(link: str) -> bool:
    """https to a host name only. The link comes out of a chat message, so local names and raw IPs are refused."""
    try:
        parts = urlparse(link)
    except ValueError:
        return False
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" or not host:
        return False
    if host == "localhost" or host.endswith(_BLOCKED_HOST_ENDINGS):
        return False
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return True
    return False                         # the Zalo CDN always uses names; a bare IP is not one of its photos


def suffix_for(link: str, content_type: str = "") -> str:
    media = str(content_type or "").split(";")[0].strip().lower()
    if media in _SUFFIX_FOR_TYPE:
        return _SUFFIX_FOR_TYPE[media]
    hit = _SUFFIX_IN_PATH.search(urlparse(link).path or "")
    if not hit:
        return ".jpg"
    ending = hit.group(1).lower()
    return ".jpg" if ending == "jpeg" else "." + ending


def target_folder(vault_root: Optional[str], thread_id: str):
    """`(brain root, attachments/zalo/<thread>/)`. Only safe characters of the thread id are kept, so it cannot climb out."""
    brain = image_gen._resolve_vault(vault_root)
    leaf = _clean_id(thread_id, 64) or "unknown"
    return brain, image_gen._attachments_dir(brain) / "zalo" / leaf


def _clock(at_ms: int) -> str:
    if not at_ms:
        return ""
    return datetime.fromtimestamp(at_ms / 1000).strftime("%Y-%m-%d %H:%M")


def _file_stem(rec: dict) -> str:
    moment = datetime.fromtimestamp((rec["ts"] or 0) / 1000).strftime("%Y%m%d-%H%M%S")
    return moment + "_" + (_clean_id(rec["message_id"], 40) or "anh")


def is_passing_failure(problem: Any) -> bool:
    """A history failure worth one more try (Zalo's 404, a network blip). "Not a group" and timeouts are not."""
    lowered = str(problem or "").lower()
    return any(word in lowered for word in _PASSING_FAILURE_WORDS)


# ---- Seams to the outside world (each one swapped out in tests) ------------------------------------------------

async def read_history(conn: dict, thread_id: str, count: int):
    """`(ok, answer, error)` of `group history` for this chat."""
    return await zalo_cli.run_cli(conn, ["group", "history"], [thread_id], ["-n", str(count)], timeout=HISTORY_WAIT)


async def read_buffer(conn: dict, thread_id: str, count: int):
    """`(ok, answer, error)` from what the MCP buffered for this chat (private chats, or when the CLI fails)."""
    try:
        import zalo_personal_channel as channel
        live = channel.ket_noi_theo_id(conn["id"])
        if not live:
            return False, None, "kết nối Zalo này đang tắt"
        request = {"threadId": thread_id, "since": 0, "limit": max(1, min(count, 100))}
        return True, await channel._goi(live, "zalo_get_messages", request), ""
    except Exception as exc:      # noqa: BLE001 - a failed fallback is reported to the caller, not raised
        return False, None, f"{type(exc).__name__}: {exc}"


def known_names(conn: dict, thread_id: str) -> dict:
    """uid -> name for people who wrote in this chat, from Naota's own inbox (local, instant)."""
    try:
        import conversations
        rows = conversations.group_speakers(f"zalo_personal:{conn['id']}", thread_id)
    except Exception:      # noqa: BLE001 - names are a bonus; the photos come back without them
        return {}
    return {str(row["uid"]): str(row["name"]) for row in rows if row.get("uid")}


def _http_client(**options):
    return httpx.AsyncClient(**options)


def _earlier_copy(folder: Path, stem: str) -> Optional[Path]:
    if not folder.is_dir():
        return None
    for item in folder.glob(stem + ".*"):
        if item.is_file() and item.stat().st_size > 0:
            return item
    return None


async def save_photo(link: str, folder: Path, stem: str):
    """Download one photo to `<folder>/<stem>.<suffix>`; `(path, "")` or `(None, reason)`.

    A copy already saved for the same message is reused. Redirects are followed by hand: each hop is checked
    BEFORE it is requested, because letting httpx follow them and checking the end only would already have hit
    whatever internal address a hop pointed to.
    """
    kept = _earlier_copy(folder, stem)
    if kept is not None:
        return kept, ""
    if not link_is_safe(link):
        return None, "link ảnh không phải link https của Zalo, nên không tải"
    body = bytearray()
    media = ""
    limits = httpx.Timeout(FETCH_TIMEOUT, connect=15)
    try:
        async with _http_client(timeout=limits, follow_redirects=False) as client:
            hops = 0
            while True:
                async with client.stream("GET", link) as reply:
                    if reply.status_code in _REDIRECT_CODES:
                        hops += 1
                        if hops > REDIRECT_LIMIT:
                            return None, "link ảnh bị chuyển hướng quá nhiều lần"
                        nxt = str(reply.url.join(reply.headers.get("location") or ""))
                        if not link_is_safe(nxt):
                            return None, "link ảnh chuyển hướng sang chỗ không phải Zalo, nên không tải"
                        link = nxt
                        continue
                    if reply.status_code != 200:
                        return None, f"Zalo trả mã HTTP {reply.status_code} (có thể link ảnh đã hết hạn)"
                    media = reply.headers.get("content-type") or ""
                    if media and not media.lower().startswith("image/"):
                        return None, f"link này không phải ảnh ({media.split(';')[0]})"
                    async for piece in reply.aiter_bytes():
                        body.extend(piece)
                        if len(body) > BYTE_CAP:
                            return None, f"ảnh nặng hơn {BYTE_CAP // (1024 * 1024)}MB, nên không tải"
                    break
    except Exception as exc:      # noqa: BLE001
        return None, f"tải ảnh bị lỗi: {type(exc).__name__}: {exc}"
    if not body:
        return None, "ảnh tải về bị rỗng"
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / (stem + suffix_for(link, media))
    dest.write_bytes(bytes(body))
    return dest, ""


# ---- Argument helpers ------------------------------------------------------------------------------------------

def _bounded(value: Any, fallback: int, low: int, high: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        number = fallback
    return min(max(number, low), high)


def _describe_wish(value: Any) -> Optional[bool]:
    """None when the caller did not say; otherwise whether ChatGPT should describe the photos."""
    if value is None or not str(value).strip():
        return None
    if value is True:
        return True
    return str(value).strip().lower() in ("1", "true", "yes", "co", "có")


# ---- The steps of one call -------------------------------------------------------------------------------------

def _reads_since_connected(answer: Any, problem: Any) -> bool:
    """True for naota-zalo 1.13.2 and later, which reads groups through the service Zalo still offers and fills the
    gaps from messages saved on this machine. Older releases ask an address Zalo has closed."""
    return (isinstance(answer, dict) and "complete" in answer) or "saved on this machine" in str(problem or "")


def _why_no_history(thread_id: str, problem: Any, buffer_note: str) -> str:
    """The ERROR text when neither Zalo nor this machine has a message to show. It must not read as "no photos"."""
    said = str(problem or "")
    opening = f"ERROR: chưa đọc được tin nào của cuộc chat {thread_id}, nên CHƯA BIẾT trong đó có ảnh hay không. "
    if _reads_since_connected(None, said):
        if "shows none" in said:
            cause = (LIMIT_SINCE + " Máy này cũng chưa lưu tin nào của cuộc chat đó. Có thể từ lúc kết nối tới giờ chưa "
                     "ai nhắn, hoặc thread_id chưa đúng. ")
        else:
            cause = ("Lần này Zalo không trả lời, có thể thử lại sau ít phút, nhưng chưa chắc được. Máy này cũng chưa "
                     "lưu tin nào của cuộc chat đó. " + LIMIT_SINCE + " ")
    elif "404" in said:
        cause = ("Zalo đã đóng đường đọc tin cũ của nhóm mà bản Zalo đang cài dùng, nên chạy lại cũng không được. Cập "
                 "nhật Naota lên bản mới để đọc được tin nhóm từ lúc kết nối. " + LIMIT_BUFFER + " ")
    elif is_passing_failure(said):
        cause = "Có thể do mạng, thử lại sau ít phút. " + LIMIT_BUFFER + " "
    else:
        cause = LIMIT_BUFFER + " "
    return (opening + cause + "Cần ảnh ngay thì nhờ gửi lại ảnh vào cuộc chat, hoặc mở ứng dụng Zalo rồi tải ảnh lên "
            f"khung chat này. Chi tiết: đọc lịch sử nhóm: {said}; bộ đệm MCP: {buffer_note}.")


async def _gather(conn, thread_id, message_id, count, how_many) -> dict:
    """Collect photo records: {records, source, scanned, complete, limit, no_link, history_ok, problem, stop}.
    `complete` is True only when nothing can be missing from the messages asked for; `stop` is an ERROR text."""
    ok, answer, problem = await read_history(conn, thread_id, count)
    if not ok and is_passing_failure(problem):
        await asyncio.sleep(RETRY_PAUSE)
        ok, answer, problem = await read_history(conn, thread_id, count)
    messages = _message_list(answer) if ok else []
    records = history_photos(answer) if ok else []
    photos = [msg for msg in messages if isinstance(msg, dict) and looks_like_photo(msg.get("msgType"))]
    answer = answer if isinstance(answer, dict) else {}
    from_file, limit = answer.get("source"), LIMIT_BUFFER
    if ok:
        limit = LIMIT_SINCE if _reads_since_connected(answer, "") else LIMIT_SHORT
        if "did not return" in str(answer.get("note") or ""):
            limit = "Lần này Zalo không trả lời, Naota chỉ dùng tin đã lưu trên máy này. " + limit
    got = {"records": records, "source": {"local": "saved", "both": "zalo+saved"}.get(from_file, "zalo"),
           "scanned": len(messages), "no_link": len(photos) - len(records), "history_ok": ok, "problem": problem,
           "stop": "", "limit": limit,
           # Releases before 1.13.2 do not say; fewer messages than asked for then means "cannot tell".
           "complete": bool(ok and answer.get("complete", len(messages) >= count))}
    found = choose(records, message_id, how_many)
    if ok and (found or (got["complete"] and not message_id)):
        return got

    buf_ok, buf_answer, buf_problem = await read_buffer(conn, thread_id, count)
    extra = buffer_photos(buf_answer) if buf_ok else []
    if extra:
        seen = {rec["message_id"] for rec in records}
        got["records"] = _oldest_first(records + [rec for rec in extra if rec["message_id"] not in seen])
        got["source"] = got["source"] + "+mcp" if ok else "mcp"
        if not ok:
            got.update(scanned=len(_message_list(buf_answer)), complete=False)
            # Whatever the CLI can do, these photos came from the two-hour buffer.
            got["limit"] = LIMIT_BUFFER
    elif not ok:
        got["stop"] = _why_no_history(thread_id, problem, buf_problem or "không có ảnh nào")
    return got


def _missing_note(got: dict) -> str:
    """What to tell the owner when photos may be missing; empty when the answer covers everything asked for."""
    parts = []
    if not got["complete"]:
        parts.append("CÓ THỂ THIẾU ẢNH, hãy nói rõ điều này với người dùng, đừng nói là đã xem hết. " + got["limit"])
    if got["no_link"]:
        parts.append(f"Có {got['no_link']} tin ảnh Naota biết là có nhưng không còn đường dẫn để tải.")
    return " ".join(parts)


def _labels(batch: list) -> list:
    out = []
    for item in batch:
        text = f"tin {item['message_id']}, {item['sender']}, {item['time']}"
        if item["caption"]:
            text += f", chú thích: {item['caption']}"
        out.append(text)
    return out


async def _add_descriptions(result: dict, images: list, question: str, brain) -> None:
    """Let ChatGPT look at the saved photos, a few per call, and put its words in `description`."""
    if not image_vision.connected():
        result["description_error"] = image_vision.not_connected_reason()
        return
    per_call = image_vision.MAX_IMAGES
    parts = []
    for start in range(0, len(images), per_call):
        batch = images[start:start + per_call]
        answer = await image_vision.describe_images([item["path"] for item in batch], question,
                                                    vault_root=str(brain), labels=_labels(batch))
        if not answer.get("ok"):
            result["description_error"] = answer.get("error") or "ChatGPT không xem được ảnh"
            break
        text = answer["text"]
        if len(images) > per_call:
            text = f"(Ảnh {start + 1} đến {start + len(batch)})\n" + text
        parts.append(text)
    if parts:
        result["description"] = "\n\n".join(parts)


async def _read_images(args, ctx):
    args = args or {}
    blocker = zalo_cli.check()
    if blocker:
        return "ERROR: " + blocker
    conn, reason = zalo_cli.pick_connection(zalo_cli.connections(), str(args.get("connection_id") or ""))
    if not conn:
        return "ERROR: " + reason
    thread_id = str(args.get("thread_id") or args.get("group_id") or "").strip()
    if not thread_id:
        return "ERROR: chưa có thread_id (id của nhóm). Tìm bằng zalo_search_threads hoặc zalo_list_threads."
    message_id = str(args.get("message_id") or "").strip()
    count = _bounded(args.get("count"), SCAN_DEFAULT, 1, SCAN_MAX)
    how_many = _bounded(args.get("max_images"), PHOTOS_DEFAULT, 1, PHOTOS_MAX)
    question = str(args.get("question") or "").strip()

    got = await _gather(conn, thread_id, message_id, count, how_many)
    if got["stop"]:
        return got["stop"]
    history_ok, history_problem, scanned = got["history_ok"], got["problem"], got["scanned"]
    missing = _missing_note(got)
    picked = choose(got["records"], message_id, how_many)
    if not picked:
        if message_id:
            return (f"ERROR: trong {scanned} tin Naota đọc được không có tin ảnh {message_id}. Thử tăng count (tối đa "
                    f"{SCAN_MAX}) hoặc xem lại message_id. {missing}").strip()
        return json.dumps({"ok": True, "thread_id": thread_id, "account": conn["label"], "source": got["source"],
                           "scanned": scanned, "complete": got["complete"], "images": [],
                           "note": f"Trong {scanned} tin gần nhất Naota đọc được không có ảnh nào tải được. {missing}".strip()},
                          ensure_ascii=False)

    names = known_names(conn, thread_id)
    brain, folder = target_folder(getattr(ctx, "vault_root", None), thread_id)
    images, failed = [], []
    for rec in picked:
        if rec["is_self"]:
            sender = _SELF_LABEL
        else:
            sender = rec["sender_name"] or names.get(rec["sender_id"]) or rec["sender_id"]
        saved, why = await save_photo(rec["url"], folder, _file_stem(rec))
        if saved is None:
            failed.append({"message_id": rec["message_id"], "sender": sender, "error": why})
            continue
        rel = saved.relative_to(brain).as_posix()
        when = _clock(rec["ts"])
        images.append({"message_id": rec["message_id"], "sender": sender, "sender_id": rec["sender_id"],
                       "time": when, "caption": rec["caption"], "path": rel,
                       "embed": f"![Ảnh Zalo {when}]({rel})"})

    result = {"ok": bool(images), "thread_id": thread_id, "account": conn["label"], "source": got["source"],
              "scanned": scanned, "complete": got["complete"], "images": images}
    if missing:
        result["missing"] = missing
    if not history_ok and is_passing_failure(history_problem):
        # Zalo refused the history for now and the photos came from the two-hour buffer alone, so older ones may be
        # missing; a loop should know. A private chat has no history at all, so nothing is said for it.
        result["history_error"] = (f"Đọc lịch sử nhóm từ Zalo bị lỗi ({history_problem}). Ảnh chỉ lấy từ bộ đệm MCP "
                                   "trong 2 giờ gần nhất, có thể thiếu ảnh cũ hơn. Chạy lại chưa chắc lấy đủ.")
    if failed:
        result["failed"] = failed
    if not images:
        result["error"] = "không tải được ảnh nào"
        return "ERROR: " + json.dumps(result, ensure_ascii=False)

    wish = _describe_wish(args.get("describe"))
    if wish is None:
        wish = image_vision.connected()
    if wish:
        await _add_descriptions(result, images, question, brain)
    result["note"] = ("Ảnh đã nằm trong brain. Engine tự xem được ảnh (Claude Code, Codex) thì mở file ở 'path'. "
                      "Engine không tự xem được thì dùng 'description' (ChatGPT đã nhìn ảnh thật) hoặc gọi "
                      "naota_describe_image. Muốn người dùng thấy ảnh thì chèn nguyên chuỗi 'embed' vào câu trả lời.")
    return json.dumps(result, ensure_ascii=False)


_SCHEMA = {
    "type": "object",
    "properties": {
        "thread_id": {"type": "string", "description": "id nhóm Zalo, lấy từ zalo_search_threads hoặc zalo_list_threads"},
        "message_id": {"type": "string", "description": "id của đúng một tin ảnh (không bắt buộc)"},
        "count": {"type": "integer", "description": "quét bao nhiêu tin gần nhất để tìm ảnh, mặc định 30, tối đa 100"},
        "max_images": {"type": "integer", "description": "lấy bao nhiêu ảnh mới nhất, mặc định 4, tối đa 8"},
        "question": {"type": "string", "description": "muốn biết gì trong ảnh, ví dụ 'tổng tiền trên hoá đơn'"},
        "describe": {"type": "boolean",
                     "description": "nhờ ChatGPT tả ảnh (mặc định là có, khi đã đăng nhập ChatGPT)"},
        "connection_id": {"type": "string",
                          "description": "id kết nối Zalo, chỉ cần khi đã nối từ hai tài khoản trở lên"},
    },
    "required": ["thread_id"],
}


def register(ctx):
    ctx.register_tool(
        name=TOOL_NAME,
        description=(
            "ĐỌC ẢNH mà người khác gửi trong một NHÓM Zalo, tính từ lúc Zalo được kết nối ở đây (chat riêng cũng được, "
            "nhưng chỉ có ảnh trong 2 giờ gần nhất). Kết quả có complete=false là có thể thiếu ảnh: phải nói phần "
            "'missing' cho người dùng, không được nói đã xem hết. Ảnh được tải vào brain (attachments/zalo/), tool trả đường dẫn, người gửi, giờ gửi, chú thích, và "
            "lời tả nội dung do ChatGPT nhìn ảnh thật (chép đúng chữ và số trong ảnh). Dùng tool này thay cho "
            "zalo_view_media: tool kia chỉ mở ảnh trên máy chủ, bạn không thấy gì. Tham số: thread_id (id nhóm, từ "
            "zalo_search_threads), message_id (không bắt buộc, một tin ảnh cụ thể), count (quét bao nhiêu tin gần "
            "nhất, mặc định 30, tối đa 100), max_images (mặc định 4, tối đa 8), question (cần tìm gì trong ảnh), "
            "describe (false là chỉ tải về, không nhờ ChatGPT tả; engine tự xem được ảnh có thể đặt false rồi mở file)."
        ),
        handler=_read_images, min_mode="safe", check_fn=zalo_cli.check,
        schema=_SCHEMA,
    )

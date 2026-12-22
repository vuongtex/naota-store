"""Customer book (CRM) for NAOTA, built on the multi-channel customer inbox.

NAOTA core already collects every customer message (Telegram bots, Zalo bots, watched personal
Zalo) into one store: customer -> conversation -> message. This plugin only *reads and annotates*
that store. It goes through the public helpers of the core module `conversations` and never runs
SQL of its own, because the tables belong to the core: when the core changes its schema the helpers
follow, while a query copied in here would silently return the wrong rows.

Tools offered (all prefixed `crm_` so they never clash with built-in tools):

    readonly  crm_khach_hang, crm_ho_so_khach, crm_hoi_thoai, crm_tim_tin,
              crm_cho_tra_loi, crm_thong_ke
    safe      crm_gan_tag   (writes tags/note into the core customer table)
              crm_xuat_csv  (writes one CSV file under <brain>/exports/)

Nothing here sends a message or opens a network connection. Replying to a customer stays the job
of the channel tools (zalo_send_message, the Telegram bot, ...).

Plugin contract followed here: `register(ctx)` is the only entry point, every handler takes
`(args, ctx)` and returns a string, and bad input comes back as a string starting with `ERROR:`
instead of an exception, so the model can read it and retry with better arguments.
"""
from __future__ import annotations

import copy
import csv
import io
import json
import re
import time
from datetime import datetime
from pathlib import Path

OUTPUT_CHAR_CAP = 40_000   # longer answers are cut; past this the model gains nothing
ROW_CAP = 500              # upper bound for any `limit` style argument
CSV_ROW_CAP = 5000
CSV_COLUMNS = ("id", "ten", "kenh", "tai_khoan", "id_tren_kenh", "tags",
               "ghi_chu", "so_tin", "lan_dau", "lan_cuoi")

_NEED_UPDATE = "Hãy cập nhật Naota lên bản mới rồi thử lại."
_NO_STORE = "ERROR: Naota này chưa có hộp thư khách (cần NAOTA 1.0.0 trở lên). " + _NEED_UPDATE
_NO_CRM_LAYER = ("ERROR: hộp thư khách của Naota này còn thiếu phần CRM (cần NAOTA 1.0.0 trở lên). "
                 + _NEED_UPDATE)


# ------------------------------------------------------------------
# Access to the core store
# ------------------------------------------------------------------
def _store():
    """Return (module, None) when the core CRM layer is present, else (None, error text)."""
    try:
        import conversations as store
    except Exception:
        return None, _NO_STORE
    if not hasattr(store, "danh_sach_khach"):
        return None, _NO_CRM_LAYER
    return store, None


def _readiness():
    """check_fn for the hub: None when ready, else the reason without the ERROR prefix."""
    _, problem = _store()
    if not problem:
        return None
    return problem.split(":", 1)[1].strip()


# ------------------------------------------------------------------
# Small value helpers
# ------------------------------------------------------------------
def _clock(stamp):
    """Unix time -> 'YYYY-MM-DD HH:MM' in local time; '' when empty or unreadable."""
    if not stamp:
        return ""
    try:
        return datetime.fromtimestamp(float(stamp)).strftime("%Y-%m-%d %H:%M")
    except Exception:
        return ""


def _whole(raw, default, low=1, high=ROW_CAP):
    """Read an integer argument. Missing -> default (clamped); unreadable -> default as is."""
    if raw in (None, ""):
        value = default
    else:
        try:
            value = int(raw)
        except (TypeError, ValueError):
            return default
    return min(max(value, low), high)


def _text(args, key, lower=False):
    value = str(args.get(key) or "").strip()
    return value.lower() if lower else value


def _reply(payload):
    """Serialise for the model, cutting very long output with a hint to narrow the query."""
    body = json.dumps(payload, ensure_ascii=False, indent=1)
    if len(body) <= OUTPUT_CHAR_CAP:
        return body
    return body[:OUTPUT_CHAR_CAP] + "\n... (kết quả quá dài nên đã bị cắt bớt; hãy lọc hẹp hơn hoặc hạ limit)"


def _word_list(raw):
    """Accept a list or a comma separated string; return trimmed, non-empty labels."""
    items = raw if isinstance(raw, list) else str(raw or "").split(",")
    labels = []
    for item in items:
        label = str(item).strip()
        if label:
            labels.append(label)
    return labels


# ------------------------------------------------------------------
# Shapes returned to the model (keys are part of the tool contract)
# ------------------------------------------------------------------
def _person(row):
    return {
        "id": row["id"],
        "ten": row.get("name") or "(chưa rõ tên)",
        "kenh": row.get("channel_label") or row.get("channel"),
        "tai_khoan": row.get("account_name") or "",
        "id_tren_kenh": row.get("external_user_id"),
        "tags": row.get("tags") or [],
        "ghi_chu": row.get("note") or "",
        "so_tin": row.get("so_tin") or 0,
        "lan_dau": _clock(row.get("first_seen_at")),
        "lan_cuoi": _clock(row.get("last_seen_at")),
    }


def _thread(row):
    title = row.get("title") or row.get("customer_name") or row.get("external_chat_id")
    return {
        "id": row["id"],
        "ten": title,
        "kenh": row.get("channel_label") or row.get("channel"),
        "bot_id": row.get("bot_id") or "",
        "loai": "nhóm" if row.get("chat_type") == "group" else "riêng",
        "che_do": row.get("mode"),
        "khach_id": row.get("customer_id"),
        "tin_cuoi": row.get("last_message") or "",
        "nguoi_noi_cuoi": row.get("last_sender_type") or "",
        "luc": _clock(row.get("last_message_at")),
        "chua_doc": row.get("unread_count") or 0,
        "so_tin": row.get("message_count") or 0,
        "tags": row.get("customer_tags") or [],
    }


def _message(row):
    shaped = {
        "id": row["id"],
        "ai": row.get("sender_type"),
        "ten": row.get("sender_name") or "",
        "luc": _clock(row.get("created_at")),
        "loai": row.get("message_type"),
        "text": row.get("text") or "",
    }
    extra = row.get("metadata") or {}
    if extra.get("file"):
        shaped["file"] = extra["file"]
    attached = extra.get("attachment")
    if isinstance(attached, dict) and attached.get("url"):
        shaped["url"] = attached["url"]
    return shaped


def _hit(row):
    return {
        "hoi_thoai_id": row["conversation_id"],
        "khach": row.get("customer_name") or row.get("title") or row.get("external_chat_id"),
        "kenh": row.get("channel"),
        "ai": row.get("sender_type"),
        "luc": _clock(row.get("created_at")),
        "text": row.get("text") or "",
    }


def _customer_filter(args, limit):
    """Keyword arguments for store.danh_sach_khach shared by the list and the CSV export."""
    return {
        "channel": _text(args, "kenh", lower=True),
        "tag": _text(args, "tag"),
        "q": _text(args, "q"),
        "days": _whole(args.get("ngay"), 0, 0, 3650),
        "limit": limit,
    }


def _as_id(raw, field):
    try:
        return int(raw), None
    except (TypeError, ValueError):
        return None, f"ERROR: '{field}' phải là một con số."


# ------------------------------------------------------------------
# Read-only tools
# ------------------------------------------------------------------
def list_customers(args, ctx):
    store, problem = _store()
    if problem:
        return problem
    args = args or {}
    rows = store.danh_sach_khach(**_customer_filter(args, _whole(args.get("limit"), 50)))
    return _reply({"so_khach": len(rows), "khach": [_person(r) for r in rows]})


def customer_profile(args, ctx):
    store, problem = _store()
    if problem:
        return problem
    args = args or {}
    wanted = args.get("khach_id")
    if not wanted:
        needle = _text(args, "q")
        if not needle:
            return "ERROR: hãy đưa 'khach_id', hoặc 'q' (tên, username hay id trên kênh) để tìm khách."
        matches = store.danh_sach_khach(q=needle, limit=10)
        if not matches:
            return f"Chưa tìm thấy khách nào khớp với '{needle}'."
        if len(matches) > 1:
            return _reply({
                "nhieu_ket_qua": True,
                "goi_y": "Có nhiều khách trùng. Hỏi người dùng chọn ai, rồi gọi lại kèm khach_id.",
                "khach": [_person(r) for r in matches],
            })
        wanted = matches[0]["id"]
    person_id, problem = _as_id(wanted, "khach_id")
    if problem:
        return problem
    person = store.khach(person_id)
    if not person:
        return f"ERROR: không tìm thấy khách có id {person_id}."
    per_thread = _whole(args.get("so_tin"), 30, 1, 200)
    threads = []
    for row in store.hoi_thoai_cua_khach(person_id):
        shaped = _thread(row)
        shaped["tin_gan_nhat"] = [_message(m) for m in store.tin_nhan(row["id"], limit=per_thread)]
        threads.append(shaped)
    return _reply({"khach": _person(person), "hoi_thoai": threads})


def conversations(args, ctx):
    store, problem = _store()
    if problem:
        return problem
    args = args or {}
    if args.get("hoi_thoai_id"):
        thread_id, problem = _as_id(args["hoi_thoai_id"], "hoi_thoai_id")
        if problem:
            return problem
        detail = store.chi_tiet(thread_id)
        if not detail:
            return f"ERROR: không tìm thấy hội thoại có id {thread_id}."
        messages = store.tin_nhan(thread_id, limit=_whole(args.get("limit"), 60, 1, 500))
        return _reply({"hoi_thoai": _thread(detail), "tin": [_message(m) for m in messages]})
    rows = store.danh_sach(
        channel=_text(args, "kenh", lower=True),
        bot_id=_text(args, "bot_id"),
        q=_text(args, "q"),
        limit=_whole(args.get("limit"), 30),
    )
    if args.get("chua_doc"):
        rows = [r for r in rows if (r.get("unread_count") or 0) > 0]
    return _reply({"so_hoi_thoai": len(rows), "hoi_thoai": [_thread(r) for r in rows]})


def search_messages(args, ctx):
    store, problem = _store()
    if problem:
        return problem
    args = args or {}
    needle = _text(args, "q")
    if not needle:
        return "ERROR: cần 'q', tức là chữ muốn tìm trong tin nhắn."
    rows = store.tim_tin(needle, channel=_text(args, "kenh", lower=True),
                         limit=_whole(args.get("limit"), 40))
    return _reply({"so_tin": len(rows), "tin": [_hit(r) for r in rows]})


_PERSONAL_ZALO_CAVEAT = ("Ở Zalo cá nhân, câu chủ shop tự trả lời trên điện thoại có khi không được ghi lại, "
                         "nên khách trong danh sách này có thể đã được trả lời. Xem lại trước khi nhắn thêm.")


def waiting_for_reply(args, ctx):
    store, problem = _store()
    if problem:
        return problem
    args = args or {}
    raw_hours = args.get("gio")
    try:
        hours = float(2 if raw_hours in (None, "") else raw_hours)
    except (TypeError, ValueError):
        return "ERROR: 'gio' phải là số giờ, ví dụ 2 hoặc 1.5."
    now = time.time()
    waiting = []
    for row in store.cho_tra_loi(max(0.0, hours), _whole(args.get("limit"), 50)):
        shaped = _thread(row)
        try:
            last = float(row.get("last_message_at") or now)
            shaped["cho_da_gio"] = round((now - last) / 3600, 1)
        except Exception:
            shaped["cho_da_gio"] = None
        waiting.append(shaped)
    return _reply({"nguong_gio": hours, "so_hoi_thoai": len(waiting),
                   "luu_y": _PERSONAL_ZALO_CAVEAT, "hoi_thoai": waiting})


def statistics(args, ctx):
    store, problem = _store()
    if problem:
        return problem
    args = args or {}
    days = _whole(args.get("ngay"), 7, 1, 365)
    channel = _text(args, "kenh", lower=True)
    totals = store.thong_ke(bot_id=_text(args, "bot_id"), channel=channel)
    people = store.thong_ke_khach(days, channel=channel)
    return _reply({
        "hoi_thoai": totals,
        "khach": people["khach"],
        "so_ngay": days,
        "khach_moi_theo_ngay": people["khach_moi_theo_ngay"],
        "tag": people["theo_tag"],
        "cho_tra_loi": people["cho_tra_loi"],
    })


# ------------------------------------------------------------------
# Light write tools (safe level)
# ------------------------------------------------------------------
def tag_customer(args, ctx):
    store, problem = _store()
    if problem:
        return problem
    args = args or {}
    try:
        person_id = int(args.get("khach_id"))
    except (TypeError, ValueError):
        return ("ERROR: cần 'khach_id' là một con số. Dùng crm_khach_hang hoặc crm_ho_so_khach "
                "để lấy id trước.")
    person = store.khach(person_id)
    if not person:
        return f"ERROR: không tìm thấy khách có id {person_id}."

    # Order of edits: a full replacement first (`tags`), then additions, then removals.
    labels = _word_list(args["tags"]) if args.get("tags") is not None else list(person.get("tags") or [])
    for label in _word_list(args.get("them")):
        if label not in labels:
            labels.append(label)
    dropped = set(_word_list(args.get("bo")))
    store.dat_tag_khach(person_id, [label for label in labels if label not in dropped])
    if args.get("ghi_chu") is not None:
        store.dat_ghi_chu_khach(person_id, str(args.get("ghi_chu") or ""))
    return _reply({"ok": True, "khach": _person(store.khach(person_id))})


_FORMULA_START = re.compile(r"\s*[=+\-@]")
_PHONE = re.compile(r"\+\d{6,15}")


def _cell(value):
    """A value Excel shows as text. Names and tags come from customers, and a spreadsheet runs a
    cell that starts with = + - or @ as a formula; a leading apostrophe stops that. A plain
    +84... phone number is left alone so it can still be copied."""
    if isinstance(value, str) and _FORMULA_START.match(value) and not _PHONE.fullmatch(value):
        return "'" + value
    return value


def export_csv(args, ctx):
    store, problem = _store()
    if problem:
        return problem
    args = args or {}
    brain = getattr(ctx, "vault_root", None)
    if not brain:
        return "ERROR: chưa rõ brain nào đang mở, nên chưa biết lưu file CSV vào đâu."
    rows = store.danh_sach_khach(**_customer_filter(args, CSV_ROW_CAP))

    sheet = io.StringIO()
    writer = csv.writer(sheet)
    writer.writerow(CSV_COLUMNS)
    for row in rows:
        shaped = _person(row)
        shaped["tags"] = ", ".join(shaped["tags"])
        writer.writerow([_cell(shaped[col]) for col in CSV_COLUMNS])

    folder = Path(brain) / "exports"
    folder.mkdir(parents=True, exist_ok=True)
    name = "khach-hang-" + datetime.now().strftime("%Y-%m-%d-%H%M") + ".csv"
    # A UTF-8 byte order mark makes Excel show Vietnamese letters correctly.
    # The csv module already ends rows with CRLF; writing bytes keeps Windows from doubling it.
    (folder / name).write_bytes(("\ufeff" + sheet.getvalue()).encode("utf-8"))
    return _reply({
        "ok": True,
        "so_khach": len(rows),
        "file": f"exports/{name}",
        "goi_y": f"Đưa link [{name}](exports/{name}) vào câu trả lời để người dùng bấm tải về.",
    })


# ------------------------------------------------------------------
# Registration
# ------------------------------------------------------------------
_CHANNEL = {"type": "string",
            "description": "Kênh cần lọc: telegram, zalo (bot Zalo) hoặc zalo_personal (Zalo cá nhân). Bỏ trống là lấy mọi kênh."}
_LIMIT = {"type": "integer", "description": "Lấy tối đa bao nhiêu dòng."}
_STR = {"type": "string"}
_INT = {"type": "integer"}
_STR_LIST = {"type": "array", "items": {"type": "string"}}

# (name, level, emoji, handler, description, properties, required)
_TOOLS = (
    ("crm_khach_hang", "readonly", "👥", list_customers,
     "CRM: liệt kê khách đã nhắn tới qua Telegram, Zalo Bot, Zalo cá nhân, ai mới nhắn gần đây đứng trước. "
     "Lọc được theo kênh, tag, chữ (tên, username, ghi chú) hay số ngày gần nhất. Mỗi khách có id để dùng ở tool khác.",
     {"kenh": _CHANNEL,
      "tag": {"type": "string", "description": "Chỉ lấy khách mang đúng tag này (khớp trọn chữ)."},
      "q": {"type": "string", "description": "Chữ cần tìm trong tên, username, id trên kênh hoặc ghi chú."},
      "ngay": {"type": "integer", "description": "Chỉ lấy khách có nhắn trong N ngày vừa qua."},
      "limit": _LIMIT},
     ()),
    ("crm_ho_so_khach", "readonly", "🪪", customer_profile,
     "CRM: xem hồ sơ của MỘT khách gồm thông tin, tag, ghi chú và mọi cuộc hội thoại kèm các tin mới nhất. "
     "Đưa khach_id, hoặc q (tên) để tìm; nếu nhiều người trùng tên thì tool trả danh sách để hỏi lại.",
     {"khach_id": _INT,
      "q": {"type": "string", "description": "Tên hoặc username của khách khi chưa có id."},
      "so_tin": {"type": "integer", "description": "Lấy bao nhiêu tin mới nhất ở mỗi hội thoại (mặc định 30)."}},
     ()),
    ("crm_hoi_thoai", "readonly", "💬", conversations,
     "CRM: liệt kê hội thoại với khách ở mọi kênh, hoặc đọc hết tin của MỘT hội thoại khi có hoi_thoai_id. "
     "Lọc được theo kênh, bot, chưa đọc và chữ.",
     {"hoi_thoai_id": {"type": "integer", "description": "Id hội thoại cần đọc tin."},
      "kenh": _CHANNEL,
      "bot_id": {"type": "string", "description": "Chỉ lấy hội thoại do chatbot này lo."},
      "chua_doc": {"type": "boolean"}, "q": _STR, "limit": _LIMIT},
     ()),
    ("crm_tim_tin", "readonly", "🔎", search_messages,
     "CRM: tìm một chữ trong MỌI tin nhắn của khách và của bot (ví dụ tên hàng, 'hoàn tiền', số điện thoại). "
     "Trả về hội thoại có tin đó.",
     {"q": _STR, "kenh": _CHANNEL, "limit": _LIMIT},
     ("q",)),
    ("crm_cho_tra_loi", "readonly", "⏰", waiting_for_reply,
     "CRM: các hội thoại mà khách nói câu CUỐI và đã quá N giờ chưa ai đáp (mặc định 2 giờ). "
     "Dùng để tìm khách bị sót trước khi nhắn hỏi thăm.",
     {"gio": {"type": "number"}, "limit": _LIMIT},
     ()),
    ("crm_thong_ke", "readonly", "📊", statistics,
     "CRM: số liệu tổng hợp: tổng hội thoại, hôm nay, chưa đọc, chờ trả lời, số khách, tin của AI và của khách, "
     "chia theo kênh, khách mới từng ngày trong N ngày, số khách mỗi tag.",
     {"ngay": _INT, "kenh": _CHANNEL, "bot_id": _STR},
     ()),
    ("crm_gan_tag", "safe", "🏷️", tag_customer,
     "CRM: thêm hoặc bớt tag và ghi chú cho một khách (ví dụ 'VIP', 'Quan tâm', 'Đã mua'). 'them' và 'bo' sửa từng "
     "phần; 'tags' thay cả danh sách; 'ghi_chu' thay ghi chú cũ. Chỉ lưu trong sổ khách của Naota, không gửi gì cho khách.",
     {"khach_id": _INT, "them": _STR_LIST, "bo": _STR_LIST, "tags": _STR_LIST, "ghi_chu": _STR},
     ("khach_id",)),
    ("crm_xuat_csv", "safe", "📤", export_csv,
     "CRM: xuất danh sách khách (lọc giống crm_khach_hang) ra một file CSV trong thư mục exports/ của brain, "
     "mở được bằng Excel. Trả về đường dẫn để chèn vào câu trả lời.",
     {"kenh": _CHANNEL, "tag": _STR, "q": _STR, "ngay": _INT},
     ()),
)


def register(ctx):
    # Each tool gets its own copy of the schema so nothing downstream can edit a shared dict.
    for name, level, emoji, handler, description, props, required in _TOOLS:
        ctx.register_tool(
            name=name,
            description=description,
            handler=handler,
            min_mode=level,
            emoji=emoji,
            schema={"type": "object", "properties": copy.deepcopy(props), "required": list(required)},
            check_fn=_readiness,
        )

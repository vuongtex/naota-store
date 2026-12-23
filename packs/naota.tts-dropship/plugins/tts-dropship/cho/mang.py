"""Shared ground: seams back to plugin.py, strict value readers, and the reply envelope."""

import json
import math
import re

REPLY_LIMIT = 40000


class Stop(Exception):
    """A plain sentence for the person. Raised only while it is certain that nothing changed
    on the marketplace because of the current step."""


class Seams:
    """A window on plugin.py's globals. The clock and a few functions are looked up there at the
    moment of use, so replacing one on the module really takes effect."""

    def __init__(self):
        self._names = {}
        self.data_dir = None

    def attach(self, names):
        self._names = names

    def get(self, name):
        return self._names[name]

    def now(self):
        return float(self._names["time"].time())

    def ticks(self):
        return float(self._names["time"].monotonic())

    def nap(self, seconds):
        self._names["time"].sleep(seconds)


san = Seams()


# --- reading what the model sent -------------------------------------------------------------
_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")


def text(value):
    return "" if value is None or isinstance(value, (dict, list, bool)) else str(value).strip()


def identifier(value, label):
    """An id that may be placed inside an address. Everything else could point somewhere else."""
    found = text(value)
    if not found:
        raise Stop(f"Thiếu {label}.")
    if not _ID.fullmatch(found):
        raise Stop(f"{label} không đúng dạng. Mã chỉ gồm chữ không dấu, số, dấu - và dấu _. Chưa gửi gì lên sàn.")
    return found


def whole(value):
    """A whole number, or None. True, 1.5 and "hai" are not numbers here."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if math.isfinite(value) and value == int(value) else None
    if isinstance(value, str) and re.fullmatch(r"-?[0-9]{1,12}", value.strip()):
        return int(value)
    return None


def money(value):
    """An amount in dong, or None. Text must be bare digits: "199.000" could mean 199."""
    if isinstance(value, str):
        value = value.strip()
        return int(value) if re.fullmatch(r"[0-9]{1,15}", value) else None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return int(value) if value == int(value) else value


def dong(amount):
    return f"{amount:,.0f}" if amount == int(amount) else f"{amount:,.2f}"


def _from_json_text(value, label):
    if not isinstance(value, str):
        return value
    if not value.strip():
        return None
    try:
        return json.loads(value)
    except ValueError:
        raise Stop(f"{label} không đọc được. Hãy gửi dạng JSON đúng.") from None


def mapping(args, key):
    value = _from_json_text(args.get(key), key)
    if value is not None and not isinstance(value, dict):
        raise Stop(f"{key} phải là một nhóm trường có tên, ví dụ {{\"ten\": \"...\"}}.")
    return value or None


def listing(args, key):
    value = _from_json_text(args.get(key), key)
    if value is not None and not isinstance(value, list):
        raise Stop(f"{key} phải là một danh sách.")
    return value or None


def yes_no(args, key):
    value = args.get(key)
    if value is None or isinstance(value, bool):
        return bool(value)
    raise Stop(f"{key} phải là true hoặc false, không phải chữ hay số. Chưa gửi gì lên sàn.")


def said_yes(args, key):
    """The JSON value true and nothing that merely looks like it."""
    return args.get(key) is True


def choice(args, key, allowed, default):
    value = text(args.get(key)) or default
    if value not in allowed:
        raise Stop(f"{key} chỉ nhận một trong các giá trị: {', '.join(allowed)}.")
    return value


def page_number(args, key, default, top=None, low=1):
    value = args.get(key)
    if value is None or value == "":
        return default
    number = whole(value)
    if number is None:
        raise Stop(f"{key} phải là số nguyên.")
    return max(low, min(number, top) if top else number)


# --- looking into answers whose nesting may change -------------------------------------------
def inside(data, key):
    """`data[key]`, or `data["data"][key]`: some answers come in one more wrapper."""
    for layer in (data, data.get("data") if isinstance(data, dict) else None):
        if isinstance(layer, dict) and layer.get(key) is not None:
            return layer[key]
    return None


def anywhere(data, key, depth=4):
    """First value named `key`, nearest level first. Lists are not entered."""
    level = [data]
    for _ in range(depth):
        for item in level:
            if isinstance(item, dict) and key in item:
                return item[key]
        level = [v for item in level if isinstance(item, dict) for v in item.values()]
    return None


# --- the reply ---------------------------------------------------------------------------------
class TooLong(Exception):
    pass


def _shorten(value, rows, chars, counter):
    if isinstance(value, dict):
        return {k: _shorten(v, rows, chars, counter) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        counter[0] += max(0, len(value) - rows)
        return [_shorten(v, rows, chars, counter) for v in value[:rows]]
    if isinstance(value, str) and len(value) > chars:
        counter[1] += 1
        return value[:chars] + "..."
    return value


def envelope(data, ok=True, note="", warnings=(), whole_only=False):
    """The JSON text of a reply. Too long: shorten inside the data, never the text itself."""

    def build(payload, extra=()):
        out = {"ok": ok, "data": payload}
        if note:
            out["ghi_chu"] = note
        said = [w for w in (*extra, *warnings) if w]
        if said:
            out["canh_bao"] = " ".join(said)
        return json.dumps(out, ensure_ascii=False, default=str)

    raw = build(data)
    if len(raw) <= REPLY_LIMIT:
        return raw
    if whole_only:
        raise TooLong
    for rows, chars in ((150, 3000), (60, 1200), (30, 600), (15, 300), (8, 160), (3, 80)):
        counter = [0, 0]
        smaller = _shorten(data, rows, chars, counter)
        raw = build(smaller, (f"Kết quả quá dài nên đã được rút gọn: bớt {counter[0]} mục trong danh sách và cắt "
                              f"{counter[1]} đoạn chữ. Muốn xem đủ thì hỏi hẹp lại hoặc xem từng trang.",))
        if len(raw) <= REPLY_LIMIT:
            return raw
    return build(None, ("Kết quả quá dài, không hiện được. Hãy hỏi hẹp lại.",))

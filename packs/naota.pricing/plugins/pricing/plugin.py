"""Selling price from unit cost: the sample tool pack of NAOTA.

Standard library only, read-only, no network. It doubles as the smallest complete example of a
pack plugin, so the conventions are spelled out:

* `register(ctx)` is the whole interface; the handler takes `(args, ctx)` and returns a string.
* Bad input is answered with a string that starts with `ERROR:` rather than an exception. The model
  can read that sentence and fix its arguments on the next turn; a traceback only tells it "broken".
* The tool name carries a prefix. This pack belongs to NAOTA itself, hence `naota_`; a third-party
  pack should pick its own prefix so it never collides with a built-in tool.

Rounding happens on the VAT-inclusive price
-------------------------------------------
The shopper only ever sees the final sticker price, so that is the number worth making tidy.
Rounding the pre-tax price and then adding VAT yields stickers like 341.000 that nobody prints.
Because the rounding is applied last, the margin drifts a little from the one requested, and the
tool reports the margin the rounded price ACTUALLY gives rather than echoing the input back.
"""
from __future__ import annotations

import json
import math
import re

TOOL_NAME = "naota_tinh_gia_ban"
DEFAULT_MARGIN = 30.0   # percent of the selling price
DEFAULT_VAT = 0.0       # percent
DEFAULT_STEP = 1000.0   # round up to a multiple of this; 0 turns rounding off


class _BadInput(Exception):
    """Raised internally and turned into an `ERROR:` string at the handler boundary."""


_MONEY = ("gia_von", "lam_tron")
_UNIT = re.compile(r"\s*(đồng|vnđ|vnd|đ|₫|%)$", re.IGNORECASE)
_ONE_MARK = re.compile(r"(\d+)([.,])(\d+)")
_GROUPED = re.compile(r"[1-9]\d{0,2}(?:([., ])\d{3})(?:\1\d{3})*(?:([.,])(\d+))?")


def read_number(text, money):
    """(value, ambiguous) for a number typed as text; ValueError when it cannot be read.

    The marks decide, not one fixed rule: "1500.50" and "1.500,50" can only be read one way. Three
    digits after a single mark ("1.500", "1,500") could be either. An amount in dong has no
    fraction, so for money both mean one thousand five hundred. For a percentage the Vietnamese
    writing applies: a dot groups thousands, a comma starts the decimals.
    """
    body = _UNIT.sub("", text.strip()).replace("\u00a0", " ")
    sign = -1 if body.startswith("-") else 1
    body = body.lstrip("+-") if body[:1] in "+-" else body
    if body.isascii() and body.isdigit():
        return sign * float(body), False
    single = _ONE_MARK.fullmatch(body)
    if single:
        whole, mark, rest = single.groups()
        could_group = len(rest) == 3 and len(whole) <= 3 and whole[0] != "0"
        if could_group and (money or mark == "."):
            return sign * float(whole + rest), True
        return sign * float(f"{whole}.{rest}"), could_group
    grouped = _GROUPED.fullmatch(body)
    if grouped and grouped.group(1) != grouped.group(2):
        whole = body[:grouped.start(2)] if grouped.group(2) else body
        digits = re.sub(r"[., ]", "", whole)
        return sign * float(f"{digits}.{grouped.group(3) or 0}"), False
    raise ValueError(text)


def _number(args, key, default=None, understood=None):
    """args[key] as a finite float; empty or missing gives `default`. An ambiguous text adds the
    number it was read as to `understood`, so the owner can see and correct it."""
    raw = args.get(key)
    if raw is None or raw == "":
        return default
    try:
        if isinstance(raw, str):
            value, ambiguous = read_number(raw, key in _MONEY)
            if ambiguous and understood is not None:
                understood[key] = f"'{raw.strip()}' được hiểu là {_show(value)}"
        elif isinstance(raw, bool):
            raise ValueError(raw)
        else:
            value = float(raw)
        if not math.isfinite(value):
            raise ValueError(raw)
    except (TypeError, ValueError, OverflowError):
        raise _BadInput(f"ERROR: không đọc được '{key}' = {str(raw)[:40]!r}. Hãy ghi số rõ ràng, ví dụ "
                        "1500000 hoặc 1.500.000, phần lẻ ghi 12,5.") from None
    return value


def _show(value):
    """A number the Vietnamese way: 1500.5 -> 1.500,5."""
    text = f"{value:,.2f}".rstrip("0").rstrip(".")
    return text.translate(str.maketrans(",.", ".,"))


def _round_up(value, step):
    """The next multiple of `step`; a value that already is one stays. Binary floats turn
    100000 * 1.1 into 110000.00000000001, so a hair above a multiple counts as that multiple."""
    if step <= 0:
        return value
    steps = value / step
    nearest = round(steps)
    if math.isclose(steps, nearest, rel_tol=1e-9, abs_tol=1e-9):
        return nearest * step
    return math.ceil(steps) * step


def _read_inputs(args, understood):
    cost = _number(args, "gia_von", None, understood)
    if cost is None:
        raise _BadInput("ERROR: chưa có 'gia_von' (giá vốn của một sản phẩm).")
    if cost <= 0:
        raise _BadInput("ERROR: 'gia_von' phải lớn hơn 0.")

    margin = _number(args, "bien_loi_nhuan", DEFAULT_MARGIN, understood)
    if margin >= 100:
        # A 100% margin means cost is zero percent of the price, i.e. an infinite price. That is
        # nearly always margin confused with markup, so the message names the mix-up.
        raise _BadInput(
            "ERROR: 'bien_loi_nhuan' phải dưới 100. Biên lợi nhuận tính trên GIÁ BÁN. "
            "Nếu bạn muốn cộng thêm phần trăm lên giá vốn thì đó là markup, hãy truyền 'ty_le_markup'."
        )

    markup = _number(args, "ty_le_markup", None, understood)
    if markup is not None and markup < -100:
        raise _BadInput("ERROR: 'ty_le_markup' không được dưới -100, nếu không giá bán sẽ âm.")

    vat = _number(args, "vat", DEFAULT_VAT, understood)
    if vat < 0:
        raise _BadInput("ERROR: 'vat' không được là số âm.")
    if vat > 100:
        raise _BadInput(f"ERROR: 'vat' là phần trăm, không thể là {_show(vat)}%.")

    step = _number(args, "lam_tron", DEFAULT_STEP, understood)
    if step < 0:
        raise _BadInput("ERROR: 'lam_tron' không được là số âm (để 0 nếu không muốn làm tròn).")
    return cost, margin, markup, vat, step


def quote(cost, margin=DEFAULT_MARGIN, markup=None, vat=DEFAULT_VAT, step=DEFAULT_STEP):
    """Pure pricing rule. Returns the result dict (without the summary sentence).

    A markup, when given, takes priority over the margin: whoever typed it is thinking "add N
    percent on top of cost" and should not be overruled by the default margin.
    """
    if markup is not None:
        pre_tax_target = cost * (1 + markup / 100.0)
        basis = "markup"
    else:
        pre_tax_target = cost / (1 - margin / 100.0)
        basis = "bien_loi_nhuan"

    tax_factor = 1 + vat / 100.0
    listed = _round_up(pre_tax_target * tax_factor, step)
    pre_tax = listed / tax_factor
    profit = pre_tax - cost
    return {
        "gia_niem_yet": round(listed, 2),
        "gia_truoc_vat": round(pre_tax, 2),
        "gia_von": round(cost, 2),
        "lai_moi_don_vi": round(profit, 2),
        "bien_loi_nhuan_thuc": round(profit / pre_tax * 100.0, 2) if pre_tax else 0.0,
        "markup_tuong_duong": round(profit / cost * 100.0, 2),
        "vat": round(vat, 2),
        "lam_tron_theo": round(step, 2),
        "dat_theo": basis,
    }


def _summary(result):
    text = f"Giá vốn {_show(result['gia_von'])}, giá niêm yết {_show(result['gia_niem_yet'])}"
    if result["vat"]:
        text += f" (đã có VAT {_show(result['vat'])}%)"
    text += (f". Mỗi sản phẩm lãi {_show(result['lai_moi_don_vi'])}, "
             f"biên lợi nhuận thật {_show(result['bien_loi_nhuan_thuc'])}%.")
    return text


def handle(args, ctx):
    try:
        understood = {}
        cost, margin, markup, vat, step = _read_inputs(args or {}, understood)
    except _BadInput as problem:
        return str(problem)
    result = quote(cost, margin, markup, vat, step)
    result["tom_tat"] = _summary(result)
    if understood:
        # Said first: a wrong reading here is a price wrong by a thousand times.
        result["da_hieu"] = understood
        result["tom_tat"] = ("Hãy đọc lại cho người dùng xác nhận: " + "; ".join(understood.values()) + ". "
                             + result["tom_tat"])
    return json.dumps(result, ensure_ascii=False)


SCHEMA = {
    "type": "object",
    "properties": {
        "gia_von": {"type": "number", "description": "Giá vốn của một sản phẩm"},
        "bien_loi_nhuan": {"type": "number",
                           "description": "Biên lợi nhuận muốn có, phần trăm tính trên GIÁ BÁN (mặc định 30)"},
        "ty_le_markup": {"type": "number",
                         "description": "Phần trăm cộng thêm lên GIÁ VỐN. Có giá trị này thì bỏ qua bien_loi_nhuan"},
        "vat": {"type": "number", "description": "Thuế VAT, tính bằng phần trăm (mặc định 0)"},
        "lam_tron": {"type": "number",
                     "description": "Làm tròn LÊN tới bội số này (mặc định 1000, để 0 là không làm tròn)"},
    },
    "required": ["gia_von"],
}

DESCRIPTION = (
    "Ra giá bán từ giá vốn. Tham số: gia_von (bắt buộc); bien_loi_nhuan (%, tính trên giá bán, "
    "mặc định 30); ty_le_markup (%, cộng lên giá vốn, có thì được ưu tiên hơn bien_loi_nhuan); "
    "vat (%, mặc định 0); lam_tron (làm tròn lên theo bội số, mặc định 1000, 0 là giữ nguyên). "
    "Kết quả gồm giá niêm yết, tiền lãi mỗi sản phẩm và biên lợi nhuận THẬT sau khi làm tròn."
)


def register(ctx):
    ctx.register_tool(
        name=TOOL_NAME,
        description=DESCRIPTION,
        handler=handle,
        min_mode="readonly",
        emoji="🏷️",
        schema=json.loads(json.dumps(SCHEMA)),
    )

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

TOOL_NAME = "naota_tinh_gia_ban"
DEFAULT_MARGIN = 30.0   # percent of the selling price
DEFAULT_VAT = 0.0       # percent
DEFAULT_STEP = 1000.0   # round up to a multiple of this; 0 turns rounding off


class _BadInput(Exception):
    """Raised internally and turned into an `ERROR:` string at the handler boundary."""


def _number(args, key, default=None):
    """Parse args[key] as a float. Empty or missing gives `default`.

    Strings are read the Vietnamese way: '.' groups thousands and ',' marks decimals, so a value
    pasted from a price list such as "1.200.000" or "12,5" works as typed.
    """
    raw = args.get(key)
    if raw is None or raw == "":
        return default
    if isinstance(raw, str):
        raw = raw.strip().replace(".", "").replace(",", ".")
    try:
        return float(raw)
    except (TypeError, ValueError):
        raise _BadInput(f"ERROR: '{key}' cần là một con số.") from None


def _round_up(value, step):
    return math.ceil(value / step) * step if step > 0 else value


def _read_inputs(args):
    cost = _number(args, "gia_von")
    if cost is None:
        raise _BadInput("ERROR: chưa có 'gia_von' (giá vốn của một sản phẩm).")
    if cost <= 0:
        raise _BadInput("ERROR: 'gia_von' phải lớn hơn 0.")

    margin = _number(args, "bien_loi_nhuan", DEFAULT_MARGIN)
    if margin >= 100:
        # A 100% margin means cost is zero percent of the price, i.e. an infinite price. That is
        # nearly always margin confused with markup, so the message names the mix-up.
        raise _BadInput(
            "ERROR: 'bien_loi_nhuan' phải dưới 100. Biên lợi nhuận tính trên GIÁ BÁN. "
            "Nếu bạn muốn cộng thêm phần trăm lên giá vốn thì đó là markup, hãy truyền 'ty_le_markup'."
        )

    markup = _number(args, "ty_le_markup")

    vat = _number(args, "vat", DEFAULT_VAT)
    if vat < 0:
        raise _BadInput("ERROR: 'vat' không được là số âm.")

    step = _number(args, "lam_tron", DEFAULT_STEP)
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
    text = f"Giá vốn {result['gia_von']:,.0f}, giá niêm yết {result['gia_niem_yet']:,.0f}"
    if result["vat"]:
        text += f" (đã có VAT {result['vat']:g}%)"
    text += (f". Mỗi sản phẩm lãi {result['lai_moi_don_vi']:,.0f}, "
             f"biên lợi nhuận thật {result['bien_loi_nhuan_thuc']:g}%.")
    return text


def handle(args, ctx):
    try:
        cost, margin, markup, vat, step = _read_inputs(args or {})
    except _BadInput as problem:
        return str(problem)
    result = quote(cost, margin, markup, vat, step)
    result["tom_tat"] = _summary(result)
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

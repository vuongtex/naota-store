"""Looks for an order whose answer was lost, in the site's own order list.

Every sign (shop, customer, goods, time) answers True, False or None for "cannot tell". Only a
single order with every sign True is ours. A list that cannot be read back to the sending proves
nothing."""

from dataclasses import dataclass, field
from datetime import datetime, timezone

from . import ban_hang, dia_chi, kho_truy_van, so_don
from .mang import Stop, anywhere, san, text, whole

CLOCK_SLACK = 30 * 60
LATE_LISTING = 15 * 60   # the site may show a new order late; before this, "not there" means nothing
PAGES, PER_PAGE = 5, 100


@dataclass
class Look:
    found: "dict | None" = None
    maybe: list = field(default_factory=list)
    trouble: str = ""


async def look_for(draft, earlier, known):
    """earlier: the attempts of unknown outcome. known: ids and codes already accounted for."""
    first = min(a.at for a in earlier) - CLOCK_SLACK
    rows, trouble = await _orders_since(first)
    if trouble:
        return Look(trouble=trouble)
    certain = any(so_don.surely_same(draft, a) for a in earlier)
    sure, maybe = [], []
    for order in rows:
        if {text(order.get("id")), text(order.get("name"))} & known:
            continue
        verdict = _is_ours(draft, order, earlier)
        if verdict and not certain and _goods_agree(draft, order) is not True:
            verdict = None   # the code fits, but this may be another part of that sale
        if verdict is not False:
            (sure if verdict else maybe).append(order)
    if len(sure) == 1 and text(sure[0].get("name")):
        return Look(found=sure[0])
    return Look(maybe=[_glance(order) for order in (sure + maybe)[:10]])


def _glance(order):
    customer = order.get("customer") if isinstance(order.get("customer"), dict) else {}
    return {"ma_don": order.get("name"), "order_id": order.get("id"), "tao_luc": order.get("created_at"),
            "khach": customer.get("name"), "trang_thai": order.get("status_label"), "tong_tien": order.get("total_price")}


async def _orders_since(since):
    """(orders, "") when the list was read back past `since`, else ([], what went wrong)."""
    unreadable = "không đọc được danh sách đơn"
    rows, last, newest_first = {}, None, True
    for page in range(1, PAGES + 1):
        try:
            result = await kho_truy_van.ask("OrderListQuery", {"query": ban_hang.query_string(
                {"buyer_status": "any", "page": page, "limit": PER_PAGE, "dropship": True})})
        except Stop:
            return [], unreadable
        items = kho_truy_van.inside_list(result["value"], "items")
        total = whole(anywhere(result["value"], "totalItems"))
        if not isinstance(items, list) or total is None or not all(isinstance(o, dict) for o in items):
            return [], unreadable
        for order in items:
            rows[text(order.get("id")) or text(order.get("name")) or f"{page}/{len(rows)}"] = order
            moments = moments_of(order.get("created_at"))
            newest_first = newest_first and bool(moments) and (last is None or min(moments) <= last)
            last = max(moments) if moments else last
        if len(rows) >= total:
            return list(rows.values()), ""
        if not items:
            return [], unreadable
        if newest_first and last is not None and last < since:
            return list(rows.values()), ""
    return [], "danh sách đơn mới quá dài, không xem ngược về tới lúc gửi được"


def moments_of(value):
    """Unix times a creation date may mean. Without a zone it is UTC or Vietnam time."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return [value / 1000 if value > 1e11 else float(value)]
    try:
        moment = datetime.fromisoformat(text(value).replace("Z", "+00:00"))
    except ValueError:
        return []
    if moment.tzinfo:
        return [moment.timestamp()]
    as_utc = moment.replace(tzinfo=timezone.utc).timestamp()
    return [as_utc, as_utc - 7 * 3600]


def _is_ours(draft, order, earlier):
    shop = _agree(order.get("shop_id"), draft.shop_id)
    their_code = text(order.get("source_identifier")).lower()
    if their_code:
        return shop if their_code == draft.code.lower() else False
    signs = [shop, _customer_agrees(draft, order), _goods_agree(draft, order), _time_agrees(order, earlier)]
    if draft.code:
        signs.append(None)   # ours has a code, this one shows none
    return False if False in signs else None if None in signs else True


def _agree(theirs, ours):
    return None if not text(theirs) or not ours else text(theirs) == ours


def _customer_agrees(draft, order):
    customer = order.get("customer") if isinstance(order.get("customer"), dict) else {}
    if not draft.person:
        return False if text(customer.get("id")) else None
    by_id = _agree(customer.get("id"), draft.customer_id)
    return by_id if by_id is not None else _agree(dia_chi.phone(customer.get("phone")), draft.phone)


def _goods_agree(draft, order):
    rows = order.get("line_items")
    if not isinstance(rows, list) or not rows:
        return None
    theirs, ours = {}, {}
    for row in rows:
        variant = text(row.get("variant_id")) if isinstance(row, dict) else ""
        quantity = whole(row.get("quantity")) if variant else None
        if quantity is None:
            return None
        theirs[variant] = theirs.get(variant, 0) + quantity
    for variant, quantity in draft.goods:
        ours[variant] = ours.get(variant, 0) + quantity
    return theirs == ours


def _time_agrees(order, earlier):
    moments = moments_of(order.get("created_at"))
    moments = [m for m in moments if m <= san.now() + CLOCK_SLACK] or moments
    if not moments:
        return None
    fits = [m >= min(a.at for a in earlier) - CLOCK_SLACK for m in moments]
    if all(fits) or not any(fits):
        return fits[0]
    # One reading fits, the other is hours too old: believe it only right beside a sending.
    return True if any(abs(m - a.at) <= CLOCK_SLACK for m in moments for a in earlier) else None

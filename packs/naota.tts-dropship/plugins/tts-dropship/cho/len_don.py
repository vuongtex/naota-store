"""Creating an order. The site lets nobody edit one, so the path is long on purpose:

  draft     everything read again from the site and checked
  preview   shown to a person, remembered as digests
  confirm   same content, same account, one preview for one confirmation
  ledger    on disk before the request; an unknown outcome blocks until tim_don clears it up"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from . import ban_hang, cong, dia_chi, hang, khach, so_don, tai_khoan, tim_don
from .mang import (Stop, TooLong, dong, envelope, identifier, inside, listing, mapping, money, said_yes, san, text,
                   yes_no)

MOST_ORDERS = 30
# Answers that prove no order was made. A status that is not here leaves the outcome unknown.
_CLEAR_NO = (400, 401, 403, 422, 429)
_CONTROL = ("confirm", "preview_token", "allow_repeat", "create_again_after_check", "orders")
_SEE_SITE = "https://dropship.thitruongsi.com/orders"


@dataclass
class Draft:
    shop_id: str
    person: str                 # customer id, else phone, else ""
    customer_id: str
    phone: str
    code: str                   # the other marketplace's order code
    goods: list                 # [(variant id, quantity)]
    body: dict                  # what goes under "order"
    view: dict                  # what the person reads
    parts: dict                 # the same in named pieces, for "what changed"
    warnings: list = field(default_factory=list)
    also: frozenset = frozenset()   # other ways the same customer may have been written down

    @property
    def content(self):
        return so_don.content_name(self.shop_id, self.person, self.goods, self.code)

    @property
    def names(self):
        return {so_don.content_name(self.shop_id, p, self.goods, self.code) for p in {self.person, *self.also, *([""] if self.code else [])}}

    @property
    def sale(self):
        return so_don.sale_name(self.shop_id, self.goods, self.code)

    @property
    def whos(self):
        return {so_don.person_name(self.shop_id, p) for p in {self.person, *self.also} if p}


# === draft =================================================================================================
async def build_order(spec, shelf, confirming):
    """One checked draft. The cart token is only fetched when the order is about to go out."""
    raw = mapping(spec, "raw_body")
    draft = await _hand_made(raw) if raw else await _from_fields(spec, shelf)
    if confirming and not raw and "cart_token" not in draft.body:
        token = await ban_hang.cart_token()   # the site takes an order without one, too
        if token:
            draft.body["cart_token"] = token
    return draft


async def _from_fields(spec, shelf):
    shop_id = identifier(spec.get("shop_id"), "shop_id (mã nhà cung cấp)")
    given = hang.each_line(listing(spec, "line_items"), "line_items")
    pays_ship = yes_no(spec, "dropshipper_pays_shipping")
    rules = [identifier(r, "price_rule_ids") for r in listing(spec, "price_rule_ids") or []]
    lines = [await shelf.line(row) for row in given]
    warnings = _goods_warnings(shop_id, lines)
    payment = (text(spec.get("payment_method")) or "cod").lower()
    note, source = text(spec.get("note")), text(spec.get("source_name"))
    market, code = text(spec.get("marketplace")), text(spec.get("source_identifier"))
    if market or code:
        where = _from_other_marketplace(spec, market, code, pays_ship, warnings)
    else:
        where = await _to_customer(spec, pays_ship, warnings)

    fee, seller_pays = where["fee"], where["seller_pays"]
    goods_total = sum(x.price * x.quantity for x in lines)
    cost_total = sum(x.cost * x.quantity for x in lines)
    extras = [row.get("properties") or None for row in given]
    cart = text(spec.get("cart_token"))
    body = {
        "dropship": True, "shop_id": shop_id, "note": note, "payment_method": payment,
        **({"cart_token": cart} if cart else {}), "discount_codes": [{"price_rule": r} for r in rules],
        "line_items": [{"product_id": x.product_id, "variant_id": x.variant_id, "quantity": x.quantity,
                        "dropship_selling_price": x.price, "dropship": True, "properties": extra}
                       for x, extra in zip(lines, extras)],
        **({"source_name": source} if source else {}), **where["body"]}
    view = {
        "shop_id": shop_id, "nha_cung_cap": lines[0].shop_name,
        "hang": [{"san_pham": x.title, "phan_loai": x.variant, "so_luong": x.quantity, "gia_ban": dong(x.price),
                  "gia_nhap": dong(x.cost)} for x in lines],
        **where["view"], "phi_ship": dong(fee), "tien_hang": dong(goods_total),
        "khach_tra_uoc_tinh": dong(goods_total + (0 if seller_pays else fee)), "tien_nhap": dong(cost_total),
        "lai_uoc_tinh": dong(goods_total - cost_total - (fee if seller_pays else 0)), "thanh_toan": payment,
        "ghi_chu": note, **({"khuyen_mai": rules} if rules else {})}
    parts = {
        "nhà cung cấp": shop_id,
        "hàng và số lượng": [[x.product_id, x.variant_id, x.quantity, extra] for x, extra in zip(lines, extras)],
        "giá bán": [x.price for x in lines], "giá nhập": [x.cost for x in lines], "cách thanh toán": payment,
        "ghi chú": note, "khuyến mãi": rules, "nguồn đơn": source, **where["parts"]}
    return Draft(shop_id, where["customer_id"] or where["phone"], where["customer_id"], where["phone"], code,
                 [(x.variant_id, x.quantity) for x in lines], body, view, parts, warnings, where["also"])


def _goods_warnings(shop_id, lines):
    warnings, wanted = [], {}
    for line in lines:
        if line.shop_id != shop_id:
            raise Stop(f"{line.title} không thuộc nhà cung cấp {shop_id}. Mỗi đơn chỉ gồm hàng của một nhà cung cấp, "
                       "hãy tách đơn.")
        if not line.dropship:
            warnings.append(f"{line.title} đang không mở bán dropship.")
        wanted[line.variant_id] = wanted.get(line.variant_id, 0) + line.quantity
    for line in {x.variant_id: x for x in lines}.values():
        if line.stock is not None and wanted[line.variant_id] > line.stock:
            warnings.append(f"{line.title} ({line.variant}) chỉ còn {line.stock}, đơn cần {wanted[line.variant_id]}.")
    return warnings


def _from_other_marketplace(spec, market, code, pays_ship, warnings):
    """The other marketplace already has the buyer and the parcel."""
    for key in ("customer_phone", "customer_id", "customer_address_id", "shipping_address", "shipping_rate",
                "recipient_name"):
        if spec.get(key):
            raise Stop(f"Đơn từ sàn khác không cần người nhận hay phí ship, nhưng lại có {key}. Hãy bỏ phần đó, hoặc bỏ "
                       "marketplace và source_identifier nếu đây là đơn giao thẳng cho khách.")
    if pays_ship:
        raise Stop("Đơn từ sàn khác không tính phí ship ở đây, nên không dùng dropshipper_pays_shipping.")
    if not code:
        warnings.append("Chưa có mã đơn của sàn kia, nên Naota khó nhận ra nếu đơn này bị đặt hai lần.")
    name = market or "sàn khác"
    return {
        "customer_id": "", "phone": "", "also": frozenset(), "fee": 0, "seller_pays": False,
        "body": {"customer": None, "source_identifier": code,
                 "shipping": {"method": "marketplace", "pay_by": "buyer", "price": 0,
                              "carrier": market or "marketplace"}},
        "view": {"nguoi_nhan": f"Theo đơn trên {name}", "sdt": "", "dia_chi": f"Theo đơn trên {name}",
                 "van_chuyen": name, "ai_tra_ship": f"Tính bên {name}", "ma_don_san_kia": code},
        "parts": {"sàn bán": market, "mã đơn sàn kia": code}}


async def _to_customer(spec, pays_ship, warnings):
    rate = mapping(spec, "shipping_rate")
    if not rate:
        raise Stop("Chưa chọn cách giao hàng. Gọi tts_shipping_rates, chọn một dòng trong rates rồi đưa vào shipping_rate.")
    customer, address = await _recipient(spec, warnings)
    phone = dia_chi.phone(address.get("phone")) or dia_chi.phone(customer.get("phone"))
    if not text(address.get("customer_id")):
        address = {**address, "customer_id": customer["id"]}
    if text(spec.get("recipient_name")):
        address = {**address, "name": text(spec.get("recipient_name"))}
    for key, label in (("name", "tên người nhận"), ("address1", "số nhà, tên đường"), ("ward", "phường, xã"),
                       ("province", "quận, huyện"), ("city", "tỉnh, thành phố")):
        if not text(address.get(key)):
            raise Stop(f"Địa chỉ đã lưu của khách thiếu {label}. Chưa gửi đơn. Hãy thêm địa chỉ đủ bằng tts_customer_write.")
    line = rate_to_line(rate, phone, pays_ship)
    fee, seller_pays = _fee(line.get("price")), text(line.get("pay_by")) == "dropshipper"
    if pays_ship and not seller_pays:
        raise Stop("Người bán trả ship nhưng dòng vận chuyển lại ghi khác. Hãy đưa đúng một dòng trong rates của "
                   "tts_shipping_rates.")
    full = ", ".join(text(address.get(k)) for k in ("address1", "ward", "province", "city"))
    customer_id = str(customer["id"])
    return {
        "customer_id": customer_id, "phone": phone, "fee": fee, "seller_pays": seller_pays,
        "also": frozenset({phone, dia_chi.phone(customer.get("phone")), dia_chi.phone(spec.get("customer_phone"))} - {""}),
        "body": {"customer": {"id": customer_id}, "shipping_address": address, "shipping_lines": [line]},
        "view": {"nguoi_nhan": text(address.get("name")), "sdt": phone, "dia_chi": full,
                 "van_chuyen": text(line.get("title")) or text(line.get("code")),
                 "ai_tra_ship": "Người bán" if seller_pays else "Khách"},
        "parts": {"người nhận": [customer_id, text(address.get("name")), phone],
                  "địa chỉ": [str(address.get("id")), full],
                  "phí ship": [text(line.get("code")), text(line.get("title")), fee], "ai trả ship": seller_pays}}


async def _recipient(spec, warnings):
    """(customer, saved address), both as the site has them now, and belonging to each other."""
    given = mapping(spec, "shipping_address") or {}
    if given and not text(given.get("id")):
        raise Stop("shipping_address phải là một địa chỉ đã lưu trên sàn (có id). Địa chỉ mới thì lưu trước bằng "
                   "tts_customer_write.")
    number = dia_chi.phone(spec.get("customer_phone")) or dia_chi.phone(given.get("phone"))
    if not number:
        raise Stop("Thiếu số điện thoại của khách (customer_phone).")
    found = await khach.with_phone(number)
    if not found:
        raise Stop("Chưa có khách nào với số điện thoại này trên sàn. Tạo khách bằng tts_customer_write rồi xem trước lại.")

    who = {text(spec.get("customer_id")), text(given.get("customer_id"))} - {""}
    if who:
        found = [c for c in found if {str(c.get("id"))} == who]
        if not found:
            raise Stop("customer_id không phải là khách có số điện thoại này. Chưa gửi đơn, để hàng không đi nhầm người.")
    where = {text(spec.get("customer_address_id")), text(given.get("id"))} - {""}
    if where:
        pairs = [(c, a) for c in found for a in khach.addresses_of(c) if {str(a.get("id"))} == where]
        if not pairs:
            raise Stop("Địa chỉ này không phải của khách có số điện thoại này. Chưa gửi đơn, để hàng không đi nhầm người.")
        customer, address = pairs[0]
    else:
        customer, address = _usual_address(found, warnings)
    owner = text(address.get("customer_id"))
    if not text(customer.get("id")) or owner and owner != str(customer["id"]):
        raise Stop("Địa chỉ và khách không khớp nhau trên sàn. Chưa gửi đơn, để hàng không đi nhầm người.")
    return customer, address


def _usual_address(found, warnings):
    if len(found) > 1:
        names = "; ".join(f"{text(c.get('name'))} (customer_id {c.get('id')})" for c in found[:10])
        raise Stop(f"Có nhiều khách cùng số điện thoại này: {names}. Hãy hỏi lại là khách nào.")
    saved, address = khach.addresses_of(found[0]), khach.default_address(found[0])
    if not saved:
        raise Stop("Khách này chưa có địa chỉ nào trên sàn. Thêm địa chỉ bằng tts_customer_write rồi xem trước lại.")
    if address is None:
        names = "; ".join(f"{text(a.get('address1'))} (customer_address_id {a.get('id')})" for a in saved[:10])
        raise Stop(f"Khách này có nhiều địa chỉ và chưa có địa chỉ mặc định: {names}. Hãy hỏi lại giao tới đâu.")
    if len(saved) > 1:
        warnings.append(f"Khách có {len(saved)} địa chỉ, đơn này đang dùng địa chỉ mặc định.")
    return found[0], address


def _fee(value):
    fee = money(value)
    if fee is None or fee < 0:
        raise Stop("Dòng vận chuyển không có phí ship rõ ràng. Hãy báo giá lại bằng tts_shipping_rates. Chưa gửi đơn.")
    return fee


def rate_to_line(rate, phone, seller_pays):
    """A quote entry in the shape an order wants. A line that already has that shape stays as it is."""
    if rate.get("code") and "service_code" not in rate:
        return rate
    code, title, fee = text(rate.get("service_code")), text(rate.get("service_name")), _fee(rate.get("total_price"))
    if not code:
        raise Stop("shipping_rate phải là một dòng trong rates của tts_shipping_rates (có service_code). Chưa gửi đơn.")
    return {"id": "", "code": code, "title": title, "source": title.split(" - ")[0].strip(), "price": fee,
            "discounted_price": 0, "phone": phone, "pay_by": "dropshipper" if seller_pays else None,
            "__pay_amount": fee if seller_pays else None, "carrier_identifier": None, "delivery_category": None,
            "requested_fulfillment_service_id": None}


async def _hand_made(raw):
    """raw_body: sent as written, but still counted, shown and guarded like any other order."""
    order = dict(raw["order"]) if isinstance(raw.get("order"), dict) else dict(raw)
    shop_id = identifier(order.get("shop_id"), "shop_id trong raw_body")
    rows = hang.each_line(listing(order, "line_items"), "line_items trong raw_body")
    order["line_items"] = rows = [{**row, "quantity": hang.quantity_of(row)} for row in rows]
    order.setdefault("dropship", True)
    goods = [(identifier(row.get("variant_id"), "variant_id trong raw_body"), row["quantity"]) for row in rows]
    customer = order.get("customer") if isinstance(order.get("customer"), dict) else {}
    address = order.get("shipping_address") if isinstance(order.get("shipping_address"), dict) else {}
    owner, code = text(address.get("customer_id")), text(order.get("source_identifier"))
    customer_id = text(customer.get("id")) or owner
    phone = dia_chi.phone(customer.get("phone")) or dia_chi.phone(address.get("phone"))
    if not (customer_id or phone or code):
        raise Stop("raw_body chưa nói đơn này của ai. Cần customer có id, hoặc source_identifier là mã đơn của sàn khác.")
    if owner and owner != customer_id:
        raise Stop("Trong raw_body, địa chỉ giao là của khách khác. Chưa gửi đơn, để hàng không đi nhầm người.")
    if not customer_id and not code:
        # A phone alone would name the same person differently from an order made the usual way.
        found = await khach.with_phone(phone)
        if len(found) != 1 or not text(found[0].get("id")):
            raise Stop("raw_body chỉ có số điện thoại, mà số đó " + ("chưa có khách nào trên sàn" if not found else
                       "có nhiều khách trên sàn") + ". Hãy ghi customer có id. Chưa gửi đơn.")
        customer_id = text(found[0]["id"])
    prices = [hang.price_of(row) for row in rows]
    fees = [_fee(line.get("price")) for line in order.get("shipping_lines") or [] if isinstance(line, dict)]
    whole_body = {k: v for k, v in order.items() if k != "cart_token"}
    view = {
        "shop_id": shop_id, "nha_cung_cap": "",
        "hang": [{"san_pham": text(row.get("title")) or text(row.get("product_id")),
                  "phan_loai": text(row.get("variant_id")), "so_luong": row["quantity"],
                  "gia_ban": dong(price) if price else "không ghi"} for row, price in zip(rows, prices)],
        "nguoi_nhan": text(address.get("name")) or f"khách {customer_id or phone or 'theo sàn kia'}", "sdt": phone,
        "dia_chi": ", ".join(filter(None, (text(address.get(k)) for k in ("address1", "ward", "province", "city")))),
        "phi_ship": dong(sum(fees)) if fees else "không ghi", "thanh_toan": text(order.get("payment_method")),
        "ghi_chu": text(order.get("note")), "noi_dung_se_gui": whole_body}
    if all(prices):
        view["tien_hang"] = dong(sum(p * q for p, (_, q) in zip(prices, goods)))
    if code:
        view["ma_don_san_kia"] = code
    return Draft(shop_id, customer_id or phone, customer_id, phone, code, goods, order, view,
                 {"nội dung đơn tự viết": whole_body},
                 ["Đơn này dùng nội dung tự viết (raw_body): Naota không kiểm giá nhập, tồn kho và địa chỉ. Hãy đọc kỹ "
                  "từng dòng."], frozenset({phone} - {""}))


# === the tool ================================================================================================
def _specs(args):
    """The orders asked for. Fields beside `orders` count for all of them."""
    rows = listing(args, "orders")
    common = {k: v for k, v in args.items() if k not in _CONTROL and v not in (None, "")}
    if not rows:
        specs = [common]
    else:
        if common.get("line_items") or common.get("raw_body"):
            raise Stop("Đã dùng orders thì để hàng của từng đơn trong orders, không để thêm line_items hay raw_body bên ngoài.")
        if not all(isinstance(row, dict) for row in rows):
            raise Stop("Có đơn trong orders không đọc được. Chưa gửi đơn nào.")
        if len(rows) > MOST_ORDERS:
            raise Stop(f"Mỗi lần chỉ lên tối đa {MOST_ORDERS} đơn để còn đọc kỹ được. Hãy chia nhỏ. Chưa gửi đơn nào.")
        specs = [{**common, **row} for row in rows]
    for spec in specs:
        extra = [k for k, v in spec.items() if k != "raw_body" and v]
        if spec.get("raw_body") and extra:
            raise Stop(f"raw_body thay cho cả đơn, nên không dùng chung với: {', '.join(extra)}. Hãy ghi hết vào raw_body, "
                       "hoặc bỏ raw_body.")
    return specs


async def create_order(args, visit):
    confirming = said_yes(args, "confirm")
    specs = _specs(args)
    if confirming:
        tai_khoan.demand(tai_khoan.current_keys(visit), "full", person=True)
    shelf = hang.Shelf()
    drafts = [await san.get("_build_order")(spec, shelf, confirming) for spec in specs]
    if len({d.content for d in drafts}) < len(drafts):
        raise Stop("Trong danh sách có hai đơn giống hệt nhau (cùng khách, cùng hàng, cùng số lượng). Chưa gửi đơn nào. Hãy "
                   "bỏ bớt một đơn, hoặc gộp số lượng.")
    seller, shown_account = await _seller(visit)
    ledger, previews = so_don.Ledger(san.data_dir()), so_don.Previews(san.data_dir())
    parts = drafts[0].parts if len(drafts) == 1 else {
        f"{name} (đơn {n})": value for n, d in enumerate(drafts, 1) for name, value in d.parts.items()}
    if not confirming:
        return _preview(args, visit, drafts, parts, seller, shown_account, ledger, previews)

    repeat, once_more = said_yes(args, "allow_repeat"), said_yes(args, "create_again_after_check")
    try:
        ticket = previews.find(text(args.get("preview_token")), parts, visit.account)
    except Stop:
        # Without a preview nothing is sent. If the order exists already, that is the thing to say.
        made = [None if repeat else _already_made(ledger.look(d), d, seller) for d in drafts]
        if not any(made):
            raise
        return _result(visit, shown_account, [m or _row(d, loi="Chưa gửi, vì trong danh sách có đơn đã lên rồi.")
                                              for m, d in zip(made, drafts)])
    if not previews.spend(ticket):
        raise Stop("Bản xem trước này vừa được xác nhận ở chỗ khác. Mỗi bản chỉ dùng một lần. Lần gọi này chưa gửi gì.")
    ledger.tidy()
    rows, stopped = [], ""
    for draft in drafts:
        if stopped:
            rows.append(_row(draft, loi=stopped))
            continue
        row, go_on = await _place(draft, seller, ledger, repeat, once_more)
        rows.append(row)
        if row.get("chua_ro"):
            stopped = "Chưa gửi, vì đơn trước đó chưa rõ kết quả."
        elif not go_on:
            stopped = "Chưa gửi, vì cả lượt đã phải dừng ở đơn trước."
    return _result(visit, shown_account, rows)


async def _seller(visit):
    """({"id", "claims"} for the ledger, "Connection (Shop)" for the person)"""
    who = await ban_hang.profile(visit)
    keys = tai_khoan.current_keys(visit)
    label = keys.label or "TTS Dropship"
    return ({"id": who["id"], "claims": tai_khoan.claims_of(keys.access)},
            f"{label} ({who['name']})" if who["name"] else label)


def _preview(args, visit, drafts, parts, seller, shown_account, ledger, previews):
    cards = []
    for draft in drafts:
        card, warnings = dict(draft.view), list(draft.warnings)
        view = ledger.look(draft)
        made = _already_made(view, draft, seller)
        if made:
            warnings.append(made["loi"])
        if warnings:
            card["canh_bao"] = warnings
        waiting = view.open_for(seller)
        if waiting or ledger.open_nearby(draft, seller):
            which = ("đúng đơn này" if any(so_don.surely_same(draft, a) for a in waiting) else
                     "cho một đơn có cùng mã đơn sàn kia" if waiting else "cho cùng khách ở cùng nhà cung cấp")
            card["DON_CHUA_RO"] = (
                f"KHÔNG RÕ kết quả của một lần gửi trước, {which}. "
                f"Đơn đó CÓ THỂ ĐÃ CÓ trên sàn. Hãy xem {_SEE_SITE} trước khi xác nhận.")
        cards.append(card)
    warned = list(visit.warnings)
    asked = args.get("confirm")
    if asked is not None and not isinstance(asked, bool):
        warned.append("confirm chỉ được tính khi là giá trị true của JSON, nên lần này mới là xem trước, chưa có đơn nào.")
    token = previews.keep(parts, visit.account)
    data = {"da_thuc_thi": False, "tai_khoan": shown_account, "so_don_se_tao": len(drafts), "cac_don": cards,
            "preview_token": token, "xem_truoc_dung_toi": _clock(san.now() + so_don.PREVIEW_LIFE)}
    try:
        return envelope(data, warnings=warned, whole_only=True, note=(
            "Chưa có đơn nào. Đọc lại cho người dùng: tài khoản, người nhận, địa chỉ, hàng, số lượng, tiền khách trả, lãi và "
            "mọi cảnh báo. Chờ họ đồng ý rồi gọi lại y nguyên, thêm confirm=true và preview_token."))
    except TooLong:
        previews.drop(token)
        raise Stop("Danh sách đơn quá dài, không hiện đủ để đọc lại. Hãy chia thành nhiều lần. Chưa gửi đơn nào.") from None


def _clock(moment):
    there = datetime.fromtimestamp(moment, timezone(timedelta(hours=7)))
    return f"{there:%H:%M} ngày {there:%d/%m/%Y} (giờ Việt Nam)"   # accents inside strftime fail on some Windows


def _row(draft, ok=False, **more):
    return {"shop_id": draft.shop_id, "ok": ok, **more}


def _result(visit, shown_account, rows):
    made = sum(r["ok"] for r in rows)
    note = ("Đọc mã đơn cho người dùng." if made == len(rows) else
            "Chỉ nói là đã lên đơn với dòng có ok=true và có mã đơn. Dòng có chua_ro thì KHÔNG thử lại bằng cách khác: "
            f"mời người dùng xem {_SEE_SITE}.")
    return envelope({"da_thuc_thi": True, "tai_khoan": shown_account, "thanh_cong": made, "that_bai": len(rows) - made,
                     "chi_tiet": rows}, ok=made == len(rows), note=note, warnings=visit.warnings)


# === guards and sending =========================================================================================
def _already_made(view, draft, seller):
    """The row that refuses a repeat of a recent order, or None."""
    window = so_don.SAME_CODE_AGAIN if draft.code else so_don.SAME_AGAIN
    done = [a for a in view.done_for(seller) if san.now() - a.finished_at < window]
    if not done:
        return None
    same = [a for a in done if so_don.surely_same(draft, a)]
    first = text(max(same or done, key=lambda a: a.finished_at).record.get("ma_don")) or "không rõ mã"
    if not same:
        return _row(draft, ma_don_cu=first, loi=(
            f"Mã đơn sàn kia {draft.code} đã có một đơn lên trong 30 ngày qua, mã {first}. Naota không rõ đơn đó có đúng hàng "
            "này không, nên chưa gửi. Mời người dùng xem đơn đó trên sàn. Nếu họ vẫn muốn lên đơn này, xem trước lại rồi xác "
            "nhận kèm allow_repeat=true."))
    return _row(draft, ma_don_cu=first, loi=(
        f"Đơn giống hệt đã lên trong {'30 ngày' if draft.code else '30 phút'} qua, mã {first}. Nếu người dùng thật sự muốn "
        "thêm một đơn nữa, xem trước lại rồi xác nhận kèm allow_repeat=true."))


def _may_exist(draft, why, **more):
    return _row(draft, chua_ro=True, loi=f"Đơn này CÓ THỂ ĐÃ CÓ trên sàn. {why}", **more)


async def _place(draft, seller, ledger, repeat, once_more):
    """(row, whether the next order of the list may still go)"""
    nothing = ("Chưa gửi đơn, vì Naota không đọc hoặc ghi được sổ đơn trong ổ đĩa ({}). Kiểm tra dung lượng và quyền ghi "
               "của máy chạy Naota.")
    try:
        view = ledger.look(draft)
    except OSError as exc:
        return _row(draft, loi=nothing.format(type(exc).__name__)), False
    earlier = view.open_for(seller)
    if earlier:
        row = await _clear_up(draft, earlier, ledger, once_more)
        if row:
            return row, True
    made = None if repeat else _already_made(view, draft, seller)
    if made:
        return made, True
    record = {"state": "sending", "at": san.now(), "shop": draft.shop_id,
              "who": so_don.person_name(draft.shop_id, draft.person), "code": draft.code.lower(), "account": seller,
              **({"sale": draft.sale} if draft.sale else {})}
    try:
        attempt = ledger.claim(draft, record, view)
    except OSError as exc:
        return _row(draft, loi=nothing.format(type(exc).__name__)), False
    if attempt is None:
        return _may_exist(draft, "Một lượt khác đang gửi đúng đơn này nên lượt này không gửi. Chờ một phút rồi xem lại đơn "
                                 "trên sàn."), False
    try:
        outcome = await cong.send("POST", cong.ORDERS, body={"order": draft.body}, creating=True)
    except Stop as stop:   # raised only when the order never went out
        _note(attempt, "refused")
        return _row(draft, loi=str(stop)), False

    # From here on the earlier unknown attempts are still open. They are closed only by a made order.
    order = inside(outcome.data, "order") if 200 <= outcome.status < 300 else None
    code = text(order.get("name")) if isinstance(order, dict) else ""
    if code:
        row = _made(draft, code, order)
        if not _note(attempt, "done", ma_don=code, order_id=order.get("id")):
            row["canh_bao"] = "Đơn đã lên nhưng Naota chưa ghi được vào sổ. Đừng gửi lại đơn này."
        for old in earlier:   # a person looked, said it was never made, and now there is a real one
            _note(old, "closed")
        return row, True
    if outcome.kind == "unsent" or not outcome.done and outcome.status in _CLEAR_NO:
        _note(attempt, "refused")
        return _row(draft, loi="Chưa có đơn. " + outcome.sentence()), outcome.kind == "denied"
    _note(attempt, "unknown")
    status = f" (mã {outcome.status})" if outcome.status else ""
    said = f" Sàn trả lời: {outcome.said}" if outcome.said else ""
    return _may_exist(draft, f"Naota đã gửi một lần nhưng không nhận được mã đơn{status}. Naota không tự gửi lại. Hãy mở "
                             f"{_SEE_SITE} để xem đơn đã có chưa.{said}"), False


def _note(attempt, state, **more):
    """Write the outcome down. If that fails the file still says "sending", which blocks a repeat."""
    try:
        attempt.settle(state, **more)
        return True
    except OSError:
        return False


def _made(draft, code, order, **more):
    total = money(order.get("total_price"))
    keep = {k: order[k] for k in ("id", "name", "order_number", "status", "status_label", "created_at", "total_price",
                                  "payment_method", "shop_id") if order.get(k) is not None}
    return _row(draft, True, ma_don=code, order_id=order.get("id"), trang_thai=text(order.get("status_label")),
                tong_tien=dong(total) if total is not None else "", order=keep, **more)


async def _clear_up(draft, earlier, ledger, once_more):
    """What to answer about an attempt of unknown outcome, or None when a new one may go out."""
    look = await tim_don.look_for(draft, earlier, ledger.known_orders())
    if look.trouble:
        return _may_exist(draft, f"Naota muốn tìm đơn đó trong danh sách của sàn nhưng {look.trouble}, nên chưa gửi gì thêm. "
                                 f"Hãy mở {_SEE_SITE} để xem.")
    if look.found:
        code = text(look.found["name"])
        for attempt in earlier:
            _note(attempt, "done", ma_don=code, order_id=look.found.get("id"))
        return _made(draft, code, look.found, tim_thay_tren_san=True)
    if look.maybe:
        return _may_exist(draft, "Trên sàn có đơn giống nhưng Naota không chắc có phải đơn này không, nên không gửi thêm. Mời "
                                 "người dùng xem các đơn trong co_the_la.", co_the_la=look.maybe)
    if san.now() - max(a.at for a in earlier) < tim_don.LATE_LISTING:
        return _may_exist(draft, "Chưa thấy đơn trong danh sách của sàn, nhưng chưa kết luận được vì sàn có thể hiện đơn muộn. "
                                 "Chờ đủ 15 phút từ lần gửi trước rồi xem lại.")
    if not once_more:
        return _may_exist(draft, f"Đã quá 15 phút mà chưa thấy đơn trong danh sách của sàn. Mời người dùng tự xem {_SEE_SITE}. "
                                 "Nếu chính họ thấy chưa có đơn và muốn gửi lại, xem trước lại rồi xác nhận kèm "
                                 "create_again_after_check=true.")
    return None

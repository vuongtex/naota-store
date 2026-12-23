"""Everything around an order: goods, suppliers, cart, fee, sales posts, saved goods, orders already
made, money, and the health check. Each function takes the arguments and returns the data."""

from urllib.parse import quote

from . import cong, hang, khach, kho_truy_van, tai_khoan
from .mang import (Stop, choice, identifier, inside, listing, mapping, page_number, said_yes, text, whole, yes_no)

CART = "/v2/order/api/carts.json"
PROFILE = "/v1/user/dropship-profile/me"
_SHOP, _PRODUCT, _POST = "shop_id (mã nhà cung cấp)", "product_id (mã sản phẩm)", "post_id (mã bài đăng)"


def query_string(fields):
    """The site's `$query` variable: "?a=b&c=d", every value percent-encoded, empty ones left out."""
    pairs = [(k, str(v).lower() if isinstance(v, bool) else str(v)) for k, v in fields.items() if v is not None and v != ""]
    return "?" + "&".join(f"{quote(k, safe='')}={quote(v, safe='')}" for k, v in pairs)


async def _list(op, fields):
    return kho_truy_van.handed_on(await kho_truy_van.ask(op, {"query": query_string(fields)}))


_profiles = {}   # account key -> {"id", "name"}


def _anyone(tell, names):
    """The first of `names` that is filled in, wherever the site put the profile this time."""
    layers = [tell] if isinstance(tell, dict) else []
    for layer in layers:   # grows while it is read, so nested wrappers are reached
        if len(layers) < 20:
            layers += [layer[k] for k in ("data", "user", "profile", "dropship_profile") if isinstance(layer.get(k), dict)]
    return next((text(layer.get(name)) for name in names for layer in layers if text(layer.get(name))), "")


async def profile(visit):
    """The seller's id and shop name at the site; empty when the site does not say. The order in which an
    id is chosen is that of the records already on customers' disks."""
    if visit.account not in _profiles:
        outcome = await cong.send("GET", PROFILE)
        tell = outcome.data if outcome.done else {}
        found = {"id": _anyone(tell, ("user_id", "userId", "uid", "id")),
                 "name": _anyone(tell, ("shop_name", "full_name", "name", "display_name", "username", "phone"))}
        if not found["id"]:
            return found
        _profiles[visit.account] = found
    return _profiles[visit.account]


# --- goods and suppliers ----------------------------------------------------------------------------------
async def products(args, action):
    limit, offset = page_number(args, "limit", 20, 100), page_number(args, "offset", 0, low=0)
    if action == "search":
        sort = choice(args, "sort_by", ("_score", "created_at", "total_sales", "dropship_profit", "price"), "_score")
        return await _list("searchProductsQuery", {
            "keyword": text(args.get("keyword")), "limit": limit, "offset": offset, "sort_by": sort,
            "ascending": yes_no(args, "ascending") or None, "filter_only_dropship": True,
            "filter_category_lv1": text(args.get("category_lv1")), "filter_category_lv2": text(args.get("category_lv2")),
            "filter_province": text(args.get("province")), "filter_shop_id": text(args.get("shop_id"))})
    if action == "recent":
        return await cong.fetch("GET", "/v1/analytics/user/recent_products")
    if action == "collections":
        if not text(args.get("collection_id")):
            return await cong.fetch("GET", "/v2/order/api/collection_screens/home.json")
        which = identifier(args.get("collection_id"), "collection_id")
        return await cong.fetch("GET", f"/v2/order/api/smart_collections/{which}.json", {"limit": limit, "offset": offset})
    product_id = identifier(args.get("product_id"), _PRODUCT)
    if action == "reviews":
        return await cong.fetch("GET", "/v1/review/reviews", {
            "product_id": product_id, "shop_id": text(args.get("shop_id")), "limit": limit, "offset": offset})
    result = await kho_truy_van.ask("ProductById", {"id": product_id})
    if not result["value"]:
        raise Stop(f"Không tìm thấy sản phẩm {product_id} trên sàn.")
    return kho_truy_van.handed_on(result)


async def suppliers(args, action):
    limit, offset = page_number(args, "limit", 20, 100), page_number(args, "offset", 0, low=0)
    if action == "search":
        return await _list("searchShopQuery", {"keyword": text(args.get("keyword")), "limit": limit, "offset": offset,
                                               "filter_province": text(args.get("province"))})
    if action == "following":
        return await cong.fetch("GET", "/v1/user/api/v4/me/shops/following")
    shop_id = identifier(args.get("shop_id"), _SHOP)
    if action == "promotions":
        return await cong.fetch("GET", "/v2/order/api/price_rules.json", {"shop_id": shop_id})
    if action == "check":
        return await cong.fetch("GET", f"/v1/user/api/shops/{shop_id}/is-following")
    return await cong.fetch("GET", f"/v1/user/api/shop/{shop_id}")


async def follow(args, _):
    shop_id = identifier(args.get("shop_id"), _SHOP)
    return await cong.fetch("POST", f"/v1/user/api/shops/{shop_id}/follow")


async def wishlist(args, action):
    if action == "check":
        return await cong.fetch("GET", f"/v1/marketing/wishlists/{identifier(args.get('product_id'), _PRODUCT)}/is_added")
    return await cong.fetch("GET", "/v1/marketing/wishlists/products", {
        "limit": page_number(args, "limit", 50, 200), "offset": page_number(args, "offset", 0, low=0)})


async def wishlist_write(args, action):
    product_id = identifier(args.get("product_id"), _PRODUCT)
    if action == "remove":
        return await cong.fetch("DELETE", f"/v1/marketing/wishlists/{product_id}")
    return await cong.fetch("POST", "/v1/marketing/wishlists", body={"product_id": product_id, "dropship": True})


# --- cart and shipping fee -----------------------------------------------------------------------------------
_CART_FIELDS = ("product_title", "variant_title", "quantity", "dropship_selling_price", "dropship_price", "market_price",
                "inventory_quantity", "note", "properties", "vendor", "shop_id", "product_id", "variant_id", "sku", "image_src")


def _cart_view(cart):
    cart = cart if isinstance(cart, dict) else {}
    shops = {}
    for row in cart.get("items") or []:
        if isinstance(row, dict):
            shops.setdefault(text(row.get("shop_id")) or "khong_ro", []).append(
                {k: row[k] for k in _CART_FIELDS if row.get(k) not in (None, "")})
    return {"cart_token": cart.get("token"), "so_nha_cung_cap": len(shops), "theo_nha_cung_cap": shops}


def _cart_in(answer, name):
    """The cart may come under its name or be the answer itself. An empty one may be null."""
    found = inside(answer, name)
    if isinstance(found, dict):
        return found
    return answer["data"] if isinstance(answer, dict) and isinstance(answer.get("data"), dict) else answer


async def cart(args, _):
    return _cart_view(_cart_in(await cong.fetch("GET", CART), "carts"))


async def cart_token():
    """The token of the cart, or "" when there is none or it cannot be read."""
    try:
        found = _cart_in(await cong.fetch("GET", CART), "carts")
    except Stop:
        return ""
    return text(found.get("token")) if isinstance(found, dict) else ""


async def cart_update(args, _):
    raw = mapping(args, "raw_body")
    if raw:
        rows = hang.each_line(listing(raw, "items"), "items trong raw_body")
        body = {"dropship": True, **raw, "items": [{**row, "quantity": hang.quantity_of(row, low=0)} for row in rows]}
    else:
        rows = hang.each_line(listing(args, "items"), "items")
        shelf = hang.Shelf()
        body = {"items": [await _cart_line(row, shelf) for row in rows], "dropship": True}
    return _cart_view(_cart_in(await cong.fetch("POST", "/v2/order/api/carts/update.json", body=body), "cart"))


async def _cart_line(row, shelf):
    variant_id, quantity = identifier(row.get("variant_id"), "variant_id (mã phân loại)"), hang.quantity_of(row, low=0)
    price = hang.price_of(row)
    if quantity and row.get("product_id"):
        price = (await shelf.line(row, suggested=True)).price
    elif quantity and price is None:
        raise Stop("Thiếu giá bán. Điền dropship_selling_price, hoặc điền product_id để Naota lấy giá sàn gợi ý. Chưa đổi giỏ.")
    line = {"variant_id": variant_id, "quantity": quantity, "dropship_selling_price": price or 0, "note": text(row.get("note"))}
    return {**line, "properties": row["properties"]} if row.get("properties") else line


async def shipping_rates(args, _):
    body = mapping(args, "raw_body")
    if not body:
        shop_id = identifier(args.get("shop_id"), _SHOP)
        address_id = identifier(args.get("customer_address_id"), "customer_address_id (mã địa chỉ của khách)")
        rows = hang.each_line(listing(args, "items"), "items")
        lines = []
        for row in rows:
            price = hang.price_of(row)
            if price is None:
                raise Stop("Mỗi dòng hàng cần dropship_selling_price để tính tiền thu hộ. Chưa hỏi giá ship.")
            lines.append({"product_id": identifier(row.get("product_id"), _PRODUCT),
                          "variant_id": identifier(row.get("variant_id"), "variant_id (mã phân loại)"),
                          "quantity": hang.quantity_of(row), "dropship_selling_price": price, "dropship": True})
        body = {"rate": {"destination": {"customer_address_id": address_id}, "origin": {"shop_id": shop_id},
                         "cod": (text(args.get("payment_method")) or "cod").lower() == "cod", "items": lines}}
    rates = inside(await cong.fetch("POST", "/v2/order/api/shipping_rates.json", body=body), "rates") or []
    options = [{"stt": n, "hang_van_chuyen": r.get("service_name"), "phi": r.get("total_price"),
                "service_code": r.get("service_code")} for n, r in enumerate(rates) if isinstance(r, dict)]
    return {"rates": rates, "lua_chon": options}


# --- sales posts --------------------------------------------------------------------------------------------------
async def listings(args, _):
    return await cong.fetch("GET", f"/v2/order/api/products/{identifier(args.get('product_id'), _PRODUCT)}/posts.json")


async def listing_write(args, action):
    raw, post = mapping(args, "raw_body"), mapping(args, "post")
    if not raw and not post:
        raise Stop("Thiếu nội dung bài đăng (post). Chưa gửi gì.")
    if action == "update":
        method, path = "PUT", f"/v2/order/api/product-posts/{identifier(args.get('post_id'), _POST)}.json"
    else:
        method, path = "POST", f"/v2/order/api/products/{identifier(args.get('product_id'), _PRODUCT)}/posts.json"
    return await cong.fetch(method, path, body=raw or {"post": post})


async def _carried_out(method, path, body=None, files=None):
    """For steps that cannot be taken back: "done" is said only when the site really answered."""
    outcome = await cong.send(method, path, body=body, files=files)
    if not outcome.done:
        raise Stop(outcome.sentence(writing=True))
    if outcome.data in (None, "", [], {}):
        raise Stop("Đã gửi tới sàn nhưng sàn trả lời trống, nên chưa biết đã xong hay chưa. Hãy mở trang của sàn kiểm tra, đừng "
                   "gửi lại ngay.")
    return outcome.data


async def listing_delete(args, _):
    post_id = identifier(args.get("post_id"), _POST)
    if not said_yes(args, "confirm"):
        return {"da_thuc_thi": False, "se_xoa_bai_dang": post_id}
    answer = await _carried_out("DELETE", f"/v2/order/api/product-posts/{post_id}.json")
    return {"da_thuc_thi": True, "da_xoa_bai_dang": post_id, "san_tra_loi": answer}


# --- orders already made ----------------------------------------------------------------------------------------------
BUYER_STATUS = ("any", "wait_confirm", "wait_checkout", "wait_pickup", "in_transit", "delivered", "wait_rate", "rated",
                "cancelled")


async def orders(args, action):
    if action == "list":
        return await _list("OrderListQuery", {
            "buyer_status": choice(args, "buyer_status", BUYER_STATUS, "any"), "query": text(args.get("query")),
            "page": page_number(args, "page", 1), "limit": page_number(args, "limit", 20, 100), "dropship": True})
    order_id = identifier(args.get("order_id"), "order_id (mã số đơn)")
    tail = "/fulfillment_events.json" if action == "tracking" else ".json"
    return await cong.fetch("GET", f"/v2/order/api/orders/{order_id}{tail}")


async def cancel_order(args, _):
    order_id, reason = identifier(args.get("order_id"), "order_id (mã số đơn)"), text(args.get("reason"))
    if not reason:
        raise Stop("Thiếu lý do huỷ đơn (reason). Chưa huỷ gì.")
    if not said_yes(args, "confirm"):
        return {"da_thuc_thi": False, "se_huy_don": order_id, "ly_do": reason}
    answer = await _carried_out("POST", f"/v2/order/api/orders/{order_id}/confirmed_cancelled.json", body={
        "order": {"id": order_id, "confirm_status": "cancelled", "confirm_cancelled_reason": reason}})
    order = inside(answer, "order")
    state = text(order.get("confirm_status")) if isinstance(order, dict) else ""
    if state and "cancel" not in state.lower():
        raise Stop(f"Đã gửi lệnh huỷ nhưng sàn vẫn ghi trạng thái đơn là {state}. Hãy mở trang của sàn kiểm tra, đừng gửi lại ngay.")
    return {"da_thuc_thi": True, "da_huy_don": order_id, "ly_do": reason, "san_tra_loi": answer}


async def order_action(args, action):
    order_id, raw = identifier(args.get("order_id"), "order_id (mã số đơn)"), mapping(args, "raw_body")
    if action == "ticket":
        kind, story = text(args.get("type")) or "other", text(args.get("description"))
        if raw:
            raise Stop("Khiếu nại không dùng raw_body. Hãy điền type và description. Chưa gửi gì.")
        if not story:
            raise Stop("Thiếu mô tả khiếu nại (description). Chưa gửi gì.")
        if not said_yes(args, "confirm"):
            return {"da_thuc_thi": False, "se_mo_khieu_nai_cho_don": order_id, "loai": kind, "mo_ta": story}
        answer = await _carried_out("POST", "/v2/order/api/orders-tickets.json", files={
            "order_id": (None, order_id), "type": (None, kind), "description": (None, story)})
        return {"da_thuc_thi": True, "da_mo_khieu_nai_cho_don": order_id, "san_tra_loi": answer}

    body = {"order_id": order_id, **raw} if raw else {"order_id": order_id, "rating": args.get("rating"),
                                                      "content": text(args.get("content"))}
    if text(body["order_id"]) != order_id:
        raise Stop("order_id trong raw_body khác order_id của lệnh. Chưa đánh giá gì.")
    stars = 5 if body.get("rating") is None and not raw else whole(body.get("rating"))
    if stars is None or not 1 <= stars <= 5:
        raise Stop("Số sao (rating) phải là số nguyên từ 1 đến 5. Mỗi đơn chỉ đánh giá được một lần nên Naota không đoán.")
    body["rating"] = stars
    if not said_yes(args, "confirm"):
        shown = {"da_thuc_thi": False, "se_danh_gia_don": order_id, "so_sao": stars, "noi_dung": text(body.get("content"))}
        return {**shown, "noi_dung_se_gui": body} if raw else shown
    answer = await _carried_out("POST", "/v1/review/ratings", body=body)
    return {"da_thuc_thi": True, "da_danh_gia_don": order_id, "so_sao": stars, "san_tra_loi": answer}


# --- money ----------------------------------------------------------------------------------------------------------------
_PAY = "/v1/pay/api/"
FINANCE = {
    "income": _PAY + "finance/income_summary", "wallet": _PAY + "finance/wallet_transactions",
    "wallet_types": _PAY + "finance/transaction_types", "withdraw_fee": _PAY + "wallet/withdrawal_fee",
    "escrow": _PAY + "finance/escrow/transactions", "escrow_statuses": _PAY + "finance/escrow/transaction_statuses",
    "tax": _PAY + "finance/tax_payments", "banks": _PAY + "banks/my_accounts",
    "affiliate": "/v1/marketing/api/affiliate/statistic", "streak": "/v2/order/api/user/streak/stats.json",
    "notifications": "/v3/notification/notifications/count_unseen", "profile": PROFILE,
}


async def finance(args, action):
    filters = {k: text(args.get(k)) for k in ("limit", "page", "from", "to", "month", "year")}
    return await cong.fetch("GET", FINANCE[action], filters)


# --- queries and health --------------------------------------------------------------------------------------------------------
async def graphql(args, action):
    op = text(args.get("operation"))
    if op and op not in kho_truy_van.ROOTS:
        raise Stop(f"operation chỉ nhận: {', '.join(kho_truy_van.ROOTS)}.")
    if action == "introspect":
        name = identifier(args.get("type") or "Query", "type (tên kiểu dữ liệu)")
        shape = await kho_truy_van.type_shape(name)
        if shape is None:
            raise Stop(f"Sàn không có kiểu dữ liệu {name}.")
        return {"type": name, "truong": {field: f"{kind} {{...}}" if nested else kind
                                         for field, (kind, nested) in shape.items()}}
    if action == "show":
        ignored = []
        current = kho_truy_van.operations(ignored=ignored)
        plain = kho_truy_van.bundled()
        return {"dang_dung": {name: current[name] for name in kho_truy_van.ROOTS if op in ("", name)},
                "co_ban_sua_rieng": any(current[name] != plain[name] for name in kho_truy_van.ROOTS),
                "ban_sua_cu_bi_bo_qua": ignored, "duong_dan_ban_sua": str(kho_truy_van.repair_file())}
    with tai_khoan.visiting() as visit:
        tai_khoan.demand(tai_khoan.current_keys(visit), "safe", person=False)
    if action == "reset":
        kho_truy_van.forget(op)
        return {"da_quay_ve_mac_dinh": op or "tất cả"}
    if not op:
        raise Stop("Thiếu operation: cần nói lưu cho câu truy vấn nào.")
    if not isinstance(args.get("doc"), str) or not args["doc"].strip():
        raise Stop("Thiếu doc: nội dung câu query muốn lưu.")
    kho_truy_van.store_repair(op, args["doc"], text(args.get("root")))
    return {"da_luu": op, "duong_dan": str(kho_truy_van.repair_file())}


_FINE = "tốt"


async def _look(path, query=None):
    _, trouble = await cong.attempt("GET", path, query)
    return trouble or _FINE


async def _try_queries():
    """Each query asked the way the tools ask it: the site may refuse an empty search though all is well."""
    word, found, sample = "áo", {}, ""
    for op, fields in (
            ("searchProductsQuery", {"keyword": word, "limit": 1, "offset": 0, "sort_by": "_score",
                                     "filter_only_dropship": True}),
            ("ProductById", None),
            ("searchShopQuery", {"keyword": word, "limit": 1, "offset": 0}),
            ("OrderListQuery", {"buyer_status": "any", "page": 1, "limit": 1, "dropship": True})):
        if fields is None and not sample:
            found[op] = "chưa thử, vì không tìm được sản phẩm nào để xem"
            continue
        try:
            result = await kho_truy_van.run_query(
                op, {"id": sample} if fields is None else {"query": query_string(fields)}, heal=False)
            found[op] = _FINE
        except Stop as stop:
            found[op] = str(stop)
            continue
        if op == "searchProductsQuery":
            rows = kho_truy_van.inside_list(result["value"], "products")
            if isinstance(rows, list) and rows and isinstance(rows[0], dict):
                sample = text(rows[0].get("id"))
    return found


def _today(perm, asked, rest):
    """What the owner can get done now, each with the first thing in its way."""
    jobs = {
        "tìm hàng để bán": ("readonly", asked["searchProductsQuery"], asked["ProductById"]),
        "lưu khách mới": ("safe", rest["danh_sach_tinh_quan_phuong"], rest["so_khach_da_luu"]),
        "lên đơn": ("full", asked["ProductById"], rest["so_khach_da_luu"], rest["tai_khoan_ban_hang"], asked["OrderListQuery"]),
        "xem tiền về": ("readonly", rest["tien_ve"])}
    out = {}
    for job, (level, *needs) in jobs.items():
        if tai_khoan.RANK[perm] < tai_khoan.RANK[level]:
            out[job] = (f"đang tắt, vì kết nối ở mức {tai_khoan.SCREEN_NAME[perm]}. Muốn bật, chủ tài khoản mở trang Kết nối, chọn "
                        f"TTS Dropship, bấm Sửa quyền rồi chọn {tai_khoan.SCREEN_NAME[level]}")
        else:
            out[job] = next((n for n in needs if n != _FINE), "làm được")
    return out


async def health(args, _):
    with tai_khoan.visiting() as visit:
        asked = await _try_queries()
        rest = {"danh_sach_tinh_quan_phuong": await _look("/v1/user/api/vi/locations.json"),
                "so_khach_da_luu": await _look(khach.CUSTOMERS, {"limit": 1}),
                "gio_hang": await _look(CART), "tai_khoan_ban_hang": await _look(PROFILE),
                "tien_ve": await _look(FINANCE["income"])}
        keys, ignored = tai_khoan.current_keys(visit), []
        kho_truy_van.operations(ignored=ignored)
        left = tai_khoan.time_text(tai_khoan.seconds_left(keys.access)) if tai_khoan.token_expiry(keys.access) else ""
        out = {"hom_nay_lam_duoc_gi": _today(keys.perm, asked, rest), "ket_noi": keys.label or keys.conn,
               "muc_quyen_ket_noi": keys.perm, "token_con_lai": left or "không đọc được hạn",
               "tu_gia_han": "có" if keys.refresh else "không, vì chưa có refresh_token", "graphql": asked, "rest": rest}
        return {**out, "ban_sua_cu_bi_bo_qua": ignored} if ignored else out

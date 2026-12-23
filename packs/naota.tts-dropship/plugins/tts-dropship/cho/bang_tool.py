"""The 20 tools as data: name, level, words for the model, inputs, and the function behind each."""

import sys
import traceback
from dataclasses import dataclass, field
from typing import Callable

from . import ban_hang, khach, kho_truy_van, len_don, tai_khoan
from .mang import Stop, choice, envelope, said_yes


def _of(kind, words="", **more):
    return {"type": kind, **more, **({"description": words} if words else {})}


def T(words=""):
    return _of("string", words)


def N(words=""):
    return _of("integer", words)


def B(words=""):
    return _of("boolean", words)


def O(words=""):
    return _of("object", words)


def rows(words="", of="object"):
    return _of("array", words, items={"type": of})


def one_of(values, words=""):
    return _of("string", words, enum=list(values))


@dataclass
class Tool:
    name: str
    level: str
    emoji: str
    words: str
    inputs: dict
    run: Callable
    required: list = field(default_factory=list)
    default: str = ""        # action when none is given
    writes_reply: bool = False

    @property
    def schema(self):
        return {"type": "object", "properties": self.inputs, "required": self.required}


_CONFIRM = B("Chỉ đặt true sau khi người dùng đã xem bản xem trước và đồng ý. Không có thì chỉ xem trước.")
_RAW = O("Nội dung gửi thẳng lên sàn do bạn tự viết. Chỉ dùng khi các trường khác không đủ.")
_LINE = ("Mỗi dòng: product_id, variant_id (mỗi màu, mỗi cỡ là một mã riêng), quantity (số nguyên), dropship_selling_price (giá "
         "bán cho khách, viết liền số).")

TOOLS = [
    # --- finding things to sell ---
    Tool("tts_products", "readonly", "🛍️",
         "Tìm và xem hàng dropship trên TTS (thitruongsi.com). action: search (tìm theo từ khoá, ngành, tỉnh, nhà cung cấp), get "
         "(chi tiết một sản phẩm, có danh sách phân loại), reviews (đánh giá), recent (vừa xem), collections (bộ sưu tập). Ba giá "
         "cần phân biệt: dropship_price là giá người bán trả cho nhà cung cấp, market_price là giá sàn gợi ý bán cho khách, "
         "dropship_profit là phần chênh giữa hai giá đó, chưa trừ phí ship. Mỗi màu hay cỡ có mã variant riêng.",
         {"action": one_of(("search", "get", "reviews", "recent", "collections"), "Mặc định search."),
          "keyword": T("Từ khoá tìm hàng."), "product_id": T("Mã sản phẩm, cần cho get và reviews."),
          "shop_id": T("Mã nhà cung cấp, để lọc."), "collection_id": T("Mã bộ sưu tập. Bỏ trống để xem trang bộ sưu tập."),
          "sort_by": one_of(("_score", "created_at", "total_sales", "dropship_profit", "price"),
                            "Xếp theo: độ khớp, hàng mới, bán chạy, tiền chênh, giá."),
          "ascending": B("true là xếp từ thấp lên cao."), "category_lv1": T("Ngành hàng lớn."),
          "category_lv2": T("Ngành hàng nhỏ."), "province": T("Tỉnh của nhà cung cấp."),
          "limit": N("Số kết quả mỗi trang, mặc định 20, tối đa 100."), "offset": N("Bỏ qua bao nhiêu kết quả đầu.")},
         ban_hang.products, default="search"),
    Tool("tts_suppliers", "readonly", "🏭",
         "Tìm và xem nhà cung cấp trên TTS. action: search (tìm), get (một nhà cung cấp), promotions (khuyến mãi đang chạy, mã "
         "của nó dùng cho price_rule_ids), following (đang theo dõi), check (có đang theo dõi không).",
         {"action": one_of(("search", "get", "promotions", "following", "check"), "Mặc định search."),
          "shop_id": T("Mã nhà cung cấp, cần cho get, promotions, check."), "keyword": T("Tên hoặc mặt hàng."),
          "province": T("Tỉnh, thành phố."), "limit": N("Mặc định 20, tối đa 100."), "offset": N()},
         ban_hang.suppliers, default="search"),
    Tool("tts_wishlist", "readonly", "💛",
         "Xem hàng đã lưu trên TTS. action: list (cả danh sách), check (một sản phẩm đã lưu chưa).",
         {"action": one_of(("list", "check"), "Mặc định list."), "product_id": T("Mã sản phẩm, cần cho check."),
          "limit": N("Mặc định 50, tối đa 200."), "offset": N()}, ban_hang.wishlist, default="list"),
    Tool("tts_wishlist_write", "safe", "💾", "Lưu một sản phẩm vào danh sách yêu thích trên TTS (add) hoặc bỏ lưu (remove).",
         {"action": one_of(("add", "remove"), "Mặc định add."), "product_id": T("Mã sản phẩm.")},
         ban_hang.wishlist_write, ["product_id"], default="add"),
    Tool("tts_supplier_follow", "safe", "🔔",
         "Đổi trạng thái theo dõi một nhà cung cấp. Sàn chỉ có một nút cho cả hai chiều: đang theo dõi thì thành bỏ, chưa theo dõi "
         "thì thành theo dõi. Vì vậy xem trước bằng tts_suppliers action=check.",
         {"shop_id": T("Mã nhà cung cấp.")}, ban_hang.follow, ["shop_id"]),

    # --- customer and address ---
    Tool("tts_customers", "readonly", "📇",
         "Khách và địa chỉ trên TTS. action: search (tìm theo số điện thoại hoặc tên), list (danh sách), parse_address (đọc nguyên "
         "tin nhắn của khách ra số điện thoại, tỉnh, quận, phường), check_address (kiểm ba tên tỉnh, quận, phường có đúng danh "
         "sách của sàn không), locations (danh sách tỉnh, hoặc quận và phường của một tỉnh). Với parse_address hãy dùng "
         "naota_tim_thay; san_tach_duoc chỉ để so, công cụ đó hay nhầm quận. chac_chan=false thì phải hỏi lại khách.",
         {"action": one_of(("search", "list", "parse_address", "check_address", "locations"), "Mặc định search."),
          "query": T("Số điện thoại hoặc tên khách."), "address": T("Nguyên văn tin nhắn có địa chỉ, cho parse_address."),
          "province": T("Tỉnh, thành phố."), "district": T("Quận, huyện."), "ward": T("Phường, xã."),
          "limit": N("Mặc định 20, tối đa 100."), "page": N("Trang, từ 1.")}, khach.customers_tool, default="search"),
    Tool("tts_customer_write", "safe", "➕",
         "Thêm khách (create), thêm địa chỉ cho khách (add_address), đặt địa chỉ mặc định (set_default) trên TTS. Khách đã lưu thì "
         "KHÔNG sửa, KHÔNG xoá được, nên chỉ lưu khi đã chắc tên, số điện thoại và địa chỉ. Tỉnh, quận, phường phải có trong danh "
         "sách của sàn. Số điện thoại đã có khách thì không tạo thêm, trả về khách đó.",
         {"action": one_of(("create", "add_address", "set_default"), "Mặc định create."), "name": T("Họ tên người nhận."),
          "phone": T("Số điện thoại."), "address1": T("Số nhà, tên đường."), "province": T("Tỉnh, thành phố."),
          "district": T("Quận, huyện."), "ward": T("Phường, xã."), "customer_id": T("Cần cho add_address và set_default."),
          "address_id": T("Cần cho set_default."),
          "allow_duplicate": B("Để trống. Chỉ đặt true sau khi đã báo cho người dùng biết khách nào đang dùng số này và chính họ nói vẫn muốn lưu thêm một khách mới."), "raw_body": _RAW},
         khach.write_tool, default="create"),

    # --- cart, fee, order ---
    Tool("tts_cart", "readonly", "🛒",
         "Xem giỏ hàng TTS. Giỏ có hàng của hai nhà cung cấp thì phải lên hai đơn, khách nhận hai gói và phí ship tính hai lần, nên hãy báo trước cho người dùng. Kết quả đã xếp sẵn hàng theo từng nhà.",
         {}, ban_hang.cart),
    Tool("tts_cart_update", "safe", "🔄",
         "Thêm hàng, đổi số lượng hoặc bỏ hàng khỏi giỏ TTS (quantity 0 là bỏ). Có product_id thì Naota kiểm phân loại và tự lấy giá "
         "gợi ý nếu chưa có giá bán. Giá bán thấp hơn giá nhập thì bị từ chối.",
         {"items": rows("Mỗi dòng: variant_id, quantity, nên có product_id, dropship_selling_price, có thể thêm note."),
          "raw_body": _RAW}, ban_hang.cart_update),
    Tool("tts_shipping_rates", "readonly", "🧮",
         "Hỏi phí ship cho hàng của một nhà cung cấp tới một địa chỉ đã lưu. Trả về rates (nguyên dòng của sàn, dùng làm shipping_rate "
         "khi lên đơn) và lua_chon (bản gọn để đọc cho người dùng).",
         {"shop_id": T("Mã nhà cung cấp."), "customer_address_id": T("address_id của khách."), "items": rows(_LINE),
          "payment_method": T("cod (thu hộ, mặc định) hoặc cách khác."), "raw_body": _RAW}, ban_hang.shipping_rates),
    Tool("tts_create_order", "full", "📦",
         "Lên ĐƠN THẬT trên TTS, có tiền thật và hàng gửi thật. Đơn đã lên thì không sửa được. Luôn hai bước: gọi không có confirm để "
         "xem trước, đọc lại cho người dùng, họ đồng ý rồi mới gọi lại y nguyên kèm confirm=true và preview_token. Bản xem trước "
         "dùng một lần, trong 30 phút. Cần: shop_id, line_items, customer_phone (thêm customer_address_id nếu khách có nhiều địa "
         "chỉ), shipping_rate. Đơn từ sàn khác (Shopee, TikTok Shop...): dùng marketplace và source_identifier, không cần người "
         "nhận và phí ship. Chỉ nói đã lên đơn khi ok=true và có ma_don. chua_ro=true nghĩa là đơn CÓ THỂ ĐÃ CÓ: không gửi lại "
         "bằng bất cứ cách nào. Chỉ chạy khi có người đang chat. Chatbot trả lời khách được đặt mức Được làm hết cũng lên đơn thật.",
         {"shop_id": T("Mã nhà cung cấp. Mỗi đơn một nhà cung cấp."), "line_items": rows(_LINE),
          "customer_phone": T("Số điện thoại của khách đã lưu."), "customer_id": T("Khi nhiều khách chung một số."),
          "customer_address_id": T("Khi khách có nhiều địa chỉ. Bỏ trống là địa chỉ mặc định."),
          "recipient_name": T("Tên người nhận khác, chỉ cho đơn này."),
          "shipping_address": O("Địa chỉ đã lưu trên sàn (có id), thay cho customer_address_id."),
          "shipping_rate": O("Đúng một dòng trong rates của tts_shipping_rates."),
          "dropshipper_pays_shipping": B("true: người bán trả ship. Mặc định khách trả."),
          "payment_method": T("Mặc định cod (thu hộ)."), "note": T("Lời dặn mà người gói hàng ở kho sẽ đọc, ví dụ gói chống vỡ. Chỉ ghi điều người dùng dặn, đừng ghi giá nhập, tiền lãi hay chuyện riêng của khách."),
          "price_rule_ids": rows("Mã khuyến mãi của nhà cung cấp.", of="string"),
          "cart_token": T("Bỏ trống, Naota tự lấy."), "source_name": T("Nguồn đơn, nếu cần ghi."),
          "marketplace": T("Tên sàn khác, ví dụ Shopee."), "source_identifier": T("Mã đơn bên sàn khác."),
          "orders": rows("Nhiều đơn trong một lần, mỗi phần tử có các trường như trên."), "raw_body": _RAW,
          "confirm": _CONFIRM, "preview_token": T("Mã của bản xem trước đã được đồng ý."),
          "allow_repeat": B("true: người dùng muốn thêm một đơn giống hệt đơn vừa lên. Chỉ người dùng quyết định."),
          "create_again_after_check": B("true: người dùng đã tự xem trên sàn, thấy đơn chưa rõ kết quả là chưa có, và muốn gửi "
                                        "lại. Chỉ người dùng quyết định.")},
         len_don.create_order, writes_reply=True),

    # --- orders already made ---
    Tool("tts_orders", "readonly", "📋",
         "Xem đơn TTS. action: list (danh sách, lọc theo buyer_status hoặc query), get (một đơn, có phần hoa hồng là tiền lãi thật), "
         "tracking (hành trình giao hàng).",
         {"action": one_of(("list", "get", "tracking"), "Mặc định list."), "order_id": T("Mã số đơn (id), cần cho get, tracking."),
          "buyer_status": one_of(ban_hang.BUYER_STATUS, "any: tất cả. wait_confirm: chờ xác nhận. wait_checkout: chờ thanh toán. "
                                 "wait_pickup: chờ lấy hàng. in_transit: đang giao. delivered: đã giao. wait_rate: chờ đánh giá. "
                                 "rated: đã đánh giá. cancelled: đã huỷ."),
          "query": T("Tìm theo mã đơn, tên hoặc số điện thoại."), "page": N("Trang, từ 1."),
          "limit": N("Mặc định 20, tối đa 100.")}, ban_hang.orders, default="list"),
    Tool("tts_cancel_order", "full", "↩️",
         "Huỷ một đơn TTS. Đơn đã huỷ không lấy lại được. Lần gọi đầu chỉ xem trước, người dùng đồng ý mới gọi lại với confirm=true.",
         {"order_id": T("Mã số đơn (id)."), "reason": T("Lý do huỷ."), "confirm": _CONFIRM},
         ban_hang.cancel_order, ["order_id", "reason"]),
    Tool("tts_order_action", "full", "🗣️",
         "Sau khi nhận hàng: rate (đánh giá 1 đến 5 sao) hoặc ticket (mở khiếu nại). Mỗi đơn chỉ đánh giá được một lần, không sửa "
         "được, và đánh giá xong thì tiền sàn đang giữ được chuyển đi. Lần gọi đầu chỉ xem trước.",
         {"action": one_of(("rate", "ticket")), "order_id": T("Mã số đơn (id)."),
          "rating": N("Số sao từ 1 đến 5. Bỏ trống là 5."), "content": T("Lời đánh giá."),
          "type": T("Loại khiếu nại, mặc định other."), "description": T("Mô tả khiếu nại."), "confirm": _CONFIRM,
          "raw_body": _RAW}, ban_hang.order_action, ["action", "order_id"]),

    # --- sales posts ---
    Tool("tts_listings", "readonly", "📰", "Xem các bài đăng bán của mình cho một sản phẩm trên TTS.",
         {"product_id": T("Mã sản phẩm.")}, ban_hang.listings, ["product_id"]),
    Tool("tts_listing_write", "safe", "✍️", "Tạo (create) hoặc sửa (update) bài đăng bán của mình cho một sản phẩm trên TTS.",
         {"action": one_of(("create", "update"), "Mặc định create."), "product_id": T("Cần cho create."),
          "post_id": T("Cần cho update."), "post": O("Nội dung bài đăng."), "raw_body": _RAW},
         ban_hang.listing_write, default="create"),
    Tool("tts_listing_delete", "full", "✂️",
         "Xoá một bài đăng bán trên TTS. Lần gọi đầu chỉ xem trước, người dùng đồng ý mới gọi lại với confirm=true.",
         {"post_id": T("Mã bài đăng."), "confirm": _CONFIRM}, ban_hang.listing_delete, ["post_id"]),

    # --- money and the state of the connection ---
    Tool("tts_finance", "readonly", "📈",
         "Xem tiền trên TTS, chỉ xem. action: income (thu nhập), wallet (giao dịch ví), wallet_types (các loại giao dịch), escrow "
         "(tiền sàn đang giữ), escrow_statuses, tax (thuế), banks (tài khoản ngân hàng đã lưu), withdraw_fee (phí rút), affiliate "
         "(giới thiệu), profile (hồ sơ), streak (chuỗi ngày bán), notifications (thông báo chưa xem). Naota không rút tiền được.",
         {"action": one_of(sorted(ban_hang.FINANCE), "Mặc định income."), "limit": T(), "page": T(), "from": T("Từ ngày."),
          "to": T("Đến ngày."), "month": T("Tháng."), "year": T("Năm.")}, ban_hang.finance, default="income"),
    Tool("tts_health_check", "readonly", "🔌",
         "Xem hôm nay làm được việc gì trên TTS: tìm hàng, lưu khách, lên đơn, xem tiền; việc nào chưa được thì vướng ở đâu. Không "
         "đổi gì trên sàn. Dùng khi có tool TTS báo lỗi.", {}, ban_hang.health),
    Tool("tts_graphql", "safe", "🔧",
         "Dành cho lúc sàn đổi cấu trúc dữ liệu mà Naota chưa tự sửa được. show: xem câu truy vấn đang dùng. introspect: hỏi sàn một "
         "kiểu dữ liệu có những trường nào. set: lưu câu truy vấn đã sửa. reset: quay về câu gốc. Chỉ nhận câu query để đọc.",
         {"action": one_of(("show", "introspect", "set", "reset"), "Mặc định show."),
          "type": T("Tên kiểu dữ liệu, cho introspect."), "operation": one_of(kho_truy_van.ROOTS), "doc": T("Câu query."),
          "root": T("Trường gốc của kết quả, nếu khác mặc định.")}, ban_hang.graphql, default="show"),
]
_BY_NAME = {tool.name: tool for tool in TOOLS}


async def run(name, args):
    """One call from start to end. Whatever happens, the reply is text and holds no key."""
    tool = _BY_NAME[name]
    args = args if isinstance(args, dict) else {}
    try:
        problem = tai_khoan.missing_setup()
        if problem:
            raise Stop(problem)
        with tai_khoan.visiting() as visit:
            if tool.writes_reply:
                reply = await tool.run(args, visit)
            else:
                allowed = tool.inputs.get("action", {}).get("enum")
                action = choice(args, "action", allowed, tool.default) if allowed else ""
                reply = envelope(await tool.run(args, action), warnings=visit.warnings)
    except Stop as stop:
        reply = f"ERROR: {stop}"
    except Exception as exc:  # noqa: BLE001 - a fault of ours must not look like an answer
        where = traceback.extract_tb(exc.__traceback__)[-1]
        print(f"[tts-dropship] {name}: {type(exc).__name__} at {where.name}:{where.lineno}", file=sys.stderr)
        reply = f"ERROR: Naota gặp lỗi khi chạy {name} ({type(exc).__name__})."
        if tool.level != "readonly" and (tool.level != "full" or said_yes(args, "confirm")):
            reply += " Không rõ việc đã làm tới đâu. Hãy mở trang của sàn kiểm tra trước, đừng làm lại ngay."
    return tai_khoan.hide_keys(reply)

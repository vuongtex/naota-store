"""Customers saved at the marketplace. The site can neither edit nor delete one, so a new customer
or address goes out only after its three place names were found in the site's own list."""

from . import cong, dia_chi
from .mang import Stop, inside, listing, mapping, page_number, said_yes, text, identifier

CUSTOMERS = "/v2/order/api/customers.json"
SEARCH = "/v2/order/api/customers/search.json"


# --- reading ---------------------------------------------------------------------------------------------
def address_card(a):
    return {"address_id": a.get("id"), "customer_id": a.get("customer_id"), "ten": a.get("name"),
            "sdt": dia_chi.phone(a.get("phone")), "so_nha_duong": a.get("address1"), "phuong_xa": a.get("ward"),
            "quan_huyen": a.get("province"), "tinh_thanh": a.get("city"), "mac_dinh": bool(a.get("default"))}


def addresses_of(customer):
    """Every saved address once, the default one first."""
    first = customer.get("default_address")
    rows = ([first] if isinstance(first, dict) and first else []) + [
        a for a in customer.get("addresses") or [] if isinstance(a, dict)]
    return list({str(a.get("id")): a for a in reversed(rows)}.values())[::-1]


def default_address(customer):
    first = customer.get("default_address")
    if isinstance(first, dict) and first:
        return first
    rows = addresses_of(customer)
    marked = [a for a in rows if a.get("default")]
    return marked[0] if marked else rows[0] if len(rows) == 1 else None


def customer_card(customer):
    chosen = default_address(customer)
    return {"customer_id": customer.get("id"), "ten": customer.get("name"), "sdt": dia_chi.phone(customer.get("phone")),
            "dia_chi_mac_dinh": address_card(chosen) if chosen else None,
            "cac_dia_chi": [address_card(a) for a in addresses_of(customer)]}


def _rows(answer):
    rows = inside(answer, "customers")
    if not isinstance(rows, list):
        raise Stop("Sàn trả về danh sách khách không đúng dạng, nên chưa biết khách đã có hay chưa. Hãy thử lại sau.")
    return [r for r in rows if isinstance(r, dict)]


async def search(query, limit=20):
    number = dia_chi.phone(query)
    asked = number if dia_chi.good_phone(number) else text(query)
    return _rows(await cong.fetch("GET", SEARCH, {"query": asked, "limit": limit}))


async def with_phone(number):
    """Customers that really carry this phone, on themselves or on an address."""
    rows = await search(number)
    found = [c for c in rows if number in {dia_chi.phone(x.get("phone")) for x in (c, *addresses_of(c))}]
    if not found and len(rows) >= 20:
        raise Stop("Sàn trả về quá nhiều khách nên chưa chắc số điện thoại này đã có hay chưa. Hãy tìm lại bằng tên khách và "
                   "dùng customer_id.")
    return found


async def customers_tool(args, action):
    if action == "locations":
        return await dia_chi.locations_tool(args)
    if action == "check_address":
        return await dia_chi.verify(args.get("province"), args.get("district"), args.get("ward"))
    if action == "parse_address":
        return await _read_message(text(args.get("address")) or text(args.get("query")))
    limit, page = page_number(args, "limit", 20, 100), page_number(args, "page", 1)
    if action == "list":
        answer = await cong.fetch("GET", CUSTOMERS, {"limit": limit, "page": page})
        rows = _rows(answer)
        total = inside(answer, "total")
        return {"total": len(rows) if total is None else total, "customers": list(map(customer_card, rows))}
    if not text(args.get("query")):
        raise Stop("Cần số điện thoại hoặc tên khách để tìm (query).")
    rows = await search(args.get("query"), limit)
    return {"so_khach": len(rows), "customers": list(map(customer_card, rows))}


async def _read_message(message):
    if not message:
        raise Stop("Cần nguyên văn tin nhắn có địa chỉ của khách (address).")
    ours = await dia_chi.scan(message)
    outcome = await cong.send("PUT", "/v2/order/api/address_parse.json", {"address": message})
    theirs = outcome.data if outcome.done and isinstance(outcome.data, dict) else {"loi": outcome.sentence()}
    out = {"naota_tim_thay": ours, "san_tach_duoc": theirs, "sdt_trong_tin": dia_chi.phones_in(message)}
    their_district = text(inside(theirs, "province"))
    if ours["quan"] and their_district and not dia_chi.same_place(ours["quan"], their_district):
        out["CANH_BAO"] = (f"Hai cách đọc ra hai quận khác nhau: Naota đọc là {ours['quan']}, công cụ của sàn đọc là "
                           f"{their_district}. Hãy xem lại tin nhắn và hỏi khách cho chắc trước khi lưu địa chỉ.")
    return out


# --- writing -----------------------------------------------------------------------------------------------
async def _checked_place(city, province, ward):
    found = await dia_chi.verify(city, province, ward)
    if found["ok"]:
        return {"city": found["tinh"], "province": found["quan"], "ward": found["phuong"]}
    names = next((v for k, v in found.items() if k.startswith("ung_vien")), [])
    raise Stop(f"Chưa lưu gì, vì {found['can_hoi_lai']} không khớp danh sách của sàn. Khách đã lưu thì không sửa được, nên "
               f"cần hỏi lại cho đúng. Các tên có thể chọn: {', '.join(names[:40])}.")


def _checked_phone(value):
    number = dia_chi.phone(value)
    if not dia_chi.good_phone(number):
        raise Stop("Số điện thoại của khách không đúng. Số di động có 10 chữ số, bắt đầu bằng 0. Chưa lưu gì.")
    return number


def _needed(args, key, label):
    value = text(args.get(key))
    if not value:
        raise Stop(f"Thiếu {label} ({key}). Chưa lưu gì.")
    return value


async def _new_address(args):
    return {"address1": _needed(args, "address1", "số nhà và tên đường"),
            **await _checked_place(args.get("province"), args.get("district"), args.get("ward")),
            "name": _needed(args, "name", "tên người nhận"), "phone": _checked_phone(args.get("phone"))}


async def _hand_made_customer(raw):
    customer = dict(raw.get("customer") if isinstance(raw.get("customer"), dict) else raw)
    _needed(customer, "name", "tên khách")
    customer["phone"] = _checked_phone(customer.get("phone"))
    rows = listing(customer, "addresses") or []
    if not rows or not all(isinstance(a, dict) for a in rows):
        raise Stop("raw_body của khách mới phải có danh sách addresses. Chưa lưu gì.")
    customer["addresses"] = [await _hand_made_address(a) for a in rows]
    return customer


async def _hand_made_address(address):
    _needed(address, "address1", "số nhà và tên đường")
    return {**address, **await _checked_place(address.get("city"), address.get("province"), address.get("ward"))}


async def write_tool(args, action):
    raw = mapping(args, "raw_body")
    if action == "set_default":
        who = identifier(args.get("customer_id"), "customer_id")
        where = identifier(args.get("address_id"), "address_id")
        answer = await cong.fetch("PUT", f"/v2/order/api/customers/{who}/addresses/{where}/default.json", body={})
        saved = inside(answer, "customer_address")
        return {"da_dat_mac_dinh": True, "dia_chi": address_card(saved) if isinstance(saved, dict) else answer}

    if action == "add_address":
        who = identifier(args.get("customer_id"), "customer_id")
        if raw:
            address = await _hand_made_address(dict(raw.get("address") if isinstance(raw.get("address"), dict) else raw))
        else:
            address = await _new_address(args)
        answer = await cong.fetch("POST", f"/v2/order/api/customers/{who}/addresses.json",
                                  body={"address": {**address, "customer_id": who, "dropship": True}})
        saved = inside(answer, "customer_address")
        return {"da_them": True, "dia_chi": address_card(saved) if isinstance(saved, dict) else answer}

    if raw:
        customer = await _hand_made_customer(raw)
    else:
        address = await _new_address(args)
        first, _, rest = address["name"].partition(" ")
        customer = {"name": address["name"], "phone": address["phone"], "first_name": first, "last_name": rest.strip(),
                    "addresses": [address]}
    if not said_yes(args, "allow_duplicate"):
        known = await with_phone(customer["phone"])   # a failed look-up raises, so nothing is made
        if known:
            return {"da_tao": False, "ly_do": "Số điện thoại này đã có khách. Dùng khách đó, hoặc add_address nếu là địa chỉ mới.",
                    "khach_da_co": list(map(customer_card, known))}
    answer = await cong.fetch("POST", CUSTOMERS, body={"customer": {**customer, "dropship": True}})
    saved = inside(answer, "customer")
    return {"da_tao": True, "khach": customer_card(saved) if isinstance(saved, dict) else answer}

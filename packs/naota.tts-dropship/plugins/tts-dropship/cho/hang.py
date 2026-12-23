"""Goods as they stand at the marketplace now: variants, supplier price, suggested price, stock."""

from dataclasses import dataclass

from . import kho_truy_van
from .mang import Stop, dong, identifier, money, text, whole

MOST = 100000


@dataclass
class Line:
    product_id: str
    variant_id: str
    quantity: int
    price: float
    cost: float
    stock: "int | None"
    title: str
    variant: str
    shop_id: str
    shop_name: str
    dropship: bool


def quantity_of(line, low=1):
    number = whole(line.get("quantity"))
    if number is None or not low <= number <= MOST:
        raise Stop(f"Số lượng phải là số nguyên từ {low} đến {MOST}. Chưa gửi gì lên sàn.")
    return number


def price_of(line):
    """The selling price, or None when the line has none."""
    value = line.get("dropship_selling_price")
    if value is None or value == "":
        return None
    amount = money(value)
    if amount is None or amount <= 0:
        raise Stop("Giá bán (dropship_selling_price) phải là số lớn hơn 0, viết liền không dấu chấm, ví dụ 150000. "
                   "Chưa gửi gì lên sàn.")
    return amount


def each_line(rows, label):
    if not rows:
        raise Stop(f"Thiếu danh sách hàng ({label}).")
    for row in rows:
        if not isinstance(row, dict):
            raise Stop(f"Có dòng trong {label} không đọc được. Mỗi dòng phải có mã sản phẩm, mã phân loại, số lượng và giá. "
                       "Chưa gửi gì, để không thiếu hàng.")
    return rows


class Shelf:
    """Looks each product up once per call."""

    def __init__(self):
        self._have = {}

    async def product(self, product_id):
        if product_id not in self._have:
            result = await kho_truy_van.ask("ProductById", {"id": product_id})
            found = result["value"]
            if not isinstance(found, dict) or not found:
                raise Stop(f"Không tìm thấy sản phẩm {product_id} trên sàn.")
            self._have[product_id] = found
        return self._have[product_id]

    async def line(self, row, suggested=False):
        """A checked line. suggested=True: a missing price becomes the site's suggested one."""
        product_id = identifier(row.get("product_id"), "product_id (mã sản phẩm)")
        variant_id = identifier(row.get("variant_id"), "variant_id (mã phân loại)")
        quantity = quantity_of(row)
        price = price_of(row)
        product = await self.product(product_id)
        variants = kho_truy_van.inside_list(product, "variants")
        variants = [v for v in variants if isinstance(v, dict)] if isinstance(variants, list) else []
        variant = next((v for v in variants if str(v.get("id")) == variant_id), None)
        name = text(product.get("title")) or product_id
        if variant is None:
            known = "; ".join(f"{text(v.get('title'))}: {v.get('id')}" for v in variants[:20])
            raise Stop(f"{name} không có phân loại {variant_id}. Các phân loại đang có: {known or 'không đọc được'}.")
        kind = text(variant.get("title")) or variant_id
        cost = money(variant.get("dropship_price"))
        if cost is None or cost <= 0:
            raise Stop(f"Không đọc được giá nhập của {name} ({kind}), nên chưa tính được lãi lỗ. Chưa gửi gì.")
        if price is None and suggested:
            price = money(variant.get("market_price"))
        if not price:
            raise Stop(f"Chưa có giá bán cho {name} ({kind}). Điền dropship_selling_price.")
        if price < cost:
            raise Stop(f"Giá bán {dong(price)} của {name} ({kind}) thấp hơn giá nhập {dong(cost)}. Bán vậy là lỗ nên Naota "
                       "không gửi.")
        shop = product.get("shop") if isinstance(product.get("shop"), dict) else {}
        return Line(product_id, variant_id, quantity, price, cost, whole(variant.get("inventory_quantity")), name, kind,
                    text(product.get("shop_id")) or text(shop.get("id")), text(shop.get("name")),
                    product.get("can_dropship") is not False)

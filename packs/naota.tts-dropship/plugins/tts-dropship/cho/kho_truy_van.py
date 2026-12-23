"""The four questions Naota asks the site through GraphQL, and how they are repaired.

The site changes its schema without telling anyone. A repair may only leave a field out, or follow
a field that the schema shows inside (or outside) one wrapper. It never invents a name."""

import json
import os
import re
import secrets
import threading

from . import cong, ngu_phap, tai_khoan
from .mang import Stop, anywhere, inside, san, text

REVISION = "1.1.0"   # stamp on stored repairs; another stamp means "made for another query"
ROOTS = {"searchProductsQuery": "searchProducts", "ProductById": "product", "searchShopQuery": "searchShops",
         "OrderListQuery": "orders"}

_SELECT = {
    "ProductById": """
        id id_number title url unit_name features
        dropship_price market_price dropship_profit dropship_selling_price_min
        available can_dropship dropship_status allow_purchase
        category_lv1 category_lv2 sales rating_avg rating_count
        image { src }
        options { name values }
        prices { start_quantity end_quantity price }
        variants { id sku title option1 option2 option3 inventory_quantity
                   dropship_price market_price dropship_profit dropship_selling_price_min }
        shop_id
        shop { id name slug phone_number full_address district { name } province { name }
               rating_avg response_rate total_dropship_products }""",
    "searchProductsQuery": """
        total
        products { id product_id title slug image_thumb unit_name
                   dropship_price market_price dropship_profit price min_order_quantity
                   can_dropship stock total_sales rating_avg rating_count
                   shop_id shop { name city response_rate } }""",
    "searchShopQuery": """
        total
        shops { id name slug logo mall address province city main_products
                total_products total_sales rating_avg rating_count response_rate }""",
    "OrderListQuery": """
        extensions { totalItems totalPages currentPage currentLimit }
        items { id name order_number created_at
                status status_label confirm_status financial_status fulfillment_status
                shipment_status shipment_status_text
                source_name source_identifier payment_method
                total_price total_dropship_supplier_price dropship_profit dropship_promo_bonus escrow_release_at
                rated_at rate_expires_at
                shop_id shop { name }
                customer { id name phone }
                shipping_address { name phone address1 ward province city }
                shipping { carrier price pay_by bill_of_lading { bill_of_lading } }
                line_items { product_id variant_id title variant_title quantity price dropship_price } }""",
}
_INPUT = {"ProductById": "id"}   # the others take one encoded `query` string


def bundled():
    found = {"revision": REVISION}
    for op, root in ROOTS.items():
        name = _INPUT.get(op, "query")
        doc = f"query {op}(${name}: String!) {{ {root}({name}: ${name}) {{ {' '.join(_SELECT[op].split())} }} }}"
        found[op] = {"doc": doc, "root": root}
    return found


# --- repairs on disk ---------------------------------------------------------------------------------------
_disk = threading.Lock()


def repair_file(ctx=None):
    folder = ctx.data_dir if ctx is not None else san.data_dir()
    return folder / "graphql.json"


def _saved(ctx=None):
    try:
        found = json.loads(repair_file(ctx).read_text("utf-8"))
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


def _usable_repair(op, entry):
    """{"doc", "root"} of a stored repair, or None when it is stale or not one plain query."""
    if not isinstance(entry, dict) or text(entry.get("revision", entry.get("_ban"))) != REVISION:
        return None
    doc = entry.get("doc")
    if isinstance(doc, list):
        doc = "\n".join(map(str, doc))
    parsed = ngu_phap.split_document(doc) if isinstance(doc, str) else None
    root = text(entry.get("root")) or ROOTS[op]
    if parsed is None or root not in [node[0] for node in parsed[1]]:
        return None
    return {"doc": doc, "root": root}


def operations(ctx=None, ignored=None):
    found = bundled()
    for op, entry in _saved(ctx).items():
        if op not in ROOTS:
            continue
        repair = _usable_repair(op, entry)
        if repair:
            found[op] = repair
        elif ignored is not None:
            ignored.append(op)
    return found


def _write(content):
    path = repair_file()
    part = path.with_name(f"graphql.{secrets.token_hex(4)}.part")
    part.write_text(json.dumps(content, ensure_ascii=False, indent=1), "utf-8")
    os.replace(part, path)


def remember(op, doc, root):
    with _disk:
        content = _saved()
        content[op] = {"doc": doc, "revision": REVISION, **({} if root == ROOTS[op] else {"root": root})}
        _write(content)


def forget(op=None):
    with _disk:
        content = _saved()
        if op and set(content) - {op}:
            content.pop(op, None)
            _write(content)
        else:
            repair_file().unlink(missing_ok=True)


# --- asking ----------------------------------------------------------------------------------------------------
_REJECTED = re.compile(r"cannot query field|must have a selection of subfields|must not have a selection", re.I)
_BAD_VALUE = re.compile(r"\bvariable\b|\bargument\b|invalid value|expected (type|value)", re.I)


def is_shape_error(errors):
    for error in errors or []:
        said = text(error.get("message")) if isinstance(error, dict) else text(error)
        if _REJECTED.search(said):
            return True
        code = (error.get("extensions") or {}).get("code") if isinstance(error, dict) else ""
        if code == "GRAPHQL_VALIDATION_FAILED" and not _BAD_VALUE.search(said):
            return True
    return False


async def _ask(op, doc, variables):
    """(data, errors)"""
    outcome = await cong.send("POST", cong.GRAPHQL, body={"operationName": op, "variables": variables, "query": doc})
    answer = outcome.data
    explained = outcome.kind == "denied" and isinstance(answer, dict) and answer.get("errors")
    if not outcome.done and not explained:   # some servers report a rejected query as HTTP 400
        raise Stop(outcome.sentence())
    if not isinstance(answer, dict):
        raise Stop("Sàn trả lời không đúng dạng. Hãy thử lại sau.")
    data = answer.get("data")
    return (data if isinstance(data, dict) else {}), (answer.get("errors") or [])


async def run_query(op, variables, heal=True):
    """{"root", "value", "healed"}: the value under the root field, and what was repaired."""
    entry = operations()[op]
    doc, root = entry["doc"], entry["root"]
    data, errors = await _ask(op, doc, variables)
    healed = ""
    if errors and data.get(root) is None and is_shape_error(errors):
        if not heal:
            raise Stop("Sàn đã đổi cấu trúc dữ liệu. Naota sẽ tự sửa câu truy vấn này ở lần dùng tới.")
        fixed, left_out = await _Repair().document(doc)
        if fixed:
            again, errors = await _ask(op, fixed, variables)
            if again.get(root) is not None or not errors:
                data = again
                healed = "Sàn đã đổi cấu trúc dữ liệu nên Naota tự sửa câu truy vấn. "
                healed += ("Không còn đọc được: " + ", ".join(left_out[:12]) + ".") if left_out else ""
                try:
                    remember(op, fixed, root)
                except OSError:
                    healed += " Chưa ghi nhớ được bản sửa."
    if errors and data.get(root) is None:
        said = tai_khoan.scrub("; ".join(text(e.get("message")) for e in errors[:3] if isinstance(e, dict)))
        hint = (" Sàn đã đổi cấu trúc dữ liệu và Naota chưa tự sửa được. Dùng tts_graphql (introspect rồi set) để sửa."
                if is_shape_error(errors) else "")
        raise Stop(f"Sàn báo lỗi khi đọc dữ liệu: {said or 'không rõ lý do'}.{hint}")
    return {"root": root, "value": data.get(root), "healed": healed}


async def ask(op, variables):
    return await san.get("_run_query")(op, variables)


def handed_on(result):
    """The site's data under its own root name, as the tools return it."""
    out = {result["root"]: result["value"]}
    if result["healed"]:
        out["_naota_tu_sua"] = result["healed"]
    return out


# --- repair -------------------------------------------------------------------------------------------------------
_SCHEMA_DOC = ("query TypeShape($name: String!) { __type(name: $name) { name kind fields { name type { kind name "
               "ofType { kind name ofType { kind name ofType { kind name } } } } } } }")


async def type_shape(name):
    """{field: (type name, has fields of its own)}, or None when the site knows no such type."""
    data, _ = await _ask("TypeShape", _SCHEMA_DOC, {"name": name})
    shape = data.get("__type")
    if not isinstance(shape, dict):
        return None
    found = {}
    for item in shape.get("fields") or []:
        kind = item.get("type") or {}
        while isinstance(kind.get("ofType"), dict):
            kind = kind["ofType"]
        found[item.get("name")] = (kind.get("name"), kind.get("kind") in ("OBJECT", "INTERFACE", "UNION"))
    return found


class _Repair:
    def __init__(self):
        self.seen = {}
        self.left_out = []

    async def shape(self, name):
        if name not in self.seen:
            if len(self.seen) >= 40:
                return {}
            self.seen[name] = await type_shape(name) or {}
        return self.seen[name]

    async def document(self, doc):
        header, nodes = ngu_phap.split_document(doc)
        kept = await self.fit(nodes, "Query", "")
        if not kept or [n[0] for n in kept] != [n[0] for n in nodes]:
            return None, self.left_out   # the root itself is gone: that takes a person
        return f"{header} {{ {ngu_phap.render(kept)} }}", self.left_out

    async def fit(self, nodes, type_name, path):
        """The part of `nodes` that `type_name` still offers, with moved groups followed."""
        known = await self.shape(type_name)
        kept, gone = [], []
        for name, given, children in nodes:
            if name not in known:
                gone.append((name, given, children))
                continue
            inner, has_fields = known[name]
            if not has_fields:
                kept.append((name, given, None))
            elif children:
                part = await self.fit(children, inner, f"{path}{name}.")
                if part:
                    kept.append((name, given, part))
            else:
                self.left_out.append(path + name)
        # Nothing at all fits: the whole selection may have moved into one new wrapper.
        moved_together = not kept
        for node in gone:
            if not (await self._follow_in(node, known, kept, moved_together, path)
                    or await self._follow_out(node, known, kept, path)):
                self.left_out.append(path + node[0])
        return kept

    async def _follow_in(self, node, known, kept, together, path):
        """The field now sits inside exactly one object field of the same type."""
        name, given, children = node
        if not children and not together:
            return False   # a lone value of the same name elsewhere may mean something else
        homes = []
        for field, (inner, has_fields) in known.items():
            target = (await self.shape(inner)).get(name) if has_fields else None
            if target is None or target[1] != bool(children):
                continue
            if children and not {c[0] for c in children} & set(await self.shape(target[0])):
                continue
            homes.append((field, inner))
        if len(homes) != 1:
            return False
        field, inner = homes[0]
        part = await self.fit([node], inner, f"{path}{field}.")
        if not part:
            return False
        for at, (other, args, inside_it) in enumerate(kept):
            if other == field:
                kept[at] = (other, args, inside_it + [p for p in part if p[0] not in {c[0] for c in inside_it}])
                return True
        kept.append((field, "", part))
        return True

    async def _follow_out(self, node, known, kept, path):
        """The wrapper is gone and its content now lies one level higher."""
        children = node[2] or []
        there = [c for c in children if c[0] in known and c[0] not in {k[0] for k in kept}]
        if len(there) < 2 and not any(c[2] for c in there):
            return False
        part = await self.fit(children, (await self._name_of(known)), path) if there else []
        kept.extend(p for p in part if p[0] not in {k[0] for k in kept})
        return bool(part)

    async def _name_of(self, known):
        return next(name for name, shape in self.seen.items() if shape is known)


# --- the tool ---------------------------------------------------------------------------------------------------------
def store_repair(op, doc, root):
    parsed = ngu_phap.split_document(doc)
    if parsed is None:
        raise Stop("Chỉ lưu được đúng một câu query để đọc dữ liệu, không có mutation, bí danh (alias), fragment hay "
                   "directive. Chưa lưu gì.")
    if ngu_phap.operation_name(doc) != op:
        raise Stop(f"Tên trong câu truy vấn phải là {op}. Chưa lưu gì.")
    names = [node[0] for node in parsed[1]]
    root = root or (ROOTS[op] if ROOTS[op] in names else names[0])
    if root not in names:
        raise Stop(f"Câu truy vấn không có trường gốc {root}. Chưa lưu gì.")
    remember(op, doc, root)
    return root


def inside_list(value, key):
    """The rows under `key`, also after a repair moved them."""
    if isinstance(value, list):
        return value
    found = inside(value, key) if isinstance(value, dict) else None
    return found if found is not None else anywhere(value, key)

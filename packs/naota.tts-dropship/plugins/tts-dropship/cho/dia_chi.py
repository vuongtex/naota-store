"""Vietnamese addresses and phone numbers as people type them in a chat.

A wrong ward is a lost parcel, so every finding is either sure or a question. The reader compares
whole words, never pieces of them: "Q.10" cannot be taken for "Q.1"."""

import re
import unicodedata
from dataclasses import dataclass, field

from . import cong, tai_khoan
from .mang import Stop, inside, san, text


# --- phones ---------------------------------------------------------------------------------------------
def phone(value):
    """0xxxxxxxxx for every way of writing a Vietnamese number."""
    digits = re.sub(r"[^0-9]", "", text(value))
    if digits.startswith("0084"):
        digits = digits[2:]
    if digits.startswith("84") and len(digits) >= 11:
        digits = "0" + digits[2:].lstrip("0")
    return digits


def good_phone(number):
    return bool(re.fullmatch(r"0[35789][0-9]{8}|02[0-9]{9}", number))


_GAP = r"[\s.\-]?"
_PHONE = re.compile(
    rf"(?<![0-9])(?:(?:\+|00)?84{_GAP}(?:\(0\)|0)?{_GAP}|\(?0\)?{_GAP})"
    rf"(?:2(?:{_GAP}[0-9]){{9}}|[35789](?:{_GAP}[0-9]){{8}})(?![0-9])")


def phones_in(message):
    return list(dict.fromkeys(phone(m.group()) for m in _PHONE.finditer(message)))


# --- words -----------------------------------------------------------------------------------------------
def _plain(value):
    marks = unicodedata.normalize("NFD", value.lower().replace("đ", "d"))
    return "".join(c for c in marks if not unicodedata.combining(c))


def _pieces(value):
    """[(plain word, word as typed)], with "q3" and "f.9" opened up."""
    typed = re.sub(r"[^\w]|_", " ", unicodedata.normalize("NFC", value.lower()))
    out = []
    for word in typed.split():
        plain = _plain(word)
        glued = re.fullmatch(r"(quan|phuong|q|p|f)([0-9]+)", plain)
        if glued:
            out += [(glued[1], word[:len(glued[1])]), (glued[2], glued[2])]
        else:
            out.append((plain, word))
    for at in range(1, len(out)):
        before, number = out[at - 1][0], out[at][0]
        if number.isdigit() and before in ("q", "p", "f", "quan", "phuong"):
            if before == "f":
                out[at - 1] = ("p", "p")
            number = number.lstrip("0") or "0"
            out[at] = (number, number)
    return out


def fold(value):
    return " ".join(plain for plain, _ in _pieces(str(value or "")))


def _accents_agree(typed, official):
    """Typed without accents agrees with all; typed with accents must carry the same ones, wherever
    the tone mark was put (hoà and hòa)."""
    if typed.isascii():
        return True
    return sorted(unicodedata.normalize("NFD", typed)) == sorted(unicodedata.normalize("NFD", official))


_KINDS = {("tinh",): "tinh", ("tp",): "tp", ("thanh", "pho"): "tp", ("quan",): "q", ("q",): "q", ("huyen",): "h",
          ("h",): "h", ("thi", "xa"): "tx", ("tx",): "tx", ("phuong",): "p", ("p",): "p", ("xa",): "x", ("x",): "x",
          ("thi", "tran"): "tt", ("tt",): "tt"}


def _kind_before(words, at):
    """(kind, where its words start) of the kind word that ends just before position `at`."""
    for size in (2, 1):
        kind = _KINDS.get(tuple(words[at - size:at])) if at >= size else None
        if kind:
            return kind, at - size
    return "", at


def split_kind(name):
    words = fold(name).split()
    for size in (2, 1):
        kind = _KINDS.get(tuple(words[:size]))
        if kind and len(words) > size:
            return kind, " ".join(words[size:])
    return "", " ".join(words)


# --- the site's list ----------------------------------------------------------------------------------------
@dataclass(eq=False)
class Unit:
    name: str
    parent: "Unit | None" = None
    parts: list = field(default_factory=list)
    spellings: list = field(default_factory=list)   # [[(plain, typed)]] without the kind word
    kind: str = ""

    def __post_init__(self):
        self.kind, bare = split_kind(self.name)
        self.spellings = [_pieces(self.name)[-len(bare.split()):]] if bare else []


# Rule: a name people write for the PROVINCE instead of its official one, that can mean no other
# province: half of a double name, the old or spoken spelling, initials with one meaning ("qn", "bd",
# "đn" have several and are left out). A well-known city is not here, it is a district of its own.
# The name run together ("binhduong") is added for every province by _grow.
_EVERYDAY = {
    "ho chi minh": ("sài gòn", "saigon", "sg", "hcm", "tphcm", "hcmc"),
    "ha noi": ("hn", "tphn"),
    "hai phong": ("hp", "tphp"),
    "da nang": ("tpdn",),
    "can tho": ("tpct",),
    "thua thien hue": ("huế", "tt huế", "tth"),
    "hue": ("thừa thiên huế", "tt huế", "tth"),
    "ba ria vung tau": ("vũng tàu", "bà rịa", "brvt", "br vt"),
    "dak lak": ("đắc lắc", "đắc lắk", "đắk lắc"),
    "dak nong": ("đắc nông",),
    "bac kan": ("bắc cạn", "bắc cản"),
    "kon tum": ("công tum",),
    "gia lai": ("gia lay",),
    "lao cai": ("lào kay",),
    "ca mau": ("cà mâu",),
    "binh phuoc": ("sông bé",),
}


def _grow(locations):
    provinces = []
    for group in locations if isinstance(locations, list) else [locations]:
        for name, districts in (group.items() if isinstance(group, dict) else ()):
            province = Unit(str(name))
            for everyday in _EVERYDAY.get(" ".join(w for w, _ in province.spellings[0]), ()) if province.spellings else ():
                province.spellings.append(_pieces(everyday))
            together = "".join(w for w, _ in province.spellings[0]) if province.spellings else ""
            if together:
                province.spellings.append([(together, together)])
            for district_name, wards in (districts.items() if isinstance(districts, dict) else ()):
                district = Unit(str(district_name), province)
                district.parts = [Unit(str(w.get("name") if isinstance(w, dict) else w), district) for w in wards or []]
                province.parts.append(district)
            provinces.append(province)
    return provinces


_kept = {}   # account key -> (when, provinces)


async def provinces():
    with tai_khoan.visiting() as visit:
        have = _kept.get(visit.account)
        if have and san.ticks() - have[0] < 86400:
            return have[1]
        answer = await cong.fetch("GET", "/v1/user/api/vi/locations.json")
        grown = _grow(inside(answer, "locations") or [])
        if not grown:
            raise Stop("Chưa lấy được danh sách tỉnh, quận, phường của sàn. Hãy thử lại sau.")
        _kept[visit.account] = (san.ticks(), grown)
        return grown


# --- finding names in a message ---------------------------------------------------------------------------------
# Rule: words that open a line below the ward (road, alley, hamlet, estate, building) or a landmark.
# The name right after one of them names that road or place, not the district or ward.
_STREET = {
    "duong", "dg", "d", "pho", "lo", "ql", "tl", "hl", "dt", "so",             # roads: "đại lộ", "quốc lộ" end in "lộ"
    "hem", "ngo", "ngach", "kiet", "xet", "xuyet",                             # alleys, by region
    "to", "ap", "thon", "xom", "buon", "khom", "khu", "kp", "kdc", "kdt", "kcn", "ccn",   # hamlets and estates
    "chung", "cc", "toa", "lau", "tang", "block", "nha",                       # buildings
    "cho", "cau", "gan", "truong",                                             # landmarks
}


@dataclass
class _Hit:
    unit: Unit
    start: int      # kind word included
    name_at: int
    end: int
    kind: str       # "" when only the bare name was written
    accents: bool


class _Message:
    def __init__(self, message):
        self.words, self.typed, self.part_of, self.part_start = [], [], [], []
        parts = [p for p in re.split(r"[,;\n|]+", message) if p.strip()]
        for number, part in enumerate(parts):
            begin = len(self.words)
            for plain, typed in _pieces(part):
                self.words.append(plain)
                self.typed.append(typed)
                self.part_of.append(number)
                self.part_start.append(begin)
        self.several = len(parts) > 1
        self.free = [True] * len(self.words)

    def take(self, hit):
        for at in range(hit.start, hit.end):
            self.free[at] = False

    def give_back(self, hit):
        for at in range(hit.start, hit.end):
            self.free[at] = True

    def _is_street(self, at, ward):
        """The bare name at `at` belongs to a street line such as "15 Trần Phú"."""
        begin = self.part_start[at]
        if at == begin:
            return False
        before = self.words[at - 1]
        if any(c.isdigit() for c in before) and not _kind_before(self.words, at - 1)[0] or before in _STREET:
            return True
        opener = self.words[begin]
        return ward and self.several and (opener in _STREET or opener[0].isdigit())

    def hits(self, units, kinds):
        found = []
        for unit in units:
            for spelling in unit.spellings:
                size = len(spelling)
                for at in range(len(self.words) - size + 1):
                    if self.words[at:at + size] != [w for w, _ in spelling] or not all(self.free[at:at + size]):
                        continue
                    if self.part_of[at] != self.part_of[at + size - 1]:
                        continue
                    kind, start = _kind_before(self.words, at)
                    if start < self.part_start[at] or not all(self.free[start:at]):
                        kind, start = "", at
                    if kind and kind not in kinds:
                        continue   # "phường Hải Châu" says nothing about the district Hải Châu
                    if not kind and (spelling[0][0].isdigit() or self._is_street(at, "p" in kinds)):
                        continue
                    agree = all(map(_accents_agree, self.typed[at:at + size], [t for _, t in spelling]))
                    found.append(_Hit(unit, start, at, at + size, kind, agree))
        return [h for h in found if not any(
            o.name_at <= h.name_at and h.end <= o.end and o.end - o.name_at > h.end - h.name_at for o in found)]


def _narrow(hits):
    """Hits that remain after a kind word beats a bare name and, on the same words, the right kind and
    the right accents beat the others."""
    hits = [h for h in hits if h.kind] or hits
    out = []
    for hit in hits:
        rivals = [h for h in hits if (h.name_at, h.end) == (hit.name_at, hit.end)]
        for good in (lambda h: h.accents, lambda h: h.kind == h.unit.kind):
            better = [h for h in rivals if good(h)]
            rivals = better or rivals
        if any(h is hit for h in rivals):
            out.append(hit)
    return out


def _units(hits):
    return list({id(h.unit): h.unit for h in hits}.values())


def _names(units, top=80):
    return [u.name for u in units[:top]]


def read_address(message, country):
    """What `naota_tim_thay` holds."""
    for number in _PHONE.findall(message):
        message = message.replace(number, " ")
    said = _Message(message)
    out = {"tinh": None, "quan": None, "phuong": None, "chac_chan": False}
    ask = []

    # Province. The words are looked up in the whole country, the districts decide between two.
    found = _narrow([h for h in said.hits(country, ("tinh", "tp")) if h.accents or h.kind])
    if len(_units(found)) > 1:
        backed = [h for h in found if any(d.kind for d in said.hits(h.unit.parts, ("q", "h", "tx", "tp")))]
        found = backed or found
    choices = _units(found)
    province = choices[0] if len(choices) == 1 else None
    if province:
        spent = max(found, key=lambda h: (h.end - h.name_at, h.end))
        said.take(spent)
        out["tinh"] = province.name
    elif choices:
        out["ung_vien_tinh"] = _names(choices)
        ask.append("tỉnh hoặc thành phố")

    # District.
    pool = [d for p in ([province] if province else choices or country) for d in p.parts]
    kinds = ("q", "h", "tx", "tp")
    found = _narrow(said.hits(pool, kinds))
    if not found and province:   # "TP Bắc Ninh" names the province and also its own city
        said.give_back(spent)
        found = _narrow([h for h in said.hits(pool, kinds) if h.kind])
        if not found:
            said.take(spent)
    choices = _units(found)
    district = choices[0] if len(choices) == 1 else None
    if district:
        best = max(found, key=lambda h: h.end - h.start)
        said.take(best)
        out["quan"] = district.name
        if not best.accents:
            ask.append("quận hoặc huyện (chữ có dấu không khớp hẳn)")
        if province is None:
            province = district.parent
            out["tinh"] = province.name
            out.pop("ung_vien_tinh", None)
            ask = [a for a in ask if not a.startswith("tỉnh")]
            if not best.kind:
                ask.append("tỉnh hoặc thành phố")
    else:
        if not choices and province:
            wards = said.hits([w for d in province.parts for w in d.parts], ("p", "x", "tt"))
            holders = _units([_Hit(h.unit.parent, 0, 0, 0, "", True) for h in wards if h.kind])
            choices = holders or province.parts
        out["ung_vien_quan"] = (_names(choices) if province else [f"{d.name} ({d.parent.name})" for d in choices[:80]])
        ask.append("quận hoặc huyện")
        if province is None and not out.get("ung_vien_tinh"):
            out["ung_vien_tinh"] = _names(_units([_Hit(d.parent, 0, 0, 0, "", True) for d in choices]) or country)
            ask.insert(0, "tỉnh hoặc thành phố")

    # Ward, only inside a known district.
    if district:
        found = _narrow(said.hits(district.parts, ("p", "x", "tt")))
        choices = _units(found)
        if len(choices) == 1:
            out["phuong"] = choices[0].name
            if not any(h.kind for h in found) or not all(h.accents for h in found):
                ask.append(f"phường hoặc xã (có phải {choices[0].name} không)")
        else:
            out["ung_vien_phuong"] = _names(choices or district.parts)
            ask.append("phường hoặc xã")
    if ask:
        out["can_xac_nhan"] = ask
    out["chac_chan"] = not ask
    return out


async def scan(message):
    return read_address(str(message or ""), await provinces())


# --- checking three separate names ---------------------------------------------------------------------------------
def _match(value, units):
    """The one unit a field names. In its own field a lone number is a name too."""
    pieces = _pieces(text(value))
    if not pieces:
        return None
    kind, bare = split_kind(value)
    size = len(bare.split())
    found = []
    for unit in units:
        for spelling in unit.spellings:
            plain = [w for w, _ in spelling]
            for tail, said_kind in ((pieces, ""), (pieces[-size:], kind)):
                if said_kind and bare.isdigit() and said_kind != unit.kind:
                    continue   # "P1" is not the district Q. 1
                if [w for w, _ in tail] == plain:
                    agree = all(_accents_agree(t, o) for (_, t), (_, o) in zip(tail, spelling))
                    found.append(_Hit(unit, 0, 0, 0, said_kind, agree))
    found = _narrow([h for h in found if h.accents] or found)
    choices = _units(found)
    return choices[0] if len(choices) == 1 else None


async def verify(province, district, ward):
    country = await provinces()
    p = _match(province, country)
    if p is None:
        return {"ok": False, "can_hoi_lai": "tỉnh/thành phố", "ung_vien_tinh": _names(country)}
    d = _match(district, p.parts)
    if d is None:
        return {"ok": False, "tinh": p.name, "can_hoi_lai": "quận/huyện", "ung_vien_quan": _names(p.parts)}
    w = _match(ward, d.parts)
    if w is None:
        return {"ok": False, "tinh": p.name, "quan": d.name, "can_hoi_lai": "phường/xã",
                "ung_vien_phuong": _names(d.parts)}
    return {"ok": True, "tinh": p.name, "quan": d.name, "phuong": w.name}


def same_place(one, other):
    """Do two spellings of a district mean the same one?"""
    return split_kind(one)[1] == split_kind(other)[1]


async def locations_tool(args):
    country = await provinces()
    if not text(args.get("province")):
        return {"tinh_thanh": [p.name for p in country]}
    p = _match(args.get("province"), country)
    if p is None:
        raise Stop("Không có tỉnh này trong danh sách của sàn. Gọi locations không kèm province để xem đủ tên.")
    if text(args.get("district")):
        d = _match(args.get("district"), p.parts)
        if d is None:
            raise Stop(f"{p.name} không có quận, huyện này. Các tên đúng: {', '.join(_names(p.parts))}.")
        return {"tinh": p.name, "quan": d.name, "phuong_xa": _names(d.parts, 500)}
    return {"tinh": p.name, "quan_huyen": {d.name: _names(d.parts, 500) for d in p.parts}}

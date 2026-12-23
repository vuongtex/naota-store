"""Works out what a pack must contain, as {path in pack: bytes}. Nothing is written here.

Two ways lead to the same result object: `tu_goc` builds from an upstream commit, `tu_dia` renews a
pack folder that is already on disk (offline).
"""
import json
import re
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from urllib.parse import quote

import manifest_goi
import tg_loi_van
from tg_cau_hinh import MA_COMMIT, TEN_MUC, CauHinh, LoiGoi

MANIFEST = manifest_goi.MANIFEST
TRANG_NGUON = "docs/NGUON.md"
TRANG_GIAY_PHEP = "docs/GIAY-PHEP.md"
GIAY_PHEP_GOC = "docs/LICENSE-goc"
KHO_WEB = "https://github.com/vuongtex/naota-store"

RAC = {"__pycache__", ".git", ".DS_Store", ".pytest_cache", "node_modules"}
KHONG_PHAI_MUC = {"readme", "license", "notice", "authors", "changelog"}
TEN_DAI, MO_TA_DAI = 120, 300       # what the Store page shows
TRAN_TEP = 500


@dataclass
class Goi:
    id: str
    tep: dict                       # {path: bytes}, without the manifest: it needs a version number
    the: dict                       # name, description, category, category_label
    nguon: dict                     # {name in pack: upstream path}
    provides: dict
    agent: dict = None              # split pack: the one agent it carries
    con: list = field(default_factory=list)     # split packs made from this one


_GIAY_PHEP = re.compile(r"licen[sc]e|copying|copyright|\beula\b|\bofl\b|^(notice|patents|giay-phep)\b", re.I)


def la_giay_phep(duong: str) -> bool:
    """A file that states terms of use, going by its name."""
    return bool(_GIAY_PHEP.search(duong.rsplit("/", 1)[-1])) or duong == TRANG_GIAY_PHEP


# ---------------------------------------------------------------- text helpers

def mot_dong(text: str) -> str:
    """Collapse to one printable line; upstream text may hide control characters."""
    return " ".join("".join(c if c.isprintable() or c == "\u200d" else " " for c in text).split())


def bo_gach_dai(text: str) -> str:
    text = re.sub(r"(?<=\d)\s*\u2013\s*(?=\d)", "-", text)
    return re.sub(r"\s*[\u2013\u2014]+\s*", " - ", text).strip()


def cat_gon(text: str, dai: int) -> str:
    """Shorten at the end of a sentence when that keeps most of the room, else between two words."""
    if len(text) <= dai:
        return text
    cau = max(text.rfind(d, 0, dai) for d in (". ", "! ", "? "))
    if cau >= dai * 0.6:
        return text[:cau + 1]
    khuc = text[:dai - 3]
    if not text[dai - 3].isspace() and " " in khuc:
        khuc = khuc[:khuc.rfind(" ")]
    return khuc.rstrip(" ,;:-") + "..."


def chu_the(text: str, dai: int) -> str:
    """Text fit for a card: one line, no long dash, not too long."""
    return cat_gon(bo_gach_dai(mot_dong(text)), dai)


def trong_nhay(text: str) -> str:
    """A JSON string is also a YAML double-quoted scalar, so one way of quoting serves everywhere."""
    return json.dumps(text, ensure_ascii=False)


def hieu_manifest(tep: dict, goi: str) -> dict:
    """The manifest inside a pack content {path: bytes}, parsed. Missing or broken stops the pack."""
    if MANIFEST not in tep:
        raise LoiGoi(f"{goi}: thư mục gói thiếu {MANIFEST}")
    try:
        return manifest_goi.parse_manifest_text(tep[MANIFEST].decode("utf-8"))
    except ValueError as e:         # UnicodeDecodeError is one too
        raise LoiGoi(f"{goi}: tệp {MANIFEST} trong thư mục gói bị hỏng: {e}") from None


def nhan_the(cap: dict, dai: int) -> dict:
    return {n: chu_the(cap[n], dai) for n in ("vi", "en")}


# ---------------------------------------------------------------- agent files

_KHOA = re.compile(r"""^["']?([A-Za-z_][\w-]*)["']?\s*:(?=\s|$)(.*)""", re.S)
_CUA_KHO = ("type", "slug", "name", "role", "tags", "group", "ten_ban_dau", "lay_tu")
_TEN_CU = {"ten_goc": "ten_ban_dau", "nguon": "lay_tu"}


def _doc_gia_tri(tho: str) -> str:
    """One readable line out of a front matter value: plain, quoted, wrapped or block text."""
    dau, _, sau = tho.strip().partition("\n")
    if re.fullmatch(r"[|>][-+\d]*\s*(#.*)?", dau.strip()):
        return mot_dong(sau)
    gon = " ".join(tho.split())
    if gon[:1] == '"':
        m = re.match(r'"(?:[^"\\]|\\.)*"', gon)
        try:
            return mot_dong(json.loads(m.group())) if m else mot_dong(gon.strip('"'))
        except ValueError:
            return mot_dong(m.group()[1:-1])
    if gon[:1] == "'":
        m = re.match(r"'((?:[^']|'')*)'", gon)
        return mot_dong(m.group(1).replace("''", "'") if m else gon.strip("'"))
    return mot_dong(re.split(r"(?:^|\s)#", gon, maxsplit=1)[0])


def tach_agent(du_lieu: bytes, ten_tep: str):
    """(values {key: text}, kept lines, everything from the closing --- on)."""
    try:
        dong = du_lieu.decode("utf-8-sig").split("\n")
    except UnicodeDecodeError:
        raise LoiGoi(f"{ten_tep}: không phải chữ UTF-8") from None
    ket = next((i for i, d in enumerate(dong) if i and d.rstrip() == "---"), None)
    if dong[0].rstrip() != "---" or ket is None:
        raise LoiGoi(f"{ten_tep}: thiếu phần đầu nằm giữa hai dòng ---")
    gia_tri, giu, khoa = {}, [], None
    for d in dong[1:ket]:
        m = _KHOA.match(d)
        if m:
            khoa = m.group(1)
            gia_tri[khoa] = m.group(2)
        elif khoa and (d[:1] in (" ", "\t") or d.startswith("- ") or d.strip() == "-"):
            gia_tri[khoa] += "\n" + d
        elif d.strip():
            khoa = None             # a comment or stray line of its own: always kept
        if khoa not in _CUA_KHO and khoa not in _TEN_CU:
            giu.append(d)
    return {k: _doc_gia_tri(v) for k, v in gia_tri.items()}, giu, "\n".join(dong[ket:])


def viet_agent(slug, ten, vai, nhom, the_chung, ten_ban_dau, lay_tu, giu, duoi) -> bytes:
    q = trong_nhay
    the = list(dict.fromkeys(t for t in (nhom, the_chung) if t))
    dau = ["---", "type: agent", f"slug: {slug}", f"name: {q(ten)}", f"role: {q(vai)}", "tags:",
           *(f"- {q(t)}" for t in the), f"group: {q(nhom)}", f"ten_ban_dau: {q(ten_ban_dau)}", f"lay_tu: {q(lay_tu)}"]
    xuong = "\r" if duoi.split("\n", 1)[0].endswith("\r") else ""
    return "\n".join([d + xuong for d in dau] + giu + [duoi]).encode("utf-8")


def _lam_agent(c: CauHinh, muc, slug: str, duong: str, du_lieu: bytes, tu_dia=False) -> dict:
    goc = PurePosixPath(duong).stem
    gt, giu, duoi = tach_agent(du_lieu, duong)
    ten_goc = (gt.get("ten_ban_dau") or gt.get("ten_goc") if tu_dia else gt.get("name")) or goc
    mo_ta = gt.get("description") or ten_goc
    ten, vai = (bo_gach_dai(mot_dong(x)) for x in c.dich.get(goc, (ten_goc, mo_ta)))
    return {"slug": slug, "duong": duong, "muc": muc,
            "tep": viet_agent(slug, ten, vai, mot_dong(muc.nhom_agent["vi"]), c.the_chung, ten_goc,
                              f"{c.repo}/{duong}", giu, duoi),
            "the": {"name": nhan_the({"vi": ten, "en": ten_goc}, TEN_DAI),
                    "description": nhan_the({"vi": vai, "en": mo_ta}, MO_TA_DAI),
                    "category": muc.muc_store, "category_label": nhan_the(c.nhom_store[muc.muc_store], TEN_DAI)}}


# ---------------------------------------------------------------- choosing from the upstream tree

def _duoi(thu_muc: str, cay: dict) -> dict:
    """{path relative to thu_muc: file} below a folder."""
    if thu_muc == ".":
        return dict(cay)
    dau = thu_muc + "/"
    return {p[len(dau):]: t for p, t in cay.items() if p.startswith(dau)}


def _rac(rel: str) -> bool:
    return not RAC.isdisjoint(rel.split("/"))


def _muc_tim_thay(m, cay: dict) -> dict:
    """{upstream name: (upstream path, {path in skill: file})} for one `lay` item, before picking."""
    o = _duoi(m.thu_muc, cay)
    goc = "" if m.thu_muc == "." else m.thu_muc + "/"
    if m.mot_skill:
        bo = tuple(b + "/" for b in m.bo_duong_dan)
        lay = {r: t for r, t in o.items() if not _rac(r) and not (r + "/").startswith(bo)
               and not (m.thu_muc == "." and r.startswith("."))}
        return {m.mot_skill: (m.thu_muc, lay)} if "SKILL.md" in lay else {}
    if m.kieu == "agents" or m.tep_phang:
        ra = {}
        for r, t in o.items():
            thu_muc, _, ten = r.rpartition("/")
            stem = ten[:-3]
            if not ten.endswith(".md") or stem.lower() in KHONG_PHAI_MUC or ten.startswith("."):
                continue
            if thu_muc and (m.tep_phang or _rac(r) or any(x.startswith(".") for x in thu_muc.split("/"))):
                continue
            if stem in ra:
                raise LoiGoi(f"hai tệp cùng tên `{stem}`: {ra[stem][0]} và {goc + r}")
            ra[stem] = (goc + r, {"SKILL.md": t})
        return ra
    ra = {}
    for ten in {r.split("/")[0] for r in o if r.count("/") == 1 and r.endswith("/SKILL.md")}:
        if ten not in RAC and not ten.startswith("."):
            ra[ten] = (goc + ten, {r: t for r, t in _duoi(ten, o).items() if not _rac(r)})
    return ra


def _chon(m, cay: dict) -> dict:
    """Same as above after chi_lay / bo_qua / ten_moi, keyed by the name in the pack."""
    co = _muc_tim_thay(m, cay)
    mat = [t for t in m.chi_lay or [] if t not in co]
    if mat:
        raise LoiGoi(f"không còn thấy trong `{m.thu_muc}`: " + ", ".join(mat))
    ra = {}
    for ten in sorted(co):
        if (m.chi_lay is not None and ten not in m.chi_lay) or ten in m.bo_qua:
            continue
        moi = m.ten_moi.get(ten, ten)
        if moi in ra:
            raise LoiGoi(f"hai mục cùng mang tên `{moi}`")
        ra[moi] = co[ten]
    if not ra:
        raise LoiGoi(f"không thấy mục nào trong `{m.thu_muc}`")
    return ra


def _chep_them(m, skill: dict, cay: dict):
    for them in m.chep_them:
        ten, _, cho = them["dich"].partition("/")
        if ten not in skill:
            raise LoiGoi(f"chep_them: mục này không có skill `{ten}`")
        nguon = them["nguon"]
        if nguon in cay:
            moi = {cho: cay[nguon]}
        else:
            moi = {f"{cho}/{r}": t for r, t in _duoi(nguon, cay).items() if not _rac(r)}
        if not moi:
            raise LoiGoi(f"chep_them: repo gốc không có `{nguon}`")
        trung = sorted(set(moi) & set(skill[ten]))
        if trung:
            raise LoiGoi(f"chep_them: skill `{ten}` đã có sẵn `{trung[0]}`")
        skill[ten].update(moi)


def _doi_chu(m, tep: dict):
    """Apply viet_lai to the .md files of one item, in place."""
    for cap in m.viet_lai:
        cu, moi, gap = cap["cu"].encode(), cap["moi"].encode(), 0
        for p in tep:
            if p.endswith(".md"):
                gap += tep[p].count(cu)
                tep[p] = tep[p].replace(cu, moi)
        if not gap:
            raise LoiGoi(f"viet_lai: không còn chỗ nào có `{cap['cu']}` để đổi")


# ---------------------------------------------------------------- pages and manifest

_DONG_NGUON = re.compile(r"^\|\s*`([^`|]+)`\s*\|\s*`([^`|]+)`\s*\|\s*$", re.M)


def doc_bang_nguon(trang: bytes) -> dict:
    ra = {}
    for ten, duong in _DONG_NGUON.findall(trang.decode("utf-8", "replace").replace("\r", "")):
        ra.setdefault(ten, duong)
    return ra


def _trang_nguon(c: CauHinh, g: Goi, kem: list) -> bytes:
    # A split pack holds one agent only, so what was done to the skills of its bundle is not its story.
    muc = [] if g.agent else c.lay
    chep = [(x["nguon"], *x["dich"].split("/", 1)) for m in muc for x in m.chep_them]
    agents = g.provides.get("agents") or []
    da_dich = sum(PurePosixPath(g.nguon[a]).stem in c.dich for a in agents)
    # Renames are told for whatever this pack holds; the name in the pack of an agent carries the prefix.
    doi_ten = [{"goc": goc, "moi": ten} for m in c.lay for goc, moi in sorted(m.ten_moi.items())
               for ten in [(c.them_truoc_slug if m.kieu == "agents" else "") + moi] if goc != moi and ten in g.nguon]
    khong_lay = [{"skill": ten, "duong": list(m.bo_duong_dan)} for m in muc if m.bo_duong_dan
                 for ten in [m.ten_moi.get(m.mot_skill, m.mot_skill)] if ten in g.nguon]
    cua_kho = {f"skills/{k}" for k in kem}
    chu = tg_loi_van.trang_nguon({
        "tac_gia": mot_dong(c.hien_thi["author"]), "giay_phep": mot_dong(c.hien_thi["license"]),
        "repo": c.repo, "url": c.url, "ref": c.ref, "ghim": bool(MA_COMMIT.fullmatch(c.ref)),
        "tep_giay_phep": sorted(p for p in g.tep if p.startswith(GIAY_PHEP_GOC)),
        "ghi_chu_giay_phep": TRANG_GIAY_PHEP if TRANG_GIAY_PHEP in g.tep else None,
        "goi_lon": c.id if g.agent else None,
        "co_skill": bool(g.provides.get("skills")), "co_agent": bool(g.provides.get("agents")),
        "dong_bang": [f"| `{t}` | `{p}` |" for t, p in sorted(g.nguon.items())],
        "chep_them": [{"nguon": n, "skill": s, "cho": cho} for n, s, cho in chep],
        "viet_lai": [dict(x) for m in muc for x in m.viet_lai], "kem": list(kem),
        "giay_phep_trong_skill": sorted(p for p in g.tep if p.startswith("skills/") and la_giay_phep(p)
                                        and p not in cua_kho),
        "agent_da_dich": da_dich, "agent_chua_dich": len(agents) - da_dich, "dong_dau_agent": list(_CUA_KHO),
        "kho_index": f"{KHO_WEB}/blob/main/index.json", "muc_index": c.id,
        "doi_ten": doi_ten, "khong_lay": khong_lay})
    trang = (chu.rstrip("\n").replace("\u2014", "-") + "\n").encode("utf-8")
    ghi = doc_bang_nguon(trang)
    if any(ghi.get(t) != p for t, p in g.nguon.items()):
        raise LoiGoi(f"{TRANG_NGUON}: bảng nguồn không đọc lại được, xem tg_loi_van.py")
    return trang


def du_lieu_manifest(c: CauHinh, g: Goi) -> dict:
    tac_gia = mot_dong(c.hien_thi["author"])
    ra = {"id": g.id, "name": g.the["name"], "description": g.the["description"],
          "author": {"name": chu_the(tac_gia, TEN_DAI), "url": c.url},
          "license": chu_the(c.hien_thi["license"], TEN_DAI),
          "homepage": link_agent(c, g.agent["duong"]) if g.agent else c.url,
          "compat": {"app": c.hien_thi.get("compat", ">=1.0.0")}}
    if g.agent:
        ra["thuoc_goi"] = c.id
    else:
        ra["upstream"] = {"repo": c.repo, "ref": c.ref}
    ra["provides"] = g.provides
    return ra


def link_agent(c: CauHinh, duong: str) -> str:
    return f"{c.url}/blob/{quote(c.ref)}/{quote(duong)}"


def manifest_tu_sinh(c: CauHinh, du_lieu: dict, so_ban: str) -> bytes:
    """The whole naota-pack.yaml of a pack whose content this tool generates."""
    chu = tg_loi_van.dau_manifest({
        "id": du_lieu["id"], "goi_lon": du_lieu.get("thuoc_goi"), "tep_cau_hinh": f"theo-goc/{c.id}.json",
        "tep_dich": f"theo-goc/dich/{c.id}.json" if c.dich and du_lieu["provides"].get("agents") else None})
    dong = ["# " + mot_dong(d).replace("\u2014", "-") for d in chu]
    dong += ["format: naota-pack", "spec: 1", f"id: {du_lieu['id']}", f"version: {so_ban}"]
    for khoa, v in du_lieu.items():
        if khoa == "id":
            continue
        if isinstance(v, str):
            dong.append(f"{khoa}: {v if khoa == 'thuoc_goi' else trong_nhay(v)}")
            continue
        dong.append(f"{khoa}:")
        for k, x in v.items():
            dong += [f"  {k}: {trong_nhay(x)}"] if isinstance(x, str) else [f"  {k}:", *(f"    - {trong_nhay(t)}" for t in x)]
    return ("\n".join(dong) + "\n").encode("utf-8")


# ---------------------------------------------------------------- putting a pack together

def _hoan_tat(c: CauHinh, g: Goi, kem: list):
    if c.giay_phep_ghi_chu is not None and not g.agent:
        g.tep[TRANG_GIAY_PHEP] = ("\n".join(c.giay_phep_ghi_chu) + "\n").encode("utf-8")
    g.tep[TRANG_NGUON] = _trang_nguon(c, g, kem)


def _goi_tach(c: CauHinh, me: Goi, agents: list) -> list:
    ra = []
    for a in agents if c.tach else []:
        ma = c.tach + a["slug"][len(c.them_truoc_slug):]
        if not TEN_MUC.fullmatch(ma):
            raise LoiGoi(f"mã gói tách `{ma}` không hợp lệ hoặc dài quá 64 chữ")
        # The licence copies travel with every pack, the note about the licence included.
        tep = {p: d for p, d in me.tep.items() if p.startswith(GIAY_PHEP_GOC) or p == TRANG_GIAY_PHEP}
        g = Goi(ma, {f"agents/{a['slug']}.md": a["tep"], **tep}, a["the"], {a["slug"]: a["duong"]},
                {"agents": [a["slug"]]}, agent=a)
        _hoan_tat(c, g, [])
        ra.append(g)
    return sorted(ra, key=lambda g: g.id)


def the_goi_lon(c: CauHinh) -> dict:
    h = c.hien_thi
    return {"name": nhan_the(h["name"], TEN_DAI), "description": nhan_the(h["description"], MO_TA_DAI),
            "category": h["category"], "category_label": nhan_the(h["category_label"], TEN_DAI)}


def _dat_ten(ten: str, da_co: dict, o: str):
    if not TEN_MUC.fullmatch(ten):
        raise LoiGoi(f"tên `{ten}` ({o}) không dùng được, hãy đặt tên khác bằng ten_moi")
    if ten in da_co:
        raise LoiGoi(f"hai mục cùng mang tên `{ten}`: {da_co[ten]} và {o}")
    if any(x in o for x in "`|\u2014") or not o.isprintable():
        raise LoiGoi(f"đường dẫn lạ ở repo gốc: {o!r}")
    da_co[ten] = o


def tu_goc(c: CauHinh, repo, commit: str, kho: Path, san_co: dict) -> Goi:
    """Build from an upstream commit. `san_co`: {blob id: bytes} already on disk, not downloaded again."""
    cay = repo.cay(commit)
    skill_cua_muc, agent_chon, nguon_skill, nguon_agent = [], [], {}, {}
    for m in c.lay:
        chon = _chon(m, cay)
        if m.kieu == "agents":
            for ten, (o, tep) in chon.items():
                slug = c.them_truoc_slug + ten
                _dat_ten(slug, nguon_agent, o)
                agent_chon.append((slug, m, o, tep["SKILL.md"]))
            continue
        for ten, (o, _) in chon.items():
            _dat_ten(ten, nguon_skill, o)
        skill = {ten: dict(tep) for ten, (_, tep) in chon.items()}
        _chep_them(m, skill, cay)
        skill_cua_muc.append((m, {f"skills/{t}/{r}": x for t, tep in skill.items() for r, x in tep.items()}))
    giay = [(p, cay[p]) for p in dict.fromkeys(c.tep_giay_phep) if p in cay]

    can = {p: t for _, tep in skill_cua_muc for p, t in tep.items()}
    can.update({f"agents/{s}.md": t for s, _, _, t in agent_chon})
    can.update({f"giấy phép {p}": t for p, t in giay})
    for p, t in can.items():
        if t.lien_ket:
            raise LoiGoi(f"{p}: là liên kết mềm, NAOTA không nhận")
    if len(can) > TRAN_TEP:
        raise LoiGoi(f"gói có {len(can)} tệp, quá mức {TRAN_TEP}")
    soat_duong_dan([p for p in can if not p.startswith("giấy phép ")])
    kho_blob = {t.ma: san_co[t.ma] for t in can.values() if t.ma in san_co}
    kho_blob.update(repo.doc(t.ma for t in can.values() if t.ma not in kho_blob))

    ra = {}
    for m, tep in skill_cua_muc:
        noi_dung = {p: kho_blob[t.ma] for p, t in tep.items()}
        _doi_chu(m, noi_dung)
        ra.update(noi_dung)
    kem = []
    for k in c.kem_tep:
        if k["dich"].split("/")[0] not in nguon_skill:
            raise LoiGoi(f"kem_tep: gói không có skill `{k['dich'].split('/')[0]}`")
        if f"skills/{k['dich']}" not in ra:
            ra[f"skills/{k['dich']}"] = (kho / "theo-goc" / "kem" / k["nguon"]).read_bytes()
            kem.append(k["dich"])
    agents = [_lam_agent(c, m, s, o, kho_blob[t.ma]) for s, m, o, t in sorted(agent_chon, key=lambda x: x[0])]
    ra.update({f"agents/{a['slug']}.md": a["tep"] for a in agents})
    for p, t in giay:
        _them_giay_phep(ra, p, kho_blob[t.ma])
    return _goi_lon(c, ra, {**nguon_skill, **nguon_agent}, nguon_skill, agents, kem)


def _them_giay_phep(tep: dict, duong: str, du_lieu: bytes):
    duoi = PurePosixPath(duong).suffix or ".txt"
    lan = 1
    while True:
        cho = GIAY_PHEP_GOC + (f"-{lan}" if lan > 1 else "") + duoi
        if tep.setdefault(cho, du_lieu) == du_lieu:
            return
        lan += 1


def _goi_lon(c, tep, nguon, skills, agents, kem) -> Goi:
    provides = {}
    if skills:
        provides["skills"] = sorted(skills)
    if agents:
        provides["agents"] = sorted(a["slug"] for a in agents)
    g = Goi(c.id, tep, the_goi_lon(c), nguon, provides)
    _hoan_tat(c, g, kem)
    g.con = _goi_tach(c, g, agents)
    return g


def tu_dia(c: CauHinh, cu: dict, kho: Path) -> Goi:
    """Renew the pack folder content `cu` with today's config and translations, without upstream."""
    ghi = doc_bang_nguon(cu.get(TRANG_NGUON, b""))
    skills = sorted({p.split("/")[1] for p in cu if p.startswith("skills/") and p.count("/") > 1})
    nguon = {s: ghi.get(s) or _doan_nguon(c, s) for s in skills}
    tep = {p: d for p, d in cu.items() if p not in (MANIFEST, TRANG_NGUON, TRANG_GIAY_PHEP)}
    agents = []
    for p in sorted(x for x in tep if x.startswith("agents/") and x.endswith(".md")):
        slug = p[len("agents/"):-3]
        gt, _, _ = tach_agent(tep[p], p)
        o = (gt.get("lay_tu") or gt.get("nguon") or "").split("/", 2)
        if len(o) != 3:
            raise LoiGoi(f"{p}: không ghi lấy từ đâu")
        hop = [m for m in c.lay if m.kieu == "agents" and (m.thu_muc == "." or o[2].startswith(m.thu_muc + "/"))]
        if not hop:
            raise LoiGoi(f"{p}: `{o[2]}` không thuộc mục nào trong cấu hình")
        a = _lam_agent(c, max(hop, key=lambda m: len(m.thu_muc)), slug, o[2], tep[p], tu_dia=True)
        tep[p] = a["tep"]
        nguon[slug] = o[2]
        agents.append(a)
    if not skills and not agents:
        raise LoiGoi("thư mục gói không có skill hay agent nào")
    kem = []
    for k in c.kem_tep:
        if k["dich"].split("/")[0] in skills:
            cua_kho = (kho / "theo-goc" / "kem" / k["nguon"]).read_bytes()
            if tep.setdefault(f"skills/{k['dich']}", cua_kho) == cua_kho:
                kem.append(k["dich"])
    return _goi_lon(c, tep, nguon, skills, agents, kem)


def _doan_nguon(c: CauHinh, skill: str) -> str:
    """Origin of a skill whose page no longer says it: accepted only when one answer is possible."""
    doan = set()
    for m in c.lay:
        if m.kieu != "skills" or (m.mot_skill and m.mot_skill != skill):
            continue
        if m.mot_skill:
            doan.add(m.thu_muc)
            continue
        goc = {k for k, v in m.ten_moi.items() if v == skill} or ({skill} - set(m.ten_moi))
        for g in goc:
            if (m.chi_lay is None or g in m.chi_lay) and g not in m.bo_qua:
                doan.add(("" if m.thu_muc == "." else m.thu_muc + "/") + g + (".md" if m.tep_phang else ""))
    if len(doan) != 1:
        raise LoiGoi(f"không rõ skill `{skill}` lấy từ đâu: {TRANG_NGUON} không ghi")
    return doan.pop()


# ---------------------------------------------------------------- paths that no pack may hold

_MAT = re.compile(r"\.env.*|\.git|id_rsa.*|id_dsa|id_ecdsa|id_ed25519|.*\.(pem|p12|pfx|key|ppk)", re.I | re.S)
_KHONG_VIET_DUOC = re.compile("[\x00-\x1f\x7f-\x9f\u2028\u2029\ud800-\udfff]")
_WINDOWS = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", re.I)


def soat_duong_dan(cac_duong):
    """Secrets are refused by the app; the other cases could not be written on a customer's Windows."""
    thay = {}
    for p in cac_duong:
        for phan in p.split("/"):
            if _MAT.fullmatch(phan):
                raise LoiGoi(f"{p}: tên giống tệp chứa khoá bí mật")
            if phan in ("", ".", "..") or phan[-1] in ". " or _KHONG_VIET_DUOC.search(phan) \
                    or set(phan) & set('\\:*?"<>|') or _WINDOWS.fullmatch(phan):
                raise LoiGoi(f"{p!r}: tên tệp không dùng được trên Windows")
        if thay.setdefault(p.casefold(), p) != p:
            raise LoiGoi(f"{p} và {thay[p.casefold()]} chỉ khác nhau chữ hoa, chữ thường")

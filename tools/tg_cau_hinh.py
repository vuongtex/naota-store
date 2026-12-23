"""Reads and checks `theo-goc/<id>.json`, the note that says what a pack takes from GitHub.

Every field goes through a small "shape": a function (value, where) that returns the clean value
or raises LoiGoi naming the field. A wrong file must stop its pack here, before any network use.
"""
import json
import re
from dataclasses import dataclass, field
from pathlib import Path


class LoiGoi(Exception):
    """One pack cannot go on. The message is for the store owner; other packs continue."""


ID_GOI = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}", re.A)
TEN_MUC = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}", re.A)
MA_COMMIT = re.compile(r"[0-9a-f]{40}", re.A)


@dataclass
class MucLay:
    thu_muc: str
    kieu: str
    chi_lay: list = None
    bo_qua: list = field(default_factory=list)
    ten_moi: dict = field(default_factory=dict)
    mot_skill: str = None
    bo_duong_dan: list = field(default_factory=list)
    tep_phang: bool = False
    chep_them: list = field(default_factory=list)
    viet_lai: list = field(default_factory=list)
    nhom_agent: dict = None
    muc_store: str = None


@dataclass
class CauHinh:
    id: str
    repo: str
    ref: str
    hien_thi: dict
    lay: list
    tat: bool = False
    chi_cap_nhat_ref: bool = False
    tep_giay_phep: list = field(default_factory=lambda: ["LICENSE"])
    giay_phep_ghi_chu: list = None
    kem_tep: list = field(default_factory=list)
    them_truoc_slug: str = ""
    the_chung: str = None
    nhom_store: dict = field(default_factory=dict)
    tach: str = None
    dich: dict = field(default_factory=dict)

    @property
    def url(self):
        return "https://github.com/" + self.repo


# ---------------------------------------------------------------- shapes

def _sai(o, vi_sao):
    raise LoiGoi(f"cấu hình sai ở `{o}`: {vi_sao}")


def chu(mau=None, dai=2000, vi_sao="không đúng mẫu"):
    def xem(v, o):
        if not isinstance(v, str) or not v.strip():
            _sai(o, "phải là chữ và không được trống")
        if len(v) > dai or (mau and not mau.fullmatch(v)):
            _sai(o, f"{vi_sao}: {v[:80]!r}")
        return v
    return xem


def co(v, o):
    if not isinstance(v, bool):
        _sai(o, "phải là true hoặc false")
    return v


def day(khuon, it_nhat=0):
    def xem(v, o):
        if not isinstance(v, list) or len(v) < it_nhat:
            _sai(o, "phải là danh sách" + (" có ít nhất một mục" if it_nhat else ""))
        return [khuon(x, f"{o}[{i}]") for i, x in enumerate(v)]
    return xem


def bang(bat_buoc, them=None, dong=False):
    """A map with fixed keys. `dong`: any other key is an error instead of a note."""
    def xem(v, o):
        if not isinstance(v, dict):
            _sai(o, "phải là một bảng {khoá: giá trị}")
        khuon = {**bat_buoc, **(them or {})}
        if dong and set(v) - set(khuon):
            _sai(o, "có khoá lạ " + ", ".join(sorted(map(str, set(v) - set(khuon)))))
        for k in bat_buoc:
            if k not in v:
                _sai(f"{o}.{k}", "còn thiếu")
        return {k: f(v[k], f"{o}.{k}") for k, f in khuon.items() if k in v}
    return xem


def tu_dien(khoa, gia_tri):
    def xem(v, o):
        if not isinstance(v, dict):
            _sai(o, "phải là một bảng {tên: giá trị}")
        return {khoa(k, o): gia_tri(x, f"{o}.{k}") for k, x in v.items()}
    return xem


def duong(goc=False, sau=1):
    """A relative path that cannot leave its base; `goc` also accepts "." for the base itself."""
    def xem(v, o):
        if goc and v == ".":
            return v
        if not isinstance(v, str) or not v or "\\" in v or ":" in v or not v.isprintable():
            _sai(o, "phải là đường dẫn tương đối, ngăn bằng dấu /")
        manh = v.split("/")
        if any(m in ("", ".", "..") for m in manh):
            _sai(o, f"đường dẫn không được đi ra ngoài: {v!r}")
        if len(manh) < sau:
            _sai(o, f"phải có dạng <skill>/<đường dẫn>: {v!r}")
        return v
    return xem


def _mot_dong(cho_trong):
    def xem(v, o):
        if not isinstance(v, str) or len(v.splitlines()) > 1 or v[-1:] in ("\n", "\r"):
            _sai(o, "phải là chữ nằm trên một dòng")
        if not v and not cho_trong:
            _sai(o, "không được trống")
        return v
    return xem


def _dong_ghi_chu(v, o):
    if not isinstance(v, str) or "\n" in v or "\r" in v:
        _sai(o, "mỗi mục là một dòng chữ")
    return v


def _repo(v, o):
    chu(re.compile(r"[\w.-]{1,100}/[\w.-]{1,100}", re.A), vi_sao="phải có dạng chủ/tên")(v, o)
    if any(m in (".", "..") for m in v.split("/")):
        _sai(o, "phải có dạng chủ/tên")
    return v


def _ref(v, o):
    chu(re.compile(r"[\w./][\w./-]{0,99}", re.A), vi_sao="không phải tên nhánh hay mã commit")(v, o)
    if ".." in v:
        _sai(o, "không được có `..`")
    return v


_NHAN = bang({"vi": chu(), "en": chu()})
_TEN = chu(TEN_MUC, vi_sao="chỉ dùng chữ thường không dấu, số và . _ -")
_CHEP = bang({"nguon": duong(), "dich": duong(sau=2)})
_THE = bang({"name": _NHAN, "description": _NHAN, "category_label": _NHAN, "author": chu(),
             "category": chu(), "license": chu()}, {"icon": duong(), "compat": chu(dai=100)})
_MUC = bang({"thu_muc": duong(goc=True), "kieu": chu(re.compile("skills|agents"), vi_sao="phải là skills hoặc agents")},
            {"chi_lay": day(chu()), "bo_qua": day(chu()), "ten_moi": tu_dien(chu(), _TEN), "mot_skill": _TEN,
             "bo_duong_dan": day(duong()), "tep_phang": co, "chep_them": day(_CHEP),
             "viet_lai": day(bang({"cu": _mot_dong(False), "moi": _mot_dong(True)}, dong=True)),
             "nhom_agent": _NHAN, "muc_store": chu()})
_TEP = bang({"repo": _repo, "ref": _ref, "hien_thi": _THE, "lay": day(_MUC, 1)},
            {"tat": co, "chi_cap_nhat_ref": co, "tep_giay_phep": day(duong()), "giay_phep_ghi_chu": day(_dong_ghi_chu),
             "kem_tep": day(_CHEP), "the_chung": chu(dai=100), "nhom_store": tu_dien(chu(), _NHAN),
             "them_truoc_slug": chu(re.compile(r"[a-z0-9-]{1,16}"), vi_sao="chỉ dùng a-z, 0-9 và -, tối đa 16"),
             "tach": chu(re.compile(r"[a-z0-9][a-z0-9.-]{0,30}\."), vi_sao="phải kết thúc bằng dấu chấm, tối đa 32")})

_CHI_SKILL = ("mot_skill", "tep_phang", "bo_duong_dan", "chep_them", "viet_lai")


def _doc_json(tep: Path):
    try:
        return json.loads(tep.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise LoiGoi(f"không có tệp {tep.parent.name}/{tep.name}") from None
    except (OSError, ValueError, RecursionError) as e:
        raise LoiGoi(f"không đọc được {tep.parent.name}/{tep.name}: {e}") from None


def _hop_nhau(c: CauHinh):
    """Rules that involve more than one field."""
    for i, m in enumerate(c.lay):
        o = f"lay[{i}]"
        if m.kieu == "agents":
            for k in _CHI_SKILL:
                if getattr(m, k):
                    _sai(f"{o}.{k}", "chỉ dùng cho skills")
            if not m.nhom_agent or not m.muc_store:
                _sai(o, "agents cần có nhom_agent và muc_store")
            if m.muc_store not in c.nhom_store:
                _sai(f"{o}.muc_store", f"`{m.muc_store}` không có trong nhom_store")
            continue
        if m.tep_phang and m.mot_skill:
            _sai(o, "tep_phang không đi cùng mot_skill")
        if m.tep_phang and (m.chep_them or m.viet_lai):
            _sai(o, "chep_them và viet_lai chỉ dùng cho skill dạng thư mục")
        if m.bo_duong_dan and not m.mot_skill:
            _sai(o, "bo_duong_dan chỉ dùng cùng mot_skill")
        for n, cap in enumerate(m.viet_lai):
            if cap["cu"] == cap["moi"]:
                _sai(f"{o}.viet_lai[{n}]", "chữ cũ và chữ mới giống nhau")
    if c.tach and (c.chi_cap_nhat_ref or not any(m.kieu == "agents" for m in c.lay)):
        _sai("tach", "cần ít nhất một mục agents và không đi cùng chi_cap_nhat_ref")


def doc_ban_dich(kho: Path, pid: str) -> dict:
    tep = kho / "theo-goc" / "dich" / f"{pid}.json"
    if not tep.exists():
        return {}
    du_lieu = _doc_json(tep)
    if not isinstance(du_lieu, dict):
        raise LoiGoi(f"dich/{pid}.json phải là một bảng")
    ra = {}
    for ten, dong in du_lieu.items():
        if ten.startswith("_"):
            continue
        if not (isinstance(dong, list) and len(dong) == 2 and all(isinstance(x, str) and x.strip() for x in dong)):
            raise LoiGoi(f"dich/{pid}.json: `{ten}` phải là [tên, mô tả], cả hai đều có chữ")
        ra[ten] = tuple(dong)
    return ra


def cau_hinh_da_kiem(kho: Path, pid: str) -> CauHinh:
    if not ID_GOI.fullmatch(pid):
        raise LoiGoi("mã gói không hợp lệ")
    v = _TEP(_doc_json(kho / "theo-goc" / f"{pid}.json"), pid)
    v["lay"] = [MucLay(**m) for m in v["lay"]]
    c = CauHinh(id=pid, **v)
    _hop_nhau(c)
    hom = (kho / "theo-goc" / "kem").resolve()
    for k in c.kem_tep:
        tep = (hom / k["nguon"]).resolve()
        if not tep.is_file() or hom not in tep.parents:
            _sai("kem_tep", f"không có tệp theo-goc/kem/{k['nguon']}")
    c.dich = doc_ban_dich(kho, pid)
    return c


def cac_ma(kho: Path) -> list:
    return sorted(t.stem for t in (kho / "theo-goc").glob("*.json"))

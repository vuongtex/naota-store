"""Gói gọi tới hàm nào của NAOTA, và hàm đó có từ bản nào.

Mỗi gói hứa trong naota-pack.yaml là chạy được từ bản NAOTA nào (`compat: app: ">=X"`). Mã của gói lại gọi thẳng vào
mô đun của app. Gọi một hàm mới có ở bản 1.25.0 mà hứa từ 1.0.0 thì khách dùng bản giữa hai số đó cài xong là hỏng.

    python tools/ham_cua_app.py                     soát kho này, in chỗ sai
    python tools/ham_cua_app.py liet-ke             in mọi tên của app mà các gói đang dùng, kèm bản đầu tiên có nó
    python tools/ham_cua_app.py lam-moi <bản sao git của NAOTA>
                                                    đọc lịch sử NAOTA rồi ghi lại tests/tools/ham-cua-app.json

Thêm `--kho <thư mục>` (dùng được nhiều lần) để đọc gói ở chỗ khác, là thư mục chứa `packs/`. `lam-moi` cộng dồn
các chỗ đó, và nhận thêm `--nhanh <tên nhánh>` (mặc định origin/main). Chỉ `lam-moi` mới cần NAOTA.

Cách ghi một tên:
    conversations.khach            thứ có trong server/conversations.py
    conversations.danh_sach(q)     tham số có tên q
    conversations.khach(#1)        gọi với 1 giá trị không ghi tên
    ctx.register_tool              thuộc tính của PluginContext trong server/plugins_host.py

Chỗ máy không tự đọc được thì KHÔNG bỏ qua: nó thành một lỗi, tới khi có người xem và ghi vào
tests/tools/ham-cua-app-da-xem.json:
    bi_danh   mô đun của app được cất vào một biến khác, ví dụ self.kho
    mo        lời gọi dùng **bien, ghi ra các tên tham số có thể có
    co_do     tên mới hơn bản đã hứa, nhưng mã có dò trước và vẫn chạy được khi thiếu
Máy so tên, không so được cách hàm trả kết quả. Đổi cách trả kết quả thì vẫn phải có test chạy thật.
"""
import argparse
import ast
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import yaml

GOC = Path(__file__).resolve().parent.parent
DU_LIEU = "tests/tools/ham-cua-app.json"
DA_XEM = "tests/tools/ham-cua-app-da-xem.json"
CTX = "ctx"
LOP_CTX = ("plugins_host", "PluginContext")

# Tên lúc import khác tên lúc cài. Vế phải là gói trong requirements.txt của NAOTA kéo thư viện đó về.
CAI_BANG = {"yaml": "pyyaml", "starlette": "fastapi", "PIL": "pillow", "bs4": "beautifulsoup4"}


# ---------------------------------------------------------------- đọc mã của gói

@dataclass(frozen=True)
class Dung:
    """Một chỗ trong gói đụng tới app. `loai`: ten (dùng một tên), thu_vien, mo (không đọc nổi), lot (mô đun bị
    đưa sang biến khác)."""
    loai: str
    ten: str
    tep: str
    dong: int


def _chuoi(nut):
    return nut.value if isinstance(nut, ast.Constant) and isinstance(nut.value, str) else None


def _ten_gan(dich):
    """Mọi biến trần được gán ở vế trái, kể cả trong bộ và có dấu sao."""
    return {n.id for n in ast.walk(dich) if isinstance(n, ast.Name)}


def _khoa_tu_dien(nut):
    """Các khoá của `{...}` hoặc `dict(...)`, None khi có khoá không đọc được."""
    if isinstance(nut, ast.Dict) and all(k is not None and _chuoi(k) for k in nut.keys):
        return {_chuoi(k) for k in nut.keys}
    if isinstance(nut, ast.Call) and ast.unparse(nut.func) == "dict" and not nut.args \
            and all(k.arg for k in nut.keywords):
        return {k.arg for k in nut.keywords}
    return None


class _Soi:
    """Đi một tệp. Mỗi phạm vi là một dict biến -> đường tới app, None nghĩa là biến thường che mất tên bên ngoài."""

    def __init__(self, cay, tep, la_mo_dun, bi_danh):
        self.tep, self.la_mo_dun, self.bi_danh = tep, la_mo_dun, bi_danh
        self.ra, self.tu_dien = [], {}
        self.hang = {}  # hằng ở đầu tệp: tên -> danh sách chữ
        for lenh in cay.body:
            if isinstance(lenh, ast.Assign) and isinstance(lenh.value, (ast.Tuple, ast.List, ast.Set)):
                chu = [_chuoi(x) for x in lenh.value.elts]
                if chu and all(chu):
                    self.hang.update({t: chu for t in _ten_gan(lenh.targets[0])})
        self.khoi(cay, [])

    def ghi(self, loai, ten, nut):
        self.ra.append(Dung(loai, ten, self.tep, nut.lineno))

    # --- biến nào là gì

    def khoi(self, chu, ngoai):
        """Một tệp hoặc một hàm: tìm import và biến trước, rồi mới đọc các biểu thức."""
        moi = {}
        pham_vi = [*ngoai, moi]
        if hasattr(chu, "args"):
            a = chu.args
            for t in [*a.posonlyargs, *a.args, *a.kwonlyargs, *filter(None, (a.vararg, a.kwarg))]:
                moi[t.arg] = CTX if t.arg == CTX or t.arg.endswith("_ctx") else None
            for nut in [*a.defaults, *filter(None, a.kw_defaults)]:
                self.doc(nut, ngoai)
        than = chu.body if isinstance(chu.body, list) else [chu.body]
        rieng = list(self._cung_pham_vi(than))
        for nut in rieng:
            if isinstance(nut, (ast.Import, ast.ImportFrom)):
                self.nhap(nut, moi)
            elif isinstance(nut, (ast.For, ast.AsyncFor)):
                moi.update({t: None for t in _ten_gan(nut.target)})
            elif isinstance(nut, ast.withitem) and nut.optional_vars is not None:
                moi.update({t: None for t in _ten_gan(nut.optional_vars)})
        cu = self.tu_dien
        self.tu_dien = {**{k: v for k, v in cu.items() if k not in moi}, **self._tu_dien(rieng)}
        gan = [n for n in rieng if isinstance(n, (ast.Assign, ast.AnnAssign, ast.NamedExpr)) and n.value is not None]
        for _lan in range(2):  # hai lượt, vì `b = a` có thể đứng trước chỗ gán `a`
            for nut in gan:
                duong = self.duong(nut.value, pham_vi)
                for d in nut.targets if isinstance(nut, ast.Assign) else [nut.target]:
                    if isinstance(d, ast.Name) and (duong or moi.get(d.id) is None):
                        moi[d.id] = duong
                    elif isinstance(d, (ast.Tuple, ast.List)):
                        for t in _ten_gan(d):
                            moi.setdefault(t, None)
        for lenh in than:
            self.doc(lenh, pham_vi)
        self.tu_dien = cu

    @staticmethod
    def _cung_pham_vi(than):
        cho = list(than)
        while cho:
            nut = cho.pop(0)
            yield nut
            if not isinstance(nut, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
                cho += ast.iter_child_nodes(nut)

    @staticmethod
    def _tu_dien(rieng):
        """Biến là từ điển -> tập khoá, None khi có khoá không đọc được."""
        ra = {}
        for nut in rieng:
            if not isinstance(nut, ast.Assign) or len(nut.targets) != 1:
                continue
            d = nut.targets[0]
            if isinstance(d, ast.Name):
                ten, khoa, cu = d.id, _khoa_tu_dien(nut.value), ra.get(d.id, set())
            elif isinstance(d, ast.Subscript) and isinstance(d.value, ast.Name) and d.value.id in ra:
                ten, khoa, cu = d.value.id, {_chuoi(d.slice)} if _chuoi(d.slice) else None, ra[d.value.id]
            else:
                continue
            ra[ten] = None if khoa is None or cu is None else cu | khoa
        return ra

    def nhap(self, nut, moi):
        if isinstance(nut, ast.ImportFrom):
            if nut.level:
                moi.update({a.asname or a.name: None for a in nut.names})
                return
            goc = (nut.module or "").split(".")[0]
            app = self.la_mo_dun(goc)
            if app is None:
                self.ghi("thu_vien", goc, nut)
            for a in nut.names:
                ten = f"{nut.module}.{a.name}"
                moi[a.asname or a.name] = ten if app else None
                if app:
                    self.ghi("ten" if a.name != "*" else "mo", ten, nut)
            return
        for a in nut.names:
            goc = a.name.split(".")[0]
            app = self.la_mo_dun(goc)
            moi[a.asname or goc] = (a.name if a.asname else goc) if app else None
            if app or app is None:
                self.ghi("ten" if app else "thu_vien", a.name if app else goc, nut)

    def duong(self, nut, pham_vi):
        """Đường tới một thứ của app ("conversations.khach"), hoặc None."""
        if isinstance(nut, (ast.Name, ast.Attribute)) and self.bi_danh:
            quen = self.bi_danh.get(ast.unparse(nut))
            if quen:
                return quen
        if isinstance(nut, ast.Name):
            return next((p[nut.id] for p in reversed(pham_vi) if nut.id in p), None)
        if isinstance(nut, ast.Attribute):
            goc = self.duong(nut.value, pham_vi)
            return f"{goc}.{nut.attr}" if goc else None
        if isinstance(nut, ast.BoolOp):
            return next(filter(None, (self.duong(v, pham_vi) for v in nut.values)), None)
        if isinstance(nut, ast.IfExp):
            return self.duong(nut.body, pham_vi) or self.duong(nut.orelse, pham_vi)
        if isinstance(nut, ast.NamedExpr):
            return self.duong(nut.value, pham_vi)
        if isinstance(nut, ast.Subscript) and ast.unparse(nut.value) == "sys.modules":
            return self._mo_dun_theo_chu(nut.slice)
        if isinstance(nut, ast.Call) and nut.args:
            ham = ast.unparse(nut.func)
            if ham in ("importlib.import_module", "import_module", "__import__", "sys.modules.get"):
                return self._mo_dun_theo_chu(nut.args[0])
            if ham == "getattr" and len(nut.args) > 1:
                goc, ten = self.duong(nut.args[0], pham_vi), _chuoi(nut.args[1])
                return f"{goc}.{ten}" if goc and ten else None
        return None

    def _mo_dun_theo_chu(self, nut):
        ten = _chuoi(nut)
        return ten if ten and self.la_mo_dun(ten.split(".")[0]) else None

    # --- các biểu thức

    def doc(self, nut, pham_vi, da_theo=False):
        """`da_theo`: chỗ này không làm mô đun lọt khỏi tầm mắt."""
        if isinstance(nut, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            for x in getattr(nut, "decorator_list", ()):
                self.doc(x, pham_vi)
            self.khoi(nut, pham_vi)
        elif isinstance(nut, (ast.Import, ast.ImportFrom)):
            pass  # `nhap` đã ghi
        elif isinstance(nut, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)):
            self.vong_gon(nut, pham_vi)
        elif isinstance(nut, (ast.Name, ast.Attribute)):
            self.bien(nut, pham_vi, da_theo)
        elif isinstance(nut, ast.Call):
            self.loi_goi(nut, pham_vi)
        elif isinstance(nut, ast.Assign) and all(isinstance(d, ast.Name) for d in nut.targets) \
                and isinstance(nut.value, (ast.Name, ast.Attribute)):
            self.doc(nut.value, pham_vi, True)
        else:
            for con in ast.iter_child_nodes(nut):
                self.doc(con, pham_vi)

    def bien(self, nut, pham_vi, da_theo):
        duong = self.duong(nut, pham_vi)
        if duong and "." in duong:
            self.ghi("ten", duong, nut)
        elif duong:
            la_bi_danh = ast.unparse(nut) in self.bi_danh
            if duong != CTX and isinstance(nut.ctx, ast.Load) and not da_theo and not la_bi_danh:
                self.ghi("lot", duong, nut)
        elif isinstance(nut, ast.Attribute):
            self.doc(nut.value, pham_vi, True)

    def vong_gon(self, nut, pham_vi):
        moi, hang_cu = {}, self.hang
        trong = [*pham_vi, moi]
        for v in nut.generators:
            self.doc(v.iter, trong)
            moi.update({t: None for t in _ten_gan(v.target)})
            if isinstance(v.target, ast.Name) and isinstance(v.iter, ast.Name) and v.iter.id in self.hang:
                self.hang = {**self.hang, v.target.id: self.hang[v.iter.id]}
            for dk in v.ifs:
                self.doc(dk, trong)
        for phan in ("elt", "key", "value"):
            if getattr(nut, phan, None) is not None:
                self.doc(getattr(nut, phan), trong)
        self.hang = hang_cu

    def loi_goi(self, nut, pham_vi):
        self.tham_so(nut, pham_vi)
        con = list(ast.iter_child_nodes(nut))
        if isinstance(nut.func, ast.Name) and nut.func.id in ("getattr", "hasattr", "setattr") and len(nut.args) > 1:
            goc = self.duong(nut.args[0], pham_vi)
            if goc:
                o = nut.args[1]
                ten = [_chuoi(o)] if _chuoi(o) else self.hang.get(o.id, []) if isinstance(o, ast.Name) else []
                for t in ten:
                    self.ghi("ten", f"{goc}.{t}", nut)
                if not ten:
                    self.ghi("mo", f"{goc}.?", nut)
                con = nut.args[1:]
        for x in con:
            self.doc(x, pham_vi)

    def tham_so(self, nut, pham_vi):
        """Ghi tham số của một lời gọi vào app, kể cả khi nhờ một hàm khác gọi hộ."""
        ham, vi_tri = nut.func, nut.args
        ho = ast.unparse(ham).rsplit(".", 1)[-1]
        if ho in ("to_thread", "partial") and vi_tri:
            ham, vi_tri = vi_tri[0], vi_tri[1:]
        elif ho == "run_in_executor" and len(vi_tri) > 1:
            ham, vi_tri = vi_tri[1], vi_tri[2:]
        ten = self.duong(ham, pham_vi)
        if not ten or "." not in ten:
            return
        if any(isinstance(x, ast.Starred) for x in vi_tri):
            self.ghi("mo", f"{ten}(*)", nut)
        elif vi_tri:
            self.ghi("ten", f"{ten}(#{len(vi_tri)})", nut)
        for k in nut.keywords:
            khoa = {k.arg} if k.arg else _khoa_tu_dien(k.value)
            if khoa is None and isinstance(k.value, ast.Name):
                khoa = self.tu_dien.get(k.value.id)
            if khoa is None:
                self.ghi("mo", f"{ten}(**)", nut)
            for x in sorted(khoa or ()):
                self.ghi("ten", f"{ten}({x})", nut)


def soi_goi(goi, mo_dun_app, bi_danh=()):
    """Mọi chỗ một gói đụng tới app. `bi_danh` là các mục cùng tên trong tệp đã xem."""
    goi = Path(goi)
    ra = []
    for tep in sorted(goi.rglob("*.py")):
        ngan = tep.relative_to(goi).as_posix()
        la_plugin = ngan.startswith("plugins/")
        # Script của kỹ năng hay import tệp nằm cạnh nó: `import config` ở đó là config của kỹ năng.
        ben_canh = set() if la_plugin else {p.stem for cho in (tep.parent, tep.parent.parent) for p in cho.iterdir()}
        ben_canh |= set() if la_plugin else {p.stem for p in (goi / Path(*Path(ngan).parts[:2])).rglob("*.py")}

        def la_mo_dun(ten, la_plugin=la_plugin, ben_canh=ben_canh):
            """True: của app. False: không phải. None: thư viện ngoài mà plugin nhờ app cài sẵn."""
            if not ten or ten in sys.stdlib_module_names:
                return False
            if ten in mo_dun_app:
                return ten not in ben_canh
            return None if la_plugin else False

        quen = {x: b["la"] for b in bi_danh if b["goi"] == goi.name and b["tep"] == ngan for x in b["bien"]}
        try:
            cay = ast.parse(tep.read_text(encoding="utf-8-sig"))
        except SyntaxError as loi:
            if la_plugin:
                ra.append(Dung("mo", f"cú pháp ({loi.msg})", ngan, loi.lineno or 1))
            continue
        # Kỹ năng chạy ngoài app nên `ctx` ở đó là chuyện riêng của nó.
        ra += [d for d in _Soi(cay, ngan, la_mo_dun, quen).ra if la_plugin or d.ten.split(".")[0] != CTX]
    return list(dict.fromkeys(ra))


# ---------------------------------------------------------------- soát

def _so(ban):
    return tuple(int(x) for x in re.findall(r"\d+", ban)[:3])


def ban_hua(goi):
    """Bản thấp nhất gói hứa chạy được."""
    khai = yaml.load((Path(goi) / "naota-pack.yaml").read_text(encoding="utf-8"), yaml.BaseLoader)
    thay = re.search(r">=\s*(\d+(?:\.\d+)*)", str((khai.get("compat") or {}).get("app") or ""))
    return thay[1] if thay else "0"


def cac_goi(kho):
    return sorted(p.parent for p in (Path(kho) / "packs").glob("*/naota-pack.yaml"))


def doc_json(tep):
    return json.loads(Path(tep).read_text(encoding="utf-8"))


def _ten_da_xem(dung, goi, da_xem):
    """Các tên tham số người xem đã ghi cho một lời gọi dùng **bien. None khi chưa ai xem."""
    for m in da_xem.get("mo", ()):
        if (m["goi"], m["tep"], m["ten"]) == (goi, dung.tep, dung.ten):
            return [f"{dung.ten.split('(')[0]}({x})" for x in m["la"]]
    return None


def soat_goi(goi, du_lieu, da_xem):
    """(các câu báo lỗi của một gói, các mục đã xem được dùng tới)."""
    goi = Path(goi)
    hua = max(ban_hua(goi), du_lieu["moc"]["cu_nhat"], key=_so)
    co_do = {t for m in da_xem.get("co_do", ()) if m["goi"] == goi.name for t in m["ten"]}
    quen = {(b["tep"], b["la"]) for b in da_xem.get("bi_danh", ()) if b["goi"] == goi.name}
    loi, da_dung = [], set()
    for d in soi_goi(goi, set(du_lieu["mo_dun"]), da_xem.get("bi_danh", ())):
        cho, ten = f"{goi.name}: {d.tep}:{d.dong}", [d.ten]
        if d.loai == "lot":
            if (d.tep, d.ten) in quen:
                da_dung.add(("bi_danh", d.tep, d.ten))
            else:
                loi.append(f"{cho}: mô đun `{d.ten}` của NAOTA được đưa sang chỗ khác nên không soát tiếp được. Gọi "
                           f"thẳng `{d.ten}.ten_ham`, hoặc ghi biến đó vào mục `bi_danh` của {DA_XEM}.")
            continue
        if d.loai == "mo":
            ten = _ten_da_xem(d, goi.name, da_xem)
            if ten is None:
                loi.append(f"{cho}: `{d.ten}` không đọc được. Ghi rõ tên khi gọi, hoặc liệt kê vào mục `mo` của "
                           f"{DA_XEM}.")
                continue
            da_dung.add(("mo", d.tep, d.ten))
        bang = du_lieu["thu_vien"] if d.loai == "thu_vien" else du_lieu["co_tu"]
        for t in ten:
            tu, mat = bang.get(t), du_lieu["mat_tu"].get(t)
            if tu is not None and mat is None and _so(tu) <= _so(hua):
                continue
            if t in co_do:
                da_dung.add(("co_do", t))
            elif tu is None:
                loi.append(f"{cho}: `{t}` không có trong {DU_LIEU}. Gõ sai tên, hoặc cần chạy "
                           "`python tools/ham_cua_app.py lam-moi <bản sao git của NAOTA>`.")
            elif mat is not None:
                loi.append(f"{cho}: `{t}` đã bị bỏ khỏi NAOTA từ bản {mat}.")
            else:
                loi.append(f"{cho}: `{t}` chỉ có từ NAOTA {tu}, mà gói hứa chạy từ {hua}. Thay bằng cách không cần nó, "
                           "hoặc nâng `compat` nếu thật sự phải có.")
    return list(dict.fromkeys(loi)), da_dung


def soat_kho(kho, du_lieu, da_xem):
    """Mọi lỗi của kho, gồm cả mục đã xem mà không còn ai dùng: để đó thì nó che lỗi mới."""
    loi, dung_toi = [], set()
    for goi in cac_goi(kho):
        cua_goi, da_dung = soat_goi(goi, du_lieu, da_xem)
        loi += cua_goi
        dung_toi |= {(goi.name, *x) for x in da_dung}
    for m in da_xem.get("bi_danh", ()):
        loi += _muc_thua("bi_danh", m, [(m["tep"], m["la"])], dung_toi)
    for m in da_xem.get("mo", ()):
        loi += _muc_thua("mo", m, [(m["tep"], m["ten"])], dung_toi)
    for m in da_xem.get("co_do", ()):
        loi += _muc_thua("co_do", m, [(t,) for t in m["ten"]], dung_toi)
    return loi


def _muc_thua(loai, muc, cac_khoa, dung_toi):
    ra = [] if str(muc.get("vi_sao") or "").strip() else [
        f"{muc['goi']}: mục `{loai}` cho `{cac_khoa[0][-1]}` trong {DA_XEM} chưa ghi `vi_sao`."]
    return ra + [f"{muc['goi']}: mục `{loai}` cho `{k[-1]}` trong {DA_XEM} không còn cần nữa. Hãy xoá nó."
                 for k in cac_khoa if (muc["goi"], loai, *k) not in dung_toi]


# ---------------------------------------------------------------- đọc mã của NAOTA

class NguonThuMuc:
    """Mã NAOTA nằm sẵn trên đĩa."""

    def __init__(self, goc):
        self.goc = Path(goc)

    def doc(self, duong):
        """(mã nhận diện nội dung, nội dung), hoặc None."""
        tep = self.goc / duong
        return (str(tep), tep.read_bytes()) if tep.is_file() else None


class NguonGit:
    """Mã NAOTA ở một commit, đọc qua một tiến trình git duy nhất vì phải hỏi hàng nghìn lần."""

    def __init__(self, commit, ong):
        self.commit, self.ong = commit, ong

    def doc(self, duong):
        self.ong.stdin.write(f"{self.commit}:{duong}\n".encode())
        self.ong.stdin.flush()
        dau = self.ong.stdout.readline().split()
        if dau[-1] == b"missing":
            return None
        than = self.ong.stdout.read(int(dau[2]))
        self.ong.stdout.read(1)
        return (dau[0].decode(), than) if dau[1] == b"blob" else None


def _git(kho, *lenh):
    return subprocess.run(["git", "-C", str(kho), *lenh], check=True, capture_output=True).stdout.decode("utf-8")


GIA_TRI, MO_DUN = "gia_tri", "mo_dun"


class App:
    """Trả lời một bản NAOTA có tên nào đó hay không."""

    _da_doc = {}  # mã nội dung -> bảng tên; tệp không đổi giữa hai bản thì không đọc lại

    def __init__(self, nguon):
        self.nguon, self._mo = nguon, {}

    def bang(self, mo_dun):
        """Bảng tên của một mô đun (xem `_bang_ten`), None khi bản này không có mô đun đó."""
        if mo_dun not in self._mo:
            duong = "server/" + mo_dun.replace(".", "/")
            thay = self.nguon.doc(duong + ".py") or self.nguon.doc(duong + "/__init__.py")
            if thay and thay[0] not in self._da_doc:
                self._da_doc[thay[0]] = _bang_ten(ast.parse(thay[1].decode("utf-8-sig")).body)
            self._mo[mo_dun] = self._da_doc[thay[0]] if thay else None
        return self._mo[mo_dun]

    def trong_mo_dun(self, mo_dun, ten, sau=0):
        """(mô đun chứa, nút AST hoặc GIA_TRI hoặc MO_DUN) của một tên, đi theo import. None khi không có."""
        bang = self.bang(mo_dun)
        if bang is None or sau > 12:
            return None
        nut = bang.get(ten)
        if nut is None:
            return next(filter(None, (self.trong_mo_dun(m, ten, sau + 1) for m in bang.get("*", ()))), None)
        if isinstance(nut, tuple):
            mo, con = nut
            if self.bang(mo) is None:
                return mo_dun, GIA_TRI  # của thư viện ngoài
            if con is None:
                return mo, MO_DUN
            return self.trong_mo_dun(mo, con, sau + 1)
        if isinstance(nut, (ast.Name, ast.Attribute)):  # tên_cũ = tên_mới
            goc, *con = ast.unparse(nut).split(".")
            dich = self.trong_mo_dun(mo_dun, goc, sau + 1) if goc != ten else None
            for x in con:
                dich = dich and self.con(*dich, x, sau + 1)
            return dich or (mo_dun, GIA_TRI)
        return mo_dun, nut

    def con(self, mo_dun, nut, ten, sau=0):
        """Như trên, cho `ten` đứng sau dấu chấm của một thứ đã tìm thấy."""
        if nut == MO_DUN:
            return self.trong_mo_dun(mo_dun, ten, sau)
        if not isinstance(nut, ast.ClassDef):
            return mo_dun, GIA_TRI  # phương thức của một giá trị thường, ví dụ BANG.get
        co = _bang_lop(nut).get(ten)
        if co is not None:
            return mo_dun, co
        for cha in nut.bases:
            goc = self.trong_mo_dun(mo_dun, cha.id, sau + 1) if isinstance(cha, ast.Name) and sau < 12 else None
            co = goc and self.con(*goc, ten, sau + 1)
            if co:
                return co
        return None

    def co(self, ten):
        """Bản này có `ten` không. `ten` viết theo cách ghi ở đầu tệp."""
        duong, _, tham_so = ten.partition("(")
        dau, *con = duong.split(".")
        if dau == CTX:
            dang = self.trong_mo_dun(*LOP_CTX)
        else:
            dang = (dau, MO_DUN) if self.bang(dau) is not None else None
        trong_lop = False
        for x in con:
            if not dang:
                return False
            trong_lop = isinstance(dang[1], ast.ClassDef)
            dang = self.con(*dang, x)
        if not dang or not tham_so:
            return bool(dang)
        return _nhan_tham_so(dang[1], tham_so[:-1], trong_lop)


def _nhan_tham_so(nut, tham_so, trong_lop):
    if isinstance(nut, ast.ClassDef):
        nut, trong_lop = _bang_lop(nut).get("__init__"), True
    if not isinstance(nut, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return True  # không phải hàm viết bằng def: không đoán
    a = nut.args
    vi_tri = [x.arg for x in [*a.posonlyargs, *a.args]]
    if trong_lop and not any(ast.unparse(d) == "staticmethod" for d in nut.decorator_list):
        vi_tri = vi_tri[1:]
    if tham_so.startswith("#"):
        return a.vararg is not None or int(tham_so[1:]) <= len(vi_tri)
    return a.kwarg is not None or tham_so in vi_tri or tham_so in [x.arg for x in a.kwonlyargs]


def _bang_ten(than):
    """Tên ở mức ngoài cùng, nhìn vào cả if / try / with / for. Giá trị: nút AST của hàm, lớp hay tên khác; bộ
    (mô đun, tên hoặc None) cho import; GIA_TRI cho phần còn lại. Khoá "*" giữ các mô đun được import *."""
    ra = {}
    for lenh in than:
        if isinstance(lenh, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            ra[lenh.name] = lenh
        elif isinstance(lenh, ast.Import):
            for a in lenh.names:
                ra[a.asname or a.name.split(".")[0]] = (a.name if a.asname else a.name.split(".")[0], None)
        elif isinstance(lenh, ast.ImportFrom):
            for a in lenh.names:
                if a.name == "*":
                    ra.setdefault("*", []).append(lenh.module or "")
                else:
                    ra[a.asname or a.name] = (lenh.module or "", a.name)
        elif isinstance(lenh, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            for d in lenh.targets if isinstance(lenh, ast.Assign) else [lenh.target]:
                if isinstance(d, ast.Name):
                    ra[d.id] = lenh.value if isinstance(lenh.value, (ast.Name, ast.Attribute)) else GIA_TRI
                elif isinstance(d, (ast.Tuple, ast.List)):
                    ra.update({t: GIA_TRI for t in _ten_gan(d)})
        else:
            khoi = [getattr(lenh, phan, None) or [] for phan in ("body", "orelse", "finalbody")]
            for con in khoi + [bat.body for bat in getattr(lenh, "handlers", ())]:
                for t, v in _bang_ten(con).items():
                    ra.setdefault(t, v)
    return ra


def _bang_lop(lop):
    """Phương thức, thuộc tính lớp, và mọi self.x được gán trong phương thức."""
    ra = {}
    for ham in lop.body:
        if isinstance(ham, (ast.FunctionDef, ast.AsyncFunctionDef)) and ham.args.args:
            minh = ham.args.args[0].arg
            for nut in ast.walk(ham):
                if isinstance(nut, ast.Attribute) and isinstance(nut.ctx, ast.Store) \
                        and isinstance(nut.value, ast.Name) and nut.value.id == minh:
                    ra[nut.attr] = GIA_TRI
    return {**ra, **_bang_ten(lop.body)}


# ---------------------------------------------------------------- làm mới dữ liệu

def cac_ban(kho, nhanh):
    """[(số bản, commit)] từ cũ tới mới, mỗi số bản lấy commit đầu tiên mang số đó."""
    ra = {}
    for commit in _git(kho, "log", "--first-parent", "--reverse", "--format=%H", nhanh, "--", "VERSION").split():
        ban = _git(kho, "show", f"{commit}:VERSION").strip().lstrip("\ufeff")
        if re.fullmatch(r"\d+\.\d+\.\d+", ban):
            ra.setdefault(ban, commit)
    return list(ra.items())


def _co_thu_vien(nguon, ten):
    can = CAI_BANG.get(ten, ten).lower().replace("_", "-")
    thay = nguon.doc("requirements.txt")
    dong = thay[1].decode("utf-8", "replace").lower().replace("_", "-").splitlines() if thay else []
    return any(re.split(r"[\s\[<>=!~;#]", d.strip(), maxsplit=1)[0] == can for d in dong)


def gom_ten(cac_kho, mo_dun, da_xem):
    """(tên của app, thư viện ngoài) mà mọi gói trong các kho đang dùng."""
    ten, thu_vien = set(), set()
    for goi in (g for kho in cac_kho for g in cac_goi(kho)):
        for d in soi_goi(goi, mo_dun, da_xem.get("bi_danh", ())):
            if d.loai == "thu_vien":
                thu_vien.add(d.ten)
            elif d.loai == "ten":
                ten.add(d.ten)
            elif d.loai == "mo":
                ten.update(_ten_da_xem(d, goi.name, da_xem) or ())
    return ten, thu_vien


def _khoang(ten, theo_ban):
    """(bản đầu của lần có mặt gần nhất, bản đã bỏ nó hoặc None). Bỏ rồi thêm lại thì chỉ tính từ lần thêm lại."""
    tu = mat = None
    for ban, co in theo_ban:
        if ten in co:
            if tu is None or mat is not None:
                tu, mat = ban, None
        elif tu is not None and mat is None:
            mat = ban
    return tu, mat


def lam_moi(kho_naota, nhanh, cac_kho, da_xem):
    """Nội dung mới của tệp dữ liệu, dựng từ lịch sử git của NAOTA."""
    ban = cac_ban(kho_naota, nhanh)
    if not ban:
        raise SystemExit(f"Không thấy bản nào trong lịch sử tệp VERSION của {nhanh}. Bản sao git có đủ lịch sử không?")
    tep = _git(kho_naota, "ls-tree", "-r", "--name-only", nhanh, "server/").splitlines()
    mo_dun = {t.split("/")[1].removesuffix(".py") for t in tep if t.endswith(".py")}
    ten, thu_vien = gom_ten(cac_kho, mo_dun, da_xem)
    co_ten, co_tv = [], []
    with subprocess.Popen(["git", "-C", str(kho_naota), "cat-file", "--batch"], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as ong:
        for so, commit in ban:
            app = App(NguonGit(commit, ong))
            co_ten.append((so, {t for t in ten if app.co(t)}))
            co_tv.append((so, {t for t in thu_vien if _co_thu_vien(app.nguon, t)}))
    ra = {"moc": {"cu_nhat": ban[0][0], "moi_nhat": ban[-1][0]}, "co_tu": {}, "mat_tu": {}, "thu_vien": {},
          "mo_dun": sorted(mo_dun)}
    for cac_ten, theo_ban, khoa in ((ten, co_ten, "co_tu"), (thu_vien, co_tv, "thu_vien")):
        for t in sorted(cac_ten):
            tu, mat = _khoang(t, theo_ban)
            if tu:
                ra[khoa][t] = tu
            if mat:
                ra["mat_tu"][t] = mat
    return ra


# ---------------------------------------------------------------- dòng lệnh

def main(doi_so=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    lenh = argparse.ArgumentParser(description="Soát hàm của NAOTA mà các gói đang gọi.")
    lenh.add_argument("viec", nargs="?", choices=("soat", "liet-ke", "lam-moi"), default="soat")
    lenh.add_argument("naota", nargs="?", help="bản sao git của NAOTA, chỉ dùng cho lam-moi")
    lenh.add_argument("--kho", action="append", default=[], help="thư mục chứa packs/, dùng được nhiều lần")
    lenh.add_argument("--nhanh", default="origin/main")
    chon = lenh.parse_args(doi_so)
    da_xem = doc_json(GOC / DA_XEM)

    if chon.viec == "lam-moi":
        if not chon.naota:
            lenh.error("lam-moi cần đường dẫn tới bản sao git của NAOTA")
        moi = lam_moi(chon.naota, chon.nhanh, [GOC, *chon.kho], da_xem)
        (GOC / DU_LIEU).write_text(json.dumps(moi, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(f"Đã ghi {len(moi['co_tu'])} tên, từ NAOTA {moi['moc']['cu_nhat']} tới {moi['moc']['moi_nhat']}.")
        return 0

    du_lieu = doc_json(GOC / DU_LIEU)
    if chon.viec == "liet-ke":
        for goi in (g for kho in chon.kho or [GOC] for g in cac_goi(kho)):
            for d in sorted(soi_goi(goi, set(du_lieu["mo_dun"]), da_xem["bi_danh"]), key=lambda d: (d.ten, d.tep, d.dong)):
                tu = du_lieu["co_tu"].get(d.ten) or du_lieu["thu_vien"].get(d.ten) or "?"
                print(f"{goi.name}\t{d.ten}\t{tu}\t{d.tep}:{d.dong}\t{d.loai}")
        return 0
    if chon.kho:  # chỗ khác có thể chỉ chứa vài gói, nên không soát mục đã xem bị thừa
        loi = [cau for kho in chon.kho for goi in cac_goi(kho) for cau in soat_goi(goi, du_lieu, da_xem)[0]]
    else:
        loi = soat_kho(GOC, du_lieu, da_xem)
    print("\n".join(loi) if loi else "XANH: mọi hàm của NAOTA mà các gói gọi đều có trong bản gói đã hứa.")
    return 1 if loi else 0


if __name__ == "__main__":
    sys.exit(main())

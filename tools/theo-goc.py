"""Keeps store packs in step with the GitHub repo of their author.

    python tools/theo-goc.py                       every pack that has a theo-goc/<id>.json
    python tools/theo-goc.py naota.rea             only this one
    python tools/theo-goc.py --check               say what is new, write nothing
    python tools/theo-goc.py --text-only           nobody is watching: write only what needs no reader
    python tools/theo-goc.py --offline             apply edited configs and translations, no network
    python tools/theo-goc.py --offline --index     same, and copy the card texts into index.json
    python tools/theo-goc.py --viet-lai-trang      pack again, quietly, the packs whose page or manifest remark
                                                   is worded the old way (no network; add --check to look first)

A pack text is an order to an AI that can run commands on a customer's machine. So with
--text-only everything waits for a person, except the few cases tg_xet.py can prove harmless.
Without that flag the person has decided, and waiting changes are written too.

New wording of the tool's own notes is never a reason for a release. --viet-lai-trang is the one
deliberate way to publish it: the owner asks for every published page to read the new way. It keeps
the version (the app compares version numbers only, so no customer is told to update) and packs the
same version again as <id>-<version>-r2.zip, then -r3...; index.json points to the new file and the
old one stays. It takes nothing from the author's repo, and a pack with any other pending
difference is left for the normal run. The next real release goes back to the plain zip name.

For CI: results go to GITHUB_OUTPUT, and a Markdown page for the reviewer to the file named by
THEO_GOC_BAO_CAO. Exit code 0 fine, 1 some pack failed, 2 wrong flags.
"""
import argparse
import hashlib
import os
import re
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import manifest_goi  # noqa: E402
import tg_kho  # noqa: E402
import tg_noi_dung as nd  # noqa: E402
import tg_xet as xet  # noqa: E402
from tg_cau_hinh import MA_COMMIT, CauHinh, LoiGoi, cac_ma, cau_hinh_da_kiem  # noqa: E402
from tg_repo import RepoGoc, ma_blob  # noqa: E402

GOC = Path(__file__).resolve().parent.parent
KE_TOI_DA = 150         # file names listed per pack before "and N more"


def sach(text) -> str:
    """One harmless line: upstream names must not become CI commands or fake log lines."""
    return nd.mot_dong(str(text)).replace("::", ": :").replace("##[", "## [")


def noi(text=""):
    print(sach(text) if not text.startswith("    ") else "    " + sach(text), flush=True)


@dataclass
class KeHoach:
    """What one pack would need, before anybody decided whether to do it."""
    c: CauHinh
    commit: str
    commit_cu: str = None
    thay: list = field(default_factory=list)
    khac: list = field(default_factory=list)
    con: set = field(default_factory=set)

    @property
    def tu_di(self):
        return all(k.tu_do for k in self.khac)

    @property
    def giay_phep(self):
        return any(k.giay_phep for k in self.khac)

    @property
    def link(self):
        if self.commit_cu and self.commit_cu != self.commit:
            return f"{self.c.url}/compare/{self.commit_cu}...{self.commit}"
        return f"{self.c.url}/tree/{self.commit}"


# ---------------------------------------------------------------- planning

class NguoiTheo:
    def __init__(self, kho: tg_kho.Kho, tam: Path):
        self.kho, self.tam, self._repo = kho, tam, {}

    def repo(self, ten: str) -> RepoGoc:
        if ten not in self._repo:
            self._repo[ten] = RepoGoc(ten, self.tam / f"r{len(self._repo)}")
        return self._repo[ten]

    def len_ke_hoach(self, c: CauHinh, idx: dict) -> KeHoach:
        kh = KeHoach(c, self.repo(c.repo).dau_nhanh(c.ref))
        cu = self.kho.da_ra(c.id, idx)
        ma_cu = str(((cu.muc or {}).get("upstream") or {}).get("commit") or "")
        kh.commit_cu = ma_cu if MA_COMMIT.fullmatch(ma_cu) else None
        (self._chi_tro if c.chi_cap_nhat_ref else self._chep)(kh, cu, idx)
        if any(k.viec != "dựng lại" for k in kh.khac):
            self._soi_giay_phep(kh)
        return kh

    def _chep(self, kh: KeHoach, cu: tg_kho.DaRa, idx: dict):
        c = kh.c
        if cu.chu or (cu.muc or {}).get("thuoc_goi"):
            raise LoiGoi("mã này đang là gói tách của một gói khác")
        san_co = {ma_blob(d): d for d in (cu.tep or {}).values()}
        g = nd.tu_goc(c, self.repo(c.repo), kh.commit, self.kho.goc, san_co)
        kh.con = {x.id for x in g.con}
        self._so_mot(kh, g, cu)
        for x in g.con:
            dr = self.kho.da_ra(x.id, idx)
            la = (dr.muc and dr.muc.get("thuoc_goi") != c.id) or (not dr.mat_thu_muc and dr.chu != c.id)
            if la or x.id == c.id or (self.kho.goc / "theo-goc" / f"{x.id}.json").exists():
                raise LoiGoi(f"mã gói tách `{x.id}` đã thuộc về một gói khác")
            self._so_mot(kh, x, dr)
        for ma in sorted(self.kho.goi_con(c.id, c.tach, idx) - kh.con):
            kh.thay.append(tg_kho.Thay(ma))
            kh.khac.append(xet.Khac(ma, "(cả gói)", "bỏ"))

    def _so_mot(self, kh: KeHoach, g: nd.Goi, cu: tg_kho.DaRa):
        nd.soat_duong_dan(g.tep)
        nghia = nd.du_lieu_manifest(kh.c, g)

        def tep(so_ban):
            return {**g.tep, nd.MANIFEST: nd.manifest_tu_sinh(kh.c, nghia, so_ban)}

        khac = xet.so_goi(g.id, cu.tep or {}, tep(cu.so_ban or "0.0.0"))
        if not khac and cu.muc is None:
            khac = [xet.Khac(g.id, "mục trong index.json", "thêm")]
        if khac:
            moi = self.kho.ban_ke(g.id, cu.so_ban, (cu.muc or {}).get("version"))
            kh.thay.append(tg_kho.Thay(g.id, tep(moi), moi, muc_index(kh.c, g, moi, kh.commit, cu.muc)))
        elif cu.mat_thu_muc:
            # Same content as the published zip: put that very content back, no new release.
            khac = [xet.Khac(g.id, "(thư mục gói)", "dựng lại", tu_do=True)]
            kh.thay.append(tg_kho.Thay(g.id, cu.tep))
        kh.khac += khac

    def _chi_tro(self, kh: KeHoach, cu: tg_kho.DaRa, _idx):
        c = kh.c
        if cu.mat_thu_muc or nd.MANIFEST not in cu.tep:
            raise LoiGoi("chưa có thư mục gói với naota-pack.yaml viết tay")
        if not cu.muc:
            raise LoiGoi("chưa có mục trong index.json")
        chu = cu.tep[nd.MANIFEST].decode("utf-8")
        o = tim_fetch(chu)
        if o.get("kind", ("",))[0] != "github" or "ref" not in o:
            raise LoiGoi("naota-pack.yaml không có `fetch` kiểu github")
        if o.get("repo", ("",))[0] != c.repo:
            raise LoiGoi(f"`fetch.repo` là {o.get('repo', ('trống',))[0]}, còn cấu hình ghi {c.repo}")
        dang, dau, cuoi = o["ref"]
        if dang == kh.commit:
            return
        moi = self.kho.ban_ke(c.id, cu.so_ban, cu.muc.get("version"))
        chu = manifest_goi.bump_version_line(chu[:dau] + kh.commit + chu[cuoi:], cu.so_ban, moi)
        muc = {**cu.muc, "version": moi, "updated": tg_kho.hom_nay(), "download": {}, "upstream": nguon_index(c, kh.commit)}
        kh.commit_cu = dang if MA_COMMIT.fullmatch(dang) else None
        kh.thay = [tg_kho.Thay(c.id, {**cu.tep, nd.MANIFEST: chu.encode("utf-8")}, moi, muc)]
        kh.khac = [xet.Khac(c.id, f"{nd.MANIFEST}: chỗ trỏ tới repo gốc", "đổi")]

    def _soi_giay_phep(self, kh: KeHoach):
        """Look for licence changes the pack content does not show. No proof counts as a difference."""
        if kh.commit_cu == kh.commit:
            return
        c, repo = kh.c, self.repo(kh.c.repo)
        cho = [m.thu_muc for m in c.lay] + [x["nguon"] for m in c.lay for x in m.chep_them]
        try:
            if not kh.commit_cu:
                raise LoiGoi("chưa rõ commit cũ")
            cu, moi = (xet.giay_phep_quanh_goi(repo.cay(x), cho, c.giay_phep_ghi_chu is not None,
                                               c.chi_cap_nhat_ref)
                       for x in (kh.commit_cu, kh.commit))
        except LoiGoi:
            kh.khac.append(xet.Khac(c.id, "chưa so được giấy phép ở repo gốc với bản đang phát hành", "chú ý"))
            return
        kh.khac += xet.so_giay_phep(c.id, cu, moi)


def tim_fetch(chu: str) -> dict:
    """{key: (value, start, end)} of the `fetch` block of a hand-written manifest, one-line or indented."""
    m = re.search(r"^fetch:.*(?:\r?\n(?:[ \t].*|#.*|[ \t]*(?=\r?\n)))*", chu, re.M)
    ra = {}
    if m:
        khoi = re.sub(r"(?m)(^|[ \t])#.*$", lambda x: " " * len(x.group()), m.group())
        for k in re.finditer(r"""(?:^|[\s{,])(kind|repo|ref|path)[ \t]*:[ \t]*["']?([^\s"',}#]+)""", khoi):
            ra.setdefault(k.group(1), (k.group(2), m.start() + k.start(2), m.start() + k.end(2)))
    return ra


def nguon_index(c: CauHinh, commit: str) -> dict:
    return {"repo": c.repo, "ref": c.ref, "commit": commit, "synced": tg_kho.hom_nay()}


def muc_index(c: CauHinh, g: nd.Goi, so_ban: str, commit: str, cu: dict) -> dict:
    nghia = nd.du_lieu_manifest(c, g)
    ra = {"id": g.id, "kind": "skill" if g.provides.get("skills") else "agent", **g.the,
          "version": so_ban, "author": nghia["author"],
          "tier": "code" if any(p.lower().endswith(".py") for p in g.tep) else "data", "verified": True,
          "updated": tg_kho.hom_nay(), "homepage": f"{nd.KHO_WEB}/tree/main/packs/{g.id}",
          "source": nghia["homepage"], "license": nghia["license"]}
    if g.agent:
        ra["thuoc_goi"] = c.id
    else:
        ra["upstream"] = nguon_index(c, commit)
        if "icon" in c.hien_thi:
            ra["icon"] = c.hien_thi["icon"]
    ra.update(provides=g.provides, download={})
    # Keys somebody else added by hand stay; the ones that depend on the config do not.
    return {**ra, **{k: v for k, v in (cu or {}).items() if k not in ra and k not in ("icon", "upstream", "thuoc_goi")}}


# ---------------------------------------------------------------- carrying a plan out

def lam(kho: tg_kho.Kho, kh: KeHoach, idx: dict, ghi: bool):
    """Prepare the plan and, if `ghi`, put it in place. Raises when the app would refuse the result."""
    with kho.chuan_bi(kh.thay, ghi) as dot:
        moi = None
        if any(t.muc or t.tep is None for t in kh.thay):
            if kh.c.chi_cap_nhat_ref:
                kh.con = kho.goi_con(kh.c.id, None, idx)
            moi = tg_kho.xep_index(idx, kh.c.id, {t.id: t.muc for t in kh.thay if t.muc}, kh.con)
        if ghi:
            dot.ap_dung(moi)


def dau_van(cac_kh: list) -> str:
    """Same offer, same mark. Dates and zip bytes are left out: they change without any news."""
    h = hashlib.sha256()
    for t in sorted((t for kh in cac_kh for t in kh.thay), key=lambda t: t.id):
        h.update(f"{t.id}\n".encode())
        for p in sorted(t.tep or {}):
            h.update(f"{p}\0{hashlib.sha256(t.tep[p]).hexdigest()}\n".encode())
    return h.hexdigest()[:16]


def ten_ban(kh: KeHoach) -> list:
    """[(id, version)] of what a plan writes; a folder put back shows the version it already had."""
    return [(t.id, t.so_ban or nd.hieu_manifest(t.tep, t.id).get("version", ""))
            for t in kh.thay if t.tep is not None]


# ---------------------------------------------------------------- telling people

def _xep_khac(kh: KeHoach) -> list:
    """Licences first, then what needs reading, pictures last: long lists get cut at the end."""
    return sorted(kh.khac, key=lambda k: (not k.giay_phep, k.tu_do, k.goi != kh.c.id, k.goi, k.duong))


def ke(kh: KeHoach, mo_dau: str):
    noi(f"{kh.c.id}: {mo_dau}")
    if kh.giay_phep:
        noi("    CHÚ Ý: có thay đổi về GIẤY PHÉP, đọc phần này trước.")
    noi(f"    Xem ở repo gốc: {kh.link}")
    cac = _xep_khac(kh)
    for k in cac[:KE_TOI_DA]:
        noi(f"    - {k.viec} {'' if k.goi == kh.c.id else k.goi + ': '}{k.duong}{' [giấy phép]' if k.giay_phep else ''}")
    if len(cac) > KE_TOI_DA:
        noi(f"    - và {len(cac) - KE_TOI_DA} chỗ khác nữa")


def trang_doc(cac_kh: list) -> str:
    """Markdown for the person who reads the pull request, short enough for a phone."""
    def ma(s):
        return "`" + sach(s).replace("`", "'")[:200] + "`"

    dong = ["Các gói dưới đây có nội dung mới từ tác giả. Lời dặn trong gói là lệnh cho AI chạy trên máy khách, "
            "nên cần đọc hết phần khác nhau rồi hãy bấm gộp. Chưa ưng thì đóng lại: khách không nhận gì, "
            "và kho không hỏi lại cho tới khi tác giả đổi tiếp.", ""]
    co_phep = [kh.c.id for kh in cac_kh if kh.giay_phep]
    if co_phep:
        dong += ["> [!WARNING]", "> Giấy phép có thay đổi: " + ", ".join(ma(x) for x in co_phep) + ". Hãy đọc trước tiên.", ""]
    moi_goi = max(4, 250 // max(len(cac_kh), 1))      # a pull request body has a size limit
    for kh in cac_kh:
        ban = ten_ban(kh)
        chinh = dict(ban).get(kh.c.id)
        dong += [f"### {kh.c.id}" + (f" {chinh}" if chinh else ""), ""]
        if len(ban) > (1 if chinh else 0):
            dong += [f"Kèm {len(ban) - (1 if chinh else 0)} gói tách.", ""]
        dong += [f"[Xem tác giả đã đổi gì]({kh.link})", ""]
        cac = _xep_khac(kh)
        dong += [f"- {'**Giấy phép**: ' if k.giay_phep else ''}{k.viec} "
                 f"{'' if k.goi == kh.c.id else ma(k.goi) + ' '}{ma(k.duong)}" for k in cac[:moi_goi]]
        if len(cac) > moi_goi:
            dong.append(f"- và {len(cac) - moi_goi} chỗ khác, xem ở thẻ Files changed")
        dong.append("")
    return "\n".join(dong)


def bao_ci(ghi: list, giu: list, loi: list):
    tep = os.environ.get("GITHUB_OUTPUT")
    if tep:
        tom_tat = "; ".join(f"{ma} {ban} ({kh.commit[:7]})" for kh in ghi for ma, ban in ten_ban(kh)) \
            or ", ".join(f"bỏ {t.id}" for kh in ghi for t in kh.thay)
        gia_tri = {"co_ghi": "1" if ghi else "0", "cho_doc": " ".join(kh.c.id for kh in giu), "tom_tat": tom_tat,
                   "dau_van": dau_van(ghi) if ghi else "", "loi": " ".join(x for x in loi if x in set(cac_ma(GOC)))}
        with open(tep, "a", encoding="utf-8", newline="\n") as f:
            f.writelines(f"{k}={nd.mot_dong(v)}\n" for k, v in gia_tri.items())
    trang = os.environ.get("THEO_GOC_BAO_CAO")
    if trang:
        Path(trang).write_text(trang_doc(ghi + giu), encoding="utf-8", newline="\n")


# ---------------------------------------------------------------- the two kinds of run

def tung_goi(cac_id: list, viec) -> list:
    """Run `viec(id)` for each pack; whatever goes wrong in one stays in that one. Returns failed ids."""
    loi = []
    for pid in cac_id:
        try:
            viec(pid)
        except LoiGoi as e:
            loi.append(pid)
            noi(f"{pid}: LỖI, giữ nguyên bản đang có. {e}")
        except Exception as e:  # noqa: BLE001 - an unforeseen problem must not stop the other packs
            loi.append(pid)
            noi(f"{pid}: LỖI ngoài dự tính, giữ nguyên bản đang có. {type(e).__name__}: {e}")
    return loi


def chay_dong_bo(cac_id: list, chi_xem: bool, vang_nguoi: bool) -> int:
    kho, ghi, giu = tg_kho.Kho(GOC), [], []
    with tempfile.TemporaryDirectory(prefix="tg-repo-", ignore_cleanup_errors=True) as tam:
        nguoi = NguoiTheo(kho, Path(tam))

        def viec(pid):
            c = cau_hinh_da_kiem(GOC, pid)
            if c.tat:
                return noi(f"{pid}: đang tắt, bỏ qua")
            idx = kho.doc_index()
            kh = nguoi.len_ke_hoach(c, idx)
            if not kh.khac:
                return noi(f"{pid}: không có gì mới")
            cho = vang_nguoi and not kh.tu_di
            lam(kho, kh, idx, ghi=not (chi_xem or cho))
            if chi_xem:
                return ke(kh, "có bản mới" + ("" if kh.tu_di else ", cần người đọc"))
            (giu if cho else ghi).append(kh)
            if cho:
                return ke(kh, "CHỜ NGƯỜI ĐỌC, chưa ghi gì")
            ban = ten_ban(kh)
            ke(kh, "đã ghi " + (", ".join(f"{m} {b}" for m, b in ban[:4]) or "phần bỏ đi")
               + (f" và {len(ban) - 4} gói tách nữa" if len(ban) > 4 else ""))

        loi = []
        try:
            loi = tung_goi(cac_id, viec)
        finally:
            if not chi_xem:
                bao_ci(ghi, giu, loi)
    noi(f"Tổng: {len(cac_id)} gói, ghi {len(ghi)}, chờ đọc {len(giu)}, lỗi {len(loi)}")
    return 1 if loi else 0


def chay_tai_cho(cac_id: list, chi_xem: bool, ca_index: bool) -> int:
    kho = tg_kho.Kho(GOC)

    def viec(pid):
        c = cau_hinh_da_kiem(GOC, pid)
        if c.tat or c.chi_cap_nhat_ref:
            return noi(f"{pid}: " + ("đang tắt" if c.tat else "chỉ trỏ tới repo gốc") + ", bỏ qua")
        cu = kho.doc_thu_muc(pid)
        if cu is None:
            raise LoiGoi("chưa có thư mục gói để sửa")
        g = nd.tu_dia(c, cu, GOC)
        co, thieu, thay, khac = [], [], [], []
        for x in [g] + g.con:
            tep = cu if x is g else kho.doc_thu_muc(x.id)
            if tep is None:
                thieu.append(x.id)
                continue
            m = nd.hieu_manifest(tep, x.id)
            if x is not g and m.get("thuoc_goi") != pid:
                raise LoiGoi(f"mã gói tách `{x.id}` đã thuộc về một gói khác")
            if not m.get("version"):
                raise LoiGoi(f"{x.id}: naota-pack.yaml không có version")
            moi = {**x.tep, nd.MANIFEST: nd.manifest_tu_sinh(c, nd.du_lieu_manifest(c, x), m["version"])}
            lech = xet.so_goi(x.id, tep, moi)
            if lech:
                thay.append(tg_kho.Thay(x.id, moi))
                khac += [f"{k.viec} {x.id}/{k.duong}" for k in lech]
            co.append((x, nd.hieu_manifest(moi, x.id) if lech else m))
        index, vang = _the_vao_index(kho, co) if ca_index else (None, [])
        if thay or index:
            with kho.chuan_bi(thay, ghi=not chi_xem) as dot:
                if not chi_xem:
                    dot.ap_dung(index)
        noi(f"{pid}: {'sẽ sửa' if chi_xem else 'đã sửa'} {len(thay)} thư mục" + (", có sửa index.json" if index else ""))
        for dong in khac[:KE_TOI_DA]:
            noi(f"    - {dong}")
        for ten, ds in (("Gói tách chưa có thư mục, lần đồng bộ tới sẽ tạo", thieu), ("Chưa có trong index.json", vang)):
            if ds:
                noi(f"    {ten}: {', '.join(ds)}")

    return 1 if tung_goi(cac_id, viec) else 0


def _the_vao_index(kho: tg_kho.Kho, cac_goi: list):
    """(new index text or None when equal, ids that have no entry). `cac_goi`: [(pack, manifest)].

    The manifest is the one left in the folder. It may word a card differently from today's config
    (a split pack is not rewritten for that), and the catalogue has to say what the pack says.
    Version, zip and dates belong to a release and are not touched."""
    idx = kho.doc_index()
    theo_ma = {p.get("id"): p for p in idx["packs"]}
    truoc = manifest_goi.dump_index(idx)
    for g, m in cac_goi:
        muc = theo_ma.get(g.id)
        if muc is None:
            continue
        try:
            muc.update(manifest_goi.store_text(m))
        except ValueError as e:
            raise LoiGoi(f"{g.id}: {nd.MANIFEST}: {e}") from None
        muc.update({k: m[k] for k in ("author", "provides") if k in m})
        if g.agent:
            muc["category_label"] = g.the["category_label"]
    sau = manifest_goi.dump_index(idx)
    return (sau.encode("utf-8") if sau != truoc else None), [g.id for g, _ in cac_goi if g.id not in theo_ma]


def chay_viet_lai_trang(cac_id: list, chi_xem: bool) -> int:
    """Pack again, under the same version, the packs that differ from their zip only in our own wording.

    The version, the dates and the card stay as they are: new installs get the new file, nobody who
    has the pack hears of an update. Three locks keep the author's content out of it: the folder must
    equal the zip customers get, the renewed pack must show no difference tg_xet.py counts, and what
    is packed may differ from that zip in the page and the manifest only."""
    kho = tg_kho.Kho(GOC)
    cua_ta = {nd.MANIFEST, nd.TRANG_NGUON}

    def viec(pid):
        c = cau_hinh_da_kiem(GOC, pid)
        if c.tat or c.chi_cap_nhat_ref:
            return noi(f"{pid}: " + ("đang tắt" if c.tat else "trang của gói này viết tay") + ", bỏ qua")
        cu = kho.doc_thu_muc(pid)
        if cu is None:
            raise LoiGoi("chưa có thư mục gói")
        idx = kho.doc_index()
        muc = {p.get("id"): p for p in idx["packs"]}
        if pid not in muc:
            raise LoiGoi("chưa có mục trong index.json")
        g = nd.tu_dia(c, cu, GOC)
        thay, de_lai = [], []
        for x in [g] + g.con:
            tep = cu if x is g else kho.doc_thu_muc(x.id)
            if tep is None:
                continue            # a split pack not made yet: the next sync creates it, in the new wording
            m = nd.hieu_manifest(tep, x.id)
            so_cu = m.get("version")
            if x.id not in muc or not so_cu or (x is not g and m.get("thuoc_goi") != pid):
                de_lai.append(f"{x.id}: chưa phát hành hoặc không thuộc gói này")
                continue
            moi = {**x.tep, nd.MANIFEST: nd.manifest_tu_sinh(c, nd.du_lieu_manifest(c, x), so_cu)}
            if moi == tep:
                continue
            if xet.so_goi(x.id, tep, moi):
                de_lai.append(f"{x.id}: còn thay đổi khác ngoài câu chữ, hãy chạy --offline hoặc đồng bộ trước")
                continue
            if kho.doc_zip(muc[x.id]) != tep:
                de_lai.append(f"{x.id}: thư mục gói khác tệp zip đang phát hành")
                continue
            if so_cu != muc[x.id].get("version"):
                de_lai.append(f"{x.id}: số bản trong thư mục gói khác index.json")
                continue
            if xet.y_nghia_manifest(tep, x.id) != xet.y_nghia_manifest(moi, x.id):
                # The card of a split pack would come out cut another way. That is not wording of
                # the page, so the manifest keeps every byte.
                moi[nd.MANIFEST] = tep[nd.MANIFEST]
                if moi == tep:
                    continue
            la = sorted(p for p in set(tep) | set(moi) if tep.get(p) != moi.get(p) and p not in cua_ta)
            if la:
                raise LoiGoi(f"{x.id}: sẽ đổi cả {la[0]}, không phải chỉ câu chữ")
            # Same version, next free -rN name, same dates: the entry changes in `download` only.
            thay.append(tg_kho.Thay(x.id, moi, so_cu, dict(muc[x.id]), lan=kho.lan_ke(x.id, so_cu)))
        if thay:
            with kho.chuan_bi(thay, ghi=not chi_xem) as dot:
                con = {i for i, p in muc.items() if p.get("thuoc_goi") == pid}
                index = tg_kho.xep_index(idx, pid, {t.id: t.muc for t in thay}, con, giu_ngay=True)
                if not chi_xem:
                    dot.ap_dung(index)
        noi(f"{pid}: {'sẽ đóng lại' if chi_xem else 'đã đóng lại'} {len(thay)} gói, giữ nguyên số bản, chỉ đổi câu chữ của NAOTA"
            if thay else f"{pid}: câu chữ đã là bản mới, không đóng lại")
        for t in thay[:KE_TOI_DA]:
            noi(f"    - {t.id} {t.so_ban} ({tg_kho.dong_goi.ten_zip(t.id, t.so_ban, t.lan)})")
        if len(thay) > KE_TOI_DA:
            noi(f"    - và {len(thay) - KE_TOI_DA} gói nữa")
        for dong in de_lai[:KE_TOI_DA]:
            noi(f"    để lại {dong}")

    return 1 if tung_goi(cac_id, viec) else 0


def main(argv=None) -> int:
    for luong in (sys.stdout, sys.stderr):
        luong.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(prog="theo-goc.py", description="Giữ các gói trong kho khớp với repo của tác giả.",
                                 allow_abbrev=False)
    ap.add_argument("ids", nargs="*", metavar="mã-gói", help="bỏ trống là làm mọi gói")
    ap.add_argument("--check", "--kiem", dest="xem", action="store_true", help="chỉ xem có gì mới, không ghi")
    ap.add_argument("--text-only", "--khong-ma", dest="vang", action="store_true",
                    help="chạy lúc vắng người: cái gì cần đọc thì để lại")
    ap.add_argument("--offline", action="store_true", help="không dùng mạng, chỉ áp cấu hình và bản dịch")
    ap.add_argument("--index", action="store_true", help="đi cùng --offline: chép cả tên, mô tả vào index.json")
    ap.add_argument("--viet-lai-trang", dest="viet_lai", action="store_true",
                    help="đóng lại, giữ nguyên số bản, các gói chỉ khác câu chữ của NAOTA (trang nguồn, ghi chú đầu manifest); "
                         "khách đang dùng không bị báo cập nhật; không dùng mạng")
    a = ap.parse_args(argv)
    if a.index and not a.offline:
        ap.error("--index chỉ dùng cùng --offline")
    if a.viet_lai and (a.index or a.vang):
        ap.error("--viet-lai-trang không đi cùng --index hay --text-only")
    ids = list(dict.fromkeys(a.ids)) or cac_ma(GOC)
    if a.viet_lai:
        return chay_viet_lai_trang(ids, a.xem)
    if a.offline:
        return chay_tai_cho(ids, a.xem, a.index)
    return chay_dong_bo(ids, a.xem, a.vang)


if __name__ == "__main__":
    sys.exit(main())

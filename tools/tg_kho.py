"""The store on disk: what is published, the next version number, and writing a release.

A release touches several folders, zips and index.json. All of it is prepared next to the store
first, then moved into place, and moved back if any step fails.
"""
import datetime
import hashlib
import importlib.util
import json
import os
import re
import shutil
import tempfile
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path

import manifest_goi
from tg_cau_hinh import LoiGoi
from tg_noi_dung import hieu_manifest

MB = 1024 * 1024
TRAN = {"tep": 5 * MB, "so_tep": 500, "giai_nen": 40 * MB, "zip": 25 * MB, "nen": 100, "index": 500}
_SO_BAN = re.compile(r"\d+\.\d+\.\d+", re.A)
_DUOI_DONG_LAI = re.compile(r"-r\d+$", re.A)      # a version packed again keeps its number


def _nap_dong_goi():
    spec = importlib.util.spec_from_file_location("dong_goi", Path(__file__).resolve().parent / "dong-goi.py")
    mo_dun = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mo_dun)
    return mo_dun


dong_goi = _nap_dong_goi()


def hom_nay() -> str:
    return datetime.date.today().isoformat()


@dataclass
class DaRa:
    """One pack as published now. `tep` is None when neither folder nor zip can be read."""
    muc: dict = None
    tep: dict = None
    so_ban: str = None
    mat_thu_muc: bool = False
    chu: str = None         # bundle id a split pack belongs to


@dataclass
class Thay:
    """One change to make. `tep` None = take the pack away; `so_ban` None = folder only, no release.

    `lan` above 1 = the same version packed again under the name ...-r<lan>.zip (see `Kho.lan_ke`)."""
    id: str
    tep: dict = None
    so_ban: str = None
    muc: dict = None
    lan: int = 1


class Kho:
    def __init__(self, goc: Path):
        self.goc, self.goi, self.dist, self.tep_index = goc, goc / "packs", goc / "dist", goc / "index.json"

    # ---- reading

    def doc_index(self) -> dict:
        try:
            idx = json.loads(self.tep_index.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise LoiGoi(f"không đọc được index.json: {e}") from None
        if not isinstance(idx, dict) or not isinstance(idx.get("packs"), list) \
                or not all(isinstance(p, dict) for p in idx["packs"]):
            raise LoiGoi("index.json không có danh sách `packs` đúng dạng")
        return idx

    def doc_thu_muc(self, pid: str):
        d = self.goi / pid
        if not d.is_dir():
            return None
        return {p.relative_to(d).as_posix(): p.read_bytes() for p in dong_goi.tep_dong_goi(d)}

    def doc_zip(self, muc: dict):
        """Content of the published zip, only if it is still the file index.json vouches for."""
        tai = muc.get("download") or {}
        tep = self.dist / Path(str(tai.get("url") or "-")).name
        try:
            if hashlib.sha256(tep.read_bytes()).hexdigest() != tai.get("sha256"):
                return None
            with zipfile.ZipFile(tep) as z:
                return {i.filename: z.read(i) for i in z.infolist() if not i.is_dir()}
        except (OSError, zipfile.BadZipFile):
            return None

    def da_ra(self, pid: str, idx: dict) -> DaRa:
        muc = next((p for p in idx["packs"] if p.get("id") == pid), None)
        tep = self.doc_thu_muc(pid)
        mat = tep is None
        if mat and muc:
            tep = self.doc_zip(muc)
        m = hieu_manifest(tep, pid) if tep and manifest_goi.MANIFEST in tep else {}
        return DaRa(muc, tep, m.get("version") or (muc or {}).get("version"), mat, m.get("thuoc_goi"))

    def goi_con(self, me: str, tach, idx: dict) -> set:
        """Ids of the split packs that belong to bundle `me`, by index or by folder."""
        ra = {p.get("id") for p in idx["packs"] if p.get("thuoc_goi") == me}
        for d in self.goi.glob(f"{tach}*") if tach else ():
            if d.is_dir() and (manifest_goi.doc_manifest(d) or {}).get("thuoc_goi") == me:
                ra.add(d.name)
        return ra

    def ban_ke(self, pid: str, *dang_co) -> str:
        """1.0.0 for an id never seen, else one above every version ever released under it."""
        dau, co = pid.replace(".", "-") + "-", [str(v) for v in dang_co if v]
        co += [_DUOI_DONG_LAI.sub("", z.stem[len(dau):]) for z in self.dist.glob(dau + "*.zip")]
        so = [tuple(map(int, v.split("."))) for v in co if _SO_BAN.fullmatch(v)]
        return manifest_goi.bump_patch(".".join(map(str, max(so)))) if so else "1.0.0"

    def lan_ke(self, pid: str, so_ban: str) -> int:
        """Which packing of this version is free: 1 for a version never packed, else 2, 3... (-r2, -r3)."""
        return dong_goi.lan_ke(pid, so_ban, self.dist)

    # ---- writing

    def chuan_bi(self, cac_thay: list, ghi: bool) -> "DotGhi":
        return DotGhi(self, cac_thay, ghi)


def _doi_ten(tu: Path, den: Path):
    """Windows refuses a rename while a virus scanner or indexer still holds a file."""
    for lan in range(6):
        try:
            return os.replace(tu, den)
        except PermissionError:
            if lan == 5:
                raise
            time.sleep(0.2 * (lan + 1))


def _xoa(d: Path):
    def ep(ham, p, _):
        os.chmod(p, 0o700)
        ham(p)
    shutil.rmtree(d, onerror=ep)


class DotGhi:
    """A prepared release. Used as a context manager: the working folder goes away at the end.

    With ghi=False everything is prepared and measured outside the store, to find out whether
    the app would accept it, and `ap_dung` must not be called."""

    def __init__(self, kho: Kho, cac_thay: list, ghi: bool):
        self.kho, self.cac_thay = kho, cac_thay
        self.tam = Path(tempfile.mkdtemp(prefix=".tg-", dir=kho.goc if ghi else None))
        self.zip = {}
        try:
            for i, t in enumerate(cac_thay):
                if t.tep is not None:
                    self._dung(i, t)
        except BaseException:
            _xoa(self.tam)
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_):
        try:
            _xoa(self.tam)
        except OSError:
            pass            # a leftover hidden folder is harmless, a false failure is not

    def _dung(self, i: int, t: Thay):
        _soat_tran(t)
        goc = self.tam / f"m{i}"
        for p, d in t.tep.items():
            (goc / p).parent.mkdir(parents=True, exist_ok=True)
            (goc / p).write_bytes(d)
        if t.so_ban is None:
            return
        ten = dong_goi.ten_zip(t.id, t.so_ban, t.lan)
        dong_goi.viet_zip(goc, self.tam / ten)
        khoi = (self.tam / ten).read_bytes()
        if len(khoi) > TRAN["zip"]:
            raise LoiGoi(f"{t.id}: tệp zip nặng {len(khoi) / MB:.1f} MB, quá mức {TRAN['zip'] // MB} MB")
        with zipfile.ZipFile(self.tam / ten) as z:
            for x in z.infolist():
                if x.file_size > TRAN["nen"] * max(x.compress_size, 1):
                    raise LoiGoi(f"{t.id}: {x.filename} nén quá {TRAN['nen']} lần, NAOTA coi là zip phá máy")
        self.zip[t.id] = ten
        if t.muc is not None:
            t.muc["download"] = {"url": f"dist/{ten}", "sha256": hashlib.sha256(khoi).hexdigest(), "size": len(khoi)}

    def ap_dung(self, index: bytes = None):
        """Move everything into place; on any failure put back what was there."""
        lui = []
        try:
            for i, t in enumerate(self.cac_thay):
                if t.id in self.zip:
                    dich = self.kho.dist / self.zip[t.id]
                    dich.parent.mkdir(exist_ok=True)
                    if dich.exists():
                        raise LoiGoi(f"{dich.name} đã phát hành, không ghi đè")
                    _doi_ten(self.tam / self.zip[t.id], dich)
                    lui.append((dich, self.tam / self.zip[t.id]))
                cho = self.kho.goi / t.id
                cho.parent.mkdir(exist_ok=True)
                if cho.exists():
                    _doi_ten(cho, self.tam / f"c{i}")
                    lui.append((self.tam / f"c{i}", cho))
                if t.tep is not None:
                    _doi_ten(self.tam / f"m{i}", cho)
                    lui.append((cho, self.tam / f"m{i}"))
            if index is not None:
                (self.tam / "index").write_bytes(index)
                _doi_ten(self.tam / "index", self.kho.tep_index)
        except BaseException:
            for tu, den in reversed(lui):
                _doi_ten(tu, den)
            raise


def _soat_tran(t: Thay):
    for p, d in t.tep.items():
        if len(d) > TRAN["tep"]:
            raise LoiGoi(f"{t.id}: {p} nặng {len(d) / MB:.1f} MB, quá mức {TRAN['tep'] // MB} MB một tệp")
    if len(t.tep) > TRAN["so_tep"]:
        raise LoiGoi(f"{t.id}: có {len(t.tep)} tệp, quá mức {TRAN['so_tep']}")
    tong = sum(map(len, t.tep.values()))
    if tong > TRAN["giai_nen"]:
        raise LoiGoi(f"{t.id}: nặng {tong / MB:.1f} MB khi mở ra, quá mức {TRAN['giai_nen'] // MB} MB")


def xep_index(idx: dict, me: str, muc_moi: dict, con: set, giu_ngay: bool = False) -> bytes:
    """New index text: bundle `me` keeps its place, its split packs follow it in id order.

    `muc_moi`: {id: entry} to put in. `con`: ids that are split packs of `me` after this release.
    `giu_ngay`: a quiet repack is no news, so the date of the catalogue stays."""
    cu = {p.get("id"): p for p in idx["packs"]}
    con_cu = {p for p in cu if cu[p].get("thuoc_goi") == me} | con

    def khoi():
        return [muc_moi.get(me) or cu[me]] + [muc_moi.get(c) or cu[c] for c in sorted(con)]

    packs = []
    for p in idx["packs"]:
        if p.get("id") == me:
            packs += khoi()
        elif p.get("id") not in con_cu:
            packs.append(p)
    if me not in cu:
        packs += khoi()
    if len(packs) > max(TRAN["index"], len(idx["packs"])):
        raise LoiGoi(f"danh mục sẽ có {len(packs)} gói, NAOTA chỉ đọc {TRAN['index']} gói đầu")
    return manifest_goi.dump_index({**idx, **({} if giu_ngay else {"updated": hom_nay()}), "packs": packs}).encode("utf-8")

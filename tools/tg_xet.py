"""Compares the published pack with the new one and decides whether a person must read it first.

Every difference starts out as "a person must look". The only thing that can lift that mark is a
genuine picture inside a skill customers already have. Anything new that is added to this file
later is therefore held by default.
"""
import re
import struct
import zlib
from typing import NamedTuple

from tg_noi_dung import MANIFEST, TRANG_NGUON, doc_bang_nguon, hieu_manifest, la_giay_phep

_TEN_ANH_THUONG = re.compile(r"[\w.@+-]{1,80}", re.A)    # a file name can carry a sentence too


class Khac(NamedTuple):
    goi: str
    duong: str
    viec: str           # "thêm", "đổi", "bỏ", ...
    tu_do: bool = False
    giay_phep: bool = False


# ---------------------------------------------------------------- pictures

def _png(d):
    if d[:8] != b"\x89PNG\r\n\x1a\n":
        return False
    i, dau = 8, True
    while i + 12 <= len(d):
        dai, loai = struct.unpack(">I4s", d[i:i + 8])
        het = i + 12 + dai
        if het > len(d) or (dau and loai != b"IHDR") or zlib.crc32(d[i + 4:het - 4]) != struct.unpack(">I", d[het - 4:het])[0]:
            return False
        if loai == b"IEND":
            return het == len(d)
        i, dau = het, False
    return False


def _jpeg(d):
    if d[:3] != b"\xff\xd8\xff" or d[-2:] != b"\xff\xd9":
        return False
    i = 2
    while i + 4 <= len(d) and d[i] == 0xFF:
        if d[i + 1] == 0xDA:                        # picture data starts; its end marker must be the last bytes
            return d.find(b"\xff\xd9", i) == len(d) - 2
        i += 2 + struct.unpack(">H", d[i + 2:i + 4])[0]
    return False


def _gif(d):
    if d[:6] not in (b"GIF87a", b"GIF89a") or len(d) < 14:
        return False

    def bang_mau(co):
        return 3 << ((co & 7) + 1) if co & 0x80 else 0

    i = 13 + bang_mau(d[10])
    while i < len(d):
        if d[i] == 0x3B:
            return i == len(d) - 1
        if d[i] == 0x21:
            i += 2
        elif d[i] == 0x2C and i + 10 < len(d):
            i += 11 + bang_mau(d[i + 9])
        else:
            return False
        while i < len(d) and d[i]:
            i += d[i] + 1
        i += 1
    return False


def _webp(d):
    return (d[:4] == b"RIFF" and d[8:12] == b"WEBP" and d[12:16] in (b"VP8 ", b"VP8L", b"VP8X")
            and struct.unpack("<I", d[4:8])[0] + 8 == len(d))


_ANH = {".png": _png, ".jpg": _jpeg, ".jpeg": _jpeg, ".gif": _gif, ".webp": _webp}


def la_anh_that(duong: str, d: bytes) -> bool:
    """The suffix names a picture format and the bytes are that format from first to last."""
    ham = _ANH.get(duong[duong.rfind("."):].lower())
    try:
        return bool(ham and ham(d))
    except (struct.error, IndexError):
        return False


def y_nghia_manifest(tep: dict, goi: str) -> dict:
    """What the manifest of a pack says, whatever its layout, order or comments. Version left out."""
    def xep(v):
        if isinstance(v, dict):
            return {k: xep(x) for k, x in v.items()}
        return sorted(v, key=str) if isinstance(v, list) else v
    ra = xep(hieu_manifest(tep, goi))
    ra.pop("version", None)
    return ra


# ---------------------------------------------------------------- the comparison

def _bo_the(m: dict) -> dict:
    return {k: v for k, v in m.items() if k not in ("name", "description")}


def so_goi(pid: str, cu: dict, moi: dict) -> list:
    """Differences that matter between two pack contents, each {path: bytes} with manifest."""
    ra = []
    skill_cu = {p.split("/")[1] for p in cu if p.startswith("skills/")}
    for p in sorted(set(cu) | set(moi)):
        a, b = cu.get(p), moi.get(p)
        if a == b:
            continue
        if a is not None and b is not None:
            if p == MANIFEST:
                x, y = y_nghia_manifest(cu, pid), y_nghia_manifest(moi, pid)
                if "thuoc_goi" in x and "thuoc_goi" in y:
                    # The card of a split pack is computed from its agent file, compared on its own.
                    # Without this, a better way of shortening text would re-release every one of them.
                    x, y = _bo_the(x), _bo_the(y)
                if x == y:
                    continue
            if p == TRANG_NGUON:
                # The wording is ours. Only an item that now comes from another place counts.
                x, y = doc_bang_nguon(a), doc_bang_nguon(b)
                if all(x.get(k, v) == v for k, v in y.items()):
                    continue
        manh = p.split("/")
        gp = la_giay_phep(p)
        ra.append(Khac(pid, p, "thêm" if a is None else "bỏ" if b is None else "đổi",
                       tu_do=(b is not None and not gp and len(manh) > 2 and manh[0] == "skills" and manh[1] in skill_cu
                              and la_anh_that(p, b) and (a is not None or all(_TEN_ANH_THUONG.fullmatch(x) for x in manh))),
                       giay_phep=gp))
    return ra


def giay_phep_quanh_goi(cay: dict, thu_muc: list, ca_readme: bool, ca_duoi: bool) -> dict:
    """{path: blob id} of the licence files that rule the taken folders: beside them or above them.

    A repo can put new terms in a file that no config mentions. `ca_readme`: this author states the
    licence in the README, so the README counts as one. `ca_duoi`: look below the folders too, for
    packs that hold no copy; for the others those files are compared with the pack content."""
    tren = {""}
    for t in thu_muc:
        manh = [] if t == "." else t.split("/")
        tren |= {"/".join(manh[:i]) for i in range(len(manh) + 1)}
    ra = {}
    for p, t in cay.items():
        cho = p.rpartition("/")[0]
        if la_giay_phep(p):
            trong = cho in tren or ca_duoi and any(x == "." or p.startswith(x + "/") for x in thu_muc)
        else:
            trong = ca_readme and not cho and p.lower().startswith("readme")
        if trong:
            ra[p] = t.ma
    return ra


def so_giay_phep(pid: str, cu: dict, moi: dict) -> list:
    return [Khac(pid, f"{p} (ở repo gốc)", "thêm" if p not in cu else "bỏ" if p not in moi else "đổi", giay_phep=True)
            for p in sorted(set(cu) | set(moi)) if cu.get(p) != moi.get(p)]

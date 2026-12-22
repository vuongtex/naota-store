"""Build and verify the MCP packages the store ships itself, in `mcp/`.

    python tools/mcp_dong_goi.py                 # list every entry and verify each file's sha256
    python tools/mcp_dong_goi.py kiotviet-mcp    # rebuild one entry from mcp/nguon.json

Building needs the network, `git` and `npm`. `kiem-tra.py` only calls the offline verification.

Why the store keeps `.tgz` files
--------------------------------
The store rule is that a third-party MCP follows the vendor's official npm release (`@latest`,
see `ban_chinh_thuc.py`). A few Vietnamese shop software MCPs (KiotViet, Haravan, Nhanh.vn) only
exist as source on GitHub with no release at all, and the GitHub route does not work either:

- `npx -y github:owner/repo` breaks for any package that builds at install time (a `prepare`
  script). npm 10 stops with "GitFetcher requires an Arborist constructor to pack a tarball".
  Both TypeScript MCPs here hit it, because their repos do not commit `dist/`.
- Even where it ran, each user's machine would compile TypeScript on first start, and the build
  script `rm -rf dist` does not run on Windows.

So the store builds ONCE, from one pinned commit, and keeps the `npm pack` output in `mcp/`. The
connector runs `npx -y --package=<URL of that file> <command>`: npm fetches it like any package,
installs its dependencies from npm as usual, and builds nothing.

What keeps this reviewable
--------------------------
1. `mcp/nguon.json` records, per entry: source repo, pinned commit, sha256 of the file, licence
   (`giay_phep`), author (`tac_gia`, optional) and every change the store made to the original
   (`va`, empty means untouched). A reviewer opens that commit on GitHub and reads the exact code
   that will run.
2. The file name carries both the version and the commit and is never overwritten: a new commit
   means a new file, a new connector URL and a new pack version. Old files stay, as in `dist/`.
3. `kiem-tra.py` checks every file against its sha256 here, and any connector that points into
   `mcp/` must point at a file listed here.

When the vendor finally publishes on npm, drop this route: point the connector back at
`name@latest`, remove `ngoai_le_ban_chinh_thuc`, release a new pack version.

MCPs the store WROTE itself (an entry with `thu_muc` instead of `repo` + `commit`)
---------------------------------------------------------------------------------
When no usable MCP exists for a service, the store writes a small one under `mcp-nguon/<name>/`.
It may have NO dependencies. Its `.tgz` is packed here in Python (not by npm) with fixed dates,
owners and modes, so packing again always gives the same sha256 and the checker can compare each
packed file with the source folder: editing the code without repacking turns CI red. A code
change bumps `phien_ban` (the file name carries it and is never overwritten) and the pack version.
The previous release goes into `ban_cu` (phien_ban + sha256) and its file stays in `mcp/`, so a
machine that has not updated the pack still downloads the URL it knows.
"""
from pathlib import Path
import gzip, hashlib, io, json  # noqa: E401
import shutil, subprocess, sys, tarfile, tempfile  # noqa: E401

GOC = Path(__file__).resolve().parents[1]  # the store checkout
THU_MUC = GOC.joinpath("mcp")
NGUON = THU_MUC.joinpath("nguon.json")
# Download base used by connectors. Files in `mcp/` are never overwritten, so a URL on `main`
# that names one file is already a fixed URL.
URL_GOC = "https://raw.githubusercontent.com/vuongtex/naota-store/main/mcp/"

# Fixed tar metadata for self-written MCPs, so a repack is byte-identical anywhere.
_MTIME_CO_DINH = 499162500
_QUYEN_CHAY, _QUYEN_THUONG = 0o755, 0o644

# Fields every entry needs, and the extra two a third-party build needs.
_TRUONG_CHUNG = ("ten", "phien_ban", "sha256", "lenh", "giay_phep")
_TRUONG_BEN_NGOAI = ("repo", "commit")
# Optional text fields: when present they must be a non-empty string.
_TRUONG_CHU_TUY_CHON = ("tac_gia", "ghi_chu", "ghi_chu_giay_phep")


# ----------------------------------------------------------------- the manifest

def doc_nguon():
    """Entries of `mcp/nguon.json` (empty list when the file is missing)."""
    if not NGUON.is_file():
        return []
    du_lieu = json.loads(NGUON.read_text(encoding="utf-8"))
    return du_lieu.get("mcp") or []


def _tu_viet(m):
    return bool(m.get("thu_muc"))


def ten_tep(m):
    """File name in `mcp/` for one entry: `<ten>-<phien_ban>[-<commit7>[-<lan_dong>]].tgz`.

    `lan_dong` (2, 3, ...) marks a repack of the same upstream commit, for example to add a
    licence file. It gets its own name because a published file is never overwritten."""
    duoi = "" if _tu_viet(m) else "-" + m["commit"][:7]
    if not _tu_viet(m) and int(m.get("lan_dong") or 1) > 1:
        duoi += f"-{int(m['lan_dong'])}"
    return f"{m['ten']}-{m['phien_ban']}{duoi}.tgz"


def sha256(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _luu_nguon(ds):
    """Rewrite `mcp/nguon.json` with the updated entries, keeping its `_doc` text."""
    cu = json.loads(NGUON.read_text(encoding="utf-8"))
    moi = {"_doc": cu.get("_doc"), "mcp": ds}
    NGUON.write_text(json.dumps(moi, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


# ----------------------------------------------------------------- self-written MCPs

def _tep_nguon(thu_muc: Path):
    """`[(name, path)]` of a self-written MCP: its package.json plus the `files` it lists,
    sorted by name. Refuses a package with dependencies."""
    pkg = json.loads((thu_muc / "package.json").read_text(encoding="utf-8"))
    if pkg.get("dependencies"):
        raise ValueError(f"{thu_muc.name}: MCP kho tự viết không được kéo theo thư viện (dependencies)")
    ten = set(pkg.get("files") or []) | {"package.json"}
    return [(t, thu_muc / t) for t in sorted(ten)]


def _dong_tu_thu_muc(thu_muc: Path, dich: Path) -> None:
    """Write an npm-style `.tgz` (everything under `package/`) with pinned time, owner and mode,
    so the bytes do not depend on the machine. Files named in `bin` get the exec bit."""
    pkg = json.loads((thu_muc / "package.json").read_text(encoding="utf-8"))
    bin_ = pkg.get("bin")
    chay = set(bin_.values()) if isinstance(bin_, dict) else set()
    tar_tho = io.BytesIO()
    with tarfile.open(fileobj=tar_tho, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for ten, duong in _tep_nguon(thu_muc):
            noi_dung = duong.read_bytes()
            muc = tarfile.TarInfo("package/" + ten)
            muc.size = len(noi_dung)
            muc.mtime = _MTIME_CO_DINH
            muc.uid = muc.gid = 0
            muc.uname = muc.gname = ""
            muc.mode = _QUYEN_CHAY if ten in chay else _QUYEN_THUONG
            tar.addfile(muc, io.BytesIO(noi_dung))
    with open(dich, "wb") as ra, gzip.GzipFile(filename="", mode="wb", fileobj=ra, mtime=0) as gz:
        gz.write(tar_tho.getvalue())


def _lech_voi_nguon(m, tep: Path):
    """Names inside a self-written `.tgz` that differ from the source folder (missing, extra
    or different bytes), sorted."""
    can = {"package/" + t: p.read_bytes() for t, p in _tep_nguon(GOC / m["thu_muc"])}
    co = {}
    with tarfile.open(tep, mode="r:gz") as tar:
        for muc in tar.getmembers():
            if muc.isfile():
                co[muc.name] = tar.extractfile(muc).read()
    return sorted(k for k in can.keys() | co.keys() if can.get(k) != co.get(k))


# ----------------------------------------------------------------- offline verification

def _loi_truong(m):
    ten = m.get("ten", "?")
    can = _TRUONG_CHUNG + (() if _tu_viet(m) else _TRUONG_BEN_NGOAI)
    loi = [f"mcp/nguon.json: mục {ten} thiếu `{k}`" for k in can if not m.get(k)]
    for k in _TRUONG_CHU_TUY_CHON:
        if k in m and not (isinstance(m[k], str) and m[k].strip()):
            loi.append(f"mcp/nguon.json: mục {ten} có `{k}` nhưng không phải chữ")
    return loi


def _loi_tep_hien_hanh(m, tep: Path):
    if not tep.is_file():
        return [f"mcp/{tep.name}: chưa có tệp (chạy tools/mcp_dong_goi.py {m['ten']})"]
    if sha256(tep) != m.get("sha256"):
        return [f"mcp/{tep.name}: sha256 khác với mcp/nguon.json"]
    if not _tu_viet(m):
        return []
    try:
        khac = _lech_voi_nguon(m, tep)
    except (OSError, ValueError) as loi_doc:
        khac = [str(loi_doc)]
    if not khac:
        return []
    return [f"mcp/{tep.name}: không khớp mã nguồn {m['thu_muc']} ở {', '.join(khac)} "
            f"(đổi mã thì tăng phien_ban rồi chạy tools/mcp_dong_goi.py {m['ten']})"]


def _loi_ban_cu(m, cu):
    """A released older build must stay byte-for-byte: machines on an old pack still fetch it."""
    tep = THU_MUC / ten_tep({**m, **cu})
    if not tep.is_file():
        return tep.name, [f"mcp/{tep.name}: ghi trong ban_cu mà không thấy tệp "
                          f"(tệp đã phát hành thì không được xoá)"]
    if sha256(tep) != cu.get("sha256"):
        return tep.name, [f"mcp/{tep.name}: sha256 khác với ban_cu trong mcp/nguon.json"]
    return tep.name, []


def doi_chieu():
    """Problems found offline: missing fields, missing files, sha256 mismatch, self-written
    builds out of date with their source, and `.tgz` files nobody declared. Empty = all good."""
    loi, da_biet = [], set()
    for m in doc_nguon():
        loi_truong = _loi_truong(m)
        loi += loi_truong
        if _tu_viet(m) and not (GOC / str(m["thu_muc"]) / "package.json").is_file():
            loi.append(f"mcp/nguon.json: {m.get('ten')} chỉ tới thư mục nguồn không có package.json")
            continue
        if not _tu_viet(m) and len(str(m.get("commit") or "")) != 40:
            loi.append(f"mcp/nguon.json: {m.get('ten')} cần ghim commit đủ 40 ký tự")
            continue
        if not m.get("ten") or not m.get("phien_ban"):
            continue  # no file name can be built; already reported above
        tep = THU_MUC / ten_tep(m)
        da_biet.add(tep.name)
        loi += _loi_tep_hien_hanh(m, tep)
        for cu in m.get("ban_cu", None) or ():
            ten_cu, loi_cu = _loi_ban_cu(m, cu)
            da_biet.add(ten_cu)
            loi += loi_cu
    if THU_MUC.is_dir():
        loi += [f"mcp/{p.name}: tệp lạ, mcp/nguon.json không nhắc tới"
                for p in sorted(THU_MUC.glob("*.tgz")) if p.name not in da_biet]
    return loi


def tep_cu_cung_ten(tep: str) -> list:
    """Other builds of the same MCP that were ever shipped, given the current file name."""
    ds = doc_nguon()
    ten = next((m["ten"] for m in ds if ten_tep(m) == tep), None)
    moi = [ten_tep({**m, **ban}) for m in ds if m["ten"] == ten for ban in ({}, *(m.get("ban_cu") or ()))]
    return sorted(set(moi) - {tep})


_CO_PACKAGE = "--package="


def tep_tu_args(args):
    """Name of the `mcp/` file a connector's npx args point at, or "" if none points here."""
    for a in args or []:
        a = str(a)
        if a.startswith(_CO_PACKAGE):
            a = a[len(_CO_PACKAGE):]
        if a.startswith(URL_GOC):
            return a[len(URL_GOC):]
    return ""


# ----------------------------------------------------------------- building

def _chay(lenh, cwd):
    subprocess.run([shutil.which(lenh[0]) or lenh[0], *lenh[1:]], cwd=cwd, check=True)


def _ap_cho_sua(thu_muc: Path, va):
    """Apply the declared changes in `va`. Only three kinds, on purpose: add a `bin` entry to
    package.json, add a shebang line, and add one file the original lacks (`them_tep`, for a
    licence text). Anything bigger belongs in a PR to the author."""
    for s in va or []:
        kieu = s.get("loai")
        if kieu == "bin":
            pj = thu_muc / "package.json"
            pkg = json.loads(pj.read_text(encoding="utf-8"))
            pkg["bin"] = {s["ten"]: s["tep"]}
            pj.write_text(json.dumps(pkg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        elif kieu == "shebang":
            f = thu_muc / s["tep"]
            ma = f.read_text(encoding="utf-8")
            if not ma.startswith("#!"):
                f.write_text("#!/usr/bin/env node\n" + ma, encoding="utf-8", newline="\n")
        elif kieu == "them_tep":
            f = thu_muc / s["tep"]
            if f.exists():
                raise SystemExit(f"bản gốc đã có {s['tep']}, bỏ mục them_tep này đi")
            shutil.copyfile(GOC / s["nguon"], f)
        else:
            raise SystemExit(f"kiểu sửa {kieu!r} chưa được hỗ trợ")


def _build_ben_ngoai(m, tmp: Path) -> Path:
    """Clone the pinned commit, apply `va`, install and `npm pack`. Returns the packed file."""
    src = tmp / "src"
    _chay(["git", "clone", "--quiet", m["repo"], str(src)], tmp)
    _chay(["git", "checkout", "--quiet", m["commit"]], src)
    _ap_cho_sua(src, m.get("va"))
    # --ignore-scripts: dependency install scripts never run on the build machine.
    cai = "ci" if (src / "package-lock.json").is_file() else "install"
    _chay(["npm", cai, "--ignore-scripts", "--no-audit", "--no-fund"], src)
    # `npm pack` runs `prepare` (the build) on its own before packing.
    _chay(["npm", "pack", "--pack-destination", str(tmp)], src)
    return next(tmp.glob("*.tgz"))


def dong(ten):
    """Build entry `ten` into `mcp/` and record its sha256 in `mcp/nguon.json`."""
    ds = doc_nguon()
    m = next((x for x in ds if x.get("ten") == ten), None)
    if m is None:
        raise SystemExit(f"mcp/nguon.json không có mục {ten}")
    THU_MUC.mkdir(exist_ok=True)
    dich = THU_MUC / ten_tep(m)
    with tempfile.TemporaryDirectory(prefix="naota-mcp-") as tmp:
        tmp = Path(tmp)
        if _tu_viet(m):
            ra = tmp / dich.name
            _dong_tu_thu_muc(GOC / m["thu_muc"], ra)
            if dich.exists() and sha256(dich) != sha256(ra):
                raise SystemExit(f"mcp/{dich.name} đã phát hành với nội dung khác. Đổi mã thì tăng "
                                 f"phien_ban trong mcp/nguon.json và package.json, không ghi đè "
                                 f"tệp đã phát hành")
        else:
            ra = _build_ben_ngoai(m, tmp)
        shutil.copyfile(ra, dich)
    m["sha256"] = sha256(dich)
    _luu_nguon(ds)
    print(f"mcp/{dich.name}: {dich.stat().st_size:,} byte")
    print("sha256:", m["sha256"])
    lenh = ["-y", f"--package={URL_GOC}{dich.name}"] + m["lenh"]
    print("Lệnh cho connector:", json.dumps(lenh, ensure_ascii=False))


def _liet_ke():
    for m in doc_nguon():
        nguon = m["thu_muc"] if _tu_viet(m) else f"{m['repo']} @ {m['commit'][:7]}"
        print(f"{m['ten']:<18} {nguon}  => mcp/{ten_tep(m)}")
    loi = doi_chieu()
    for x in loi:
        print("  - " + x)
    return 1 if loi else 0


def _main(argv):
    if not argv:
        return _liet_ke()
    dong(argv[0])
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))

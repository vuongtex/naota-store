"""Các máy chủ MCP mà kho tự dựng thành tệp .tgz và tự phát trong thư mục mcp/.

Vì sao có thư mục này: vài hãng chưa đưa gì lên npm. Cho npx cài thẳng từ repo của họ thì npm phải dựng mã ngay trên
máy khách, và việc đó hay hỏng. Nên kho dựng một lần rồi phát tệp đã dựng.

    python tools/mcp_dong_goi.py            soát mcp/ : mỗi mục một dòng, có lỗi thì in lỗi và thoát với mã 1
    python tools/mcp_dong_goi.py <ten>      dựng tệp của mục <ten>, ghi sha256 vào mcp/nguon.json

Điều không được phá: kết nối khách đã lưu trỏ thẳng vào địa chỉ của từng tệp, mãi mãi. Tệp đã phát thì không xoá,
không đổi tên, không đổi nội dung. Mã đổi thì phải tăng `phien_ban` (hoặc `lan_dong`) để ra tệp tên mới.

Hai loại mục trong nguon.json:
- mã của kho (`thu_muc`): gói gồm package.json và những gì `files` kể ra, đóng theo đúng kiểu `npm pack`;
- mã của người khác (`repo` + `commit`): lấy đúng commit đã ghim, áp các chỗ sửa khai trong `va`, rồi `npm pack`.
"""
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import stat
import struct
import subprocess
import sys
import tarfile
import tempfile
import zlib
from pathlib import Path

THU_MUC = Path(__file__).resolve().parent.parent / "mcp"
URL_GOC = "https://raw.githubusercontent.com/vuongtex/naota-store/main/mcp/"

_TEN_SO = "nguon.json"
_GIO_NPM = 499162500                # giờ mà `npm pack` đóng lên mọi tệp, để tệp dựng lại giống tệp cũ
_DAU_GZIP = bytes.fromhex("1f8b08000000000002ff")
_CHU_TUY_CHON = ("tac_gia", "ghi_chu", "ghi_chu_giay_phep")
_LOAI_VA = {"bin": ("ten", "tep"), "shebang": ("tep",), "them_tep": ("tep", "nguon")}
_TEN_SACH = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_HEX = re.compile(r"[0-9a-f]+")
_DONG_DAU_NODE = b"#!/usr/bin/env node\n"


class LoiDong(Exception):
    """Không dựng được. Câu trong lỗi là câu cho người giữ kho đọc."""


# ---------------------------------------------------------------- đọc sổ

def _kho():
    return Path(THU_MUC).parent


def _doc_so():
    """(nội dung nguon.json, '') hoặc (None, câu báo lỗi)."""
    tep = Path(THU_MUC) / _TEN_SO
    try:
        so = json.loads(tep.read_text(encoding="utf-8"))
    except OSError:
        return None, f"mcp/{_TEN_SO}: không mở được tệp. Tệp này phải có, kể cả khi danh sách `mcp` rỗng."
    except ValueError as e:
        return None, f"mcp/{_TEN_SO}: không phải JSON hợp lệ ({e})."
    if not isinstance(so, dict) or not isinstance(so.get("mcp"), list):
        return None, f'mcp/{_TEN_SO}: phải có dạng {{"_doc": "...", "mcp": [...]}}.'
    return so, ""


def doc_nguon():
    """Các mục trong mcp/nguon.json. Sổ hỏng thì trả danh sách rỗng (doi_chieu mới là nơi báo lỗi)."""
    so, _ = _doc_so()
    return [m for m in so["mcp"] if isinstance(m, dict)] if so else []


def _chu(x):
    return isinstance(x, str) and bool(x.strip())


def _lan_dong(muc):
    lan = muc.get("lan_dong")
    return lan if isinstance(lan, int) and not isinstance(lan, bool) else 1


def ten_tep(entry):
    """Tên tệp .tgz của một mục. Mã của kho: ten-ban.tgz. Mã người khác: thêm 7 ký tự đầu của commit và số lần dựng."""
    ten = f"{entry.get('ten')}-{entry.get('phien_ban')}"
    if not entry.get("thu_muc"):
        ten += "-" + str(entry.get("commit") or "")[:7]
        if _lan_dong(entry) > 1:
            ten += f"-{_lan_dong(entry)}"
    return ten + ".tgz"


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _la_sha(x):
    return isinstance(x, str) and len(x) == 64 and _HEX.fullmatch(x) is not None


def _loi_muc(muc, cho_thieu_sha=False):
    """Những chỗ một mục khai thiếu hoặc khai sai. Rỗng nghĩa là đủ để gọi tên tệp và dựng."""
    loi = []
    for truong in ("ten", "phien_ban"):
        if not _chu(muc.get(truong)) or not _TEN_SACH.fullmatch(muc[truong]):
            loi.append(f"thiếu `{truong}` (chữ, số, dấu chấm, gạch; tệp .tgz được đặt tên theo nó)")
    if not (cho_thieu_sha and muc.get("sha256") == "") and not _la_sha(muc.get("sha256")):
        loi.append("thiếu `sha256` đúng dạng (64 ký tự hex của tệp .tgz). Chạy `python tools/mcp_dong_goi.py <ten>` để ghi")
    if not isinstance(muc.get("lenh"), list) or not muc["lenh"] or not all(_chu(x) for x in muc["lenh"]):
        loi.append("thiếu `lenh`: danh sách chữ, bắt đầu bằng tên lệnh mà npx sẽ chạy")
    if not _chu(muc.get("giay_phep")):
        loi.append("thiếu `giay_phep`: mã này phát theo giấy phép nào")
    if "thu_muc" in muc:
        if not _chu(muc["thu_muc"]):
            loi.append("`thu_muc` để trống: ghi thư mục chứa mã, ví dụ mcp-nguon/ten-may-chu")
        elif "repo" in muc or "commit" in muc:
            loi.append("có cả `thu_muc` lẫn `repo`/`commit`: mã của kho thì chỉ ghi `thu_muc`")
    else:
        if not _chu(muc.get("repo")):
            loi.append("thiếu `repo` (mã của người khác) hoặc `thu_muc` (mã của kho)")
        commit = muc.get("commit")
        if not (isinstance(commit, str) and len(commit) == 40 and _HEX.fullmatch(commit)):
            loi.append("`commit` phải là mã commit đủ 40 ký tự, để không ai đổi được mã sau lưng kho")
    if "lan_dong" in muc and (_lan_dong(muc) != muc["lan_dong"] or muc["lan_dong"] < 1):
        loi.append("`lan_dong` phải là số nguyên từ 1 trở lên")
    for truong in _CHU_TUY_CHON:
        if truong in muc and not _chu(muc[truong]):
            loi.append(f"`{truong}` đang để trống: viết nội dung hoặc bỏ hẳn trường này")
    loi += _loi_va(muc.get("va"))
    cu = muc.get("ban_cu", [])
    if not isinstance(cu, list):
        loi.append("`ban_cu` phải là danh sách")
    else:
        for i, ban in enumerate(cu, 1):
            if not isinstance(ban, dict) or not _chu(ban.get("phien_ban")) or not _la_sha(ban.get("sha256")):
                loi.append(f"`ban_cu` mục thứ {i} phải có `phien_ban` và `sha256` đủ 64 ký tự")
    return loi


def _loi_va(va):
    if va is None:
        return []
    if not isinstance(va, list):
        return ["`va` phải là danh sách các chỗ kho đã sửa"]
    loi = []
    for i, mieng in enumerate(va, 1):
        loai = mieng.get("loai") if isinstance(mieng, dict) else None
        if loai not in _LOAI_VA:
            loi.append(f"`va` mục thứ {i}: loại `{loai}` không có. Chỉ có ba loại: bin, shebang, them_tep")
        elif not all(_chu(mieng.get(t)) for t in _LOAI_VA[loai]):
            loi.append(f"`va` mục thứ {i} (loại {loai}) cần đủ: {', '.join(_LOAI_VA[loai])}")
    return loi


def _ban_cu(muc):
    """Các bản cũ của một mục, mỗi bản là mục gốc đè thêm phần riêng của bản đó."""
    cu = muc.get("ban_cu")
    return [{**muc, **ban} for ban in cu if isinstance(ban, dict)] if isinstance(cu, list) else []


def _goi_ten_duoc(muc):
    return (_chu(muc.get("ten")) and _chu(muc.get("phien_ban"))
            and (_chu(muc.get("thu_muc")) or len(str(muc.get("commit") or "")) >= 7))


def _moi_tep():
    """{tên tệp: tên máy chủ} cho mọi bản đang phát và mọi bản cũ."""
    ra = {}
    for muc in doc_nguon():
        for ban in (muc, *_ban_cu(muc)):
            if _goi_ten_duoc(ban):
                ra[ten_tep(ban)] = ban["ten"]
    return ra


def tep_tu_args(args):
    """Tên tệp trong mcp/ mà một danh sách `args` trỏ tới, hoặc '' nếu không trỏ vào đó."""
    for x in args if isinstance(args, (list, tuple)) else ():
        if isinstance(x, str) and URL_GOC in x:
            ten = x.split(URL_GOC, 1)[1]
            if ten.endswith(".tgz") and "/" not in ten:
                return ten
    return ""


def tep_cu_cung_ten(current_file):
    """Mọi tệp khác từng phát cho cùng máy chủ với `current_file`, xếp theo tên. Tệp lạ thì trả []."""
    tep = _moi_tep()
    chu = tep.get(current_file)
    return sorted(t for t, ten in tep.items() if ten == chu and t != current_file) if chu else []


# ---------------------------------------------------------------- ruột của một tệp .tgz

def _ruot_tgz(du_lieu):
    """{tên trong gói: (quyền, nội dung)} của các tệp thường trong một .tgz."""
    with tarfile.open(fileobj=io.BytesIO(du_lieu), mode="r:gz") as tar:
        return {m.name: (m.mode, tar.extractfile(m).read()) for m in tar if m.isfile()}


def _doc_package(thu_muc):
    tep = thu_muc / "package.json"
    if not tep.is_file():
        raise LoiDong(f"thư mục nguồn {thu_muc.name} không có package.json")
    try:
        pkg = json.loads(tep.read_text(encoding="utf-8"))
    except ValueError as e:
        raise LoiDong(f"{thu_muc.name}/package.json không phải JSON hợp lệ ({e})") from e
    if not isinstance(pkg, dict):
        raise LoiDong(f"{thu_muc.name}/package.json phải là một đối tượng JSON")
    return pkg


def _tep_chay(pkg):
    bin_ = pkg.get("bin")
    ds = [bin_] if isinstance(bin_, str) else list(bin_.values()) if isinstance(bin_, dict) else []
    return {x[2:] if x.startswith("./") else x for x in ds if isinstance(x, str)}


def _ruot_tu_viet(muc):
    """[(tên trong gói, quyền, nội dung)] mà mã của kho phải đóng ra, đã xếp theo tên."""
    thu_muc = (_kho() / str(muc.get("thu_muc"))).resolve()
    if not thu_muc.is_relative_to(_kho().resolve()) or not thu_muc.is_dir():
        raise LoiDong(f"không thấy thư mục nguồn `{muc.get('thu_muc')}` trong kho")
    pkg = _doc_package(thu_muc)
    if pkg.get("dependencies"):
        raise LoiDong("package.json có `dependencies`. Gói kho tự viết phải chạy được ngay, không kéo thêm gì về máy "
                      "khách. Gộp phần cần dùng vào mã rồi bỏ `dependencies`")
    khai = pkg.get("files", [])
    if not isinstance(khai, list) or not all(isinstance(x, str) for x in khai):
        raise LoiDong("`files` trong package.json phải là danh sách tên tệp hoặc thư mục")
    chon = {"package.json"}
    for ten in khai:
        duong = (thu_muc / ten).resolve()
        if not duong.is_relative_to(thu_muc) or not duong.exists():
            raise LoiDong(f"`files` kể `{ten}` nhưng trong {muc.get('thu_muc')} không có")
        cac_tep = [duong] if duong.is_file() else [p for p in duong.rglob("*") if p.is_file()]
        chon.update(p.relative_to(thu_muc).as_posix() for p in cac_tep)
    chay = _tep_chay(pkg)
    return [("package/" + ten, 0o755 if ten in chay else 0o644, (thu_muc / ten).read_bytes()) for ten in sorted(chon)]


def _dong_tar(ruot):
    kho = io.BytesIO()
    with tarfile.open(fileobj=kho, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for ten, quyen, noi_dung in ruot:
            m = tarfile.TarInfo(ten)
            m.size, m.mode, m.mtime = len(noi_dung), quyen, _GIO_NPM
            m.uid = m.gid = 0
            m.uname = m.gname = ""
            tar.addfile(m, io.BytesIO(noi_dung))
    return kho.getvalue()


def _nen(du_lieu):
    """gzip mức 9, không giờ, không tên tệp. Tự viết phần đầu vì mỗi bản Python ghi byte hệ điều hành một kiểu."""
    may = zlib.compressobj(9, zlib.DEFLATED, -zlib.MAX_WBITS)
    than = may.compress(du_lieu) + may.flush()
    return _DAU_GZIP + than + struct.pack("<II", zlib.crc32(du_lieu), len(du_lieu) & 0xFFFFFFFF)


def tep_lech_nguon(entry, tgz):
    """Tên các tệp mà gói .tgz của mã kho không còn giống thư mục nguồn. Rỗng là khớp."""
    try:
        muon = {ten: (quyen, nd) for ten, quyen, nd in _ruot_tu_viet(entry)}
        co = _ruot_tgz(Path(tgz).read_bytes())
    except LoiDong as e:
        return [str(e)]
    except (OSError, tarfile.TarError, EOFError, zlib.error, gzip.BadGzipFile) as e:
        return [f"không đọc được {Path(tgz).name} ({e})"]
    return sorted(ten.removeprefix("package/") for ten in muon.keys() | co.keys() if muon.get(ten) != co.get(ten))




# ---------------------------------------------------------------- soát mcp/ (không cần mạng)

def _loi_cua_tep(ban, la_ban_cu):
    ten = ten_tep(ban)
    tep = Path(THU_MUC) / ten
    if not tep.is_file():
        vi = "bản cũ này đã bị xoá mất. Khách còn dùng nó sẽ không mở được kết nối" if la_ban_cu else \
            "chưa có tệp. Chạy `python tools/mcp_dong_goi.py " + str(ban.get("ten")) + "` để dựng"
        return [f"{ten}: {vi}."]
    if sha256(tep) != ban.get("sha256"):
        return [f"{ten}: sha256 của tệp khác với số ghi trong nguon.json. Tệp đã phát không được đổi: lấy lại tệp gốc "
                "từ git, hoặc ra bản mới với `phien_ban` mới."]
    return []


def doi_chieu():
    """Mọi lỗi của thư mục mcp/, mỗi lỗi một câu. Rỗng là ổn. Không ra mạng, không ghi gì."""
    so, hong = _doc_so()
    if hong:
        return [hong]
    loi, giai_thich = [], set()
    for vi_tri, muc in enumerate(so["mcp"], 1):
        if not isinstance(muc, dict):
            loi.append(f"mcp/{_TEN_SO}: mục thứ {vi_tri} phải là một đối tượng JSON.")
            continue
        ai = f"mcp/{_TEN_SO}, mục `{muc.get('ten') or 'thứ ' + str(vi_tri)}`"
        loi += [f"{ai}: {cau}." for cau in _loi_muc(muc)]
        if not _goi_ten_duoc(muc):
            continue
        giai_thich.add(ten_tep(muc))
        loi += _loi_cua_tep(muc, False)
        if _chu(muc.get("thu_muc")):
            tep = Path(THU_MUC) / ten_tep(muc)
            if not (_kho() / muc["thu_muc"] / "package.json").is_file():
                loi.append(f"{ai}: thư mục nguồn {muc['thu_muc']} không có package.json.")
            elif tep.is_file():
                lech = tep_lech_nguon(muc, tep)
                if lech:
                    loi.append(f"{ten_tep(muc)}: mã trong {muc['thu_muc']} đã khác tệp đã phát ở: {', '.join(lech)}. "
                               "Tăng `phien_ban` trong package.json và nguon.json rồi dựng tệp mới, chuyển bản này vào `ban_cu`.")
        for ban in _ban_cu(muc):
            if _goi_ten_duoc(ban) and _la_sha(ban.get("sha256")):
                giai_thich.add(ten_tep(ban))
                loi += _loi_cua_tep(ban, True)
    if Path(THU_MUC).is_dir():
        for tep in sorted(Path(THU_MUC).glob("*.tgz")):
            if tep.name not in giai_thich:
                loi.append(f"mcp/{tep.name}: không mục nào trong nguon.json nói tới tệp này. Khai nó (hoặc khai trong "
                           "`ban_cu`), hay bỏ tệp đi nếu chưa từng phát.")
    return loi


# ---------------------------------------------------------------- dựng

def _goi_lenh(lenh, o):
    kq = subprocess.run(lenh, cwd=o, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if kq.returncode:
        duoi = (kq.stderr or kq.stdout or "").strip()[-1200:]
        raise LoiDong(f"lệnh `{Path(lenh[0]).stem} {' '.join(map(str, lenh[1:]))}` báo lỗi:\n{duoi}")
    return kq.stdout.strip()


def _can(ten):
    duong = shutil.which(ten)
    if not duong:
        raise LoiDong(f"máy này chưa có lệnh `{ten}`. Cài nó rồi chạy lại")
    return duong


def _lay_ma(muc, ma):
    """Đưa đúng commit đã ghim vào thư mục `ma`."""
    git = [_can("git"), "-c", "core.autocrlf=false", "-c", "advice.detachedHead=false"]
    ma.mkdir()
    _goi_lenh([*git, "init", "--quiet"], ma)
    try:
        _goi_lenh([*git, "fetch", "--quiet", "--depth", "1", muc["repo"], muc["commit"]], ma)
    except LoiDong:
        # Nhiều máy chủ git không cho xin riêng một commit: lấy hết các nhánh và thẻ rồi tìm commit trong đó.
        _goi_lenh([*git, "fetch", "--quiet", "--tags", muc["repo"], "+refs/heads/*:refs/remotes/goc/*"], ma)
    _goi_lenh([*git, "checkout", "--quiet", "--detach", muc["commit"]], ma)
    if _goi_lenh([*git, "rev-parse", "HEAD"], ma) != muc["commit"]:
        raise LoiDong("mã lấy về không đúng commit đã ghim")


def _trong(goc, ten, la_gi):
    duong = (goc / ten).resolve()
    if not duong.is_relative_to(goc.resolve()):
        raise LoiDong(f"`{ten}` ({la_gi}) chỉ ra ngoài thư mục được phép")
    return duong


def _ap_va(muc, ma):
    for mieng in muc.get("va") or []:
        loai = mieng["loai"]
        dich = _trong(ma, mieng["tep"], "tep trong va")
        if loai == "them_tep":
            nguon = _trong(_kho(), mieng["nguon"], "nguon trong va")
            if not nguon.is_file():
                raise LoiDong(f"va them_tep: không thấy `{mieng['nguon']}` trong kho")
            if dich.exists():
                raise LoiDong(f"va them_tep: tác giả đã có sẵn `{mieng['tep']}`. Kho không đè lên tệp của tác giả")
            dich.parent.mkdir(parents=True, exist_ok=True)
            dich.write_bytes(nguon.read_bytes())
        elif loai == "shebang":
            if not dich.is_file():
                raise LoiDong(f"va shebang: commit này không có tệp `{mieng['tep']}`. Nếu tệp chạy được sinh ra lúc "
                              "dựng, hãy vá tệp nguồn mà nó được chép ra")
            # Xuống dòng kiểu Windows làm Linux đi tìm chương trình tên "node\r", nên đổi cả tệp về kiểu Unix.
            cu = dich.read_bytes().replace(b"\r\n", b"\n")
            dich.write_bytes(cu if cu.startswith(b"#!") else _DONG_DAU_NODE + cu)
        else:   # bin: gói chỉ còn đúng một lệnh, để npx biết chạy gì
            tep = ma / "package.json"
            chu = tep.read_text(encoding="utf-8")
            pkg = json.loads(chu)
            pkg["bin"] = {mieng["ten"]: mieng["tep"]}
            lui = re.search(r"\n([ \t]+)\"", chu)
            tep.write_text(json.dumps(pkg, ensure_ascii=False, indent=lui.group(1) if lui else 2)
                           + ("\n" if chu.endswith("\n") else ""), encoding="utf-8", newline="\n")


def _go_bo(ham, duong, _):
    os.chmod(duong, stat.S_IWRITE)   # git để tệp chỉ đọc trên Windows
    ham(duong)


def _don(thu_muc):
    kieu = {"onexc": _go_bo} if sys.version_info >= (3, 12) else {"onerror": _go_bo}
    shutil.rmtree(thu_muc, **kieu)


def _dong_cua_nguoi_khac(muc):
    """Nội dung tệp .tgz do `npm pack` làm ra từ commit đã ghim."""
    tam = Path(tempfile.mkdtemp(prefix="mcp-dong-"))
    try:
        ma, ra = tam / "ma", tam / "ra"
        _lay_ma(muc, ma)
        _ap_va(muc, ma)
        pkg = _doc_package(ma)
        npm = _can("npm")
        if any(pkg.get(k) for k in ("dependencies", "devDependencies", "optionalDependencies")):
            # Thư viện cần cho bước dựng. --ignore-scripts: không script cài đặt nào của ai được chạy trên máy kho.
            co_khoa = (ma / "package-lock.json").is_file() or (ma / "npm-shrinkwrap.json").is_file()
            _goi_lenh([npm, "ci" if co_khoa else "install", "--ignore-scripts", "--no-audit", "--no-fund"], ma)
        ra.mkdir()
        # `npm pack` chạy bước dựng của chính gói (prepare, prepack) và chỉ thế.
        _goi_lenh([npm, "pack", "--pack-destination", str(ra)], ma)
        ket_qua = list(ra.glob("*.tgz"))
        if len(ket_qua) != 1:
            raise LoiDong("npm pack không cho ra đúng một tệp .tgz")
        du_lieu = ket_qua[0].read_bytes()
        trong = _ruot_tgz(du_lieu)
        for mieng in muc.get("va") or []:
            # Tệp chạy thường do bước dựng sinh ra, nên chỉ kiểm được sau khi đóng gói.
            if mieng["loai"] == "bin" and "package/" + mieng["tep"].removeprefix("./") not in trong:
                raise LoiDong(f"va bin trỏ tới `{mieng['tep']}` nhưng gói dựng xong không có tệp đó")
        return du_lieu
    finally:
        _don(tam)


def _ghi_so(so):
    tep = Path(THU_MUC) / _TEN_SO
    tep.write_text(json.dumps(so, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def dung(ten):
    """Dựng tệp của mục đầu tiên tên `ten`. Trả về (tên tệp, sha256, việc đã làm, lenh). Hỏng thì ném LoiDong."""
    so, hong = _doc_so()
    if hong:
        raise LoiDong(hong)
    muc = next((m for m in so["mcp"] if isinstance(m, dict) and m.get("ten") == ten), None)
    if muc is None:
        co = ", ".join(dict.fromkeys(str(m.get("ten")) for m in so["mcp"] if isinstance(m, dict))) or "(chưa có mục nào)"
        raise LoiDong(f"nguon.json không có mục nào tên `{ten}`. Đang có: {co}")
    sai = _loi_muc(muc, cho_thieu_sha=True)
    if sai:
        raise LoiDong(f"mục `{ten}` khai chưa đủ: " + "; ".join(sai))
    moi = _nen(_dong_tar(_ruot_tu_viet(muc))) if muc.get("thu_muc") else _dong_cua_nguoi_khac(muc)
    tep = Path(THU_MUC) / ten_tep(muc)
    if tep.is_file():
        try:
            giong = _ruot_tgz(tep.read_bytes()) == _ruot_tgz(moi)
        except (tarfile.TarError, EOFError, zlib.error, gzip.BadGzipFile):
            giong = False
        if not giong:
            raise LoiDong(f"{tep.name} đã phát hành và mã bây giờ cho ra nội dung khác. Tệp đã phát không được đổi, "
                          "vì máy khách đang trỏ vào nó. Tăng `phien_ban` (mã người khác: tăng `lan_dong`), đưa bản "
                          "đang phát vào `ban_cu`, rồi dựng lại. Chưa có gì bị thay đổi")
        viec = "đã có sẵn với đúng nội dung này, giữ nguyên"   # máy khác nén ra byte khác: tệp đã phát vẫn là chuẩn
    else:
        tam = tep.with_name(tep.name + ".dang-ghi")
        tam.write_bytes(moi)
        os.replace(tam, tep)
        viec = "vừa dựng"
    ma_bam = sha256(tep)
    if muc.get("sha256") != ma_bam:
        muc["sha256"] = ma_bam
        _ghi_so(so)
    return tep.name, ma_bam, viec, list(muc["lenh"])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    for luong in (sys.stdout, sys.stderr):
        if hasattr(luong, "reconfigure"):
            luong.reconfigure(encoding="utf-8", errors="replace")
    if len(argv) > 1:
        print("Cách dùng: python tools/mcp_dong_goi.py [ten]", file=sys.stderr)
        return 2
    if argv:
        try:
            tep, ma_bam, viec, lenh = dung(argv[0])
        except LoiDong as e:
            print(f"KHÔNG DỰNG: {e}.", file=sys.stderr)
            return 1
        print(f"mcp/{tep}: {viec}")
        print(f"sha256: {ma_bam}")
        print("Dán dòng dưới vào `args` của khuôn kết nối (command là npx):")
        print(json.dumps(["-y", f"--package={URL_GOC}{tep}", *lenh], ensure_ascii=False))
        return 0
    for muc in doc_nguon():
        nguon = muc.get("thu_muc") or muc.get("repo") or "?"
        print(f"{muc.get('ten')}  {ten_tep(muc) if _goi_ten_duoc(muc) else '(chưa gọi tên được)'}  <- {nguon}")
    loi = doi_chieu()
    for cau in loi:
        print("LỖI  " + cau)
    print(f"{len(loi)} lỗi trong mcp/." if loi else "mcp/ ổn.")
    return 1 if loi else 0


if __name__ == "__main__":
    sys.exit(main())

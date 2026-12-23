"""Đóng một gói trong packs/ thành tệp zip phát hành trong dist/.

    python tools/dong-goi.py naota.ten-goi

Tệp zip là thứ index.json bảo lãnh bằng sha256, nên cùng một nội dung phải cho ra cùng một tệp, bất kể máy nào,
ngày nào: thứ tự tệp cố định, ngày giờ cố định, quyền cố định. Riêng phần nén thì mỗi bản Python nén ra byte khác
nhau. Vì vậy tệp zip đã có sẵn mà ruột đúng y như thư mục gói thì được giữ nguyên, không ghi đè.

ra-ban.py và theo-goc.py nạp tệp này rồi trỏ lại GOC, NGUON, RA trước khi gọi `dong`, nên ba biến đó chỉ được đọc
lúc hàm chạy.
"""
import hashlib
import os
import sys
import zipfile
from pathlib import Path

MANIFEST = "naota-pack.yaml"
GOC = Path(__file__).resolve().parent.parent
NGUON = GOC / "packs"
RA = GOC / "dist"

# Thứ máy tự sinh ra khi chạy thử, không thuộc về gói. Xét theo đường dẫn bên trong gói, ở mọi độ sâu.
RAC = frozenset({".git", "__pycache__", ".pytest_cache", ".DS_Store"})
_NGAY = (1980, 1, 1, 0, 0, 0)
_QUYEN = 0o644 << 16


def _doc_manifest(folder):
    # Nạp muộn: ghi zip thì không cần PyYAML, chỉ đọc số bản mới cần. YAML luôn do manifest_goi đọc, không tự đọc tay.
    thu_muc_tools = str(Path(__file__).resolve().parent)
    if thu_muc_tools not in sys.path:
        sys.path.insert(0, thu_muc_tools)
    try:
        import manifest_goi
    except ImportError as e:
        raise SystemExit(f"Cần PyYAML để đọc {MANIFEST} ({e}). Cài bằng: python -m pip install pyyaml") from e
    return manifest_goi.doc_manifest(Path(folder))


def phien_ban(folder):
    """Số bản ghi ở dòng `version` cấp ngoài cùng của manifest, đúng như chữ đã viết. Không có thì '0.0.0'."""
    manifest = _doc_manifest(folder)
    so = (manifest or {}).get("version")
    return so.strip() if isinstance(so, str) and so.strip() else "0.0.0"


def ten_zip(ma, version, lan=1):
    """Tên tệp phát hành. `lan` 1 là tên thường; từ 2 trở lên là đóng lại cùng số bản, thêm đuôi -r<lan>.

    Đóng lại cùng số bản dùng khi chỉ câu chữ của kho đổi: máy mới cài nhận tệp mới, còn máy đã cài không
    thấy báo có bản cập nhật vì app chỉ so số bản."""
    if isinstance(lan, bool) or not isinstance(lan, int) or lan < 1:
        raise ValueError(f"lần đóng phải là số nguyên từ 1, đang là {lan!r}")
    return f"{ma.replace('.', '-')}-{version}{'' if lan == 1 else f'-r{lan}'}.zip"


def lan_ke(ma, version, noi=None):
    """Lần đóng còn trống cho số bản này: 1 khi chưa có tệp nào, không thì một nấc trên lần lớn nhất đã có.

    Không bao giờ trả về tên của một tệp đã phát hành, kể cả khi dãy -r bị hổng ở giữa."""
    noi = Path(RA if noi is None else noi)
    than = ten_zip(ma, version)[:-len(".zip")]
    da_co = [1] if (noi / (than + ".zip")).exists() else []
    for tep in noi.glob(than + "-r*.zip"):
        so = tep.name[len(than) + 2:-len(".zip")]
        if so.isascii() and so.isdigit():
            da_co.append(int(so))
    return max(da_co) + 1 if da_co else 1


def tep_dong_goi(folder):
    """Các tệp sẽ vào zip, theo đúng thứ tự trong zip: so từng khúc đường dẫn, phân biệt hoa thường."""
    folder = Path(folder)
    chon = []
    for tep in folder.rglob("*"):
        khuc = tep.relative_to(folder).parts
        if tep.is_file() and RAC.isdisjoint(khuc):
            chon.append((khuc, tep))
    return [tep for _, tep in sorted(chon, key=lambda cap: cap[0])]


def _muc(ten):
    muc = zipfile.ZipInfo(ten, _NGAY)
    muc.compress_type = zipfile.ZIP_DEFLATED
    muc.external_attr = _QUYEN
    muc.create_system = 0   # mọi tệp đã phát hành đều ghi 0, kể cả khi đóng trên Linux
    return muc


def _ruot(folder):
    folder = Path(folder)
    return [(tep.relative_to(folder).as_posix(), tep.read_bytes()) for tep in tep_dong_goi(folder)]


def _ghi(ruot, target):
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as kho:
        for ten, noi_dung in ruot:
            kho.writestr(_muc(ten), noi_dung)


def viet_zip(folder, target):
    """Ghi zip của thư mục gói vào `target` (tạo thư mục cha nếu thiếu). Trả về số tệp bên trong."""
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    ruot = _ruot(folder)
    _ghi(ruot, target)
    return len(ruot)


def _da_dung_ruot(target, ruot):
    """Tệp zip có sẵn đã mang đúng các tệp này, đúng thứ tự, ngày và quyền hay chưa."""
    try:
        with zipfile.ZipFile(target) as kho:
            co = [(m.filename, m.date_time, m.external_attr, m.compress_type, kho.read(m)) for m in kho.infolist()]
    except (OSError, zipfile.BadZipFile, ValueError, RuntimeError):
        return False
    return co == [(ten, _NGAY, _QUYEN, zipfile.ZIP_DEFLATED, noi_dung) for ten, noi_dung in ruot]


def _goi_dang_co():
    if not NGUON.is_dir():
        return []
    return sorted(p.name for p in NGUON.iterdir() if (p / MANIFEST).is_file())


def dong(ma, lan=1):
    """Đóng gói `ma`, in sha256 cùng kích thước, trả về đường dẫn tệp zip. Gói không có thì dừng bằng SystemExit.

    `lan` từ 2 trở lên: đóng lại cùng số bản dưới tên có đuôi -r<lan> (xem `ten_zip`)."""
    folder = NGUON / str(ma)
    if not ma or not (folder / MANIFEST).is_file():
        raise SystemExit(f"Không đóng được `{ma}`: không thấy {NGUON.name}/{ma}/{MANIFEST}. "
                         "Kiểm lại mã gói (chạy không tham số để xem các gói đang có).")
    target = Path(RA) / ten_zip(str(ma), phien_ban(folder), lan)
    ruot = _ruot(folder)
    if target.is_file() and _da_dung_ruot(target, ruot):
        ghi_chu = "đã có sẵn với đúng nội dung này, giữ nguyên"
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        tam = target.with_name(target.name + ".dang-ghi")
        _ghi(ruot, tam)
        os.replace(tam, target)
        ghi_chu = "vừa ghi"
    du_lieu = target.read_bytes()
    try:
        dia_chi = target.resolve().relative_to(Path(GOC).resolve()).as_posix()
    except ValueError:
        dia_chi = "dist/" + target.name     # RA được trỏ ra ngoài kho (chạy thử): vẫn in đúng dạng sẽ ghi vào danh mục
    ma_bam = hashlib.sha256(du_lieu).hexdigest()
    print(f"{target.name}: {len(ruot)} tệp, {ghi_chu}")
    print(f"  sha256: {ma_bam}")
    print(f"  size:   {len(du_lieu)}")
    print('  Ghi vào index.json: "download": {"url": "%s", "sha256": "%s", "size": %d}' % (dia_chi, ma_bam, len(du_lieu)))
    return target


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    for luong in (sys.stdout, sys.stderr):
        if hasattr(luong, "reconfigure"):
            luong.reconfigure(encoding="utf-8", errors="replace")
    if len(argv) != 1:
        print("Cách dùng: python tools/dong-goi.py <mã gói>", file=sys.stderr)
        print("Các gói đang có: " + (", ".join(_goi_dang_co()) or "(chưa có gói nào)"), file=sys.stderr)
        return 2
    dong(argv[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())

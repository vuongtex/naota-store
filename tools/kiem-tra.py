"""Cổng soát của kho: chạy trước khi một thay đổi được gộp vào main.

    python tools/kiem-tra.py

Gói đã vào main là tới máy mọi khách ở lần NAOTA làm mới danh mục kế tiếp, không qua bản phát hành nào của ứng dụng.
Nên cổng này phải chặn được, không cần mạng và không ghi gì, những thứ không bao giờ được tới tay khách:
bot tự tiêu tiền, mã chưa ai phát hành, khoá lộ trong địa chỉ, thẻ Cửa hàng nói một đằng cài một nẻo.

Một lần chạy báo HẾT mọi lỗi, mỗi lỗi một dòng, mở đầu bằng mã gói (hoặc tên tệp nếu không gói nào có lỗi).
Một gói hỏng không che lỗi của gói khác. Thoát 0 kèm chữ XANH khi sạch, thoát 1 khi còn lỗi.

Việc soát chia theo thứ được soát, mỗi thứ một tệp:
    soat_goi.py    naota-pack.yaml          soat_khuon.py  khuôn kết nối
    soat_the.py    một mục của index.json   soat_kho.py    tệp chung của kho
Tệp này chỉ đi một vòng quanh kho, gọi các phần trên và gom câu báo lỗi lại.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import chinh_chu  # noqa: E402
import manifest_goi  # noqa: E402
import mcp_dong_goi  # noqa: E402
import soat_goi  # noqa: E402
import soat_kho  # noqa: E402
import soat_khuon  # noqa: E402
import soat_the  # noqa: E402

GOC = Path(__file__).resolve().parent.parent


class SoLoi:
    """Nơi gom lỗi. `loi` là danh sách các dòng sẽ in ra, mỗi dòng dạng `<ai>: <chuyện gì và sửa thế nào>`."""

    def __init__(self):
        self.loi = []

    def ghi(self, ai, cac_cau):
        # Mỗi lỗi đúng một dòng, kể cả khi câu gốc (lỗi YAML chẳng hạn) có xuống dòng.
        self.loi += [f"{ai}: {' '.join(str(cau).split())}" for cau in cac_cau]

    def lam(self, ai, viec, *tham_so):
        """Chạy một phần soát. Phần đó có vỡ vì dữ liệu lạ thì thành một dòng lỗi, không kéo cả cổng sập theo."""
        try:
            self.ghi(ai, viec(*tham_so))
        except Exception as e:  # noqa: BLE001 - cổng soát không được chết giữa chừng
            self.ghi(ai, [f"dữ liệu lạ làm phần soát `{viec.__name__}` dừng lại ({type(e).__name__}: {e}). Sửa dữ "
                          "liệu cho đúng dạng rồi chạy lại."])


def _chac(log, ai, viec, *tham_so):
    """Như SoLoi.lam, cho những phần tự ghi lỗi vào sổ và trả về kết quả riêng."""
    try:
        return viec(*tham_so)
    except Exception as e:  # noqa: BLE001
        log.ghi(ai, [f"phần soát `{viec.__name__}` dừng lại vì dữ liệu lạ ({type(e).__name__}: {e}). Sửa dữ liệu cho "
                     "đúng dạng rồi chạy lại."])
        return None


# ---------------------------------------------------------------- từng gói

def _gach_dai(tep):
    dong = soat_kho.co_gach_dai(tep)
    return [f"{Path(tep).name}: " + soat_kho.cau_gach_dai(dong)] if dong else []


def kiem_manifest(folder, log):
    """Soát naota-pack.yaml của một gói. Trả về manifest đã đọc, hoặc None khi không đọc được."""
    folder = Path(folder)
    m, hong = soat_goi.doc(folder)
    if hong:
        log.ghi(folder.name, [hong])
        return None
    log.lam(folder.name, soat_goi.loi_manifest, folder, m)
    log.lam(folder.name, _gach_dai, folder / manifest_goi.MANIFEST)
    return m


def kiem_khuon(folder, connector_path, log):
    """Soát một khuôn kết nối của gói `folder`."""
    folder, connector_path = Path(folder), Path(connector_path)
    log.lam(folder.name, soat_khuon.loi_khuon, folder, connector_path)
    log.lam(folder.name, _gach_dai, connector_path)


def _kiem_goi(folder, log):
    m = kiem_manifest(folder, log)
    if m is None:
        return None
    ds, hong = soat_goi.khuon_da_khai(m)
    if hong:
        log.ghi(folder.name, [hong])
    for duong in ds:
        tep = (folder / duong).resolve()
        if not tep.is_relative_to(folder.resolve()):
            log.ghi(folder.name, [f"`provides.connectors` có `{duong}` chỉ ra ngoài thư mục gói."])
            continue
        kiem_khuon(folder, tep, log)
    return m


# ---------------------------------------------------------------- danh mục

def kiem_chu_danh_muc(root, entry, log):
    """Chữ trên một thẻ của index.json (tên, mô tả, giấy phép) có đúng với manifest của gói không."""
    ma = str(entry.get("id"))
    m, hong = soat_goi.doc(Path(root) / "packs" / ma)
    if m is not None:
        log.lam(ma, soat_the.loi_chu, entry, m)


def _doc_json(tep):
    """(nội dung, '') hoặc (None, lý do)."""
    try:
        return json.loads(Path(tep).read_text(encoding="utf-8")), ""
    except OSError:
        return None, "không mở được tệp"
    except ValueError as e:
        return None, f"không phải JSON hợp lệ ({e})"


def _cau_hinh_theo_goc(root, log):
    ra = {}
    for tep in sorted((root / "theo-goc").glob("*.json")):
        d, hong = _doc_json(tep)
        if hong or not isinstance(d, dict):
            log.ghi(f"theo-goc/{tep.name}", [(hong or "phải là một đối tượng JSON") + "."])
            d = {}
        ra[tep.stem] = d
    return ra


def _kiem_the(root, the, m, cau_hinh, log):
    ma = the["id"]
    folder = root / "packs" / ma
    if m is not None:
        log.lam(ma, soat_the.loi_chu, the, m)
        log.lam(ma, soat_the.loi_khop_manifest, the, m)
    log.lam(ma, soat_the.loi_anh, root, the, ma)
    log.lam(ma, soat_the.loi_tai_ve, root, the, folder)
    log.lam(ma, soat_the.loi_theo_goc, the, ma, cau_hinh)


def _kiem_danh_muc(root, manifest, log):
    """Soát index.json đối chiếu với các gói đã đọc (`manifest`: {mã gói: manifest hoặc None}). Trả về số mục."""
    ten = "index.json"
    d, hong = _doc_json(root / ten)
    if hong or not isinstance(d, dict):
        log.ghi(ten, [(hong or "phải là một đối tượng JSON") + ". Đây là danh mục mà mọi máy NAOTA tải về."])
        return 0
    if d.get("format") != "naota-pack-index":
        log.ghi(ten, [f"`format` phải là `naota-pack-index`, đang là {json.dumps(d.get('format'), ensure_ascii=False)}."])
    if d.get("format_version") != 1 or isinstance(d.get("format_version"), bool):
        log.ghi(ten, [f"`format_version` phải là số 1, đang là {json.dumps(d.get('format_version'), ensure_ascii=False)}."])
    cac_the = d.get("packs")
    if not isinstance(cac_the, list):
        log.ghi(ten, ["`packs` phải là danh sách các thẻ gói."])
        return 0
    cau_hinh = _cau_hinh_theo_goc(root, log)
    da_gap = set()
    for vi_tri, the in enumerate(cac_the, 1):
        if not isinstance(the, dict) or not isinstance(the.get("id"), str) or not the["id"].strip():
            log.ghi(ten, [f"mục thứ {vi_tri} trong `packs` phải là một đối tượng có `id`."])
            continue
        ma = the["id"]
        if ma in da_gap:
            log.ghi(ten, [f"mã `{ma}` xuất hiện hai lần trong `packs`. Mỗi gói chỉ một thẻ."])
            continue
        da_gap.add(ma)
        if ma not in manifest:
            log.ghi(ma, [f"index.json có thẻ này nhưng không có thư mục packs/{ma}. Thêm gói, hoặc bỏ thẻ."])
            continue
        _kiem_the(root, the, manifest[ma], cau_hinh, log)
    for ma in sorted(manifest.keys() - da_gap):
        log.ghi(ma, ["có thư mục gói nhưng index.json chưa có thẻ nào cho nó, nên khách không thấy gói. Thêm một mục "
                     "vào `packs` rồi ra bản bằng `python tools/ra-ban.py --khong-tang " + ma + "`."])
    for ma in sorted(cau_hinh.keys() - da_gap):
        log.ghi(f"theo-goc/{ma}.json", ["không có thẻ nào trong index.json mang mã này. Bỏ tệp, hoặc sửa tên tệp cho "
                                       "trùng mã gói."])
    return len(cac_the)


# ---------------------------------------------------------------- tệp chung của kho

def _kiem_tep_chung(root, log):
    log.lam("plan-names.json", soat_kho.loi_ten_goi_cuoc, root / "plan-names.json")
    for tep in soat_kho.tep_kho_tu_viet(root):
        dong = soat_kho.co_gach_dai(tep)
        if dong:
            log.ghi(tep.relative_to(root).as_posix(), [soat_kho.cau_gach_dai(dong)])
    # Hai phần dưới do module khác giữ luật; cổng chỉ chuyển lời.
    log.lam("mcp", _loi_mcp)
    log.lam("chinh-chu", _kiem_tep_theo_doi, root, log)


def _loi_mcp():
    return mcp_dong_goi.doi_chieu()


def _kiem_tep_theo_doi(root, log):
    for tep in chinh_chu.cac_tep():
        ai = f"chinh-chu/{Path(tep).name}"
        try:
            noi_dung = chinh_chu.doc(tep)
        except (ValueError, OSError) as e:
            log.ghi(ai, [f"không đọc được như JSON ({e})."])
            continue
        log.lam(ai, chinh_chu.loi_cau_truc, noi_dung, root)
    return []


def kiem_kho(root):
    """Soát cả kho ở `root`. Trả về (các dòng lỗi, số gói, số mục trong danh mục)."""
    root = Path(root)
    log = SoLoi()
    mcp_cu = mcp_dong_goi.THU_MUC
    mcp_dong_goi.THU_MUC = root / "mcp"     # soát đúng kho được hỏi, kể cả khi đó là một bản chép để thử
    try:
        thu_muc_goi = sorted(p for p in (root / "packs").iterdir() if p.is_dir()) if (root / "packs").is_dir() else []
        manifest, so_muc = {}, 0
        for p in thu_muc_goi:
            manifest[p.name] = _chac(log, p.name, _kiem_goi, p, log)
        so_muc = _chac(log, "index.json", _kiem_danh_muc, root, manifest, log) or 0
        _chac(log, "kho", _kiem_tep_chung, root, log)
    finally:
        mcp_dong_goi.THU_MUC = mcp_cu
    return log.loi, len(thu_muc_goi), so_muc


def main():
    for luong in (sys.stdout, sys.stderr):
        if hasattr(luong, "reconfigure"):
            luong.reconfigure(encoding="utf-8", errors="replace")
    loi, so_goi, so_muc = kiem_kho(GOC)
    if loi:
        for dong in loi:
            print(dong)
        print(f"ĐỎ: {len(loi)} lỗi. Đã soát {so_goi} gói và {so_muc} mục trong danh mục. Sửa hết rồi chạy lại.")
        return 1
    print(f"XANH: {so_goi} gói, {so_muc} mục trong danh mục, không có lỗi.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

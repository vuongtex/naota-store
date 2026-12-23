"""Soát một mục trong index.json: thẻ mà khách thấy trong Cửa hàng có đúng là thứ sẽ được cài không.

Thẻ nói một đằng, gói cài một nẻo là lỗi nặng nhất của một cửa hàng. Nên mọi chữ trên thẻ phải trùng manifest, và
tệp zip mà thẻ trỏ tới phải mang đúng những tệp đang nằm trong thư mục gói.
"""
import datetime
import hashlib
import importlib.util
import json
import re
import zipfile
from pathlib import Path

import manifest_goi

ANH_DUOC = (".png", ".webp", ".jpg", ".jpeg", ".gif")
_REPO = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+")
_COMMIT = re.compile(r"[0-9a-f]{40}")
_DUOI_TEP = (".json", ".md", ".yaml", ".yml")
_may_dong = None


def _chu(x):
    return isinstance(x, str) and bool(x.strip())


def may_dong():
    """dong-goi.py, nạp theo đường dẫn vì tên có gạch. Dùng chung luật "tệp nào vào zip" với lúc phát hành."""
    global _may_dong
    if _may_dong is None:
        khai = importlib.util.spec_from_file_location("dong_goi_cho_soat", Path(__file__).resolve().parent / "dong-goi.py")
        _may_dong = importlib.util.module_from_spec(khai)
        khai.loader.exec_module(_may_dong)
    return _may_dong


# ---------------------------------------------------------------- chữ trên thẻ

def loi_chu(the, m):
    """Tên, mô tả, giấy phép trên thẻ phải đúng từng chữ với manifest, ở mọi ngôn ngữ."""
    try:
        muon = manifest_goi.store_text(m)
    except ValueError:
        return []       # manifest hỏng đã được báo ở phần soát gói
    loi = []
    for truong in ("name", "description", "license"):
        if the.get(truong) != muon.get(truong):
            loi.append(f"`{truong}` trong index.json khác manifest. Thẻ: {_gon(the.get(truong))}. Manifest: "
                       f"{_gon(muon.get(truong))}. Chạy `python tools/ra-ban.py --danh-muc` để chép lại.")
    return loi


def _gon(x):
    chu = json.dumps(x, ensure_ascii=False)
    return chu if len(chu) <= 160 else chu[:160] + "..."


def _ten_tac_gia(x):
    return x.get("name") if isinstance(x, dict) else x if isinstance(x, str) else None


def _ma_trong(ds):
    """`connectors/tulip.json` và `tulip` là một."""
    ra = set()
    for x in ds if isinstance(ds, list) else []:
        ten = str(x).replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
        ra.add(next((ten[:-len(d)] for d in _DUOI_TEP if ten.endswith(d)), ten))
    return ra


def loi_khop_manifest(the, m):
    loi = []
    if the.get("version") != m.get("version"):
        loi.append(f"`version` trên thẻ là `{the.get('version')}`, manifest ghi `{m.get('version')}`. Ra bản bằng "
                   "`python tools/ra-ban.py <mã gói>` để hai nơi khớp nhau.")
    tac_gia = _ten_tac_gia(m.get("author"))
    if _chu(tac_gia) and _ten_tac_gia(the.get("author")) != tac_gia:
        loi.append(f"tên tác giả trên thẻ là `{_ten_tac_gia(the.get('author'))}`, manifest ghi `{tac_gia}`. Sửa "
                   "`author.name` trong index.json.")
    hua = the.get("provides")
    co = m.get("provides") if isinstance(m.get("provides"), dict) else {}
    if hua is not None and not isinstance(hua, dict):
        loi.append("`provides` trên thẻ phải là nhóm trường, ví dụ {\"skills\": [\"ten-skill\"]}.")
    for loai, ds in (hua.items() if isinstance(hua, dict) else ()):
        if _ma_trong(ds) != _ma_trong(co.get(loai)):
            loi.append(f"thẻ hứa `{loai}`: {sorted(_ma_trong(ds))}, nhưng manifest cài {sorted(_ma_trong(co.get(loai)))}. "
                       "Sửa `provides` trong index.json cho đúng với manifest.")
    return loi


# ---------------------------------------------------------------- ảnh trên thẻ

def loi_anh(kho_goc, the, ma):
    if "icon" not in the or the["icon"] is None:
        if the.get("kind") == "connector":
            return [f"thẻ kết nối phải có `icon`, dạng packs/{ma}/assets/<tệp ảnh>.png. Thiếu thì thẻ hiện ô trống."]
        return []
    anh = the["icon"]
    dau = f"packs/{ma}/assets/"
    if not _chu(anh) or not anh.startswith(dau) or ".." in anh.split("/") or "\\" in anh:
        return [f"`icon` trên thẻ phải là đường dẫn dạng {dau}<tệp ảnh>, đang là {_gon(anh)}."]
    if not anh.lower().endswith(ANH_DUOC):
        return [f"`icon` trên thẻ phải là ảnh png, webp, jpg, jpeg hoặc gif, đang là `{anh}`."]
    if not (Path(kho_goc) / anh).is_file():
        return [f"`icon` trên thẻ trỏ tới `{anh}` nhưng kho không có tệp này."]
    return []


# ---------------------------------------------------------------- tệp tải về

def _trong_zip(tep):
    with zipfile.ZipFile(tep) as kho:
        hong = kho.testzip()
        if hong:
            raise zipfile.BadZipFile(f"tệp {hong} bên trong bị hỏng")
        return {m.filename: kho.read(m) for m in kho.infolist()}


def loi_tai_ve(kho_goc, the, goi):
    """`download` phải trỏ tới một zip có thật, đúng sha256, đúng kích thước, và ruột giống thư mục gói."""
    tai = the.get("download")
    if not isinstance(tai, dict):
        return ["thẻ thiếu `download`. Ra bản bằng `python tools/ra-ban.py <mã gói>` để có zip và các số đi kèm."]
    url = tai.get("url")
    if (not _chu(url) or not url.startswith("dist/") or "\\" in url
            or any(k in ("", ".", "..") for k in url.split("/")) or not url.endswith(".zip")):
        return [f"`download.url` phải là đường dẫn dạng dist/<tệp>.zip nằm trong kho, đang là {_gon(url)}."]
    tep = Path(kho_goc) / url
    if not tep.is_file():
        return [f"`download.url` trỏ tới {url} nhưng tệp không có. Đóng lại bằng `python tools/dong-goi.py {the.get('id')}` "
                "hoặc ra bản mới."]
    du_lieu = tep.read_bytes()
    loi = []
    if hashlib.sha256(du_lieu).hexdigest() != tai.get("sha256"):
        loi.append(f"`download.sha256` không đúng với {url}. NAOTA sẽ từ chối cài. Ghi lại số mà dong-goi.py in ra.")
    if tai.get("size") != len(du_lieu):
        loi.append(f"`download.size` ghi {_gon(tai.get('size'))} nhưng {url} nặng {len(du_lieu)} byte.")
    try:
        trong = _trong_zip(tep)
    except (zipfile.BadZipFile, OSError, ValueError, RuntimeError, NotImplementedError, EOFError) as e:
        return loi + [f"{url} không phải tệp zip đọc được ({e}). Đóng lại gói."]
    ngoai = {t.relative_to(goi).as_posix(): t for t in may_dong().tep_dong_goi(goi)}
    thua = sorted(trong.keys() - ngoai.keys())
    thieu = sorted(ngoai.keys() - trong.keys())
    khac = sorted(ten for ten in trong.keys() & ngoai.keys() if trong[ten] != ngoai[ten].read_bytes())
    if thua or thieu or khac:
        ke = "; ".join(f"{nhan}: {', '.join(ds[:5])}{' ...' if len(ds) > 5 else ''}"
                       for nhan, ds in (("zip có mà thư mục không có", thua), ("thư mục có mà zip thiếu", thieu),
                                        ("nội dung khác nhau", khac)) if ds)
        loi.append(f"{url} không còn giống thư mục gói ({ke}). Khách sẽ nhận thứ khác với thứ đang nằm trong kho. "
                   "Ra bản mới bằng `python tools/ra-ban.py <mã gói>`.")
    return loi


# ---------------------------------------------------------------- gói đi theo repo của tác giả

def _ngay(x):
    try:
        return _chu(x) and datetime.date.fromisoformat(x).isoformat() == x
    except ValueError:
        return False


def loi_theo_goc(the, ma, cau_hinh):
    """`upstream` và `thuoc_goi` phải khớp với các tệp theo-goc/<mã gói>.json (`cau_hinh`: {mã gói: nội dung})."""
    loi = []
    nguon = the.get("upstream")
    if nguon is not None:
        ch = cau_hinh.get(ma)
        if not isinstance(nguon, dict):
            return ["`upstream` phải là nhóm trường {repo, ref, commit, synced}."]
        if not _chu(nguon.get("repo")) or not _REPO.fullmatch(nguon["repo"]):
            loi.append(f"`upstream.repo` phải có dạng chủ/tên, đang là {_gon(nguon.get('repo'))}. NAOTA dựng đường "
                       "link tới GitHub từ chữ này.")
        if not _chu(nguon.get("ref")):
            loi.append("`upstream.ref` còn trống: ghi nhánh mà gói đang theo.")
        if not _chu(nguon.get("commit")) or not _COMMIT.fullmatch(nguon["commit"]):
            loi.append("`upstream.commit` phải là mã commit đủ 40 ký tự.")
        if not _ngay(nguon.get("synced")):
            loi.append(f"`upstream.synced` phải là ngày dạng NĂM-THÁNG-NGÀY (2026-12-20), đang là {_gon(nguon.get('synced'))}.")
        if not isinstance(ch, dict):
            loi.append(f"thẻ có `upstream` nhưng thiếu tệp theo-goc/{ma}.json. Không có tệp đó thì gói không bao giờ "
                       "được cập nhật theo tác giả.")
        elif (ch.get("repo"), ch.get("ref")) != (nguon.get("repo"), nguon.get("ref")):
            loi.append(f"`upstream` ghi {nguon.get('repo')} nhánh {nguon.get('ref')}, còn theo-goc/{ma}.json ghi "
                       f"{ch.get('repo')} nhánh {ch.get('ref')}. Hai nơi phải giống nhau.")
    elif ma in cau_hinh:
        loi.append(f"có tệp theo-goc/{ma}.json nhưng thẻ trong index.json không có `upstream`. Chạy theo-goc.py cho "
                   "gói này, hoặc bỏ tệp cấu hình nếu không theo nữa.")
    me = the.get("thuoc_goi")
    if me is not None:
        tach = (cau_hinh.get(me) or {}).get("tach") if isinstance(cau_hinh.get(me), dict) else None
        if not _chu(tach):
            loi.append(f"`thuoc_goi` trỏ tới `{me}`, nhưng theo-goc/{me}.json không có hoặc không khai `tach`. Agent "
                       "tách lẻ chỉ được cập nhật qua gói mẹ có `tach`.")
        elif not ma.startswith(tach):
            loi.append(f"agent tách từ `{me}` phải có mã bắt đầu bằng `{tach}`.")
        if the.get("kind") != "agent":
            loi.append(f"thẻ có `thuoc_goi` thì `kind` phải là `agent`, đang là `{the.get('kind')}`.")
        if nguon is not None:
            loi.append("thẻ có `thuoc_goi` thì không được có `upstream` riêng: nó nhận cập nhật qua gói mẹ.")
    return loi

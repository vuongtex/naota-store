"""Soát tệp naota-pack.yaml của một gói: NAOTA có đọc được không, có cài đúng thứ đã hứa không.

Manifest luôn được đọc bằng manifest_goi (PyYAML). Mọi giá trị đơn đều là chữ, kể cả số: `spec: 1` đọc ra "1".
"""
import re
from pathlib import Path

import manifest_goi
import ten_goi

CHO_ANTHROPIC = "anthropics/claude-plugins-official"
_REPO = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+")
_COMMIT = re.compile(r"[0-9a-f]{40}")
_TEN_KY_NANG = re.compile(r"[a-z0-9][a-z0-9._-]{0,79}")


def _chu(x):
    return isinstance(x, str) and bool(x.strip())


def doc(goi):
    """(manifest, '') hoặc (None, câu báo lỗi)."""
    tep = Path(goi) / manifest_goi.MANIFEST
    if not tep.is_file():
        return None, f"thiếu tệp {manifest_goi.MANIFEST}. Gói nào cũng phải có tệp này ở ngay thư mục gói."
    try:
        return manifest_goi.parse_manifest_text(tep.read_text(encoding="utf-8")), ""
    except (ValueError, OSError) as e:
        return None, f"{manifest_goi.MANIFEST} không đọc được: {e}. Sửa cú pháp YAML rồi chạy lại."


def _ve_khung(goi, m):
    loi = []
    if m.get("format") != "naota-pack":
        loi.append(f"`format` phải là `naota-pack`, đang là `{m.get('format')}`.")
    if m.get("spec") != "1":
        loi.append(f"`spec` phải là 1, đang là `{m.get('spec')}`. NAOTA chỉ hiểu khuôn gói số 1.")
    if m.get("id") != goi.name:
        loi.append(f"`id` trong manifest là `{m.get('id')}` nhưng thư mục tên `{goi.name}`. Hai chỗ phải giống nhau.")
    if not _chu(m.get("version")):
        loi.append("thiếu `version`. Ghi số bản dạng 1.0.0.")
    return loi + ten_goi.kiem(goi)


def _ve_chu(m):
    try:
        chu = manifest_goi.store_text(m)
    except ValueError as e:
        return [f"{e}. Cửa hàng lấy tên và mô tả từ đây."]
    loi = []
    for truong, toi_da in manifest_goi.TEXT_LIMITS.items():
        for tieng, cau in chu[truong].items():
            if len(cau) > toi_da:
                loi.append(f"`{truong}.{tieng}` dài {len(cau)} ký tự, NAOTA chỉ hiện {toi_da} và cắt phần còn lại "
                           "giữa chừng. Viết gọn lại.")
    return loi


def _duong_trong_repo(duong):
    if not _chu(duong) or "\\" in duong or ":" in duong or duong.startswith("/"):
        return False
    return all(khuc and khuc not in (".", "..") for khuc in duong.split("/"))


def _ve_fetch(m):
    if "fetch" not in m:
        return []
    f = m["fetch"]
    if not isinstance(f, dict):
        return ["`fetch` phải là một nhóm trường, bắt đầu bằng `kind: github` hoặc `kind: claude-plugin`."]
    loai = f.get("kind")
    loi = []
    if loai == "github":
        if not _chu(f.get("repo")) or not _REPO.fullmatch(f["repo"]):
            loi.append(f"`fetch.repo` phải có dạng chủ/tên trên GitHub, đang là `{f.get('repo')}`.")
        if not _chu(f.get("ref")) or not _COMMIT.fullmatch(f["ref"]):
            loi.append("`fetch.ref` phải là mã commit đủ 40 ký tự. Ghi tên nhánh thì tác giả đổi nhánh là khách "
                       "nhận thứ khác với thứ kho đã soát.")
        if not _duong_trong_repo(f.get("path")):
            loi.append(f"`fetch.path` phải là một thư mục bên trong repo, viết kiểu a/b/c, đang là `{f.get('path')}`. "
                       "Không dấu \\, không ổ đĩa, không `..`, không bắt đầu bằng /, không để khúc nào trống.")
        if "only" in f:
            chon = f["only"]
            if not isinstance(chon, list) or not chon or not all(_chu(x) and _TEN_KY_NANG.fullmatch(x) for x in chon):
                loi.append("`fetch.only` phải là danh sách tên thư mục skill: chữ thường, số, dấu . _ -, bắt đầu "
                           "bằng chữ hoặc số, dài tối đa 80.")
    elif loai == "claude-plugin":
        if not _chu(f.get("plugin")) or not _TEN_KY_NANG.fullmatch(f["plugin"]):
            loi.append(f"`fetch.plugin` phải là tên plugin (chữ thường, số, dấu . _ -), đang là `{f.get('plugin')}`.")
        if f.get("marketplace") != CHO_ANTHROPIC:
            loi.append(f"`fetch.marketplace` chỉ được là `{CHO_ANTHROPIC}`, đang là `{f.get('marketplace')}`.")
    else:
        loi.append(f"`fetch.kind` là `{loai}`. NAOTA chỉ biết tải theo hai kiểu: `github` và `claude-plugin`.")
    return loi


def _ve_dieu_khoan(m):
    if "license_terms" not in m:
        return []
    d = m["license_terms"]
    if not isinstance(d, dict):
        return ["`license_terms` phải là nhóm trường gồm `name`, `vi`, `en` (và `url` nếu có)."]
    loi = [f"`license_terms.{t}` còn trống. Khách phải đọc được điều khoản bằng cả tiếng Việt lẫn tiếng Anh trước "
           "khi bấm đồng ý." for t in ("name", "vi", "en") if not _chu(d.get(t))]
    if "url" in d and not (_chu(d["url"]) and d["url"].startswith("https://")):
        loi.append(f"`license_terms.url` phải bắt đầu bằng https://, đang là `{d['url']}`.")
    return loi


def khuon_da_khai(m):
    """Đường dẫn các khuôn kết nối mà manifest khai, hoặc một câu báo lỗi nếu khai sai dạng."""
    cung = m.get("provides")
    if cung is None:
        return [], ""
    ds = cung.get("connectors", []) if isinstance(cung, dict) else None
    if not isinstance(ds, list) or not all(_chu(x) for x in ds):
        return [], "`provides` phải là nhóm trường, và `provides.connectors` là danh sách đường dẫn tệp .json."
    return ds, ""


def loi_manifest(goi, m):
    """Mọi lỗi của một manifest đã đọc được."""
    goi = Path(goi)
    return [*_ve_khung(goi, m), *_ve_chu(m), *_ve_fetch(m), *_ve_dieu_khoan(m)]

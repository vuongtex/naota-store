"""Soát một khuôn kết nối (packs/<gói>/connectors/<tên>.json) trước khi nó tới máy khách.

Mỗi hàm `_ve_...` trả lời một nỗi lo riêng và trả về các câu báo lỗi. kiem-tra.py gắn mã gói vào trước mỗi câu.

Cách NAOTA xếp hạng một tool (server/mcp_catalog.py): tên tool được so với danh sách `read` trước, rồi `danger`,
rồi `write`. Ở mức "Viết nháp" mọi tool hạng write chạy mà không hỏi chủ. Vì vậy thứ gì tiêu tiền hay khó gỡ
phải nằm ở `danger`.
"""
import fnmatch
import json
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

import ban_chinh_thuc
import luat_ten_tool
import mcp_dong_goi

BAT_BUOC = ("id", "name", "category", "description", "transport")
MUC_MAC_DINH = ("readonly", "safe")
_NHOM = ("read", "write", "danger")
# Tên tham số hay dùng để gửi mật khẩu, khoá. So sau khi bỏ hoa thường và dấu gạch.
_THAM_SO_MAT = ("accesstoken", "apikey", "jwt", "password", "secret", "token")
_DAU_MAU = re.compile(r"[*?\[\]]")
_TEN_GAN = re.compile(r"([A-Za-z0-9_.\-]+)\s*=")


def _chu(x):
    return isinstance(x, str) and bool(x.strip())


def doc_khuon(tep):
    """(khuôn, '') hoặc (None, câu báo lỗi)."""
    tep = Path(tep)
    if not tep.is_file():
        return None, (f"manifest khai `{tep.parent.name}/{tep.name}` nhưng không có tệp đó. Thêm tệp, hoặc bỏ dòng "
                      "này khỏi `provides.connectors`.")
    try:
        khuon = json.loads(tep.read_text(encoding="utf-8"))
    except (ValueError, OSError) as e:
        return None, f"{tep.name} không phải JSON đọc được ({e}). Sửa cú pháp rồi chạy lại."
    if not isinstance(khuon, dict):
        return None, f'{tep.name} phải là một đối tượng JSON, mở đầu bằng {{ và có "id", "name"...'
    return khuon, ""


# ---------------------------------------------------------------- thẻ kết nối có đủ chữ, đủ ảnh không

def _ve_ho_so(khuon, tep):
    loi = [f"{tep.name} thiếu `{truong}`. Thiếu nó thì thẻ kết nối trong NAOTA hiện ra trống hoặc không bấm được."
           for truong in BAT_BUOC if not _chu(khuon.get(truong))]
    return loi


def _ve_bieu_tuong(khuon, goi):
    if "icon" not in khuon:
        return []
    anh = khuon["icon"]
    if not _chu(anh):
        return ["`icon` đang trống. Ghi tên một biểu tượng, hoặc `assets/<tệp ảnh>.png`, hoặc bỏ hẳn trường này."]
    if anh.startswith(("/", "\\")) or "://" in anh or re.match(r"[A-Za-z]:", anh):
        return [f"`icon` là `{anh}`, một đường dẫn tuyệt đối. Gói cài ở máy khách không có đường đó. Đặt ảnh vào "
                "thư mục assets/ của gói rồi ghi `assets/<tệp ảnh>.png`."]
    if anh.lower().endswith(".svg"):
        return [f"`icon` là tệp .svg (`{anh}`). NAOTA không phát tệp svg lấy từ gói. Đổi sang png hoặc webp."]
    if anh.startswith("assets/"):
        tep = (goi / anh).resolve()
        if not tep.is_relative_to(goi.resolve()) or not tep.is_file():
            return [f"`icon` trỏ tới `{anh}` nhưng gói không có tệp này. Thêm ảnh vào, hoặc sửa lại tên."]
    return []


# ---------------------------------------------------------------- lộ mật khẩu, lộ khoá

def _ve_dia_chi(khuon):
    url = khuon.get("url")
    if not isinstance(url, str):
        return []
    try:
        phan = urlsplit(url)
        co_dang_nhap = phan.username is not None or phan.password is not None
    except ValueError:
        return [f"`url` không đọc được: `{url}`."]
    # Cả địa chỉ đều hiện ra, nên khoá nằm sau dấu ?, dấu #, dấu ; hay ngay trong đường dẫn cũng lộ như nhau.
    # Vì vậy không tách theo từng phần của url mà tìm mọi cặp `tên=` ở bất cứ đâu sau tên máy chủ.
    sau_may_chu = url.split(phan.netloc, 1)[1] if phan.netloc and phan.netloc in url else url
    loi = []
    for ten in dict.fromkeys(_TEN_GAN.findall(unquote(sau_may_chu))):
        gon = re.sub(r"[^a-z0-9]", "", ten.lower())
        if any(gon.endswith(mat) for mat in _THAM_SO_MAT):
            loi.append(f"`url` có `{ten}=`. Địa chỉ hiện lên màn hình và nằm trong nhật ký, nên khoá sẽ lộ. "
                       "Bỏ nó khỏi địa chỉ, để khách nhập khoá ở ô riêng (headers hoặc env).")
    if co_dang_nhap:
        loi.append("`url` có tên đăng nhập hoặc mật khẩu đứng trước dấu @. Địa chỉ hiện lên màn hình và nằm trong "
                   "nhật ký. Bỏ phần đó đi.")
    return loi


# ---------------------------------------------------------------- bot tự tiêu tiền, tự làm việc khó gỡ

def _la_mau(chu):
    return _DAU_MAU.search(chu) is not None


def _trung(ten, cac_mau):
    """Tên này có lọt một mẫu trong danh sách không, so theo cách của NAOTA (không kể hoa thường)."""
    return next((m for m in cac_mau if fnmatch.fnmatchcase(ten.lower(), m.lower())), None)


def _ve_hang_tool(khuon):
    bang = khuon.get("tool_meta")
    if not isinstance(bang, dict):
        return ['thiếu `tool_meta`, hoặc nó không phải dạng {"read": [...], "write": [...], "danger": [...]}. '
                "Không có bảng này thì NAOTA không biết tool nào chỉ đọc, tool nào nguy hiểm."]
    loi, nhom = [], {}
    for ten_nhom in _NHOM:
        ds = bang.get(ten_nhom, [])
        if not isinstance(ds, list) or not all(_chu(x) for x in ds):
            loi.append(f"`tool_meta.{ten_nhom}` phải là danh sách tên tool (chữ).")
            ds = [x for x in ds if _chu(x)] if isinstance(ds, list) else []
        nhom[ten_nhom] = ds
    da_xem = khuon.get("ghi_da_can_nhac", [])
    if not isinstance(da_xem, list) or not all(_chu(x) for x in da_xem):
        loi.append("`ghi_da_can_nhac` phải là danh sách tên tool mà người soát đã xem và thấy nhẹ.")
        da_xem = [x for x in da_xem if _chu(x)] if isinstance(da_xem, list) else []
    da_xem_thap = {x.lower() for x in da_xem}

    if "*" not in nhom["write"] and "*" not in nhom["danger"]:
        loi.append("`tool_meta` chưa có `*` trong `write` hoặc `danger`. Hãng thêm tool mới lúc nào cũng được; "
                   'thiếu `*` thì tool lạ có thể bị coi là chỉ đọc. Thêm "*" vào cuối `write` (hoặc `danger` nếu muốn chặt).')
    for mau in nhom["read"]:
        if _la_mau(mau) and (not mau.strip("*") or (mau.startswith("*") and mau.endswith("*"))):
            loi.append(f"mẫu `{mau}` trong `read` quá rộng: tool hãng thêm sau này cũng lọt vào nhóm chỉ đọc. "
                       "Mẫu đọc chỉ được mở một đầu, ví dụ `get_*` hoặc `*_list`.")

    for ten_nhom in ("read", "write"):
        for muc in nhom[ten_nhom]:
            if _la_mau(muc):
                chu = _DAU_MAU.sub("_", muc)
                if luat_ten_tool.khop(chu, luat_ten_tool.TIEN):
                    loi.append(f"mẫu `{muc}` trong `{ten_nhom}` mở cửa cho cả một họ tool dính tới tiền. "
                               "Chuyển mẫu này sang `danger`.")
                elif ten_nhom == "read" and luat_ten_tool.khop(chu, luat_ten_tool.PHA):
                    loi.append(f"mẫu `{muc}` trong `read` gom cả những tool xoá, gửi hoặc chạy việc thật vào nhóm chỉ "
                               "đọc. Chuyển mẫu này sang `danger` (hoặc `write` nếu bạn đã cân nhắc).")
            elif luat_ten_tool.khop(muc, luat_ten_tool.TIEN):
                loi.append(f"tool `{muc}` dính tới tiền mà đang ở `{ten_nhom}`: bot sẽ gọi nó không cần hỏi chủ. "
                           "Chuyển nó sang `danger`. Chuyện tiền không có ngoại lệ.")
            elif luat_ten_tool.khop(muc, luat_ten_tool.PHA) and muc.lower() not in da_xem_thap:
                loi.append(f"tool `{muc}` nghe như việc khó gỡ lại (xoá, gửi đi, chạy thật, đụng đơn hàng) mà đang ở "
                           f"`{ten_nhom}`. Chuyển nó sang `danger`. Nếu bạn đã xem kỹ và nó vô hại, thêm đúng tên "
                           "này vào `ghi_da_can_nhac`.")
    for muc in da_xem:
        if luat_ten_tool.khop(muc, luat_ten_tool.TIEN):
            loi.append(f"`ghi_da_can_nhac` có `{muc}`, một tool dính tới tiền. Tool tiền không được xin nhẹ: bỏ nó "
                       "khỏi danh sách này và để nó ở `danger`.")
    for muc in nhom["danger"]:
        if _la_mau(muc):
            continue
        che = _trung(muc, nhom["read"])
        if che:
            loi.append(f"tool `{muc}` nằm ở `danger` nhưng cũng lọt `{che}` trong `read`. NAOTA xét `read` trước, nên "
                       "nó sẽ chạy như tool chỉ đọc. Thu hẹp mẫu đọc lại, hoặc bỏ tên này khỏi `read`.")
    if nhom["danger"] and not _chu(khuon.get("risk")):
        loi.append("khuôn có tool ở `danger` nhưng `risk` còn trống. Viết một hai câu cho chủ shop biết bot có thể "
                   "làm gì nặng nhất, ví dụ: \"Bot có thể huỷ đơn thật của khách.\"")
    return loi


def _ve_muc_mac_dinh(khuon):
    if "default_perm" in khuon and khuon["default_perm"] not in MUC_MAC_DINH:
        co = json.dumps(khuon["default_perm"], ensure_ascii=False)
        return [f"`default_perm` đang là {co}. Kết nối mới cài chỉ được mặc định ở `readonly` hoặc `safe`; muốn "
                "mở hết quyền thì chủ shop tự bật. Sửa lại, hoặc bỏ trường này."]
    return []


# ---------------------------------------------------------------- mã chưa ai phát hành, kết nối kẹt ở lệnh cũ

def tep_mcp_da_khai():
    """Tên mọi tệp trong mcp/ mà nguon.json có nói tới, kể cả bản cũ."""
    ra = set()
    for muc in mcp_dong_goi.doc_nguon():
        cu = muc.get("ban_cu")
        for ban in (muc, *({**muc, **c} for c in (cu if isinstance(cu, list) else []) if isinstance(c, dict))):
            ra.add(mcp_dong_goi.ten_tep(ban))
    return ra


def _ve_lenh(khuon):
    loi = list(ban_chinh_thuc.loi_ban(khuon))
    nay = {"command": khuon.get("command"), "args": khuon.get("args")}
    cu = khuon.get("lenh_cu", [])
    if not isinstance(cu, list):
        return loi + ['`lenh_cu` phải là danh sách, mỗi mục dạng {"command": "npx", "args": ["-y", "ten-goi"]}.']
    da_khai = tep_mcp_da_khai()
    tep_cu = set()
    for i, lenh in enumerate(cu, 1):
        if (not isinstance(lenh, dict) or not _chu(lenh.get("command")) or not isinstance(lenh.get("args"), list)
                or not all(isinstance(x, str) for x in lenh["args"])):
            loi.append(f'`lenh_cu` mục thứ {i} sai dạng. Mỗi mục phải là {{"command": "...", "args": ["..."]}}, chép '
                       "đúng lệnh mặc định của một bản trước.")
            continue
        if lenh["command"] == nay["command"] and lenh["args"] == nay["args"]:
            loi.append(f"`lenh_cu` mục thứ {i} giống hệt lệnh hiện tại. `lenh_cu` chỉ ghi lệnh của các bản TRƯỚC, để "
                       "NAOTA chuyển kết nối cũ sang lệnh mới. Bỏ mục này.")
        tep = mcp_dong_goi.tep_tu_args(lenh["args"])
        if tep:
            tep_cu.add(tep)
            if tep not in da_khai:
                loi.append(f"`lenh_cu` mục thứ {i} trỏ tới mcp/{tep}, tệp không có trong mcp/nguon.json. Kiểm lại tên tệp.")
    tep_nay = mcp_dong_goi.tep_tu_args(khuon.get("args"))
    if tep_nay and tep_nay not in da_khai:
        loi.append(f"`args` trỏ tới mcp/{tep_nay}, tệp không có trong mcp/nguon.json. Dựng tệp bằng "
                   "`python tools/mcp_dong_goi.py <ten>` rồi dùng đúng tên nó in ra.")
    elif tep_nay:
        sot = [t for t in mcp_dong_goi.tep_cu_cung_ten(tep_nay) if t not in tep_cu]
        if sot:
            loi.append("`lenh_cu` chưa kể hết các tệp từng phát cho máy chủ này: thiếu " + ", ".join(sot) + ". Máy "
                       "khách đang dùng tệp cũ sẽ kẹt lại ở đó. Thêm cho mỗi tệp một mục giống lệnh hiện tại, chỉ "
                       "đổi tên tệp.")
    return loi


def loi_khuon(goi, tep):
    """Mọi lỗi của một tệp khuôn kết nối nằm trong thư mục gói `goi`."""
    goi, tep = Path(goi), Path(tep)
    khuon, hong = doc_khuon(tep)
    if hong:
        return [hong]
    return [*_ve_ho_so(khuon, tep), *_ve_bieu_tuong(khuon, goi), *_ve_dia_chi(khuon), *_ve_muc_mac_dinh(khuon),
            *_ve_hang_tool(khuon), *_ve_lenh(khuon)]

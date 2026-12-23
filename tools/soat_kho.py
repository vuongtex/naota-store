"""Soát những tệp thuộc về cả kho chứ không thuộc gói nào: plan-names.json và luật cấm dấu gạch dài.

plan-names.json: NAOTA lấy tên gói cước Claude, ChatGPT, Grok, Antigravity của khách từ tệp này. Mục nào sai dạng
thì NAOTA lặng lẽ bỏ qua, khách sẽ thấy một mã khó hiểu thay cho tên gói. Nên sai là phải báo ngay ở đây.
"""
import datetime
import json
import re
from pathlib import Path

GACH_DAI = "\u2014"     # máy đọc thành tiếng vấp ở ký tự này, nên chữ của kho không được có nó
HANG = ("claude", "codex", "grok", "agy")
_MA_GOI_CUOC = re.compile(r"[a-z0-9_]{1,64}")
_DAU_TRONG_TEN = " .+-"


def ten_goi_cuoc_hop_le(ten):
    """Cùng luật với plan_names.ten_hop_le của NAOTA: 1 tới 40 ký tự gồm chữ, số, dấu cách và . + -,
    mở đầu bằng chữ hoặc số, kết thúc bằng chữ, số hoặc dấu +."""
    return (isinstance(ten, str) and 0 < len(ten) <= 40 and ten[0].isalnum()
            and (ten[-1].isalnum() or (ten[-1] == "+" and len(ten) > 1))
            and all(c.isalnum() or c in _DAU_TRONG_TEN for c in ten))


def loi_ten_goi_cuoc(tep):
    """Mọi lỗi của plan-names.json."""
    try:
        d = json.loads(Path(tep).read_text(encoding="utf-8"))
    except OSError:
        return ["không mở được tệp. NAOTA cần tệp này để gọi đúng tên gói cước của khách."]
    except ValueError as e:
        return [f"không phải JSON hợp lệ ({e})."]
    if not isinstance(d, dict):
        return ['tệp phải là một đối tượng JSON có "format", "format_version", "updated", "providers".']
    loi = []
    if d.get("format") != "naota-plan-names":
        loi.append(f"`format` phải là `naota-plan-names`, đang là {json.dumps(d.get('format'), ensure_ascii=False)}.")
    if d.get("format_version") != 1 or isinstance(d.get("format_version"), bool):
        loi.append(f"`format_version` phải là số 1, đang là {json.dumps(d.get('format_version'), ensure_ascii=False)}.")
    try:
        ngay_dung = datetime.date.fromisoformat(d.get("updated")).isoformat() == d.get("updated")
    except (TypeError, ValueError):
        ngay_dung = False
    if not ngay_dung:
        loi.append(f"`updated` phải là ngày dạng NĂM-THÁNG-NGÀY, đang là {json.dumps(d.get('updated'), ensure_ascii=False)}.")
    hang = d.get("providers")
    if not isinstance(hang, dict):
        return loi + ['thiếu `providers`: bảng tên gói cước theo từng hãng, ví dụ {"claude": {"pro": "Pro"}}.']
    for ten_hang, bang in hang.items():
        if ten_hang not in HANG:
            loi.append(f"`providers` có hãng lạ `{ten_hang}`. NAOTA chỉ đọc: {', '.join(HANG)}.")
        elif not isinstance(bang, dict):
            loi.append(f"`providers.{ten_hang}` phải là bảng mã gói -> tên gói.")
        else:
            for ma, ten in bang.items():
                if not _MA_GOI_CUOC.fullmatch(ma):
                    loi.append(f"`providers.{ten_hang}` có mã `{ma}`. Mã chỉ gồm chữ thường, số và dấu _, dài tối đa 64.")
                if not ten_goi_cuoc_hop_le(ten):
                    loi.append(f"`providers.{ten_hang}.{ma}` có tên {json.dumps(ten, ensure_ascii=False)} mà NAOTA sẽ bỏ "
                               "qua. Tên dài 1 tới 40 ký tự, chỉ gồm chữ, số, dấu cách và . + -, mở đầu bằng chữ hoặc "
                               "số, kết thúc bằng chữ, số hoặc dấu +.")
    cho = d.get("pending", {})
    if not isinstance(cho, dict):
        loi.append("`pending` phải là bảng hãng -> các mã chưa chắc tên.")
        cho = {}
    for ten_hang, bang in cho.items():
        if not isinstance(bang, dict):
            loi.append(f"`pending.{ten_hang}` phải là bảng mã gói -> ghi chú.")
            continue
        for ma in bang:
            if isinstance(hang.get(ten_hang), dict) and ma in hang[ten_hang]:
                loi.append(f"mã `{ma}` của {ten_hang} vừa có tên trong `providers` vừa nằm trong `pending`. Đã chắc tên "
                           "thì bỏ khỏi `pending`, chưa chắc thì bỏ khỏi `providers`.")
    return loi


def tep_kho_tu_viet(kho):
    """Những tệp chữ do chính kho viết ra, không kể tệp trong gói. Chữ của tác giả khác trong gói thì để yên."""
    kho = Path(kho)
    ds = [kho / ten for ten in ("index.json", "README.md", "CONTRIBUTING.md", "plan-names.json", "mcp/nguon.json")]
    for mau in ("tools/*.py", "chinh-chu/*.json", "theo-goc/*.json", "theo-goc/dich/*.json"):
        ds += sorted(kho.glob(mau))
    return [t for t in ds if t.is_file()]


def co_gach_dai(tep):
    """Số dòng đầu tiên có dấu gạch dài, hoặc 0. Tệp không đọc được như UTF-8 thì coi như không có."""
    try:
        chu = Path(tep).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return 0
    vi_tri = chu.find(GACH_DAI)
    return chu.count("\n", 0, vi_tri) + 1 if vi_tri >= 0 else 0


def cau_gach_dai(dong):
    return (f"dòng {dong} có dấu gạch dài (U+2014). Máy đọc thành tiếng vấp ở dấu này. Thay bằng dấu gạch thường "
            "\"-\", dấu phẩy, hoặc viết lại câu.")

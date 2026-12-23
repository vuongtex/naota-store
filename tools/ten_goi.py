"""Mã gói (tên thư mục trong packs/) phải viết bằng tiếng Anh, vì khách ở nước khác cũng thấy mã này.

Cách nhận ra tiếng Việt không dấu: mỗi tiếng của tiếng Việt chỉ có một khuôn rất chặt là âm đầu + vần. Đa số từ
tiếng Anh không lọt khuôn đó (shop, plan, meter). Trong số tiếng lọt khuôn, tiếng nào mang nét mà tiếng
Anh gần như không có (kh-, ng-, -nh, vần uo, ao, oi...) hoặc là từ rất hay gặp khi nói chuyện bán hàng thì được tính
là "rõ ràng tiếng Việt". Mã gói bị chặn trong hai trường hợp:
- có từ hai tiếng "rõ ràng tiếng Việt" trở lên (noi-dung, van-don);
- có một tiếng thuộc bảng _DU_MOT: từ bán hàng rất quen mà tiếng Anh không có và không hãng nào lấy làm tên (khach, pheu).
Một tiếng lẻ ngoài bảng đó thì cho qua: thường là tên riêng của một hãng (nhanh, sapo, zalo) hoặc từ tiếng Anh tình cờ
giống.
"""
import re
from pathlib import Path

_AM_DAU = ("ngh", "ng", "nh", "kh", "gh", "gi", "ch", "ph", "th", "tr", "qu",
           "b", "c", "d", "g", "h", "k", "l", "m", "n", "p", "r", "s", "t", "v", "x", "")
# Âm chính còn nhận thêm âm cuối, và âm chính đã khép sẵn bằng một bán nguyên âm.
_VAN_MO = ("a", "e", "i", "o", "u", "y", "ie", "oa", "oe", "oo", "ua", "ue", "uo", "uy", "uye", "ye")
_VAN_KHEP = ("ai", "ao", "au", "ay", "eo", "eu", "ia", "iu", "oi", "ua", "ui", "uu", "uy", "oai", "oay", "uay",
             "uoi", "uou", "uya", "ieu", "yeu")
_AM_CUOI = ("", "c", "ch", "m", "n", "ng", "nh", "p", "t")

_DAU_RAT_VIET = {"kh", "ngh", "ng", "nh", "x"}
_VAN_RAT_VIET = {"uo", "ao", "au", "oi", "oai", "oay", "uay", "uoi", "uou", "uya", "uye", "ieu", "yeu", "uu", "iu", "eu"}
# Từ trông bình thường nhưng người bán hàng Việt dùng hằng ngày. Vài từ trùng tiếng Anh (ban, tin, don), nên một
# mình chúng không đủ để chặn.
_HAY_GAP = frozenset("ban hang don kho thue sach hoc viec gui nhac mua tro ly soc cham bai lam luu quang tin lich "
                     "ke toan quan tra thu chi lai von phi sua them dat giao dung dich ho hoach van".split())
# Một mình đã đủ để chặn. Chỉ gồm từ không phải tiếng Anh và không phải tên hãng.
_DU_MOT = frozenset("khach pheu dich doanh nghiep luong thue viec hoach chien".split())

_TACH = re.compile(r"[a-z]+")


def _xe_tieng(tu):
    """(âm đầu, âm chính, âm cuối) nếu `tu` là một tiếng Việt viết không dấu, không thì None."""
    for dau in _AM_DAU:
        if not tu.startswith(dau):
            continue
        van = tu[len(dau):]
        if van in _VAN_KHEP:
            return dau, van, ""
        for cuoi in sorted(_AM_CUOI, key=len, reverse=True):
            chinh = van[:len(van) - len(cuoi)] if cuoi else van
            if van.endswith(cuoi) and chinh in _VAN_MO:
                return dau, chinh, cuoi
    return None


def _rat_viet(tu, tieng):
    dau, chinh, cuoi = tieng
    return (tu in _HAY_GAP or dau in _DAU_RAT_VIET or (dau == "gi" and chinh) or cuoi == "nh"
            or chinh in _VAN_RAT_VIET or (chinh == "ie" and cuoi))


def tieng_viet_trong(ma):
    """Các từ trong mã gói trông như tiếng Việt không dấu. Rỗng khi mã không bị coi là tiếng Việt."""
    than = ma[len("naota."):] if ma.startswith("naota.") else ma
    lot = [(tu, _xe_tieng(tu)) for tu in _TACH.findall(than.lower())]
    ro = [tu for tu, tieng in lot if tieng and _rat_viet(tu, tieng)]
    return ro if len(ro) >= 2 or _DU_MOT.intersection(ro) else []


def kiem(path):
    """Lỗi về mã gói của thư mục gói `path` (hoặc của tệp naota-pack.yaml trong đó). Rỗng là ổn."""
    p = Path(path)
    ma = p.parent.name if p.suffix in (".yaml", ".yml") else p.name
    tu = tieng_viet_trong(ma)
    if not tu:
        return []
    return [f"mã gói `{ma}` có chữ tiếng Việt không dấu ({', '.join(tu)}). Khách nước ngoài cũng thấy mã này, nên "
            "hãy đặt bằng tiếng Anh, ví dụ `naota.customer-care` thay cho `naota.cham-soc-khach`. Tên riêng của hãng "
            "thì cứ giữ nguyên."]

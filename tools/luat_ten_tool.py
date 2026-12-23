"""Đoán việc một tool làm qua tên của nó: có đụng tới tiền không, có gây hại khó gỡ không.

Ai dùng: kiem-tra.py (chặn khuôn kết nối xếp tool sai hạng) và soi-ban-moi.py (soi tool thật của hãng mỗi ngày).
Cách gọi: khop(ten, TIEN) hoặc khop(ten, PHA). Hai bộ luật này chỉ để đưa lại cho khop, đừng đọc bên trong.

Tên được cắt thành từng từ: `payBill`, `pay_bill`, `PAY-BILL` đều là hai từ pay + bill.
Từ ngắn dễ lẫn (pay, run, drop, post, order) phải đứng riêng một từ mới tính, nên `payload` hay `runtime` không dính.
Từ dài khó lẫn (delete, publish, deploy) tính cả khi nằm trong từ khác, nên `unpublish` hay `deployment` vẫn dính.
Khi còn ngờ thì chặn: chặn nhầm chỉ tốn của người viết khuôn một dòng, bỏ sót thì khách mất tiền.

Muốn thêm từ: sửa các bảng dưới đây. Muốn tha một tên chỉ đọc: xem THA.
"""
import re

# ---------------------------------------------------------------- cắt tên thành từ

_THUONG_ROI_HOA = re.compile(r"([a-z0-9])([A-Z])")
_HOA_ROI_TU_MOI = re.compile(r"([A-Z])([A-Z][a-z])")
_TU = re.compile(r"[a-z]+|[0-9]+")


def tach_tu(ten):
    """`topUpBalance` -> ['top', 'up', 'balance']; `HTTPGet_v2` -> ['http', 'get', 'v', '2']."""
    chu = _THUONG_ROI_HOA.sub(r"\1 \2", ten)
    chu = _HOA_ROI_TU_MOI.sub(r"\1 \2", chu)
    return _TU.findall(chu.lower())


# ---------------------------------------------------------------- từ dùng chung

# Tên có một trong các từ này là tên đang hỏi, đang xem.
XEM = frozenset("get list search find read show view fetch count query lookup check retrieve describe".split())
# Có từ nối thì tên làm hai việc, việc sau có thể không còn là xem.
_NOI = frozenset("and or then plus".split())
# Có từ này thì tên đang đổi một thứ gì đó.
_DOI = frozenset("create make add new update edit set write change modify put patch save apply submit issue request "
                 "confirm approve cancel void close open start bulk batch upsert".split())

# Tên chỉ đọc được tha: đúng một động từ xem cộng đúng một thứ hay được tra trong việc bán hàng.
# Ví dụ get_order, list_invoices, search_posts. Thêm một chữ nữa (get_post_metrics) là hết được tha.
_XEM_GON = ("get", "list", "search", "find", "read", "show", "view", "fetch", "count")
_THU_HAY_TRA = ("order", "invoice", "payment", "refund", "post", "deployment")
THA = frozenset(f"{xem}_{thu}{so_nhieu}" for xem in _XEM_GON for thu in _THU_HAY_TRA for so_nhieu in ("", "s"))


def _chi_xem(tu):
    co = set(tu)
    return bool(co & XEM) and not co & _NOI and not co & _DOI


def _bo_duoi(tu):
    """Các dạng gốc có thể có của một từ đã chia: charges -> charge, renewed -> renew, subscribing -> subscribe."""
    ra = set()
    for duoi in ("s", "es", "d", "ed", "ing"):
        if tu.endswith(duoi) and len(tu) > len(duoi) + 1:
            than = tu[:-len(duoi)]
            ra.update((than, than + "e"))
            if len(than) > 2 and than[-1] == than[-2]:     # topped -> top
                ra.add(than[:-1])
    return ra


def _co_cum(tu, cac_cum):
    return any(tuple(tu[i:i + len(cum)]) == cum for cum in cac_cum for i in range(len(tu) - len(cum) + 1))


class _Luat:
    """Một bộ luật. Lớp con trả lời câu hỏi `dinh(tu)` cho danh sách từ của một tên."""

    def dinh(self, tu):
        raise NotImplementedError


# ---------------------------------------------------------------- tiền

class _LuatTien(_Luat):
    # Việc làm tiền đi khỏi túi hoặc ràng buộc phải trả: luôn chặn.
    viec = frozenset("pay pays buy buys purchase checkout charge recharge subscribe unsubscribe resubscribe renew "
                     "withdraw donate redeem topup tip".split())
    # Cụm hai từ liền nhau. Phần tiếng Việt không dấu dành cho MCP do người Việt viết.
    cum = (("top", "up"), ("check", "out"), ("cash", "out"), ("nap", "tien"), ("nap", "vi"), ("nap", "the"), ("rut", "tien"),
           ("chuyen", "tien"), ("chuyen", "khoan"), ("thanh", "toan"), ("hoan", "tien"), ("tra", "tien"),
           ("mua", "hang"), ("dat", "coc"), ("gia", "han"))
    # Thứ thuộc về tiền. Xem thì không sao (list_payouts), còn lại thì chặn (create_payout).
    thu = frozenset("payment payout refund invoice bill billing deposit withdrawal transfer renewal donation "
                    "fund funds money".split())
    # Gốc từ dài: nằm trong từ nào cũng là chuyện tiền, kể cả tên viết liền (createinvoice, makepayment).
    goc = ("payment", "invoice", "refund", "purchas", "payout", "withdraw", "deposit", "billing", "donat", "redeem",
           "checkout", "topup")
    # Từ viết liền có "pay" ở cuối: autopay, prepay, repay.
    duoi = ("pay",)
    # Viết liền sau một động từ: createcharge, createtransfer, renewsubscription.
    lien = tuple(re.compile(rf"\w+{chu}s?$") for chu in ("charge", "transfer", "subscription"))
    # Lên gói hay xuống gói chỉ là chuyện tiền khi đi cùng một thứ đang trả tiền theo kỳ.
    doi_goi = frozenset("upgrade downgrade".split())
    goi = frozenset("plan plans subscription subscriptions tier package membership account seat seats".split())
    # Gói thuê bao: chỉ chặn khi tên nói rõ là tạo, đổi hay huỷ. `manage_notification_subscription` không phải tiền.
    thue_bao = frozenset("subscription subscriptions membership memberships".split())
    doi_thue_bao = frozenset("create start new add cancel update change pause resume delete remove".split())

    def dinh(self, tu):
        co = set(tu)
        if co & self.viec or _co_cum(tu, self.cum):
            return True
        if co & self.doi_goi and co & self.goi:
            return True
        if co & self.thue_bao and co & self.doi_thue_bao:
            return True
        return self._nhac_toi_tien(tu) and not _chi_xem(tu)

    def _nhac_toi_tien(self, tu):
        """Tên có nói tới tiền mà chưa chắc là tiêu tiền: thứ thuộc về tiền, động từ tiền đã chia đuôi
        (charges, renewed, subscribing), hoặc gốc từ tiền nằm lẫn trong một từ viết liền."""
        for mot_tu in tu:
            if mot_tu in self.thu or _bo_duoi(mot_tu) & (self.viec | self.thu):
                return True
            if any(goc in mot_tu for goc in self.goc) or (len(mot_tu) > 3 and mot_tu.endswith(self.duoi)):
                return True
            if any(mau.fullmatch(mot_tu) for mau in self.lien):
                return True
        return False


# ---------------------------------------------------------------- gây hại

class _LuatPha(_Luat):
    # Gốc từ dài, nằm trong từ nào cũng tính: mất dữ liệu, bật tắt thứ đang chạy thật, nói thay chủ.
    goc = ("delet", "remov", "erase", "purge", "destroy", "truncat",
           "trigger", "deploy", "migrate", "execute", "restart", "reboot", "reset", "restore", "rotate", "revoke",
           "cancel", "terminat", "shutdown",
           "send", "publish", "broadcast", "fulfil")
    # Từ ngắn: phải đứng riêng và ở dạng ra lệnh. `runs`, `drops` là danh sách để xem nên không tính.
    rieng = frozenset("run rerun exec drop wipe trash kill post tweet order xoa".split())
    # Số nhiều của hai thứ chạm tới khách: chỉ tính khi tên còn nói là đang đổi chúng (create_orders).
    nhieu = frozenset("orders posts".split())
    cum = (("go", "live"), ("huy", "don"), ("gui", "tin"), ("dang", "bai"))

    def dinh(self, tu):
        co = set(tu)
        if co & self.rieng or _co_cum(tu, self.cum):
            return True
        if co & self.nhieu and co & _DOI:
            return True
        return any(goc in mot_tu for mot_tu in tu for goc in self.goc)


TIEN = _LuatTien()
PHA = _LuatPha()


def khop(ten, luat):
    """True khi tên tool `ten` dính bộ luật `luat` (TIEN hoặc PHA).

    Chữ có `*` hoặc `?` là mẫu chứ không phải tên, nên trả False. Thứ không phải chữ cũng trả False.
    """
    if not isinstance(ten, str) or not isinstance(luat, _Luat) or "*" in ten or "?" in ten:
        return False
    tu = tach_tu(ten)
    if not tu or "_".join(tu) in THA:
        return False
    return luat.dinh(tu)


_khop = khop  # tên cũ, vài nơi còn gọi

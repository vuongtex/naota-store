"""Customer book tools: questions about the people in Naota's inbox.

The inbox belongs to the core module `conversations`; this plugin only calls its public functions.
The only things it ever writes are one customer's tags and note, and a new CSV inside the open brain.
"""

from __future__ import annotations

import asyncio
import csv
import inspect
import io
import json
import math
import re
import time
from datetime import datetime
from pathlib import Path

CAN_APP = '1.1.0'
CAN_CO = (
    'danh_sach_khach', 'khach', 'hoi_thoai_cua_khach', 'danh_sach', 'chi_tiet', 'tin_nhan',
    'tim_tin', 'cho_tra_loi', 'thong_ke', 'thong_ke_khach', 'dat_tag_khach', 'dat_ghi_chu_khach',
)  # fmt: skip
MOT_TRANG = 40_000  # characters in one answer; more would crowd out the model's own context
CHUA_CHO = 500  # kept free for the remarks added after the rows
ID_LON_NHAT = 2**63 - 1  # what the store's integer column can hold

# How many rows come back when nobody says: what fills a quarter of the page, by the usual size of one
# row. The model can then hold a few answers side by side.
CUOC_MAC_DINH = MOT_TRANG // 4 // 400
KHACH_MAC_DINH = MOT_TRANG // 4 // 250
TIN_MAC_DINH = MOT_TRANG // 4 // 200

_BANG: list[dict] = []


class NoiLai(Exception):
    """The request cannot be served as asked; the text tells the reader what to change."""


# ---- reading the request -------------------------------------------------------------------


def _thanh_so(v):
    """`v` as a finite number, or None."""
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, int):
        return v
    try:
        n = float(str(v).strip().replace(',', '.'))
    except ValueError:
        return None
    return n if math.isfinite(n) else None


class Phieu:
    """Tool arguments as models really send them: numbers as text, lists as text, 0 or "" for unused."""

    def __init__(self, args):
        self.o = args if isinstance(args, dict) else {}

    def chu(self, ten: str) -> str:
        v = self.o.get(ten)
        return '' if v is None else str(v).strip()

    def kenh(self) -> str:
        return self.chu('kenh').lower()

    def co(self, ten: str) -> bool:
        return self.chu(ten).lower() in ('true', '1', 'yes', 'có')

    def so_dong(self, ten: str, thuong: int, nhieu: int, it: int = 1) -> int:
        n = _thanh_so(self.o.get(ten))
        return thuong if n is None else int(max(it, min(n, nhieu)))

    def ma(self, ten: str) -> int | None:
        """A record id, or None when left out."""
        v = self.o.get(ten)
        if v in (None, '', 0, '0'):
            return None
        chu = str(v).strip()
        if chu.isascii() and chu.isdigit() and len(chu) < 20:
            n = int(chu)  # not through float, which would round a long id
        else:
            n = _thanh_so(v)
        if n is None or n != int(n) or not 0 < n <= ID_LON_NHAT:
            raise NoiLai(f'{ten} phải là mã số lấy từ kết quả tra trước đó, không phải "{chu[:40]}".')
        return int(n)

    def gio(self, ten: str, thuong: float) -> float:
        if self.chu(ten) == '':
            return thuong
        n = _thanh_so(self.o[ten])
        if n is None or n > 1_000_000:
            raise NoiLai(f'{ten} là số giờ, ví dụ 3 hoặc 0.5. Chưa hiểu "{self.chu(ten)[:40]}".')
        return float(max(0, n))

    def nhan(self, ten: str) -> list[str] | None:
        """Labels in order, without repeats. None when left out. [] only for a list that really is
        empty: "" or [""] is a model filling in a blank, and must not wipe a customer's labels."""
        v = self.o.get(ten)
        if v is None:
            return None
        if isinstance(v, str):
            v = self._tach(v)
        if not isinstance(v, (list, tuple)) or any(isinstance(x, (dict, list)) for x in v):
            raise NoiLai(f'{ten} phải là danh sách nhãn, ví dụ ["chờ báo giá"].')
        sach = (' '.join(str('' if x is None else x).split())[:40].strip() for x in v)
        ra = list(dict.fromkeys(x for x in sach if x))
        return ra if ra or not v else None

    @staticmethod
    def _tach(v: str):
        if v.lstrip().startswith('['):
            try:
                return json.loads(v)
            except ValueError:
                pass
        return v.split(',')


# ---- building the answer -------------------------------------------------------------------


def _json(vat) -> str:
    return json.dumps(vat, ensure_ascii=False, default=str)


class Trang:
    """One answer with a character budget. A row asks for room before it goes in, so the finished
    text is always whole JSON and never needs cutting."""

    def __init__(self, khung: dict):
        self.khung = khung
        self.con = MOT_TRANG - CHUA_CHO - len(_json(khung))
        self.bi_bot = False

    def nhan(self, vat, chua: int = 0) -> bool:
        """True, with the room taken, when `vat` fits and still leaves `chua` characters."""
        can = len(_json(vat)) + 2
        if can > self.con - chua:
            self.bi_bot = True
            return False
        self.con -= can
        return True

    def dong(self, khoa: str, cac_dong, dem: str) -> Trang:
        vao = self.khung[khoa] = []
        for d in cac_dong:
            if not self.nhan(d):
                break
            vao.append(d)
        self.khung[dem] = len(vao)
        return self

    def tin(self, cac_cuoc: list[tuple[list, list]]) -> None:
        """Fill several chats at once from (all messages oldest first, list to fill) pairs. Each
        round gives every chat its next newest message, so none is left with old ones only."""
        dang = [(nguon[::-1], dich) for nguon, dich in cac_cuoc]
        vong = 0
        while dang:
            con_tiep = []
            for nguon, dich in dang:
                if vong >= len(nguon):
                    continue
                m = nguon[vong]
                if vong == 0 and len(_json(m)) + 2 > self.con:
                    m = {**m, 'text': m['text'][:1000] + ' [...]'}
                    self.bi_bot = True
                if self.nhan(m):
                    dich.insert(0, m)
                    con_tiep.append((nguon, dich))
            dang, vong = con_tiep, vong + 1

    def in_ra(self, con_nua: bool = False) -> str:
        if con_nua:
            self.khung['con_nua'] = True
        if self.bi_bot:
            self.khung['rut_gon'] = (
                'Câu trả lời dài quá nên đã bỏ bớt, chỉ giữ phần nên đọc trước. '
                'Hẹp bộ lọc lại để xem phần thiếu.'
            )
        return _json(self.khung)


def _luc(ts) -> str:
    """A stored time on the owner's clock (the server often runs on another one)."""
    import localefmt

    try:
        return datetime.fromtimestamp(float(ts), localefmt.tz()).strftime('%Y-%m-%d %H:%M') if ts else ''
    except (TypeError, ValueError, OverflowError, OSError):
        return ''


def _the_khach(k: dict) -> dict:
    return {
        'id': k.get('id'),
        'ten': k.get('name') or '(khách chưa để tên)',
        'kenh': k.get('channel_label') or k.get('channel') or '',
        'tai_khoan': k.get('account_name') or '',
        'id_tren_kenh': str(k.get('external_user_id') or ''),
        'tags': [str(t) for t in k.get('tags') or []],
        'ghi_chu': k.get('note') or '',
        'so_tin': int(k.get('so_tin') or 0),
        'lan_dau': _luc(k.get('first_seen_at')),
        'lan_cuoi': _luc(k.get('last_seen_at')),
    }


def _the_tin(m: dict) -> dict:
    the = {
        'id': m.get('id'),
        'ai': m.get('sender_type') or '',
        'ten': m.get('sender_name') or '',
        'luc': _luc(m.get('created_at')),
        'loai': m.get('message_type') or '',
        'text': m.get('text') or '',
    }
    kem = m.get('metadata') if isinstance(m.get('metadata'), dict) else {}
    dinh = kem.get('attachment') if isinstance(kem.get('attachment'), dict) else {}
    for khoa, v in (('file', kem.get('file')), ('url', dinh.get('url'))):
        if v and isinstance(v, str):
            the[khoa] = v
    return the


class So:
    """The customer book of this Naota, read through the core."""

    def __init__(self, kho):
        self.kho = kho
        self._nhan: dict = {}

    def nguoi(self, p: Phieu, mot_lan: int = 1000):
        """Customers matching the usual filters, most recently active first, however many."""
        tag = ' '.join(p.chu('tag').split())
        loc = {'channel': p.kenh(), 'q': p.chu('q'), 'days': p.so_dong('ngay', 0, 36_500, 0)}
        if not set('"\\') & set(tag):  # the store compares encoded text, where these two look different
            loc['tag'] = tag
        gap: set = set()
        for vi_tri in range(0, 10**9, mot_lan):
            trang = self.kho.danh_sach_khach(**loc, limit=mot_lan, offset=vi_tri)
            moi = [k for k in trang if k['id'] not in gap]
            gap.update(k['id'] for k in moi)
            # The store's match treats % and _ as wildcards, so a label is compared again here.
            yield from (k for k in moi if not tag or tag.casefold() in (str(t).casefold() for t in k['tags']))
            if len(trang) < mot_lan or not moi:
                return

    def cuoc(self, **loc):
        """Conversations in the store's own order: pinned ones, then the most recently active."""
        gap: set = set()
        for vi_tri in range(0, 10**9, 200):
            trang = self.kho.danh_sach(**loc, limit=200, offset=vi_tri)
            moi = [c for c in trang if c['id'] not in gap]
            gap.update(c['id'] for c in moi)
            yield from moi
            if len(trang) < 200 or not moi:
                return

    def cuoc_moi_nhat(self, so_cuoc: int, **loc) -> list[dict]:
        """The newest-active `so_cuoc`. Pinned chats come first in the store whatever their age, so
        reading goes on until enough unpinned ones are in hand."""
        lay, thuong = [], 0
        for c in self.cuoc(**loc):
            lay.append(c)
            thuong += not c.get('pinned')
            if thuong >= so_cuoc:
                break
        lay.sort(key=lambda c: (c.get('last_message_at') or c.get('updated_at') or 0, c['id']), reverse=True)
        return lay[:so_cuoc]

    def so_nguoi_cho(self, kenh: str, bot_id: str) -> int:
        """Open chats where the customer spoke last. The core's own figure ignores the channel."""
        loc = {'channel': kenh, 'bot_id': bot_id}
        if 'last_by' in inspect.signature(self.kho.danh_sach).parameters:  # newer cores only
            loc['last_by'] = 'customer'
        return sum(
            c.get('last_sender_type') == 'customer' and c.get('mode') != 'closed' for c in self.cuoc(**loc)
        )

    def nhan_khach(self, c: dict) -> list:
        """CRM labels of the customer a chat is linked to. List rows carry inbox tags instead. Asked
        through the chat, since asking for the customer recounts every message they wrote."""
        k = c.get('customer_id')
        if not k:
            return []
        if k not in self._nhan:
            ro = c if 'customer_tags' in c else self.kho.chi_tiet(c['id']) or {}
            self._nhan[k] = list(ro.get('customer_tags') or [])
        return self._nhan[k]

    def the_cuoc(self, c: dict) -> dict:
        return {
            'id': c['id'],
            'ten': c.get('title') or c.get('customer_name') or str(c.get('external_chat_id') or ''),
            'kenh': c.get('channel_label') or c.get('channel') or '',
            'bot_id': c.get('bot_id') or '',
            'loai': 'nhóm' if c.get('chat_type') == 'group' else 'riêng',
            'che_do': c.get('mode') or '',
            'khach_id': c.get('customer_id'),
            'tin_cuoi': c.get('last_message') or '',
            'nguoi_noi_cuoi': c.get('last_sender_type') or '',
            'luc': _luc(c.get('last_message_at')),
            'chua_doc': int(c.get('unread_count') or 0),
            'so_tin': int(c.get('message_count') or 0),
            'tags': self.nhan_khach(c),
        }

    def phai_co_khach(self, ma: int) -> dict:
        k = self.kho.khach(ma)
        if not k:
            raise NoiLai(f'không có khách nào mang mã {ma}. Tra lại bằng crm_khach_hang.')
        return k


# ---- the tools -----------------------------------------------------------------------------


def cong_cu(ten: str, bieu_tuong: str, mo_ta: str, muc: str = 'readonly', can=(), **o):
    """Put the function below in the list handed to Naota. `o` maps argument -> (type, meaning)."""

    def ghi(ham):
        cac_o = {}
        for khoa, (kieu, nghia) in o.items():
            cac_o[khoa] = {'type': kieu, 'description': nghia}
            if kieu == 'array':
                cac_o[khoa]['items'] = {'type': 'string'}
        khuon = {'type': 'object', 'properties': cac_o, 'required': list(can)}
        khai = {'name': ten, 'emoji': bieu_tuong, 'description': mo_ta, 'min_mode': muc, 'schema': khuon}
        _BANG.append({'ham': ham, 'khai': khai})
        return ham

    return ghi


_O_KENH = (
    'string',
    'Mã kênh, ví dụ telegram, zalo (Zalo Bot), zalo_personal, zalo_oa, messenger, whatsapp. '
    'Bỏ trống: mọi kênh.',
)
_O_TAG = ('string', 'Chỉ lấy khách có đúng nhãn này.')
_O_TIM_KHACH = ('string', 'Một phần tên, mã khách trên kênh, hoặc chữ trong ghi chú.')
_O_HOAT_DONG = ('integer', 'Chỉ lấy khách còn nhắn trong ngần này ngày gần đây.')


@cong_cu(
    'crm_cho_tra_loi',
    '🙋',
    'Tìm các cuộc chat mà khách nhắn sau cùng và shop chưa đáp, người đợi lâu nhất đứng trên. '
    'Dùng khi chủ hỏi ai đang chờ, còn sót ai.',
    gio=(
        'number',
        'Khách đã đợi ít nhất mấy giờ. Mặc định 2, có thể ghi 0.5. Ghi 0 để lấy cả người vừa nhắn.',
    ),
    limit=('integer', f'Lấy nhiều nhất bao nhiêu cuộc, từ 1 đến 200. Mặc định {CUOC_MAC_DINH}.'),
)
def dang_cho(p: Phieu, so: So, ctx) -> str:
    gio, muon = p.gio('gio', 2.0), p.so_dong('limit', CUOC_MAC_DINH, 200)
    bay_gio = time.time()
    cuoc = so.kho.cho_tra_loi(hours=gio, limit=muon + 1)
    luu_y = (
        'Riêng Zalo cá nhân: chủ trả lời trên điện thoại thì hộp thư có thể không ghi lại. '
        'Với kênh này, số giờ đợi chỉ tính theo những tin hộp thư có.'
    )
    trang = Trang({'nguong_gio': gio, 'so_hoi_thoai': 0, 'luu_y': luu_y})
    dong = (
        {**so.the_cuoc(c), 'cho_da_gio': round(max(0.0, bay_gio - float(c['last_message_at'])) / 3600, 1)}
        for c in cuoc[:muon]
    )
    trang.dong('hoi_thoai', dong, 'so_hoi_thoai')
    return trang.in_ra(len(cuoc) > min(muon, 199))  # the core stops at 200, so a full 200 may hide more


@cong_cu(
    'crm_ho_so_khach',
    '🗂️',
    'Người này là ai, với shop đã qua những chuyện gì? Công cụ này gom một người về một chỗ, dù họ nhắn '
    'riêng hay nhắn trong nhóm. Nó cần đúng một người: có khach_id là chắc nhất. Chỉ có tên (q) mà trúng '
    'vài người thì nó không chọn thay chủ.',
    khach_id=('integer', 'Mã khách lấy từ công cụ crm_ khác.'),
    q=('string', 'Tên hoặc mã khách trên kênh, dùng khi chưa có khach_id.'),
    so_tin=('integer', 'Mỗi cuộc chat lấy mấy tin mới nhất, từ 1 đến 200. Mặc định 30.'),
)
def ho_so(p: Phieu, so: So, ctx) -> str:
    ma, q = p.ma('khach_id'), p.chu('q')
    if ma:
        k = so.phai_co_khach(ma)
    elif q:
        khop = []
        for k in so.nguoi(Phieu({'q': q}), 50):
            khop.append(k)
            if len(khop) > 20:
                break
        if not khop:
            return (
                f'Chưa thấy khách nào khớp "{q[:80]}". '
                'Thử một phần tên, hoặc viết hoa đúng như tên trên kênh chat.'
            )
        if len(khop) > 1:
            goi_y = (
                'Tên này chưa đủ để biết là ai. Kênh và ngày nhắn cuối thường giúp chủ nhận ra; '
                'có id rồi thì mở hồ sơ.'
            )
            trang = Trang({'nhieu_ket_qua': True, 'goi_y': goi_y, 'so_khach': 0})
            trang.dong('khach', map(_the_khach, khop[:20]), 'so_khach')
            return trang.in_ra(len(khop) > 20)
        k = khop[0]
    else:
        raise NoiLai('cần khach_id, hoặc q là tên khách.')
    moi_cuoc = p.so_dong('so_tin', 30, 200)
    trang = Trang({'khach': _the_khach(k), 'hoi_thoai': []})
    can_tin = []
    for c in so.kho.hoi_thoai_cua_khach(k['id']):
        the = {**so.the_cuoc(c), 'tin_gan_nhat': []}
        # Somebody may sit in very many groups: a third of the page stays for what was said.
        if not trang.nhan(the, chua=MOT_TRANG // 3):
            break
        trang.khung['hoi_thoai'].append(the)
        tin = [_the_tin(m) for m in so.kho.tin_nhan(c['id'], limit=moi_cuoc)]
        can_tin.append((tin, the['tin_gan_nhat']))
    trang.tin(can_tin)
    return trang.in_ra()


@cong_cu(
    'crm_hoi_thoai',
    '📬',
    'Xem hộp thư khách. Có hoi_thoai_id thì đọc tin của đúng cuộc đó, tin cũ đứng trước. '
    'Không có thì liệt kê các cuộc, cuộc vừa có tin mới đứng trên. Đọc ở đây không làm mất dấu chưa đọc.',
    hoi_thoai_id=('integer', 'Mã cuộc chat muốn đọc.'),
    kenh=_O_KENH,
    bot_id=('string', 'Chỉ lấy các cuộc do bot này phụ trách.'),
    chua_doc=('boolean', 'true: chỉ các cuộc còn tin chủ chưa đọc.'),
    q=('string', 'Tìm theo tên khách, tên nhóm hoặc tin cuối. Tìm trong mọi tin thì dùng crm_tim_tin.'),
    limit=(
        'integer',
        f'Số cuộc (mặc định {CUOC_MAC_DINH}, tối đa 200), hoặc số tin mới nhất khi đọc một cuộc '
        f'(mặc định {TIN_MAC_DINH}, tối đa 500).',
    ),
)
def hoi_thoai(p: Phieu, so: So, ctx) -> str:
    ma = p.ma('hoi_thoai_id')
    if ma:
        c = so.kho.chi_tiet(ma)
        if not c:
            raise NoiLai(
                f'không có cuộc chat nào mang mã {ma}. Gọi lại không kèm hoi_thoai_id để xem danh sách.'
            )
        muon = p.so_dong('limit', TIN_MAC_DINH, 500)
        tin = [_the_tin(m) for m in so.kho.tin_nhan(ma, limit=muon)]
        trang = Trang({'hoi_thoai': so.the_cuoc(c), 'tin': []})
        trang.tin([(tin, trang.khung['tin'])])
        return trang.in_ra(len(tin) == muon and int(c.get('message_count') or 0) > muon)
    muon = p.so_dong('limit', CUOC_MAC_DINH, 200)
    loc = {'channel': p.kenh(), 'bot_id': p.chu('bot_id'), 'q': p.chu('q')}
    if p.co('chua_doc'):
        loc['status'] = 'unread'
    cuoc = so.cuoc_moi_nhat(muon + 1, **loc)
    trang = Trang({'so_hoi_thoai': 0})
    trang.dong('hoi_thoai', map(so.the_cuoc, cuoc[:muon]), 'so_hoi_thoai')
    return trang.in_ra(len(cuoc) > muon)


@cong_cu(
    'crm_khach_hang',
    '👥',
    'Những ai có chung một điều, ví dụ cùng nhãn "chờ báo giá", hay còn nhắn trong tháng này? '
    'Kết quả là người, không phải lời họ nói; cần lời thì lấy id ở đây rồi mở crm_ho_so_khach. '
    'Ai nhắn gần đây nhất nằm trước.',
    kenh=_O_KENH,
    tag=_O_TAG,
    q=_O_TIM_KHACH,
    ngay=_O_HOAT_DONG,
    limit=('integer', f'Lấy nhiều nhất bao nhiêu khách, từ 1 đến 500. Mặc định {KHACH_MAC_DINH}.'),
)
def so_khach(p: Phieu, so: So, ctx) -> str:
    muon = p.so_dong('limit', KHACH_MAC_DINH, 500)
    lay = []
    for k in so.nguoi(p, muon + 1):
        lay.append(k)
        if len(lay) > muon:
            break
    trang = Trang({'so_khach': 0}).dong('khach', map(_the_khach, lay[:muon]), 'so_khach')
    return trang.in_ra(len(lay) > muon)


@cong_cu(
    'crm_thong_ke',
    '🧮',
    'Đếm nhanh: bao nhiêu cuộc chat, bao nhiêu khách, khách mới từng ngày, mỗi nhãn mấy khách, '
    'còn mấy cuộc đang chờ đáp. Đây là số về tin nhắn, không phải đơn hàng hay doanh thu.',
    ngay=('integer', 'Đếm khách mới trong mấy ngày gần đây, từ 1 đến 365. Mặc định 7.'),
    kenh=_O_KENH,
    bot_id=('string', 'Chỉ đếm cuộc chat của bot này. Số khách và nhãn vẫn đếm theo kênh.'),
)
def thong_ke(p: Phieu, so: So, ctx) -> str:
    kenh, bot = p.kenh(), p.chu('bot_id')
    khach = so.kho.thong_ke_khach(days=p.so_dong('ngay', 7, 365), channel=kenh)
    trang = Trang(
        {
            'hoi_thoai': so.kho.thong_ke(bot_id=bot, channel=kenh),
            'cho_tra_loi': so.so_nguoi_cho(kenh, bot),
            'khach': khach['khach'],
            'so_ngay': khach['so_ngay'],
            'khach_moi_theo_ngay': khach['khach_moi_theo_ngay'],
            'tag': {},
        }
    )
    for nhan, so_nguoi in khach['theo_tag'].items():  # most used first
        if not trang.nhan({nhan: so_nguoi}):
            break
        trang.khung['tag'][nhan] = so_nguoi
    return trang.in_ra()


@cong_cu(
    'crm_tim_tin',
    '🔦',
    'Nhớ một câu mà quên ai nói, nói hôm nào? Đưa vài chữ của câu đó. Chỉ công cụ này soi vào từng tin, '
    'kể cả lời của shop; ô q của crm_hoi_thoai chỉ so tên và tin cuối. Có hoi_thoai_id đi kèm để mở đọc '
    'trọn đoạn. Câu mới nói nằm trước.',
    can=('q',),
    q=('string', 'Chữ cần tìm. Ngắn và đúng dấu thì dễ thấy hơn.'),
    kenh=_O_KENH,
    limit=('integer', f'Lấy nhiều nhất bao nhiêu tin, từ 1 đến 500. Mặc định {TIN_MAC_DINH}.'),
)
def tim_tin(p: Phieu, so: So, ctx) -> str:
    q, muon = p.chu('q'), p.so_dong('limit', TIN_MAC_DINH, 500)
    if not q:
        raise NoiLai('q đang trống, cần chữ để tìm.')
    thay = so.kho.tim_tin(q, channel=p.kenh(), limit=muon + 1)
    dong = (
        {
            'hoi_thoai_id': m['conversation_id'],
            'khach': m.get('customer_name') or m.get('title') or str(m.get('external_chat_id') or ''),
            'kenh': m.get('channel') or '',
            'ai': m.get('sender_type') or '',
            'nguoi_viet': m.get('sender_name') or '',  # in a group this is often not `khach`
            'luc': _luc(m.get('created_at')),
            'text': m.get('text') or '',
        }
        for m in thay[:muon]
    )
    trang = Trang({'so_tin': 0}).dong('tin', dong, 'so_tin')
    return trang.in_ra(len(thay) > min(muon, 499))  # the core stops at 500


@cong_cu(
    'crm_gan_tag',
    '📌',
    'Sửa nhãn và ghi chú của một khách. them để thêm nhãn, bo để gỡ nhãn; muốn thay cả bộ nhãn mới dùng '
    'tags. ghi_chu THAY HẲN ghi chú cũ, mà ghi chú cũ có thể là điều bot đã học về khách: đọc bằng '
    'crm_ho_so_khach trước và chép lại phần còn đúng. Ô nào không đổi thì đừng gửi.',
    muc='safe',
    can=('khach_id',),
    khach_id=('integer', 'Mã khách cần sửa.'),
    them=('array', 'Nhãn thêm vào.'),
    bo=('array', 'Nhãn gỡ ra.'),
    tags=('array', 'Bộ nhãn mới, thay toàn bộ nhãn cũ. Chỉ danh sách rỗng [] mới xoá sạch nhãn.'),
    ghi_chu=('string', 'Ghi chú mới, thay hẳn ghi chú cũ. Gửi chữ rỗng là xoá ghi chú.'),
)
def gan_nhan(p: Phieu, so: So, ctx) -> str:
    ma = p.ma('khach_id')
    if not ma:
        raise NoiLai('thiếu khach_id của khách cần sửa.')
    tron_bo, them, bo = p.nhan('tags'), p.nhan('them'), p.nhan('bo')
    ghi_chu = p.o.get('ghi_chu')
    cu = so.phai_co_khach(ma)  # everything is read and checked before the first write
    nhac = []
    if (tron_bo, them, bo) != (None, None, None):
        nen = cu['tags'] if tron_bo is None else tron_bo
        dich = [t for t in dict.fromkeys([*nen, *(them or [])]) if t not in (bo or [])]
        da_luu = so.kho.dat_tag_khach(ma, dich)
        if da_luu is None:
            raise NoiLai(f'khách {ma} vừa bị xoá khỏi sổ, chưa ghi được gì.')
        if len(da_luu) < len(dich):
            nhac.append(f'Mỗi khách chỉ giữ được {len(da_luu)} nhãn, các nhãn sau đó chưa vào sổ.')
    if ghi_chu is not None:
        ghi_chu = str(ghi_chu).strip()
        if not so.kho.dat_ghi_chu_khach(ma, ghi_chu):
            raise NoiLai(f'chưa ghi được ghi chú cho khách {ma}.')
    sau = _the_khach(so.phai_co_khach(ma))
    if ghi_chu and len(sau['ghi_chu']) < len(ghi_chu):
        nhac.append(f'Ghi chú dài quá nên chỉ giữ {len(sau["ghi_chu"])} ký tự đầu.')
    return _json({'ok': True, 'khach': sau, **({'luu_y': ' '.join(nhac)} if nhac else {})})


# ---- the Excel file ------------------------------------------------------------------------

# Everything in the file was typed by strangers. A cell opening with one of these is run as a formula
# (the full-width twins count in East Asian Excel): https://owasp.org/www-community/attacks/CSV_Injection
_KY_TU_LENH = '=+\\-@＝＋－＠'
_DAU_O = re.compile(rf'^(?=[\t\n]|\s*[{_KY_TU_LENH}])')
# Excel on many Vietnamese machines splits at ";" and then does not honour our quotes, so the text
# after a semicolon or a line break may become the start of a cell as well. Quotes standing there are
# eaten by that reading, hence they do not count as a first character.
_GIUA_O = re.compile(rf'([;\n][\s"]*)(?=[{_KY_TU_LENH}])')
_SO_DIEN_THOAI = re.compile(r'\+[0-9]{6,15}')  # a plain number can run nothing, and owners copy it


def _o_excel(v):
    if not isinstance(v, str) or _SO_DIEN_THOAI.fullmatch(v):
        return v
    v = v.replace('\x00', '').replace('\r\n', '\n').replace('\r', '\n')
    return _DAU_O.sub("'", _GIUA_O.sub(r"\1'", v))


def _tep_moi(thu_muc: Path, goc: str, noi_dung: bytes) -> str:
    """Write under a name nobody has used and return it; an earlier export is never touched."""
    for lan in range(1, 1000):
        ten = f'{goc}.csv' if lan == 1 else f'{goc}-{lan}.csv'
        try:
            with open(thu_muc / ten, 'xb') as f:
                f.write(noi_dung)
        except FileExistsError:
            continue
        return ten
    raise NoiLai('trong thư mục exports đã có quá nhiều file cùng giờ này.')


@cong_cu(
    'crm_xuat_csv',
    '💾',
    'Chủ muốn mang danh sách khách ra khỏi Naota để in, để tự lọc hay để giao việc? Câu trả lời của '
    'crm_khach_hang phải vừa khung chat nên có lúc thiếu người; file này thì đủ hết. Mở bằng Excel, nằm '
    'trong brain đang mở, và không đè lên file đã lưu trước đó.',
    muc='safe',
    kenh=_O_KENH,
    tag=_O_TAG,
    q=_O_TIM_KHACH,
    ngay=_O_HOAT_DONG,
)
def ra_excel(p: Phieu, so: So, ctx) -> str:
    import localefmt

    goc = str(getattr(ctx, 'vault_root', None) or '')
    if not goc or not Path(goc).is_dir():
        raise NoiLai('chưa có brain nào đang mở nên không có chỗ lưu file. Mở một brain rồi thử lại.')
    bang = io.StringIO(newline='')
    cot = (
        'id', 'ten', 'kenh', 'tai_khoan', 'id_tren_kenh', 'tags', 'ghi_chu', 'so_tin', 'lan_dau', 'lan_cuoi',
    )  # fmt: skip
    csv.writer(bang).writerow(cot)
    ghi = csv.writer(bang, quoting=csv.QUOTE_NONNUMERIC)
    dem = 0
    for k in so.nguoi(p):
        the = _the_khach(k)
        the['tags'] = ', '.join(the['tags'])
        ghi.writerow([_o_excel(the[c]) for c in cot])
        dem += 1
    noi = Path(goc) / 'exports'
    noi.mkdir(exist_ok=True)
    ten = 'khach-hang-' + datetime.now(localefmt.tz()).strftime('%Y-%m-%d-%H%M%S')
    tep = 'exports/' + _tep_moi(noi, ten, bang.getvalue().encode('utf-8-sig', 'replace'))
    if dem:
        goi_y = f'Đã lưu {dem} khách. Đưa chủ link tải: [{tep}]({tep})'
    else:
        goi_y = f'Không khách nào khớp, file {tep} chỉ có dòng tiêu đề.'
    return _json({'ok': True, 'so_khach': dem, 'file': tep, 'goi_y': goi_y})


# ---- handing over to Naota -----------------------------------------------------------------


def _mo_kho():
    """(core inbox module, '') or (None, why it cannot be used)."""
    try:
        import conversations
        import localefmt  # noqa: F401
    except ImportError:
        conversations = None
    if all(callable(getattr(conversations, ten, None)) for ten in CAN_CO):
        return conversations, ''
    return None, (
        f'Naota trên máy này chưa có sổ khách. Cập nhật Naota lên bản {CAN_APP} trở lên rồi dùng lại.'
    )


def _san_sang():
    return _mo_kho()[1] or None


def _chay(ham, args, ctx) -> str:
    try:
        kho, thieu = _mo_kho()
        if thieu:
            raise NoiLai(thieu)
        return ham(Phieu(args), So(kho), ctx)
    except NoiLai as exc:
        return f'ERROR: {exc}'
    except Exception as exc:  # noqa: BLE001
        ly_do = ' '.join(str(exc).split())[:200]
        return f'ERROR: chưa làm được việc này ({type(exc).__name__}: {ly_do}).'


def _noi(ham):
    async def tra_loi(args, ctx):
        # Off the event loop: a big book takes a while and everybody else is on the same server.
        return await asyncio.to_thread(_chay, ham, args, ctx)

    return tra_loi


def register(ctx):
    for viec in _BANG:
        ctx.register_tool(handler=_noi(viec['ham']), check_fn=_san_sang, **viec['khai'])

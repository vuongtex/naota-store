"""Calling people by name in a group, and listing who is there."""

import re

from ..khung.doc_json import find_id
from ..khung.o_nhap import Flag, Many, Refusal, Text
from ..khung.so_tool import chat_key, tool
from .dat_the import Guest, seat
from ..khung.so_chu import flat
from .so_ten import open_book

_MOST_TAGS = 20
_MOST_SHOWN = 300
_EVERYONE = Guest('-1', 'All', ['all', 'tất cả', 'mọi người', 'cả nhóm'])


def _listing(book, uids, most=10):
    rows = '; '.join(f"{book.name(uid) or 'chưa rõ tên'} (uid {uid})" for uid in uids[:most])
    return rows + (f'; và {len(uids) - most} người nữa' if len(uids) > most else '')


class PeopleBox(Many):
    """Mentions: each becomes a (name, uid) pair, either side may be empty but not both."""

    def parse(self, name, value):
        pairs = [self._pair(row) for row in super().parse(name, value)]
        if len(pairs) > _MOST_TAGS:
            raise Refusal(f'Mỗi tin chỉ gọi tên tối đa {_MOST_TAGS} người, đang có {len(pairs)}. Hãy chia ra nhiều tin.')
        return pairs

    @staticmethod
    def _pair(row):
        if isinstance(row, dict):
            name, uid = row.get('name') or '', str(row.get('uid') or '').strip()
        else:
            name, uid = row, ''
        name = ' '.join(str(name).split()).lstrip('@').strip()
        if not uid and re.fullmatch(r'\d{4,25}', name):
            uid = name
        if uid and not re.fullmatch(r'\d{4,25}', uid):
            raise Refusal(f"uid '{uid[:40]}' không đúng. Zalo id là dãy số, xem bằng zalo_group_members.")
        if not (name or uid):
            raise Refusal('Có một người cần gọi mà không ghi tên hay uid. Hãy ghi rõ.')
        return name, uid


PEOPLE = PeopleBox(
    'Những người cần gọi, tối đa 20. Mỗi người là tên, uid, hoặc {name, uid} khi đã biết chắc.',
    item={
        'anyOf': [
            {'type': 'string'},
            {'type': 'object', 'properties': {'name': {'type': 'string'}, 'uid': {'type': 'string'}}},
        ]
    },
    default=(),
)
EVERYBODY = Flag('Gọi TẤT CẢ mọi người trong nhóm. Chỉ bật khi chính chủ nói rõ là gọi cả nhóm.', default=False)


def _check_uid(book, name, uid):
    known = book.name(uid)
    if book.gone(uid):
        return '', f'{known or name or "Người này"} (uid {uid}) hiện không có trong nhóm. Hỏi chủ muốn gọi ai.'
    if not (known or name):
        return '', f'Chưa biết tên của uid {uid}. Hãy gửi cả tên lẫn uid, dạng {{"name": "...", "uid": "{uid}"}}.'
    if known and name and not book.fits(uid, name):
        others = book.exact(name) or book.partly(name)
        hint = f' Người khớp tên đó: {_listing(book, others)}.' if others else ''
        return '', f"uid {uid} là '{known}', không phải '{name}'.{hint} Hỏi chủ muốn gọi ai."
    return uid, ''


def _who(book, name, uid):
    """(uid, '') for the one person meant, or ('', question) when the owner has to say."""
    if uid:
        return _check_uid(book, name if name != uid else '', uid)
    same = book.exact(name)
    if len(same) == 1:
        return same[0], ''
    close = same or book.partly(name)
    if len(close) > 1:
        return '', f"Tên '{name}' có nhiều người: {_listing(book, close)}. Hỏi chủ muốn gọi ai."
    left = [uid for uid in book.names if book.gone(uid) and book.fits(uid, name)]
    if close and book.complete and not left:
        return close[0], ''
    if left and not close:
        return '', f"'{name}' từng nhắn ở đây ({_listing(book, left)}) nhưng nay không còn trong nhóm. Hỏi chủ muốn gọi ai."
    gap = f' Chưa đọc được đủ tên cả nhóm: {book.problem}.' if book.problem else ''
    if close:
        gap = gap or ' Nhóm còn người chưa rõ tên.'
        return '', f"'{name}' có thể là {_listing(book, close)}, nhưng chưa chắc.{gap} Hỏi chủ có đúng người đó không."
    some = _listing(book, [uid for uid in book.here if book.name(uid)], 8)
    people = f' Một số người trong nhóm: {some}.' if some else ''
    return '', f"Chưa tìm ra '{name}' là ai.{gap}{people} Xem đủ bằng zalo_group_members."


def _invite(book, pairs):
    guests, questions = {}, []
    for name, given in pairs:
        uid, question = _who(book, name, given)
        if question:
            questions.append(question)
            continue
        guest = guests.setdefault(uid, Guest(uid, book.name(uid) or name))
        guest.typed.append(name or guest.name)
    if questions:
        asked = ' '.join(dict.fromkeys(questions))
        raise Refusal(f'Chưa gửi gì cả. {asked} Khi đã rõ, gọi lại tool và ghi uid của người đó.')
    return list(guests.values())


async def call_out(zalo, thread_id, text, people, everyone):
    """The text with its name tags in place, the tags, and the CLI flag that carries them. Raises a Refusal when it is
    not sure who is meant."""
    guests, bystanders = [], []
    if people:
        book = await open_book(zalo, thread_id, lookups=8)
        guests = _invite(book, people)
        chosen = {guest.uid for guest in guests}
        bystanders = [flat(n) for uid, names in book.names.items() if uid not in chosen for n in names]
    if everyone:
        guests.insert(0, _EVERYONE)
    text, tags = seat(text, guests, bystanders)
    return text, tags, ['--mention', *(f"{tag['pos']}:{tag['uid']}:{tag['len']}" for tag in tags)]


@tool(
    'zalo_send_mention',
    'full',
    'Gửi một tin vào NHÓM Zalo và gọi đúng tên người cần gọi, để người đó nhận được thông báo. Dùng khi chủ muốn tag, '
    'nhắc hoặc hỏi một người cụ thể trong nhóm. Tin không cần gọi tên ai thì dùng zalo_send_message. Viết @tên vào '
    'đúng chỗ trong text; tên nào không có trong text sẽ được đặt lên đầu. Nếu tên trùng hoặc không rõ, tool KHÔNG gửi '
    'mà trả về danh sách để hỏi lại chủ.',
    thread_id=chat_key('Id của nhóm Zalo.'),
    text=Text('Nội dung tin, tối đa 2000 ký tự. Ví dụ: "Nhờ @Minh Thư kiểm kho giúp".', most=2000, required=True),
    mentions=PEOPLE,
    mention_all=EVERYBODY,
)
async def send_mention(zalo, ask):
    if not ask.mentions and not ask.mention_all:
        raise Refusal('Chưa biết gọi ai. Hãy ghi tên vào mentions. Tin không gọi tên ai thì dùng zalo_send_message.')
    text, tags, marks = await call_out(zalo, ask.thread_id, ask.text, ask.mentions, ask.mention_all)
    receipt = await zalo.lam(
        'gửi tin gọi tên',
        'msg send',
        [ask.thread_id, text],
        ['-t', '1', *marks],
        look_at='mở nhóm trên Zalo xem tin đã có chưa',
    )
    return {'thread_id': ask.thread_id, 'text': text, 'mentions': tags, 'message_id': find_id(receipt, 'msgId')}


@tool(
    'zalo_group_members',
    'readonly',
    'Xem trong một nhóm Zalo có những ai, kèm uid của từng người. Dùng khi chủ hỏi nhóm có ai, hoặc khi cần uid để gọi '
    'tên, kết bạn hay nhắn riêng. Lọc theo tên bằng query, gõ không dấu cũng được.',
    thread_id=chat_key('Id của nhóm Zalo.'),
    query=Text('Một phần tên cần tìm. Bỏ trống để xem cả nhóm.', most=100, tidy=True, default=''),
)
async def group_members(zalo, ask):
    book = await open_book(zalo, ask.thread_id, lookups=8 if ask.query else 3)
    if not book.names:
        raise Refusal(f'Chưa xem được nhóm này có ai. Zalo báo: {book.problem}. Kiểm lại thread_id có phải id nhóm không.')
    wanted = flat(ask.query)
    found = [uid for uid, names in book.here.items() if not wanted or any(wanted in flat(n) for n in names)]
    found.sort(key=lambda uid: not book.name(uid))
    notes = []
    if book.problem:
        notes.append(f'Còn thiếu người: Zalo không đưa danh sách nhóm ({book.problem}), nên ai chưa nhắn lần nào thì không có ở đây.')
    if len(found) > _MOST_SHOWN:
        notes.append(f'Có {len(found)} người, chỉ hiện {_MOST_SHOWN} người đầu. Dùng query để tìm đúng người.')
    if book.nameless:
        notes.append(f'Có {len(book.nameless)} người Zalo chưa cho biết tên.')
    if wanted and not found:
        notes.append(f"Không thấy ai có tên chứa '{ask.query}'.")
    return {
        'thread_id': ask.thread_id,
        'query': ask.query,
        'count': len(found),
        'members': [{'uid': uid, 'name': book.name(uid)} for uid in found[:_MOST_SHOWN]],
        'note': ' '.join(notes),
    }

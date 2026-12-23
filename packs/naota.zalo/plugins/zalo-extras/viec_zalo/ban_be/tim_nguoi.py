"""Finding people: one by number, id or username, a list of numbers at once, or a friend by name."""

import re

from ..khung.doc_json import as_dict, as_list, first, person_name
from ..khung.o_nhap import Many, Refusal, Text
from ..khung.so_chu import holds, words
from ..khung.so_tool import tool

_MOST_NUMBERS = 20
_MOST_FRIENDS = 50
_BY_NAME = (
    'Tool này không tìm theo tên. Tìm bạn bè theo tên bằng zalo_search_friends, người trong nhóm bằng '
    'zalo_group_members, cuộc chat bằng zalo_search_threads.'
)


def _digits(text):
    """The digits of a phone number or id written with the usual separators, or '' when it is something else."""
    bare = re.sub(r'[\s.()\-]', '', text)
    return bare.removeprefix('+') if re.fullmatch(r'\+?\d{4,25}', bare) else ''


def _same_number(phone):
    """0987... and 84987... are one phone."""
    return '0' + phone[2:] if phone.startswith('84') and len(phone) >= 11 else phone


@tool(
    'zalo_find_user',
    'readonly',
    'Tìm MỘT người trên Zalo theo số điện thoại, Zalo id hoặc username, kể cả người chưa kết bạn. Dùng khi chủ đưa một số '
    'điện thoại và muốn biết là ai, hoặc cần user_id để nhắn tin, kết bạn. Có nhiều số thì dùng zalo_find_phones. Chỉ có '
    'tên thì dùng zalo_search_friends.',
    query=Text('Số điện thoại, Zalo id, hoặc username (có hay không có @).', most=60, tidy=True, required=True),
)
async def find_user(zalo, ask):
    target, command = _digits(ask.query), 'friend find'
    if not target:
        target, command = ask.query.removeprefix('@'), 'friend find-username'
        if not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9._\-]*', target):
            raise Refusal(f"'{ask.query}' không phải số điện thoại, Zalo id hay username. {_BY_NAME}")
    maybe = 'Chưa chắc là họ không có Zalo: nhiều người chặn người lạ tra số của mình.'
    answer = as_dict(await zalo.xem(f"tìm '{target}'", command, [target], advice=maybe, none_ok=True))
    profile = as_dict(answer.get('data')) or answer
    uid = first(profile, 'uid', 'userId')
    if not uid:
        raise Refusal(f"Không thấy ai trên Zalo với '{target}'. {maybe}")
    name, note = person_name(profile), ''
    if command == 'friend find-username':
        note = (
            f"Đây là chủ của username '{target}', KHÔNG phải người tên '{target}'. Hãy cho chủ biết người này tên là "
            f"'{name or 'chưa rõ'}' và hỏi có đúng người không, rồi mới nhắn tin hay kết bạn."
        )
    return {'query': ask.query, 'user_id': uid, 'name': name, 'avatar': first(profile, 'avatar'), 'note': note}


class PhonesBox(Many):
    def parse(self, name, value):
        rows = [str(row) for row in super().parse(name, value)]
        wrong = [row for row in rows if not 8 <= len(_digits(row)) <= 15]
        if wrong:
            shown = ', '.join(f"'{row[:30]}'" for row in wrong[:5])
            raise Refusal(f'Không phải số điện thoại: {shown}. Hãy sửa hoặc bỏ ra rồi tìm.')
        phones = {}
        for phone in map(_digits, rows):
            phones.setdefault(_same_number(phone), phone)
        if len(phones) > _MOST_NUMBERS:
            raise Refusal(
                f'Mỗi lần chỉ tìm tối đa {_MOST_NUMBERS} số, đang có {len(phones)}. Tìm quá nhiều, Zalo có thể khóa tài khoản.'
            )
        return list(phones.values())


@tool(
    'zalo_find_phones',
    'readonly',
    'Tra một danh sách số điện thoại xem số nào có Zalo, là ai. Dùng khi chủ có từ 2 đến 20 số của khách. Một số thì dùng '
    'zalo_find_user. Đừng gọi liên tục nhiều lần, Zalo có thể khóa tài khoản.',
    phones=PhonesBox('Các số điện thoại, tối đa 20.', split=r'[,;\n]', required=True),
)
async def find_phones(zalo, ask):
    answer = as_dict(await zalo.xem('tra các số này', 'friend find-phones', ask.phones, none_ok=True))
    if isinstance(answer.get('data'), dict):
        answer = answer['data']
    found = [
        {'phone': str(phone), 'user_id': first(profile, 'uid', 'userId'), 'name': person_name(profile)}
        for phone, profile in answer.items()
        if first(profile, 'uid', 'userId')
    ]
    seen = {_same_number(_digits(row['phone'])) for row in found}
    return {'found': found, 'not_found': [phone for phone in ask.phones if _same_number(phone) not in seen]}


@tool(
    'zalo_search_friends',
    'readonly',
    'Chủ nhắc tên một người quen mà chưa có id thì gọi tool này: nó dò trong các BẠN BÈ Zalo của chủ và trả user_id. Id '
    'đó cũng là thread_id để nhắn riêng. Ra nhiều người thì hỏi chủ là ai, đừng tự chọn.',
    name=Text('Tên hoặc một phần tên, ít nhất 2 ký tự.', most=100, least=2, tidy=True, required=True),
)
async def search_friends(zalo, ask):
    rows = as_list(await zalo.xem('tìm bạn bè', 'friend search', [ask.name], none_ok=True))
    people = [{'user_id': first(row, 'userId', 'uid'), 'name': person_name(row)} for row in rows]
    note = ''
    if not people:
        note = (
            f"Bạn bè của chủ chưa có ai khớp '{ask.name}'. Họ có thể là người lạ: xin số điện thoại rồi gọi "
            'zalo_find_user, hoặc xem nhóm chung bằng zalo_group_members.'
        )
    elif not any(holds(words(person['name']), words(ask.name)) for person in people):
        note = (
            f"KHÔNG ai ở đây có đúng chữ '{ask.name}' trong tên, Zalo chỉ thấy tên gần giống. Phải hỏi chủ có đúng người "
            'không trước khi nhắn cho bất kỳ ai.'
        )
    elif len(people) > 1:
        note = 'Có nhiều người khớp. Phải hỏi chủ là ai trước khi nhắn.'
    if len(people) > _MOST_FRIENDS:
        note += f' Có {len(people)} người, chỉ hiện {_MOST_FRIENDS} người đầu. Hãy gõ tên đầy đủ hơn.'
    return {
        'name': ask.name,
        'count': len(people),
        'friends': people[:_MOST_FRIENDS],
        'truncated': len(people) > _MOST_FRIENDS,
        'note': note,
    }

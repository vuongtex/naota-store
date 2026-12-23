"""Nicknames: the owner's private names for people. Nobody else sees them."""

from ..khung.doc_json import as_dict, as_list, brief, first
from ..khung.o_nhap import Text, Whole
from ..khung.so_tool import tool, user_key

_PER_PAGE = 100
_CHECK = 'dùng zalo_friend_aliases xem lại'


@tool(
    'zalo_set_friend_alias',
    'safe',
    'Đặt hoặc đổi tên gợi nhớ cho một người trên Zalo, như "Cô Vy tạp hóa". Dùng khi chủ muốn dễ nhận ra khách. Chỉ chủ '
    'thấy tên này, người kia không được báo. Tool này không xóa tên, việc đó của zalo_remove_friend_alias.',
    user_id=user_key(),
    alias=Text(
        'Tên gợi nhớ, tối đa 60 ký tự.',
        most=60,
        tidy=True,
        required=True,
        advice='Để trống không có nghĩa là xóa. Cần xóa tên cũ thì gọi zalo_remove_friend_alias.',
    ),
)
async def set_alias(zalo, ask):
    done = await zalo.lam(
        'đặt tên gợi nhớ', 'friend alias', [ask.user_id, ask.alias], look_at=_CHECK, silent_ok=True
    )
    note = 'Tên này nằm riêng trong Zalo của chủ, khách không nhìn thấy và không được báo.'
    return {'user_id': ask.user_id, 'alias': ask.alias, 'result': brief(done), 'note': note}


@tool(
    'zalo_remove_friend_alias',
    'safe',
    'Dùng khi chủ muốn xóa cái tên mình tự đặt cho ai đó. Từ lúc ấy Zalo của chủ hiện lại đúng tên mà người đó dùng.',
    user_id=user_key(),
)
async def remove_alias(zalo, ask):
    done = await zalo.lam('bỏ tên gợi nhớ', 'friend alias-remove', [ask.user_id], look_at=_CHECK, silent_ok=True)
    return {'user_id': ask.user_id, 'result': brief(done)}


@tool(
    'zalo_friend_aliases',
    'readonly',
    'Xem những tên gợi nhớ chủ đã đặt, mỗi trang 100 người. Dùng khi chủ hỏi đã đặt tên cho ai, hoặc tìm khách theo tên '
    'chủ tự đặt.',
    page=Whole('Trang cần xem, từ 1.', 1, 10_000, lenient=True, default=1),
)
async def friend_aliases(zalo, ask):
    # Before naota-zalo 1.13.1 any page switch reaches Zalo as null, while no switch at all gives a right first page.
    later = ask.page > 1
    answer = await zalo.xem(
        'xem tên gợi nhớ',
        'friend alias-list',
        flags=['-p', str(ask.page)] if later else [],
        advice='Xem từ trang 2 cần naota-zalo 1.13.1 trở lên, hãy cập nhật NAOTA.' if later else '',
    )
    rows = as_list(as_dict(answer).get('items')) or as_list(answer)
    people = [{'user_id': first(row, 'userId', 'uid'), 'alias': first(row, 'alias')} for row in rows]
    full = len(people) >= _PER_PAGE
    notes = []
    if later:
        notes.append(
            'Kết quả này chỉ đáng tin khi máy có naota-zalo 1.13.1 trở lên. Bản cũ hơn đọc sai số trang, nên trang trống '
            'hoặc lặp lại người của trang 1 chưa chắc là đã hết.'
        )
    if full:
        notes.append(f'Có thể còn người ở trang {ask.page + 1} (cần naota-zalo 1.13.1 trở lên).')
    return {'page': ask.page, 'count': len(people), 'aliases': people, 'truncated': full, 'note': ' '.join(notes)}

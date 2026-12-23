"""Things a whole chat answers to: a reminder inside Zalo, and a poll."""

from ..khung.doc_json import brief, find_id
from ..khung.gio import coming_moment
from ..khung.o_nhap import Flag, Many, OneOf, Refusal, Text, Whole
from ..khung.so_tool import chat_key, tool

_ADMIN_ONLY = 'Có nhóm chỉ cho trưởng nhóm và phó nhóm tạo mục này, hãy hỏi chủ nhóm.'


@tool(
    'zalo_create_reminder',
    'full',
    'Đặt nhắc hẹn NGAY TRONG cuộc chat Zalo: mọi người trong đó đều thấy và bấm tham gia được. Dùng khi chủ muốn nhắc cả '
    'nhóm hoặc nhắc khách, như lịch giao hàng, lịch họp. Nếu chủ chỉ muốn tự mình được nhắc thì dùng naota_schedule, '
    'không dùng tool này.',
    thread_id=chat_key('Id của nhóm, hoặc của người chat riêng.'),
    title=Text('Nội dung nhắc, tối đa 500 ký tự.', most=500, required=True),
    time=Text('Giờ nhắc theo giờ của chủ, dạng YYYY-MM-DD HH:mm. Phải là giờ sắp tới.', most=40, required=True),
    repeat=OneOf(
        'Lặp lại: none một lần (mặc định), daily mỗi ngày, weekly mỗi tuần, monthly mỗi tháng.',
        ['none', 'daily', 'weekly', 'monthly'],
        default='none',
    ),
    emoji=Text('Một biểu tượng đứng trước lời nhắc. Có thể bỏ trống.', most=16, tidy=True, default=''),
    thread_type=OneOf('1 là nhóm (mặc định), 0 là chat riêng với một người.', [0, 1], default=1),
)
async def create_reminder(zalo, ask):
    # The CLI reads a bare time on the server's clock, so the owner's offset travels with it.
    moment = coming_moment(ask.time).isoformat(timespec='seconds')
    flags = ['-t', str(ask.thread_type), '--time', moment]
    if ask.repeat != 'none':
        flags += ['--repeat', ask.repeat]
    if ask.emoji:
        flags += ['--emoji', ask.emoji]
    made = await zalo.lam(
        'đặt nhắc hẹn',
        'reminder create',
        [ask.thread_id, ask.title],
        flags,
        look_at='mở cuộc chat trên Zalo xem nhắc hẹn đã có chưa',
        advice=_ADMIN_ONLY if ask.thread_type else '',
    )
    return {
        'thread_id': ask.thread_id,
        'thread_type': ask.thread_type,
        'title': ask.title,
        'time': ask.time.strip(),
        'repeat': ask.repeat,
        'reminder_id': find_id(made, 'reminderId', 'id'),
        'result': brief(made),
    }


class ChoicesBox(Many):
    def parse(self, name, value):
        choices = list(dict.fromkeys(str(row).strip() for row in super().parse(name, value)))
        if not 2 <= len(choices) <= 10:
            raise Refusal(f'Bỏ ý trùng và ý trống thì còn {len(choices)} ý để chọn. Zalo nhận ít nhất 2 và nhiều nhất 10 ý.')
        for choice in choices:
            if len(choice) > 100:
                raise Refusal(f"Lựa chọn '{choice[:40]}...' dài quá 100 ký tự. Hãy viết ngắn lại.")
        return choices


@tool(
    'zalo_create_poll',
    'full',
    'Mở một bình chọn trong nhóm Zalo để mọi người bấm chọn. Dùng khi chủ muốn hỏi ý cả nhóm, như chọn ngày họp hay chọn '
    'mẫu hàng. Các công tắc bên dưới để tắt, trừ khi chủ yêu cầu.',
    group_id=chat_key('Id của nhóm Zalo.'),
    question=Text('Câu hỏi, tối đa 200 ký tự.', most=200, required=True),
    options=ChoicesBox('Các lựa chọn khác nhau, từ 2 đến 10, mỗi lựa chọn tối đa 100 ký tự.', required=True),
    multi=Flag('Cho mỗi người chọn nhiều ý.', default=False),
    allow_add_options=Flag('Cho thành viên thêm lựa chọn.', default=False),
    anonymous=Flag('Giấu tên người đã chọn.', default=False),
    hide_results_until_voted=Flag('Ai chọn rồi mới thấy kết quả.', default=False),
    expire_minutes=Whole('Tự đóng sau bao nhiêu phút, tối đa 43200 (30 ngày). 0 là không tự đóng.', 0, 43200, default=0),
)
async def create_poll(zalo, ask):
    switches = {
        '--multi': ask.multi,
        '--add-options': ask.allow_add_options,
        '--anonymous': ask.anonymous,
        '--hide-preview': ask.hide_results_until_voted,
    }
    flags = [flag for flag, on in switches.items() if on]
    if ask.expire_minutes:
        flags += ['--expire', str(ask.expire_minutes)]
    made = await zalo.lam(
        'mở bình chọn',
        'poll create',
        [ask.group_id, ask.question, *ask.options],
        flags,
        look_at='mở nhóm trên Zalo xem bình chọn đã có chưa',
        advice=_ADMIN_ONLY,
    )
    return {
        'group_id': ask.group_id,
        'question': ask.question,
        'options': ask.options,
        'poll_id': find_id(made, 'poll_id', 'pollId', 'id'),
        'result': brief(made),
    }

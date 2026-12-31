"""Sending photos and files out of the brain."""

from pathlib import Path

import zalo_cli

from ..khung.o_nhap import Many, OneOf, Refusal, Text
from ..khung.phien import live_line_ending
from ..khung.so_tool import chat_key, tool
from ..nhom.goi_ten import EVERYBODY, PEOPLE, call_out

# What Zalo shows as a photo. Everything else, .bmp too, travels as a file.
_PHOTOS = {'.jpg', '.jpeg', '.png', '.gif', '.webp'}
_LIMITS = {'image': 50, 'file': 10}
_WORDS = {'image': 'ảnh', 'file': 'file'}


def _inside_brain(raw, brain):
    """The real file behind `raw`. Links and `..` are followed first, so nothing outside the brain can slip out."""
    try:
        path = (brain / str(raw)).resolve()
        good = path.is_relative_to(brain) and path.is_file()
    except (OSError, ValueError):
        good = False
    if not good:
        raise Refusal(
            f"Không gửi được '{raw}': không có file này trong bộ não đang mở. Chỉ gửi được file nằm trong bộ não. "
            'Chưa gửi gì cả.'
        )
    return path


def _sort_out(paths, brain):
    if not brain:
        raise Refusal('Chưa mở bộ não nào nên không biết lấy file ở đâu.')
    files = [_inside_brain(raw, Path(brain).resolve()) for raw in paths]
    kinds = {'image' if file.suffix.lower() in _PHOTOS else 'file' for file in files}
    if len(kinds) > 1:
        raise Refusal('Đừng gửi ảnh chung với file trong một lần. Hãy gọi tool hai lần: một lần ảnh, một lần file.')
    kind = kinds.pop()
    if len(files) > _LIMITS[kind]:
        raise Refusal(f'Mỗi lần gửi tối đa {_LIMITS[kind]} {_WORDS[kind]}, đang có {len(files)}. Hãy chia ra.')
    return kind, files


def _upload_seconds(files):
    """Room for a slow line (about 200 KB each second) plus Zalo's own handling, but never more than half an hour."""
    size = sum(file.stat().st_size for file in files)
    return min(1800, 120 + 10 * len(files) + size // 200_000)


def _no_tags(kind, thread_type):
    """Why nobody can be called by name here, or ''."""
    if thread_type != 1:
        return 'Đã gửi nhưng không gọi tên ai, vì chỉ gọi tên được trong nhóm.'
    if kind == 'file':
        return 'Đã gửi file nhưng không gọi tên ai, vì chỉ gọi tên được khi gửi ảnh. Cần gọi thì dùng zalo_send_mention.'
    return ''


async def _files_by_live_line(zalo, ask, files):
    return live_line_ending(
        *await zalo_cli.send_files(
            zalo.id, zalo.home, ask.thread_id, files, thread_type=ask.thread_type, caption=ask.caption
        )
    )


@tool(
    'zalo_send_image',
    'full',
    'Gửi ẢNH hoặc FILE (PDF, Excel, Word, video, file nén...) từ bộ não vào một cuộc chat Zalo. Dùng khi chủ bảo gửi hình, '
    'báo giá, báo cáo cho khách hay cho nhóm. Tin chỉ có chữ thì dùng zalo_send_message. Mỗi lần gửi toàn ảnh hoặc toàn '
    'file. Gửi ảnh vào nhóm thì gọi tên được người cần xem bằng mentions. Tin đi dưới tên chủ '
    'và khó rút lại, nên phải chắc đúng thread_id. Tool báo không rõ kết quả thì hỏi chủ, đừng gọi thêm lần nữa.',
    thread_id=chat_key('Id người nhận hoặc id nhóm.'),
    paths=Many(
        'Đường dẫn trong bộ não, ví dụ "exports/bao-gia.pdf". Tối đa 50 ảnh hoặc 10 file.', required=True
    ),
    caption=Text('Lời gửi kèm. Có thể bỏ trống.', most=2000, default=''),
    thread_type=OneOf('0 là một người (mặc định), 1 là nhóm.', [0, 1], default=0),
    mentions=PEOPLE,
    mention_all=EVERYBODY,
)
async def send_image(zalo, ask):
    kind, files = _sort_out(ask.paths, ask.brain)
    look_at = 'mở cuộc chat trên Zalo xem đã có chưa'
    caption, called = ask.caption, {}
    wanted = ask.mentions or ask.mention_all
    if wanted:
        called = {'mentions': [], 'note': _no_tags(kind, ask.thread_type)}
    if kind == 'image':
        marks = []
        if wanted and not called['note']:
            caption, tags, marks = await call_out(zalo, ask.thread_id, caption, ask.mentions, ask.mention_all)
            called = {'mentions': tags}
        flags = ['-t', str(ask.thread_type)] + (['-m', caption] if caption else []) + marks
        words = [ask.thread_id, *map(str, files)]
        await zalo.lam(
            'gửi ảnh', 'msg send-image', words, flags, seconds=_upload_seconds(files), look_at=look_at, needs='1.14.0'
        )
    else:
        if not hasattr(zalo_cli, 'send_files'):
            raise Refusal('NAOTA trên máy này quá cũ nên chưa gửi được file. Hãy cập nhật NAOTA rồi gửi.')
        await zalo.settle('gửi file', _files_by_live_line(zalo, ask, files), look_at=look_at)
    return {
        'sent': len(files),
        'kind': kind,
        'thread_id': ask.thread_id,
        'thread_type': ask.thread_type,
        'files': [file.name for file in files],
        'caption': caption,
        **called,
    }

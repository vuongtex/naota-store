"""The list of tools and the one road every call takes: check inputs, choose the account, work, answer."""

import json
import sys
from collections.abc import Callable
from types import SimpleNamespace
from typing import NamedTuple

import zalo_cli

from .o_nhap import Key, Refusal, Text
from .phien import Phien

_ACCOUNT = Text(
    'Id tài khoản Zalo sẽ dùng. Chỉ cần khi chủ nối nhiều tài khoản; bỏ trống thì tool sẽ liệt kê nếu phải chọn.',
    most=200,
    tidy=True,
)


class Tool(NamedTuple):
    name: str
    level: str
    about: str
    boxes: dict
    work: Callable

    def schema(self):
        needed = [name for name, box in self.boxes.items() if box.required]
        fields = {name: box.schema() for name, box in self.boxes.items()}
        return {'type': 'object', 'properties': fields, **({'required': needed} if needed else {})}


_TOOLS: list[Tool] = []


def tool(name, level, about, /, **boxes):
    """Declare a tool. The function gets the Zalo session and its checked inputs, and returns the result fields."""

    def keep(work):
        _TOOLS.append(Tool(name, level, about, {**boxes, 'connection_id': _ACCOUNT}, work))
        return work

    return keep


def chat_key(about, **more):
    return Key(about, required=True, advice='Dùng zalo_search_threads để tìm id cuộc chat hoặc nhóm.', **more)


def user_key(about='Zalo id của người đó (dãy số).'):
    return Key(
        about,
        shape=r'\d{4,25}',
        required=True,
        advice='Tìm id bằng zalo_search_friends (bạn bè), zalo_find_user (số điện thoại) '
        'hoặc zalo_group_members (người trong nhóm).',
    )


def _open_session(wanted):
    blocked = zalo_cli.check()
    if blocked:
        raise Refusal(blocked)
    accounts = zalo_cli.connections()
    chosen, why = zalo_cli.pick_connection(accounts, wanted or '')
    if chosen:
        return Phien(chosen)
    if wanted:
        known = '; '.join(f"{a['label']} (id={a['id']})" for a in accounts)
        why = f'{why} Các tài khoản đang có: {known}. Hãy sửa connection_id.'
    raise Refusal(why[:1].upper() + why[1:])


async def _answer(entry, args, ctx):
    session = None
    try:
        given = args if isinstance(args, dict) else {}
        values = {name: box.read(name, given.get(name)) for name, box in entry.boxes.items()}
        session = _open_session(values.pop('connection_id'))
        found = await entry.work(session, SimpleNamespace(**values, brain=getattr(ctx, 'vault_root', '') or ''))
        return json.dumps({'ok': True, 'account': session.label, **found}, ensure_ascii=False, default=str)
    except Refusal as stop:
        return f'ERROR: {stop}'
    except Exception as exc:  # noqa: BLE001 - a tool always answers in words
        print(f'[zalo-extras] {entry.name}: {type(exc).__name__}: {exc}', file=sys.stderr)
        if session is not None and session.maybe_done:
            return f'ERROR: {session.maybe_done}'
        return f'ERROR: Tool gặp lỗi lạ nên đã dừng, chưa làm gì trên Zalo ({type(exc).__name__}).'


def register_all(ctx):
    for entry in _TOOLS:

        def handler(args, call_ctx=None, entry=entry):
            return _answer(entry, args, call_ctx or ctx)

        ctx.register_tool(
            name=entry.name,
            description=entry.about,
            handler=handler,
            schema=entry.schema(),
            min_mode=entry.level,
            check_fn=zalo_cli.check,
        )

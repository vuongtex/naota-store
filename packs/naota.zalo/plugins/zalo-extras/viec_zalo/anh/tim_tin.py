"""Where the recent messages of a chat can be read, and which of them are photos.

Two places again: the live connection keeps about two hours, and the group history of naota-zalo reaches further back
when it answers, though never past the moment Zalo was connected here. History is asked each time, since whether it
answers depends on the naota-zalo version.
"""

import json
import time
from dataclasses import dataclass, fields

import zalo_personal_channel

from ..khung.doc_json import as_dict, as_list, cut, first
from ..khung.gio import seconds_of

_LINKS = ('href', 'hdUrl', 'normalUrl', 'url')
_LINKS_INSIDE = ('hd', 'rawUrl', 'url')
_LIVE_PAGES, _LIVE_SECONDS = 12, 60
# naota-zalo's word for where history came from, and the word this tool's callers know.
_ORIGINS = {'zalo': 'zalo', 'local': 'saved', 'both': 'zalo+saved'}


@dataclass
class Message:
    id: str = ''
    sender_id: str = ''
    sender: str = ''
    mine: bool = False
    at: float = 0.0
    is_photo: bool = False
    link: str = ''
    caption: str = ''
    private: bool = False
    only_live: bool = False  # history does not have it

    def fill_from(self, other):
        """The same message seen in the other place: take what is missing here."""
        for column in fields(self):
            if not getattr(self, column.name):
                setattr(self, column.name, getattr(other, column.name))


@dataclass
class Findings:
    messages: list
    history: str = ''  # where history came from, in the words callers know; '' when it gave nothing
    history_gap: str = ''  # why history could not be read
    live_gap: str = ''
    partial: bool = False  # history was read, and may not be everything


def _unpack(value):
    """A dict given as a dict or as JSON text."""
    if isinstance(value, str) and value.lstrip().startswith('{'):
        try:
            value = json.loads(value)
        except ValueError:
            return {}
    return as_dict(value)


def _real_words(*texts):
    """The first text that a person wrote, skipping links and data."""
    for text in texts:
        text = str(text or '').strip()
        if text and not text.lower().startswith(('http://', 'https://', '{', '[')):
            return cut(text, 300)
    return ''


def _photo_type(kind):
    return 'photo' in str(kind).lower() or str(kind).lower() == 'image'


def _from_live(row):
    held = as_dict(row.get('attachment'))
    return Message(
        id=first(row, 'id'),
        sender_id=first(row, 'senderId'),
        sender=' '.join(first(row, 'senderName').split()),
        mine=row.get('isSelf') is True,
        at=seconds_of(row.get('timestamp')),
        is_photo=_photo_type(row.get('type')) or _photo_type(held.get('type')),
        link=first(held, 'url'),
        caption=_real_words(held.get('description'), row.get('text')),
        private=row.get('threadType') == 'dm',
    )


def _from_history(row):
    body = _unpack(row.get('content'))
    sender = first(row, 'fromUid')
    return Message(
        id=first(row, 'msgId'),
        sender_id=sender,
        mine=row.get('isSelf') is True or sender == '0',
        at=seconds_of(row.get('timestamp')),
        is_photo=_photo_type(row.get('msgType')),
        link=first(body, *_LINKS) or first(_unpack(body.get('params')), *_LINKS_INSIDE) or first(body, 'thumb'),
        caption=_real_words(body.get('title'), body.get('description')),
    )


async def _read_live(session, chat):
    """(messages, ''), or (None, why). Pages come oldest first, so they are followed to the end for the newest."""
    line = zalo_personal_channel.ket_noi_theo_id(session.id)
    if not line:
        return None, 'kết nối Zalo đang tắt'
    rows, since, started = [], 0, time.monotonic()
    for _page in range(_LIVE_PAGES):
        try:
            page = as_dict(
                await zalo_personal_channel._goi(
                    line, 'zalo_get_messages', {'threadId': chat, 'since': since, 'limit': 100}
                )
            )
        except Exception as exc:  # noqa: BLE001 - whatever the live line says, history may still answer
            return (rows, '') if rows else (None, ' '.join(str(exc).split())[:300] or type(exc).__name__)
        rows += [_from_live(row) for row in as_list(page.get('messages')) if isinstance(row, dict)]
        moved = page.get('cursor') not in (None, since)
        if not page.get('hasMore') or not moved or time.monotonic() - started > _LIVE_SECONDS:
            break
        since = page['cursor']
    return rows, ''


def _merge(live, history):
    """Both places as one list. A live message meets at most one history message: the one with its id, or else, since
    the two places may number messages differently, one with its link."""
    alone, rest = list(live), list(history)
    for message in live:
        message.only_live = True
    for mark in ('id', 'link'):
        unpaired = []
        for old in rest:
            sign = getattr(old, mark)
            twin = next((message for message in alone if sign and getattr(message, mark) == sign), None)
            if twin:
                twin.fill_from(old)
                twin.only_live = False
                # Removed by identity: two messages may be equal in every column.
                alone = [message for message in alone if message is not twin]
            else:
                unpaired.append(old)
        rest = unpaired
    return sorted([*live, *rest], key=lambda message: message.at)


def _is_partial(history, asked):
    """naota-zalo says so itself since 1.13.2. An older one is silent, and then fewer messages than asked for may mean
    a young group or a gap: nobody can tell, so it counts as a gap."""
    if 'complete' in history:
        return history['complete'] is not True or bool(history.get('note'))
    return len(as_list(history.get('messages'))) < asked


async def read_chat(session, chat, count, only_id=''):
    live, live_gap = await _read_live(session, chat)
    live = live or []
    if any(message.private for message in live):
        return Findings(_merge(live, []), history_gap='Zalo không cho đọc lại tin cũ của chat riêng')
    if only_id and any(message.id == only_id for message in live):
        return Findings(_merge(live, []))
    asked = 100 if only_id else count
    reply = await session.ask('group history', [chat], ['-n', str(asked)])
    if not reply.ok:
        return Findings(_merge(live, []), history_gap=reply.why, live_gap=live_gap)
    history = as_dict(reply.data)
    old = [_from_history(row) for row in as_list(history.get('messages')) if isinstance(row, dict)]
    origin = _ORIGINS.get(first(history, 'source'), 'zalo') if old else ''
    return Findings(_merge(live, old), origin, live_gap=live_gap, partial=_is_partial(history, asked))

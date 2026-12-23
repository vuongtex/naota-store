"""The name book of one group: who is in it, under which names, and how sure we are to know everybody.

Two sources. NAOTA's inbox knows those who wrote, at once and for free. Zalo knows everybody but takes seconds, and in
its first answer many people are only a number.
"""

import asyncio

import conversations

from ..khung.doc_json import as_dict, as_list, number, person_name
from ..khung.so_chu import flat, holds, words

_PER_LOOKUP = 100


def bare_uid(value):
    """Zalo writes a member as `<uid>_<version>` in some places."""
    return str(value or '').split('_')[0].strip()


class NameBook:
    def __init__(self):
        self.names = {}  # uid -> every name known, the one to show first
        self.complete = False  # every member is listed, and under a name
        self._members = None  # everybody in the group today, once Zalo's own head count confirms the list
        self.problem = ''

    def add(self, uid, name=''):
        known = self.names.setdefault(uid, [])
        if name and name not in known:
            known.append(name)

    def name(self, uid):
        return next(iter(self.names.get(uid, [])), '')

    @property
    def nameless(self):
        return [uid for uid, names in self.names.items() if not names]

    def confirm(self, members):
        self._members = set(members)

    def gone(self, uid):
        """Surely not in the group (any more), though the inbox may remember them."""
        return self._members is not None and uid not in self._members

    @property
    def here(self):
        return {uid: names for uid, names in self.names.items() if not self.gone(uid)}

    def fits(self, uid, asked):
        """Is `asked` a name of this person, or whole words out of one?"""
        names = self.names.get(uid, [])
        return any(flat(n) == flat(asked) or holds(words(n), words(asked)) for n in names)

    def exact(self, asked):
        wanted = flat(asked)
        return [uid for uid, names in self.here.items() if any(flat(n) == wanted for n in names)]

    def partly(self, asked):
        return [uid for uid in self.here if self.fits(uid, asked)]


async def _read_writers(book, session, group):
    try:
        rows = await asyncio.to_thread(conversations.group_speakers, f'zalo_personal:{session.id}', group)
    except Exception:  # noqa: BLE001 - the inbox is a shortcut; without it Zalo's list still answers
        return
    for row in rows:
        if bare_uid(row.get('uid')):
            book.add(bare_uid(row['uid']), ' '.join(str(row.get('name') or '').split()))


async def _read_profiles(book, session, uids):
    reply = await session.ask('group members-info', uids)
    profiles = as_dict(as_dict(reply.data).get('profiles')) if reply.ok else {}
    for key, profile in profiles.items():
        book.add(bare_uid(key), person_name(profile))
    return bool(profiles)


async def _read_member_list(book, session, group, lookups):
    reply = await session.ask('group info', [group])
    if not reply.ok:
        book.problem = reply.why
        return
    info = as_dict(as_dict(as_dict(reply.data).get('gridInfoMap')).get(group))
    present = {bare_uid(as_dict(row).get('id')): person_name(row) for row in as_list(info.get('currentMems'))}
    listed = [bare_uid(x) for x in as_list(info.get('memVerList')) + as_list(info.get('memberIds'))]
    everybody = [uid for uid in dict.fromkeys([*present, *listed]) if uid]
    if not everybody:
        book.problem = 'Zalo không trả danh sách người trong nhóm này'
        return
    for uid in everybody:
        book.add(uid, present.get(uid, ''))
    unnamed = book.nameless
    for start in range(0, min(len(unnamed), lookups * _PER_LOOKUP), _PER_LOOKUP):
        if not await _read_profiles(book, session, unnamed[start : start + _PER_LOOKUP]):
            break
    # `currentMems` alone is often just part of a group. An id list or Zalo's head count has to vouch for the rest, and
    # calling someone absent takes the head count.
    heads = number(info.get('totalMember'))
    if heads and len(everybody) >= heads:
        book.confirm(everybody)
    vouched = len(everybody) >= heads if heads else any(listed)
    book.complete = vouched and not book.nameless


async def open_book(session, group, lookups):
    """Read both sources. `lookups` bounds how many rounds of 100 profile lookups a big group may cost."""
    book = NameBook()
    await _read_writers(book, session, group)
    await _read_member_list(book, session, group, lookups)
    return book


async def names_of(session, group, uids):
    """Names for a few known uids, '' where nobody can tell."""
    book = NameBook()
    await _read_writers(book, session, group)
    unknown = [uid for uid in uids if not book.name(uid)]
    if unknown:
        await _read_profiles(book, session, unknown[:_PER_LOOKUP])
    return {uid: book.name(uid) for uid in uids}

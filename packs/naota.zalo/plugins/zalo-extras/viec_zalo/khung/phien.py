"""One Zalo account at work.

Two verbs. `xem` reads. `lam` does something people see, and for that the ending matters most: done, not done, or
unknown. "Not done" is said only when it is sure, because a job told "not done" may be run again and the customer would
get everything twice.
"""

import errno
import re
from typing import Any, NamedTuple

import zalo_cli

from .o_nhap import Refusal

READ_SECONDS = 60
ACT_SECONDS = 120

_TOO_OLD = re.compile(r'unknown (command|option)')
# A cross only says that the CLI caught an error. These errors are the line, a gateway or the CLI itself breaking, not
# Zalo saying no, so Zalo may have carried out the order all the same.
_BROKE_OFF = re.compile(
    r'\bE(CONN|TIMEDOUT|PIPE|AI_AGAIN|NOTFOUND|NET|HOST|PROTO)\w*|UND_ERR|socket|hang up|hung up|fetch failed|network'
    r'|connection|disconnect|time[d-]?\s?out|hết giờ|quá thời gian|abort|terminated|premature|other side closed|stream'
    r'|status code (408|5\d\d)|bad gateway|service unavailable|internal server error|certificate|\b(ssl|tls)\b'
    r'|unexpected (token|end)|valid json|is not a function|is not iterable|cannot read|\b(undefined|null)\b'
    r'|gọi tool lỗi|kết quả lạ|^tool error$|^\{',
    re.I,
)
# naota-zalo 1.14.0 names each part of a send of photos or files that broke off. The words travel first.
_HALFWAY = re.compile(
    r'Send aborted halfway\.(?: Caption: (delivered|not delivered|unknown)\.)? Files: (not delivered|unknown)\.'
)
_STATE = {'delivered': 'đã tới', 'not delivered': 'chưa tới', 'unknown': 'không rõ đã tới chưa'}
# Failures of the machine to start a program at all.
_NEVER_STARTED = {errno.ENOENT, errno.EACCES, errno.EPERM, errno.E2BIG, errno.ENOEXEC}

DONE, SILENT, NOT_DONE, UNKNOWN = 'done', 'silent', 'not done', 'unknown'


class Reply(NamedTuple):
    ok: bool
    data: Any
    reason: str

    @property
    def why(self):
        return in_short(self.reason)

    @property
    def empty(self):
        return not self.ok and _bare_nothing(self.reason)


class Ending(NamedTuple):
    fate: str
    data: Any = None
    reason: str = ''


def in_short(reason):
    return ' '.join(reason.split())[:400].rstrip('. ') or 'không nói lý do'


def _bare_nothing(printed):
    """Zalo answered with nothing, which the CLI prints as a bare word."""
    return (printed or '').strip() in ('undefined', 'null')


def outcome_unknown(work, look_at):
    # "hết giờ" is the phrase NAOTA's job ledger knows as "maybe done", which stops an automatic second run.
    return (
        f'Đã hết giờ hoặc đứt giữa chừng, nên KHÔNG BIẾT {work} đã xong hay chưa. Có thể việc này đã lên Zalo rồi. '
        f'Hãy {look_at} trước. Chưa xem thì đừng làm lại, kẻo bị trùng.'
    )


def _part_done(work, look_at, reason):
    """What to say when a send broke off and Zalo's tool knows which part arrived, or ''. Keeps "hết giờ" for the job
    ledger, see `outcome_unknown`."""
    found = _HALFWAY.search(reason)
    if not found:
        return ''
    words, files = found.groups()
    start = f'Đã hết giờ hoặc đứt giữa chừng khi {work}: '
    if words == 'delivered' and files == 'not delivered':
        return (
            f'{start}lời gửi kèm ĐÃ tới, ảnh hoặc file CHƯA tới. Đừng gửi lại lời. Muốn gửi tiếp thì chỉ gửi ảnh hoặc '
            'file, không kèm caption hay mentions.'
        )
    about = f'lời gửi kèm {_STATE[words]}, ' if words else ''
    return f'{start}{about}ảnh hoặc file {_STATE[files]}. Hãy {look_at} trước. Chưa xem thì đừng làm lại, kẻo bị trùng.'


def live_line_ending(ok, data, reason):
    """The ending of something sent over the live connection, from core's (worked, data, error)."""
    if ok:
        return Ending(DONE, data)
    lost = zalo_cli.is_timeout(reason) or _BROKE_OFF.search(reason.strip())
    return Ending(UNKNOWN if lost else NOT_DONE, None, reason)


def _cli_ending(code, out, err):
    """The ending of one CLI run. The raw output is needed: core's summary no longer shows whether a cross was there."""
    ok, data, reason = zalo_cli.interpret(code, out, err)
    if ok:
        return Ending(DONE, data)
    if code:
        return Ending(NOT_DONE if _TOO_OLD.search(reason) else UNKNOWN, None, reason)
    if code == 0 and '✗' in f'{out}{err}':
        return Ending(UNKNOWN if _BROKE_OFF.search(reason) else NOT_DONE, None, reason)
    if code == 0 and _bare_nothing(out):
        return Ending(SILENT)
    return Ending(UNKNOWN, None, reason)


class Phien:
    def __init__(self, account):
        self.id, self.label = account['id'], account['label']
        self.home = account['home']
        # Set while an action is under way or done; a crash after that point must not read as "nothing happened".
        self.maybe_done = ''

    async def ask(self, command, words=(), flags=(), seconds=READ_SECONDS):
        """Read something. Hands back whatever came of it and never raises for a failed command."""
        try:
            return Reply(
                *await zalo_cli.run_cli(
                    {'home': self.home}, command.split(), list(words), list(flags), timeout=seconds
                )
            )
        except OSError as exc:
            return Reply(False, None, f'không chạy được công cụ Zalo trên máy ({exc})')

    async def xem(self, work, command, words=(), flags=(), needs='', advice='', seconds=READ_SECONDS, none_ok=False):
        """`none_ok`: for this question an answer of nothing at all means "nobody"."""
        reply = await self.ask(command, words, flags, seconds)
        if reply.ok or (reply.empty and none_ok):
            return reply.data
        if reply.empty:
            raise Refusal(f'Chưa {work} được vì Zalo trả về trống. {advice}'.strip())
        if _TOO_OLD.search(reply.reason):
            raise Refusal(self._too_old(work, needs))
        raise Refusal(f'Chưa {work} được. Zalo báo: {reply.why}. {advice}'.strip())

    async def _order(self, command, words, flags, seconds):
        argv = zalo_cli.build_argv(command.split(), list(words), list(flags))
        blocked = zalo_cli.unsafe_for_cmd(argv) if argv else 'máy chưa có Node.js'
        if blocked:
            return Ending(NOT_DONE, None, blocked)
        if not zalo_cli.direct_command():
            zalo_cli.start_install()
        try:
            run = await zalo_cli.run(argv, self.home, seconds)
            cache = getattr(zalo_cli, 'npx_cache', None)
            if run[0] and cache and '--prefer-offline' in argv and cache.stale_metadata(run[2]):
                # npm could not even fetch the CLI, so nothing was ordered yet. Core cures this the same way.
                run = await zalo_cli.run(cache.online_args(argv), self.home, seconds)
        except OSError as exc:
            if exc.errno in _NEVER_STARTED or getattr(exc, 'winerror', None) == 206:
                return Ending(NOT_DONE, None, f'không chạy được công cụ Zalo trên máy ({exc})')
            return Ending(UNKNOWN, None, str(exc))
        return _cli_ending(*run)

    async def lam(self, work, command, words=(), flags=(), seconds=ACT_SECONDS, **how):
        """Do it, once. The keywords are those of `settle`."""
        return await self.settle(work, self._order(command, words, flags, seconds), **how)

    async def settle(self, work, running, look_at='mở Zalo xem lại', advice='', needs='', silent_ok=False):
        """Wait for an action already prepared and turn its ending into data or a Refusal. `silent_ok`: for this
        action Zalo is known to answer success with nothing."""
        self.maybe_done = outcome_unknown(work, look_at)
        ending = await running
        if ending.fate == DONE or (ending.fate == SILENT and silent_ok):
            return ending.data
        if ending.fate != NOT_DONE:
            detail = f' (Máy báo: {in_short(ending.reason)}.)' if ending.reason else ''
            raise Refusal((_part_done(work, look_at, ending.reason) or self.maybe_done) + detail)
        self.maybe_done = ''
        if _TOO_OLD.search(ending.reason):
            raise Refusal(self._too_old(work, needs))
        raise Refusal(f'Chưa {work} được. Lý do: {in_short(ending.reason)}. {advice}'.strip())

    @staticmethod
    def _too_old(work, needs):
        version = f' (cần naota-zalo {needs} trở lên)' if needs else ''
        return (
            f'Bộ Zalo trên máy này quá cũ nên chưa {work} được{version}. Hãy cập nhật NAOTA, rồi tắt và bật lại kết '
            'nối Zalo ở trang Kết nối. Chưa có gì thay đổi trên Zalo.'
        )

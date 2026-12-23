"""Put a folder of the owner's online through Wrangler, Cloudflare's command-line tool.

Everything lives in this one file on purpose: NAOTA drops only the entry module when a pack is
updated, so a helper module would keep running its old code until the next restart.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import contextlib
import contextvars
import json
import math
import os
import re
import shutil
import signal
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

import winproc

WRANGLER = 'wrangler@4'
NODE_NEEDED = (22, 19, 0)
# The words the Connections page shows for each level.
LEVELS = {'readonly': 'Chỉ xem', 'safe': 'Viết nháp', 'full': 'Được làm hết'}
CONFIG_NAMES = ('wrangler.jsonc', 'wrangler.json', 'wrangler.toml')
GET_NODE = 'Vào nodejs.org tải bản LTS, cài lên máy đang chạy NAOTA rồi khởi động lại NAOTA.'


class Stop(Exception):
    """The job cannot go on. The text is read by a shop owner, so it says what to do next."""


# ---- Which Cloudflare account ----


@dataclass(frozen=True)
class Account:
    name: str
    perm: str
    token: str = field(repr=False)
    number: str

    @property
    def may_publish(self) -> bool:
        return self.perm == 'full'

    def how_to_raise(self) -> str:
        return (
            f'Kết nối "{self.name}" đang ở mức "{LEVELS.get(self.perm, self.perm)}", chưa được phép đăng '
            'trang thật. Chủ tài khoản hãy mở trang Kết nối dữ liệu, đổi mức của kết nối này thành '
            f'"{LEVELS["full"]}" rồi thử lại.'
        )

    def need_token(self):
        if not self.token:
            raise Stop(
                f'Kết nối "{self.name}" chưa có mã khóa API (API token). Mở trang Kết nối dữ liệu, '
                'sửa kết nối Cloudflare này và dán mã khóa vào.'
            )

    def need_publish_right(self):
        if not self.may_publish:
            raise Stop(f'Chưa đăng gì. {self.how_to_raise()}')
        self.need_token()


def _shown_name(row: dict) -> str:
    return str(row.get('label') or row.get('slug') or row.get('id') or 'Cloudflare')


def _names(row: dict) -> list:
    """What the owner may type for this connection, easiest first."""
    return [text for k in ('label', 'slug', 'id') if (text := str(row.get(k) or '').strip())]


def _matching(rows: list, wanted: str) -> list:
    key = wanted.casefold()
    return [row for row in rows if key in (name.casefold() for name in _names(row))]


def _choices(rows: list) -> str:
    """Each connection with a word that selects it and no other."""
    lines = []
    for row in rows:
        word = next((name for name in _names(row) if len(_matching(rows, name)) == 1), None)
        how = f'ghi "{word}"' if word else 'trùng tên hoàn toàn, hãy đổi tên ở trang Kết nối dữ liệu'
        lines.append(f'kết nối "{_shown_name(row)}": {how}')
    return '; '.join(lines)


def open_account(wanted) -> Account:
    try:
        import mcp_store

        rows = [
            row
            for row in mcp_store.list_connections()
            if row.get('connector_id') == 'cloudflare' and row.get('enabled', True)
        ]
    except Exception as exc:
        raise Stop(
            f'Không đọc được danh sách kết nối ({type(exc).__name__}). Khởi động lại NAOTA rồi thử lại.'
        ) from exc
    if not rows:
        raise Stop(
            'Chưa có kết nối Cloudflare nào đang bật. Mở trang Kết nối dữ liệu, thêm Cloudflare và '
            'dán mã khóa API (API token) của bạn.'
        )

    asked = str(wanted or '').strip()
    if asked:
        found = _matching(rows, asked)
        if len(found) != 1:
            # Guessing here could overwrite another shop's site.
            trouble = (
                f'Có {len(found)} kết nối Cloudflare cùng khớp với "{asked}".'
                if found
                else f'Không thấy kết nối Cloudflare nào có tên hay mã là "{asked}".'
            )
            raise Stop(f'{trouble} Ở mục account, hãy ghi đúng chữ trong ngoặc kép sau đây. {_choices(rows)}.')
        row = found[0]
    else:
        row = next((r for r in rows if r.get('is_default')), rows[0])

    try:
        secrets = mcp_store.connection_secrets(row.get('id')) or {}
    except Exception as exc:
        raise Stop(
            f'Không mở được mã khóa của kết nối "{_shown_name(row)}" ({type(exc).__name__}). '
            'Vào trang Kết nối dữ liệu và dán lại mã khóa.'
        ) from exc
    return Account(
        name=_shown_name(row),
        perm=str(row.get('perm') or 'full'),
        token=str(secrets.get('api_token') or '').strip(),
        number=str(secrets.get('account_id') or '').strip(),
    )


# ---- Which folders, and what must never leave them ----


def _is_secret_file(name: str) -> bool:
    parts = name.lower().split('.')
    if parts[0] or parts[-1] in ('example', 'sample', 'template', 'dist'):
        return False
    return parts[1:2] == ['env'] or parts[1:3] == ['dev', 'vars']


@dataclass
class Contents:
    files: int = 0
    secrets: list = field(default_factory=list)


class Territory:
    """The active brain plus the work folders registered on the Coding page."""

    def __init__(self, brain):
        self.brain = Path(brain).resolve() if brain else None
        self.areas = [self.brain] if self.brain else []
        with contextlib.suppress(Exception):
            import coding_store

            for row in coding_store.danh_sach_thu_muc():
                with contextlib.suppress(Exception):
                    place = Path(row['duong_dan']).expanduser()
                    if place.is_absolute():
                        self.areas.append(place.resolve())

    def allows(self, folder: Path) -> bool:
        return any(folder.is_relative_to(area) for area in self.areas)

    def folder(self, raw) -> Path:
        text = str(raw or '').strip()
        if not text:
            raise Stop('Chưa biết đưa thư mục nào lên. Hãy cho biết đường dẫn của thư mục đó.')
        try:
            place = (self.brain or Path('/')) / text  # an absolute `text` replaces the brain here
            # "~/..." is the home folder. A brain folder that merely starts with "~" keeps its name.
            if text.startswith('~') and (text[1:2] in ('', '/', '\\') or not place.is_dir()):
                place = Path(text).expanduser()
            folder = place.resolve()
            present = folder.is_dir()
        except (OSError, ValueError, RuntimeError) as exc:
            raise Stop(f'Đường dẫn "{text}" không đọc được. Hãy kiểm tra lại cách viết.') from exc
        if not self.allows(folder):
            raise Stop(
                f'Thư mục "{text}" nằm ngoài bộ não đang mở và ngoài các thư mục làm việc. Hãy chép '
                'nó vào bộ não, hoặc thêm nó ở trang Coding rồi thử lại.'
            )
        if not present:
            raise Stop(f'Không thấy thư mục "{text}". Hãy kiểm tra lại tên và chỉ vào một thư mục.')
        return folder

    def look_through(self, top: Path) -> Contents:
        """Count what would be uploaded and pick out secret files. Refuses to cover the brain."""
        seen, found = set(), Contents()
        # Wrangler may follow links, so this does too; `seen` keeps a link loop from running forever.
        for here, subdirs, names in os.walk(top, followlinks=True):
            real = Path(here).resolve()
            if self.brain and self.brain.is_relative_to(real):
                raise Stop(
                    'Chưa đăng gì. Thư mục này chứa cả bộ não của bạn, đăng lên là ai cũng đọc được '
                    'ghi chú riêng. Trước đây có thể vẫn đăng được, nay NAOTA chặn lại để bảo vệ bạn.\n'
                    'Cách làm tiếp:\n'
                    '1. Tạo một thư mục con chỉ dành cho trang web, ví dụ web/trang-moi.\n'
                    '2. Chép các tệp của trang (index.html, ảnh...) vào đó.\n'
                    '3. Đăng thư mục con đó và giữ tên dự án cũ để địa chỉ web không đổi. Nếu là Worker '
                    'thì sửa mục assets trong tệp cấu hình, trỏ vào thư mục con đó.\n'
                    'Nếu bạn từng đăng cả bộ não: vào Cloudflare xóa các lần đăng cũ, và đổi mọi mật khẩu, '
                    'mã khóa có ghi trong ghi chú.'
                )
            if real in seen:
                subdirs.clear()
                continue
            seen.add(real)
            subdirs[:] = [d for d in subdirs if d not in ('node_modules', '.git')]
            found.files += len(names)
            found.secrets += [
                (Path(here) / n).relative_to(top).as_posix() for n in names if _is_secret_file(n)
            ]
        return found


def _refuse_secrets(secrets: list, *ways_out: str):
    if secrets:
        shown = ', '.join(secrets[:5]) + (' ...' if len(secrets) > 5 else '')
        raise Stop(
            f'Chưa đăng gì. Trong thư mục có tệp giữ mật khẩu hoặc mã khóa: {shown}. Tệp nào đăng lên '
            'thì người lạ cũng có thể tải về. Trước đây có thể vẫn đăng được, nay NAOTA chặn lại để bảo '
            'vệ bạn.\nCách làm tiếp, chọn một:\n'
            + ''.join(f'{number}. {way}\n' for number, way in enumerate(ways_out, 1))
            + 'Nếu thư mục này đã từng được đăng: hãy đổi mọi mật khẩu, mã khóa trong tệp đó, vì có thể đã lộ.'
        )


# ---- What the project says about itself ----

# A quoted string is matched first and kept, so "https://..." never looks like a comment.
_QUOTED = r'"(?:[^"\\]|\\.)*"'
_COMMENT = re.compile(_QUOTED + r'|//[^\r\n]*|/\*.*?\*/', re.DOTALL)
_LAST_COMMA = re.compile(_QUOTED + r'|,(?=\s*[\]}])', re.DOTALL)


def _read_jsonc(text: str):
    def keep_strings(match):
        return match[0] if match[0].startswith('"') else ' '

    return json.loads(_LAST_COMMA.sub(keep_strings, _COMMENT.sub(keep_strings, text)))


def _read_simple_toml(text: str) -> dict:
    """Python 3.10 has no tomllib. Only tables and plain `key = "text"` lines are understood."""
    root: dict = {}
    table = root
    value = r"""("(?:[^"\\]|\\.)*"|'[^']*')"""

    def store(where, dotted, quoted):
        *parents, last = [p.strip() for p in dotted.split('.')]
        for name in parents:
            where = where.setdefault(name, {})
        where[last] = json.loads(quoted) if quoted[0] == '"' else quoted[1:-1]

    for line in text.splitlines():
        header = re.match(r'\s*\[([\w.\- ]+)\]\s*(?:#.*)?$', line)
        if header:
            table = root
            for name in header[1].split('.'):
                table = table.setdefault(name.strip(), {})
            continue
        if line.lstrip().startswith('['):  # an array of tables holds nothing we report
            table = {}
            continue
        pair = re.match(r'\s*([\w.-]+)\s*=\s*(.*)', line)
        if not pair:
            continue
        if pair[2].startswith('{'):
            for key, quoted in re.findall(r'([\w-]+)\s*=\s*' + value, pair[2]):
                store(table, f'{pair[1]}.{key}', quoted)
        elif plain := re.match(value, pair[2]):
            store(table, pair[1], plain[1])
    return root


def _read_toml(text: str):
    try:
        import tomllib
    except ImportError:
        return _read_simple_toml(text)
    return tomllib.loads(text)


def _assets_folder(settings) -> str | None:
    assets = settings.get('assets') if isinstance(settings, dict) else None
    if isinstance(assets, dict):
        assets = assets.get('directory')
    return assets if isinstance(assets, str) and assets else None


def describe_project(folder: Path) -> tuple[dict, dict]:
    """(what to report, the raw settings). Wrangler judges the config; a broken one is just silent."""
    config = next((name for name in CONFIG_NAMES if (folder / name).is_file()), None)
    settings = None
    if config:
        with contextlib.suppress(Exception):
            text = (folder / config).read_text(encoding='utf-8-sig')
            settings = _read_toml(text) if config.endswith('.toml') else _read_jsonc(text)
    settings = settings if isinstance(settings, dict) else {}
    report = {'dir': str(folder), 'config': config}
    for key in ('name', 'main', 'compatibility_date'):
        value = settings.get(key)
        if value and not isinstance(value, (dict, list)):
            report[key] = str(value)
    if assets := _assets_folder(settings):
        report['assets'] = assets
    return report, settings


# ---- Running programs ----

# What Node, npm, a proxy and a private certificate need. NAOTA's environment also holds the
# owner's other keys, so anything not named here stays behind.
_PASSED_ON = frozenset(
    """
    PATH PATHEXT COMSPEC SYSTEMROOT SYSTEMDRIVE WINDIR OS PROCESSOR_ARCHITECTURE NUMBER_OF_PROCESSORS
    PROGRAMFILES PROGRAMFILES(X86) PROGRAMW6432 PROGRAMDATA APPDATA LOCALAPPDATA
    HOME USERPROFILE HOMEDRIVE HOMEPATH USER USERNAME LOGNAME SHELL TEMP TMP TMPDIR
    XDG_CACHE_HOME XDG_CONFIG_HOME XDG_DATA_HOME LANG LC_ALL LC_CTYPE TZ
    HTTP_PROXY HTTPS_PROXY ALL_PROXY NO_PROXY
    NODE_EXTRA_CA_CERTS NODE_USE_SYSTEM_CA NODE_USE_ENV_PROXY SSL_CERT_FILE SSL_CERT_DIR
    NPM_CONFIG_CACHE NPM_CONFIG_PREFIX NPM_CONFIG_USERCONFIG NPM_CONFIG_REGISTRY NPM_CONFIG_CAFILE
    NPM_CONFIG_PROXY NPM_CONFIG_HTTPS_PROXY NPM_CONFIG_NOPROXY
    """.split()
)
_TERMINAL_CODES = re.compile(r'\x1b(?:\][^\x07\x1b]*(?:\x07|\x1b\\)|\[[0-?]*[ -/]*[@-~]|[@-Z\\^_])')
_KEEP_BYTES = 1 << 20
_SHOW_START, _SHOW_END = 3000, 6000


def _program(name: str) -> str:
    path = (os.name == 'nt' and shutil.which(name + '.cmd')) or shutil.which(name)
    if not path:
        raise Stop(f'Máy chạy NAOTA chưa có Node.js (thiếu lệnh {name}). {GET_NODE}')
    return path


class _Tail:
    """Collects output from a pipe without letting a chatty program fill the memory."""

    def __init__(self, pipe):
        self.start, self.end, self.lost = bytearray(), bytearray(), False
        self.thread = threading.Thread(target=self._drain, args=(pipe,), daemon=True)
        self.thread.start()

    def _drain(self, pipe):
        with contextlib.suppress(OSError, ValueError), pipe:
            while chunk := pipe.read1(65536):
                room = _KEEP_BYTES - len(self.start)
                self.start += chunk[:room]
                self.end += chunk[room:]
                if len(self.end) > 2 * _KEEP_BYTES:
                    del self.end[:-_KEEP_BYTES]
                    self.lost = True

    def text(self) -> str:
        gap = b'\n...\n' if self.lost else b''
        return bytes(self.start + gap + self.end).decode('utf-8', 'replace')


def _kill_all(proc):
    if not winproc.kill_tree(proc.pid):
        if os.name != 'nt':
            # The leader may be gone while its group lives on; the group id is still its pid.
            with contextlib.suppress(OSError):
                os.killpg(proc.pid, signal.SIGKILL)
        with contextlib.suppress(OSError):
            proc.kill()


@dataclass
class Run:
    code: int | None
    seconds: float
    text: str
    timed_out: bool

    @property
    def ok(self) -> bool:
        return self.code == 0 and not self.timed_out

    def report(self) -> dict:
        shown = self.text
        if len(shown) > _SHOW_START + _SHOW_END:
            shown = f'{shown[:_SHOW_START]}\n[... lược bớt đoạn giữa ...]\n{shown[-_SHOW_END:]}'
        result = {'ok': self.ok, 'exit_code': self.code, 'seconds': self.seconds, 'output': shown}
        if self.timed_out:
            result['error'] = (
                'Hết thời gian cho phép nên đã dừng lại. Lần đầu máy phải tải Wrangler nên có thể '
                'lâu. Hãy mở địa chỉ trang xem đã đổi chưa, rồi chạy lại với timeout_s lớn hơn '
                '(tối đa 900 giây).'
            )
        return result


class Job:
    """One tool call: one clock for every program it starts, and one way to stop them all."""

    def __init__(self, seconds: float):
        self.ends = time.monotonic() + seconds
        self.cancelled = threading.Event()
        self.token = ''

    def use(self, account: Account) -> Account:
        self.token = account.token
        return account

    def clean(self, value):
        """Take the token out of anything on its way back to the caller."""
        if isinstance(value, dict):
            return {key: self.clean(item) for key, item in value.items()}
        if isinstance(value, list):
            return [self.clean(item) for item in value]
        if isinstance(value, str) and self.token:
            return value.replace(self.token, '[đã che]')
        return value

    def run(self, program: str, args: list, cwd, extra_env=None, at_most=math.inf) -> Run:
        exe = _program(program)
        env = {k: v for k, v in os.environ.items() if k.upper() in _PASSED_ON}
        env.update(FORCE_COLOR='0', NPM_CONFIG_UPDATE_NOTIFIER='false', **(extra_env or {}))
        began = time.monotonic()
        ends = min(self.ends, began + at_most)
        if began >= ends or self.cancelled.is_set():
            return Run(None, 0.0, '', True)
        try:
            proc = subprocess.Popen(
                [exe, *args],
                cwd=str(cwd),
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                creationflags=winproc.no_window(),
                start_new_session=os.name != 'nt',
            )
        except OSError as exc:
            raise Stop(f'Không mở được lệnh {program} trên máy ({exc}). {GET_NODE}') from exc
        output, stopped = _Tail(proc.stdout), False
        while proc.poll() is None and not stopped:
            stopped = self.cancelled.is_set() or time.monotonic() >= ends
            if not stopped:
                with contextlib.suppress(subprocess.TimeoutExpired):
                    proc.wait(0.2)
        if stopped:
            _kill_all(proc)
            with contextlib.suppress(subprocess.TimeoutExpired):
                proc.wait(5)
        # A leftover grandchild can hold the pipe open; do not wait for it beyond a moment.
        output.thread.join(3)
        if output.thread.is_alive():
            _kill_all(proc)
        text = self.clean(_TERMINAL_CODES.sub('', output.text())).strip()
        took = round(time.monotonic() - began, 1)
        return Run(None if stopped else proc.returncode, took, text, stopped)

    def wrangler(self, args: list, cwd, account: Account | None) -> Run:
        """`account` None means the command gets no credentials at all."""
        env = {'WRANGLER_SEND_METRICS': 'false', 'WRANGLER_SEND_ERROR_REPORTS': 'false'}
        if account:
            env['CLOUDFLARE_API_TOKEN'] = account.token
            if account.number:
                env['CLOUDFLARE_ACCOUNT_ID'] = account.number
        return self.run('npx', ['--yes', WRANGLER, *args], cwd, env)


_LIVE_HOST = re.compile(r'https://((?:[a-z0-9-]+\.)+(?:workers|pages)\.dev)(?!\.?[\w-])', re.IGNORECASE)
_OWN_DOMAIN = re.compile(r'^\s*((?:[a-z0-9-]+\.)+[a-z]{2,})\s+\(custom domain\b', re.IGNORECASE | re.MULTILINE)


def _published(run: Run) -> dict:
    """The run's report, plus the addresses visitors can open now that it succeeded."""
    result = run.report()
    hosts = _LIVE_HOST.findall(run.text) + _OWN_DOMAIN.findall(run.text) if run.ok else []
    if hosts:
        result['urls'] = [f'https://{host}' for host in dict.fromkeys(h.lower() for h in hosts)]
    return result


# ---- Reading arguments ----


def _yes(value, default: bool) -> bool:
    if value is None or value == '':
        return default
    # Models sometimes send the word instead of the boolean.
    return str(value).strip().lower() not in ('false', '0', 'no', 'off')


def _seconds(value) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return 600.0
    return 600.0 if math.isnan(number) else min(max(number, 30.0), 900.0)


def _safe_word(value, pattern: str, complaint: str) -> str:
    """cmd.exe reads npx.cmd's arguments a second time, so only plain characters may pass."""
    word = str(value or '').strip()
    if not re.fullmatch(pattern, word):
        raise Stop(f'{complaint} Bạn đang ghi: "{word[:120]}".')
    return word


# ---- The three jobs ----


def _node_trouble(job: Job, report: dict) -> str | None:
    try:
        # One slow machine should not spend the whole time limit on this small question.
        run = job.run('node', ['--version'], tempfile.gettempdir(), at_most=20)
        version = re.search(r'v?(\d+)\.(\d+)\.(\d+)\S*', run.text) if run.ok else None
        if not version:
            return f'Có Node.js nhưng hỏi phiên bản không được. {GET_NODE}'
        report['node'] = version[0]
        if tuple(map(int, version.groups())) < NODE_NEEDED:
            needed = '.'.join(map(str, NODE_NEEDED))
            return f'Node.js {version[0]} đã cũ, Wrangler cần bản {needed} trở lên. {GET_NODE}'
        _program('npx')
    except Stop as stop:
        return str(stop)
    return None


def inspect_machine(job: Job, args: dict, land: Territory) -> dict:
    report: dict = {'ok': False, 'node': None, 'connection': None}
    # Every problem is collected, so the owner fixes them in one go.
    problems = [_node_trouble(job, report)]
    account = None
    try:
        account = job.use(open_account(args.get('account')))
        report['connection'] = {
            'name': account.name,
            'perm': account.perm,
            'deploy_allowed': account.may_publish,
            'account_id_set': bool(account.number),
        }
        if not account.may_publish:
            report['note'] = account.how_to_raise()
        account.need_token()
    except Stop as stop:
        problems.append(str(stop))

    if str(args.get('path') or '').strip():
        try:
            folder = land.folder(args['path'])
            report['project'] = {
                **describe_project(folder)[0],
                'has_package_json': (folder / 'package.json').is_file(),
            }
        except Stop as stop:
            report['project_error'] = str(stop)

    if not any(problems):
        # An empty folder: no project file nearby may change which account answers.
        with tempfile.TemporaryDirectory(prefix='naota-cf-', ignore_cleanup_errors=True) as empty:
            who = job.wrangler(['whoami'], empty, account)
        report['whoami'] = who.report()
        if not who.ok or 'not authenticated' in who.text.lower():
            problems.append(
                'Hỏi Cloudflare chưa được, xem lý do trong phần whoami. Nếu là lỗi đăng nhập thì mã '
                'khóa sai hoặc đã hết hạn: tạo mã khóa mới trên Cloudflare rồi dán lại ở trang Kết nối '
                'dữ liệu. Nếu là lỗi mạng thì kiểm tra mạng của máy và thử lại.'
            )
    problems = [p for p in problems if p]
    report['ok'] = not problems
    if problems:
        report['error'] = '\n'.join(problems)
    return report


# Lines of .assetsignore whose exact meaning is not worth working out: ranges, escapes, doubled
# slashes, `**` glued to other text, blanks at either end, nothing but slashes, odd characters.
_UNCLEAR_RULE = re.compile(r'[\[\]\\\ufeff]|//|[^/!]\*\*|\*\*[^/]|^\s|\s$|[^\S ]|^!?/*$')


def _rule_pattern(rule: str):
    """A plain .assetsignore rule as a regular expression over a path without its leading slash."""
    built = '' if '/' in rule.rstrip('/') else '(?:.*/)?'
    *outer, last = rule.strip('/').split('/')
    for step in outer:
        built += '(?:.*/)?' if step == '**' else _step_pattern(step) + '/'
    return re.compile(built + ('.+' if last == '**' else _step_pattern(last)), re.IGNORECASE)


def _step_pattern(step: str) -> str:
    return re.escape(step).replace(r'\*', '[^/]*').replace(r'\?', '[^/]')


def _left_out_by_owner(public: Path):
    """A test for paths that .assetsignore surely keeps Wrangler from uploading.

    Stricter than gitignore on purpose: an exception brings back everything it could touch, also
    inside a folder it names. A wrong "no" costs the owner a moment, a wrong "yes" leaks a password.
    """
    text = ''
    with contextlib.suppress(OSError, UnicodeError):
        text = (public / '.assetsignore').read_bytes().decode('utf-8')
    rules = []
    for line in re.split(r'\r?\n', text):
        if not line or line.startswith('#'):
            continue
        if _UNCLEAR_RULE.search(line):
            if '!' in line:
                return lambda path: False  # an exception nobody can judge may bring back anything
            continue
        hides = not line.startswith('!')
        rule = line if hides else line[1:]
        rules.append((_rule_pattern(rule), rule.endswith('/'), hides))

    def left_out(path: str) -> bool:
        folders = [str(parent) for parent in PurePosixPath(path).parents][:-1]
        hidden = False
        for pattern, folders_only, hides in rules:  # the last rule that fits decides
            if any(map(pattern.fullmatch, folders if folders_only else [path, *folders])):
                hidden = hides
        return hidden

    return left_out


def _guard_assets(land: Territory, folder: Path, settings: dict, env: str):
    """A Worker can carry a public folder too, and the config may point it anywhere."""
    per_env = settings.get('env')
    chosen = per_env.get(env) if isinstance(per_env, dict) else None
    assets = _assets_folder(chosen) or _assets_folder(settings)
    if not assets:
        return
    try:
        public = (folder / assets).resolve()
    except (OSError, ValueError, RuntimeError):
        return
    if not land.allows(public):
        raise Stop(
            f'Chưa đăng gì. Tệp cấu hình của dự án muốn đăng thư mục "{assets}" ({public}). Thư mục đó '
            'nằm ngoài bộ não và ngoài các thư mục làm việc, nên NAOTA chưa được phép đăng. Trước đây có '
            'thể vẫn đăng được, nay NAOTA chặn lại để không đăng nhầm tệp khác trên máy.\n'
            'Cách làm tiếp, chọn một:\n'
            '1. Thư mục đó đúng là trang web của bạn: mở trang Coding, thêm thư mục cha chứa cả nó lẫn dự '
            'án này, rồi đăng lại.\n'
            '2. Chép trang web vào một thư mục con của dự án, ví dụ public, rồi sửa mục assets trong tệp '
            'cấu hình thành "./public".'
        )
    left_out = _left_out_by_owner(public)
    _refuse_secrets(
        [path for path in land.look_through(public).secrets if not left_out(path)],
        f'Chuyển tệp đó ra khỏi thư mục "{assets}" rồi đăng lại.',
        f'Để tệp ở nguyên chỗ, nhưng bảo Cloudflare bỏ qua: trong thư mục "{assets}", tạo tệp tên '
        '.assetsignore, ghi hai dòng .env* và .dev.vars* rồi đăng lại. Tệp này có sẵn thì thêm hai dòng '
        'đó vào cuối và xóa các dòng bắt đầu bằng dấu chấm than.',
        'Dựng trang web vào một thư mục con riêng, ví dụ dist, sửa mục assets trong tệp cấu hình trỏ vào '
        'đó, rồi đăng lại.',
    )


def _install_packages(job: Job, folder: Path) -> dict | None:
    """None when the project is ready, otherwise what to tell the caller."""
    if not (folder / 'package.json').is_file() or (folder / 'node_modules').exists():
        return None
    command = 'ci' if (folder / 'package-lock.json').is_file() else 'install'
    run = job.run('npm', [command, '--no-audit', '--no-fund'], folder)
    if run.ok:
        return None
    return {
        **run.report(),
        'step': f'npm {command}',
        'hint': 'Chưa có gì được đăng lên. Phải cài xong các gói mà dự án cần rồi mới đăng được. '
        'Xem lỗi trong output, sửa rồi chạy lại.',
    }


def ship_worker(job: Job, args: dict, land: Territory) -> dict:
    env = str(args.get('env') or '').strip()
    if env:
        _safe_word(
            env,
            r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}',
            'Tên môi trường (env) chỉ gồm chữ không dấu, số, dấu _ và dấu gạch ngang, tối đa 64 ký tự.',
        )
    rehearsal = _yes(args.get('dry_run'), False)
    folder = land.folder(args.get('path'))
    project, settings = describe_project(folder)
    if not project['config']:
        raise Stop(
            f'Thư mục này chưa phải dự án Worker: thiếu một trong các tệp {", ".join(CONFIG_NAMES)}. '
            'Nếu chỉ là trang web tĩnh thì đăng bằng cf_pages_deploy.'
        )
    account = job.use(open_account(args.get('account')))
    if not rehearsal:
        account.need_publish_right()
        _guard_assets(land, folder, settings, env)
    _program('npx')

    result = {'dry_run': rehearsal, **project, 'account': account.name}
    if _yes(args.get('install'), True):
        if failure := _install_packages(job, folder):
            return {**result, **failure}
    command = ['deploy', *(['--env', env] if env else [])]
    if rehearsal:
        # A rehearsal only bundles, so it never gets the token either.
        return {**result, **job.wrangler([*command, '--dry-run'], folder, None).report()}
    return {**result, **_published(job.wrangler(command, folder, account))}


def _project_missing(run: Run, project: str) -> bool:
    """Wrangler 4.107 and later name the project; older ones print a code or a general sentence."""
    said = rf'pages project "{re.escape(project)}" does not exist|\b8000007\b|project not found|could not find project'
    return not run.ok and not run.timed_out and bool(re.search(said, run.text, re.IGNORECASE))


def ship_pages(job: Job, args: dict, land: Territory) -> dict:
    project = _safe_word(
        str(args.get('project_name') or '').lower(),
        r'[a-z0-9][a-z0-9-]{0,57}',
        'Tên dự án (project_name) chỉ gồm chữ không dấu, số và dấu gạch ngang, bắt đầu bằng chữ hoặc '
        'số, tối đa 58 ký tự. Ví dụ: tiem-banh-an.',
    )
    # Left out, Wrangler would take the branch of whatever git repository surrounds the folder.
    branch = _safe_word(
        str(args.get('branch') or '').strip() or 'main',
        r'[A-Za-z0-9][A-Za-z0-9._/-]{0,99}',
        'Tên nhánh (branch) chỉ gồm chữ không dấu, số và các dấu . _ / -, tối đa 100 ký tự. Bỏ trống '
        'là đăng bản chính.',
    )
    folder = land.folder(args.get('path'))
    account = job.use(open_account(args.get('account')))
    account.need_publish_right()
    contents = land.look_through(folder)
    if not contents.files:
        raise Stop('Thư mục này chưa có tệp nào để đăng. Hãy bỏ các tệp của trang web vào rồi thử lại.')
    _refuse_secrets(
        contents.secrets,
        'Chuyển tệp đó ra ngoài thư mục trang web rồi đăng lại.',
        'Để tệp ở nguyên chỗ, dựng hoặc chép trang web vào một thư mục con, ví dụ dist, rồi đăng thư mục '
        'con đó. Giữ tên dự án cũ thì địa chỉ web không đổi.',
    )

    result = {
        'project_name': project,
        'branch': branch,
        'project_created': False,
        'dir': str(folder),
        'account': account.name,
    }
    if not any((folder / name).exists() for name in ('index.html', '_worker.js')):
        result['warning'] = (
            'Ngay trong thư mục này không có index.html. Người mở địa chỉ chính có thể thấy trang báo '
            'không tìm thấy.'
        )
    # Running inside the folder and naming it "." keeps its real name off the command line.
    publish = ['pages', 'deploy', '.', '--project-name', project, '--branch', branch, '--commit-dirty=true']
    run = job.wrangler(publish, folder, account)
    if _project_missing(run, project):
        create = ['pages', 'project', 'create', project, '--production-branch', 'main']
        made = job.wrangler(create, folder, account)
        if not made.ok:
            return {**result, **made.report(), 'step': 'pages project create'}
        result['project_created'] = True
        run = job.wrangler(publish, folder, account)
    return {**result, **_published(run)}


# ---- Handing the jobs to NAOTA ----


def _failure(text: str) -> dict:
    return {'ok': False, 'error': text}


def _tool(work):
    def perform(job: Job, args: dict, brain) -> str:
        try:
            result = work(job, args, Territory(brain))
        except Stop as stop:
            result = _failure(str(stop))
        except Exception as exc:
            # The name only: the message of an unforeseen error could quote anything.
            result = _failure(f'Lỗi ngoài dự kiến ({type(exc).__name__}). Hãy thử lại sau ít phút.')
        return json.dumps(job.clean(result), ensure_ascii=False)

    async def handler(args, ctx):
        args = args or {}
        job = Job(_seconds(args.get('timeout_s')))
        answer = concurrent.futures.Future()
        context = contextvars.copy_context()

        def in_thread():
            text = context.run(perform, job, args, ctx.vault_root)
            with contextlib.suppress(concurrent.futures.InvalidStateError):  # nobody waits any more
                answer.set_result(text)

        # Its own daemon thread: a deploy may take minutes, and the server's shared threads are few.
        threading.Thread(target=in_thread, name='cloudflare-deploy', daemon=True).start()
        try:
            return await asyncio.wrap_future(answer)
        finally:
            job.cancelled.set()

    return handler


def _schema(required=(), **fields) -> dict:
    fields['account'] = (
        'string',
        'Kết nối Cloudflare cần dùng: ghi tên hoặc mã của nó như trong danh sách kết nối. Bỏ trống là '
        'kết nối mặc định.',
    )
    fields['timeout_s'] = (
        'number',
        'Số giây chờ cho cả việc này. Mặc định 600, ít nhất 30, tối đa 900.',
    )
    return {
        'type': 'object',
        'properties': {k: {'type': kind, 'description': text} for k, (kind, text) in fields.items()},
        'required': list(required),
    }


def register(ctx):
    place = 'tính từ gốc bộ não, hoặc đường dẫn đầy đủ của thư mục làm việc ở trang Coding.'
    ctx.register_tool(
        'cf_deploy_check',
        'Kiểm tra máy và tài khoản đã sẵn sàng đưa web lên Cloudflare chưa: Node.js, kết nối, mức '
        'quyền, mã khóa thuộc tài khoản nào. Không thay đổi gì. Dùng trước lần đăng đầu tiên hoặc khi '
        'đăng bị lỗi.',
        _tool(inspect_machine),
        schema=_schema(path=('string', f'Thư mục dự án muốn xem thử, {place} Có thể bỏ trống.')),
        min_mode='readonly',
    )
    ctx.register_tool(
        'cf_worker_deploy',
        'Đưa một dự án Worker (thư mục có tệp cấu hình wrangler) lên Cloudflare. Bản mới thay bản đang '
        'chạy cùng tên. dry_run=true chỉ đóng gói thử, không đăng. Chỉ nói đã xong khi ok là true.',
        _tool(ship_worker),
        schema=_schema(
            ['path'],
            path=('string', f'Thư mục dự án, {place}'),
            env=('string', 'Tên môi trường khai trong tệp cấu hình. Bỏ trống là bản chính.'),
            dry_run=('boolean', 'true: chỉ đóng gói thử, không đăng gì lên mạng.'),
            install=('boolean', 'Tự cài các gói dự án cần khi chưa có. Mặc định true.'),
        ),
        min_mode='full',
    )
    ctx.register_tool(
        'cf_pages_deploy',
        'Đưa một thư mục web tĩnh (HTML, ảnh, CSS) lên Cloudflare Pages và trả về địa chỉ mở được. Dự '
        'án chưa có thì tự tạo. Dự án đã có thì trang đang chạy bị thay. Chỉ nói đã xong khi ok là true.',
        _tool(ship_pages),
        schema=_schema(
            ['path', 'project_name'],
            path=('string', f'Thư mục chứa trang web đã làm xong, {place}'),
            project_name=(
                'string',
                'Tên dự án Pages, cũng là phần đầu của địa chỉ web. Chữ không dấu, số, gạch ngang.',
            ),
            branch=('string', 'Bỏ trống để đăng bản chính. Ghi tên khác, ví dụ xem-thu, để có bản xem trước.'),
        ),
        min_mode='full',
    )

"""What was shown and what was sent, on disk.

previews/  one file per preview; confirming one renames its file, so one caller only can win
orders/    one file per attempt to create an order, written and flushed before the request leaves"""

import contextlib
import hashlib
import json
import os
import re
import secrets
from dataclasses import dataclass
from pathlib import Path

from .mang import Stop, san, text

PREVIEW_LIFE = 30 * 60
SAME_AGAIN = 30 * 60
SAME_CODE_AGAIN = 30 * 86400
KEEP_FINISHED = 90 * 86400
_FINISHED = ("done", "refused", "closed")
_FILE = re.compile(r"([0-9a-f]{40})-([0-9]{4,})\.json")


# --- files -------------------------------------------------------------------------------------------------------
def _pour(handle, record):
    handle.write(json.dumps(record, ensure_ascii=False).encode("utf-8"))
    handle.flush()
    os.fsync(handle.fileno())


def _flush_folder(folder):
    if os.name == "posix":   # there, a new name in a folder needs its own flush
        spot = os.open(folder, os.O_RDONLY)
        try:
            os.fsync(spot)
        finally:
            os.close(spot)


def write_new(path, record):
    """True for the one caller that created the file. Any other trouble raises OSError."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        spot = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0))
    except FileExistsError:
        return False
    try:
        with os.fdopen(spot, "wb") as handle:
            _pour(handle, record)
        _flush_folder(path.parent)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(path)
        raise
    return True


def _rewrite(path, record):
    part = path.with_name(f"{path.name}.{secrets.token_hex(4)}.part")
    try:
        with open(part, "wb") as handle:
            _pour(handle, record)
    except OSError:   # a full disk: the old text stays, and with it the block
        with contextlib.suppress(OSError):
            os.unlink(part)
        raise
    for turn in range(6):
        try:
            os.replace(part, path)
            return
        except PermissionError:   # Windows, while somebody is reading it
            if turn == 5:
                with contextlib.suppress(OSError):
                    os.unlink(part)
                raise
            san.nap(0.05)


def _number(value):
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


# --- names of orders ------------------------------------------------------------------------------------------------
def _digest(value):
    return hashlib.sha256(json.dumps(value).encode()).hexdigest()[:40]


def content_name(shop, person, goods, code):
    """The same supplier, customer, goods with quantities and foreign code give the same name. This
    format is on customers' disks since 1.1.4."""
    totals = {}
    for variant, quantity in goods:
        totals[str(variant)] = totals.get(str(variant), 0) + int(quantity)
    return _digest([shop, person, [[v, totals[v]] for v in sorted(totals)], code.lower()])


def sale_name(shop, goods, code):
    """One sale of another marketplace, however its buyer was written down. Empty without a code."""
    return content_name(shop, "", goods, code) if code else ""


def person_name(shop, person):
    return _digest([shop, person]) if person else ""


def proved_different(one, other):
    """Two seller accounts are different only when something says so and nothing says otherwise."""
    one, other = (a if isinstance(a, dict) else {} for a in (one, other))
    ids = [text(a.get("id")) for a in (one, other)]
    claims = [a.get("claims") if isinstance(a.get("claims"), dict) else {} for a in (one, other)]
    signs = [ids[0] == ids[1]] if all(ids) else []
    signs += [str(claims[0][name]) == str(claims[1][name]) for name in claims[0].keys() & claims[1].keys()]
    return bool(signs) and not any(signs)


# --- the ledger -----------------------------------------------------------------------------------------------------------
@dataclass
class Attempt:
    path: Path
    content: str
    number: int
    record: dict
    state: str       # sending, unknown, done, refused, closed; damaged files count as unknown
    at: float

    @property
    def open(self):
        return self.state not in _FINISHED

    @property
    def finished_at(self):
        return _number(self.record.get("done_at")) or self.at

    def settle(self, state, **more):
        record = {**self.record, "state": state, "done_at": san.now(), **more}
        _rewrite(self.path, record)
        self.record, self.state = record, state


@dataclass
class View:
    """The folder as one decision saw it: what concerns the order, and the state of every file looked at."""

    attempts: list
    states: dict

    def open_for(self, seller):
        return [a for a in self.attempts if a.open and not proved_different(a.record.get("account"), seller)]

    def done_for(self, seller):
        return [a for a in self.attempts if a.state == "done" and not proved_different(a.record.get("account"), seller)]


def surely_same(draft, attempt):
    return attempt.content in draft.names or bool(draft.sale) and attempt.record.get("sale") == draft.sale


def maybe_same_sale(draft, attempt):
    """A record from before `sale` was written down, with our supplier and our foreign code. Its file name
    hides who bought what, so it cannot be told apart from our sale and must be treated as if it were."""
    record = attempt.record
    return (bool(draft.sale) and "sale" not in record and text(record.get("shop")) == draft.shop_id
            and text(record.get("code")).lower() == draft.code.lower())


class Ledger:
    def __init__(self, folder):
        self.folder = Path(folder) / "orders"
        self._settled = {}   # finished records never change again, so one reading per call is enough

    def _read(self, path, content, number):
        if path.name in self._settled:
            return self._settled[path.name]
        try:
            record = json.loads(path.read_text("utf-8"))
            record = record if isinstance(record, dict) else {}
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            record = {}
        at = _number(record.get("at"))
        if at is None:
            try:
                at = path.stat().st_mtime
            except OSError:
                at = san.now()
        found = Attempt(path, content, number, record, text(record.get("state")) or "unknown", at)
        if not found.open:
            self._settled[path.name] = found
        return found

    def attempts(self, names=None):
        """All attempts, or those whose content is one of `names`, oldest first."""
        if not self.folder.is_dir():
            return []
        found = []
        for path in sorted(self.folder.iterdir()):
            name = _FILE.fullmatch(path.name)
            if name and (names is None or name[1] in names):
                found.append(self._read(path, name[1], int(name[2])))
        return [a for a in found if a]

    def look(self, draft):
        """Everything that may be this very order. With a foreign code all files are read, because the
        same sale may have been written down under another buyer; a damaged file is noted too."""
        seen = self.attempts(None if draft.sale else draft.names)
        ours = [a for a in seen if surely_same(draft, a) or maybe_same_sale(draft, a)]
        return View(ours, {a.path.name: a.state for a in seen if a in ours or not a.record})

    def open_nearby(self, draft, seller):
        """Unclear attempts of this order, or of the same customer at the same supplier."""
        ours = {a.path.name for a in self.look(draft).attempts}
        return [a for a in self.attempts() if a.open and (a.path.name in ours or a.record.get("who") in draft.whos)
                and not proved_different(a.record.get("account"), seller)]

    def known_orders(self):
        """Ids and codes of orders this ledger has already accounted for."""
        known = set()
        for a in self.attempts():
            if a.state == "done":
                known |= {text(a.record.get("order_id")), text(a.record.get("ma_don"))}
        return known - {""}

    def claim(self, draft, record, view):
        """The new attempt, or None when the folder is no longer what the decision was based on.

        The number follows from `view`, not from a new look: whoever decided on the same view wants the
        same file, and only one can create it. Whoever decided on another view is found by looking
        again once our file is there, and since both sides do that, at least one gives way."""
        content = draft.content
        number = max((int(m[2]) for m in map(_FILE.fullmatch, view.states) if m[1] == content), default=0) + 1
        path = self.folder / f"{content}-{number:04d}.json"
        if san.get("_write_new")(path, record) is not True:
            return None
        mine = Attempt(path, content, number, record, "sending", record["at"])
        try:
            now = self.look(draft).states
        except OSError:
            now = {}
        moved = path.name not in now or any(view.states.get(n) != s for n, s in now.items() if n != path.name)
        lost = any(n not in now for n, s in view.states.items() if s not in _FINISHED)
        if moved or lost:
            with contextlib.suppress(OSError):
                mine.settle("refused")   # if this fails, our file goes on blocking: nothing is sent either way
            return None
        return mine

    def tidy(self):
        """Finished records go after 90 days. Open and damaged ones stay for good."""
        for a in self.attempts():
            if not a.open and san.now() - a.finished_at > KEEP_FINISHED:
                with contextlib.suppress(OSError):
                    a.path.unlink()


# --- previews ----------------------------------------------------------------------------------------------------------------
class Previews:
    def __init__(self, folder):
        self.folder = Path(folder) / "previews"

    def keep(self, parts, account):
        """parts: what the person was shown, in named pieces. Only digests are stored."""
        self._tidy()
        token = secrets.token_hex(8)
        write_new(self.folder / f"{token}.json", {"at": san.now(), "account": account, "parts": self.digests(parts)})
        return token

    def drop(self, token):
        with contextlib.suppress(OSError):
            (self.folder / f"{token}.json").unlink()

    @staticmethod
    def digests(parts):
        return {name: _digest(value) for name, value in parts.items()}

    def _all(self):
        found = []
        for path in self.folder.glob("*.json") if self.folder.is_dir() else ():
            try:
                record = json.loads(path.read_text("utf-8"))
                found.append((float(record["at"]), path, record))
            except (OSError, ValueError, KeyError, TypeError):
                continue
        return sorted(found, key=lambda row: row[0], reverse=True)

    def find(self, token, parts, account):
        """The file of the preview that shows exactly this, or Stop saying what is different."""
        wanted, now = self.digests(parts), san.now()
        rows = [r for r in self._all() if not token or r[1].stem == token]
        if not rows:
            raise Stop("Chưa gửi đơn, vì chưa có bản xem trước nào còn dùng được. Mỗi bản xem trước chỉ xác nhận được một lần. "
                       "Hãy gọi lại không kèm confirm để xem trước, đọc cho người dùng nghe, rồi mới xác nhận.")
        mine = [r for r in rows if r[2].get("account") == account]
        if not mine:
            raise Stop("Chưa gửi đơn, vì bản xem trước này thuộc tài khoản TTS Dropship khác. Hãy xem trước lại.")
        live = [r for r in mine if -60 <= now - r[0] <= PREVIEW_LIFE]
        if not live:
            raise Stop("Chưa gửi đơn, vì bản xem trước đã quá 30 phút. Giá và phí có thể đã đổi, hãy xem trước lại.")
        for _, path, record in live:
            if record.get("parts") == wanted:
                return path
        shown = live[0][2].get("parts") or {}
        changed = [name for name in {**shown, **wanted} if shown.get(name) != wanted.get(name)]
        raise Stop(f"Chưa gửi đơn, vì nội dung đã khác bản xem trước ở phần: {', '.join(changed)}. Hãy xem trước lại, đọc cho "
                   "người dùng nghe rồi mới xác nhận.")

    @staticmethod
    def spend(path):
        """True once per preview, whoever asks and from whichever process."""
        used = path.with_name(f"{path.stem}.{secrets.token_hex(4)}.used")
        try:
            os.rename(path, used)
        except OSError:
            return False
        with contextlib.suppress(OSError):
            used.unlink()
        return True

    def _tidy(self):
        for path in list(self.folder.iterdir()) if self.folder.is_dir() else ():
            with contextlib.suppress(OSError):
                if path.suffix != ".json" or san.now() - path.stat().st_mtime > 86400:
                    path.unlink()

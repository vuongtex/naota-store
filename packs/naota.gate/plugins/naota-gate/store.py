"""Files of the gate: the book of connections, the chosen level and the signing key."""
import contextlib
import json
import os
import secrets
import sys
import threading
import time
import types
from pathlib import Path

SECTIONS = ("clients", "tokens", "yeu_cau", "ma")
LEVELS = ("full", "auto", "suggest")


def _lock_holder():
    holder = types.ModuleType("naota_gate_lock")
    holder.lock = threading.RLock()
    return holder


# Kept outside our own package on purpose: when the core reloads the plugin, a request still running
# in the old copy and one in the new copy must wait for each other.
LOCK = sys.modules.setdefault("naota_gate_lock", _lock_holder()).lock


class Damaged(ValueError):
    """The file exists but does not hold what we wrote."""


def _load(path: Path):
    """The JSON object in `path`, or None when there is no such file."""
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return None
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except (ValueError, RecursionError) as broken:
        raise Damaged(path.name) from broken
    if not isinstance(data, dict):
        raise Damaged(path.name)
    return data


def _save(path: Path, data: dict) -> None:
    """Write beside the target and swap, so a crash leaves either the old file or the new one."""
    draft = path.with_name(f"{path.name}.{secrets.token_hex(4)}.tmp")
    handle = os.open(draft, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(json.dumps(data, separators=(",", ":")).encode("ascii"))
            out.flush()
            os.fsync(out.fileno())
        _swap(draft, path)
    except BaseException:
        with contextlib.suppress(OSError):
            draft.unlink()
        raise


def _swap(draft: Path, path: Path) -> None:
    # On Windows a virus scanner or backup tool may hold the target for a moment.
    for pause in (0.02, 0.05, 0.1, 0.2, 0.4):
        try:
            return os.replace(draft, path)
        except PermissionError:
            time.sleep(pause)
    os.replace(draft, path)


class Store:
    def __init__(self, folder):
        folder = Path(folder)
        self._book = folder / "kho.json"
        self._level = folder / "cai-dat.json"
        self._key = folder / "khoa.json"

    # --- connections

    def read(self) -> dict:
        with LOCK:
            try:
                return _shaped(_load(self._book))
            except Damaged:
                return _shaped(None)

    @contextlib.contextmanager
    def change(self):
        """Hand out the book for editing and save it afterwards, but only if something changed."""
        with LOCK:
            try:
                book = _shaped(_load(self._book))
            except Damaged:
                # Keep the evidence; somebody may still be able to repair it by hand.
                os.replace(self._book, self._book.with_name(f"kho.json.hong-{int(time.time())}"))
                book = _shaped(None)
            before = json.dumps(book)
            yield book
            if json.dumps(book) != before:
                _save(self._book, book)

    # --- what outside AIs may do

    def level(self) -> str:
        with LOCK:
            try:
                chosen = (_load(self._level) or {}).get("muc_quyen")
            except Damaged:
                # The owner did choose something once. Not knowing what, give the least.
                return "suggest"
        return chosen if chosen in LEVELS else "full"

    def set_level(self, level: str) -> None:
        with LOCK:
            try:
                settings = _load(self._level) or {}
            except Damaged:
                settings = {}
            settings["muc_quyen"] = level
            _save(self._level, settings)

    # --- key that signs client ids

    def signing_key(self) -> bytes:
        with LOCK:
            with contextlib.suppress(Damaged, TypeError, ValueError):
                key = bytes.fromhex((_load(self._key) or {}).get("ky_ten"))
                if len(key) >= 32:
                    return key
            return self.new_signing_key()

    def new_signing_key(self) -> bytes:
        with LOCK:
            key = secrets.token_bytes(32)
            _save(self._key, {"ky_ten": key.hex()})
            return key


def _shaped(book) -> dict:
    """Every section present and holding only rows, whatever an old or edited file looks like."""
    book = book or {}
    for name in SECTIONS:
        rows = book.get(name)
        rows = rows if isinstance(rows, dict) else {}
        book[name] = {key: row for key, row in rows.items() if isinstance(row, dict)}
    return book

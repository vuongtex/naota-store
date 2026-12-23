"""Keeping photos in the brain: `<attachments>/zalo/<chat>/<YYYYMMDD-HHMMSS>_<message>.<ext>`.

Customers link to these files from their notes, so the layout does not change.
"""

import hashlib
import os
import re
from pathlib import Path

import localefmt

from ..khung.gio import show

_STAMP = '%Y%m%d-%H%M%S'
_FOLDER = re.compile(r'(?:\d+\s*[-_.]\s*)?attachments', re.I)


def _safe_part(text, fallback):
    """Letters, digits, dash and underscore only: such a name cannot leave its folder."""
    return re.sub(r'[^0-9A-Za-z_-]+', '', text)[:80] or fallback


class Shelf:
    """The folder of one chat."""

    def __init__(self, brain, chat):
        self.brain = Path(brain).resolve()
        # Same choice as core: whichever spelling of the attachments folder the brain already uses.
        names = (e for e in os.listdir(self.brain) if _FOLDER.fullmatch(e.strip()) and (self.brain / e).is_dir())
        self.folder = self.brain / next(names, 'attachments') / 'zalo' / _safe_part(chat, 'chat')

    @staticmethod
    def _tail(message):
        return _safe_part(message.id, 'anh' + hashlib.sha256(message.link.encode()).hexdigest()[:12])

    def find(self, message):
        """The copy saved earlier. Only the message id counts: older versions stamped names with another clock."""
        shape = re.compile(rf'\d{{8}}-\d{{6}}_{re.escape(self._tail(message))}\.\w+')
        if not self.folder.is_dir():
            return None
        kept = (p for p in sorted(self.folder.iterdir()) if shape.fullmatch(p.name) and p.suffix != '.tmp')
        return next((p for p in kept if p.stat().st_size), None)

    def put(self, message, data, kind):
        stamp = show(message.at, _STAMP) or localefmt.now().strftime(_STAMP)
        self.folder.mkdir(parents=True, exist_ok=True)
        path = self.folder / f'{stamp}_{self._tail(message)}.{kind}'
        half = path.with_suffix('.tmp')
        try:
            half.write_bytes(data)
            half.replace(path)
        finally:
            half.unlink(missing_ok=True)
        return path

    def relative(self, path):
        return path.relative_to(self.brain).as_posix()

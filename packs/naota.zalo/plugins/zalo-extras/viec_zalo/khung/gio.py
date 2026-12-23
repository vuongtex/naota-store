"""Clock work, always on the owner's clock and never on the server's."""

import re
from datetime import datetime, timezone

import localefmt

from .o_nhap import Refusal

_WALL = re.compile(r'(\d{4})-(\d\d)-(\d\d)(?:\s+|T)(\d\d):(\d\d)')


def seconds_of(stamp):
    """Epoch seconds from a stamp Zalo may write in seconds or in milliseconds; 0 when unusable."""
    try:
        value = float(stamp or 0)
    except (TypeError, ValueError):
        return 0.0
    return value / 1000 if value > 1e11 else value


def show(seconds, pattern):
    """An instant written on the owner's clock, '' when unknown."""
    try:
        return datetime.fromtimestamp(seconds, localefmt.tz()).strftime(pattern) if seconds else ''
    except (ValueError, OverflowError, OSError):  # a stamp no calendar has
        return ''


def coming_moment(text):
    """The future instant the owner means by `YYYY-MM-DD HH:mm`."""
    form = _WALL.fullmatch(text.strip())
    if not form:
        raise Refusal(f"Chưa rõ giờ '{text[:40]}'. Hãy ghi đủ ngày và giờ, dạng YYYY-MM-DD HH:mm.")
    zone = localefmt.tz()
    try:
        moment = datetime(*map(int, form.groups()), tzinfo=zone)
        # In a zone with summer time some wall times never happen; they do not survive the round trip.
        back = moment.astimezone(timezone.utc).astimezone(zone)
        real = back.replace(tzinfo=None) == moment.replace(tzinfo=None)
    except (ValueError, OverflowError):
        real = False
    if not real:
        raise Refusal(f"Không có ngày giờ '{text}' trên lịch. Hãy kiểm lại.")
    if moment <= localefmt.now():
        raise Refusal(f"Đồng hồ của chủ đang là {localefmt.now():%Y-%m-%d %H:%M}, nên không hẹn lùi về '{text}' được.")
    return moment

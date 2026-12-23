"""Reading Zalo's answers, whose shape shifts between versions. Nothing here raises."""

import json


def as_dict(value):
    return value if isinstance(value, dict) else {}


def as_list(value):
    return value if isinstance(value, list) else []


def first(source, *keys):
    """The first non-empty value among `keys`, as text."""
    source = as_dict(source)
    for key in keys:
        value = source.get(key)
        if value not in (None, '', [], {}):
            return str(value).strip()
    return ''


def number(value):
    try:
        return int(float(str(value)))
    except (ValueError, OverflowError):
        return 0


def find_id(data, *keys):
    """An id under one of `keys`, at the top or inside a nested answer."""
    rest = [data]
    while rest:
        item = rest.pop(0)
        found = first(item, *keys)
        if found:
            return found
        rest += list(item.values()) if isinstance(item, dict) else as_list(item)
    return ''


def cut(text, most):
    return text if len(text) <= most else text[:most] + ' ... (đã cắt bớt)'


# NAOTA's job ledger keeps 2000 characters of a reply; half of it is left for the fields that matter more.
_RAW_MOST = 1000


def brief(data, most=_RAW_MOST):
    """Zalo's own answer for the record: whole when small, a cut text when large."""
    if data in (None, ''):
        return 'Zalo đã nhận'
    text = json.dumps(data, ensure_ascii=False, default=str)
    return data if len(text) <= most else cut(text, most)


def person_name(profile):
    return first(profile, 'display_name', 'displayName', 'dName', 'zalo_name', 'zaloName')

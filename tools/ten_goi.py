"""Checker for `plan-names.json`, the table of subscription plan names.

What the file is for: Naota shows the plan a user is on (Claude, ChatGPT through Codex, Grok,
Antigravity) on the Models page and next to the usage meter. Only Claude Code reports the
name it sells the plan under. The other CLIs report a short code, and codes lag behind
renames (Codex `prolite` is the 100 dollar plan). Keeping the table here instead of in the
app means a rename is a one-line edit in this repo, seen by every machine at its next
refresh (`server/plan_names.py` in NAOTA reads it and keeps it 6 hours).

A weekly cloud job looks for plan renames and opens a Pull Request against this file. The
store owner merges it by hand.

Shape the checker enforces (it mirrors what `plan_names.lam_sach` in NAOTA keeps):
    format          "naota-plan-names"
    format_version  1
    updated         YYYY-MM-DD
    providers       {provider: {code: name}}, provider one of NHA
    pending         {provider: {code: why}}, codes whose name is not settled yet

A code is lower-case letters, digits and `_`. A name is 1 to 40 characters of letters,
digits, spaces and `.+-`, starting with a letter or digit and ending with one or with `+`
(the rule Claude Code uses for its own plan names). A code may not be both named and
pending: a wrong name is worse than a raw code.
"""
import json
import re
from pathlib import Path

NHA = ("claude", "codex", "grok", "agy")
MA = re.compile(r"^[a-z0-9_]{1,64}$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_NAME_EXTRA = " .+-"


def ten_hop_le(value) -> bool:
    """Whether `value` is an acceptable plan name."""
    if not isinstance(value, str) or not (0 < len(value) <= 40):
        return False
    first, last = value[0], value[-1]
    if not first.isalnum():
        return False
    if len(value) > 1 and not (last.isalnum() or last == "+"):
        return False
    return all(ch.isalnum() or ch in _NAME_EXTRA for ch in value)


def _check_header(doc: dict, label: str) -> list:
    problems = []
    if doc.get("format") != "naota-plan-names":
        problems.append(f"{label}: `format` phải bằng naota-plan-names")
    if int(doc.get("format_version") or 0) != 1:
        problems.append(f"{label}: `format_version` phải bằng 1")
    if not _DATE.match(str(doc.get("updated") or "")):
        problems.append(f"{label}: `updated` phải viết dạng YYYY-MM-DD")
    return problems


def _check_table(provider: str, table, label: str) -> list:
    if provider not in NHA:
        return [f"{label}: không biết nhà cung cấp `{provider}` (chỉ nhận {', '.join(NHA)})"]
    if not isinstance(table, dict):
        return [f"{label}: providers.{provider} phải là bảng mã sang tên"]
    problems = []
    for code, name in table.items():
        if not MA.match(str(code)):
            problems.append(f"{label}: providers.{provider}: mã `{code}` không đúng mẫu")
        if not ten_hop_le(name):
            problems.append(f"{label}: providers.{provider}.{code}: tên `{name}` không đúng mẫu")
    return problems


def kiem(tep: Path) -> list:
    """All problems found in the file; an empty list means it is fine."""
    label = tep.name
    if not tep.is_file():
        return [f"{label}: không tìm thấy tệp"]
    try:
        doc = json.loads(tep.read_text(encoding="utf-8"))
    except ValueError as exc:
        return [f"{label}: JSON không đọc được ({exc})"]

    problems = _check_header(doc, label)
    providers = doc.get("providers")
    if not isinstance(providers, dict):
        problems.append(f"{label}: thiếu mục providers")
        return problems
    for provider, table in providers.items():
        problems += _check_table(provider, table, label)

    for provider, waiting in (doc.get("pending") or {}).items():
        named = providers.get(provider) or {}
        for code in (waiting or {}):
            if code in named:
                problems.append(f"{label}: `{provider}.{code}` đã có tên mà vẫn nằm trong pending")
    return problems

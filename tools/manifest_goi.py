"""Reads and rewrites `naota-pack.yaml` for the checker and the release tools.

Parsing is done by PyYAML, never by hand: an earlier home-made reader split maps on every comma,
and the store published cut-off descriptions for most packs while every check stayed green.
`BaseLoader` keeps each value as the text that was written, so version `1.10` stays "1.10".

`bump_version_line` rewrites only the top-level `version:` line, so comments and layout of a
hand-written manifest survive a release. `store_text` is what the Store card must say; the checker
compares index.json with it.
"""
import json
import re
from pathlib import Path

import yaml

MANIFEST = "naota-pack.yaml"

_VERSION_LINE = re.compile(r"^(version:[ \t]*)(['\"]?)([^'\"\s#]+)(['\"]?)(.*)$")


# NAOTA cuts longer card text in the middle of a word (packs_store.MAX_TEN, MAX_MO_TA).
TEXT_LIMITS = {"name": 120, "description": 300}


def parse_manifest_text(text: str) -> dict:
    """The manifest as a dict of strings, lists and maps. Raises ValueError when it is not one."""
    try:
        data = yaml.load(text, Loader=yaml.BaseLoader)
    except yaml.YAMLError as exc:
        raise ValueError(f"YAML không đọc được: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("manifest phải là một map YAML")
    return data


def doc_manifest(folder: Path):
    """The parsed manifest of a pack folder, or None when it is missing or unreadable."""
    path = Path(folder) / MANIFEST
    if not path.exists():
        return None
    try:
        return parse_manifest_text(path.read_text(encoding="utf-8"))
    except ValueError:
        return None


def store_text(manifest: dict) -> dict:
    """{name, description[, license]} exactly as index.json has to carry them."""
    out = {}
    for field in TEXT_LIMITS:
        value = manifest.get(field)
        if not isinstance(value, dict) or not value or not all(
                isinstance(v, str) and v.strip() for v in value.values()):
            raise ValueError(f"`{field}` phải là map ngôn ngữ, ví dụ {{vi: \"...\", en: \"...\"}}")
        out[field] = dict(value)
    if manifest.get("license"):
        out["license"] = manifest["license"]
    return out


def bump_patch(version: str) -> str:
    """1.4.2 -> 1.4.3. Refuses anything that is not three dot-separated numbers."""
    parts = str(version).split(".")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        raise ValueError(f"phiên bản `{version}` không có dạng X.Y.Z")
    major, minor, patch = (int(p) for p in parts)
    return f"{major}.{minor}.{patch + 1}"


def bump_version_line(text: str, old: str, new: str) -> str:
    """Rewrite the single top-level `version: <old>` line of a YAML text to `<new>`."""
    lines = text.split("\n")
    hits = []
    for pos, line in enumerate(lines):
        match = _VERSION_LINE.match(line.rstrip("\r"))
        if match and match.group(3) == old:
            hits.append((pos, match))
    if len(hits) != 1:
        raise ValueError(f"cần đúng một dòng `version: {old}` ở đầu dòng, thấy {len(hits)}")
    pos, match = hits[0]
    ending = "\r" if lines[pos].endswith("\r") else ""
    lines[pos] = match.group(1) + match.group(2) + new + match.group(4) + match.group(5) + ending
    return "\n".join(lines)


# What a shop owner opens the Store for comes first; specialist shelves come last. The app keeps this
# order under "recommended". Experts split from a bundle follow the packs that do a whole job.
SHELVES = ("ban-hang", "nhan-tin", "tro-ly-ai", "marketing", "mang-xa-hoi", "quang-cao", "van-phong", "sang-tao",
           "website", "nghien-cuu", "kho-ung-dung", "tai-chinh", "quan-ly", "chuyen-gia", "lap-trinh", "bao-mat", "game")


def shelf_order(packs: list) -> list:
    def place(entry):
        shelf = entry.get("category")
        return ("split_from" in entry or ".agency." in str(entry.get("id")),
                SHELVES.index(shelf) if shelf in SHELVES else len(SHELVES), str(entry.get("id")))
    return sorted(packs, key=place)


def dump_index(index: dict) -> str:
    """Serialise index.json the store's way: header keys pretty-printed, one pack per line.

    One line per pack keeps a release diff to the lines of the packs that changed, and the
    file stays plain JSON, so NAOTA reads it with json.loads like before.
    """
    head = {k: v for k, v in index.items() if k != "packs"}
    lines = ["{"]
    for key, value in head.items():
        text = json.dumps(value, ensure_ascii=False, indent=2).replace("\n", "\n  ")
        lines.append(f"  {json.dumps(key)}: {text},")
    packs = shelf_order(index.get("packs") or [])
    if not packs:
        lines.append('  "packs": []')
    else:
        lines.append('  "packs": [')
        body = [json.dumps(p, ensure_ascii=False, separators=(", ", ": ")) for p in packs]
        lines.append(",\n".join("    " + row for row in body))
        lines.append("  ]")
    lines.append("}")
    return "\n".join(lines) + "\n"

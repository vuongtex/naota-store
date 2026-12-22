"""Small reader for `naota-pack.yaml`, so the checker and the release tool need no PyYAML.

It understands exactly the shapes that occur in this repo, and nothing more:

    key: value                      plain string (quotes dropped)
    key: {vi: "A", en: "B"}         one-line map (what tu-catalog.py writes)
    key:                            followed by indented lines, which are either
      - item                          a flat list
      vi: text                        a flat map of strings
      plugins: [a, b]                 a map holding a one-line list
      skills:                         a map holding an indented list
        - skills/x

Lines that are blank or start with `#` are skipped everywhere. Anything stranger is ignored,
which shows up as a missing field in the checker rather than as a silent misreading.

`bump_version_line` rewrites only the top-level `version:` line, so comments and layout of a
hand-written manifest survive a release.
"""
import json
import re
from pathlib import Path

MANIFEST = "naota-pack.yaml"

_TOP = re.compile(r"([a-zA-Z_]+):\s*(.*)$")
_SUB = re.compile(r"\s+([a-zA-Z_]+):\s*(.*)$")
_VERSION_LINE = re.compile(r"^(version:[ \t]*)(['\"]?)([^'\"\s#]+)(['\"]?)(.*)$")


def _unquote(text: str) -> str:
    return text.strip().strip('"').strip("'")


def _item(line: str) -> str:
    """The text of a `- item` line."""
    return _unquote(line.lstrip()[2:])


def _is_item(line: str) -> bool:
    return line.lstrip().startswith("- ")


def _inline_map(text: str) -> dict:
    out = {}
    for part in text[1:-1].split(","):
        if ":" in part:
            key, val = part.split(":", 1)
            out[key.strip()] = _unquote(val)
    return out


def _inline_list(text: str) -> list:
    return [_unquote(x) for x in text[1:-1].split(",") if x.strip()]


def _block_value(lines: list):
    """Turn the indented lines under a key into a list or a map (None if nothing usable)."""
    if all(_is_item(x) or not x.strip() for x in lines):
        return [_item(x) for x in lines if x.strip()]
    result, current = {}, None
    for line in lines:
        if _is_item(line):
            if current is not None:
                bucket = result.setdefault(current, [])
                if isinstance(bucket, list):
                    bucket.append(_item(line))
            continue
        match = _SUB.match(line)
        if not match:
            continue
        current, raw = match.group(1), match.group(2).strip()
        if raw.startswith("[") and raw.endswith("]"):
            result[current] = _inline_list(raw)
        elif raw:
            result[current] = _unquote(raw)
        else:
            result[current] = []
    return result or None


def parse_manifest_text(text: str) -> dict:
    data = {}
    key, pending = None, []

    def flush():
        if key is not None and pending:
            value = _block_value(pending)
            if value is not None:
                data[key] = value

    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line[0] in " \t":
            pending.append(line)
            continue
        flush()
        pending = []
        match = _TOP.match(line)
        if not match:
            key = None
            continue
        key, raw = match.group(1), match.group(2).strip()
        if raw.startswith("{") and raw.endswith("}"):
            data[key] = _inline_map(raw)
        elif raw:
            data[key] = _unquote(raw)
    flush()
    return data


def doc_manifest(folder: Path):
    """The parsed manifest of a pack folder, or None when the folder has none."""
    path = Path(folder) / MANIFEST
    if not path.exists():
        return None
    return parse_manifest_text(path.read_text(encoding="utf-8"))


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
    packs = index.get("packs") or []
    if not packs:
        lines.append('  "packs": []')
    else:
        lines.append('  "packs": [')
        body = [json.dumps(p, ensure_ascii=False, separators=(", ", ": ")) for p in packs]
        lines.append(",\n".join("    " + row for row in body))
        lines.append("  ]")
    lines.append("}")
    return "\n".join(lines) + "\n"

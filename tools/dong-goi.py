"""Build the release zip of one pack folder and print its fingerprint.

    python tools/dong-goi.py naota.pricing

Writes `dist/<id with dots as dashes>-<version>.zip` and prints its size and sha256, ready to
go into the pack's entry in `index.json`. To bump versions and update `index.json` in one
step, use `tools/ra-ban.py` instead.

Why a script and not `zip -r`:
- `zip -r` also packs `__pycache__`, `.DS_Store` and similar junk, which changes the content
  signature from one machine to the next.
- Entry names must use `/`, also on Windows.
- The sha256 must be read from the very file just written, not computed by hand afterwards.

Everything the script decides is fixed: which files go in, their order (sorted by path, case
sensitive, so Windows and Linux agree), the date on
every entry (1980-01-01, the earliest a zip can hold; without it each entry carries the
current time) and the file mode. So rebuilding on the same machine gives the same bytes.

What cannot be fixed is the compressed byte stream: zlib versions differ, so a zip built on
Windows and one built on the Linux CI may differ in sha256 with identical content. The right
comparison is therefore entry by entry, which is what `tools/kiem-tra.py` does. Compression
stays on because packs with images would reach the 25 MB size cap quickly without it.

Other scripts load this file and may repoint the module globals `GOC`, `NGUON` and `RA`
before calling `dong(pack_id)`, so those names and that function are a contract.
"""
import hashlib
import sys
import zipfile
from pathlib import Path

GOC = Path(__file__).resolve().parent.parent   # repo root
NGUON = GOC / "packs"                          # pack source folders
RA = GOC / "dist"                              # release zips

# Path parts that never go into a zip.
BO_QUA = (".git", "__pycache__", ".pytest_cache", ".DS_Store")
# Fixed timestamp for every entry. Its value does not matter, only that it never changes.
NGAY_GHIM = (1980, 1, 1, 0, 0, 0)
_FILE_MODE = 0o644 << 16   # a plain file, never a symlink


def phien_ban(folder: Path) -> str:
    """The `version:` of a pack manifest ("0.0.0" when absent).

    The version is part of the zip name so old releases stay downloadable: overwriting one
    file would take the previous version away from every machine at once."""
    text = (folder / "naota-pack.yaml").read_text(encoding="utf-8")
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("version:"):
            return stripped[len("version:"):].strip().strip("\"'")
    return "0.0.0"


def ten_zip(pack_id: str, version: str) -> str:
    return pack_id.replace(".", "-") + "-" + version + ".zip"


def tep_dong_goi(folder: Path) -> list:
    """The files of a pack folder that go into its zip, in zip order.

    Order is by path components compared case-sensitively, the same on every OS. Sorting
    Path objects directly would fold case on Windows only, so a zip built there listed its
    entries in another order than the one built by CI on Linux."""
    picked = [
        path for path in folder.rglob("*")
        if path.is_file() and not any(part in BO_QUA for part in path.parts)
    ]
    return sorted(picked, key=lambda path: path.relative_to(folder).parts)


def viet_zip(folder: Path, target: Path) -> int:
    """Write the zip of `folder` to `target`; returns the number of entries."""
    files = tep_dong_goi(folder)
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            entry = zipfile.ZipInfo(path.relative_to(folder).as_posix(), NGAY_GHIM)
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = _FILE_MODE
            archive.writestr(entry, path.read_bytes())
    return len(files)


def _shown(path: Path) -> str:
    try:
        return path.relative_to(GOC).as_posix()
    except ValueError:
        return str(path)


def dong(ten: str) -> Path:
    """Build the zip of pack `ten` from NGUON into RA and return its path."""
    folder = NGUON / ten
    if not (folder / "naota-pack.yaml").is_file():
        raise SystemExit(f"Thư mục gói không có naota-pack.yaml: {folder}")
    target = RA / ten_zip(ten, phien_ban(folder))
    count = viet_zip(folder, target)
    blob = target.read_bytes()
    digest = hashlib.sha256(blob).hexdigest()
    print(f"{_shown(target)}: {count} tệp, {len(blob):,} byte")
    print(f"sha256 {digest}")
    print("Mục `download` cho index.json:")
    print(f'  {{"url": "dist/{target.name}", "sha256": "{digest}", "size": {len(blob)}}}')
    return target


def _available() -> list:
    if not NGUON.is_dir():
        return []
    return sorted(d.name for d in NGUON.iterdir() if (d / "naota-pack.yaml").is_file())


if __name__ == "__main__":
    if len(sys.argv) < 2:
        have = _available()
        raise SystemExit("Cách dùng: python tools/dong-goi.py <mã gói>\nCác gói đang có: "
                         + (", ".join(have) if have else "(chưa có gói nào)"))
    dong(sys.argv[1])

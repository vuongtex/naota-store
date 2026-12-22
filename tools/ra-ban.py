"""Release one or more packs in one go: bump the version, build the zip, update index.json.

    python tools/ra-ban.py naota.pricing naota.crm   # patch bump (1.1.0 -> 1.1.1) and release
    python tools/ra-ban.py --lech                    # every pack whose folder no longer matches its zip
    python tools/ra-ban.py --thu --lech              # dry run: only say what would happen
    python tools/ra-ban.py --khong-tang naota.crm    # version already raised by hand: build and index only

For each pack it:
1. raises the patch number of `version:` in `naota-pack.yaml` (and in any
   `plugins/*/plugin.yaml` that carried the same number, because tests require the two to match);
2. builds `dist/<id>-<new version>.zip` with `dong-goi.py`, keeping every older zip;
3. updates the pack's entry in `index.json`: `version`, `updated`, `download` (url, sha256,
   size), and `name` / `description` / `license` exactly as the manifest has them.

`--danh-muc` only copies those texts for every pack: no new version, no new zip.

Everything is checked before anything is written: an unknown id, an id missing from
`index.json`, a version that is not X.Y.Z, or a target zip that already exists stops the whole
run with nothing changed. `index.json` is written once at the end, in the same layout as
`theo-goc.py` writes it (2-space JSON). Run `python tools/kiem-tra.py` afterwards.
"""
import argparse
import datetime
import hashlib
import importlib.util
import io
import contextlib
import json
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import manifest_goi  # noqa: E402

GOC = Path(__file__).resolve().parent.parent


def _load_packer():
    spec = importlib.util.spec_from_file_location("dong_goi", Path(__file__).resolve().parent / "dong-goi.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _zip_entries(path: Path) -> dict:
    with zipfile.ZipFile(path) as archive:
        return {i.filename: archive.read(i) for i in archive.infolist() if not i.is_dir()}


def _folder_entries(folder: Path) -> dict:
    """Every file on disk, the same set `kiem-tra.py` compares against."""
    return {f.relative_to(folder).as_posix(): f.read_bytes() for f in folder.rglob("*") if f.is_file()}


def packs_out_of_date(root: Path, index: dict) -> list:
    """Ids whose zip in index.json is missing or differs from the pack folder."""
    stale = []
    for entry in index.get("packs") or []:
        pid = entry.get("id") or ""
        folder = root / "packs" / pid
        if not folder.is_dir():
            continue
        zip_path = root / str((entry.get("download") or {}).get("url") or "")
        if not zip_path.is_file() or _zip_entries(zip_path) != _folder_entries(folder):
            stale.append(pid)
    return stale


def mirror_text(root: Path, index: dict) -> list:
    """Copy name, description and licence of every manifest into the index. Returns changed ids."""
    changed = []
    for entry in index.get("packs") or []:
        manifest = manifest_goi.doc_manifest(root / "packs" / str(entry.get("id")))
        if manifest is None:
            raise ValueError(f"{entry.get('id')}: không đọc được {manifest_goi.MANIFEST}")
        wanted = manifest_goi.store_text(manifest)
        if any(entry.get(k) != v for k, v in wanted.items()):
            entry.update(wanted)
            changed.append(entry["id"])
    return changed


def plan_release(root: Path, index: dict, pid: str, bump: bool, packer) -> dict:
    """Work out one release without writing anything. Raises ValueError on any problem."""
    folder = root / "packs" / pid
    manifest_path = folder / manifest_goi.MANIFEST
    if not manifest_path.is_file():
        raise ValueError(f"{pid}: không có thư mục gói hoặc thiếu {manifest_goi.MANIFEST}")
    entries = [e for e in index.get("packs") or [] if e.get("id") == pid]
    if len(entries) != 1:
        raise ValueError(f"{pid}: cần đúng một mục trong index.json, thấy {len(entries)}")
    manifest = manifest_goi.doc_manifest(folder)
    if manifest is None:
        raise ValueError(f"{pid}: không đọc được {manifest_goi.MANIFEST}")
    text_fields = manifest_goi.store_text(manifest)
    old = packer.phien_ban(folder)
    new = manifest_goi.bump_patch(old) if bump else old
    target = root / "dist" / packer.ten_zip(pid, new)
    if target.exists():
        raise ValueError(f"{pid}: {target.name} đã có, không ghi đè bản đã phát hành")
    edits = {}
    if bump:
        text = manifest_path.read_text(encoding="utf-8")
        edits[manifest_path] = manifest_goi.bump_version_line(text, old, new)
        for plugin_file in sorted(folder.glob("plugins/*/plugin.yaml")):
            ptext = plugin_file.read_text(encoding="utf-8")
            if manifest_goi.parse_manifest_text(ptext).get("version") == old:
                edits[plugin_file] = manifest_goi.bump_version_line(ptext, old, new)
    return {"id": pid, "folder": folder, "old": old, "new": new, "edits": edits, "entry": entries[0],
            "text": text_fields}


def apply_release(root: Path, plan: dict, packer, today: str) -> None:
    for path, text in plan["edits"].items():
        path.write_bytes(text.encode("utf-8"))
    with contextlib.redirect_stdout(io.StringIO()):
        built = packer.dong(plan["id"])
    blob = built.read_bytes()
    entry = plan["entry"]
    entry["version"] = plan["new"]
    entry["updated"] = today
    entry.update(plan["text"])
    entry["download"] = {
        "url": "dist/" + built.name,
        "sha256": hashlib.sha256(blob).hexdigest(),
        "size": len(blob),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Ra bản mới cho các gói: tăng số bản, đóng zip, sửa index.json.")
    ap.add_argument("ids", nargs="*", help="mã gói, ví dụ naota.pricing")
    ap.add_argument("--lech", action="store_true", help="thêm mọi gói có thư mục khác tệp zip")
    ap.add_argument("--khong-tang", action="store_true", help="giữ nguyên số bản trong manifest")
    ap.add_argument("--danh-muc", action="store_true",
                    help="chỉ chép tên, mô tả, giấy phép từ manifest sang index.json, không ra bản")
    ap.add_argument("--thu", action="store_true", help="chỉ in việc sẽ làm, không ghi gì")
    ap.add_argument("--ngay", default=datetime.date.today().isoformat(), help="ngày ghi vào `updated`")
    ap.add_argument("--goc", default=str(GOC), help=argparse.SUPPRESS)
    args = ap.parse_args(argv)

    root = Path(args.goc)
    index_path = root / "index.json"
    index = json.loads(index_path.read_text(encoding="utf-8"))
    packer = _load_packer()
    packer.GOC, packer.NGUON, packer.RA = root, root / "packs", root / "dist"

    if args.danh_muc:
        try:
            changed = mirror_text(root, index)
        except ValueError as exc:
            print(f"DỪNG, chưa ghi gì: {exc}")
            return 1
        if changed and not args.thu:
            index_path.write_text(manifest_goi.dump_index(index), encoding="utf-8", newline="\n")
        print(f"Danh mục: {len(changed)} gói có chữ khác manifest" + (", chưa ghi gì." if args.thu else ", đã sửa."))
        return 0

    wanted = list(dict.fromkeys(args.ids + (packs_out_of_date(root, index) if args.lech else [])))
    if not wanted:
        print("Không có gói nào cần ra bản.")
        return 0
    try:
        plans = [plan_release(root, index, pid, not args.khong_tang, packer) for pid in wanted]
    except ValueError as exc:
        print(f"DỪNG, chưa ghi gì: {exc}")
        return 1

    for plan in plans:
        extra = [p.relative_to(root).as_posix() for p in plan["edits"] if p.name == "plugin.yaml"]
        note = ("  (kèm " + ", ".join(extra) + ")") if extra else ""
        print(f"{plan['id']}: {plan['old']} -> {plan['new']}{note}")
    if args.thu:
        print(f"Chạy thử: {len(plans)} gói, chưa ghi gì.")
        return 0

    for plan in plans:
        apply_release(root, plan, packer, args.ngay)
    index["updated"] = args.ngay
    index_path.write_text(manifest_goi.dump_index(index), encoding="utf-8", newline="\n")
    print(f"Xong {len(plans)} gói. Giờ chạy: python tools/kiem-tra.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())

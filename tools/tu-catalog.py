"""Generate connector packs from NAOTA's `system/mcp-catalog.json`.

    python tools/tu-catalog.py <path to a NAOTA checkout>

WARNING: for every catalog connector this DELETES `packs/naota.<id>/` and writes it again,
then rebuilds its zip and replaces the generated connector entries in `index.json`. Any hand
edit inside those folders is lost, including the PNG logos added later for the three
connectors whose catalog logo is an SVG. Use it only for a real re-migration.

What it has to translate, each a rule of NAOTA's `server/packs.py`:
- Icons: the catalog points at `/static/logos/x.png`, an absolute dashboard path, which a pack
  may not use. The logo is copied into the pack and referenced as `assets/x.png`.
- SVG logos: the pack asset route refuses `.svg`, so those connectors get a Lucide icon name.
- Connectors that cannot be a pack (`transport: internal`, QR login) are skipped and listed.
- Permissions: a pack connector always starts read-only in Naota, whatever it declares. The
  script does not try to change that.

Connector templates are written as JSON (Naota reads JSON or YAML by file extension). JSON is
chosen because the catalog is full of nested maps (`tool_meta`, `env`, `requires`...), and
`json.dumps` cannot produce broken nesting.
"""
import hashlib
import importlib.util
import json
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import manifest_goi  # noqa: E402

GOC = Path(__file__).resolve().parent.parent

# Catalog ids that stay inside the app, with the reason printed at the end.
BO_QUA = {
    "zalo": "đăng nhập bằng mã QR, app có đường riêng cho việc này",
    "botcake": "transport internal, gọi thẳng vào module của máy chủ",
    "substack": "transport internal, gọi thẳng vào module của máy chủ",
}

# Lucide icon used when the catalog logo is an SVG.
THAY_SVG = {"hostinger": "server", "n8n": "workflow", "shopify": "shopping-bag"}

# Any of these keys means the connector runs code on the user's server.
CODE_FIELD = ("args", "command", "cred_dir", "env", "isolate_home", "needs_local_browser", "oauth_file")

PHIEN_BAN_DAU = "1.0.0"
NGAY_SINH = "2026-09-05"
STORE_URL = "https://github.com/vuongtex/naota-store"

_VIET_TO_ASCII = str.maketrans({
    **{c: "a" for c in "àáảãạăằắẳẵặâầấẩẫậ"},
    **{c: "e" for c in "èéẻẽẹêềếểễệ"},
    **{c: "i" for c in "ìíỉĩị"},
    **{c: "o" for c in "òóỏõọôồốổỗộơờớởỡợ"},
    **{c: "u" for c in "ùúủũụưừứửữự"},
    **{c: "y" for c in "ỳýỷỹỵ"},
    "đ": "d",
})


def slug(text) -> str:
    """'Bán hàng' -> 'ban-hang': a stable machine key for filtering, whatever the language."""
    ascii_text = str(text or "").lower().translate(_VIET_TO_ASCII)
    dashed = re.sub(r"[^a-z0-9]+", "-", ascii_text)
    return re.sub(r"-+", "-", dashed).strip("-") or "khac"


def _template(connector: dict, pack_dir: Path, logo_dir: Path) -> dict:
    """The connector as it goes into the pack: notes dropped, icon made local."""
    template = {k: v for k, v in connector.items() if not k.startswith("_")}
    icon = str(template.get("icon") or "")
    if icon.startswith("/static/logos/"):
        file_name = icon.rsplit("/", 1)[-1]
        if file_name.lower().endswith(".svg"):
            template["icon"] = THAY_SVG.get(connector["id"], "plug")
        else:
            (pack_dir / "assets").mkdir(exist_ok=True)
            shutil.copy2(logo_dir / file_name, pack_dir / "assets" / file_name)
            template["icon"] = "assets/" + file_name
    return template


def _manifest_text(pack_id: str, cid: str, name: str, description: str) -> str:
    quote = lambda value: json.dumps(value, ensure_ascii=False)  # noqa: E731
    lines = [
        "format: naota-pack",
        "spec: 1",
        f"id: {pack_id}",
        f"version: {PHIEN_BAN_DAU}",
        f"name: {{vi: {quote(name)}}}",
        f"description: {{vi: {quote(description)}}}",
        "author: {name: Naota}",
        "license: MIT",
        f'homepage: "{STORE_URL}"',
        # 1.0.0 is the first app release that reads its own version correctly; older ones
        # refuse every pack that declares `compat`.
        'compat: {app: ">=1.0.0"}',
        "provides:",
        f"  connectors: [connectors/{cid}.json]",
    ]
    return "\n".join(lines) + "\n"


def lam_goi(connector: dict, logo_dir: Path, packs_dir: Path = None) -> tuple:
    """Write one pack folder; returns (pack id, index entry without download data)."""
    packs_dir = packs_dir or (GOC / "packs")
    cid = connector["id"]
    pack_id = "naota." + cid
    pack_dir = packs_dir / pack_id
    if pack_dir.exists():
        shutil.rmtree(pack_dir)
    (pack_dir / "connectors").mkdir(parents=True)

    template = _template(connector, pack_dir, logo_dir)
    (pack_dir / "connectors" / f"{cid}.json").write_text(
        json.dumps(template, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    name = template.get("name", cid)
    description = template.get("description", "")
    group = template.get("category", "Khác")
    (pack_dir / "naota-pack.yaml").write_text(
        _manifest_text(pack_id, cid, name, description), encoding="utf-8", newline="\n")

    runs_code = str(template.get("transport") or "http").lower() == "stdio" \
        or any(key in template for key in CODE_FIELD)
    entry = {
        "id": pack_id,
        "kind": "connector",
        "name": {"vi": name},
        "description": {"vi": description},
        "version": PHIEN_BAN_DAU,
        "author": {"name": "Naota"},
        "category": slug(group),
        "category_label": {"vi": group},
        "tier": "code" if runs_code else "data",
        "verified": True,
        "updated": NGAY_SINH,
        "homepage": f"{STORE_URL}/tree/main/packs/{pack_id}",
        # The connector id this pack provides. The store uses it to avoid showing two cards for
        # one service while the app still ships its own copy.
        "provides": {"connectors": [cid]},
        "download": {"url": "", "sha256": "", "size": 0},
    }
    return pack_id, entry


def _load_packer(root: Path):
    spec = importlib.util.spec_from_file_location("dong_goi", Path(__file__).resolve().parent / "dong-goi.py")
    packer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(packer)
    packer.GOC, packer.NGUON, packer.RA = root, root / "packs", root / "dist"
    return packer


def sinh_tu_catalog(naota_dir: Path, root: Path = GOC) -> tuple:
    """Regenerate all catalog packs under `root`; returns (entries written, skipped list)."""
    naota_dir, root = Path(naota_dir), Path(root)
    catalog = json.loads((naota_dir / "system" / "mcp-catalog.json").read_text(encoding="utf-8"))
    logo_dir = naota_dir / "dashboard" / "logos"
    packer = _load_packer(root)

    made, skipped = [], []
    for connector in catalog.get("connectors", []):
        cid = connector.get("id")
        if not cid:
            continue
        if cid in BO_QUA:
            skipped.append((cid, BO_QUA[cid]))
            continue
        pack_id, entry = lam_goi(connector, logo_dir, root / "packs")
        zip_path = packer.dong(pack_id)
        blob = zip_path.read_bytes()
        entry["download"] = {"url": "dist/" + zip_path.name,
                             "sha256": hashlib.sha256(blob).hexdigest(), "size": len(blob)}
        made.append(entry)

    index_path = root / "index.json"
    index = json.loads(index_path.read_text(encoding="utf-8"))
    # Replace the generated connector entries wholesale so a rerun never duplicates them;
    # everything else in the catalog is kept as it is.
    kept = [e for e in index.get("packs", [])
            if e.get("kind") != "connector" or not str(e.get("id", "")).startswith("naota.")]
    index["packs"] = kept + made
    index["updated"] = NGAY_SINH
    index_path.write_text(manifest_goi.dump_index(index), encoding="utf-8", newline="\n")
    return made, skipped


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        raise SystemExit("Cách dùng: python tools/tu-catalog.py <thư mục NAOTA>")
    made, skipped = sinh_tu_catalog(Path(argv[0]))
    print(f"\nĐã tạo lại {len(made)} gói kết nối.")
    for cid, why in skipped:
        print(f"  Bỏ qua {cid}: {why}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

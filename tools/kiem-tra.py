"""Validate the whole store before anything is merged. CI runs it on every Pull Request:

    python tools/kiem-tra.py

Standard library only, no network.

Why the store needs its own checker: what sits in this repo reaches users without a new
Naota release in between. Editing a file under `packs/` is seen by every running Naota at its
next catalog refresh, so this script is the only gate.

The sharpest case is permission classes. Naota files each tool as read, write or danger, and
the "draft" level runs every write tool on its own. Naota's classifier never infers danger
from a name: a tool the template does not declare ends up at most in write. A template that
forgets to mark a deleting or paying tool as danger therefore lets it run unasked.

What is checked (numbers match the sections below):
 1. Pack folders: readable manifest, id equal to the folder name, required fields, English id,
    and the optional `fetch` (pinned commit, Anthropic marketplace only) and `license_terms`.
 2. Connector templates: valid JSON, required fields, usable icon, no secrets in `url`.
 3. Permissions: default level is not full; money tools are always danger; destructive tools
    are danger unless named in `ghi_da_can_nhac`; a danger tool comes with a `risk` text.
 4. Official releases for npx/uvx MCPs (`ban_chinh_thuc.py`) and sane `lenh_cu` entries.
 5. Catalog: `index.json` header, unique ids, a real folder and zip per entry, sha256 and size
    of the zip, zip content equal to the folder, catalog icon rules, no pack left out.
 6. Remote first-party MCP links in `chinh-chu/` (`chinh_chu.py`).
 7. MCPs the store builds itself in `mcp/` (`mcp_dong_goi.py`).
 8. Packs that follow an upstream repo (`theo-goc/`, `theo-goc.py`) and their split agents.
 9. The plan-name table `plan-names.json` (`ten_goi.py`).
10. No em dash character in files the store itself writes.
"""
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import chinh_chu  # noqa: E402
import mcp_dong_goi  # noqa: E402
import ten_goi  # noqa: E402
from ban_chinh_thuc import loi_ban  # noqa: E402
from luat_ten_tool import PHA, TIEN, _khop  # noqa: E402
import manifest_goi  # noqa: E402
from manifest_goi import doc_manifest  # noqa: E402

GOC = TOOLS.parent

# Syllables that only Vietnamese has, seen in pack ids before 2026-11-02. A plain-ASCII id
# cannot be language-detected, so the check looks for these.
AM_TIET_VIET = frozenset({
    "cham", "chien", "cuu", "dich", "doanh", "dung", "giao", "hieu", "hoi", "khach", "kinh",
    "lieu", "linh", "luong", "ngay", "nghien", "nguoi", "nhan", "nhom", "noi", "pham", "pheu",
    "quang", "thoai", "tien", "tinh", "trinh", "tro", "trong", "tuong", "viet",
})
# Brand names are proper nouns and keep their spelling.
MA_THUONG_HIEU = frozenset({"naota.haravan", "naota.kiotviet", "naota.lemo-opuscar", "naota.nhanh",
                            "naota.sapo"})

# Query parameters that mean a credential sits in the URL. Naota stores `url` outside the
# secret store and shows it in the UI and logs.
THAM_SO_BI_MAT = ("access_token=", "api_key=", "apikey=", "jwt=", "password=", "secret=", "token=")
QUYEN_MAC_DINH_HOP_LE = ("readonly", "safe")
DUOI_ANH = (".png", ".webp", ".jpg", ".jpeg", ".gif")
_REPO = re.compile(r"^[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}$")
_COMMIT = re.compile(r"^[0-9a-f]{40}$")
_NGAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# Same name rule as NAOTA's pack_fetch for skill folders and Claude Code plugins.
_TEN_SKILL = re.compile(r"^[a-z0-9][a-z0-9._-]{0,79}$")
# The only marketplace a `claude-plugin` fetch may name (NAOTA refuses any other).
KHO_PLUGIN_CLAUDE = "anthropics/claude-plugins-official"
EM_DASH = "\u2014"


class SoLoi:
    """Collects problems; every check reports through `can`."""

    def __init__(self):
        self.loi = []

    def them(self, text, detail=""):
        self.loi.append(f"{text}  [{detail}]" if detail else text)

    def can(self, ok, text, detail=""):
        """Record `text` when `ok` is falsy. Returns whether the check passed."""
        if not ok:
            self.them(text, detail)
        return bool(ok)


# ------------------------------------------------------------------ 1. pack folders

def kiem_ma_tieng_anh(ten, r):
    if ten in MA_THUONG_HIEU:
        return
    found = sorted(set(re.split(r"[.-]", ten)) & AM_TIET_VIET)
    r.can(not found, f"{ten}: mã gói phải viết bằng tiếng Anh (muốn đổi mã cũ thì khai `replaces` trong manifest)",
          found)


def kiem_manifest(folder, r):
    """Check the manifest fields; returns the manifest or None when unreadable."""
    ten = folder.name
    man = doc_manifest(folder)
    if not r.can(man is not None, f"{ten}: thiếu naota-pack.yaml hoặc không đọc được"):
        return None
    r.can(man.get("id") == ten, f"{ten}: `id` trong manifest khác tên thư mục", man.get("id"))
    r.can(bool(man.get("version")), f"{ten}: manifest thiếu `version`")
    r.can(bool(man.get("name")), f"{ten}: manifest thiếu `name`")
    r.can(man.get("format") == "naota-pack", f"{ten}: `format` phải là naota-pack", man.get("format"))
    r.can(str(man.get("spec")) == "1", f"{ten}: `spec` phải là 1", man.get("spec"))
    kiem_tai_ve(ten, man, r)
    kiem_dieu_khoan(ten, man, r)
    return man


def _duong_dan_an_toan(value) -> bool:
    """A relative POSIX path inside the repo: no leading slash, no backslash, no empty or dot parts."""
    text = str(value or "")
    if not text or text.startswith("/") or "\\" in text or ":" in text:
        return False
    return all(part not in ("", ".", "..") for part in text.split("/"))


def kiem_tai_ve(ten, man, r):
    """Optional `fetch`: what the owner's machine downloads at install time (NAOTA pack_fetch).

    The store pins a github fetch to a full commit, never a branch, so every install of one
    version gets the same files and nothing changes behind a version number."""
    fetch = man.get("fetch")
    if fetch is None:
        return
    if not r.can(isinstance(fetch, dict), f"{ten}: `fetch` phải là một map"):
        return
    kind = fetch.get("kind")
    if kind == "github":
        r.can(bool(_REPO.match(str(fetch.get("repo") or ""))), f"{ten}: `fetch.repo` phải có dạng chủ/tên",
              fetch.get("repo"))
        r.can(bool(_COMMIT.match(str(fetch.get("ref") or ""))),
              f"{ten}: `fetch.ref` phải là mã commit đủ 40 ký tự hex (không dùng tên nhánh)", fetch.get("ref"))
        r.can(_duong_dan_an_toan(fetch.get("path")), f"{ten}: `fetch.path` phải là đường dẫn tương đối an toàn",
              fetch.get("path"))
        only = fetch.get("only", [])
        r.can(isinstance(only, list) and all(_TEN_SKILL.match(str(x)) for x in only),
              f"{ten}: `fetch.only` phải là danh sách tên skill", only)
    elif kind == "claude-plugin":
        r.can(bool(_TEN_SKILL.match(str(fetch.get("plugin") or ""))), f"{ten}: `fetch.plugin` thiếu hoặc sai",
              fetch.get("plugin"))
        r.can(fetch.get("marketplace") == KHO_PLUGIN_CLAUDE,
              f"{ten}: `fetch.marketplace` chỉ được là {KHO_PLUGIN_CLAUDE}", fetch.get("marketplace"))
    else:
        r.them(f"{ten}: `fetch.kind` chỉ nhận github hoặc claude-plugin", kind)


def kiem_dieu_khoan(ten, man, r):
    """Optional `license_terms`: the licence box the owner must tick before installing."""
    terms = man.get("license_terms")
    if terms is None:
        return
    if not r.can(isinstance(terms, dict), f"{ten}: `license_terms` phải là một map"):
        return
    for key in ("name", "vi", "en"):
        r.can(bool(str(terms.get(key) or "").strip()), f"{ten}: `license_terms` thiếu `{key}`")
    url = str(terms.get("url") or "")
    r.can(not url or url.startswith("https://"), f"{ten}: `license_terms.url` phải bắt đầu bằng https://", url)


# ------------------------------------------------------------------ 2-4. connector templates

def kiem_icon_khuon(folder, nhan, con, r):
    # An absolute dashboard path does not work inside a pack, and the pack asset route
    # refuses .svg on purpose (opening one in a tab would run its scripts).
    icon = str(con.get("icon") or "")
    r.can(not icon.startswith("/"), f"{nhan}: icon không được là đường dẫn tuyệt đối", icon)
    r.can(not icon.lower().endswith(".svg"), f"{nhan}: icon không được là tệp .svg", icon)
    if icon.startswith("assets/"):
        r.can((folder / icon).exists(), f"{nhan}: không thấy tệp icon trong gói", icon)


def kiem_url(nhan, con, r):
    url = str(con.get("url") or "").lower()
    for param in THAM_SO_BI_MAT:
        r.can(param not in url, f"{nhan}: url chứa thông tin đăng nhập, hãy chuyển sang phần auth", param)


def kiem_quyen(nhan, con, r):
    # `readonly` and `safe` are both fine: some services only make sense if drafts can be
    # written (Sheets, Docs, Tasks). Naota still starts packs at read-only on its side; this
    # line catches a template that CLAIMS full access.
    level = con.get("default_perm", "readonly")
    r.can(level in QUYEN_MAC_DINH_HOP_LE, f"{nhan}: `default_perm` không được là full", level)

    meta = con.get("tool_meta") or {}
    reviewed = {str(x) for x in (con.get("ghi_da_can_nhac") or [])}
    for group in ("read", "write"):
        for tool in meta.get(group) or []:
            r.can(not _khop(tool, TIEN),
                  f"{nhan}: tool '{tool}' dính tới TIỀN nhưng nằm ở nhóm {group}, phải chuyển sang danger")
            r.can(not _khop(tool, PHA) or tool in reviewed,
                  f"{nhan}: tool '{tool}' có tên kiểu xoá/gửi/chạy nhưng nằm ở nhóm {group}. Chuyển nó "
                  f"sang danger, hoặc nếu đã xem kỹ và thấy nó nhẹ thì ghi tên nó vào `ghi_da_can_nhac`")
    # Vendors add tools whenever they like. NAOTA guesses the level of a name nobody listed, and the
    # guess can be "read": that is how sending mail once ran at the draft level. So each template
    # must end its lists with a catch-all, and a read pattern may not match in the middle of a name.
    r.can("*" in (meta.get("write") or []) + (meta.get("danger") or []),
          f"{nhan}: `tool_meta` cần `*` ở cuối nhóm write (hoặc danger), để tool lạ không bị coi là đọc")
    for tool in meta.get("read") or []:
        r.can(not str(tool).startswith("*") or (len(tool) > 1 and not str(tool).endswith("*")),
              f"{nhan}: mẫu đọc '{tool}' khớp ở giữa tên, hãy viết theo chữ đầu của tên tool, ví dụ get_*")
    money = sorted(x for x in reviewed if _khop(x, TIEN))
    r.can(not money, f"{nhan}: `ghi_da_can_nhac` không được chứa tool dính tới tiền", money)
    if meta.get("danger"):
        r.can(bool(str(con.get("risk") or "").strip()),
              f"{nhan}: có tool danger thì phải có câu `risk` giải thích rủi ro")


def kiem_lenh(nhan, con, r):
    for problem in loi_ban(con):
        r.them(f"{nhan}: {problem}")
    # `lenh_cu` lists default commands of earlier releases, so a connection saved with one of
    # them is moved to the current command. Listing the current command there means nothing.
    for old in con.get("lenh_cu") or []:
        shaped = isinstance(old, dict) and old.get("command") and isinstance(old.get("args"), list)
        r.can(shaped, f"{nhan}: mỗi mục `lenh_cu` cần có command và args (danh sách)", old)
        same = isinstance(old, dict) and old.get("command") == con.get("command") \
            and old.get("args") == con.get("args")
        r.can(not same, f"{nhan}: `lenh_cu` đang chứa đúng lệnh hiện hành")


def kiem_khuon(folder, rel, r):
    ten = folder.name
    path = folder / rel
    if not r.can(path.exists(), f"{ten}: `provides` khai tệp không có thật ({rel})"):
        return
    try:
        con = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - any parse failure is the same finding
        r.them(f"{ten}: {rel} không phải JSON hợp lệ", exc)
        return
    cid = con.get("id") or ""
    nhan = f"{ten}/{cid}"
    r.can(bool(cid), f"{ten}: connector thiếu `id`")
    for field in ("name", "category", "description", "transport"):
        r.can(bool(con.get(field)), f"{nhan}: connector thiếu `{field}`")
    kiem_icon_khuon(folder, nhan, con, r)
    kiem_url(nhan, con, r)
    kiem_quyen(nhan, con, r)
    kiem_lenh(nhan, con, r)


def kiem_cac_goi(root, r):
    folders = sorted(p for p in (root / "packs").iterdir() if p.is_dir()) if (root / "packs").is_dir() else []
    r.can(bool(folders), "thư mục packs/ không có gói nào")
    for folder in folders:
        kiem_ma_tieng_anh(folder.name, r)
        man = kiem_manifest(folder, r)
        if man is None:
            continue
        for rel in (man.get("provides") or {}).get("connectors") or []:
            kiem_khuon(folder, rel, r)
    return folders


# ------------------------------------------------------------------ 5. catalog

def _zip_files(path):
    with zipfile.ZipFile(path) as archive:
        return {i.filename: archive.read(i.filename) for i in archive.infolist() if not i.is_dir()}


def _disk_files(folder):
    return {f.relative_to(folder).as_posix(): f.read_bytes() for f in sorted(folder.rglob("*")) if f.is_file()}


def kiem_zip(root, entry, r):
    gid = entry.get("id") or "?"
    folder = root / "packs" / gid
    if not r.can(folder.is_dir(), f"danh mục: {gid} không có thư mục gói"):
        return
    dl = entry.get("download") or {}
    zip_path = root / str(dl.get("url") or "")
    if not r.can(zip_path.is_file(), f"danh mục: {gid} không thấy tệp zip", dl.get("url")):
        return
    blob = zip_path.read_bytes()
    digest = hashlib.sha256(blob).hexdigest()
    r.can(digest == dl.get("sha256"), f"danh mục: {gid} sha256 khác tệp zip", digest)
    r.can(len(blob) == int(dl.get("size") or 0), f"danh mục: {gid} size khác tệp zip", len(blob))

    # Content, not bytes: DEFLATE output differs between zlib builds, so a byte comparison
    # would fail on CI for a zip built on another machine.
    in_zip, on_disk = _zip_files(zip_path), _disk_files(folder)
    only_zip, only_disk = sorted(set(in_zip) - set(on_disk)), sorted(set(on_disk) - set(in_zip))
    r.can(not only_zip and not only_disk, f"danh mục: {gid} bộ tệp trong zip khác thư mục nguồn",
          f"chỉ có trong zip: {only_zip} | chỉ có trên đĩa: {only_disk}")
    changed = sorted(k for k in set(in_zip) & set(on_disk) if in_zip[k] != on_disk[k])
    r.can(not changed, f"danh mục: {gid} có tệp trong zip khác bản trong thư mục nguồn", changed)


def kiem_icon_danh_muc(root, entry, r):
    # The store card logo. Naota resolves `icon` against the index URL (like download.url), so
    # it is a relative path, and it must be the image inside the pack, so the store card and
    # the Connections page always show the same file.
    gid = entry.get("id") or "?"
    icon = str(entry.get("icon") or "")
    if entry.get("kind") == "connector":
        r.can(bool(icon), f"danh mục: {gid} là kết nối nên cần `icon` cho thẻ trong Kho")
    if not icon:
        return
    r.can(not icon.startswith(("/", "http:", "https:")), f"danh mục: {gid} icon phải là đường dẫn tương đối", icon)
    r.can(icon.startswith(f"packs/{gid}/assets/"), f"danh mục: {gid} icon phải nằm trong packs/{gid}/assets/", icon)
    r.can(icon.lower().endswith(DUOI_ANH), f"danh mục: {gid} icon phải là ảnh png, webp, jpg hoặc gif", icon)
    r.can((root / icon).is_file(), f"danh mục: {gid} không thấy tệp icon", icon)


def _provides_ids(value) -> dict:
    """provides as {kind: sorted ids}: the index lists ids, a manifest may list paths."""
    out = {}
    for kind, items in (value or {}).items():
        names = [str(x).rsplit("/", 1)[-1] for x in items or []]
        if names:
            out[kind] = sorted(x[:-5] if x.endswith(".json") else x for x in names)
    return out


def kiem_chu_danh_muc(root, entry, r):
    # The Store card is drawn from index.json, the installed pack from its manifest. When the two
    # disagree the owner reads one thing and gets another, and nobody notices.
    gid = entry.get("id") or "?"
    man = doc_manifest(root / "packs" / gid)
    if man is None:
        return  # already reported by the pack checks
    try:
        wanted = manifest_goi.store_text(man)
    except ValueError as exc:
        r.them(f"{gid}: manifest sai", exc)
        return
    fix = "chạy python tools/ra-ban.py --danh-muc"
    for field, value in wanted.items():
        r.can(entry.get(field) == value, f"danh mục: {gid} có `{field}` khác manifest ({fix})", entry.get(field))
    for field, limit in manifest_goi.TEXT_LIMITS.items():
        for lang, text in wanted[field].items():
            r.can(len(text) <= limit, f"{gid}: `{field}.{lang}` dài {len(text)} ký tự, app cắt ở {limit}")
    r.can(entry.get("version") == man.get("version"), f"danh mục: {gid} có `version` khác manifest",
          entry.get("version"))
    author = man.get("author")
    if isinstance(author, dict) and author.get("name"):
        r.can((entry.get("author") or {}).get("name") == author["name"], f"danh mục: {gid} có tác giả khác manifest",
              entry.get("author"))
    listed, real = _provides_ids(entry.get("provides")), _provides_ids(man.get("provides"))
    for kind, names in listed.items():
        r.can(names == real.get(kind), f"danh mục: {gid} khai provides.{kind} khác manifest", names)


def kiem_danh_muc(root, index, folders, r):
    r.can(index.get("format") == "naota-pack-index", "index.json: `format` sai", index.get("format"))
    r.can(int(index.get("format_version") or 0) == 1, "index.json: `format_version` phải là 1")
    entries = index.get("packs") or []
    ids = [e.get("id") for e in entries]
    r.can(len(ids) == len(set(ids)), "index.json: có id bị trùng")
    for entry in entries:
        kiem_zip(root, entry, r)
        kiem_icon_danh_muc(root, entry, r)
        kiem_chu_danh_muc(root, entry, r)
    # A pack folder with no catalog entry is invisible to everyone: the quietest failure here.
    listed = set(ids)
    for folder in folders:
        r.can(folder.name in listed, f"gói {folder.name} chưa có mục trong index.json")
    return ids


# ------------------------------------------------------------------ 6-7. MCP sources

def kiem_chinh_chu(root, r):
    # Structure only; comparing with the newest release needs the network (soi-ban-moi.py).
    for path in chinh_chu.cac_tep():
        try:
            doc = chinh_chu.doc(path)
        except ValueError as exc:
            r.them(f"chinh-chu/{path.name}: không phải JSON hợp lệ", exc)
            continue
        for problem in chinh_chu.loi_cau_truc(doc, root):
            r.them(f"chinh-chu/{path.name}: {problem}")


def kiem_mcp_tu_build(root, r):
    # These files are code that runs on user machines, so each must hash to what was reviewed,
    # and a connector may only point at a file that is listed.
    for problem in mcp_dong_goi.doi_chieu():
        r.them(problem)
    known = {mcp_dong_goi.ten_tep({**m, **build}) for m in mcp_dong_goi.doc_nguon()
             for build in ({}, *(m.get("ban_cu") or ()))}
    for path in sorted((root / "packs").glob("*/connectors/*.json")):
        try:
            con = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            continue
        for command in [con] + list(con.get("lenh_cu") or []):
            target = mcp_dong_goi.tep_tu_args(command.get("args"))
            if target:
                r.can(target in known, f"{path.relative_to(root).as_posix()}: dùng mcp/{target} nhưng tệp này "
                                       f"chưa được ghi trong mcp/nguon.json")
        current = mcp_dong_goi.tep_tu_args(con.get("args"))
        if current:
            # A saved connection keeps its command: an address missing from `lenh_cu` leaves every
            # customer who already connected on the old server, however often they update.
            moved = {mcp_dong_goi.tep_tu_args(o.get("args")) for o in con.get("lenh_cu") or [] if isinstance(o, dict)}
            for old in mcp_dong_goi.tep_cu_cung_ten(current):
                r.can(old in moved, f"{path.relative_to(root).as_posix()}: `lenh_cu` thiếu mcp/{old}, "
                                    f"kết nối cũ sẽ chạy mãi bản đó")


# ------------------------------------------------------------------ 8. upstream packs

def kiem_theo_goc(root, index, r):
    # Naota shows `upstream` as a "follows the original repo" label with a link, so a wrong
    # repo here is a link to the wrong place. Syncing itself is the `theo-goc` CI job.
    configs = {p.stem: p for p in sorted((root / "theo-goc").glob("*.json"))}
    entries = index.get("packs") or []
    for entry in entries:
        up = entry.get("upstream")
        if up is None:
            continue
        gid = entry.get("id") or "?"
        if not r.can(gid in configs, f"theo gốc: {gid} thiếu tệp theo-goc/{gid}.json"):
            continue
        cfg = json.loads(configs[gid].read_text(encoding="utf-8"))
        r.can(bool(_REPO.match(str(up.get("repo") or ""))), f"theo gốc: {gid} repo phải có dạng chủ/tên",
              up.get("repo"))
        r.can(up.get("repo") == cfg.get("repo") and up.get("ref") == cfg.get("ref"),
              f"theo gốc: {gid} repo hoặc ref khác tệp cấu hình",
              f"{up.get('repo')}@{up.get('ref')} so với {cfg.get('repo')}@{cfg.get('ref')}")
        r.can(bool(_COMMIT.match(str(up.get("commit") or ""))), f"theo gốc: {gid} `commit` phải đủ 40 ký tự hex")
        r.can(bool(_NGAY.match(str(up.get("synced") or ""))), f"theo gốc: {gid} `synced` phải là ngày YYYY-MM-DD")
    for gid in configs:
        r.can(any(e.get("id") == gid and e.get("upstream") for e in entries),
              f"theo gốc: theo-goc/{gid}.json chưa có mục mang `upstream` trong index.json")

    # Split agents carry no `upstream` (only the bundle shows under Suggested), so `thuoc_goi`
    # is their only link back to the bundle. A wrong link means they never update.
    for entry in entries:
        parent = entry.get("thuoc_goi")
        if parent is None:
            continue
        gid = entry.get("id") or "?"
        if not r.can(parent in configs, f"gói lẻ: {gid} trỏ tới gói gộp không có theo-goc/{parent}.json", parent):
            continue
        prefix = json.loads(configs[parent].read_text(encoding="utf-8")).get("tach") or ""
        r.can(bool(prefix) and gid.startswith(prefix), f"gói lẻ: {gid} phải có id bắt đầu bằng `tach` của gói gộp",
              prefix)
        r.can("upstream" not in entry, f"gói lẻ: {gid} không được mang `upstream`")
        r.can(entry.get("kind") == "agent", f"gói lẻ: {gid} phải có kind là agent", entry.get("kind"))


# ------------------------------------------------------------------ 9-10. plan names, em dash

def kiem_ten_goi(root, r):
    for problem in ten_goi.kiem(root / "plan-names.json"):
        r.them(problem)


def tep_soi_em_dash(root):
    """Files the store itself writes. Skill bodies brought in from other authors are left alone:
    rewriting their prose is not this checker's job."""
    files = sorted(root.rglob("naota-pack.yaml"))
    files += sorted((root / "packs").rglob("connectors/*.json"))
    files += sorted((root / "tools").glob("*.py"))
    files += list(chinh_chu.cac_tep())
    files += sorted((root / "theo-goc").glob("*.json"))
    files += sorted((root / "theo-goc" / "dich").glob("*.json"))
    files += [root / name for name in ("index.json", "README.md", "CONTRIBUTING.md", "mcp/nguon.json",
                                       "plan-names.json")]
    return files


def kiem_em_dash(root, r):
    # Owner's rule, with a technical reason: screen readers and text-to-speech stumble on it.
    for path in tep_soi_em_dash(root):
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        if EM_DASH in text:
            r.them(f"{path.relative_to(root).as_posix()}: có ký tự em dash, hãy thay bằng gạch ngang thường")


# ------------------------------------------------------------------ driver

def kiem_kho(root=GOC):
    """Run every check on the store at `root`. Returns (problems, pack count, catalog count)."""
    root = Path(root)
    r = SoLoi()
    folders = kiem_cac_goi(root, r)
    index = json.loads((root / "index.json").read_text(encoding="utf-8"))
    ids = kiem_danh_muc(root, index, folders, r)
    kiem_chinh_chu(root, r)
    kiem_mcp_tu_build(root, r)
    kiem_theo_goc(root, index, r)
    kiem_ten_goi(root, r)
    kiem_em_dash(root, r)
    return r.loi, len(folders), len(ids)


def main():
    problems, packs, listed = kiem_kho(GOC)
    print()
    if problems:
        print(f"ĐỎ {len(problems)} lỗi:")
        for line in problems:
            print("  - " + line)
        return 1
    print(f"XANH - {packs} gói, {listed} mục trong danh mục, không có lỗi")
    return 0


if __name__ == "__main__":
    sys.exit(main())

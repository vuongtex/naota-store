"""Keep an eye on FIRST-PARTY MCP servers that run remotely (connector `transport: http`).

Who calls this module
---------------------
- `soi-ban-moi.py` (needs the network) asks it for the tool list of the newest release.
- `kiem-tra.py` (offline) only asks `loi_cau_truc()` whether each watch file is well formed.

Why it exists
-------------
`soi-ban-moi.py` can start an `npx` / `uvx` MCP on the CI box and ask it for its tools. A hosted
MCP such as `https://api.githubcopilot.com/mcp/x/all` cannot be asked that way: listing its tools
needs a real login and CI has none. That gap was real: GitHub shipped 2.0.0 on 2026-10-06, four
days after the GitHub pack joined the store, and nothing in the store noticed.

Some vendors, though, publish the tool list inside the source of every release. GitHub keeps one
file per tool under `pkg/github/__toolsnaps__/<name>.snap` holding the name, the description, the
input schema and the `readOnlyHint` / `destructiveHint` annotations GitHub itself sets. Reading
those files at the newest release TAG tells us what their hosted server offers, with no login.

One watch file per connector: `chinh-chu/<id>.json`. It points at the connector template, at the
vendor repo and snapshot folder, and stores the tool set a human has REVIEWED. Every day CI
compares the newest release with that reviewed set:

- a tool added, removed or relabelled turns the run RED, listing each difference and linking the
  release notes. After reading them, fix `tool_meta` if needed (that is a new pack version), then
  store the new reviewed set with
  `python tools/soi-ban-moi.py --chi-chinh-chu --ghi-da-soat`. Storing it needs no pack release:
  `chinh-chu/` lives outside `packs/` and never goes into a zip.
- a patch release with the same tools stays green and prints one line.

On disk the reviewed tools are grouped by label (`{"read": [...], "write": [...]}`) so a reviewer
sees at a glance which ones GitHub calls destructive. In memory every function here works on the
flat form `{tool name: label}`; `doc()` and `ghi()` convert between the two. A file still in the
flat form is read as well.

Labels are taken from what the vendor WROTE, nothing more. The MCP spec treats a missing
`destructiveHint` as "may destroy", but GitHub leaves it out on many ordinary write tools, so
following the spec default would raise a flood of false alarms. With no label at all, only the
name rules in `luat_ten_tool.py` stand guard.
"""
from pathlib import Path
from urllib.parse import quote, unquote
from urllib.request import Request, urlopen
import io
import json
import tarfile

GOC = Path(__file__).resolve().parents[1]  # the store checkout
THU_MUC = GOC.joinpath("chinh-chu")

# Labels from lightest to heaviest. Several snapshot files can describe one tool (a typed-output
# variant, a feature-flag variant...), and the heaviest label among them wins. "?" means the
# vendor set no label.
NHAN = ("?", "read", "write", "destructive")

_HEADERS = {"User-Agent": "naota-store-soi"}
_TIMEOUT = 60
# Keys written first, in this order, when a watch file is saved; anything else follows.
_THU_TU_KHOA = ("_doc", "repo", "snapshots", "connector", "da_soat", "tool_chi_o_ban_tu_xa",
                "tools", "lenh")


# ----------------------------------------------------------------- watch files on disk

def cac_tep():
    """Every watch file, sorted by name. Empty when the folder does not exist."""
    if not THU_MUC.is_dir():
        return []
    return sorted(THU_MUC.glob("*.json"))


def _lam_phang(tools):
    """Grouped `{label: [names]}` -> flat `{name: label}`. Anything that is not a clean grouped
    form is returned untouched, so `loi_cau_truc` can report it."""
    if not isinstance(tools, dict) or not tools:
        return tools
    if not all(isinstance(v, list) for v in tools.values()):
        return tools  # already flat (or broken in a way the checker will name)
    phang = {}
    for nhan, ds in tools.items():
        if nhan not in NHAN or not all(isinstance(t, str) for t in ds):
            return tools
        for t in ds:
            if t in phang:
                return tools  # one tool under two labels: leave it for the checker
            phang[t] = nhan
    return phang


def _gom_nhom(tools):
    """Flat `{name: label}` -> grouped `{label: [names]}`, labels in NHAN order, names sorted."""
    nhom = {}
    for nhan in NHAN:
        ds = sorted(t for t, n in tools.items() if n == nhan)
        if ds:
            nhom[nhan] = ds
    return nhom


def doc(tep):
    """Load a watch file. `tools` comes back flat, see the module docstring."""
    d = json.loads(Path(tep).read_text(encoding="utf-8"))
    if isinstance(d, dict) and "tools" in d:
        d["tools"] = _lam_phang(d["tools"])
    return d


def _json_mot_dong(v):
    return json.dumps(v, ensure_ascii=False)


def _json_khoi(v, thut):
    """Indented JSON for a nested value, shifted right by `thut` spaces after the first line."""
    return json.dumps(v, ensure_ascii=False, indent=2).replace("\n", "\n" + " " * thut)


def ghi(tep, d):
    """Save a watch file in the reviewer-friendly layout: tools grouped by label one per line,
    command lists one line per tool, short lists inline."""
    khoa = [k for k in _THU_TU_KHOA if k in d] + [k for k in d if k not in _THU_TU_KHOA]
    dong = []
    for k in khoa:
        v = d[k]
        if k == "tools" and isinstance(v, dict):
            gia_tri = _json_khoi(_gom_nhom(v) if not _la_nhom(v) else v, 2)
        elif k == "lenh" and isinstance(v, dict) and v:
            ben_trong = ",\n".join(f"    {_json_mot_dong(t)}: {_json_mot_dong(ds)}"
                                   for t, ds in sorted(v.items()))
            gia_tri = "{\n" + ben_trong + "\n  }"
        else:
            gia_tri = _json_mot_dong(v)
        dong.append(f"  {_json_mot_dong(k)}: {gia_tri}")
    noi_dung = "{\n" + ",\n".join(dong) + "\n}\n"
    json.loads(noi_dung)  # never write a file the next run cannot read
    Path(tep).write_text(noi_dung, encoding="utf-8", newline="\n")


def _la_nhom(tools):
    return bool(tools) and all(isinstance(v, list) for v in tools.values())


# ----------------------------------------------------------------- reading a release

def _mo(url, timeout):
    return urlopen(Request(url, headers=_HEADERS), timeout=timeout)


def _tai_ve(url, timeout):
    """Body of `url`. Tests replace this to feed an in-memory tarball."""
    with _mo(url, timeout) as r:
        return r.read()


def _dia_chi_cuoi(url, timeout):
    """Where `url` ends up after redirects."""
    with _mo(url, timeout) as r:
        return r.geturl()


def nhan_tu_chu_thich(ann):
    """Label of one tool from the annotations the vendor wrote out (module docstring explains
    why a missing `destructiveHint` means plain write here)."""
    if not (isinstance(ann, dict) and "readOnlyHint" in ann):
        return "?"
    if ann["readOnlyHint"]:
        return "read"
    if ann.get("destructiveHint") is True:
        return "destructive"
    return "write"


def ban_moi_nhat(repo):
    """Tag of the newest release. Follows the redirect of `/releases/latest` instead of calling
    the REST API, whose 60 calls an hour per IP are shared by every repo on a CI runner."""
    cuoi = _dia_chi_cuoi(f"https://github.com/{repo}/releases/latest", _TIMEOUT)
    moc = "/releases/tag/"
    if moc not in cuoi:
        raise RuntimeError(f"{repo}: chưa thấy bản phát hành nào (trang dẫn tới {cuoi})")
    return unquote(cuoi.split(moc, 1)[1])


def lenh_can_theo_doi(con):
    """`{tool: selector parameter}` for tools the template classes PER COMMAND: a `call_rules`
    entry with a `key` and no `items` (GitHub `label_write` picks its command with `method`).
    A command the vendor adds later falls to that rule's `else` class, which is safe, but the
    store still has to hear about it."""
    ra = {}
    for tool, luat in ((con or {}).get("call_rules") or {}).items():
        if isinstance(luat, dict) and luat.get("key") and not luat.get("items"):
            ra[tool] = str(luat["key"])
    return ra


def _snapshot_trong_tar(du_lieu, thu_muc):
    """Yield the parsed JSON of every `.snap` file under `thu_muc` in a GitHub source tarball."""
    tien_to = thu_muc.strip("/") + "/"
    with tarfile.open(mode="r:gz", fileobj=io.BytesIO(du_lieu)) as tar:
        for muc in tar:
            if not muc.isfile():
                continue
            # GitHub wraps the tree in one top folder named `<owner>-<repo>-<sha>/`.
            _, _, duong = muc.name.partition("/")
            duong = duong or muc.name
            if duong.startswith(tien_to) and duong.endswith(".snap"):
                yield json.load(tar.extractfile(muc))


def bo_tool(repo, the, snapshots, lenh_can=None):
    """`({tool: label}, {tool: [commands]})` read from the snapshots in the source of release
    `the`. Commands are only collected for tools in `lenh_can` (`{tool: parameter}`), from the
    `enum` of that parameter, merged across every variant of the tool."""
    lenh_can = lenh_can or {}
    url = ("https://codeload.github.com/" + repo + "/tar.gz/refs/tags/"
           + quote(the))
    nhan_cua, lenh_cua = {}, {}
    for snap in _snapshot_trong_tar(_tai_ve(url, _TIMEOUT * 3), snapshots):
        ten = str(snap.get("name") or "").strip()
        if not ten:
            continue
        moi = nhan_tu_chu_thich(snap.get("annotations"))
        nhan_cua[ten] = max(nhan_cua.get(ten, "?"), moi, key=NHAN.index)
        if ten in lenh_can:
            thuoc_tinh = ((snap.get("inputSchema") or {}).get("properties") or {})
            gia_tri = (thuoc_tinh.get(lenh_can[ten]) or {}).get("enum") or []
            gop = set(lenh_cua.get(ten, [])) | {str(x) for x in gia_tri}
            lenh_cua[ten] = sorted(gop)
    if not nhan_cua:
        raise RuntimeError(f"{repo}@{the}: không có tệp snapshot tool nào trong {snapshots}")
    return nhan_cua, lenh_cua


# ----------------------------------------------------------------- comparing sets

def khac_biet(cu, moi):
    """`(added, removed, relabelled)` between two `{tool: label}` sets, each sorted."""
    chung = set(cu) & set(moi)
    return (sorted(set(moi) - set(cu)),
            sorted(set(cu) - set(moi)),
            sorted(t for t in chung if cu[t] != moi[t]))


def khac_biet_lenh(cu, moi):
    """Readable lines for commands added or dropped in the per-command tools; empty if same."""
    dong = []
    for tool in sorted(set(cu) | set(moi)):
        truoc, sau = set(cu.get(tool, [])), set(moi.get(tool, []))
        if sau - truoc:
            dong.append(f"{tool}: có lệnh mới " + ", ".join(sorted(sau - truoc)))
        if truoc - sau:
            dong.append(f"{tool}: mất lệnh " + ", ".join(sorted(truoc - sau)))
    return dong


# ----------------------------------------------------------------- offline structure check

def _la_ds_chu(v):
    return isinstance(v, list) and all(isinstance(x, str) for x in v)


def _loi_connector(rel, goc):
    tep = goc / rel
    if not tep.is_file():
        return [f"`connector` chỉ tới tệp không tồn tại: {rel}"]
    try:
        con = json.loads(tep.read_bytes())
    except ValueError as e:
        return [f"{rel} đọc không ra JSON: {e}"]
    if con.get("transport") != "http":
        return [f"{rel} không chạy từ xa (cần transport: http). MCP chạy bằng npx/uvx thì "
                f"`soi-ban-moi.py` đã mở thử thật rồi, không cần tệp theo dõi này"]
    return []


def loi_cau_truc(d, goc=GOC):
    """Problems in one watch file (already loaded with `doc`), without touching the network.
    An empty list means it is fine."""
    loi = [f"thiếu trường `{k}`" for k in ("connector", "repo", "snapshots", "da_soat")
           if not d.get(k)]
    tools = d.get("tools")
    if tools is None:
        loi.append("thiếu trường `tools` (tệp mới thì ghi {} rồi chạy --ghi-da-soat)")
    elif not (isinstance(tools, dict) and all(v in NHAN for v in tools.values())):
        loi.append(f"`tools` phải gom theo nhãn, mỗi nhãn là một trong {list(NHAN)} "
                   f"và một tool chỉ nằm ở một nhãn")
    rel = f"{d.get('connector') or ''}"
    if rel:
        loi += _loi_connector(rel, goc)
    repo = f"{d.get('repo') or ''}"
    la_url = repo.startswith(("http:", "https:"))
    if repo and (la_url or repo.count("/") != 1):
        loi.append(f"`repo` cần dạng chủ/tên trên GitHub, đang là '{repo}'")
    lenh = d.get("lenh")
    if lenh is not None and not (isinstance(lenh, dict) and all(_la_ds_chu(v) for v in lenh.values())):
        loi.append("`lenh` cần dạng {tên tool: [các lệnh]}")
    rieng = d.get("tool_chi_o_ban_tu_xa")
    if rieng is not None and not _la_ds_chu(rieng):
        loi.append("`tool_chi_o_ban_tu_xa` cần là danh sách tên tool")
    return loi

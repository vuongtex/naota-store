"""Store packs that track their author's GitHub repo ("theo goc" = follow the source).

Run from the store root:

    python tools/theo-goc.py                  sync every pack declared in theo-goc/*.json
    python tools/theo-goc.py <id> [<id> ...]  sync only the named packs
    python tools/theo-goc.py --check          say which packs have news upstream, write nothing
    python tools/theo-goc.py --text-only      write packs whose change is text only, hold back
                                              packs where a code file changed (CI pass 1)
    python tools/theo-goc.py --offline [<id> ...] [--index]
                                              no network: re-apply the configs, the translation
                                              files and the templates of this tool to the pack
                                              folders already in packs/. Versions stay put.
                                              index.json is left alone unless --index is given;
                                              then only name, description and category_label of
                                              those packs are mirrored (no version, no checksum).

`--kiem` and `--khong-ma` are accepted as old spellings of `--check` and `--text-only`.

Why this exists
---------------
A pack copied once from a third-party repo freezes at the day it was copied; the author keeps
improving the skills and nobody remembers to copy them again. A pack declared here is refreshed
by a daily CI job instead. Each pack has one file `theo-goc/<id>.json` naming the repo, the branch
and which folders to take. When the content changes, the pack gets a patch version, a new zip and
an `index.json` entry whose `upstream` block records the source commit. NAOTA does the rest: the
"new version in the Store" bell, the confirm screen, and keeping files the user edited.

Skills are copied byte for byte (no translation, no frontmatter edits). The only exception is the
`viet_lai` list below, and every pair in it is printed in the pack's docs/NGUON.md.

Config file (theo-goc/<id>.json)
--------------------------------
Top level:
  repo, ref            GitHub owner/name and branch (tools/kiem-tra.py reads these two as well).
                       A full 40-hex commit is accepted too: the pack is then pinned to it and a
                       sync never brings anything newer.
  tat                  true = do not sync this pack at all (folder and entry stay as they are)
  chi_cap_nhat_ref     true = the pack ships no upstream file (its manifest has a github `fetch`
                       block that NAOTA downloads at install time). A sync then only looks up the
                       newest commit of `ref` and, when it moved, writes it into `fetch.ref`,
                       bumps the patch version and refreshes the zip and the index entry. Such a
                       change always waits for review: it changes what every install downloads,
                       and the upstream licence may have changed with it.
  ghi_chu              free text for people; ignored, like every key starting with "_"
  tep_giay_phep        licence files to look for at the repo root (default ["LICENSE"]); the
                       first ones found are copied to docs/LICENSE-goc<suffix>
  giay_phep_ghi_chu    list of lines written to docs/GIAY-PHEP.md, for repos that state a licence
                       without shipping a licence file
  kem_tep              [{nguon, dich}]: a file the store adds to a skill because the author's repo
                       lacks it (the licence text of a bundled font). `nguon` sits under
                       theo-goc/kem/, `dich` is <skill>/<path>. Never overwrites: once the
                       author ships the file, theirs wins
  hien_thi             the Store card: name{vi,en}, description{vi,en}, author, category,
                       category_label{vi,en}, license, optional icon and compat
  them_truoc_slug      prefix put in front of every agent slug, so it cannot clash with an agent
                       the user already has
  the_chung            one extra tag given to every agent of the pack
  nhom_store           category labels {category: {vi, en}} used by agent entries and split packs
  tach                 id prefix ending with "." (e.g. "naota.agency."): every agent also becomes
                       its own small pack. tools/kiem-tra.py reads this key too.
  lay                  list of copy entries, see below

A copy entry in `lay`:
  thu_muc       folder in the repo ("." is the repo root)
  kieu          "skills" or "agents": where the result goes inside the pack
  chi_lay       take only these names        bo_qua     skip these names
  ten_moi       {upstream name: name in the pack}, for slug clashes with other packs
  mot_skill     the folder itself is one skill (SKILL.md right there); value = folder name in pack
  bo_duong_dan  with mot_skill: relative paths not to copy (tests, demo media, other skills)
  tep_phang     the repo keeps each skill as a flat `name.md` file; each one (README aside)
                becomes `<name>/SKILL.md`, unchanged
  chep_them     [{nguon, dich}]: a shared file or folder from elsewhere in the repo, copied into
                one skill of this entry (dich = "<skill>/<path>"), where the author's own
                installer puts it. Never overwrites a skill file.
  viet_lai      [{cu, moi}]: plain string replacement, in order, only inside the `.md` files of
                this entry's skills (shared `.md` files included). Used because a Claude Code
                plugin gets ${CLAUDE_PLUGIN_ROOT} and NAOTA does not; the target should use
                ${CLAUDE_SKILL_DIR}, which NAOTA fills in like Claude Code does. A pair that no
                longer matches anything is an error, so a stale pair cannot ship a broken command.
  nhom_agent    (agents) {vi, en} group label, also the first tag
  muc_store     (agents) Store category of the split packs, declared in nhom_store

Agent packs
-----------
Repos such as agency-agents keep one `.md` per agent with Claude Code style frontmatter. NAOTA
reads `name`, `role`, `tags`, `group`, so the tool writes those (Vietnamese from
theo-goc/dich/<id>.json when present: {upstream file stem: [name, description]}) and keeps every
other upstream frontmatter line. The upstream name moves to `ten_ban_dau`, the upstream path to
`lay_tu`. The prompt body below the frontmatter is never touched. An agent with no translation
uses the English text and does not block the sync.

Split packs (`tach`) are rebuilt in the same run from the same bytes. Each one bumps when its own
agent changes and disappears when upstream drops the agent. They carry `thuoc_goi` (the bundle
id) and no `upstream`, so only the bundle shows in the Store's suggested list.

When a human must look
----------------------
Every pack in the store is read before it is merged. The daily job keeps that rule by splitting:
  - only pictures, fonts or pages this tool writes itself changed: pushed straight to main;
  - anything else changed or appeared, text included: written on a side branch with a pull
    request, so NAOTA never sees it before the owner merged it. A skill or agent text is an
    instruction to an AI holding the owner's tools: if an author's account is taken over, one
    changed sentence is enough, so text is not safer than a script here.
The tool reports the held-back packs through $GITHUB_OUTPUT (`cho_doc=`), see the workflow.

Copy rules, refuse by default
-----------------------------
Same caps as NAOTA's installer (pack_install.py), so a synced pack always installs: no symlinks,
no secret-looking names (.env, private keys), at most 500 files, 5 MB per file, 40 MB per pack.
Breaking a cap fails the job and leaves the pack at its old version.
"""
from pathlib import Path
import contextlib
import datetime
import hashlib
import importlib.util
import io
import json
import os
import re
import sys
import tempfile
import shutil
import subprocess

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))
import manifest_goi  # noqa: E402
CONFIG_DIR = ROOT / "theo-goc"
PACKS_DIR = ROOT / "packs"
INDEX_PATH = ROOT / "index.json"
DIST_DIR = ROOT / "dist"
# Tests point this at local bare repos; CI and real runs always use GitHub.
GIT_BASE = os.environ.get("THEO_GOC_GIT_GOC") or "https://github.com/"
GITHUB = "https://github.com/"
STORE_TREE = "https://github.com/vuongtex/naota-store/tree/main/packs/"

PACK_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
REPO_NAME = re.compile(r"^[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}$")
BRANCH = re.compile(r"^[A-Za-z0-9._/-]{1,100}$")
FULL_SHA = re.compile(r"^[0-9a-f]{40}$")
# The `ref:` line inside a block-style `fetch:` map of a manifest.
FETCH_REF_LINE = re.compile(r"^(\s+ref:[ \t]*)([\"']?)([^\"'\s#]*)([\"']?)(.*)$")
SLUG_PREFIX = re.compile(r"^[a-z0-9-]{0,16}$")
SPLIT_PREFIX = re.compile(r"^[a-z0-9][a-z0-9.-]{0,30}\.$")
FM_KEY = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*):(.*)$")
FRONTMATTER = re.compile(r"---\r?\n(.*?)\r?\n---[ \t]*(\r?\n|$)", re.S)
TABLE_ROW = re.compile(r"^\| `([^`]+)` \| `([^`]+)` \|$")
# U+2014 and U+2013: the store never prints them in text it writes itself (cards, manifests).
DASHES = re.compile("\\s*[\u2014\u2013]\\s*")

LABEL_NAME, LABEL_FROM = "ten_ban_dau", "lay_tu"
# Frontmatter keys owned by NAOTA. An upstream line with one of these keys is dropped so no key
# appears twice. "ten_goc" and "nguon" are the labels older runs of this tool wrote.
OWN_KEYS = frozenset({"type", "slug", "name", "role", "tags", "group", LABEL_NAME, LABEL_FROM,
                      "ten_goc", "nguon"})
JUNK_DIRS = frozenset({"__pycache__", ".git", ".DS_Store", ".pytest_cache", "node_modules"})
SECRET_NAMES = frozenset({".env", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519"})
SECRET_SUFFIXES = (".pem", ".p12", ".pfx", ".key", ".ppk")
# Only pictures and fonts may change without review. In this store text IS what runs: a SKILL.md or
# an agent file is an order to an AI that holds the owner's tools, and a template or a licence can
# change what customers may do. SVG and HTML can carry scripts, so they wait too.
INERT_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".ttf", ".otf", ".woff", ".woff2")
# File stems that are never a flat skill or an agent, whatever folder they sit in.
TEXT_STEMS = frozenset({"LICENSE", "NOTICE", "README", "AUTHORS", "CHANGELOG"})
# Written by this tool from the store's own config, not by the upstream author.
OWN_DOCS = frozenset({"docs/NGUON.md", "docs/GIAY-PHEP.md"})
MAX_FILES, MAX_FILE_BYTES, MAX_PACK_BYTES = 500, 5 * 1024 * 1024, 40 * 1024 * 1024
CARD_KEYS = ("name", "description", "author", "category", "category_label", "license")


class SyncError(Exception):
    """A pack cannot be synced; the pack on disk is left as it was."""


# ---------------------------------------------------------------------------- config

def _rel_ok(value, strict: bool = False) -> bool:
    """A relative repo path with no way out of the repo."""
    v = str(value or "")
    parts = v.split("/")
    if not v or v.startswith("/") or ".." in parts:
        return False
    return not strict or ("" not in parts and v not in (".", "./"))


def _vi_en(value) -> bool:
    return isinstance(value, dict) and bool(value.get("vi")) and bool(value.get("en"))


def _check_entry(pid: str, cfg: dict, e: dict) -> None:
    def no(msg):
        raise SyncError(f"{pid}: {msg}")

    if not isinstance(e, dict):
        no("mỗi mục trong `lay` phải là một object")
    if not _rel_ok(e.get("thu_muc")):
        no(f"`thu_muc` không hợp lệ: {e.get('thu_muc')!r}")
    kind = e.get("kieu")
    if kind not in ("skills", "agents"):
        no(f"`kieu` chỉ nhận skills hoặc agents, đang là {kind!r}")
    for key in ("chi_lay", "bo_qua", "bo_duong_dan", "chep_them", "viet_lai"):
        if not isinstance(e.get(key, []), list):
            no(f"`{key}` phải là danh sách")
    if not isinstance(e.get("ten_moi", {}), dict):
        no("`ten_moi` phải là map tên gốc -> tên mới")
    flat = e.get("tep_phang", False)
    if not isinstance(flat, bool) or (flat and e.get("mot_skill")):
        no("`tep_phang` là true/false và không đi chung với `mot_skill`")
    for path in e.get("bo_duong_dan") or []:
        if not _rel_ok(path):
            no(f"`bo_duong_dan` không hợp lệ: {path!r}")
    folder_skills = kind == "skills" and not flat
    extras = e.get("chep_them") or []
    if extras and not folder_skills:
        no("`chep_them` chỉ dùng cho mục skill dạng thư mục")
    for x in extras:
        if not (isinstance(x, dict) and _rel_ok(x.get("nguon"), True) and _rel_ok(x.get("dich"), True)):
            no(f"`chep_them` cần cặp nguon/dich hợp lệ: {x!r}")
        if len(x["dich"].split("/")) < 2:
            no(f"`chep_them.dich` phải có dạng <skill>/<đường dẫn>: {x['dich']!r}")
    swaps = e.get("viet_lai") or []
    if swaps and not folder_skills:
        no("`viet_lai` chỉ dùng cho mục skill dạng thư mục")
    for s in swaps:
        ok = (isinstance(s, dict) and set(s) == {"cu", "moi"}
              and all(isinstance(s[k], str) and "\n" not in s[k] for k in ("cu", "moi"))
              and s["cu"] and s["cu"] != s["moi"])
        if not ok:
            no(f"`viet_lai` cần cặp cu/moi là chuỗi một dòng, khác nhau: {s!r}")
    if kind == "agents":
        if e.get("mot_skill") or flat or e.get("bo_duong_dan"):
            no("mục agents không nhận `mot_skill`, `tep_phang`, `bo_duong_dan`")
        if not _vi_en(e.get("nhom_agent")):
            no("mục agents cần `nhom_agent` có vi và en")
        if e.get("muc_store") not in (cfg.get("nhom_store") or {}):
            no(f"`muc_store` {e.get('muc_store')!r} chưa khai trong `nhom_store`")


def load_config(pid: str) -> dict:
    """Read and validate theo-goc/<pid>.json. One bad field refuses the whole pack."""
    if not PACK_ID.match(pid):
        raise SyncError(f"id không hợp lệ: {pid!r}")
    cfg = json.loads((CONFIG_DIR / f"{pid}.json").read_text(encoding="utf-8"))
    if not isinstance(cfg, dict):
        raise SyncError(f"{pid}: tệp cấu hình phải là object")
    if not REPO_NAME.match(str(cfg.get("repo") or "")):
        raise SyncError(f"{pid}: `repo` phải có dạng chủ/tên")
    ref = str(cfg.get("ref") or "")
    if not BRANCH.match(ref) or ".." in ref:
        raise SyncError(f"{pid}: `ref` không hợp lệ")
    for flag in ("tat", "chi_cap_nhat_ref"):
        if not isinstance(cfg.get(flag, False), bool):
            raise SyncError(f"{pid}: `{flag}` phải là true/false")
    if cfg.get("chi_cap_nhat_ref") and cfg.get("tach"):
        raise SyncError(f"{pid}: `chi_cap_nhat_ref` không đi chung với `tach`")
    entries = cfg.get("lay")
    if not isinstance(entries, list) or not entries:
        raise SyncError(f"{pid}: thiếu `lay`")
    for e in entries:
        _check_entry(pid, cfg, e)
    if not SLUG_PREFIX.match(str(cfg.get("them_truoc_slug") or "")):
        raise SyncError(f"{pid}: `them_truoc_slug` chỉ gồm chữ thường, số, gạch nối, tối đa 16 ký tự")
    for cat, label in (cfg.get("nhom_store") or {}).items():
        if not _vi_en(label):
            raise SyncError(f"{pid}: `nhom_store.{cat}` cần vi và en")
    if cfg.get("tach"):
        if not SPLIT_PREFIX.match(str(cfg["tach"])):
            raise SyncError(f"{pid}: `tach` là tiền tố id kết thúc bằng dấu chấm, ví dụ `naota.agency.`")
        if not any(e["kieu"] == "agents" for e in entries):
            raise SyncError(f"{pid}: `tach` chỉ dùng cho gói có agent")
    for key in ("tep_giay_phep", "giay_phep_ghi_chu"):
        val = cfg.get(key, [])
        if not (isinstance(val, list) and all(isinstance(x, str) for x in val)):
            raise SyncError(f"{pid}: `{key}` phải là danh sách chuỗi")
    if any(not _rel_ok(x, True) for x in cfg.get("tep_giay_phep") or []):
        raise SyncError(f"{pid}: `tep_giay_phep` có đường dẫn không hợp lệ")
    for x in cfg.get("kem_tep") or []:
        if not (isinstance(x, dict) and _rel_ok(x.get("nguon"), True) and _rel_ok(x.get("dich"), True)
                and "/" in x["dich"] and (CONFIG_DIR / "kem" / x["nguon"]).is_file()):
            raise SyncError(f"{pid}: `kem_tep` cần tệp có thật trong theo-goc/kem/ và chỗ đặt "
                            f"<skill>/<đường dẫn>: {x!r}")
    card = cfg.get("hien_thi") or {}
    for key in CARD_KEYS:
        if not card.get(key):
            raise SyncError(f"{pid}: thiếu `hien_thi.{key}`")
    return cfg


def load_translations(pid: str) -> dict:
    """theo-goc/dich/<pid>.json: {upstream file stem: [vi name, vi description]}; keys that
    start with "_" are notes. A missing file means no translation."""
    path = CONFIG_DIR / "dich" / f"{pid}.json"
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise SyncError(f"{path.name}: bảng dịch phải là map")
    return {k: v for k, v in data.items() if not k.startswith("_")}


# ---------------------------------------------------------------------------- fetching

def _run_git(*args, cwd=None) -> str:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_LFS_SKIP_SMUDGE": "1"}
    done = subprocess.run(["git", *args], cwd=cwd, env=env, capture_output=True, text=True, timeout=600)
    if done.returncode:
        raise SyncError(f"git {' '.join(args[:2])}: {(done.stderr or done.stdout).strip()[:300]}")
    return done.stdout.strip()


def fetch_upstream(cfg: dict, dest: Path) -> str:
    """Shallow, blobless, sparse clone of the declared branch; returns the commit id.

    Only the folders the config needs are checked out (root files such as LICENSE come with the
    cone anyway): some repos weigh hundreds of MB for a few MB of skills, and this runs daily.
    A skill at the repo root (thu_muc ".") needs the full tree."""
    url = f"{GIT_BASE}{cfg['repo']}.git"
    pinned = bool(FULL_SHA.match(cfg["ref"]))
    if pinned:
        # `clone --branch` takes no commit id: start an empty repo and fetch just that commit.
        dest.mkdir(parents=True, exist_ok=True)
        _run_git("init", "--quiet", str(dest))
        _run_git("remote", "add", "origin", url, cwd=dest)
        _run_git("fetch", "--quiet", "--depth", "1", "--filter=blob:none", "origin", cfg["ref"], cwd=dest)
    else:
        # autocrlf off: a Windows checkout must not turn upstream LF files into CRLF copies.
        _run_git("-c", "core.autocrlf=false", "clone", "--quiet", "--depth", "1", "--filter=blob:none",
                 "--sparse",
                 "--branch", cfg["ref"], url, str(dest))
    wanted = set()
    for e in cfg["lay"]:
        wanted.add(e["thu_muc"])
        for x in e.get("chep_them") or []:
            # A cone pattern names folders, so a shared FILE also needs its parent folder.
            wanted.add(x["nguon"])
            if "/" in x["nguon"]:
                wanted.add(x["nguon"].rsplit("/", 1)[0])
    if "." in wanted:
        _run_git("sparse-checkout", "disable", cwd=dest)
    else:
        _run_git("sparse-checkout", "set", "--skip-checks", *sorted(wanted), cwd=dest)
    if pinned:
        _run_git("-c", "core.autocrlf=false", "checkout", "--quiet", "FETCH_HEAD", cwd=dest)
    return _run_git("rev-parse", "HEAD", cwd=dest)


def latest_commit(cfg: dict) -> str:
    """The commit `ref` points at upstream right now (the ref itself when it is a commit)."""
    if FULL_SHA.match(cfg["ref"]):
        return cfg["ref"]
    out = _run_git("ls-remote", f"{GIT_BASE}{cfg['repo']}.git", f"refs/heads/{cfg['ref']}")
    sha = out.split()[0] if out else ""
    if not FULL_SHA.match(sha):
        raise SyncError(f"repo gốc không có nhánh `{cfg['ref']}`")
    return sha


# ---------------------------------------------------------------------------- copying

def _vet(path: Path, repo: Path) -> None:
    """Refuse symlinks, secret-looking names and oversized files."""
    rel = path.relative_to(repo).as_posix()
    if path.is_symlink():
        raise SyncError(f"không chép liên kết mềm: {rel}")
    low = path.name.lower()
    if (low in SECRET_NAMES or low.startswith((".env", "id_rsa")) or low.endswith(SECRET_SUFFIXES)):
        raise SyncError(f"tên tệp nhạy cảm: {rel}")
    if path.stat().st_size > MAX_FILE_BYTES:
        raise SyncError(f"tệp lớn hơn 5 MB: {rel}")


def _skipped(rel: Path, excluded) -> bool:
    if JUNK_DIRS.intersection(rel.parts):
        return True
    return any(rel.parts[:len(Path(x).parts)] == Path(x).parts for x in excluded)


def _copy_folder(src: Path, dst: Path, repo: Path, excluded=()) -> None:
    for item in sorted(src.rglob("*")):
        rel = item.relative_to(src)
        if _skipped(rel, excluded):
            continue
        if src == repo and rel.parts and rel.parts[0].startswith("."):
            continue  # skill at the repo root: .github, .claude ... belong to the repo
        if item.is_symlink() or item.is_file():
            _vet(item, repo)
            target = dst / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(item, target)


def _pick(names, entry: dict, what: str) -> list:
    """Filter by chi_lay/bo_qua; every chi_lay name must still exist upstream."""
    only, skip = set(entry.get("chi_lay") or []), set(entry.get("bo_qua") or [])
    kept = [n for n in names if (not only or n in only) and n not in skip]
    gone = only - set(names)
    if gone:
        raise SyncError(f"repo gốc không còn {what}: {', '.join(sorted(gone))}")
    return kept


def _skill_sources(entry: dict, src: Path) -> list:
    """[(upstream path, name in pack, source label for NGUON.md)] for one skills entry."""
    rename = entry.get("ten_moi") or {}
    base = entry["thu_muc"]
    if entry.get("mot_skill"):
        if not (src / "SKILL.md").is_file():
            raise SyncError(f"repo gốc không còn {base}/SKILL.md")
        return [(src, entry["mot_skill"], base)]
    if entry.get("tep_phang"):
        files = {f.stem: f for f in sorted(src.iterdir())
                 if f.is_file() and not f.is_symlink() and f.suffix == ".md"
                 and f.stem.upper() not in TEXT_STEMS}
        return [(files[s], rename.get(s, s), f"{base}/{files[s].name}")
                for s in _pick(list(files), entry, "skill")]
    dirs = {d.name: d for d in sorted(src.iterdir())
            if d.is_dir() and not d.is_symlink() and (d / "SKILL.md").is_file()}
    return [(dirs[n], rename.get(n, n), f"{base}/{n}") for n in _pick(list(dirs), entry, "skill")]


def _copy_extra(x: dict, repo: Path, skills_dir: Path, own: list) -> None:
    """One chep_them item: copy a shared file/folder into one skill of the same entry."""
    if x["dich"].split("/")[0] not in own:
        raise SyncError(f"`chep_them` trỏ vào skill không thuộc mục này: {x['dich']!r}")
    src, dst = repo / x["nguon"], skills_dir / x["dich"]
    if src.is_symlink() or not (src.is_file() or src.is_dir()):
        raise SyncError(f"repo gốc không còn {x['nguon']}")
    pairs = []
    if src.is_file():
        _vet(src, repo)
        pairs.append((src, dst))
    else:
        for item in sorted(src.rglob("*")):
            rel = item.relative_to(src)
            if _skipped(rel, ()):
                continue
            if item.is_symlink() or item.is_file():
                _vet(item, repo)
                pairs.append((item, dst / rel))
    for a, b in pairs:
        if b.exists():
            raise SyncError(f"`chep_them` sẽ đè tệp có sẵn: {b.relative_to(skills_dir).as_posix()}")
        b.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(a, b)


def _apply_swap(pair: dict, folders: list) -> None:
    """Replace pair['cu'] with pair['moi'] in every .md under these skill folders. Bytes are
    decoded and re-encoded as they are, so line endings survive. Zero hits is an error."""
    hits = 0
    for folder in folders:
        for md in sorted(folder.rglob("*.md")):
            if md.is_symlink() or not md.is_file():
                continue
            text = md.read_bytes().decode("utf-8")
            n = text.count(pair["cu"])
            if n:
                hits += n
                md.write_bytes(text.replace(pair["cu"], pair["moi"]).encode("utf-8"))
    if not hits:
        raise SyncError(f"`viet_lai` không còn khớp chỗ nào ở repo gốc: {pair['cu']!r}")


# ---------------------------------------------------------------------------- agents

def _fm_blocks(text: str) -> list:
    """Frontmatter as [(key or None, [lines])]. A key owns the lines below it up to the next
    key (folded values, `- item` lists). Plain parsing, so CI needs no PyYAML."""
    blocks = []
    for line in text.splitlines():
        hit = FM_KEY.match(line)
        if hit:
            blocks.append((hit.group(1), [line]))
        elif blocks:
            blocks[-1][1].append(line)
        else:
            blocks.append((None, [line]))
    return blocks


_FOLD_MARKS = frozenset({"", ">", "|", ">-", "|-", ">+", "|+"})


def _scalar(lines: list) -> str:
    """Text value of one frontmatter key: one line, a `>`/`|` block, or a wrapped plain value."""
    head = lines[0].split(":", 1)[1].strip()
    tail = [s.strip() for s in lines[1:] if s.strip()]
    text = " ".join(tail if head in _FOLD_MARKS else [head, *tail])
    if len(text) > 1 and text[0] == text[-1] and text[0] in "\"'":
        inner = text[1:-1]
        if text[0] == '"':
            text = inner.replace('\\"', '"').replace("\\\\", "\\")
        else:
            text = inner.replace("''", "'")
    return text.strip()


def _undash(text) -> str:
    return DASHES.sub(" - ", text or "").strip()


def _clip(text, limit: int) -> str:
    """Cut on a word boundary and add "...". NAOTA cuts names at 120, descriptions at 300."""
    flat = " ".join((text or "").split())
    if len(flat) <= limit:
        return flat
    return flat[:limit - 3].rsplit(" ", 1)[0].rstrip(",;: ") + "..."


def _put(path: Path, text: str) -> None:
    """Write UTF-8 with LF line ends on every OS (write_text would emit CRLF on Windows)."""
    path.write_bytes(text.encode("utf-8"))


def _quote(value) -> str:
    return json.dumps(str(value), ensure_ascii=False)


def _compose_agent(slug: str, original_name: str, kept: list, body: str, cfg: dict, entry: dict,
                   vi, rel: str):
    """Build the NAOTA agent file. `kept` are the upstream frontmatter blocks NAOTA does not own,
    in upstream order; `body` is everything after the closing --- and is returned unchanged.
    Returns (file text, card info)."""
    if vi is not None and not (isinstance(vi, list) and len(vi) == 2
                               and all(isinstance(s, str) and s for s in vi)):
        raise SyncError(f"bảng dịch: mục của {rel} phải là [tên, mô tả]")
    values = {k: _scalar(lines) for k, lines in kept if k}
    desc_en = _clip(_undash(values.get("description")), 300)
    name_en = _clip(_undash(original_name), 120)
    name_vi = _clip(vi[0], 120) if vi else name_en
    desc_vi = _clip(vi[1], 300) if vi else desc_en
    group = entry["nhom_agent"]["vi"]
    tags = [group] + ([cfg["the_chung"]] if cfg.get("the_chung") else [])
    head = ["---", "type: agent", f"slug: {slug}", f"name: {_quote(name_vi)}",
            f"role: {_quote(desc_vi)}", "tags:"]
    head += [f"- {_quote(t)}" for t in tags]
    head += [f"group: {_quote(group)}", f"{LABEL_NAME}: {_quote(original_name)}",
             f"{LABEL_FROM}: {_quote(cfg['repo'] + '/' + rel)}"]
    for _, lines in kept:
        head += lines
    card = {"ten_vi": name_vi, "ten_en": name_en, "mo_ta_vi": desc_vi,
            "mo_ta_en": desc_en or desc_vi, "category": entry["muc_store"], "tu": rel}
    return "\n".join(head + ["---"]) + "\n" + body, card


def _split_upstream_agent(text: str, slug: str, rel: str):
    """Upstream agent file -> (original name, kept blocks, body)."""
    hit = FRONTMATTER.match(text)
    if not hit:
        raise SyncError(f"agent không có phần đầu (frontmatter): {rel}")
    blocks = _fm_blocks(hit.group(1))
    names = [_scalar(lines) for k, lines in blocks if k == "name"]
    kept = [(k, lines) for k, lines in blocks if k not in OWN_KEYS]
    return (names[0] if names else "") or slug, kept, text[hit.end():]


def _split_pack_agent(text: str, rel_hint: str = ""):
    """An agent file this tool wrote earlier -> (original name, kept blocks, body, upstream path).
    Undoes _compose_agent so --offline can rebuild with new labels/translations. Lines that sat
    above the first upstream key end up below our last own key; they are moved back in front."""
    hit = FRONTMATTER.match(text)
    if not hit:
        raise SyncError(f"tệp agent trong gói không có phần đầu: {rel_hint}")
    orphans, kept, original, source = [], [], "", ""
    for key, lines in _fm_blocks(hit.group(1)):
        if key not in OWN_KEYS:
            kept.append((key, lines))
            continue
        extra = [s for s in lines[1:] if not (key == "tags" and s.startswith("- "))]
        orphans += extra
        raw = lines[0].split(":", 1)[1].strip()
        try:
            value = json.loads(raw)
        except ValueError:
            value = _scalar(lines[:1])
        if key in (LABEL_NAME, "ten_goc"):
            original = str(value)
        elif key in (LABEL_FROM, "nguon"):
            source = str(value)
    if orphans:
        kept.insert(0, (None, orphans))
    return original, kept, text[hit.end():], source


def _copy_agent_entry(cfg: dict, entry: dict, src: Path, repo: Path, out: Path, taken: list,
                      sources: dict, info: dict, translations: dict) -> None:
    """Every .md with frontmatter under `src` (sub folders too) becomes agents/<prefix><stem>.md.
    chi_lay, bo_qua and ten_moi work on the upstream file stem."""
    found = [f for f in sorted(src.rglob("*.md"))
             if not any(p.startswith(".") or p in JUNK_DIRS for p in f.relative_to(src).parts)
             and f.stem.upper() not in TEXT_STEMS]
    by_stem = {}
    for f in found:
        by_stem.setdefault(f.stem, []).append(f)
    chosen = set(_pick(list(by_stem), entry, "agent"))
    rename = entry.get("ten_moi") or {}
    for f in found:
        if f.stem not in chosen:
            continue
        _vet(f, repo)
        if not f.is_file():
            continue
        slug = (cfg.get("them_truoc_slug") or "") + rename.get(f.stem, f.stem)
        if not PACK_ID.match(slug):
            raise SyncError(f"tên agent không hợp lệ: {slug!r}")
        if slug in taken:
            raise SyncError(f"hai mục cùng tên: {slug}")
        rel = f.relative_to(repo).as_posix()
        original, kept, body = _split_upstream_agent(f.read_text(encoding="utf-8"), slug, rel)
        text, card = _compose_agent(slug, original, kept, body, cfg, entry, translations.get(f.stem), rel)
        (out / "agents").mkdir(parents=True, exist_ok=True)
        _put(out / "agents" / f"{slug}.md", text)
        taken.append(slug)
        sources[slug] = rel
        info[slug] = dict(card, den="agents", goc=f.stem)


# ---------------------------------------------------------------------------- generated docs

def _licence_line(cfg: dict) -> str:
    line = (f"Giấy phép của tác giả: **{cfg['hien_thi']['license']}**. "
            "Bản gốc của giấy phép, nếu repo có, nằm ở `docs/LICENSE-goc*`.")
    if cfg.get("giay_phep_ghi_chu"):
        line += " Repo không có tệp giấy phép riêng, đọc thêm `docs/GIAY-PHEP.md`."
    return line


def source_page(cfg: dict, sources: dict, info: dict = None) -> str:
    """docs/NGUON.md of a bundle. It holds no date or commit on purpose: this file is part of the
    content comparison, and a value that changes every run would bump the pack every day."""
    repo, url = cfg["repo"], GITHUB + cfg["repo"]
    has_agents = any(v.get("den") == "agents" for v in (info or {}).values())
    out = ["# Gói này lấy từ đâu", ""]
    if has_agents:
        out += [f"Các agent trong gói lấy từ [{repo}]({url}), nhánh `{cfg['ref']}`.",
                "Lời dặn của mỗi agent giữ y như tác giả viết: không dịch, không cắt bớt.",
                "Kho chỉ thêm vài dòng ở đầu tệp để Naota đọc được: `type`, `slug`, `name` và `role`",
                f"bằng tiếng Việt, `tags`, `group`. Tên gốc của agent ở dòng `{LABEL_NAME}`, đường dẫn",
                f"tệp gốc ở dòng `{LABEL_FROM}`. Các dòng khác của tác giả giữ nguyên."]
    else:
        out += [f"Các skill trong gói chép từ [{repo}]({url}), nhánh `{cfg['ref']}`.",
                "Chữ trong skill giữ y như tác giả viết: không dịch, không cắt bớt, không đổi phần đầu tệp."]
    out += ["",
            "Mỗi ngày kho tự so với repo của tác giả bằng `tools/theo-goc.py`. Tác giả sửa thì gói",
            "có bản mới. Naota báo ở cái chuông, bạn bấm Cập nhật là xong. Tệp nào bạn đã tự sửa",
            "thì Naota giữ nguyên, không chép đè. Mã commit của bản đang phát hành ghi ở",
            "`upstream.commit` trong `index.json`.",
            "", _licence_line(cfg), "",
            "| Agent | Tệp gốc |" if has_agents else "| Skill | Lấy từ thư mục |", "|---|---|"]
    out += [f"| `{name}` | `{src}` |" for name, src in sources.items()]
    extras = [x for e in cfg["lay"] for x in e.get("chep_them") or []]
    if extras:
        out += ["", "Vài tệp dùng chung của repo được chép thêm vào skill, đặt đúng chỗ bộ cài của",
                "tác giả đặt chúng:", "", "| Nằm trong gói | Lấy từ repo |", "|---|---|"]
        out += [f"| `skills/{x['dich']}` | `{x['nguon']}` |" for x in extras]
    added = cfg.get("kem_tep") or []
    if added:
        out += ["", "Repo của tác giả thiếu vài tệp giấy phép đi kèm. Kho lấy đúng bản chính thức và",
                "thêm vào gói:", ""]
        out += [f"- `skills/{x['dich']}`" for x in added]
    swaps = [s for e in cfg["lay"] for s in e.get("viet_lai") or []]
    if swaps:
        out += ["", "Chỗ duy nhất kho sửa chữ: trong tệp `.md`, các chuỗi dưới đây được thay, giống bộ",
                "cài tay của tác giả. Lý do: trong Naota mỗi skill nằm riêng một thư mục, không có thư mục",
                "chung của plugin Claude Code. `CLAUDE_SKILL_DIR` là thư mục của skill đang chạy.", "",
                "| Chữ gốc | Chữ trong gói |", "|---|---|"]
        out += [f"| `{s['cu']}` | `{s['moi']}` |" for s in swaps]
    return "\n".join(out) + "\n"


def _file_url(cfg: dict, rel: str) -> str:
    return f"{GITHUB}{cfg['repo']}/blob/{cfg['ref']}/{rel}"


def split_source_page(pid: str, cfg: dict, slug: str, rel: str) -> str:
    return "\n".join([
        f"# Agent `{slug}` lấy từ đâu", "",
        f"Đây là một agent lẻ, tách ra từ gói `{pid}`.",
        f"Tệp gốc: [{cfg['repo']}/{rel}]({_file_url(cfg, rel)}).",
        "Lời dặn giữ y như tác giả viết. Đầu tệp có thêm vài dòng cho Naota, xem `docs/NGUON.md`",
        f"của gói `{pid}`. Tác giả sửa agent này thì gói có bản mới, Naota báo ở cái chuông.", "",
        f"Giấy phép của tác giả: **{cfg['hien_thi']['license']}**, bản gốc ở `docs/LICENSE-goc*`.",
    ]) + "\n"


def _write_docs(cfg: dict, repo, out: Path, sources: dict, info: dict) -> None:
    """docs/: licence copies (only when `repo` is given), GIAY-PHEP.md, NGUON.md."""
    docs = out / "docs"
    docs.mkdir(parents=True, exist_ok=True)
    if repo is not None:
        for name in cfg.get("tep_giay_phep") or ["LICENSE"]:
            p = repo / name
            if p.is_file() and not p.is_symlink():
                shutil.copyfile(p, docs / ("LICENSE-goc" + (Path(name).suffix or ".txt")))
    notice = docs / "GIAY-PHEP.md"
    if cfg.get("giay_phep_ghi_chu"):
        _put(notice, "\n".join(cfg["giay_phep_ghi_chu"]) + "\n")
    elif notice.exists():
        notice.unlink()
    _put(docs / "NGUON.md", source_page(cfg, sources, info))


# ---------------------------------------------------------------------------- build

def _add_store_files(cfg: dict, folder: Path) -> None:
    """Place the `kem_tep` files into the skills of `folder`; a file already there stays."""
    for x in cfg.get("kem_tep") or []:
        target = folder / "skills" / x["dich"]
        if not (folder / "skills" / x["dich"].split("/")[0]).is_dir():
            raise SyncError(f"`kem_tep` trỏ vào skill không có trong gói: {x['dich']!r}")
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(CONFIG_DIR / "kem" / x["nguon"], target)


def build_pack(cfg: dict, repo: Path, out: Path, info: dict = None, translations: dict = None) -> list:
    """Lay the new pack content out in `out`, shaped as it will sit in the pack. Returns item
    names in copy order. `info` (if given) receives {name: details}: `den` for every item, plus
    card text, category and upstream path for agents (used for manifests and split packs)."""
    info = {} if info is None else info
    names, sources = [], {}
    for e in cfg["lay"]:
        src = repo / e["thu_muc"]
        if not src.is_dir():
            raise SyncError(f"repo gốc không còn thư mục {e['thu_muc']}")
        if e["kieu"] == "agents":
            _copy_agent_entry(cfg, e, src, repo, out, names, sources, info, translations or {})
            continue
        found = _skill_sources(e, src)
        for path, name, label in found:
            if not PACK_ID.match(name):
                raise SyncError(f"tên skill không hợp lệ: {name!r}")
            if name in names:
                raise SyncError(f"hai skill cùng tên: {name}")
            names.append(name)
            info[name] = {"den": "skills"}
            sources[name] = label
            target = out / "skills" / name
            if e.get("tep_phang"):
                _vet(path, repo)
                target.mkdir(parents=True)
                shutil.copyfile(path, target / "SKILL.md")
            else:
                _copy_folder(path, target, repo, e.get("bo_duong_dan") or ())
        own = [name for _, name, _ in found]
        for x in e.get("chep_them") or []:
            _copy_extra(x, repo, out / "skills", own)
        for pair in e.get("viet_lai") or []:
            _apply_swap(pair, [out / "skills" / n for n in own])
    if not names:
        raise SyncError("thư mục đã khai ở repo gốc không có mục nào")
    _add_store_files(cfg, out)
    _write_docs(cfg, repo, out, sources, info)
    files = [p for p in out.rglob("*") if p.is_file()]
    if len(files) > MAX_FILES:
        raise SyncError(f"quá {MAX_FILES} tệp ({len(files)})")
    if sum(p.stat().st_size for p in files) > MAX_PACK_BYTES:
        raise SyncError("gói lớn hơn 40 MB")
    return names


# ---------------------------------------------------------------------------- manifest/index

def _digest_tree(base: Path, parts: list) -> dict:
    """{relative path: sha256} for the folders of a pack that upstream controls."""
    digests = {}
    for part in parts:
        folder = base / part
        if folder.is_dir():
            for f in sorted(folder.rglob("*")):
                if f.is_file():
                    digests[f.relative_to(base).as_posix()] = hashlib.sha256(f.read_bytes()).hexdigest()
    return digests


def current_version(folder: Path) -> str:
    try:
        lines = (folder / "naota-pack.yaml").read_text(encoding="utf-8").splitlines()
    except OSError:
        return ""
    for line in lines:
        if line.startswith("version:"):
            return line.split(":", 1)[1].strip().strip('"')
    return ""


def next_version(v: str) -> str:
    if not v:
        return "1.0.0"
    major, minor, patch = (v.split(".") + ["0", "0", "0"])[:3]
    return f"{int(major)}.{int(minor)}.{int(patch) + 1}"


def _group_by_kind(names: list, info: dict) -> dict:
    """{"skills": [...], "agents": [...]} in copy order, empty kinds left out."""
    grouped = {}
    for n in names:
        grouped.setdefault((info or {}).get(n, {}).get("den", "skills"), []).append(n)
    return grouped


def _manifest_text(pid: str, version: str, name: dict, desc: dict, cfg: dict, homepage: str,
                   note: str, link: str, provides: dict) -> str:
    card = cfg["hien_thi"]
    repo_url = GITHUB + cfg["repo"]
    rows = [
        "format: naota-pack", "spec: 1", f"id: {pid}", f"version: {version}",
        f"name: {{vi: {_quote(name['vi'])}, en: {_quote(name['en'])}}}",
        f"description: {{vi: {_quote(desc['vi'])},",
        f"              en: {_quote(desc['en'])}}}",
        f"author: {{name: {_quote(card['author'])}, url: {_quote(repo_url)}}}",
        f"license: {card['license']}",
        f"homepage: {_quote(homepage)}",
        f"compat: {{app: {_quote(card.get('compat') or '>=1.0.0')}}}",
        "# " + note,
        link,
        "provides:",
    ]
    rows += [f"  {kind}: [{', '.join(items)}]" for kind, items in provides.items()]
    return "\n".join(rows) + "\n"


def bundle_manifest(pid: str, cfg: dict, version: str, names: list, info: dict = None) -> str:
    provides = _group_by_kind(names, info)
    folders = " và ".join(f"{k}/" for k in provides)
    note = (f"Theo repo gốc: tools/theo-goc.py tự dựng {folders} từ repo của tác giả mỗi ngày. "
            "Đừng sửa tay, lần chạy sau sẽ ghi đè.")
    link = f"upstream: {{repo: {_quote(cfg['repo'])}, ref: {_quote(cfg['ref'])}}}"
    card = cfg["hien_thi"]
    return _manifest_text(pid, version, card["name"], card["description"], cfg, GITHUB + cfg["repo"],
                          note, link, provides)


def split_manifest(cid: str, pid: str, cfg: dict, slug: str, card: dict, version: str) -> str:
    note = f"Agent lẻ tách từ gói {pid}: tools/theo-goc.py dựng lại mỗi ngày. Đừng sửa tay."
    return _manifest_text(cid, version, {"vi": card["ten_vi"], "en": card["ten_en"]},
                          {"vi": card["mo_ta_vi"], "en": card["mo_ta_en"]}, cfg,
                          _file_url(cfg, card["tu"]), note, f"thuoc_goi: {pid}", {"agents": [slug]})


def _tier(folder: Path) -> str:
    """Same rule as NAOTA's packs._tier: any .py file makes it a code pack."""
    return "code" if any(folder.rglob("*.py")) else "data"


def _make_zip(pid: str) -> Path:
    spec = importlib.util.spec_from_file_location("dong_goi", ROOT / "tools" / "dong-goi.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.GOC, mod.NGUON, mod.RA = PACKS_DIR.parent, PACKS_DIR, DIST_DIR
    return mod.dong(pid)


def _download(zip_path: Path) -> dict:
    data = zip_path.read_bytes()
    return {"url": f"dist/{zip_path.name}", "sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}


def _read_index() -> dict:
    return json.loads(INDEX_PATH.read_text(encoding="utf-8"))


def _write_index(data: dict) -> None:
    _put(INDEX_PATH, manifest_goi.dump_index(data))


def _entry(pid, kind, name, desc, version, cfg, category, label, tier, today, source, provides, zip_path):
    card = cfg["hien_thi"]
    return {
        "id": pid, "kind": kind, "name": name, "description": desc, "version": version,
        "author": {"name": card["author"], "url": GITHUB + cfg["repo"]},
        "category": category, "category_label": label, "tier": tier, "verified": True,
        "updated": today, "homepage": STORE_TREE + pid, "source": source,
        "license": card["license"], "provides": provides, "download": _download(zip_path),
    }


def write_bundle_entry(pid: str, cfg: dict, version: str, names: list, commit: str, zip_path: Path,
                       today: str, info: dict = None) -> None:
    card = cfg["hien_thi"]
    provides = _group_by_kind(names, info)
    item = _entry(pid, "agent" if set(provides) == {"agents"} else "skill", card["name"],
                  card["description"], version, cfg, card["category"], card["category_label"],
                  _tier(PACKS_DIR / pid), today, GITHUB + cfg["repo"], provides, zip_path)
    item["upstream"] = {"repo": cfg["repo"], "ref": cfg["ref"], "commit": commit, "synced": today}
    if card.get("icon"):
        item["icon"] = card["icon"]
    data = _read_index()
    packs = data["packs"]
    at = next((i for i, x in enumerate(packs) if x.get("id") == pid), None)
    if at is None:
        packs.append(item)
    else:
        packs[at] = item
    data["updated"] = today
    _write_index(data)


# ---------------------------------------------------------------------------- sync

def _to_review(changed) -> list:
    """Changed files a person has to read before customers get them."""
    return sorted(p for p in changed if p not in OWN_DOCS and not p.lower().endswith(INERT_SUFFIXES))


def sync_pack(pid: str, check_only: bool = False, today: str = "", text_only: bool = False) -> dict:
    """Sync one pack. Returns {id, changed, needs_review, version, commit, code_files,
    changed_files, split_count, written, skipped}.

    text_only: when a file that needs reading changed, only report; CI then pushes the harmless
    changes straight away and sends the held-back ones through a pull request."""
    today = today or datetime.date.today().isoformat()
    cfg = load_config(pid)
    if cfg.get("tat"):
        return {"id": pid, "changed": False, "needs_review": False, "commit": "", "written": False,
                "skipped": True}
    if cfg.get("chi_cap_nhat_ref"):
        return sync_fetch_ref(pid, cfg, check_only, today, text_only)
    folder = PACKS_DIR / pid
    parts = sorted({e["kieu"] for e in cfg["lay"]} | {"docs"})
    with tempfile.TemporaryDirectory(prefix="tg-build-") as tmp:
        tmp = Path(tmp)
        commit = fetch_upstream(cfg, tmp / "goc")
        info = {}
        names = build_pack(cfg, tmp / "goc", tmp / "moi", info, load_translations(pid))
        before, after = _digest_tree(folder, parts), _digest_tree(tmp / "moi", parts)
        base = {"id": pid, "commit": commit, "skipped": False}
        if before == after and (folder / "naota-pack.yaml").is_file():
            # Bundle unchanged, but split packs are still checked: `tach` may be new, or a split
            # pack folder may have been deleted by mistake.
            count = _sync_split(pid, cfg, tmp / "moi", info, today) if cfg.get("tach") and not check_only else 0
            if not count:
                return dict(base, changed=False, needs_review=False, written=False)
            return dict(base, changed=True, needs_review=False, version=current_version(folder),
                        code_files=[], changed_files=0, split_count=count, written=True)
        changed = {k for k in set(before) | set(after) if before.get(k) != after.get(k)}
        code = _to_review(changed)
        version = next_version(current_version(folder))
        result = dict(base, changed=True, needs_review=bool(code), version=version, code_files=code,
                      changed_files=len(changed))
        if check_only or (text_only and code):
            return dict(result, written=False)
        folder.mkdir(parents=True, exist_ok=True)
        for part in parts:
            shutil.rmtree(folder / part, ignore_errors=True)
            if (tmp / "moi" / part).is_dir():
                shutil.copytree(tmp / "moi" / part, folder / part)
        _put(folder / "naota-pack.yaml", bundle_manifest(pid, cfg, version, names, info))
        write_bundle_entry(pid, cfg, version, names, commit, _make_zip(pid), today, info)
        if cfg.get("tach"):
            result["split_count"] = _sync_split(pid, cfg, tmp / "moi", info, today)
    return dict(result, written=True)


def _fetch_ref_line(lines: list) -> int:
    """Index of the `ref:` line inside the top-level block `fetch:` map, or -1."""
    inside = False
    for at, line in enumerate(lines):
        bare = line.rstrip("\r")
        if not bare.strip() or bare.lstrip().startswith("#"):
            continue
        if bare[0] not in " \t":
            inside = bare.rstrip() == "fetch:"
            continue
        if inside and FETCH_REF_LINE.match(bare):
            return at
    return -1


def sync_fetch_ref(pid: str, cfg: dict, check_only: bool, today: str, text_only: bool) -> dict:
    """`chi_cap_nhat_ref` packs: move fetch.ref of the manifest to the newest upstream commit.

    Nothing of upstream is copied. The version bump, the zip and the index entry follow the same
    rules as a normal sync, but the result always counts as needing review."""
    path = PACKS_DIR / pid / "naota-pack.yaml"
    if not path.is_file():
        raise SyncError(f"chưa có gói packs/{pid}")
    text = path.read_text(encoding="utf-8")
    manifest = manifest_goi.parse_manifest_text(text)
    fetch = manifest.get("fetch")
    if not (isinstance(fetch, dict) and fetch.get("kind") == "github" and fetch.get("repo") == cfg["repo"]):
        raise SyncError(f"{pid}: `chi_cap_nhat_ref` cần khối `fetch:` kiểu github, cùng repo với cấu hình")
    lines = text.split("\n")
    at = _fetch_ref_line(lines)
    if at < 0:
        raise SyncError(f"{pid}: khối `fetch:` không có dòng `ref:`")
    old = FETCH_REF_LINE.match(lines[at].rstrip("\r")).group(3)
    new = latest_commit(cfg)
    base = {"id": pid, "commit": new, "skipped": False}
    if new == old:
        return dict(base, changed=False, needs_review=False, written=False)
    data = _read_index()
    entry = next((x for x in data["packs"] if x.get("id") == pid), None)
    if entry is None:
        raise SyncError(f"{pid}: index.json chưa có mục của gói này")
    version = manifest_goi.bump_patch(manifest.get("version"))
    result = dict(base, changed=True, needs_review=True, version=version, changed_files=1,
                  code_files=[f"naota-pack.yaml (fetch.ref {old[:7]} -> {new[:7]})"])
    if check_only or text_only:
        return dict(result, written=False)
    hit = FETCH_REF_LINE.match(lines[at].rstrip("\r"))
    ending = "\r" if lines[at].endswith("\r") else ""
    lines[at] = hit.group(1) + hit.group(2) + new + hit.group(4) + hit.group(5) + ending
    _put(path, manifest_goi.bump_version_line("\n".join(lines), manifest.get("version"), version))
    entry.update(version=version, updated=today, download=_download(_make_zip(pid)))
    entry["upstream"] = {"repo": cfg["repo"], "ref": cfg["ref"], "commit": new, "synced": today}
    data["updated"] = today
    _write_index(data)
    return dict(result, written=True)


def _split_id(cfg: dict, slug: str) -> str:
    return cfg["tach"] + slug[len(cfg.get("them_truoc_slug") or ""):]


def _stage_split(pid: str, cfg: dict, bundle: Path, slug: str, card: dict, stage: Path) -> None:
    """Lay out one split pack (agents/ + docs/) in `stage` from the bundle content."""
    (stage / "agents").mkdir(parents=True)
    shutil.copyfile(bundle / "agents" / f"{slug}.md", stage / "agents" / f"{slug}.md")
    (stage / "docs").mkdir()
    for lic in sorted((bundle / "docs").glob("LICENSE-goc*")):
        shutil.copyfile(lic, stage / "docs" / lic.name)
    _put(stage / "docs" / "NGUON.md", split_source_page(pid, cfg, slug, card["tu"]))


def _sync_split(pid: str, cfg: dict, bundle: Path, info: dict, today: str) -> int:
    """One small pack per agent of the bundle. Returns how many were added, changed or removed.

    A split pack holds the very bytes of the bundle's agent file, the upstream licence and a
    short source page. It bumps only when its own content changes. When upstream drops the agent
    the folder goes and the entry leaves the index (old zips stay in dist/ like every old
    release). The index is written once for the whole run."""
    data = _read_index()
    old = {x["id"]: x for x in data["packs"] if x.get("thuoc_goi") == pid}
    fresh, count = {}, 0
    for slug, card in info.items():
        if card.get("den") != "agents":
            continue
        cid = _split_id(cfg, slug)
        if not PACK_ID.match(cid):
            raise SyncError(f"id gói lẻ không hợp lệ: {cid!r}")
        target = PACKS_DIR / cid
        with tempfile.TemporaryDirectory(prefix="theo-goc-le-") as stage:
            stage = Path(stage)
            _stage_split(pid, cfg, bundle, slug, card, stage)
            was = current_version(target)
            same = (bool(was) and cid in old
                    and _digest_tree(target, ["agents", "docs"]) == _digest_tree(stage, ["agents", "docs"])
                    and (target / "naota-pack.yaml").read_text(encoding="utf-8")
                    == split_manifest(cid, pid, cfg, slug, card, was))
            if same:
                fresh[cid] = old[cid]
                continue
            version = next_version(was)
            target.mkdir(parents=True, exist_ok=True)
            for part in ("agents", "docs"):
                shutil.rmtree(target / part, ignore_errors=True)
                shutil.copytree(stage / part, target / part)
        _put(target / "naota-pack.yaml", split_manifest(cid, pid, cfg, slug, card, version))
        chatter = io.StringIO()  # dong-goi prints a paste hint per zip; 280 of them is noise
        with contextlib.redirect_stdout(chatter):
            zip_path = _make_zip(cid)
        item = _entry(cid, "agent", {"vi": card["ten_vi"], "en": card["ten_en"]},
                      {"vi": card["mo_ta_vi"], "en": card["mo_ta_en"]}, version, cfg, card["category"],
                      cfg["nhom_store"][card["category"]], "data", today, _file_url(cfg, card["tu"]),
                      {"agents": [slug]}, zip_path)
        item["thuoc_goi"] = pid
        fresh[cid] = item
        count += 1
    for cid in old:
        if cid not in fresh:
            shutil.rmtree(PACKS_DIR / cid, ignore_errors=True)
            count += 1
    if count:
        others = [x for x in data["packs"] if x.get("thuoc_goi") != pid]
        at = next((i for i, x in enumerate(others) if x.get("id") == pid), len(others) - 1)
        others[at + 1:at + 1] = [fresh[k] for k in sorted(fresh)]
        data["packs"], data["updated"] = others, today
        _write_index(data)
    return count


# ---------------------------------------------------------------------------- offline re-apply

def _provides_of(folder: Path) -> dict:
    """The provides lists of an existing manifest, in their written order."""
    out, inside = {}, False
    for line in (folder / "naota-pack.yaml").read_text(encoding="utf-8").splitlines():
        if line.startswith("provides:"):
            inside = True
            continue
        if inside:
            hit = re.match(r"^\s+(skills|agents):\s*\[(.*)\]\s*$", line)
            if not hit:
                break
            out[hit.group(1)] = [s.strip() for s in hit.group(2).split(",") if s.strip()]
    return out


def _source_rows(folder: Path, wanted: set) -> dict:
    """Name -> upstream path, read from the table of an existing docs/NGUON.md."""
    rows = {}
    page = folder / "docs" / "NGUON.md"
    if page.is_file():
        for line in page.read_text(encoding="utf-8").splitlines():
            hit = TABLE_ROW.match(line)
            if hit and hit.group(1) in wanted and hit.group(1) not in rows:
                rows[hit.group(1)] = hit.group(2)
    return rows


def _guess_skill_source(cfg: dict, name: str) -> str:
    """Upstream path of a skill when NGUON.md has no row for it (single skills entry only)."""
    entries = [e for e in cfg["lay"] if e["kieu"] == "skills"]
    if len(entries) != 1:
        raise SyncError(f"không biết skill {name} lấy từ thư mục nào (docs/NGUON.md thiếu dòng)")
    e = entries[0]
    if e.get("mot_skill"):
        return e["thu_muc"]
    back = {v: k for k, v in (e.get("ten_moi") or {}).items()}
    up = back.get(name, name)
    return f"{e['thu_muc']}/{up}.md" if e.get("tep_phang") else f"{e['thu_muc']}/{up}"


def _entry_for(cfg: dict, rel: str) -> dict:
    """The agents entry an upstream path belongs to (longest matching thu_muc)."""
    best = None
    for e in cfg["lay"]:
        if e["kieu"] != "agents":
            continue
        base = e["thu_muc"].rstrip("/")
        if base in (".", "") or rel.startswith(base + "/"):
            if best is None or len(base) > len(best["thu_muc"].rstrip("/")):
                best = e
    if best is None:
        raise SyncError(f"không thấy mục `lay` nào chứa {rel}")
    return best


def reapply_pack(pid: str, mirror_index: bool = False) -> dict:
    """--offline for one pack: rewrite manifests, agent frontmatter and generated docs of the
    folders already in packs/ from the current config, translation file and templates. Skill
    files, licence copies and every `version:` line stay as they are. Returns a summary."""
    cfg = load_config(pid)
    if cfg.get("tat"):
        return {"id": pid, "skipped": True}
    if cfg.get("chi_cap_nhat_ref"):
        # Hand-written manifest and docs, nothing generated: there is nothing to re-apply.
        return {"id": pid, "skipped": True, "why": "chi_cap_nhat_ref"}
    folder = PACKS_DIR / pid
    if not (folder / "naota-pack.yaml").is_file():
        raise SyncError(f"chưa có gói packs/{pid}, chạy đồng bộ có mạng trước")
    version = current_version(folder)
    provides = _provides_of(folder)
    names = [n for kind in provides.values() for n in kind]
    info = {n: {"den": kind} for kind, items in provides.items() for n in items}
    translations = load_translations(pid)
    sources = _source_rows(folder, set(names))
    for slug in provides.get("agents", []):
        path = folder / "agents" / f"{slug}.md"
        original, kept, body, source = _split_pack_agent(path.read_text(encoding="utf-8"), slug)
        prefix = cfg["repo"] + "/"
        rel = source[len(prefix):] if source.startswith(prefix) else sources.get(slug, "")
        if not rel:
            raise SyncError(f"{slug}: không biết tệp gốc ở repo")
        entry = _entry_for(cfg, rel)
        text, card = _compose_agent(slug, original or slug, kept, body, cfg, entry,
                                    translations.get(Path(rel).stem), rel)
        if text != path.read_text(encoding="utf-8"):
            _put(path, text)
        sources[slug] = rel
        info[slug] = dict(card, den="agents")
    for name in provides.get("skills", []):
        if name not in sources:
            sources[name] = _guess_skill_source(cfg, name)
    ordered = {n: sources[n] for n in names}
    _add_store_files(cfg, folder)
    _write_docs(cfg, None, folder, ordered, info)
    _put(folder / "naota-pack.yaml", bundle_manifest(pid, cfg, version, names, info))
    summary = {"id": pid, "skipped": False, "version": version, "agents": len(provides.get("agents", [])),
               "skills": len(provides.get("skills", [])), "split": 0, "split_missing": []}
    split_cards = {}
    if cfg.get("tach"):
        for slug in provides.get("agents", []):
            cid = _split_id(cfg, slug)
            target = PACKS_DIR / cid
            if not (target / "naota-pack.yaml").is_file():
                summary["split_missing"].append(cid)
                continue
            card = info[slug]
            with tempfile.TemporaryDirectory(prefix="theo-goc-le-") as stage:
                stage = Path(stage)
                _stage_split(pid, cfg, folder, slug, card, stage)
                for part in ("agents", "docs"):
                    shutil.rmtree(target / part, ignore_errors=True)
                    shutil.copytree(stage / part, target / part)
            _put(target / "naota-pack.yaml", split_manifest(cid, pid, cfg, slug, card, current_version(target)))
            split_cards[cid] = card
            summary["split"] += 1
    if mirror_index:
        _mirror_index(pid, cfg, split_cards)
    return summary


def _mirror_index(pid: str, cfg: dict, split_cards: dict) -> None:
    """Copy name/description (and split category_label) into index.json. Nothing else."""
    data = _read_index()
    card = cfg["hien_thi"]
    for item in data["packs"]:
        if item.get("id") == pid:
            item["name"], item["description"] = card["name"], card["description"]
        elif item.get("id") in split_cards:
            c = split_cards[item["id"]]
            item["name"] = {"vi": c["ten_vi"], "en": c["ten_en"]}
            item["description"] = {"vi": c["mo_ta_vi"], "en": c["mo_ta_en"]}
            item["category_label"] = cfg["nhom_store"][c["category"]]
    _write_index(data)


# ---------------------------------------------------------------------------- command line

def _report_line(r: dict) -> str:
    if r.get("skipped"):
        return f"{r['id']}: bỏ qua (cấu hình có \"tat\": true)"
    if not r["changed"]:
        return f"{r['id']}: giống repo gốc ({r['commit'][:7]})"
    text = f"{r['id']}: bản mới {r['version']} từ {r['commit'][:7]}, {r['changed_files']} tệp đổi"
    if r["needs_review"]:
        text += f", có tệp cần đọc trước: {', '.join(r['code_files'][:10])}"
    if r.get("split_count"):
        text += f", {r['split_count']} gói lẻ thêm/đổi/bỏ"
    return text + ("" if r["written"] else ", CHƯA ghi")


def _run_offline(ids: list, mirror_index: bool) -> int:
    failed = 0
    for pid in ids:
        try:
            s = reapply_pack(pid, mirror_index)
        except (SyncError, OSError, ValueError) as exc:
            failed += 1
            print(f"LỖI {pid}: {exc}")
            continue
        if s.get("skipped"):
            print(f"{pid}: bỏ qua (\"{s.get('why') or 'tat'}\": true)")
            continue
        line = f"{pid}: viết lại theo mẫu, giữ bản {s['version']}"
        line += f", {s['agents']} agent" if s["agents"] else f", {s['skills']} skill"
        if s["split"]:
            line += f", {s['split']} gói lẻ"
        if s["split_missing"]:
            line += f", thiếu {len(s['split_missing'])} gói lẻ (cần chạy có mạng)"
        print(line)
    return 1 if failed else 0


def main(argv: list) -> int:
    flags = {a for a in argv if a.startswith("--")}
    check_only = bool(flags & {"--check", "--kiem"})
    text_only = bool(flags & {"--text-only", "--khong-ma"})
    unknown = flags - {"--check", "--kiem", "--text-only", "--khong-ma", "--offline", "--index"}
    if unknown:
        print(f"cờ lạ: {', '.join(sorted(unknown))}")
        return 2
    ids = [a for a in argv if not a.startswith("--")] or sorted(p.stem for p in CONFIG_DIR.glob("*.json"))
    if "--offline" in flags:
        return _run_offline(ids, "--index" in flags)
    results, failed = [], []
    for pid in ids:
        try:
            r = sync_pack(pid, check_only, text_only=text_only)
        except (SyncError, OSError, ValueError, subprocess.TimeoutExpired) as exc:
            failed.append(pid)
            print(f"LỖI {pid}: {exc}")
            continue
        results.append(r)
        print(_report_line(r))
    written = [r for r in results if r["written"]]
    held = [r["id"] for r in results if r["changed"] and not r["written"]]
    gh_out = os.environ.get("GITHUB_OUTPUT")
    if gh_out and not check_only:
        summary = "; ".join(f"{r['id']} {r['version']} ({r['commit'][:7]})" for r in written)
        with open(gh_out, "a", encoding="utf-8") as fh:
            fh.write(f"co_ghi={'1' if written else '0'}\n")
            fh.write(f"cho_doc={' '.join(held)}\n")
            fh.write(f"tom_tat={summary}\n")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

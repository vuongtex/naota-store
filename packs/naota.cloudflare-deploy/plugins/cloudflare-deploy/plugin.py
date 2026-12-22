"""Cloudflare Deploy plugin for NAOTA: ship a Worker or a static site with Wrangler, reusing the
API token already stored on the owner's Cloudflare connection.

Why this is a plugin and not just a skill
-----------------------------------------
Cloudflare's official MCP server can call any Cloudflare API, but it does not bundle code, so it
cannot turn a project folder into a deployed Worker on its own. Wrangler does that bundling. Run
from a shell, Wrangler wants the token in an environment variable, which means only CLI brains
could use it and the owner would have to paste the token a second time into `.env`, where every
shell command of the brain could read it.

This plugin takes the token from the "cloudflare" connection (kept encrypted by NAOTA), hands it
to the single Wrangler process of one deploy, and works from every brain, API brains included.

Guard rails, kept narrow on purpose
-----------------------------------
* Three actions only: check, deploy a Worker, deploy a static folder to Pages. There is no way to
  run an arbitrary Wrangler command. Deleting a Worker or a D1 database, or setting a secret,
  still goes through the Cloudflare MCP connector, which has per-tool permission classes.
* A real deploy needs the Cloudflare connection at Full access. Connections start at Read only,
  so installing the pack changes nothing until the owner raises the level on the Connections page.
* The project folder must sit inside the active brain or inside a work folder registered on the
  Coding page. Any other path on the machine is refused.
* No shell. Values the model supplies (project name, branch, environment) must pass a strict
  pattern before they reach argv, because on Windows `npx` is a .cmd file and cmd.exe parses the
  command line again.
* The child process gets an allowlisted environment, like the core `run_command`: it never sees
  the keys in NAOTA's `.env`, only the Cloudflare token and the few system variables Node needs.
* The token is masked out of every piece of output returned to the model.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from asyncio import to_thread
from pathlib import Path
from typing import NamedTuple, Optional

# --- fixed settings ---------------------------------------------------------------------------

CF_CONNECTOR = "cloudflare"
# Pinned major version: if Wrangler 5 renames a flag, this pack fails loudly instead of quietly.
WRANGLER_PKG = "wrangler@4"
# The first npx run downloads Wrangler, which can take minutes on a small VPS.
WAIT_DEFAULT_S = 600
WAIT_CEILING_S = 900
WAIT_FLOOR_S = 30
OUTPUT_LIMIT = 8000          # characters of process output handed back to the model
OUTPUT_HEAD = 2000           # of which this many come from the start, the rest from the end
CONFIG_FILES = ("wrangler.jsonc", "wrangler.json", "wrangler.toml")   # first match wins
TOKEN_MASK = "[token đã được che]"

# System variables a Node child process needs. Compared upper-case, since Windows keys vary.
_PASS_THROUGH_ENV = frozenset((
    "PATH", "PATHEXT", "SYSTEMROOT", "WINDIR", "COMSPEC",
    "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA",
    "TEMP", "TMP", "TMPDIR",
    "LANG", "LC_ALL",
    "XDG_CACHE_HOME", "XDG_CONFIG_HOME", "NPM_CONFIG_CACHE",
    "HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY",
    "NODE_EXTRA_CA_CERTS", "SSL_CERT_FILE",
))

# Quiet, non-interactive npm and Wrangler.
_FIXED_ENV = {
    "CI": "true",
    "NO_COLOR": "1",
    "FORCE_COLOR": "0",
    "WRANGLER_SEND_METRICS": "false",
    "npm_config_yes": "true",
    "npm_config_update_notifier": "false",
    "npm_config_fund": "false",
    "npm_config_audit": "false",
}

# Patterns for values that end up in argv.
PAGES_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,57}$")
BRANCH_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,99}$")
ENV_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
# Output parsing.
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
LIVE_URL_RE = re.compile(r"https://[A-Za-z0-9.-]+\.(?:workers|pages)\.dev[^\s\"'<>)]*")
_CONFIG_FIELDS = ("name", "main", "compatibility_date")
# Signs in Wrangler output that the Pages project does not exist yet.
_MISSING_PROJECT_MARKS = ("8000007", "project not found", "could not find project",
                          "project you specified does not exist")
# Wrangler 4.107.0 and later: The Pages project "x" does not exist.
_MISSING_PROJECT_LINE = re.compile(r"""(?:pages )?project ["'][^"'\n]{1,100}["'] does not exist""")


# --- messages shown to the owner (Vietnamese) -------------------------------------------------

def _msg_no_node() -> str:
    return ("Máy đang chạy Naota chưa cài Node.js nên không tìm thấy lệnh npx. Hãy cài Node.js "
            "bản 20 trở lên (tải ở nodejs.org), rồi mở lại Naota. Nếu chạy Naota bằng Docker "
            "thì Node đã có sẵn.")


def _msg_need_full(perm) -> str:
    return (f"Kết nối Cloudflare đang để ở mức '{perm}', mức này chưa được deploy thật. Vào "
            "trang Kết nối, nâng kết nối Cloudflare lên Toàn quyền rồi gọi lại. Nếu chỉ muốn "
            "chạy thử mà không thay đổi gì, gọi lại với dry_run=true.")


_MSG_NO_CONNECTION = (
    "Chưa có kết nối Cloudflare dùng API token. Mở trang Kết nối, chọn thẻ Cloudflare và dùng "
    "cách Dán API token. Nếu bản Naota cũ chưa có thẻ này, cài gói 'Cloudflare' trong Kho cài "
    "đặt trước. Cách đăng nhập trên web hiện chưa dùng để deploy được.")
_MSG_NO_TOKEN = "Kết nối Cloudflare chưa lưu API token."
_MSG_TIMED_OUT = ("Chờ quá lâu nên đã dừng tiến trình. Dự án lớn thì tăng timeout_s rồi "
                  "thử lại.")


# --- connection and token ---------------------------------------------------------------------

def _store():
    """NAOTA's connection store, or None when this runs outside a NAOTA server."""
    try:
        import mcp_store
    except Exception:
        return None
    return mcp_store


def _display_name(conn: dict) -> str:
    return conn.get("label") or conn.get("id")


def pick_connection(wanted: str = ""):
    """Return (connection, error). `wanted` picks one by label, slug or id when the owner has
    several Cloudflare accounts; otherwise the default one, else the first."""
    store = _store()
    if store is None:
        return None, "Không mở được kho kết nối của Naota."
    usable = [c for c in store.list_connections()
              if c.get("connector_id") == CF_CONNECTOR and c.get("enabled", True)]
    if not usable:
        return None, _MSG_NO_CONNECTION
    wanted = str(wanted or "").strip().lower()
    if not wanted:
        preferred = next((c for c in usable if c.get("is_default")), None)
        return (preferred or usable[0]), ""
    for conn in usable:
        names = {str(conn.get(field) or "").strip().lower() for field in ("label", "slug", "id")}
        if wanted in names:
            return conn, ""
    known = ", ".join(str(_display_name(c)) for c in usable)
    return None, f"Không thấy kết nối Cloudflare nào tên '{wanted}'. Các kết nối hiện có: {known}."


def read_credentials(conn: dict):
    """Return (api_token, account_id) from the connection's secrets, both stripped strings."""
    secrets = {}
    store = _store()
    if store is not None:
        try:
            secrets = store.connection_secrets(conn["id"]) or {}
        except Exception:
            secrets = {}
    token = str(secrets.get("api_token") or "").strip()
    account = str(secrets.get("account_id") or "").strip()
    return token, account


def full_access_problem(conn: dict) -> str:
    """Empty string when the connection may deploy for real, else the reason it may not."""
    perm = conn.get("perm") or "full"
    return "" if perm == "full" else _msg_need_full(conn.get("perm"))


# --- where a project may live -----------------------------------------------------------------

def allowed_roots(ctx) -> list:
    """The active brain first, then every work folder registered on the Coding page."""
    roots = []
    brain = getattr(ctx, "vault_root", None)
    if brain:
        try:
            roots.append(Path(brain).resolve())
        except Exception:
            pass
    try:
        import coding_store
        folders = coding_store.danh_sach_thu_muc()
    except Exception:
        folders = []
    for entry in folders:
        try:
            roots.append(Path(entry["duong_dan"]).resolve())
        except Exception:
            continue
    return roots


def _inside(path: Path, roots) -> bool:
    return any(path == root or root in path.parents for root in roots)


def resolve_project(ctx, raw):
    """Return (folder, error). A relative path counts from the brain root."""
    text = str(raw or "").strip()
    if not text:
        return None, "Chưa có 'path': cần thư mục của dự án sẽ deploy."
    roots = allowed_roots(ctx)
    if not roots:
        return None, "Chưa biết bộ não nào đang được dùng."
    candidate = Path(text).expanduser()
    if not candidate.is_absolute():
        candidate = roots[0] / candidate
    try:
        candidate = candidate.resolve()
    except Exception:
        return None, f"Không đọc được đường dẫn: {text}"
    if not _inside(candidate, roots):
        return None, (f"'{text}' nằm ngoài vùng được phép. Chỉ deploy thư mục trong bộ não "
                      "đang dùng, hoặc trong thư mục làm việc đã thêm ở trang Coding.")
    if not candidate.is_dir():
        return None, f"Thư mục {candidate} không tồn tại."
    return candidate, ""


def find_config(folder: Path) -> Optional[Path]:
    return next((folder / n for n in CONFIG_FILES if (folder / n).is_file()), None)


def _strip_jsonc_comments(text: str) -> str:
    # Only whole-line // comments: enough for the summary below, Wrangler parses the real file.
    return re.sub(r"(?m)^\s*//.*$", "", text)


def summarize_config(path: Path) -> dict:
    """Pull a few fields out of a Wrangler config for the reply. Anything unreadable gives {}:
    this never blocks a deploy, Wrangler is the judge of whether the config is valid."""
    try:
        text = path.read_text(encoding="utf-8")
    except Exception:
        return {}
    if path.suffix == ".toml":
        found = {}
        for field in _CONFIG_FIELDS:
            hit = re.search(rf'^\s*{field}\s*=\s*"([^"]*)"', text, re.M)
            if hit:
                found[field] = hit.group(1)
        return found
    try:
        data = json.loads(_strip_jsonc_comments(text))
    except Exception:
        return {}
    if not isinstance(data, dict):
        return {}
    found = {field: data[field] for field in _CONFIG_FIELDS if data.get(field)}
    assets = data.get("assets")
    if isinstance(assets, dict) and assets.get("directory"):
        found["assets"] = assets["directory"]
    return found


# --- running child processes ------------------------------------------------------------------

class Outcome(NamedTuple):
    code: Optional[int]
    text: str
    timed_out: bool
    seconds: float


def child_env(token: str, account_id: str) -> dict:
    env = {key: val for key, val in os.environ.items() if key.upper() in _PASS_THROUGH_ENV}
    env.setdefault("PATH", os.defpath)
    env.update(_FIXED_ENV)
    # Only the two Cloudflare values Wrangler reads, and only when they are set.
    for name, value in (("CLOUDFLARE_API_TOKEN", token), ("CLOUDFLARE_ACCOUNT_ID", account_id)):
        if value:
            env[name] = value
    return env


def _spawn_options() -> dict:
    if os.name != "nt":
        # A new session lets a timeout kill the whole process tree, not only npx.
        return {"start_new_session": True}
    try:
        import winproc
        return dict(winproc.kwargs_no_window())
    except Exception:
        return {}


def _kill_tree(proc) -> None:
    try:
        if os.name == "nt":
            import winproc
            winproc.kill_tree(proc.pid)
        else:
            import signal   # SIGKILL exists on POSIX only
            os.killpg(proc.pid, signal.SIGKILL)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def run_blocking(argv, cwd, env, timeout) -> Outcome:
    started = time.time()
    try:
        proc = subprocess.Popen(argv, cwd=str(cwd), env=env, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                **_spawn_options())
    except OSError as exc:
        return Outcome(-1, f"Không khởi chạy được {argv[0]}: {exc}", False, 0)
    timed_out = False
    try:
        raw, _ = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        _kill_tree(proc)
        try:
            raw, _ = proc.communicate(timeout=10)
        except Exception:
            raw = b""
    text = (raw or b"").decode("utf-8", "replace")
    return Outcome(proc.returncode, text, timed_out, round(time.time() - started, 1))


async def run(argv, cwd, env, timeout) -> Outcome:
    # A worker thread rather than asyncio's subprocess API: on Windows uvicorn may run a
    # SelectorEventLoop, which cannot start child processes.
    return await to_thread(run_blocking, argv, cwd, env, timeout)


def clean_output(text: str, token: str) -> str:
    """Drop colour codes, mask the token, and keep the start and end of long output."""
    text = ANSI_RE.sub("", text or "")
    if token:
        text = text.replace(token, TOKEN_MASK)
    extra = len(text) - OUTPUT_LIMIT
    if extra > 0:
        tail = OUTPUT_LIMIT - OUTPUT_HEAD
        text = (text[:OUTPUT_HEAD] + f"\n...[lược bỏ {extra} ký tự ở giữa]...\n"
                + text[-tail:])
    return text.strip()


def wait_seconds(args) -> int:
    try:
        value = int(float((args or {}).get("timeout_s") or WAIT_DEFAULT_S))
    except (TypeError, ValueError):
        value = WAIT_DEFAULT_S
    return min(max(value, WAIT_FLOOR_S), WAIT_CEILING_S)


def npx_path():
    return shutil.which("npx")


def wrangler_argv(*rest) -> list:
    return [npx_path(), "--yes", WRANGLER_PKG, *rest]


def report(outcome: Outcome, token: str, **fields) -> dict:
    """The JSON reply for one finished process: ok, exit_code, seconds, optional error, the extra
    fields, live urls found in the output, then the cleaned output itself."""
    reply = {"ok": outcome.code == 0 and not outcome.timed_out,
             "exit_code": outcome.code, "seconds": outcome.seconds}
    if outcome.timed_out:
        reply["error"] = _MSG_TIMED_OUT
    reply.update(fields)
    shown = clean_output(outcome.text, token)
    links = sorted(set(LIVE_URL_RE.findall(shown)))
    if links:
        reply["urls"] = links
    reply["output"] = shown
    return reply


def _failed(outcome: Outcome) -> bool:
    return outcome.code != 0 or outcome.timed_out


async def install_dependencies(folder: Path, env, timeout, token):
    """Run `npm ci` (with a lockfile) or `npm install` when package.json exists but node_modules
    does not. Returns None when nothing needed doing or it worked, else the error reply."""
    if not (folder / "package.json").is_file() or (folder / "node_modules").is_dir():
        return None
    npm = shutil.which("npm")
    if not npm:
        return {"ok": False, "error": _msg_no_node()}
    verb = "ci" if (folder / "package-lock.json").is_file() else "install"
    outcome = await run([npm, verb, "--no-audit", "--no-fund"], folder, env, timeout)
    if _failed(outcome):
        return report(outcome, token, step=f"npm {verb}",
                      hint="Cài thư viện cho dự án không thành công, nên chưa deploy gì cả.")
    return None


def pages_project_missing(text: str) -> bool:
    lowered = (text or "").lower()
    return any(mark in lowered for mark in _MISSING_PROJECT_MARKS) \
        or bool(_MISSING_PROJECT_LINE.search(lowered))


def _fail(message: str) -> dict:
    return {"ok": False, "error": message}


# --- the three tools --------------------------------------------------------------------------

async def tool_deploy_check(args, ctx):
    args = args or {}
    reply = {"node": None, "connection": None}
    node = shutil.which("node")
    if not node or not npx_path():
        reply["error"] = _msg_no_node()
        return reply
    version = run_blocking([node, "--version"], Path.cwd(), child_env("", ""), 30)
    reply["node"] = (version.text or "").strip()

    conn, problem = pick_connection(args.get("account"))
    if problem:
        reply["error"] = problem
        return reply
    token, account_id = read_credentials(conn)
    reply["connection"] = {
        "name": _display_name(conn),
        "perm": conn.get("perm"),
        "deploy_allowed": not full_access_problem(conn),
        "account_id_set": bool(account_id),
    }
    if not token:
        reply["error"] = "Kết nối Cloudflare chưa lưu API token. Dán lại token ở trang Kết nối."
        return reply

    if args.get("path"):
        folder, problem = resolve_project(ctx, args.get("path"))
        if problem:
            reply["project_error"] = problem
        else:
            config = find_config(folder)
            project = {"dir": str(folder),
                       "config": config.name if config else None,
                       "has_package_json": (folder / "package.json").is_file()}
            if config:
                project.update(summarize_config(config))
            reply["project"] = project

    whoami = await run(wrangler_argv("whoami"), Path.cwd(), child_env(token, account_id),
                       wait_seconds(args))
    reply["whoami"] = report(whoami, token)
    reply["ok"] = reply["whoami"]["ok"]
    return reply


async def tool_worker_deploy(args, ctx):
    args = args or {}
    if not npx_path():
        return _fail(_msg_no_node())
    conn, problem = pick_connection(args.get("account"))
    if problem:
        return _fail(problem)
    dry_run = bool(args.get("dry_run"))
    if not dry_run:
        problem = full_access_problem(conn)
        if problem:
            return _fail(problem)
    folder, problem = resolve_project(ctx, args.get("path"))
    if problem:
        return _fail(problem)
    config = find_config(folder)
    if config is None:
        return _fail(f"Trong thư mục {folder} chưa có tệp cấu hình wrangler.jsonc, wrangler.json "
                     "hoặc wrangler.toml. Hãy tạo tệp này trước (mẫu có trong skill "
                     "deploy-cloudflare).")
    env_name = str(args.get("env") or "").strip()
    if env_name and not ENV_NAME_RE.match(env_name):
        return _fail(f"Tên môi trường không dùng được: {env_name!r}")

    token, account_id = read_credentials(conn)
    if not token:
        return _fail(_MSG_NO_TOKEN)
    env = child_env(token, account_id)
    timeout = wait_seconds(args)

    if args.get("install", True) is not False:
        broken = await install_dependencies(folder, env, timeout, token)
        if broken:
            return broken

    argv = wrangler_argv("deploy")
    if env_name:
        argv.extend(["--env", env_name])
    if dry_run:
        argv.append("--dry-run")
    outcome = await run(argv, folder, env, timeout)
    return report(outcome, token, dry_run=dry_run, dir=str(folder), config=config.name,
                  account=_display_name(conn), **summarize_config(config))


async def tool_pages_deploy(args, ctx):
    args = args or {}
    if not npx_path():
        return _fail(_msg_no_node())
    conn, problem = pick_connection(args.get("account"))
    if problem:
        return _fail(problem)
    problem = full_access_problem(conn)
    if problem:
        return _fail(problem)
    folder, problem = resolve_project(ctx, args.get("path"))
    if problem:
        return _fail(problem)
    if next(folder.iterdir(), None) is None:
        return _fail(f"Thư mục {folder} đang trống, chưa có gì để đưa lên.")
    project = str(args.get("project_name") or "").strip().lower()
    if not PAGES_NAME_RE.match(project):
        return _fail("project_name chỉ được có chữ thường không dấu, chữ số và dấu gạch nối, "
                     "dài tối đa 58 ký tự. Ví dụ: 'trang-ban-hang'.")
    # An empty branch becomes "main" on purpose. The folder lives in the brain, and the brain is
    # often a git repo, so Wrangler would otherwise read the BRAIN's branch (master, say) and
    # publish a preview while the owner believes the main site was updated.
    branch = str(args.get("branch") or "").strip() or "main"
    if not BRANCH_RE.match(branch):
        return _fail(f"Tên nhánh không dùng được: {branch!r}")

    token, account_id = read_credentials(conn)
    if not token:
        return _fail(_MSG_NO_TOKEN)
    env = child_env(token, account_id)
    timeout = wait_seconds(args)

    deploy_argv = wrangler_argv("pages", "deploy", ".", "--project-name", project,
                                "--commit-dirty=true", "--branch", branch)
    outcome = await run(deploy_argv, folder, env, timeout)
    created = False
    if outcome.code != 0 and not outcome.timed_out and pages_project_missing(outcome.text):
        made = await run(wrangler_argv("pages", "project", "create", project,
                                       "--production-branch", "main"), folder, env, timeout)
        if _failed(made):
            return report(made, token, step="pages project create", project_name=project)
        created = True
        outcome = await run(deploy_argv, folder, env, timeout)
    return report(outcome, token, project_name=project, branch=branch, project_created=created,
                  dir=str(folder), account=_display_name(conn))


# --- registration -----------------------------------------------------------------------------

def _account_param() -> dict:
    return {"type": "string",
            "description": ("Có nhiều tài khoản Cloudflare thì ghi tên kết nối muốn dùng. Để "
                            "trống là dùng kết nối mặc định.")}


def _timeout_param() -> dict:
    return {"type": "number",
            "description": "Số giây chờ lâu nhất. Mặc định 600, cao nhất 900."}


TOOL_SPECS = (
    {
        "name": "cf_deploy_check",
        "handler": tool_deploy_check,
        "min_mode": "readonly",
        "emoji": "🔍",
        "description": (
            "Cloudflare Deploy: soát mọi thứ trước khi deploy, không thay đổi gì. Cho biết máy "
            "có Node.js chưa, đang dùng kết nối Cloudflare nào, kết nối đó đã được deploy chưa, "
            "và token vào được tài khoản nào (wrangler whoami). Thêm path để đọc luôn cấu hình "
            "wrangler của dự án đó."),
        "schema": {
            "type": "object",
            "properties": {
                "account": _account_param(),
                "timeout_s": _timeout_param(),
                "path": {"type": "string",
                         "description": "Không bắt buộc. Thư mục dự án, tính từ gốc bộ não."},
            },
        },
    },
    {
        "name": "cf_worker_deploy",
        "handler": tool_worker_deploy,
        "min_mode": "full",
        "emoji": "🚀",
        "description": (
            "Cloudflare Deploy: đưa một dự án Worker lên bằng 'wrangler deploy', kể cả trang "
            "tĩnh chạy bằng Workers static assets. Thư mục phải nằm trong bộ não hoặc thư mục "
            "làm việc đã thêm, và có wrangler.jsonc, wrangler.json hoặc wrangler.toml. Thấy "
            "package.json mà chưa có node_modules thì tự cài thư viện trước. dry_run=true chỉ "
            "đóng gói thử, không đưa lên. Bản deploy thật THAY NGAY bản đang chạy và cần kết "
            "nối Cloudflare ở mức Toàn quyền."),
        "schema": {
            "type": "object",
            "required": ["path"],
            "properties": {
                "path": {"type": "string", "description": "Thư mục dự án, tính từ gốc bộ não."},
                "dry_run": {"type": "boolean",
                            "description": "true thì chỉ đóng gói thử, không đưa lên."},
                "env": {"type": "string",
                        "description": "Không bắt buộc. Tên môi trường trong cấu hình (--env)."},
                "install": {"type": "boolean",
                            "description": ("Mặc định true. Đặt false để bỏ bước tự chạy npm "
                                            "install.")},
                "account": _account_param(),
                "timeout_s": _timeout_param(),
            },
        },
    },
    {
        "name": "cf_pages_deploy",
        "handler": tool_pages_deploy,
        "min_mode": "full",
        "emoji": "🌐",
        "description": (
            "Cloudflare Deploy: đưa một thư mục web tĩnh đã dựng xong (HTML, CSS, ảnh) lên "
            "Cloudflare Pages bằng 'wrangler pages deploy'. Nếu chưa có dự án Pages trùng tên "
            "thì tự tạo mới. Nhánh khác 'main' chỉ tạo bản xem trước, trang chính giữ nguyên. "
            "Cần kết nối Cloudflare ở mức Toàn quyền."),
        "schema": {
            "type": "object",
            "required": ["path", "project_name"],
            "properties": {
                "project_name": {"type": "string",
                                 "description": ("Tên dự án Pages, chỉ gồm chữ thường, chữ "
                                                 "số và dấu gạch nối.")},
                "path": {"type": "string",
                         "description": "Thư mục có index.html, tính từ gốc bộ não."},
                "branch": {"type": "string",
                           "description": "Tên nhánh. Để trống là main, tức trang chính."},
                "account": _account_param(),
                "timeout_s": _timeout_param(),
            },
        },
    },
)


def register(ctx):
    for spec in TOOL_SPECS:
        ctx.register_tool(name=spec["name"], description=spec["description"],
                          handler=spec["handler"], schema=spec["schema"],
                          min_mode=spec["min_mode"], emoji=spec["emoji"])

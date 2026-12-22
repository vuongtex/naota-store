"""Rule: a third-party MCP started with `npx` or `uvx` must follow its official release.

Two parts to the rule:

1. The code comes from the publishing channel (npm or PyPI). A `git+...` spec, a URL or a
   local path runs whatever sits on a branch today, which nobody has released.
2. The spec ends in `@latest`. Without it, `npx -y name` and `uvx name` reuse whatever copy
   the machine cached the first time, so two machines can run two different versions for
   ever. `@latest` makes each start ask the channel again.

A template may opt out with `ngoai_le_ban_chinh_thuc`: one sentence saying why (the vendor
has never released, or Naota reads the output format of one fixed version). Naota ignores
that field; it is there so the reason is written down for the reviewer.

Offline only. Running the newest release for real is the job of `soi-ban-moi.py`.

Public names: LENH, goi_tu_lenh, loi_ban, ten_goc.
"""

# Launchers this rule applies to.
LENH = ("npx", "uvx")

# Options of each launcher that consume the next argument, so that argument is not taken for
# the package name.
_OPTS_WITH_VALUE = {
    "npx": frozenset({"-p", "--package", "--registry", "--cache", "--userconfig"}),
    "uvx": frozenset({
        "--from", "--with", "--with-editable", "--with-requirements",
        "-p", "--python",
        "--index", "--index-url", "--extra-index-url", "--default-index",
        "-c", "--constraints", "--overrides", "--cache-dir",
    }),
}

# The option that names the package explicitly, per launcher.
_PACKAGE_OPTS = {"npx": ("-p", "--package"), "uvx": ("--from",)}

_NOT_A_RELEASE = ("git+", "http:", "https:", "file:", ".", "/")
_VERSION_SEPARATORS = ("==", ">=", "<=", "~=", "<", ">")


def _launcher(command) -> str:
    name = str(command or "").strip().lower()
    return name if name in LENH else ""


def goi_tu_lenh(command, args) -> str:
    """The package spec (version included) that the command would fetch, or ""."""
    tool = _launcher(command)
    if not tool:
        return ""
    words = [str(a) for a in (args or [])]
    named = _PACKAGE_OPTS[tool]
    pos = 0
    while pos < len(words):
        word = words[pos]
        if word.startswith("--") and "=" in word:
            opt, _, value = word.partition("=")
            if opt in named and opt.startswith("--"):
                return value
            pos += 1
        elif word in named:
            return words[pos + 1] if pos + 1 < len(words) else ""
        elif word in _OPTS_WITH_VALUE[tool]:
            pos += 2
        elif word.startswith("-"):
            pos += 1
        else:
            return word
    return ""


def ten_goc(spec) -> str:
    """The bare package name of a spec: `@scope/x@1.2` -> `@scope/x`, `x==1.2` -> `x`."""
    text = str(spec or "")
    for sep in _VERSION_SEPARATORS:
        text = text.partition(sep)[0]
    scope = "@" if text.startswith("@") else ""
    return scope + text[len(scope):].partition("@")[0]


def loi_ban(con) -> list:
    """Problems of one connector template under this rule; an empty list means it passes."""
    tool = _launcher((con or {}).get("command"))
    if not tool:
        return []
    if str(con.get("ngoai_le_ban_chinh_thuc") or "").strip():
        return []
    spec = goi_tu_lenh(tool, con.get("args"))
    if not spec:
        return [f"lệnh {tool} không cho biết tải gói nào"]
    low = spec.lower()
    if low.startswith(_NOT_A_RELEASE) or "github.com" in low:
        return [f"'{spec}' chạy mã lấy thẳng từ GitHub hay một đường dẫn, chưa phải bản đã phát hành. "
                f"Hãy dùng gói trên npm hoặc PyPI, viết kèm @latest. Nếu bên làm MCP chưa phát hành "
                f"bản nào, ghi lý do vào `ngoai_le_ban_chinh_thuc`"]
    if not low.endswith("@latest"):
        return [f"'{spec}' chưa đi theo bản mới nhất, hãy viết '{ten_goc(spec)}@latest'. "
                f"Muốn giữ một bản cố định thì ghi lý do vào `ngoai_le_ban_chinh_thuc`"]
    return []

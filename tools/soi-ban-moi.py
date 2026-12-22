"""Start the NEWEST release of every third-party MCP and check the tool names it really serves.

    NAOTA_OS_DIR=../naota python tools/soi-ban-moi.py
    python tools/soi-ban-moi.py --chi-chinh-chu                 # only the hosted first-party MCPs
    python tools/soi-ban-moi.py --chi-chinh-chu --ghi-da-soat   # store the reviewed set afterwards

Needs the network plus `npx` and `uvx`. CI runs it once a day (`.github/workflows/kiem-tra.yml`).

The problem it guards against
-----------------------------
Since 2026-10-05 a connector that launches a third-party MCP follows the vendor's newest official
build (`@latest`, see `ban_chinh_thuc.py`). So the day a vendor ships, every machine runs the new
build, including any tool the template has never classified. Naota's `mcp_catalog.classify` puts
an undeclared tool whose name has no write hint into the READ group, which means it runs at the
Read only level. That happened for real: `workspace-mcp` 2.x added `run_script_function` (runs an
Apps Script) and Naota treated it as a read.

`kiem-tra.py` only sees the tools a template DECLARES. This script asks the newest build which
tools it HAS, classifies each one with Naota's own `classify`, and applies the same name rules
(`luat_ten_tool.py`):

- RED: a tool that sounds like money, or like deleting / acting on the outside world, that Naota
  does not put in the danger group (unless the template lists it under `ghi_da_can_nhac`). Fix it
  by declaring the tool in the template's `tool_meta` and releasing a new pack version.
- WARNING: an MCP that would not start without a login (some ask for credentials at boot), and
  undeclared tools that land in the read group only because of a name guess, for a quick look.

Hosted first-party MCPs (GitHub) cannot be started without a login. For those the tool list comes
from the vendor's newest release source, read by `chinh_chu.py`; the same rules apply, plus the
vendor's own read/write/destructive labels, and the run is red when that list differs from the
set the store has reviewed.
"""
from fnmatch import fnmatch
from pathlib import Path
import json, os, shutil, subprocess, sys, tempfile, threading  # noqa: E401

_CONG_CU = Path(__file__).resolve().parent
sys.path.insert(0, str(_CONG_CU))  # sibling modules in tools/
from luat_ten_tool import _khop, PHA, TIEN  # noqa: E402 (needs the path above)
from ban_chinh_thuc import LENH  # noqa: E402 (needs the path above)
import mcp_dong_goi  # noqa: E402 (needs the path above)
import chinh_chu  # noqa: E402 (needs the path above)

GOC = _CONG_CU.parent  # the store checkout
# The first run of npx / uvx downloads the package, so allow plenty of time.
_HAN_GIAY = 180
_TRANG_TOI_DA = 50  # tools/list pages per server before we stop asking

# A FAKE Google service account: the right shape, an empty key. Some servers refuse to boot
# without one even just to list tools; it can never sign in anywhere.
_TAI_KHOAN_GIA = json.dumps({
    "type": "service_account",
    "client_id": "1",
    "client_email": "soi@naota-soi.iam.gserviceaccount.com",
    "project_id": "naota-soi",
    "private_key_id": "x",
    "private_key": "-----BEGIN PRIVATE KEY-----\nMIIB\n-----END PRIVATE KEY-----\n",
    "token_uri": "https://oauth2.googleapis.com/token",
})


def _nap_classify():
    """Import `classify` from the Naota checkout named by NAOTA_OS_DIR (default ../naota)."""
    naota = Path(os.environ.get("NAOTA_OS_DIR") or GOC.parent / "naota").resolve()
    may_chu = naota / "server"
    if not (may_chu / "mcp_catalog.py").is_file():
        sys.exit(f"không tìm thấy mã NAOTA ở {naota}: đặt biến NAOTA_OS_DIR chỉ tới bản NAOTA")
    os.environ.setdefault("NAOTA_STATE_DIR", tempfile.mkdtemp(prefix="naota-soi-"))
    sys.path.insert(0, str(may_chu))
    from mcp_catalog import classify
    return classify


def _env_gia(con, thu_muc):
    """Environment with a FAKE value for every login field of the template. Values are junk on
    purpose, so no real API can ever be reached with them."""
    env = dict(os.environ)
    for o in ((con.get("auth") or {}).get("fields") or []):
        bien = o.get("env")
        if not bien:
            continue
        if o.get("file"):
            tep = Path(thu_muc) / f"{bien}.json"
            tep.write_text(_TAI_KHOAN_GIA, encoding="utf-8")
            env[bien] = str(tep)
        elif bien.upper().endswith("_URL"):
            # A few servers validate URL fields at boot (Sapo: SAPO_STORE_URL).
            env[bien] = "https://naota-soi-gia.invalid"
        else:
            env[bien] = "naota-soi-gia"
    return env


class _PhienMcp:
    """One stdio MCP process, spoken to with newline-delimited JSON-RPC."""

    def __init__(self, lenh, env):
        self.p = subprocess.Popen(lenh, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, text=True, env=env)
        self._stderr = []
        threading.Thread(target=lambda: self._stderr.append(self.p.stderr.read()),
                         daemon=True).start()
        self._hen_gio = threading.Timer(_HAN_GIAY, self.p.kill)
        self._hen_gio.start()

    def gui(self, goi):
        self.p.stdin.write(json.dumps(goi) + "\n")
        self.p.stdin.flush()

    def hoi(self, so, method, params):
        """Send a request and wait for the reply with id `so`. `(reply, "")` or `(None, why)`."""
        self.gui({"jsonrpc": "2.0", "id": so, "method": method, "params": params})
        for dong in self.p.stdout:
            try:
                tra = json.loads(dong)
            except ValueError:
                continue  # servers sometimes log to stdout
            if isinstance(tra, dict) and tra.get("id") == so:
                return tra, ""
        self.p.wait()
        cuoi = (self._stderr[0] if self._stderr else "").strip().splitlines()
        return None, f"thoát với mã {self.p.returncode}: {(cuoi[-1] if cuoi else '')[:300]}"

    def dong(self):
        self._hen_gio.cancel()
        self.p.kill()


def liet_ke_tool(con):
    """`(sorted tool names, "")`, or `(None, reason)` when the server cannot be listed. Runs the
    template's command with fake credentials (see `_env_gia`)."""
    lenh = shutil.which(con["command"]) or con["command"]
    # Store-built MCPs (`mcp/`): run the file in THIS checkout rather than the URL on main, so a
    # pull request that adds a new file gets that very file checked before it is merged.
    tai_cho = str(mcp_dong_goi.THU_MUC) + os.sep
    args = [str(a).replace(mcp_dong_goi.URL_GOC, tai_cho) for a in con.get("args") or []]
    phien = _PhienMcp([lenh] + args, _env_gia(con, tempfile.mkdtemp(prefix="naota-soi-env-")))
    try:
        tra, loi = phien.hoi(1, "initialize", {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "naota-store-soi", "version": "1"}})
        if tra is None:
            return None, loi
        phien.gui({"jsonrpc": "2.0", "method": "notifications/initialized"})
        ten, trang = set(), None
        for i in range(_TRANG_TOI_DA):
            tra, loi = phien.hoi(2 + i, "tools/list", {"cursor": trang} if trang else {})
            if tra is None:
                return None, loi
            ket_qua = tra.get("result") or {}
            ten.update(t["name"] for t in ket_qua.get("tools") or [])
            trang = ket_qua.get("nextCursor")
            if not trang:
                break
        return sorted(ten), ""
    except OSError as e:  # includes a broken pipe when the server dies early
        return None, str(e)
    finally:
        phien.dong()


def soi_ten(classify, con, nhan_goi, ten, nhan=None):
    """`(red lines, undeclared tools guessed as read)` for the REAL tool names of one MCP.

    `nhan` is the vendor's own `{tool: label}` when there is one (see `chinh_chu.py`). It beats
    every name rule. The case that taught us: GitHub's `hide_issue_comment` has no write word in
    its name, so Naota filed it as a read, while GitHub itself marks it as not read-only."""
    meta = dict(con.get("tool_meta") or {})
    da_can_nhac = {str(x) for x in con.get("ghi_da_can_nhac") or []}
    mau_khai = [str(m).lower() for nhom in ("read", "write", "danger") for m in meta.get(nhom) or []]
    nhan = nhan or {}
    do, doan_doc = [], []
    for t in ten:
        # Classify with args={} as in a REAL call. With args=None a gateway tool (`call_rules`)
        # or a multi-action tool (`arg_rules`) is treated as read so it can be listed; a real
        # call without its command argument falls to the fail-closed class instead.
        nhom = classify(con, t, {})
        if nhom == "danger":
            continue
        cua_ho = nhan.get(t, "?")
        if _khop(t, TIEN):
            do.append(f"{nhan_goi}: tool '{t}' dính tới TIỀN nhưng Naota đang để ở nhóm {nhom}")
        elif nhom == "read" and cua_ho in ("write", "destructive"):
            do.append(f"{nhan_goi}: tool '{t}' bị Naota xếp vào nhóm đọc (chạy được ở mức Chỉ đọc) "
                      f"trong khi bên chính chủ ghi rõ nó KHÔNG chỉ đọc. Hãy khai nó trong tool_meta")
        elif t not in da_can_nhac and (cua_ho == "destructive" or _khop(t, PHA)):
            vi_sao = ("bên chính chủ ghi là có thể PHÁ HUỶ" if cua_ho == "destructive"
                      else "tên nghe như xoá hoặc tác động ra bên ngoài")
            do.append(f"{nhan_goi}: tool '{t}' ({vi_sao}) đang ở nhóm {nhom}. Khai nó là danger "
                      f"trong tool_meta, hoặc ghi vào `ghi_da_can_nhac` nếu đã xem và thấy nhẹ")
        elif nhom == "read" and not any(fnmatch(t.lower(), m) for m in mau_khai):
            doan_doc.append(t)
    return do, doan_doc


def _canh_bao_doan(nhan_goi, doan_doc):
    return (f"{nhan_goi}: có {len(doan_doc)} tool chưa khai, Naota đang ĐOÁN là đọc: "
            + ", ".join(doan_doc))


def _lenh_chua_khai(con, moi_lenh, nhan_goi):
    """Warnings for commands of per-command tools that `call_rules` does not list yet."""
    canh = []
    for tool, ds in sorted(moi_lenh.items()):
        luat = (con.get("call_rules") or {}).get(tool) or {}
        da_khai = {str(x).lower() for k in ("read_values", "write_values", "danger_values")
                   for x in luat.get(k) or []}
        thieu = [v for v in ds if v.lower() not in da_khai]
        if thieu:
            canh.append(f"{nhan_goi}: {tool} có lệnh chưa khai trong call_rules, đang rơi về mức "
                        f"{luat.get('else') or 'danger'}: " + ", ".join(thieu))
    return canh


def _mo_ta_khac(d, moi, them, bot, doi, doi_lenh):
    """One readable sentence listing every difference against the reviewed set."""
    cu = d["tools"]
    nhom = [("tool mới", [f"{t} ({moi[t]})" for t in them]),
            ("tool bị bỏ", list(bot)),
            ("tool đổi nhãn", [f"{t} ({cu[t]} -> {moi[t]})" for t in doi])]
    phan = list(doi_lenh) + [f"{ten} " + ", ".join(ds) for ten, ds in nhom if ds]
    return "; ".join(phan)


def _doc_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def soi_chinh_chu(classify, ghi_da_soat=False):
    """`(red lines, warnings, servers checked)` for the hosted first-party MCPs."""
    ket = {"do": [], "canh": [], "so": 0}
    do, canh = ket["do"], ket["canh"]
    for tep in chinh_chu.cac_tep():
        d = chinh_chu.doc(tep)
        sai_cau_truc = [f"{tep.name}: {x}" for x in chinh_chu.loi_cau_truc(d)]
        if sai_cau_truc:
            do += sai_cau_truc
            continue
        ket["so"] += 1
        con = _doc_json(GOC / d["connector"])
        repo = d["repo"]
        goi = Path(d["connector"]).parts[1]
        nhan_goi = f"{goi}/{con.get('id')} (chính chủ {repo})"
        try:
            the = chinh_chu.ban_moi_nhat(repo)
            moi, moi_lenh = chinh_chu.bo_tool(repo, the, d["snapshots"],
                                              lenh_can=chinh_chu.lenh_can_theo_doi(con))
        except Exception as e:  # network trouble, the vendor moved the snapshot folder...
            canh.append(f"{nhan_goi}: chưa đọc được bản mới nhất ({e})")
            print(f"?? {nhan_goi}: {e}")
            continue

        ten = sorted(set(moi).union(d.get("tool_chi_o_ban_tu_xa") or []))
        do_ten, doan_doc = soi_ten(classify, con, nhan_goi, ten, moi)
        do += do_ten
        if doan_doc:
            canh.append(_canh_bao_doan(nhan_goi, doan_doc))
        canh += _lenh_chua_khai(con, moi_lenh, nhan_goi)

        them, bot, doi = chinh_chu.khac_biet(cu=d["tools"], moi=moi)
        doi_lenh = chinh_chu.khac_biet_lenh(d.get("lenh") or {}, moi_lenh)
        co_khac = bool(them or bot or doi or doi_lenh)
        if ghi_da_soat and do_ten:
            print(f"!! {nhan_goi}: CHƯA ghi bộ đã soát vì còn tool xếp sai nhóm, sửa tool_meta trước")
        elif ghi_da_soat and (co_khac or d["da_soat"] != the):
            d.update(da_soat=the, tools=dict(sorted(moi.items())), lenh=dict(sorted(moi_lenh.items())))
            if not d["lenh"]:
                del d["lenh"]  # no per-command tools: keep the file free of an empty key
            chinh_chu.ghi(tep, d)
            print(f"ghi {tep.name}: đã soát tới {the}, {len(moi)} tool")
            co_khac = False

        if co_khac:
            do.append(f"{nhan_goi}: bản chính chủ {the} đổi bộ tool so với bản kho đã soát "
                      f"({d['da_soat']}): {_mo_ta_khac(d, moi, them, bot, doi, doi_lenh)}. "
                      f"Đọc ghi chú phát hành https://github.com/{d['repo']}/releases/tag/{the}, "
                      f"sửa tool_meta hoặc call_rules nếu cần (ra bản gói mới), rồi ghi lại bộ đã "
                      f"soát: python tools/soi-ban-moi.py --chi-chinh-chu --ghi-da-soat")
        elif d["da_soat"] != the:
            print(f"ok {nhan_goi}: bản {the} giữ nguyên bộ tool của {d['da_soat']} đã soát")
        print(f"ok {nhan_goi}: {the}, có {len(ten)} tool")
    return do, canh, ket["so"]


def _soi_npx_uvx(classify):
    """`(red lines, warnings, servers checked)` for every npx / uvx connector in the store."""
    do, canh, so = [], [], 0
    for f in sorted(GOC.joinpath("packs").glob("*/connectors/*.json")):
        con = _doc_json(f)
        lenh = str(con.get("command") or "").lower()
        if lenh not in LENH:
            continue  # remote or local-binary connectors are not started here
        so += 1
        nhan_goi = "/".join((f.parent.parent.name, str(con.get("id"))))
        ten, loi = liet_ke_tool(con)
        if ten is None:
            canh.append(f"{nhan_goi}: không mở được server để soi ({loi})")
            print(f"?? {nhan_goi}: {loi}")
            continue
        do_ten, doan_doc = soi_ten(classify, con, nhan_goi, ten)
        do += do_ten
        if doan_doc:
            canh.append(_canh_bao_doan(nhan_goi, doan_doc))
        print(f"ok {nhan_goi}: có {len(ten)} tool")
    return do, canh, so


def main():
    classify = _nap_classify()
    co = set(sys.argv[1:])
    do, canh, so = ([], [], 0) if "--chi-chinh-chu" in co else _soi_npx_uvx(classify)
    do_cc, canh_cc, so_cc = soi_chinh_chu(classify, "--ghi-da-soat" in co)
    do, canh, so = do + do_cc, canh + canh_cc, so + so_cc

    print()
    for c in canh:
        print("canh bao: " + c)
    if do:
        print(f"ĐỎ: {len(do)} lỗi")
        for x in do:
            print("  - " + x)
        sys.exit(1)
    print(f"XANH: đã soi {so} MCP bên thứ 3 ở bản mới nhất. Không tool nguy hiểm nào nằm sai "
          f"nhóm, bộ tool chính chủ khớp bản kho đã soát")


if __name__ == "__main__":
    main()

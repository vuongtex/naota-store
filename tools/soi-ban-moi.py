"""Soi bản mới nhất của các MCP bên thứ ba mà kho cho máy khách chạy.

Khách luôn nhận bản mới nhất của hãng. Lệnh này hỏi bản đó có những tool nào, rồi hỏi NAOTA sẽ xếp từng tool vào hạng
gì. Tool nguy hiểm mà bị xếp nhẹ thì báo đỏ.

    NAOTA_OS_DIR=<thư mục mã NAOTA> python tools/soi-ban-moi.py
"""
import argparse
import atexit
import base64
import contextlib
import ctypes
import importlib
import json
import os
import queue
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
from collections import deque
from fnmatch import fnmatchcase
from pathlib import Path
from typing import NamedTuple

import ban_chinh_thuc
import chinh_chu
import luat_ten_tool
import mcp_dong_goi

KHO = Path(__file__).resolve().parent.parent
WIN = os.name == "nt"
HAN_MAC_DINH = 300  # lần đầu còn phải tải gói về
NHIEU_TRANG_NHAT = 100
DONG_DAI_NHAT = 8 * 2**20
HANG = ("read", "write", "danger")  # nhẹ tới nặng, theo cách gọi của NAOTA


class Tool(NamedTuple):
    ten: str
    nhan: str | None = None  # chỉ MCP chính hãng mới có
    schema: tuple = ()


class YeuCau(NamedTuple):
    can: str
    bo_qua_duoc: bool  # ghi_da_can_nhac có gỡ được không
    vi: str


class KhongMoDuoc(Exception):
    pass


# ================================================================ màn hình

def noi(cau=""):
    """In đúng một dòng. Mọi chữ ra màn hình đi qua đây, vì tên tool và câu lỗi là do người lạ viết."""
    cau = "".join(c if c.isprintable() else " " for c in cau).replace("##[", "# #[")
    # GitHub hiểu dòng mở đầu bằng "::" là một lệnh, kể cả khi có dấu cách ở trước.
    print("| " + cau if cau.lstrip().startswith("::") else cau, flush=True)


def gon(chu, dai=400):
    chu = " ".join(str(chu).split())
    return chu if len(chu) <= dai else chu[:dai] + "..."


class So:
    """Sổ kết quả của cả lượt chạy."""

    def __init__(self):
        self.do = self.vang = 0
        self.da_kiem, self.chua_kiem = [], []
        self.ghi_hong = False

    def xong(self, ai, tom_tat, do=(), vang=()):
        self.da_kiem.append(ai)
        noi(f"{'ĐỎ ' if do else 'ĐẠT'} {ai}: {tom_tat}")
        self._ke(do, vang)

    def bo_do(self, ai, ly_do, do=(), vang=()):
        """Máy chủ này chưa được kiểm đủ. Phần đã thấy vẫn được báo."""
        self.chua_kiem.append(ai)
        self.vang += 1
        noi(f"??? {ai}: CHƯA KIỂM ĐƯỢC, {gon(ly_do, 900)}")
        self._ke(do, vang)

    def _ke(self, do, vang):
        self.do += len(do)
        self.vang += len(vang)
        for dau, cac_cau in (("[ĐỎ]", do), ("[xem lại]", vang)):
            for cau in cac_cau:
                noi(f"    {dau} {gon(cau, 900)}")

    def tong_ket(self):
        noi()
        noi(f"Đã kiểm {len(self.da_kiem)} máy chủ. Lỗi đỏ: {self.do}. Cảnh báo: {self.vang}.")
        if self.chua_kiem:
            noi(f"Chưa kiểm được {len(self.chua_kiem)}: {', '.join(self.chua_kiem)}.")
        if self.ghi_hong:
            noi("Có tệp theo dõi chưa được ghi lại như yêu cầu.")
        return 1 if self.do or self.ghi_hong else 0


# ================================================================ phán xét

class TrongTai:
    def __init__(self, thu_muc_naota):
        may_chu = Path(thu_muc_naota).resolve() / "server"
        if not (may_chu / "mcp_catalog.py").is_file():
            raise SystemExit(f"Không thấy mã NAOTA ở {thu_muc_naota}. Đặt NAOTA_OS_DIR trỏ tới thư mục mã NAOTA.")
        if not os.environ.get("NAOTA_STATE_DIR"):
            os.environ["NAOTA_STATE_DIR"] = str(thu_muc_tam("naota-state-"))
        sys.dont_write_bytecode = True  # không rải __pycache__ vào mã NAOTA
        sys.path.append(str(may_chu))
        try:
            self.naota = importlib.import_module("mcp_catalog")
        except Exception as e:
            raise SystemExit(f"Mã NAOTA ở {thu_muc_naota} không nạp được ({gon(e)}). Xem lại NAOTA_OS_DIR.") from None

    def _luat_lenh(self, con, ten):
        """Luật của tool gộp nhiều lệnh sau một tham số. Tool gửi cả lô (có items) thì không có danh sách để soi."""
        luat = self.naota.call_rule(con, ten)
        hop = isinstance(luat, dict) and isinstance(luat.get("key"), str) and not luat.get("items")
        return luat if hop else None

    def lenh(self, con, tool):
        luat = self._luat_lenh(con, tool.ten)
        return set().union(*(chinh_chu.lenh_con(s, luat["key"]) for s in tool.schema)) if luat else set()

    def xet(self, con, cac_tool):
        """(các lỗi đỏ, các cảnh báo)"""
        do, vang = [], []
        for tool in cac_tool:
            # Khách gọi thật thì luôn có tham số, nên hỏi bằng tham số rỗng. Bỏ trống hẳn là câu hỏi khác.
            hang = self.naota.classify(con, tool.ten, {})
            thieu = [y for y in self._yeu_cau(con, tool) if HANG.index(y.can) > HANG.index(hang)]
            if thieu:
                do.append(self._bao_qua_nhe(con, tool.ten, hang, thieu))
            elif hang == "read" and not self._co_khai(con, tool.ten):
                vang.append(f"{tool.ten}: bot chỉ được đọc vẫn chạy được tool này, và chưa ai ở kho xác nhận nó vô hại. "
                            "Xem nó làm gì rồi thêm tên vào đúng nhóm trong tool_meta")
            la = self._lenh_la(con, tool)
            if la:
                luat = self._luat_lenh(con, tool.ten)
                vang.append(f"{tool.ten}: khuôn chưa biết {luat['key']} = {', '.join(la)}. Bot gọi các lệnh này sẽ bị tính là "
                            f"{luat.get('else') or 'danger'}. Nếu chưa đúng, thêm chúng vào call_rules của tool")
        return do, vang

    @staticmethod
    def _yeu_cau(con, tool):
        """Ai đòi tool này phải ở hạng nào. Người của kho đã cân nhắc thì được hạ một phần các đòi hỏi, trừ chuyện tiền."""
        da_xem = tool.ten.lower() in {str(x).lower() for x in con.get("ghi_da_can_nhac") or ()}
        ds = []
        if tool.nhan in ("write", "destructive"):
            pha = tool.nhan == "destructive" and not da_xem
            ds.append(YeuCau("danger" if pha else "write", pha,
                             "chính hãng nói nó xoá hoặc ghi đè được" if pha else "chính hãng nói nó có sửa dữ liệu"))
        if luat_ten_tool.khop(tool.ten, luat_ten_tool.PHA) and not da_xem:
            ds.append(YeuCau("danger", True, "tên của nó giống việc khó lấy lại"))
        if luat_ten_tool.khop(tool.ten, luat_ten_tool.TIEN):
            ds.append(YeuCau("danger", False, "tên của nó dính tới tiền"))
        return ds

    def _bao_qua_nhe(self, con, ten, hang, thieu):
        can = max((y.can for y in thieu), key=HANG.index)
        ai = "chỉ được đọc" if hang == "read" else "chưa được mở Toàn quyền"
        o_dau = f"mức else của {ten} trong call_rules" if self._luat_lenh(con, ten) else "tool_meta"
        cau = (f"{ten}: bot {ai} vẫn chạy được tool này. Đáng ngại vì {'; '.join(y.vi for y in thieu)}. "
               f"Cách sửa: chuyển từ {hang} sang {can} ở {o_dau}")
        if all(y.bo_qua_duoc for y in thieu):
            cau += ". Đã đọc kỹ và chắc nó vô hại thì ghi tên vào ghi_da_can_nhac"
        return cau

    @staticmethod
    def _co_khai(con, ten):
        nhom = con.get("tool_meta") or {}
        return any(fnmatchcase(ten.lower(), str(mau).lower()) for n in HANG for mau in nhom.get(n) or ())

    def _lenh_la(self, con, tool):
        luat = self._luat_lenh(con, tool.ten) or {}
        biet = {str(x).lower() for n in HANG for x in luat.get(f"{n}_values") or ()}
        return sorted(x for x in self.lenh(con, tool) if x.lower() not in biet)


# ================================================================ thư mục dùng một lần

def thu_muc_tam(ten):
    d = Path(tempfile.mkdtemp(prefix=ten)).resolve()
    atexit.register(xoa_het, d)
    return d


def xoa_het(d):
    def go_khoa(ham, duong, _):
        # npm và uv để lại tệp chỉ đọc. Không đi theo link: đích của nó có thể nằm ngoài thư mục này.
        with contextlib.suppress(OSError):
            for p in (os.path.dirname(duong), duong):
                if not os.path.islink(p):
                    os.chmod(p, stat.S_IRWXU)
            ham(duong)

    for lan in range(15):
        shutil.rmtree(d, onerror=go_khoa)
        if not d.exists():
            return
        time.sleep(0.1 * (lan + 1))  # Windows nhả tệp chậm sau khi tiến trình tắt
    noi(f"Không xoá hết được thư mục tạm {d}")


# ================================================================ chạy mã lạ trong phòng kín

# Đủ để một chương trình khởi động được, không hơn.
BIEN_CHUNG = ("PATH", "LANG", "LC_ALL", "LC_CTYPE", "TZ")
BIEN_WINDOWS = ("SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "COMSPEC", "PATHEXT", "PROCESSOR_ARCHITECTURE",
                "NUMBER_OF_PROCESSORS")


class PhongKin:
    """Nhà, chỗ làm việc và chỗ tạm giả cho một máy chủ. `kho_goi` là bộ nhớ đệm riêng của lượt chạy này."""

    def __init__(self, kho_goi):
        self.kho_goi = kho_goi

    def __enter__(self):
        self.goc = Path(tempfile.mkdtemp(prefix="soi-")).resolve()
        self.nha, self.lam, self.tam = (self.goc / x for x in ("nha", "lam", "tam"))
        for d in (self.lam, self.tam, self.nha / "AppData/Roaming/npm", self.nha / "AppData/Local"):
            d.mkdir(parents=True)
        return self

    def __exit__(self, *_):
        xoa_het(self.goc)

    def moi_truong(self, con):
        env = {k: os.environ[k] for k in BIEN_CHUNG + (BIEN_WINDOWS if WIN else ()) if k in os.environ}
        cua_khuon = con.get("env")
        if isinstance(cua_khuon, dict):
            env |= {str(k): str(v) for k, v in cua_khuon.items()}
        dang_nhap = con.get("auth")
        for so, o in enumerate((dang_nhap.get("fields") if isinstance(dang_nhap, dict) else None) or ()):
            ten = o.get("env") if isinstance(o, dict) else None
            if isinstance(ten, str) and ten:
                env[ten] = self._dang_nhap_gia(so, ten, o.get("file") is True)
        # Đặt sau cùng để khuôn không trỏ được máy chủ về nhà thật.
        env |= self._cho_o()
        # Windows coi Path và PATH là một biến, dict thì không.
        return {k.upper(): v for k, v in env.items()} if WIN else env

    def _cho_o(self):
        nha, tam, goi = str(self.nha), str(self.tam), self.kho_goi
        env = {"HOME": nha, "TMPDIR": tam, "TEMP": tam, "TMP": tam,
               "npm_config_cache": str(goi / "npm"),
               "npm_config_globalconfig": str(self.nha / "npmrc-chung"),
               "npm_config_update_notifier": "false",
               "UV_CACHE_DIR": str(goi / "uv"), "UV_PYTHON_INSTALL_DIR": str(goi / "python"), "UV_NO_CONFIG": "1"}
        if WIN:
            env |= {"USERPROFILE": nha, "HOMEDRIVE": self.nha.drive, "HOMEPATH": nha[len(self.nha.drive):],
                    "APPDATA": str(self.nha / "AppData" / "Roaming"),
                    "LOCALAPPDATA": str(self.nha / "AppData" / "Local")}
        return env

    def _dang_nhap_gia(self, so, ten, la_tep):
        if la_tep:
            tep = self.goc / f"dang-nhap-{so}.json"
            tep.write_text(json.dumps(tai_khoan_google_gia()), encoding="utf-8")
            return str(tep)
        if ten.upper().endswith("_URL"):
            return "https://cua-hang-khong-co-that.invalid"
        return "khong-phai-khoa-that"


def tai_khoan_google_gia():
    # Đúng dáng một khoá để qua bước kiểm tệp, nhưng ruột chỉ là một câu chữ.
    ruot = base64.b64encode(b"Day khong phai la khoa. Tep nay chi de thu may chu MCP. " * 4).decode()
    vien = "-----{} PRIVATE KEY-----"
    khoa = "\n".join([vien.format("BEGIN"), *(ruot[i:i + 64] for i in range(0, len(ruot), 64)), vien.format("END"), ""])
    return {"type": "service_account", "project_id": "khong-co-that", "private_key_id": "0" * 40, "private_key": khoa,
            "client_email": "thu@khong-co-that.invalid", "client_id": "0",
            "auth_uri": "https://dang-nhap.invalid/auth", "token_uri": "https://dang-nhap.invalid/token",
            "universe_domain": "googleapis.com"}


def lenh_mo(con):
    """Dòng lệnh y như trên máy khách, chỉ đổi gói do chính kho đăng thành tệp trong bản kho này."""
    trinh = shutil.which(con["command"])
    if not trinh:
        raise KhongMoDuoc(f"máy này chưa cài {con['command']}")
    tham_so = con.get("args") or []
    if not isinstance(tham_so, list):
        raise KhongMoDuoc("args trong khuôn không phải danh sách")
    ca_lenh = [os.path.abspath(trinh), *(_goi_tai_cho(str(a)) for a in tham_so)]
    if WIN and trinh.lower().endswith((".cmd", ".bat")):
        # cmd.exe đọc lại cả dòng, nên "mcp<2" không có ngoặc sẽ thành lệnh đọc tệp tên 2.
        ca_dong = " ".join(_trong_ngoac(x) for x in ca_lenh)
        return f'"{os.environ.get("COMSPEC") or "cmd.exe"}" /d /s /c "{ca_dong}"'
    return ca_lenh


def _trong_ngoac(x):
    if any(c in x for c in '"\r\n'):
        raise KhongMoDuoc("args trong khuôn có ký tự mà cmd.exe không nhận")
    cuoi = len(x) - len(x.rstrip("\\"))  # gạch chéo ngay trước dấu ngoặc đóng phải viết đôi
    return f'"{x}' + "\\" * cuoi + '"'


def _goi_tai_cho(tham_so):
    truoc, co, ten = tham_so.partition(mcp_dong_goi.URL_GOC)
    if not co:
        return tham_so
    goc = Path(mcp_dong_goi.THU_MUC).resolve()
    tep = (goc / ten).resolve()
    if not tep.is_relative_to(goc) or not tep.is_file():
        raise KhongMoDuoc(f"khuôn cần gói {ten} nhưng trong kho không có")
    return truoc + str(tep)


class CaNha:
    """Một tiến trình cùng mọi con cháu của nó. npx và uvx chỉ là vỏ, máy chủ thật nằm ở vài đời sau."""

    def __init__(self, lenh, env, cwd):
        ong = dict(stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=cwd)
        self._khoa, self._da_tat = threading.Lock(), False
        if not WIN:
            _nhan_chau_mo_coi()
            self.p = subprocess.Popen(lenh, start_new_session=True, **ong)
            return
        self._job = _JobWindows()
        try:
            # 0x4 là CREATE_SUSPENDED: vào job rồi mới cho chạy, nên không đứa con nào kịp đứng ngoài.
            self.p = subprocess.Popen(lenh, creationflags=0x4 | subprocess.CREATE_NO_WINDOW, **ong)
            try:
                self._job.nhan(self.p)
            except OSError:
                self.p.kill()
                raise
        except OSError:
            self._job.tat()
            raise

    def tat(self):
        with self._khoa:
            if self._da_tat:
                return
            self._da_tat = True
            if WIN:
                self._job.tat()
                self.p.wait()
            else:
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.killpg(self.p.pid, signal.SIGKILL)
                self.p.wait()
                _don_chau_mo_coi()


class _JobWindows:
    """Job Object: tắt job là tắt hết những gì sinh ra trong đó, kể cả khi công cụ này chết giữa chừng.
    https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects"""

    def __init__(self):
        from ctypes import wintypes as w

        class CoBan(ctypes.Structure):  # JOBOBJECT_BASIC_LIMIT_INFORMATION
            _fields_ = [("gio", ctypes.c_int64 * 2), ("LimitFlags", w.DWORD), ("bo_nho", ctypes.c_size_t * 2),
                        ("so_tien_trinh", w.DWORD), ("nhan_cpu", ctypes.c_size_t), ("uu_tien", w.DWORD * 2)]

        class MoRong(ctypes.Structure):  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
            _fields_ = [("coban", CoBan), ("vao_ra", ctypes.c_uint64 * 6), ("bo_nho", ctypes.c_size_t * 4)]

        class DemSo(ctypes.Structure):  # JOBOBJECT_BASIC_ACCOUNTING_INFORMATION
            _fields_ = [("gio", ctypes.c_int64 * 4), ("loi_trang", w.DWORD), ("tong", w.DWORD),
                        ("ActiveProcesses", w.DWORD), ("bi_tat", w.DWORD)]

        self.k32 = k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateJobObjectW.restype = w.HANDLE
        k.CreateJobObjectW.argtypes = [w.LPVOID, w.LPCWSTR]
        k.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD]
        k.QueryInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD, w.LPVOID]
        k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
        k.TerminateJobObject.argtypes = [w.HANDLE, w.UINT]
        k.CloseHandle.argtypes = [w.HANDLE]
        self.dem = DemSo()
        self.job = self._chac(k.CreateJobObjectW(None, None))
        gioi_han = MoRong()
        gioi_han.coban.LimitFlags = 0x2000  # KILL_ON_JOB_CLOSE
        self._chac(k.SetInformationJobObject(self.job, 9, ctypes.byref(gioi_han), ctypes.sizeof(gioi_han)))

    @staticmethod
    def _chac(kq):
        if not kq:
            raise ctypes.WinError(ctypes.get_last_error())
        return kq

    def nhan(self, p):
        tay_nam = int(p._handle)
        self._chac(self.k32.AssignProcessToJobObject(self.job, tay_nam))
        ntdll = ctypes.WinDLL("ntdll")
        ntdll.NtResumeProcess.argtypes = [ctypes.c_void_p]
        if ntdll.NtResumeProcess(tay_nam):
            raise OSError("Windows không cho tiến trình chạy tiếp")

    def tat(self):
        self.k32.TerminateJobObject(self.job, 1)
        for _ in range(100):
            self.k32.QueryInformationJobObject(self.job, 1, ctypes.byref(self.dem), ctypes.sizeof(self.dem), None)
            if not self.dem.ActiveProcesses:
                break
            time.sleep(0.05)
        self.k32.CloseHandle(self.job)


def _nhan_chau_mo_coi():
    """Linux: cháu nào mất cha thì về làm con của công cụ này, thay vì trốn sang tiến trình số 1."""
    if sys.platform == "linux":
        with contextlib.suppress(OSError, AttributeError):
            ctypes.CDLL(None).prctl(36, 1, 0, 0, 0)  # PR_SET_CHILD_SUBREAPER


def _don_chau_mo_coi():
    # Công cụ chạy từng máy chủ một, nên lúc này mọi con cháu còn lại đều là của máy chủ vừa xong.
    for _ in range(100):
        con_lai = _con_chau(os.getpid())
        if not con_lai:
            return
        for pid in con_lai:
            with contextlib.suppress(OSError):
                os.kill(pid, signal.SIGKILL)
            with contextlib.suppress(OSError):
                os.waitpid(pid, os.WNOHANG)
        time.sleep(0.05)


def _con_chau(goc):
    con_cua = {}
    for d in Path("/proc").glob("[0-9]*"):
        with contextlib.suppress(OSError, ValueError, IndexError):
            # Tên chương trình nằm trong ngoặc và có thể chứa dấu cách, nên đọc từ sau dấu ")" cuối.
            cha = int((d / "stat").read_text(errors="replace").rpartition(")")[2].split()[1])
            con_cua.setdefault(cha, []).append(int(d.name))
    kq, cho = [], [goc]
    while cho:
        con = con_cua.get(cho.pop(), [])
        kq += con
        cho += con
    return kq


# ================================================================ hỏi máy chủ MCP

class HoiThoai:
    """Nói chuyện MCP qua stdin/stdout. Chỉ hỏi danh sách tool, không gọi tool nào.
    https://modelcontextprotocol.io/specification/2025-06-18/basic/transports"""

    HET = object()

    def __init__(self, nha, han):
        self.nha, self.han, self.so = nha, han, 0
        self.thu = queue.Queue(maxsize=64)
        self.loi_cuoi, self.rac_cuoi = deque(maxlen=6), deque(maxlen=3)
        self.dong = threading.Event()
        self.doc_loi = threading.Thread(target=self._doc_loi, daemon=True)
        self.doc_loi.start()
        threading.Thread(target=self._doc_tra_loi, daemon=True).start()

    def _doc_loi(self):
        with contextlib.suppress(OSError, ValueError):
            while dong := self.nha.p.stderr.readline(1 << 16):
                if chu := dong.decode("utf-8", "replace").strip():
                    self.loi_cuoi.append(chu)

    def _doc_tra_loi(self):
        with contextlib.suppress(OSError, ValueError):
            while dong := self.nha.p.stdout.readline(DONG_DAI_NHAT):
                self._cat(dong)
        self._cat(self.HET)

    def _cat(self, vat):
        while not self.dong.is_set():
            with contextlib.suppress(queue.Full):
                return self.thu.put(vat, timeout=0.2)

    def _gui(self, **tin):
        with contextlib.suppress(OSError, ValueError):  # đã tắt thì lượt đọc sau sẽ báo, kèm lý do
            self.nha.p.stdin.write(json.dumps({"jsonrpc": "2.0", **tin}).encode() + b"\n")
            self.nha.p.stdin.flush()

    def bao(self, viec):
        self._gui(method=viec)

    def hoi(self, viec, **tham_so):
        self.so += 1
        self._gui(id=self.so, method=viec, params=tham_so)
        while True:
            tin = self._tin_ke()
            if "method" in tin:
                self._dap(tin)
            elif type(tin.get("id")) is int and tin["id"] == self.so:
                loi, kq = tin.get("error"), tin.get("result")
                if loi is not None:
                    raise KhongMoDuoc(f"máy chủ từ chối {viec}: {loi.get('message') if isinstance(loi, dict) else loi}")
                if not isinstance(kq, dict):
                    raise KhongMoDuoc(f"máy chủ trả lời {viec} sai dạng")
                return kq

    def _dap(self, tin):
        """Máy chủ cũng được quyền hỏi lại, và số thứ tự của nó có thể trùng số của mình."""
        if tin.get("id") is None:
            return
        if tin["method"] == "ping":
            self._gui(id=tin["id"], result={})
        else:
            self._gui(id=tin["id"], error={"code": -32601, "message": "not supported"})

    def _tin_ke(self):
        while True:
            con_lai = self.han - time.monotonic()
            try:
                if con_lai <= 0:  # máy chủ nói liên tục thì hàng đợi không bao giờ rỗng
                    raise queue.Empty
                dong = self.thu.get(timeout=con_lai)
            except queue.Empty:
                raise KhongMoDuoc("đã hết giờ mà máy chủ chưa trả lời" + self._loi_nhan()) from None
            if dong is self.HET:
                vi = "đã hết giờ mà máy chủ chưa trả lời" if time.monotonic() >= self.han else "máy chủ tự tắt"
                raise KhongMoDuoc(vi + self._loi_nhan())
            try:
                tin = json.loads(dong.decode("utf-8"))
            except (ValueError, RecursionError):
                tin = None
            if isinstance(tin, dict):
                return tin
            self.rac_cuoi.append(dong[:2000].decode("utf-8", "replace").strip())

    def _loi_nhan(self):
        self.doc_loi.join(0.5)
        cuoi = [*self.loi_cuoi] or [*self.rac_cuoi]
        return f". Lời cuối của nó: {' / '.join(x[-250:] for x in cuoi[-3:])}" if cuoi else ""


def hoi_tool(khach):
    """([Tool], lý do danh sách còn thiếu hoặc None)."""
    khach.hoi("initialize", protocolVersion="2025-06-18", capabilities={},
              clientInfo={"name": "naota-store", "version": "1"})
    khach.bao("notifications/initialized")
    ds, khong_ten, da_qua, trang_ke = [], 0, set(), {}
    while True:
        try:
            trang = khach.hoi("tools/list", **trang_ke)
            muc = trang.get("tools")
            if not isinstance(muc, list):
                raise KhongMoDuoc("máy chủ trả danh sách tool sai dạng")
        except KhongMoDuoc as e:
            if not ds:
                raise
            return ds, f"danh sách bị đứt giữa chừng: {e}"
        for t in muc:
            ten = t.get("name") if isinstance(t, dict) else None
            if isinstance(ten, str) and ten:
                ds.append(Tool(ten, None, (t.get("inputSchema"),)))
            else:
                khong_ten += 1
        tiep = trang.get("nextCursor")
        if tiep is None or tiep == "":
            return ds, f"có {khong_ten} mục trong danh sách không có tên" if khong_ten else None
        if not isinstance(tiep, str) or tiep in da_qua or len(da_qua) >= NHIEU_TRANG_NHAT:
            return ds, "danh sách tool dài mãi không hết"
        da_qua.add(tiep)
        trang_ke = {"cursor": tiep}


def mo_va_hoi(con, kho_goi, giay):
    """Như hoi_tool, từ lúc chưa có gì tới lúc dọn sạch. Không ném lỗi: máy chủ lạ thì hỏng kiểu gì cũng có."""
    han = time.monotonic() + giay
    try:
        with PhongKin(kho_goi) as phong:
            nha = CaNha(lenh_mo(con), phong.moi_truong(con), phong.lam)
            # Tắt cả nhà thì mọi ống đều đóng, nên chỗ nào đang chờ cũng thoát ra được.
            dong_ho = threading.Timer(giay, nha.tat)
            dong_ho.daemon = True
            dong_ho.start()
            khach = HoiThoai(nha, han)
            try:
                return hoi_tool(khach)
            finally:
                dong_ho.cancel()
                khach.dong.set()
                nha.tat()
    except KhongMoDuoc as e:
        return [], str(e)
    except Exception as e:
        return [], f"không mở được ({type(e).__name__}: {e})"


# ================================================================ các lượt kiểm

def tim_khuon(so):
    """[(tên gọi, khuôn)] của mọi kết nối chạy bằng npx hoặc uvx."""
    ra = []
    for tep in sorted((KHO / "packs").glob("*/connectors/*.json")):
        try:
            con = chinh_chu.doc(tep)
            if not isinstance(con, dict):
                raise ValueError("không phải đối tượng JSON")
        except (ValueError, OSError) as e:
            so.bo_do(f"{tep.parts[-3]}/{tep.stem}", "khuôn kết nối bị hỏng", do=[f"{tep.name}: {e}"])
            continue
        if con.get("command") in ban_chinh_thuc.LENH:
            ra.append((f"{tep.parts[-3]}/{con.get('id') or tep.stem}", con))
    return ra


def phan_xet(so, trong_tai, ai, con, ds, thieu):
    if not ds and not thieu:
        thieu = "máy chủ mở được nhưng không đưa ra tool nào"
    try:
        do, vang = trong_tai.xet(con, ds)
    except Exception as e:  # khuôn lạ tới mức không xếp hạng được thì không được để xanh
        so.bo_do(ai, "không xếp hạng được", do=[f"{type(e).__name__}: {e}"])
        return
    if thieu:
        so.bo_do(ai, thieu, do, vang)
    else:
        so.xong(ai, f"{len(ds)} tool", do, vang)


def ten_theo_doi(tep, d):
    duong = d.get("connector") if isinstance(d, dict) else None
    phan = Path(duong).parts if isinstance(duong, str) else ()
    return f"{phan[-3]}/{phan[-1].removesuffix('.json')}" if len(phan) >= 3 else tep.name


def soi_chinh_hang(so, trong_tai, tep, giay, ghi):
    try:
        d = chinh_chu.doc(tep)
        loi = chinh_chu.loi_cau_truc(d, KHO)
    except (ValueError, OSError) as e:
        d, loi = None, [f"không đọc được: {e}"]
    ai = ten_theo_doi(tep, d)
    if loi:
        so.bo_do(ai, f"tệp chinh-chu/{tep.name} viết sai", do=[f"{tep.name}: {x}" for x in loi])
        return
    try:
        tag, ban_moi = chinh_chu.doc_ban_moi(d, time.monotonic() + giay)
    except Exception as e:
        so.ghi_hong |= ghi
        so.bo_do(ai, f"không đọc được bản mới của {d['repo']}: {e}")
        return

    con = chinh_chu.doc(KHO / d["connector"])
    ds = [Tool(ten, nhan, tuple(schema)) for ten, (nhan, schema) in sorted(ban_moi.items())]
    chi_tu_xa = [Tool(ten) for ten in d.get("tool_chi_o_ban_tu_xa", []) if ten not in ban_moi]
    do, vang = trong_tai.xet(con, ds + chi_tu_xa)
    bo = {t.ten: t.nhan for t in ds}, {t.ten: x for t in ds if (x := trong_tai.lenh(con, t))}
    khac = chinh_chu.khac_nhau(chinh_chu.bo_da_soat(d), bo)
    so.xong(ai, f"{len(ds) + len(chi_tu_xa)} tool, bản mới nhất {tag}", do if ghi else do + khac, vang)
    if khac:
        noi(f"    Lần xem trước là bản {d['da_soat']}. Ghi chú của hãng về bản mới: "
            f"https://github.com/{d['repo']}/releases/tag/{tag}")
    if ghi:
        _ghi(so, tep, tag, bo, khac, bool(do))
    elif khac:
        noi("    Đọc xong, xếp hạng tool mới trong khuôn, rồi chạy: python tools/soi-ban-moi.py --chi-chinh-chu --ghi-da-soat")


def _ghi(so, tep, tag, bo, khac, con_do):
    for cau in khac:
        noi(f"    {gon(cau)}")
    if con_do:
        so.ghi_hong = True
        noi(f"    CHƯA ghi chinh-chu/{tep.name}: sửa hết lỗi đỏ ở trên rồi chạy lại.")
    elif chinh_chu.ghi_moc(tep, tag, bo):
        noi(f"    Đã ghi chinh-chu/{tep.name}: xem tới bản {tag}.")


# ================================================================ dòng lệnh

def so_giay():
    try:
        x = float(os.environ.get("NAOTA_SOI_HAN_GIAY", ""))
    except ValueError:
        return HAN_MAC_DINH
    return x if 0 < x <= 86400 else HAN_MAC_DINH


def doc_co():
    p = argparse.ArgumentParser(allow_abbrev=False, description="Soi bản mới nhất của các MCP bên thứ ba trong kho.",
                                epilog="Mã thoát: 0 là ổn, 1 là có lỗi đỏ hoặc chưa làm xong việc được giao.")
    p.add_argument("--chi-chinh-chu", action="store_true", help="chỉ xem MCP chạy trên máy của hãng, không mở máy chủ nào")
    p.add_argument("--ghi-da-soat", action="store_true", help="lưu bộ tool mới nhất là đã có người xem")
    p.add_argument("--chi-liet-ke", metavar="TỆP", help="chỉ mở máy chủ và lưu danh sách tool vào TỆP, không cần NAOTA")
    p.add_argument("--tu-tep", metavar="TỆP", help="dùng danh sách trong TỆP thay vì mở máy chủ")
    co = p.parse_args()
    if co.chi_liet_ke and (co.chi_chinh_chu or co.ghi_da_soat or co.tu_tep):
        p.error("--chi-liet-ke phải đi một mình")
    if co.tu_tep and co.chi_chinh_chu:
        p.error("--tu-tep không đi cùng --chi-chinh-chu")
    return co


def mo_tung_may(cac_khuon):
    """Mở lần lượt, đưa ra (tên gọi, khuôn, tool, lý do thiếu)."""
    thieu = sorted({con["command"] for _, con in cac_khuon if not shutil.which(con["command"])})
    if thieu:
        raise SystemExit(f"Máy này chưa cài {' và '.join(thieu)}, nên không kiểm được. Cài xong rồi chạy lại.")
    kho_goi = thu_muc_tam("soi-goi-") if cac_khuon else None
    for ai, con in cac_khuon:
        yield ai, con, *mo_va_hoi(con, kho_goi, so_giay())


def liet_ke(cac_khuon, tep):
    # Ghi lại sau từng máy chủ. Nếu CI cắt ngang thì phần đã hỏi vẫn còn, phần chưa hỏi được nói rõ.
    kq = {ai: {"tools": [], "thieu": "bước liệt kê bị dừng trước khi tới máy chủ này"} for ai, _ in cac_khuon}
    _luu_danh_sach(tep, kq)
    for ai, _, ds, thieu in mo_tung_may(cac_khuon):
        kq[ai] = {"tools": [{"name": t.ten, "inputSchema": t.schema[0]} for t in ds], "thieu": thieu}
        _luu_danh_sach(tep, kq)
        noi(f"{ai}: thấy {len(ds)} tool, chưa xếp hạng" + (f". {gon(thieu, 900)}" if thieu else ""))


def _luu_danh_sach(tep, kq):
    nhap = Path(f"{tep}.dang-ghi")
    nhap.write_text(json.dumps(kq), encoding="utf-8")
    os.replace(nhap, tep)  # bị cắt đúng lúc đang ghi thì tệp cũ vẫn nguyên


def doc_danh_sach(tep):
    """{tên gọi: ([Tool], lý do thiếu)}. Tệp này viết trên máy từng chạy mã lạ, nên không tin dạng của nó."""
    try:
        return {ai: ([Tool(str(t["name"]), None, (t.get("inputSchema"),)) for t in x["tools"]],
                     None if x["thieu"] is None else str(x["thieu"]) or "không rõ lý do")
                for ai, x in chinh_chu.doc(tep).items()}
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError) as e:
        raise SystemExit(f"Không dùng được danh sách tool ở {gon(tep)}: {gon(e)}") from None


def soi_may_chu(so, trong_tai, cac_khuon, tep_san):
    if not tep_san:
        for may in mo_tung_may(cac_khuon):
            phan_xet(so, trong_tai, *may)
        return
    co_san = doc_danh_sach(tep_san)
    for ai, con in cac_khuon:
        if ai in co_san:
            phan_xet(so, trong_tai, ai, con, *co_san[ai])
        else:
            so.bo_do(ai, "không có trong danh sách", do=["bước liệt kê đã bỏ sót máy chủ này"])


def main():
    for ong in (sys.stdout, sys.stderr):
        if hasattr(ong, "reconfigure"):
            ong.reconfigure(encoding="utf-8", errors="replace")
    co = doc_co()
    so = So()
    if co.chi_liet_ke:
        liet_ke(tim_khuon(so), co.chi_liet_ke)
        return 1 if so.do else 0

    trong_tai = TrongTai(os.environ.get("NAOTA_OS_DIR") or KHO.parent / "naota")
    if not co.chi_chinh_chu:
        soi_may_chu(so, trong_tai, tim_khuon(so), co.tu_tep)
    for tep in chinh_chu.cac_tep():
        try:
            soi_chinh_hang(so, trong_tai, tep, so_giay(), co.ghi_da_soat)
        except Exception as e:
            so.ghi_hong |= co.ghi_da_soat
            so.bo_do(tep.name, "lỗi bất ngờ", do=[f"{type(e).__name__}: {e}"])
    return so.tong_ket()


if __name__ == "__main__":
    sys.exit(main())

"""Phần dùng chung của các test naota.founder.

Công cụ được test do Jake Schincariol viết (founder-skill, giấy phép MIT). Xem GHI-CONG.md.
Mỗi lần chạy công cụ đều có một "người gác" đứng trong cùng tiến trình: hễ công cụ mở kết nối mạng
hay gọi chương trình khác là dừng ngay với mã thoát riêng. Nhờ vậy lời hứa "không gọi mạng, không gọi
chương trình khác" được kiểm trên mọi lệnh mà test đã chạy, không chỉ trên một lệnh mẫu.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

for _luong in (sys.stdout, sys.stderr):
    _luong.reconfigure(encoding="utf-8", errors="replace")   # máy Windows in được chữ có dấu

GOC_KHO = Path(__file__).resolve().parents[2]
SKILLS = GOC_KHO / "packs" / "naota.founder" / "skills"
MA_VI_PHAM = 97

# Chạy trong tiến trình của công cụ, trước khi công cụ bắt đầu.
_GAC = r"""
import runpy, sys
CAM = ("socket.connect", "socket.bind", "socket.getaddrinfo", "socket.gethostbyname", "urllib.Request",
       "subprocess.Popen", "os.system", "os.exec", "os.spawn", "os.posix_spawn", "os.startfile", "webbrowser.open")
def gac(su_kien, _):
    if su_kien in CAM:
        sys.stderr.write("VI-PHAM " + su_kien + "\n")
        sys.stderr.flush()
        import os
        os._exit(%d)
sys.addaudithook(gac)
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
""" % MA_VI_PHAM


class KetQua:
    def __init__(self, ma, ra, loi):
        self.ma, self.ra, self.loi = ma, ra, loi

    def json(self):
        return json.loads(self.ra)


class Bang:
    """Đếm đạt, trượt, và nhớ mọi vi phạm của người gác."""

    def __init__(self, ten):
        self.ten, self.dat, self.truot, self.vi_pham = ten, 0, [], []

    def kiem(self, mo_ta, dung, chi_tiet=""):
        if dung:
            self.dat += 1
        else:
            self.truot.append(mo_ta)
            print(f"TRƯỢT {mo_ta}" + (f"\n      {str(chi_tiet)[:700]}" if chi_tiet != "" else ""))

    def chay(self, cong_cu, *doi_so, vao=None, o=None):
        """Chạy một công cụ của gói như AI sẽ chạy: python <tệp> <đối số>."""
        tep = SKILLS / cong_cu
        moi_truong = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
        r = subprocess.run([sys.executable, "-c", _GAC, str(tep), *map(str, doi_so)], input=vao, cwd=o,
                           env=moi_truong, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        if r.returncode == MA_VI_PHAM or "VI-PHAM" in r.stderr:
            self.vi_pham.append(f"{cong_cu} {' '.join(map(str, doi_so))}: {r.stderr.strip()[-200:]}")
        return KetQua(r.returncode, r.stdout, r.stderr)

    def xong(self):
        self.kiem("không lệnh nào mở mạng hay gọi chương trình khác", not self.vi_pham, self.vi_pham)
        print(f"{self.ten}: đạt {self.dat}, trượt {len(self.truot)}")
        sys.exit(1 if self.truot else 0)


def gan(a, b, sai_so=0.011):
    return isinstance(a, (int, float)) and not isinstance(a, bool) and abs(a - b) <= sai_so


def ghi_json(tep, du_lieu):
    Path(tep).parent.mkdir(parents=True, exist_ok=True)
    Path(tep).write_text(json.dumps(du_lieu, ensure_ascii=False, indent=1), encoding="utf-8")
    return tep


def quan_tra(**doi):
    """Đề bài mẫu: một quán trà nhỏ. Mọi đáp số trong test tính tay được từ mấy con số này.

    Giá 32, phí của một ly 9 + 7 = 16, nên mỗi ly để lại 16 (một nửa giá).
    Phí cố định 4000 một tháng, bán 25 ngày: hoà vốn ở 250 ly một tháng, tức 10 ly một ngày.
    Kế hoạch 20 ly một ngày: 500 ly, thu 16000, lãi 4000 một tháng (25% doanh thu).
    Vốn mở quán 9000: cuối tháng 1 còn âm 5000, tháng 2 âm 1000, tháng 3 dương 3000.
    """
    de = {
        "business": "Quán trà đầu ngõ",
        "unit": "ly",
        "price": 32,
        "variable": [{"label": "trà và sữa", "cost": 9}, {"label": "ly và ống hút", "cost": 7}],
        "fixed_monthly": [{"label": "thuê chỗ", "cost": 2500}, {"label": "lương", "cost": 1500}],
        "startup": [{"label": "quầy và máy", "cost": 9000}],
        "days_per_month": 25,
        "capacity_per_day": 40,
        "plan_per_day": 20,
    }
    de.update(doi)
    return {k: v for k, v in de.items() if v is not None}


def ho_so_khach():
    """Hồ sơ khách của quán trà: hai nhóm theo tỉ lệ 2 và 7."""
    return {
        "business": "Quán trà đầu ngõ",
        "target": "người làm văn phòng quanh ngõ",
        "segments": [
            {"name": "nhân viên văn phòng", "share": 7, "income": [24000, 36000]},
            {"name": "chủ tiệm gần đó", "share": 2, "income": [40000, 60000]},
        ],
        "behaviours": [{"name": "mua trên đường đi làm"}, {"name": "đặt qua điện thoại"}],
        "objections": ["sợ ngọt quá", "ngại chờ lâu"],
    }


def cau_tra_loi(ma, mua, ly_do="need", gia=(15, 25, 38, 50), **them):
    """Một câu trả lời đúng mẫu mà đề bài của panel.py yêu cầu."""
    return {
        "id": ma, "buys": mua, "purchases_first_month": 4 if mua else 0, "reason_code": ly_do,
        "reason": "tôi tự nói bằng lời của mình", "objection": "chưa biết vị thế nào", "would_change_my_mind": "",
        "price_too_cheap": gia[0], "price_cheap": gia[1], "price_expensive": gia[2], "price_too_expensive": gia[3],
        **them,
    }

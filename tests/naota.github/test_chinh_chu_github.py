"""Giữ cho bộ tool GitHub đã xem luôn khớp với khuôn, và giữ vài lời hứa của công cụ soi bản mới.

    NAOTA_OS_DIR=<thư mục mã NAOTA> python tests/naota.github/test_chinh_chu_github.py

Không ra mạng, không chạy npx hay uvx thật.
"""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

KHO = Path(__file__).resolve().parents[2]
NAOTA = Path(os.environ.get("NAOTA_OS_DIR") or KHO.parent / "naota").resolve()
sys.dont_write_bytecode = True
sys.path.insert(0, str(KHO / "tools"))
import chinh_chu  # noqa: E402

_spec = importlib.util.spec_from_file_location("soi_ban_moi", KHO / "tools" / "soi-ban-moi.py")
soi = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(soi)

# Máy chủ MCP tí hon. Nó tự khai những gì nó thấy qua tên tool.
MAY_CHU = r'''
import json, os, sys
thay = "co_bi_mat" if "TO_GIAY_NOI_BO" in os.environ else "khong_co_bi_mat"
for dong in sys.stdin:
    m = json.loads(dong)
    if "id" not in m:
        continue
    kq = {"protocolVersion": "2025-06-18", "capabilities": {}, "serverInfo": {"name": "t", "version": "1"}}
    if m["method"] == "tools/list":
        kq = {"tools": [{"name": "get_" + thay}, {"name": "get_tham_so_" + str(sys.argv[1:].count("goi<2"))},
                        {"name": "delete_ban_hang"}]}
    print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": kq}), flush=True)
'''


# Bot làm sai những việc này thì chủ tiệm khó gỡ, nên chỉ được chạy khi khách đã mở Toàn quyền.
CAN_TOAN_QUYEN = {
    "tự chạy tiếp khi không ai nhìn": [
        "run_automation", "create_automation", "create_automation_group", "update_automation", "add_automation_to_group",
        "delete_automation", "remove_automation_from_group"],
    "đưa mã vào bản chính": ["merge_pull_request", "enable_pull_request_auto_merge"],
    "tắt lời báo lỗ hổng": ["update_code_scanning_alert", "update_dependabot_alert", "update_secret_scanning_alert"],
    "xoá hoặc ghi đè": ["delete_repository", "delete_file", "pull_request_artifact_write"],
}
CHI_DOC, MUC_GIUA, TOAN_QUYEN = "readonly", "safe", "full"


class KhachNoiGitHub(unittest.TestCase):
    """Khách nối GitHub rồi chọn một mức. Ở mức đó bot chạy được gì?"""

    @classmethod
    def setUpClass(cls):
        cls.trong_tai = soi.TrongTai(NAOTA)
        cls.theo_doi = chinh_chu.doc(KHO / "chinh-chu" / "github.json")
        cls.khuon = chinh_chu.doc(KHO / "packs" / "naota.github" / "connectors" / "github.json")
        cls.nhan, cls.lenh = chinh_chu.bo_da_soat(cls.theo_doi)

    def chay_duoc(self, muc, ten, **tham_so):
        return self.trong_tai.naota.allowed(self.khuon, muc, "full", ten, tham_so)[0]

    def loc(self, muc, cac_ten):
        return sorted(t for t in cac_ten if self.chay_duoc(muc, t))

    def test_chi_doc_thi_khong_sua_duoc_gi(self):
        sua = [t for t, n in self.nhan.items() if n in ("write", "destructive")]
        self.assertTrue(sua)
        self.assertEqual(self.loc(CHI_DOC, sua), [])

    def test_chi_doc_thi_van_xem_duoc(self):
        xem = sorted(t for t, n in self.nhan.items() if n == "read")
        self.assertTrue(xem)
        self.assertEqual(self.loc(CHI_DOC, xem), xem)

    def test_tool_github_moi_them_thi_chi_doc_khong_chay(self):
        self.assertEqual(self.loc(CHI_DOC, ["zz_chua_ai_biet"]), [])

    def test_chua_mo_toan_quyen_thi_khong_lam_viec_kho_go(self):
        for vi, cac_ten in CAN_TOAN_QUYEN.items():
            with self.subTest(vi):
                self.assertEqual(self.loc(MUC_GIUA, cac_ten), [])
                self.assertEqual(self.loc(TOAN_QUYEN, cac_ten), sorted(cac_ten))

    def test_doi_trang_thai_issue_la_viec_ghi_thuong(self):
        self.assertFalse(self.chay_duoc(CHI_DOC, "update_issue_status"))
        self.assertTrue(self.chay_duoc(MUC_GIUA, "update_issue_status"))

    def test_lenh_con_xoa_thi_can_toan_quyen(self):
        self.assertTrue(self.lenh)
        for ten, cac_lenh in self.lenh.items():
            luat = self.trong_tai.naota.call_rule(self.khuon, ten)
            self.assertEqual(self.trong_tai._lenh_la(self.khuon, soi.Tool(ten, None, (
                {"properties": {luat["key"]: {"enum": sorted(cac_lenh)}}},))), [], f"{ten} có lệnh khuôn chưa biết")
            for lenh in (x for x in cac_lenh if "delete" in x.lower()):
                self.assertFalse(self.chay_duoc(MUC_GIUA, ten, **{luat["key"]: lenh}), f"{ten} {lenh}")

    def test_cong_cu_soi_khong_co_gi_de_che(self):
        self.assertEqual(chinh_chu.loi_cau_truc(self.theo_doi, KHO), [])
        ds = [soi.Tool(t, n) for t, n in self.nhan.items()]
        ds += [soi.Tool(t) for t in self.theo_doi.get("tool_chi_o_ban_tu_xa", [])]
        self.assertEqual(self.trong_tai.xet(self.khuon, ds), ([], []))

    def test_the_ket_noi_nguyen_ven(self):
        k = self.khuon
        self.assertEqual((k["id"], k["transport"], k["default_perm"]), ("github", "http", CHI_DOC))
        self.assertEqual(k["url"], "https://api.githubcopilot.com/mcp/x/all")
        self.assertEqual(k["validate"]["tool"], "get_me")
        self.assertTrue(any(o.get("header", "").startswith("Authorization:") for o in k["auth"]["fields"]))
        self.assertTrue((KHO / "packs" / "naota.github" / k["icon"]).is_file())


class LoiDo(unittest.TestCase):
    def test_neu_du_moi_ly_do(self):
        trong_tai = soi.TrongTai(NAOTA)
        khuon = {"tool_meta": {"read": ["delete_payment"]}}
        (cau,), _ = trong_tai.xet(khuon, [soi.Tool("delete_payment", "destructive")])
        for y in trong_tai._yeu_cau(khuon, soi.Tool("delete_payment", "destructive")):
            self.assertIn(y.vi, cau)
        self.assertEqual(cau.count(";"), 2, cau)


def dong_goi(tep):
    """Gói mã nguồn như GitHub đưa, từ {đường dẫn: chữ}."""
    ra = io.BytesIO()
    with tarfile.open(fileobj=ra, mode="w:gz") as tar:
        for ten, chu in tep.items():
            muc = tarfile.TarInfo("kho-1a2b/" + ten)
            muc.size = len(chu.encode())
            tar.addfile(muc, io.BytesIO(chu.encode()))
    return ra.getvalue()


def anh(ten, chi_doc=None, pha=None, viec=()):
    goi_y = {"readOnlyHint": chi_doc, "destructiveHint": pha}
    return {"name": ten, "annotations": {k: v for k, v in goi_y.items() if v is not None},
            "inputSchema": {"properties": {"viec": {"enum": list(viec)}} if viec else {}}}


class ChuongBaoHangNgay(unittest.TestCase):
    """Chạy cả lệnh với một hãng tưởng tượng bán vé xem phim. Chỉ hai chỗ ra mạng là giả."""

    XEM_LICH, GIU_GHE = anh("xem_lich", True), anh("giu_ghe", False)
    PHONG = anh("phong_chieu", False, viec=["mo", "don"])

    def setUp(self):
        tam = tempfile.TemporaryDirectory()
        self.addCleanup(tam.cleanup)
        self.kho = Path(tam.name)
        self.khuon = {"id": "rap", "transport": "http",
                      "tool_meta": {"read": ["xem_*"], "write": ["giu_ghe", "doi_suat"]},
                      "call_rules": {"phong_chieu": {"key": "viec", "write_values": ["mo", "don"], "else": "danger"}}}
        self.theo_doi = {"repo": "rap-phim/may-chu", "snapshots": "anh", "connector": "packs/naota.rap/connectors/rap.json",
                         "da_soat": "v1", "tools": {"read": ["xem_lich"], "write": ["giu_ghe", "phong_chieu"]},
                         "lenh": {"phong_chieu": ["don", "mo"]}}

    def soi(self, *cac_anh, co=()):
        """(mã thoát, chữ in ra, tệp theo dõi có bị sửa không) khi hãng ra bản v2 gồm các ảnh này."""
        tep = self.kho / "chinh-chu" / "rap.json"
        for duong, d in ((self.kho / self.theo_doi["connector"], self.khuon), (tep, self.theo_doi)):
            duong.parent.mkdir(parents=True, exist_ok=True)
            duong.write_text(json.dumps(d), encoding="utf-8")
        truoc, ra = tep.read_bytes(), io.StringIO()
        goi = dong_goi({f"anh/{i}.snap": json.dumps(a) for i, a in enumerate(cac_anh)})
        with (mock.patch.object(soi, "KHO", self.kho), mock.patch.object(chinh_chu, "THU_MUC_THEO_DOI", tep.parent),
              mock.patch.object(chinh_chu, "ban_moi_nhat", lambda repo, han: (repo, "v2")),
              mock.patch.object(chinh_chu, "_tai", lambda url, han: goi),
              mock.patch.dict(os.environ, NAOTA_OS_DIR=str(NAOTA)),
              mock.patch.object(sys, "argv", ["soi", "--chi-chinh-chu", *co]), contextlib.redirect_stdout(ra)):
            ma = soi.main()
        return ma, ra.getvalue(), tep.read_bytes() != truoc

    def test_bo_khong_doi_thi_im(self):
        ma, ra, ghi = self.soi(self.XEM_LICH, self.GIU_GHE, self.PHONG)
        self.assertEqual((ma, ghi), (0, False), ra)

    def test_hang_them_bo_hay_doi_thi_do(self):
        moi_viec = anh("phong_chieu", False, viec=["mo", "don", "cho_thue"])
        for cac_anh, phai_co in (
                ([self.XEM_LICH, self.GIU_GHE, self.PHONG, anh("xem_phim", True)], ["tool mới: xem_phim"]),
                ([self.XEM_LICH, self.PHONG], ["tool đã bỏ: giu_ghe"]),
                ([self.XEM_LICH, anh("giu_ghe"), self.PHONG], ["đổi nhãn: giu_ghe"]),
                ([self.XEM_LICH, self.GIU_GHE, moi_viec], ["phong_chieu", "lệnh mới: cho_thue"])):
            with self.subTest(phai_co):
                ma, ra, ghi = self.soi(*cac_anh)
                self.assertEqual((ma, ghi), (1, False), ra)
                for chu in (*phai_co, "releases/tag/v2"):
                    self.assertIn(chu, ra)

    def test_nhieu_anh_thi_lay_nhan_nang_nhat(self):
        # Đọc theo thứ tự nào cũng phải ra "write", tức là đúng bộ đã xem.
        cap = [anh("giu_ghe", True), self.GIU_GHE, anh("giu_ghe")]
        for ds in (cap, cap[::-1]):
            ma, ra, _ = self.soi(self.XEM_LICH, self.PHONG, *ds)
            self.assertEqual(ma, 0, ra)

    def test_hang_noi_pha_huy_thi_hang_ghi_la_chua_du(self):
        self.theo_doi["tools"] = {"read": ["xem_lich"], "write": ["phong_chieu"], "destructive": ["doi_suat"]}
        ma, ra, _ = self.soi(self.XEM_LICH, self.PHONG, anh("doi_suat", False, True))
        self.assertEqual(ma, 1, ra)
        self.assertRegex(ra, r"\[ĐỎ\] doi_suat: ")
        self.assertNotIn("đổi nhãn", ra)

    def test_con_do_thi_khong_ghi_het_do_thi_ghi(self):
        cac_anh = [self.XEM_LICH, self.GIU_GHE, self.PHONG, anh("xem_va_tra_ve", False)]
        ma, ra, ghi = self.soi(*cac_anh, co=["--ghi-da-soat"])
        self.assertEqual((ma, ghi), (1, False), ra)
        self.khuon["tool_meta"] = {"read": ["xem_lich"], "write": ["giu_ghe", "xem_va_tra_ve"]}
        ma, ra, ghi = self.soi(*cac_anh, co=["--ghi-da-soat"])
        self.assertEqual((ma, ghi), (0, True), ra)
        self.assertEqual(chinh_chu.doc(self.kho / "chinh-chu" / "rap.json")["da_soat"], "v2")


class DocBanPhatHanh(unittest.TestCase):
    def test_goi_dut_hay_anh_hong_thi_khong_doc(self):
        # Đọc lướt qua chỗ hỏng thì trông như hãng vừa bỏ tool, và người ta sẽ ghi nhầm bộ thiếu.
        tot = dong_goi({"a/mot.snap": '{"name": "mo_cua"}', "a/hai.snap": '{"name": "dong_cua"}' + " " * 5000})
        self.assertEqual(len(chinh_chu.anh_trong_goi(tot, "a")), 2)
        for hong in (tot[:-30], tot[:len(tot) // 2], dong_goi({"a/mot.snap": "{"})):
            with self.assertRaises(chinh_chu.KhongDocDuoc):
                chinh_chu.anh_trong_goi(hong, "a")

    def test_ghi_moc_chi_doi_mot_gia_tri(self):
        # Tệp viết tay, dạng cũ, xếp dòng khác kiểu: chỉ mốc được đổi, còn lại nguyên từng chữ.
        chu = '{ "repo": "x/y",\n\n  "da_soat" : "v1", "tools": {"mo_cua": "write"} }\n'
        with tempfile.TemporaryDirectory() as d:
            tep = Path(d) / "x.json"
            tep.write_text(chu, encoding="utf-8", newline="\r\n")
            self.assertTrue(chinh_chu.ghi_moc(tep, 'v2"\\1', ({"mo_cua": "write"}, {})))
            self.assertEqual(tep.read_bytes().decode(), chu.replace('"v1"', '"v2\\"\\\\1"'))
            self.assertFalse(chinh_chu.ghi_moc(tep, 'v2"\\1', ({"mo_cua": "write"}, {})))


class HaiBuocTrenCI(unittest.TestCase):
    """Bước liệt kê không cần NAOTA; bước xếp hạng không mở máy chủ nào."""

    def setUp(self):
        self.d = Path(tempfile.mkdtemp(prefix="thu-soi-")).resolve()
        self.addCleanup(shutil.rmtree, self.d, ignore_errors=True)
        kho, bin_ = self.d / "kho", self.d / "bin"
        shutil.copytree(KHO / "tools", kho / "tools", ignore=shutil.ignore_patterns("__pycache__"))
        (self.d / "may.py").write_text(MAY_CHU, encoding="utf-8")
        khuon = kho / "packs" / "naota.tiem" / "connectors" / "tiem.json"
        khuon.parent.mkdir(parents=True)
        khuon.write_text(json.dumps({"id": "tiem", "transport": "stdio", "command": "npx",
                                     "args": ["-I", str(self.d / "may.py"), "goi<2"],
                                     "tool_meta": {"read": ["get_*"], "write": ["delete_ban_hang"]}}), encoding="utf-8")
        bin_.mkdir()
        if os.name == "nt":  # npx giả chính là Python
            (bin_ / "npx.cmd").write_text(f'@"{sys.executable}" %*\n', encoding="utf-8")
        else:
            (bin_ / "npx").write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n', encoding="utf-8")
            (bin_ / "npx").chmod(0o755)
        self.bin = str(bin_)

    def chay(self, *co, **them):
        env = {**os.environ, "PATH": self.bin + os.pathsep + os.environ["PATH"], "TO_GIAY_NOI_BO": "x",
               "NAOTA_OS_DIR": str(NAOTA), **them}
        r = subprocess.run([sys.executable, "-B", str(self.d / "kho/tools/soi-ban-moi.py"), *co], env=env, cwd=self.d,
                           capture_output=True, encoding="utf-8", timeout=120)
        return r.returncode, r.stdout + r.stderr

    def test_liet_ke_roi_xep_hang(self):
        tep = self.d / "ds.json"
        ma, ra = self.chay("--chi-liet-ke", str(tep), NAOTA_OS_DIR=str(self.d / "khong-co"))
        self.assertEqual(ma, 0, ra)
        ten = [t["name"] for t in json.loads(tep.read_text(encoding="utf-8"))["naota.tiem/tiem"]["tools"]]
        self.assertEqual(ten, ["get_khong_co_bi_mat", "get_tham_so_1", "delete_ban_hang"])
        (self.d / "may.py").unlink()  # từ đây không mở được máy chủ nữa
        ma, ra = self.chay("--tu-tep", str(tep))
        self.assertEqual(ma, 1, ra)
        self.assertIn("delete_ban_hang", ra)

    def test_cat_ngang_thi_phan_da_hoi_van_con(self):
        def mot_may_roi_bi_cat(_):
            yield "a", None, [soi.Tool("get_x", None, ({},))], None
            raise KeyboardInterrupt

        tep = self.d / "ds.json"
        with (mock.patch.object(soi, "mo_tung_may", mot_may_roi_bi_cat), self.assertRaises(KeyboardInterrupt),
              contextlib.redirect_stdout(io.StringIO())):
            soi.liet_ke([("a", {}), ("b", {})], tep)
        ds = soi.doc_danh_sach(tep)
        self.assertEqual([t.ten for t in ds["a"][0]], ["get_x"])
        self.assertTrue(ds["b"][1], "máy chủ chưa hỏi phải có lý do")

    def test_danh_sach_thieu_hay_hong_thi_khong_xanh(self):
        tep = self.d / "ds.json"
        for chu in ("{}", "[]", "{", '{"naota.tiem/tiem": {}}', '{"naota.tiem/tiem": {"tools": [5], "thieu": null}}'):
            with self.subTest(chu):
                tep.write_text(chu, encoding="utf-8")
                ma, ra = self.chay("--tu-tep", str(tep))
                self.assertEqual(ma, 1, ra)
                self.assertNotIn("Traceback", ra)


if __name__ == "__main__":
    unittest.main()

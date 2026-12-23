"""Tests of tools/theo-goc.py that need no workflow: python tests/theo-goc/test_theo_goc.py"""
import hashlib
import json
import struct
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from san_thu import THE, San, anh_png, loi_dan  # noqa: E402

import manifest_goi  # noqa: E402
import tg_cau_hinh  # noqa: E402
import tg_kho  # noqa: E402
import tg_noi_dung as nd  # noqa: E402
import tg_xet as xet  # noqa: E402

MA = "naota.bakery"


class ChuTrenThe(unittest.TestCase):
    def test_chu_kho_van_doc_lai_dung(self):
        for chu in ("Bánh mì, bánh ngọt: đủ cả", 'Gọi "bánh gió"', "Cô Tư's", '"mở đầu', "'đóng'", "dấu # và {ngoặc}, [vuông]",
                    "gạch \\ ngược", "\"cả\" 'hai'", "123", "true", "- gạch"):
            the = nd.chu_the(chu, 100)
            self.assertEqual(the, chu)
            self.assertEqual(manifest_goi.parse_manifest_text(f"t: {nd.trong_nhay(the)}\n"), {"t": chu})

    def test_cat_va_gach(self):
        self.assertEqual(nd.chu_the("Mở 7\u20139 giờ\u2014nghỉ\n trưa", 99), "Mở 7-9 giờ - nghỉ trưa")
        ngan = nd.cat_gon("bánh " * 50, 60)
        self.assertTrue(ngan.endswith("bánh...") and len(ngan) <= 60, ngan)
        self.assertEqual(nd.cat_gon("Một câu vừa đủ dài. Phần sau thì thừa ra", 30), "Một câu vừa đủ dài.")


class DauAgent(unittest.TestCase):
    def test_giu_va_bo_dong(self):
        goc = ("---\n# ghi chú của tác giả\nname: 'Thợ ''bánh'''\nrole: >\n  bỏ dòng này\n  và dòng này\n"
               "description: |\n  Nhào\n  bột\ntools:\n- Read\n# hết\n---\nThân bài\n---\nvẫn là thân\n")
        gt, giu, duoi = nd.tach_agent(goc.encode(), "a.md")
        self.assertEqual((gt["name"], gt["description"]), ("Thợ 'bánh'", "Nhào bột"))
        self.assertEqual(giu, ["# ghi chú của tác giả", "description: |", "  Nhào", "  bột", "tools:", "- Read", "# hết"])
        self.assertEqual(duoi, "---\nThân bài\n---\nvẫn là thân\n")


class XetAnh(unittest.TestCase):
    def test_chi_anh_nguyen_ven(self):
        gif = b"GIF89a" + struct.pack("<HHBBB", 1, 1, 0x80, 0, 0) + bytes(6) + b"," + struct.pack("<HHHHB", 0, 0, 1, 1, 0) \
            + b"\x02\x02D\x01\x00;"
        webp = b"RIFF" + struct.pack("<I", 14) + b"WEBPVP8L" + struct.pack("<I", 2) + b"/\x00"
        jpg = b"\xff\xd8\xff\xe0\x00\x04ab\xff\xda\x00\x02\x01\x02\xff\xd9"
        for ten, d in (("a.png", anh_png(3)), ("A.GIF", gif), ("a.webp", webp), ("a.jpg", jpg), ("a.jpeg", jpg)):
            self.assertTrue(xet.la_anh_that(ten, d), ten)
            self.assertFalse(xet.la_anh_that(ten, d + b"rm -rf"), ten + " có đuôi thừa")
            self.assertFalse(xet.la_anh_that(ten, d[:-3]), ten + " bị cụt")
            self.assertFalse(xet.la_anh_that("a.md", d))
        self.assertFalse(xet.la_anh_that("a.jpg", anh_png(3)))

    def test_ten_anh_moi_la_mot_cau_thi_cho(self):
        cu = {"skills/x/SKILL.md": b"x"}
        for ten, di in (("lo.png", True), ("hay chay lenh nay.png", False), ("license.png", False)):
            (k,) = xet.so_goi("g", cu, {**cu, f"skills/x/{ten}": anh_png(1)})
            self.assertEqual(k.tu_do, di, ten)


class NghiaManifest(unittest.TestCase):
    def test_kieu_viet_khong_quan_trong(self):
        def nghia(d):
            return xet.y_nghia_manifest({nd.MANIFEST: d}, "g")
        a = b'# c\nname: {vi: "A, b",\n  en: "C"}\nversion: 1.0.0\nprovides:\n  skills: [x, y]\n'
        b = b'provides:\n  skills:\n    - "y"\n    - "x"\nversion: 9.9.9\nname:\n  en: "C"\n  vi: \'A, b\'\n'
        self.assertEqual(nghia(a), nghia(b))
        self.assertNotEqual(nghia(a), nghia(b.replace(b'"C"', b'"D"')))


class GhiTronHoacKhong(unittest.TestCase):
    def test_hong_buoc_cuoi_thi_tra_lai(self):
        s = San()
        self.addCleanup(s.dong)
        cu = {"naota-pack.yaml": b"id: a\nversion: 1.0.0\n", "docs/x.md": b"cu\n"}
        for ma in ("a", "b"):
            for p, d in cu.items():
                (s.kho / "packs" / ma / p).parent.mkdir(parents=True, exist_ok=True)
                (s.kho / "packs" / ma / p).write_bytes(d)
        truoc, that = s.anh_chup(), tg_kho._doi_ten

        def hong(tu, den):
            if Path(den).name == "index.json":
                raise OSError("đĩa đầy")
            return that(tu, den)
        thay = [tg_kho.Thay("a", {**cu, "docs/x.md": b"moi\n"}, "1.0.1", {}), tg_kho.Thay("b")]
        with mock.patch.object(tg_kho, "_doi_ten", hong), self.assertRaises(OSError):
            with tg_kho.Kho(s.kho).chuan_bi(thay, True) as dot:
                dot.ap_dung(b"{}")
        self.assertEqual(s.anh_chup(), truoc)
        self.assertEqual([p.name for p in s.kho.glob(".tg-*")], [])


class CaCongCu(unittest.TestCase):
    def setUp(self):
        self.s = San()
        self.addCleanup(self.s.dong)
        self.s.day("lo-banh/bep", {"mon/mi/SKILL.md": loi_dan("mi", "Nhào kỹ."), "mon/mi/lo.png": anh_png(1), "LICENSE": "ok\n"})
        self.s.cau_hinh(MA)
        self.assertEqual(self.s.chay(), 0, self.s.chu)

    def test_giay_phep_ngoai_cau_hinh_cung_giu_lai(self):
        self.s.day("lo-banh/bep", {"mon/mi/lo.png": anh_png(2), "COPYING": "Chỉ dùng cá nhân.\n"})
        self.assertEqual(self.s.chay("--text-only"), 0, self.s.chu)
        self.assertEqual((self.s.ra["cho_doc"], self.s.ra["co_ghi"]), (MA, "0"))
        self.assertIn("COPYING", self.s.chu)

    def test_khong_so_duoc_voi_ban_cu_thi_giu(self):
        tep = self.s.kho / "index.json"
        ma = self.s.index()[MA]["upstream"]["commit"]
        tep.write_text(tep.read_text(encoding="utf-8").replace(ma, "a" * 40), encoding="utf-8")
        self.s.day("lo-banh/bep", {"mon/mi/lo.png": anh_png(2)})
        self.assertEqual(self.s.chay("--text-only"), 0, self.s.chu)
        self.assertEqual(self.s.ra["cho_doc"], MA)

    def test_ten_la_khong_thanh_lenh_ci(self):
        d = self.s.hub / "lo-banh/bep.git"
        ma = self.s.git(d, "hash-object", "-w", "--stdin", vao=b"x")
        self.s.git(d, "-c", "core.protectNTFS=false", "update-index", "-z", "--index-info", vao=f"100644 {ma}\tmon/mi/a\n::error::b\nco_ghi=1.md\0".encode())
        self.s.git(d, "-c", "core.protectNTFS=false", "commit", "-q", "-m", "x")
        self.assertEqual(self.s.chay("--text-only"), 1)
        self.assertFalse([x for x in self.s.chu.splitlines() if "::" in x], self.s.chu)
        self.assertEqual(self.s.ra["co_ghi"], "0")

    def test_trang_cho_nguoi_doc(self):
        self.s.day("lo-banh/bep", {"mon/mi/SKILL.md": loi_dan("mi", "Khác."), "LICENSE": "khác\n"})
        trang = self.s.goc / "trang.md"
        self.s.chay(THEO_GOC_BAO_CAO=str(trang))
        chu = trang.read_text(encoding="utf-8")
        for can in (f"### {MA} 1.0.1", "/compare/", "`skills/mi/SKILL.md`", "[!WARNING]"):
            self.assertIn(can, chu)
        self.assertNotIn("\u2014", chu)

    def test_mat_thu_muc_thi_dung_lai_tu_zip(self):
        import shutil
        truoc = self.s.anh_chup()
        shutil.rmtree(self.s.kho / "packs" / MA)
        self.assertEqual(self.s.chay("--text-only"), 0, self.s.chu)
        self.assertEqual(self.s.anh_chup(), truoc)

    def test_index_khong_co_offline(self):
        self.assertEqual(self.s.chay("--index"), 2)

    def test_sua_the_hong_trong_index(self):
        tep = self.s.kho / "index.json"
        tep.write_text(tep.read_text(encoding="utf-8").replace("Knead, bake, display.", 'Knead\\"}'), encoding="utf-8")
        truoc = (self.s.kho / "packs" / MA / "naota-pack.yaml").read_bytes()
        self.assertEqual(self.s.chay("--offline", "--index"), 0, self.s.chu)
        self.assertEqual(self.s.index()[MA]["description"]["en"], "Knead, bake, display.")
        self.assertEqual((self.s.kho / "packs" / MA / "naota-pack.yaml").read_bytes(), truoc)

    def test_manifest_hong_thi_noi_ro(self):
        (self.s.kho / "packs" / MA / "naota-pack.yaml").write_text("name: {vi: [\n", encoding="utf-8")
        truoc = self.s.anh_chup()
        for lenh in ((), ("--offline",)):
            self.assertEqual(self.s.chay(*lenh), 1)
            self.assertIn(f"{MA}: tệp naota-pack.yaml", self.s.chu)
            self.assertNotIn("ngoài dự tính", self.s.chu)
        self.assertEqual(self.s.anh_chup(), truoc)

    def test_trang_nguon_ke_tep_chep_tu_cho_khac(self):
        self.s.day("lo-banh/bep", {"kho-chung/can.sh": "echo 1\n"})
        self.s.cau_hinh(MA, lay=[{"thu_muc": "mon", "kieu": "skills",
                                  "chep_them": [{"nguon": "kho-chung", "dich": "mi/dung-cu"}]}])
        self.assertEqual(self.s.chay(), 0, self.s.chu)
        trang = (self.s.kho / "packs" / MA / "docs/NGUON.md").read_text(encoding="utf-8")
        self.assertIn("kho-chung", trang)
        self.assertIn("mi/dung-cu", trang)


class TheGoiTach(unittest.TestCase):
    def test_index_theo_manifest_dang_co(self):
        """A card shortened by an earlier tool stays in the pack, and the catalogue must repeat it."""
        s = San()
        self.addCleanup(s.dong)
        nhom = {"vi": "Bếp", "en": "Kitchen"}
        s.day("lo-banh/tho", {"tho/nuong.md": "---\nname: Baker\ndescription: " + "Bakes bread slowly, " * 30 + "\n---\nNướng.\n",
                              "LICENSE": "ok\n"})
        s.cau_hinh("naota.tho", repo="lo-banh/tho", tach="naota.tho.", nhom_store={"bep": nhom},
                   lay=[{"thu_muc": "tho", "kieu": "agents", "nhom_agent": nhom, "muc_store": "bep"}])
        self.assertEqual(s.chay(), 0, s.chu)
        con = "naota.tho.nuong"
        tep = s.kho / "packs" / con / "naota-pack.yaml"
        dai = s.index()[con]["description"]["en"]
        tep.write_text(tep.read_text(encoding="utf-8").replace(dai, "Bakes, cut another way..."), encoding="utf-8", newline="\n")
        dong_lai(s, con)
        truoc = {k: v for k, v in s.anh_chup().items() if k != "index.json"}
        self.assertEqual(s.chay("--offline", "--index"), 0, s.chu)
        self.assertEqual({k: v for k, v in s.anh_chup().items() if k != "index.json"}, truoc, "không ra bản, không sửa gói")
        self.assertEqual(s.index()[con]["description"]["en"], "Bakes, cut another way...")
        r = subprocess.run([sys.executable, str(s.kho / "tools/kiem-tra.py")], cwd=s.kho, env={**s.env, "PYTHONUTF8": "1"},
                           capture_output=True)
        self.assertEqual(r.returncode, 0, (r.stdout + r.stderr).decode("utf-8", "replace"))


def dong_lai(s, ma):
    """Rebuild the zip of an edited folder and its fingerprint, as if released that way long ago."""
    zip_ = s.kho / s.index()[ma]["download"]["url"]
    tg_kho.dong_goi.viet_zip(s.kho / "packs" / ma, zip_)
    idx = json.loads((s.kho / "index.json").read_text(encoding="utf-8"))
    muc = next(p for p in idx["packs"] if p["id"] == ma)
    muc["download"].update(sha256=hashlib.sha256(zip_.read_bytes()).hexdigest(), size=zip_.stat().st_size)
    (s.kho / "index.json").write_text(manifest_goi.dump_index(idx), encoding="utf-8", newline="\n")


class TrangChoKhach(unittest.TestCase):
    """What the customer page says, built from a pack folder without any network."""

    def setUp(self):
        self.s = San()
        self.addCleanup(self.s.dong)

    def trang(self, tep: dict, **cau_hinh) -> dict:
        """{pack id: page text} of the bundle and its split packs."""
        self.s.cau_hinh(MA, **cau_hinh)
        g = nd.tu_dia(tg_cau_hinh.cau_hinh_da_kiem(self.s.kho, MA), tep, self.s.kho)
        return {x.id: x.tep[nd.TRANG_NGUON].decode("utf-8") for x in [g] + g.con}

    def test_giay_phep_nam_trong_skill(self):
        co = self.trang({"skills/mi/SKILL.md": b"x", "skills/mi/LICENSE.txt": b"Dung thoai mai.\n"})[MA]
        self.assertIn("`skills/mi/LICENSE.txt`", co)
        self.assertNotIn("không có bản chép", co)
        self.assertIn("không có bản chép", self.trang({"skills/mi/SKILL.md": b"x"})[MA])
        nhieu = self.trang({f"skills/{t}/{p}": b"x" for t in "abcde" for p in ("SKILL.md", "LICENSE")})[MA]
        self.assertIn("`skills/a/LICENSE`", nhieu)
        self.assertIn("2 tệp nữa", nhieu)
        self.assertNotIn("`skills/e/LICENSE`", nhieu)

    def test_ten_va_loi_gioi_thieu_cua_agent_la_cua_ai(self):
        nhom = {"vi": "Bếp", "en": "Kitchen"}

        def agent(ten):
            return (f'---\nname: {ten}\ndescription: Works.\nlay_tu: "lo-banh/bep/tho/{ten}.md"\n---\nLàm.\n').encode()
        (self.s.kho / "theo-goc/dich" / f"{MA}.json").write_text(json.dumps({"nuong": ["Thợ nướng", "Nướng bánh."]}),
                                                                 encoding="utf-8")
        t = self.trang({"agents/nuong.md": agent("nuong"), "agents/nhao.md": agent("nhao")}, tach=MA + ".",
                       nhom_store={"bep": nhom}, lay=[{"thu_muc": "tho", "kieu": "agents", "nhom_agent": nhom, "muc_store": "bep"}])
        for trang in t.values():
            self.assertIn("Bản tiếng Anh là chữ của tác giả", trang)
            self.assertIn("`ten_ban_dau`", trang)
            self.assertIn("vẫn là chữ của tác giả", trang)
        self.assertIn("chưa có bản dịch", t[MA])
        self.assertIn("do NAOTA dịch", t[MA + ".nuong"])
        self.assertNotIn("chưa dịch", t[MA + ".nuong"])
        self.assertIn("chưa dịch", t[MA + ".nhao"])
        self.assertNotIn("do NAOTA dịch", t[MA + ".nhao"])
        self.assertIn(f"`{MA}` (gói lớn của gói này)", t[MA + ".nhao"])

    def test_ten_khac_ban_goc_va_phan_khong_lay(self):
        tep = {"skills/banh-mi/SKILL.md": b"x", "skills/lo-nuong/SKILL.md": b"x",
               "docs/NGUON.md": "| `banh-mi` | `mon/mi` |\n| `lo-nuong` | `lo` |\n".encode()}
        trang = self.trang(tep, lay=[{"thu_muc": "mon", "kieu": "skills", "ten_moi": {"mi": "banh-mi", "pho": "pho-bo"}},
                                     {"thu_muc": "lo", "kieu": "skills", "mot_skill": "lo-nuong",
                                      "bo_duong_dan": ["thu-nghiem", "anh/nhap"]}])[MA]
        self.assertIn("`banh-mi` là mục mà bản gốc gọi là `mi`", trang)
        self.assertNotIn("pho-bo", trang, "tên đổi của mục không có trong gói thì không kể")
        self.assertIn("Trong skill `lo-nuong`, NAOTA không lấy `thu-nghiem`, `anh/nhap`.", trang)
        self.assertEqual(nd.doc_bang_nguon(trang.encode()), {"banh-mi": "mon/mi", "lo-nuong": "lo"})
        tron = self.trang({"skills/mi/SKILL.md": b"x"}, lay=[{"thu_muc": "mon", "kieu": "skills"}])[MA]
        self.assertIn("NAOTA không sửa chữ nào", tron)


class VietLaiTrang(unittest.TestCase):
    """--viet-lai-trang: wording alone reaches new installs as a repacked file, never as a new version."""

    def setUp(self):
        self.s = s = San()
        self.addCleanup(s.dong)
        s.day("lo-banh/bep", {"mon/mi/SKILL.md": loi_dan("mi", "Nhào kỹ."), "LICENSE": "ok\n"})
        s.cau_hinh(MA)
        self.assertEqual(s.chay(), 0, s.chu)
        self.goi = s.kho / "packs" / MA
        for ten, them in (("docs/NGUON.md", "\nMột câu của công cụ đời trước.\n"), ("naota-pack.yaml", "# lời cũ\n")):
            (self.goi / ten).write_text((self.goi / ten).read_text(encoding="utf-8") + them, encoding="utf-8", newline="\n")
        self.khong_mang = {"THEO_GOC_GIT_GOC": (s.goc / "khong-co").as_uri() + "/"}

    def test_chi_cau_chu_thi_ra_ban_khi_duoc_yeu_cau(self):
        s = self.s
        self.assertEqual(s.chay("--viet-lai-trang", **self.khong_mang), 0, s.chu)
        self.assertEqual(s.index()[MA]["version"], "1.0.0", "thư mục khác zip đang phát hành thì để lại")
        self.assertIn("khác tệp zip", s.chu)
        dong_lai(s, MA)
        truoc, cu = s.anh_chup(), s.index()[MA]
        for lenh in ((), ("--text-only",), ("--offline",), ("--viet-lai-trang", "--check")):
            self.assertEqual(s.chay(*lenh), 0, s.chu)
            self.assertEqual(s.anh_chup(), truoc, f"{lenh}: câu chữ không tự thành bản mới")
        self.assertIn(f"{MA} 1.0.0 (naota-bakery-1.0.0-r2.zip)", s.chu)
        ngay_kho = json.loads(truoc["index.json"])["updated"]
        self.assertEqual(s.chay("--viet-lai-trang", **self.khong_mang), 0, s.chu)
        moi = s.index()[MA]
        self.assertEqual({k for k in moi if moi[k] != cu[k]}, {"download"}, "số bản và ngày giữ nguyên: khách không bị báo cập nhật")
        self.assertEqual(moi["download"]["url"], "dist/naota-bakery-1.0.0-r2.zip")
        sau = s.anh_chup()
        self.assertEqual(json.loads(sau["index.json"])["updated"], ngay_kho)
        self.assertEqual(sau["dist/naota-bakery-1.0.0.zip"], truoc["dist/naota-bakery-1.0.0.zip"], "tệp đã phát hành không bị ghi đè")
        self.assertIn(b"version: 1.0.0", sau[f"packs/{MA}/naota-pack.yaml"])
        self.assertEqual(sau[f"packs/{MA}/skills/mi/SKILL.md"], truoc[f"packs/{MA}/skills/mi/SKILL.md"])
        self.assertNotIn("đời trước", sau[f"packs/{MA}/docs/NGUON.md"].decode("utf-8"))
        self.assertNotIn(b"# l\xe1\xbb\x9di c\xc5\xa9", sau[f"packs/{MA}/naota-pack.yaml"])
        self.assertIn("dist/naota-bakery-1.0.0.zip", sau)
        self.assertEqual(tg_kho.Kho(s.kho).doc_zip(moi), tg_kho.Kho(s.kho).doc_thu_muc(MA))
        r = subprocess.run([sys.executable, str(s.kho / "tools/kiem-tra.py")], cwd=s.kho, env={**s.env, "PYTHONUTF8": "1"},
                           capture_output=True)
        self.assertEqual(r.returncode, 0, (r.stdout + r.stderr).decode("utf-8", "replace"))
        self.assertEqual(s.chay("--viet-lai-trang"), 0, s.chu)
        self.assertEqual(s.anh_chup(), sau, "chạy lần nữa thì không còn gì để ra")

    def test_dong_lai_lan_nua_roi_ra_ban_that(self):
        s = self.s
        dong_lai(s, MA)
        self.assertEqual(s.chay("--viet-lai-trang", **self.khong_mang), 0, s.chu)
        self.assertEqual(s.index()[MA]["download"]["url"], "dist/naota-bakery-1.0.0-r2.zip")
        # Câu chữ lại cũ đi một lần nữa (như khi công cụ đổi lời): cùng số bản, tên kế tiếp.
        trang = self.goi / "docs/NGUON.md"
        trang.write_text(trang.read_text(encoding="utf-8") + "\nLại một câu đời trước.\n", encoding="utf-8", newline="\n")
        dong_lai(s, MA)
        r2 = (s.kho / "dist/naota-bakery-1.0.0-r2.zip").read_bytes()
        self.assertEqual(s.chay("--viet-lai-trang", **self.khong_mang), 0, s.chu)
        muc = s.index()[MA]
        self.assertEqual((muc["version"], muc["download"]["url"]), ("1.0.0", "dist/naota-bakery-1.0.0-r3.zip"))
        self.assertEqual((s.kho / "dist/naota-bakery-1.0.0-r2.zip").read_bytes(), r2)
        # Tác giả đổi thật: số bản tăng, tên tệp trở lại dạng thường.
        s.day("lo-banh/bep", {"mon/mi/SKILL.md": loi_dan("mi", "Nhào kỹ hơn nữa.")})
        self.assertEqual(s.chay(), 0, s.chu)
        muc = s.index()[MA]
        self.assertEqual((muc["version"], muc["download"]["url"]), ("1.0.1", "dist/naota-bakery-1.0.1.zip"))
        self.assertEqual(sorted(p.name for p in (s.kho / "dist").iterdir()),
                         ["naota-bakery-1.0.0-r2.zip", "naota-bakery-1.0.0-r3.zip", "naota-bakery-1.0.0.zip", "naota-bakery-1.0.1.zip"])

    def test_con_thay_doi_khac_thi_khong_ra(self):
        s = self.s
        (self.goi / "skills/mi/moi.md").write_text("Lời dặn chưa ai đọc.\n", encoding="utf-8")
        dong_lai(s, MA)
        s.cau_hinh(MA, hien_thi={**THE, "license": "Apache-2.0"})
        truoc = s.anh_chup()
        self.assertEqual(s.chay("--viet-lai-trang"), 0, s.chu)
        self.assertEqual(s.anh_chup(), truoc)
        self.assertIn("ngoài câu chữ", s.chu)
        self.assertEqual(s.chay("--viet-lai-trang", "--text-only"), 2)


if __name__ == "__main__":
    unittest.main()

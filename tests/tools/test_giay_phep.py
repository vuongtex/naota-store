"""Licence texts travel with what the store hands out.

Run: python tests/tools/test_giay_phep.py
"""
import sys
import tarfile
import unittest
from pathlib import Path

STORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(STORE / "tools"))
import mcp_dong_goi  # noqa: E402


class Fonts(unittest.TestCase):
    def test_every_bundled_font_has_its_licence(self):
        folders = {p.parent for p in (STORE / "packs").rglob("canvas-fonts/*.ttf")}
        self.assertEqual(len(folders), 2)
        for folder in folders:
            families = {p.name.split("-")[0] for p in folder.glob("*.ttf")}
            licensed = {p.name.split("-")[0] for p in folder.glob("*-OFL.txt")}
            self.assertEqual(families - licensed, set(), str(folder))


class Packages(unittest.TestCase):
    def test_current_third_party_tgz_carry_a_licence(self):
        # The retired Nhanh build is kept only for machines on the old pack; no connector uses it.
        for m in mcp_dong_goi.doc_nguon():
            if m["ten"] == "nhanh-mcp" and m.get("repo"):
                continue
            with tarfile.open(STORE / "mcp" / mcp_dong_goi.ten_tep(m)) as tar:
                self.assertIn("package/LICENSE", tar.getnames(), m["ten"])

    def test_older_builds_of_the_same_server_are_known(self):
        self.assertEqual(mcp_dong_goi.tep_cu_cung_ten("nhanh-mcp-2.0.2.tgz"),
                         ["nhanh-mcp-1.0.0-aa47d76.tgz", "nhanh-mcp-2.0.0.tgz", "nhanh-mcp-2.0.1.tgz"])
        self.assertEqual(mcp_dong_goi.tep_cu_cung_ten("khong-co.tgz"), [])

    def test_repack_changes_nothing_but_the_added_file(self):
        m = next(x for x in mcp_dong_goi.doc_nguon() if x["ten"] == "kiotviet-mcp")
        names = [mcp_dong_goi.ten_tep({**m, **m["ban_cu"][0]}), mcp_dong_goi.ten_tep(m)]
        content = []
        for name in names:
            with tarfile.open(STORE / "mcp" / name) as tar:
                content.append({t.name: (t.mode, tar.extractfile(t).read()) for t in tar if t.isfile()})
        old, new = content
        licence = new.pop("package/LICENSE")[1]
        self.assertEqual(old, new)
        self.assertEqual(licence, (STORE / "mcp-nguon/kem/kiotviet-mcp-LICENSE").read_bytes())


if __name__ == "__main__":
    unittest.main()

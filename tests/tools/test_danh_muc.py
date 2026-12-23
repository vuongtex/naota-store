"""index.json says exactly what the pack manifests say.

Run: python tests/tools/test_danh_muc.py

The store once published cut-off descriptions for most packs because the manifest reader split
text on commas. These tests feed it the shapes that broke it, and check the live catalog.
"""
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

STORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(STORE / "tools"))
import manifest_goi  # noqa: E402


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), STORE / "tools" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


TRICKY = '''name: {vi: "Google (Gmail, Lịch): bản mới", en: "Google (Gmail, Calendar)"}
description: {vi: "Tìm, tạo: sửa {ghi chú}, # không phải chú thích",
              en: "Find, create: edit \\"notes\\", then stop"}
version: 1.10
license: MIT  # a comment
'''


class Reader(unittest.TestCase):
    def test_commas_colons_quotes_and_two_line_maps(self):
        got = manifest_goi.parse_manifest_text(TRICKY)
        self.assertEqual(got["name"], {"vi": "Google (Gmail, Lịch): bản mới", "en": "Google (Gmail, Calendar)"})
        self.assertEqual(got["description"], {"vi": "Tìm, tạo: sửa {ghi chú}, # không phải chú thích",
                                              "en": 'Find, create: edit "notes", then stop'})
        self.assertEqual((got["version"], got["license"]), ("1.10", "MIT"))

    def test_broken_yaml_is_refused(self):
        for text in ("name: {vi: \"A\"", "- a\n- b\n", ""):
            with self.assertRaises(ValueError):
                manifest_goi.parse_manifest_text(text)


class Catalog(unittest.TestCase):
    def setUp(self):
        self.entries = json.loads((STORE / "index.json").read_text(encoding="utf-8"))["packs"]

    def test_card_text_equals_manifest(self):
        for entry in self.entries:
            text = (STORE / "packs" / entry["id"] / "naota-pack.yaml").read_text(encoding="utf-8")
            man = yaml.safe_load(text)
            self.assertEqual(entry["name"], man["name"], entry["id"])
            self.assertEqual(entry["description"], man["description"], entry["id"])
            self.assertLessEqual(set(entry["description"]), {"vi", "en"}, entry["id"])
            for words in entry["description"].values():
                self.assertFalse(words.rstrip().endswith(('"}', '"', ",", "(")), f"{entry['id']}: {words[-30:]}")

    def test_checker_catches_a_drifted_entry(self):
        checker = load("kiem-tra")
        entry = json.loads(json.dumps(next(e for e in self.entries if e["id"] == "naota.zernio")))
        report = checker.SoLoi()
        checker.kiem_chu_danh_muc(STORE, entry, report)
        self.assertEqual(report.loi, [])
        entry["description"]["vi"] = entry["description"]["vi"].split(",")[0]
        checker.kiem_chu_danh_muc(STORE, entry, report)
        self.assertEqual(len(report.loi), 1)

    def test_mirror_only_touches_what_differs(self):
        tool = load("ra-ban")
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "packs" / "naota.x"
            folder.mkdir(parents=True)
            (folder / "naota-pack.yaml").write_text(TRICKY, encoding="utf-8")
            index = {"packs": [{"id": "naota.x", "name": {"vi": "Google (Gmail"}, "version": "1.10"}]}
            self.assertEqual(tool.mirror_text(Path(tmp), index), ["naota.x"])
            self.assertEqual(index["packs"][0]["name"]["en"], "Google (Gmail, Calendar)")
            self.assertEqual(index["packs"][0]["license"], "MIT")
            self.assertEqual(tool.mirror_text(Path(tmp), index), [])


class ShelfOrder(unittest.TestCase):
    def test_shops_first_and_split_experts_after_whole_packs(self):
        rows = [("naota.zoo", "game"), ("naota.agency.seller", "ban-hang"), ("naota.pricing", "ban-hang"),
                ("naota.crm", "ban-hang"), ("naota.new-shelf", "chua-co")]
        done = manifest_goi.shelf_order([{"id": i, "category": c} for i, c in rows])
        self.assertEqual([p["id"] for p in done],
                         ["naota.crm", "naota.pricing", "naota.zoo", "naota.new-shelf", "naota.agency.seller"])


if __name__ == "__main__":
    unittest.main()

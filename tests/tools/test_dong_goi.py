"""Tests for packing and releasing: `tools/dong-goi.py`, `tools/ra-ban.py`, `tools/manifest_goi.py`.

    python tests/tools/test_dong_goi.py

Everything happens in a temp folder; the real `dist/` and `index.json` are never touched.
"""
import contextlib
import hashlib
import importlib.util
import io
import json
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "tools"
sys.path.insert(0, str(TOOLS))

import manifest_goi  # noqa: E402


def _load(name, file_name):
    spec = importlib.util.spec_from_file_location(name, TOOLS / file_name)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


packer = _load("dong_goi_t", "dong-goi.py")
release = _load("ra_ban_t", "ra-ban.py")


def quiet(fn, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()) as out:
        result = fn(*args, **kwargs)
    return result, out.getvalue()


class TempStore(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="dong-goi-"))
        (self.root / "packs").mkdir()
        (self.root / "dist").mkdir()
        packer.GOC, packer.NGUON, packer.RA = self.root, self.root / "packs", self.root / "dist"

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def make_pack(self, pid="naota.demo", version="1.0.0", plugin_version=None):
        folder = self.root / "packs" / pid
        (folder / "skills" / "b").mkdir(parents=True)
        (folder / "naota-pack.yaml").write_text(
            "# comment stays\nformat: naota-pack\nspec: 1\n"
            f"id: {pid}\nversion: {version}\n"
            "name:\n  vi: Tên mới\ndescription: {vi: \"Mô tả mới\", en: \"New text\"}\n"
            "compat:\n  app: \">=1.0.0\"\n", encoding="utf-8")
        (folder / "skills" / "b" / "SKILL.md").write_text("b\n", encoding="utf-8")
        (folder / "skills" / "B.md").write_text("upper\n", encoding="utf-8")
        (folder / "skills" / "a.md").write_text("a\n", encoding="utf-8")
        (folder / "__pycache__").mkdir()
        (folder / "__pycache__" / "x.pyc").write_bytes(b"junk")
        if plugin_version:
            (folder / "plugins" / "p").mkdir(parents=True)
            (folder / "plugins" / "p" / "plugin.yaml").write_text(
                f"name: p\nversion: {plugin_version}\n", encoding="utf-8")
        return folder


class Packing(TempStore):
    def test_zip_name_and_content_rules(self):
        self.make_pack()
        path, out = quiet(packer.dong, "naota.demo")
        self.assertEqual(path.name, "naota-demo-1.0.0.zip")
        with zipfile.ZipFile(path) as z:
            infos = z.infolist()
            names = [i.filename for i in infos]
            self.assertNotIn("__pycache__/x.pyc", names)
            self.assertTrue(all("\\" not in n for n in names))
            for info in infos:
                self.assertEqual(info.date_time, (1980, 1, 1, 0, 0, 0))
                self.assertEqual(info.external_attr, 0o644 << 16)
                self.assertEqual(info.compress_type, zipfile.ZIP_DEFLATED)
        # Case-sensitive component order, the same on every OS.
        self.assertEqual(names, ["naota-pack.yaml", "skills/B.md", "skills/a.md", "skills/b/SKILL.md"])
        self.assertIn(hashlib.sha256(path.read_bytes()).hexdigest(), out)

    def test_rebuild_is_byte_identical(self):
        self.make_pack()
        first = quiet(packer.dong, "naota.demo")[0].read_bytes()
        second = quiet(packer.dong, "naota.demo")[0].read_bytes()
        self.assertEqual(first, second)

    def test_output_outside_root_still_works(self):
        # theo-goc.py repoints RA; printing must not fail when RA is not under GOC.
        self.make_pack()
        other = Path(tempfile.mkdtemp(prefix="dong-goi-ra-"))
        try:
            packer.RA = other
            path, _ = quiet(packer.dong, "naota.demo")
            self.assertTrue(path.is_file())
        finally:
            shutil.rmtree(other, ignore_errors=True)

    def test_missing_pack_is_refused(self):
        with self.assertRaises(SystemExit):
            quiet(packer.dong, "naota.none")


class ManifestReader(unittest.TestCase):
    def test_shapes(self):
        data = manifest_goi.parse_manifest_text(
            "# top\nid: naota.x\nversion: \"1.2.3\"\n"
            "name: {vi: \"Một\", en: One}\n"
            "description:\n  vi: Mô tả\n  en: Text\n"
            "replaces:\n  - naota.old\n"
            "provides:\n  plugins: [plugins/a, plugins/b]\n  skills:\n    - skills/s\n")
        self.assertEqual(data["version"], "1.2.3")
        self.assertEqual(data["name"], {"vi": "Một", "en": "One"})
        self.assertEqual(data["description"], {"vi": "Mô tả", "en": "Text"})
        self.assertEqual(data["replaces"], ["naota.old"])
        self.assertEqual(data["provides"], {"plugins": ["plugins/a", "plugins/b"], "skills": ["skills/s"]})

    def test_bump(self):
        self.assertEqual(manifest_goi.bump_patch("1.4.9"), "1.4.10")
        with self.assertRaises(ValueError):
            manifest_goi.bump_patch("1.4")
        text = "a: 1\r\nversion: 1.0.0  # note\r\ncompat:\r\n  version: 1.0.0\r\n"
        self.assertEqual(manifest_goi.bump_version_line(text, "1.0.0", "1.0.1"),
                         "a: 1\r\nversion: 1.0.1  # note\r\ncompat:\r\n  version: 1.0.0\r\n")
        with self.assertRaises(ValueError):
            manifest_goi.bump_version_line("version: 2.0.0\n", "1.0.0", "1.0.1")


class Release(TempStore):
    def write_index(self, entries):
        index = {"format": "naota-pack-index", "format_version": 1, "updated": "2026-01-01", "packs": entries}
        (self.root / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def read_index(self):
        return json.loads((self.root / "index.json").read_text(encoding="utf-8"))

    def run_tool(self, *argv):
        return quiet(release.main, ["--goc", str(self.root), "--ngay", "2026-12-22", *argv])

    def test_bump_build_and_index(self):
        folder = self.make_pack(plugin_version="1.0.0")
        old_zip, _ = quiet(packer.dong, "naota.demo")
        self.write_index([{"id": "naota.demo", "version": "1.0.0",
                           "name": {"vi": "Tên cũ", "en": "Old name"}, "description": {"vi": "cũ"},
                           "download": {"url": "dist/" + old_zip.name, "sha256": "x", "size": 1}}])
        code, _ = self.run_tool("naota.demo")
        self.assertEqual(code, 0)
        self.assertIn("version: 1.0.1\n", (folder / "naota-pack.yaml").read_text(encoding="utf-8"))
        self.assertTrue((folder / "naota-pack.yaml").read_text(encoding="utf-8").startswith("# comment stays"))
        self.assertIn("version: 1.0.1", (folder / "plugins/p/plugin.yaml").read_text(encoding="utf-8"))
        self.assertTrue(old_zip.is_file(), "the previous release must be kept")
        index = self.read_index()
        entry = index["packs"][0]
        new_zip = self.root / "dist" / "naota-demo-1.0.1.zip"
        blob = new_zip.read_bytes()
        self.assertEqual(entry["version"], "1.0.1")
        self.assertEqual(entry["updated"], "2026-12-22")
        self.assertEqual(index["updated"], "2026-12-22")
        self.assertEqual(entry["download"], {"url": "dist/naota-demo-1.0.1.zip",
                                             "sha256": hashlib.sha256(blob).hexdigest(), "size": len(blob)})
        self.assertEqual(entry["name"], {"vi": "Tên mới"}, "the index repeats the manifest, nothing more")
        self.assertEqual(entry["description"], {"vi": "Mô tả mới", "en": "New text"})

    def test_plugin_with_other_version_untouched(self):
        folder = self.make_pack(plugin_version="0.9.0")
        self.write_index([{"id": "naota.demo", "version": "1.0.0"}])
        self.run_tool("naota.demo")
        self.assertIn("version: 0.9.0", (folder / "plugins/p/plugin.yaml").read_text(encoding="utf-8"))

    def test_refuses_existing_release_and_changes_nothing(self):
        folder = self.make_pack()
        self.make_pack("naota.other")
        (self.root / "dist" / "naota-other-1.0.1.zip").write_bytes(b"released")
        self.write_index([{"id": "naota.demo", "version": "1.0.0"}, {"id": "naota.other", "version": "1.0.0"}])
        before = (self.root / "index.json").read_bytes()
        code, out = self.run_tool("naota.demo", "naota.other")
        self.assertEqual(code, 1)
        self.assertIn("DỪNG", out)
        self.assertEqual((self.root / "index.json").read_bytes(), before)
        self.assertIn("version: 1.0.0", (folder / "naota-pack.yaml").read_text(encoding="utf-8"))
        self.assertFalse((self.root / "dist" / "naota-demo-1.0.1.zip").exists())

    def test_unknown_or_unlisted_pack(self):
        self.make_pack()
        self.write_index([])
        self.assertEqual(self.run_tool("naota.demo")[0], 1)
        self.assertEqual(self.run_tool("naota.none")[0], 1)

    def test_detects_out_of_date_and_dry_run(self):
        folder = self.make_pack()
        self.make_pack("naota.same")
        zips = {pid: quiet(packer.dong, pid)[0] for pid in ("naota.demo", "naota.same")}
        self.write_index([{"id": pid, "version": "1.0.0", "download": {"url": "dist/" + z.name}}
                          for pid, z in zips.items()])
        shutil.rmtree(folder / "__pycache__")
        shutil.rmtree(self.root / "packs" / "naota.same" / "__pycache__")
        self.assertEqual(release.packs_out_of_date(self.root, self.read_index()), [])
        (folder / "skills" / "a.md").write_text("changed\n", encoding="utf-8")
        self.assertEqual(release.packs_out_of_date(self.root, self.read_index()), ["naota.demo"])
        before = (self.root / "index.json").read_bytes()
        code, out = self.run_tool("--thu", "--lech")
        self.assertEqual(code, 0)
        self.assertIn("naota.demo: 1.0.0 -> 1.0.1", out)
        self.assertEqual((self.root / "index.json").read_bytes(), before)

    def test_keep_version(self):
        folder = self.make_pack(version="2.0.0")
        self.write_index([{"id": "naota.demo", "version": "1.9.0"}])
        self.assertEqual(self.run_tool("--khong-tang", "naota.demo")[0], 0)
        self.assertIn("version: 2.0.0", (folder / "naota-pack.yaml").read_text(encoding="utf-8"))
        self.assertEqual(self.read_index()["packs"][0]["version"], "2.0.0")
        self.assertTrue((self.root / "dist" / "naota-demo-2.0.0.zip").is_file())


if __name__ == "__main__":
    unittest.main(verbosity=1)

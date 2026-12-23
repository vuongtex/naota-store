"""No pack may call something of NAOTA that is newer than the version it promises to run on.

Run: python tests/tools/test_ham_cua_app.py

Needs no NAOTA: the facts are in ham-cua-app.json. When NAOTA_OS_DIR is set, the names are also looked up in that copy,
which catches a function the app has dropped since the facts were collected.
"""
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

KHO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KHO / "tools"))
import ham_cua_app as hca  # noqa: E402

FACTS = hca.doc_json(KHO / hca.DU_LIEU)
SEEN = hca.doc_json(KHO / hca.DA_XEM)

# A small app of our own, so these tests do not depend on what NAOTA looks like today.
SHOP = {"moc": {"cu_nhat": "1.0.0", "moi_nhat": "1.9.0"}, "mat_tu": {"shop.gone": "1.8.0"},
        "thu_vien": {"httpx": "1.0.0", "newlib": "1.5.0"}, "mo_dun": ["shop"],
        "co_tu": {"shop": "1.0.0", "shop.sell": "1.0.0", "shop.sell(#1)": "1.0.0", "shop.sell(price)": "1.0.0",
                  "shop.sell(vat)": "1.10.0", "shop.refund": "1.4.0", "shop.gone": "1.0.0",
                  "ctx.register_tool": "1.0.0", "ctx.data_dir": "1.0.0", "ctx.call_tool": "1.4.0"}}
NOTHING_SEEN = {"bi_danh": [], "mo": [], "co_do": []}


class Folder(unittest.TestCase):
    def setUp(self):
        tam = tempfile.TemporaryDirectory()
        self.addCleanup(tam.cleanup)
        self.root = Path(tam.name)

    def write(self, path, text):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(textwrap.dedent(text), encoding="utf-8")
        return file

    def pack(self, code, compat="1.0.0", path="plugins/thu/plugin.py"):
        self.write("packs/naota.thu/naota-pack.yaml", f'compat: {{app: ">={compat}"}}\n')
        self.write(f"packs/naota.thu/{path}", code)
        return self.root / "packs" / "naota.thu"

    def names(self, code, **more):
        return {(d.loai, d.ten) for d in hca.soi_goi(self.pack(code, **more), {"shop"})}

    def errors(self, code, seen=NOTHING_SEEN, **more):
        self.pack(code, **more)
        return hca.soat_kho(self.root, SHOP, seen)


class TheStore(unittest.TestCase):
    def test_every_pack_keeps_its_promise(self):
        errors = hca.soat_kho(KHO, FACTS, SEEN)
        self.assertEqual(errors, [], "\n" + "\n".join(errors))

    def test_the_scan_really_reads_the_plugins(self):
        found = {goi.name: hca.soi_goi(goi, set(FACTS["mo_dun"]), SEEN["bi_danh"]) for goi in hca.cac_goi(KHO)
                 if any((goi / "plugins").rglob("*.py"))}
        self.assertGreaterEqual(len(found), 6)
        for name, uses in found.items():
            self.assertIn("ctx.register_", " ".join(d.ten for d in uses), name)

    @unittest.skipUnless(os.environ.get("NAOTA_OS_DIR"), "không có NAOTA_OS_DIR")
    def test_the_app_still_has_every_name(self):
        app = hca.App(hca.NguonThuMuc(os.environ["NAOTA_OS_DIR"]))
        used, _ = hca.gom_ten([KHO], set(FACTS["mo_dun"]), SEEN)
        self.assertEqual([t for t in sorted(used) if not app.co(t)], [])


class ReadingAPack(Folder):
    def test_plain_lazy_renamed_and_from_imports(self):
        for code in ("import shop\nshop.sell()", "def f():\n    import shop\n    shop.sell()",
                     "import shop as s\ns.sell()", "from shop import sell\nsell()",
                     "import shop\nmine = shop\nmine.sell()", "import shop\nx = shop.sell\nx()",
                     "import importlib\nm = importlib.import_module('shop')\nm.sell()",
                     "import sys\nsys.modules['shop'].sell()"):
            with self.subTest(code):
                self.assertIn(("ten", "shop.sell"), self.names(code))

    def test_a_probe_counts_as_a_use(self):
        for code in ("getattr(shop, 'sell', None)", "hasattr(shop, 'sell')",
                     "all(getattr(shop, n, None) for n in NEED)", "x = getattr(shop, 'sell', None)\nx()"):
            with self.subTest(code):
                self.assertIn(("ten", "shop.sell"), self.names(f"import shop\nNEED = ('sell', 'refund')\n{code}"))

    def test_arguments(self):
        for call in ("shop.sell(1, price=2)", "asyncio.to_thread(shop.sell, 1, price=2)",
                     "functools.partial(shop.sell, 1, price=2)", "loop.run_in_executor(None, shop.sell, 1)",
                     "shop.sell(1, **{'price': 2})"):
            with self.subTest(call):
                got = self.names(f"import shop, asyncio, functools\n{call}")
                self.assertIn(("ten", "shop.sell(#1)"), got)
                if "price" in call:
                    self.assertIn(("ten", "shop.sell(price)"), got)

    def test_a_dict_built_step_by_step(self):
        got = self.names("""
            import shop
            def f(a):
                more = {'price': 1}
                if a:
                    more['vat'] = 2
                shop.sell(**more)
        """)
        self.assertLessEqual({("ten", "shop.sell(price)"), ("ten", "shop.sell(vat)")}, got)

    def test_ctx_in_handlers(self):
        got = self.names("""
            def register(ctx):
                ctx.register_tool('a', handler=lambda args, call_ctx: (call_ctx or ctx).data_dir)
        """)
        self.assertLessEqual({("ten", "ctx.register_tool(#1)"), ("ten", "ctx.register_tool(handler)"),
                              ("ten", "ctx.data_dir")}, got)

    def test_a_local_name_hides_the_module(self):
        got = self.names("import shop\ndef f(shop):\n    shop.refund()\n    return [shop.x for shop in ()]")
        self.assertEqual(got, {("ten", "shop")})

    def test_a_skill_script_beside_its_own_file(self):
        self.write("packs/naota.thu/skills/k/scripts/shop.py", "")
        self.assertEqual(self.names("import shop, httpx\nshop.any()", path="skills/k/scripts/a.py"), set())

    def test_a_skill_script_reaching_into_the_app(self):
        self.assertIn(("ten", "shop.sell"), self.names("import shop\nshop.sell()", path="skills/k/scripts/a.py"))


class Judging(Folder):
    def test_what_the_promised_version_has(self):
        self.assertEqual(self.errors("import shop, httpx\nshop.sell(1, price=2)"), [])

    def test_newer_than_promised(self):
        for code, name in (("shop.refund", "shop.refund"), ("shop.sell(vat=1)", "shop.sell(vat)"),
                           ("import newlib", "newlib"), ("def register(ctx): ctx.call_tool", "ctx.call_tool")):
            with self.subTest(code):
                errors = self.errors(f"import shop\n{code}")
                self.assertEqual(len(errors), 1, errors)
                self.assertIn(f"`{name}` chỉ có từ NAOTA 1.", errors[0])
                self.assertIn("plugins/thu/plugin.py:2", errors[0])

    def test_versions_are_compared_as_numbers(self):
        self.assertEqual(len(self.errors("import shop\nshop.sell(vat=1)", compat="1.9.0")), 1)
        self.assertEqual(self.errors("import shop\nshop.sell(vat=1)", compat="1.10.0"), [])

    def test_unknown_and_dropped_names(self):
        self.assertIn("không có trong", self.errors("import shop\nshop.sel()")[0])
        self.assertIn("đã bị bỏ", self.errors("import shop\nshop.gone")[0])

    def test_a_reviewed_use_passes_and_a_stale_or_silent_entry_does_not(self):
        seen = {"co_do": [{"goi": "naota.thu", "ten": ["shop.refund"], "vi_sao": "có dò trước"}]}
        self.assertEqual(self.errors("import shop\nshop.refund", seen), [])
        self.assertIn("không còn cần nữa", self.errors("import shop\nshop.refund", seen, compat="1.4.0")[0])
        seen["co_do"][0]["vi_sao"] = " "
        self.assertIn("vi_sao", self.errors("import shop\nshop.refund", seen)[0])

    def test_what_cannot_be_read_is_an_error_until_reviewed(self):
        code = "import shop\ndef f(**more):\n    shop.sell(**more)"
        self.assertEqual(len(self.errors(code)), 1)
        row = {"goi": "naota.thu", "tep": "plugins/thu/plugin.py", "ten": "shop.sell(**)", "vi_sao": "x"}
        self.assertEqual(self.errors(code, {"mo": [{**row, "la": ["price"]}]}), [])
        self.assertIn("shop.sell(vat)", self.errors(code, {"mo": [{**row, "la": ["vat"]}]})[0])

    def test_a_module_handed_on_is_an_error_until_its_new_name_is_known(self):
        code = """
            import shop
            class Box:
                def __init__(self): self.s = give(shop)
                def go(self): self.s.refund()
        """
        self.assertIn("đưa sang chỗ khác", self.errors(code)[0])
        seen = {"bi_danh": [{"goi": "naota.thu", "tep": "plugins/thu/plugin.py", "bien": ["self.s"], "la": "shop",
                             "vi_sao": "x"}]}
        errors = self.errors(code, seen)
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("shop.refund", errors[0])


class ReadingTheApp(Folder):
    def app(self, **files):
        for name, text in files.items():
            self.write(f"server/{name.replace('__', '/')}.py", text)
        return hca.App(hca.NguonThuMuc(self.root))

    def test_where_a_name_may_come_from(self):
        app = self.app(shop="""
            import other as o, json
            from other import far, missing
            from stars import *
            A, B = 1, 2
            try:
                C = 3
            except Exception:
                D = 4
            old = near
            def near(a, *, b=1): ...
        """, other="def far(x): ...", stars="def shine(*a, **k): ...")
        for name in ("A", "B", "C", "D", "near(#1)", "near(b)", "old(b)", "far(x)", "o.far(#1)", "shine(q)", "shine(#9)",
                     "json.dumps", "A.get"):
            self.assertTrue(app.co(f"shop.{name}"), name)
        for name in ("Z", "near(#2)", "near(c)", "old(c)", "far(y)", "o.near", "missing"):
            self.assertFalse(app.co(f"shop.{name}"), name)
        self.assertFalse(app.co("nowhere"))
        self.assertFalse(app.co("nowhere.a(b)"))

    def test_ctx_is_the_plugin_context(self):
        app = self.app(plugins_host="""
            class Base:
                def shared(self): ...
            class PluginContext(Base):
                def __init__(self, slug): self.slug, self.dir = slug, 1
                def register_tool(self, name, description, emoji=''): ...
        """)
        for name in ("slug", "dir", "shared", "register_tool(#2)", "register_tool(emoji)"):
            self.assertTrue(app.co(f"ctx.{name}"), name)
        for name in ("state", "register_tool(#4)", "register_tool(op_modes)", "register_tool(self)"):
            self.assertFalse(app.co(f"ctx.{name}"), name)

    def test_facts_from_a_history(self):
        def git(*command):
            subprocess.run(["git", "-C", str(self.root), "-c", "user.name=a", "-c", "user.email=a@example.test",
                            "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", *command],
                           check=True, capture_output=True)

        git("init", "-q", "-b", "main")
        history = (("\ufeff1.0.0", "def sell(a): ...\ndef gone(): ...\ndef flicker(): ..."),
                   ("1.1.0", "def sell(a, vat=0): ...\ndef gone(): ..."),
                   ("1.2.0", "def sell(a, vat=0): ...\ndef flicker(): ..."))
        for version, code in history:
            self.write("VERSION", version + "\n")
            self.write("requirements.txt", "HTTPX>=1\n" if version == "1.2.0" else "# httpx\n")
            self.write("server/shop.py", code)
            git("add", "VERSION", "server", "requirements.txt")
            git("commit", "-q", "-m", version)
        self.pack("import shop, httpx\nshop.sell(1, vat=1)\nshop.gone\nshop.flicker\nshop.never")
        facts = hca.lam_moi(self.root, "main", [self.root], NOTHING_SEEN)
        self.assertEqual(facts, {
            "moc": {"cu_nhat": "1.0.0", "moi_nhat": "1.2.0"}, "mo_dun": ["shop"], "thu_vien": {"httpx": "1.2.0"},
            "co_tu": {"shop": "1.0.0", "shop.flicker": "1.2.0", "shop.gone": "1.0.0", "shop.sell": "1.0.0",
                      "shop.sell(#1)": "1.0.0", "shop.sell(vat)": "1.1.0"},
            "mat_tu": {"shop.gone": "1.2.0"}})
        json.dumps(facts)


if __name__ == "__main__":
    unittest.main()

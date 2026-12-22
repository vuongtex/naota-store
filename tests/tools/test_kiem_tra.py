"""Tests for the store checker `tools/kiem-tra.py` on small packs built in a temp folder.

    python tests/tools/test_kiem_tra.py

No NAOTA checkout and no network needed. The helpers that read real store folders
(`chinh_chu`, `mcp_dong_goi`) are replaced by stubs for the duration of each test, so every
fixture store is judged on its own content only.
"""
import contextlib
import importlib.util
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "tools"
sys.path.insert(0, str(TOOLS))


def _load(name, file_name):
    spec = importlib.util.spec_from_file_location(name, TOOLS / file_name)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


kt = _load("kiem_tra_under_test", "kiem-tra.py")
packer = _load("dong_goi_under_test", "dong-goi.py")

PLAN_NAMES = {
    "format": "naota-plan-names", "format_version": 1, "updated": "2026-12-01",
    "providers": {"claude": {"pro": "Pro"}, "codex": {}, "grok": {}, "agy": {}},
    "pending": {},
}
PNG = b"\x89PNG\r\n\x1a\n-not-really-an-image"


def connector(**extra):
    base = {
        "id": "demo", "name": "Demo", "category": "Khác", "description": "Kết nối thử",
        "transport": "http", "url": "https://api.example.com/mcp", "icon": "assets/logo.png",
        "tool_meta": {"read": ["get_item", "list_items"], "write": ["create_item", "*"]},
    }
    base.update(extra)
    return base


class FakeStore:
    """A minimal store on disk: packs/, dist/, index.json, plan-names.json."""

    def __init__(self, base: Path):
        self.root = base
        (base / "packs").mkdir()
        (base / "dist").mkdir()
        self.index = {"format": "naota-pack-index", "format_version": 1, "updated": "2026-12-01",
                      "packs": []}
        self.write_json("plan-names.json", PLAN_NAMES)

    def write_json(self, rel, data):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def add_pack(self, pid, con=None, manifest_extra="", kind=None, entry_extra=None, version="1.0.0"):
        folder = self.root / "packs" / pid
        (folder / "skills" / "demo").mkdir(parents=True)
        (folder / "skills" / "demo" / "SKILL.md").write_text("---\nname: demo\n---\nLàm thử.\n", encoding="utf-8")
        provides = "provides:\n  skills: [skills/demo]\n"
        if con is not None:
            (folder / "connectors").mkdir()
            (folder / "assets").mkdir()
            (folder / "assets" / "logo.png").write_bytes(PNG)
            (folder / "connectors" / "demo.json").write_text(json.dumps(con, ensure_ascii=False), encoding="utf-8")
            provides = "provides:\n  connectors: [connectors/demo.json]\n"
        (folder / "naota-pack.yaml").write_text(
            "format: naota-pack\nspec: 1\n"
            f"id: {pid}\nversion: {version}\n"
            "name:\n  vi: Gói thử\n  en: Test pack\n"
            "description: {vi: \"Mô tả thử\"}\n"
            + manifest_extra + provides, encoding="utf-8")
        entry = {"id": pid, "kind": kind or ("connector" if con is not None else "skill"),
                 "name": {"vi": "Gói thử", "en": "Test pack"}, "description": {"vi": "Mô tả thử"},
                 "version": version}
        if con is not None:
            entry["icon"] = f"packs/{pid}/assets/logo.png"
        entry.update(entry_extra or {})
        self.index["packs"].append(entry)
        return folder

    def build(self):
        """Zip every pack and write index.json with matching download data."""
        packer.GOC, packer.NGUON, packer.RA = self.root, self.root / "packs", self.root / "dist"
        for entry in self.index["packs"]:
            if not (self.root / "packs" / entry["id"]).is_dir():
                continue
            with contextlib.redirect_stdout(io.StringIO()):
                zip_path = packer.dong(entry["id"])
            import hashlib
            blob = zip_path.read_bytes()
            entry["download"] = {"url": "dist/" + zip_path.name,
                                 "sha256": hashlib.sha256(blob).hexdigest(), "size": len(blob)}
        self.write_json("index.json", self.index)

    def check(self):
        problems, _, _ = kt.kiem_kho(self.root)
        return problems


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.mkdtemp(prefix="kiem-tra-")
        self.store = FakeStore(Path(self._tmp))
        # Stub the helpers that would otherwise look at the real store.
        self._saved = []
        self._stub(kt.chinh_chu, "cac_tep", lambda: [])
        self._stub(kt.mcp_dong_goi, "doi_chieu", lambda: [])
        self._stub(kt.mcp_dong_goi, "doc_nguon", lambda: [{"ten": "known"}])
        self._stub(kt.mcp_dong_goi, "ten_tep", lambda m: m["ten"] + ".tgz")
        self._stub(kt.mcp_dong_goi, "tep_tu_args",
                   lambda args: next((a.rsplit("/", 1)[-1] for a in (args or []) if "/mcp/" in str(a)), ""))

    def _stub(self, module, name, value):
        self._saved.append((module, name, getattr(module, name)))
        setattr(module, name, value)

    def tearDown(self):
        for module, name, value in reversed(self._saved):
            setattr(module, name, value)
        shutil.rmtree(self._tmp, ignore_errors=True)

    def assertFlags(self, problems, *needles):
        text = "\n".join(problems)
        for needle in needles:
            self.assertIn(needle, text, f"expected a problem mentioning {needle!r}, got:\n{text}")

    def assertClean(self, problems):
        self.assertEqual(problems, [], "\n".join(problems))


class CleanStore(Base):
    def test_valid_store_passes(self):
        self.store.add_pack("naota.demo", connector())
        self.store.add_pack("naota.notes")
        self.store.build()
        self.assertClean(self.store.check())

    def test_cli_prints_green_and_exit_code(self):
        # The real store may be mid-edit; only the output contract is checked here.
        self.store.add_pack("naota.demo", connector())
        self.store.build()
        original = kt.GOC
        kt.GOC = self.store.root
        try:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = kt.main()
        finally:
            kt.GOC = original
        self.assertEqual(code, 0)
        self.assertIn("XANH", out.getvalue())


class PackStructure(Base):
    def test_id_must_match_folder(self):
        folder = self.store.add_pack("naota.demo")
        text = (folder / "naota-pack.yaml").read_text(encoding="utf-8").replace("id: naota.demo", "id: naota.other")
        (folder / "naota-pack.yaml").write_text(text, encoding="utf-8")
        self.store.build()
        self.assertFlags(self.store.check(), "naota.demo: `id`")

    def test_missing_required_fields(self):
        folder = self.store.add_pack("naota.demo")
        (folder / "naota-pack.yaml").write_text("format: wrong\nspec: 2\nid: naota.demo\n", encoding="utf-8")
        self.store.build()
        self.assertFlags(self.store.check(), "`version`", "`name`", "`format`", "`spec`")

    def test_vietnamese_id_rejected_brand_allowed(self):
        self.store.add_pack("naota.cham-soc-khach")
        self.store.add_pack("naota.kiotviet")
        self.store.build()
        problems = self.store.check()
        self.assertFlags(problems, "naota.cham-soc-khach: mã gói phải viết bằng tiếng Anh")
        self.assertNotIn("naota.kiotviet: mã gói", "\n".join(problems))

    def test_declared_connector_file_must_exist(self):
        folder = self.store.add_pack("naota.demo", connector())
        (folder / "connectors" / "demo.json").unlink()
        self.store.build()
        self.assertFlags(self.store.check(), "không có thật (connectors/demo.json)")

    def test_connector_must_be_json(self):
        folder = self.store.add_pack("naota.demo", connector())
        (folder / "connectors" / "demo.json").write_text("{not json", encoding="utf-8")
        self.store.build()
        self.assertFlags(self.store.check(), "không phải JSON hợp lệ")

    def test_connector_required_fields(self):
        con = connector()
        del con["transport"], con["category"]
        self.store.add_pack("naota.demo", con)
        self.store.build()
        self.assertFlags(self.store.check(), "thiếu `transport`", "thiếu `category`")


class ConnectorSafety(Base):
    def _problems(self, **extra):
        self.store.add_pack("naota.demo", connector(**extra))
        self.store.build()
        return self.store.check()

    def test_money_tool_outside_danger(self):
        self.assertFlags(self._problems(tool_meta={"write": ["create_payment"]}), "'create_payment' dính tới TIỀN")

    def test_money_tool_cannot_be_waived(self):
        problems = self._problems(tool_meta={"write": ["refund_order"]}, ghi_da_can_nhac=["refund_order"])
        self.assertFlags(problems, "TIỀN", "`ghi_da_can_nhac` không được chứa tool dính tới tiền")

    def test_destructive_tool_outside_danger(self):
        self.assertFlags(self._problems(tool_meta={"read": ["delete_item"]}), "'delete_item' có tên kiểu xoá")

    def test_destructive_tool_waived_when_reviewed(self):
        self.assertClean(self._problems(tool_meta={"write": ["delete_note_line", "*"]},
                                        ghi_da_can_nhac=["delete_note_line"]))

    def test_short_words_match_only_as_whole_words(self):
        problems = self._problems(tool_meta={"read": ["run_report", "runtime_info", "dropdown_values",
                                                      "create_order", "reorder_list", "buy_domain"]})
        text = "\n".join(problems)
        for caught in ("run_report", "create_order", "buy_domain"):
            self.assertIn(f"'{caught}'", text)
        for spared in ("runtime_info", "dropdown_values", "reorder_list"):
            self.assertNotIn(f"'{spared}'", text)

    def test_known_read_only_names_pass(self):
        self.assertClean(self._problems(tool_meta={"read": ["get_order", "list_invoices", "list_refunds"], "write": ["*"]}))

    def test_wildcards_are_not_tool_names(self):
        self.assertClean(self._problems(tool_meta={"read": ["delete_*"], "write": ["*"]}))

    def test_danger_needs_risk_text(self):
        self.assertFlags(self._problems(tool_meta={"danger": ["delete_item"]}), "câu `risk`")

    def test_unknown_tools_need_a_catch_all(self):
        self.assertFlags(self._problems(tool_meta={"read": ["get_item"], "write": ["create_item"]}), "tool lạ")
        self.assertFlags(self._problems(tool_meta={"read": ["*get_*"], "write": ["*"]}), "khớp ở giữa tên")
        self.assertClean(self._problems(tool_meta={"read": ["get_*", "*_list"], "write": ["*"]}))
        shutil.rmtree(self._tmp)
        Path(self._tmp).mkdir()
        self.store = FakeStore(Path(self._tmp))
        self.assertClean(self._problems(tool_meta={"danger": ["delete_item", "*"]}, risk="Xoá là mất."))

    def test_default_perm_full_rejected(self):
        self.assertFlags(self._problems(default_perm="full"), "`default_perm` không được là full")

    def test_default_perm_safe_allowed(self):
        self.assertClean(self._problems(default_perm="safe"))

    def test_credential_in_url(self):
        self.assertFlags(self._problems(url="https://x.example/mcp?token=abc"), "url chứa thông tin đăng nhập")

    def test_icon_rules(self):
        self.assertFlags(self._problems(icon="/static/logos/x.png"), "icon không được là đường dẫn tuyệt đối")

    def test_svg_icon_rejected(self):
        self.assertFlags(self._problems(icon="assets/logo.svg"), "icon không được là tệp .svg")

    def test_missing_icon_file(self):
        self.assertFlags(self._problems(icon="assets/none.png"), "không thấy tệp icon trong gói")


class OfficialRelease(Base):
    def _problems(self, **extra):
        self.store.add_pack("naota.demo", connector(transport="stdio", url="", **extra))
        self.store.build()
        return self.store.check()

    def test_npx_needs_latest(self):
        self.assertFlags(self._problems(command="npx", args=["-y", "demo-mcp"]), "demo-mcp@latest")

    def test_npx_latest_passes(self):
        self.assertClean(self._problems(command="npx", args=["-y", "demo-mcp@latest"]))

    def test_github_source_rejected(self):
        self.assertFlags(self._problems(command="uvx", args=["--from", "git+https://github.com/a/b", "b"]),
                         "chưa phải bản đã phát hành")

    def test_written_exception_allows_pin(self):
        self.assertClean(self._problems(command="npx", args=["-y", "demo-mcp@1.2.3"],
                                        ngoai_le_ban_chinh_thuc="Naota đọc định dạng của bản 1.2.3"))

    def test_old_commands_shape(self):
        problems = self._problems(command="npx", args=["-y", "demo-mcp@latest"],
                                  lenh_cu=[{"command": "npx"}, {"command": "npx", "args": ["-y", "demo-mcp@latest"]}])
        self.assertFlags(problems, "mỗi mục `lenh_cu` cần có command và args", "`lenh_cu` đang chứa đúng lệnh hiện hành")

    def test_built_mcp_file_must_be_listed(self):
        problems = self._problems(command="npx", ngoai_le_ban_chinh_thuc="tự build",
                                  args=["-y", "--package=https://raw.example/mcp/unknown.tgz", "x"])
        self.assertFlags(problems, "dùng mcp/unknown.tgz")


class Catalog(Base):
    def test_zip_out_of_date(self):
        folder = self.store.add_pack("naota.demo")
        self.store.build()
        (folder / "skills" / "demo" / "SKILL.md").write_text("đã sửa\n", encoding="utf-8")
        (folder / "skills" / "extra.md").write_text("mới\n", encoding="utf-8")
        self.assertFlags(self.store.check(), "có tệp trong zip khác bản trong thư mục nguồn",
                         "bộ tệp trong zip khác thư mục nguồn")

    def test_sha_and_size(self):
        self.store.add_pack("naota.demo")
        self.store.build()
        self.store.index["packs"][0]["download"].update({"sha256": "0" * 64, "size": 1})
        self.store.write_json("index.json", self.store.index)
        self.assertFlags(self.store.check(), "sha256 khác tệp zip", "size khác tệp zip")

    def test_missing_zip_and_folder(self):
        self.store.add_pack("naota.demo")
        self.store.build()
        self.store.index["packs"][0]["download"]["url"] = "dist/none.zip"
        self.store.index["packs"].append({"id": "naota.ghost", "kind": "skill"})
        self.store.write_json("index.json", self.store.index)
        self.assertFlags(self.store.check(), "naota.demo không thấy tệp zip", "naota.ghost không có thư mục gói")

    def test_pack_missing_from_index(self):
        self.store.add_pack("naota.demo")
        self.store.build()
        self.store.index["packs"] = []
        self.store.write_json("index.json", self.store.index)
        self.assertFlags(self.store.check(), "gói naota.demo chưa có mục trong index.json")

    def test_header_and_duplicates(self):
        self.store.add_pack("naota.demo")
        self.store.build()
        self.store.index.update(format="x", format_version=2)
        self.store.index["packs"].append(dict(self.store.index["packs"][0]))
        self.store.write_json("index.json", self.store.index)
        self.assertFlags(self.store.check(), "`format` sai", "`format_version`", "có id bị trùng")

    def test_connector_entry_icon(self):
        self.store.add_pack("naota.demo", connector())
        self.store.build()
        del self.store.index["packs"][0]["icon"]
        self.store.write_json("index.json", self.store.index)
        self.assertFlags(self.store.check(), "cần `icon` cho thẻ trong Kho")

    def test_catalog_icon_location_and_type(self):
        self.store.add_pack("naota.demo", connector())
        self.store.build()
        self.store.index["packs"][0]["icon"] = "https://cdn.example/logo.svg"
        self.store.write_json("index.json", self.store.index)
        self.assertFlags(self.store.check(), "đường dẫn tương đối", "phải nằm trong packs/naota.demo/assets/",
                         "png, webp, jpg", "không thấy tệp icon")


class Upstream(Base):
    def test_upstream_entry_matches_config(self):
        self.store.write_json("theo-goc/naota.bundle.json", {"repo": "owner/repo", "ref": "main", "tach": "naota.bundle-"})
        self.store.add_pack("naota.bundle", entry_extra={"upstream": {
            "repo": "owner/other", "ref": "main", "commit": "abc", "synced": "hôm nay"}})
        self.store.build()
        self.assertFlags(self.store.check(), "repo hoặc ref khác tệp cấu hình", "`commit` phải đủ 40",
                         "`synced` phải là ngày")

    def test_upstream_without_config_and_config_without_entry(self):
        self.store.write_json("theo-goc/naota.lonely.json", {"repo": "a/b", "ref": "main"})
        self.store.add_pack("naota.bundle", entry_extra={"upstream": {"repo": "a/b"}})
        self.store.build()
        self.assertFlags(self.store.check(), "naota.bundle thiếu tệp theo-goc/naota.bundle.json",
                         "theo-goc/naota.lonely.json chưa có mục")

    def test_split_agents(self):
        self.store.write_json("theo-goc/naota.bundle.json", {"repo": "owner/repo", "ref": "main", "tach": "naota.bundle-"})
        self.store.add_pack("naota.bundle", entry_extra={"upstream": {
            "repo": "owner/repo", "ref": "main", "commit": "a" * 40, "synced": "2026-12-01"}})
        self.store.add_pack("naota.bundle-writer", kind="agent", entry_extra={"thuoc_goi": "naota.bundle"})
        self.store.add_pack("naota.stray", kind="skill",
                            entry_extra={"thuoc_goi": "naota.bundle", "upstream": {"repo": "x/y"}})
        self.store.add_pack("naota.orphan", kind="agent", entry_extra={"thuoc_goi": "naota.none"})
        self.store.build()
        problems = "\n".join(self.store.check())
        self.assertNotIn("naota.bundle-writer", problems)
        self.assertIn("naota.stray phải có id bắt đầu bằng `tach`", problems)
        self.assertIn("naota.stray không được mang `upstream`", problems)
        self.assertIn("naota.stray phải có kind là agent", problems)
        self.assertIn("naota.orphan trỏ tới gói gộp không có", problems)


class PlanNamesAndText(Base):
    def test_plan_names_checked(self):
        bad = dict(PLAN_NAMES, providers={"claude": {"Pro Max": "Pro!"}, "other": {}},
                   pending={"claude": {"Pro Max": "?"}})
        self.store.write_json("plan-names.json", bad)
        self.store.add_pack("naota.demo")
        self.store.build()
        self.assertFlags(self.store.check(), "mã `Pro Max` không đúng mẫu", "tên `Pro!` không đúng mẫu",
                         "không biết nhà cung cấp `other`", "vẫn nằm trong pending")

    def test_em_dash_in_manifest(self):
        self.store.add_pack("naota.demo", manifest_extra="license: MIT \u2014 x\n")
        self.store.build()
        self.assertFlags(self.store.check(), "packs/naota.demo/naota-pack.yaml: có ký tự em dash")


SHA = "0e4f6203dba700801f7623ba62771656cf44c46d"
TERMS = ('license_terms:\n  name: "Some Licence"\n  url: "https://example.com/licence"\n'
         '  vi: "Chỉ dùng phi thương mại, không bán lại."\n  en: "Noncommercial only, no resale."\n')


def github_fetch(repo="owner/name", ref=SHA, path="plugin/skills", extra=""):
    return f'fetch:\n  kind: github\n  repo: "{repo}"\n  ref: "{ref}"\n  path: "{path}"\n{extra}'


class FetchAndLicenceTerms(Base):
    """Optional manifest fields read by NAOTA's pack_fetch: `fetch` and `license_terms`."""

    def problems_for(self, extra):
        self.store.add_pack("naota.demo", manifest_extra=extra)
        self.store.build()
        return self.store.check()

    def test_pinned_github_fetch_with_terms_passes(self):
        self.assertClean(self.problems_for(github_fetch(extra="  only: [skill-a, skill-b]\n") + TERMS))

    def test_claude_plugin_fetch_passes(self):
        extra = 'fetch:\n  kind: claude-plugin\n  plugin: "claude-security"\n' \
                '  marketplace: "anthropics/claude-plugins-official"\n'
        self.assertClean(self.problems_for(extra + TERMS))

    def test_github_fetch_needs_owner_slash_name(self):
        self.assertFlags(self.problems_for(github_fetch(repo="just-a-name")), "`fetch.repo`")

    def test_github_fetch_refuses_a_branch_or_short_sha(self):
        self.assertFlags(self.problems_for(github_fetch(ref="main")), "`fetch.ref`")
        shutil.rmtree(self.store.root / "packs" / "naota.demo")
        self.store.index["packs"].clear()
        self.assertFlags(self.problems_for(github_fetch(ref=SHA[:7])), "`fetch.ref`")

    def test_github_fetch_path_must_stay_inside(self):
        for bad in ("../outside", "/abs/skills", "a//b", ""):
            with self.subTest(path=bad):
                shutil.rmtree(self.store.root / "packs" / "naota.demo", ignore_errors=True)
                self.store.index["packs"].clear()
                self.assertFlags(self.problems_for(github_fetch(path=bad)), "`fetch.path`")

    def test_github_fetch_only_must_list_names(self):
        self.assertFlags(self.problems_for(github_fetch(extra="  only: [Bad Name]\n")), "`fetch.only`")

    def test_claude_plugin_only_from_anthropic_marketplace(self):
        extra = 'fetch:\n  kind: claude-plugin\n  plugin: "claude-security"\n  marketplace: "someone/market"\n'
        self.assertFlags(self.problems_for(extra), "`fetch.marketplace`")

    def test_claude_plugin_needs_a_plugin_name(self):
        extra = 'fetch:\n  kind: claude-plugin\n  marketplace: "anthropics/claude-plugins-official"\n'
        self.assertFlags(self.problems_for(extra), "`fetch.plugin`")

    def test_unknown_fetch_kind(self):
        self.assertFlags(self.problems_for('fetch:\n  kind: ftp\n  repo: "a/b"\n'), "`fetch.kind`")

    def test_terms_need_name_and_both_languages(self):
        extra = 'license_terms:\n  name: "X"\n  vi: "Chỉ dùng riêng."\n'
        problems = self.problems_for(extra)
        self.assertFlags(problems, "`license_terms` thiếu `en`")
        self.assertNotIn("thiếu `vi`", "\n".join(problems))

    def test_terms_url_must_be_https(self):
        extra = TERMS.replace("https://example.com/licence", "http://example.com/licence")
        self.assertFlags(self.problems_for(extra), "`license_terms.url`")

    def test_terms_without_url_pass(self):
        extra = "\n".join(line for line in TERMS.splitlines() if "url:" not in line) + "\n"
        self.assertClean(self.problems_for(extra))

    def test_store_packs_that_fetch_are_valid(self):
        # The real packs that ship no third-party files must pass the same two checks.
        wanted = ("naota.gitnexus", "naota.remotion", "naota.claude-security")
        for pid in wanted:
            folder = ROOT / "packs" / pid
            if not folder.is_dir():
                continue
            with self.subTest(pack=pid):
                r = kt.SoLoi()
                man = kt.kiem_manifest(folder, r)
                self.assertEqual(r.loi, [])
                self.assertIn("fetch", man)
                self.assertIn("license_terms", man)
                self.assertFalse((folder / "skills").exists(), "a fetch pack carries no skill files")


class Contract(unittest.TestCase):
    """Names other scripts import from these modules (soi-ban-moi.py, theo-goc.py, tu-catalog.py)."""

    def test_exported_names(self):
        import ban_chinh_thuc
        import luat_ten_tool
        import ten_goi
        for name in ("PHA", "TIEN", "THA", "_khop"):
            self.assertTrue(hasattr(luat_ten_tool, name), name)
        for name in ("LENH", "loi_ban", "goi_tu_lenh", "ten_goc"):
            self.assertTrue(hasattr(ban_chinh_thuc, name), name)
        self.assertEqual(ban_chinh_thuc.LENH, ("npx", "uvx"))
        self.assertTrue(callable(ten_goi.kiem))
        for name in ("GOC", "NGUON", "RA", "dong"):
            self.assertTrue(hasattr(packer, name), name)

    def test_package_spec_parsing(self):
        import ban_chinh_thuc as b
        self.assertEqual(b.goi_tu_lenh("npx", ["-y", "--package=x@latest", "bin"]), "x@latest")
        self.assertEqual(b.goi_tu_lenh("npx", ["-y", "-p", "y@1", "bin"]), "y@1")
        self.assertEqual(b.goi_tu_lenh("uvx", ["--python", "3.12", "tool@latest"]), "tool@latest")
        self.assertEqual(b.goi_tu_lenh("uvx", ["--from=pkg[mcp]==2", "cmd"]), "pkg[mcp]==2")
        self.assertEqual(b.goi_tu_lenh("node", ["x"]), "")
        self.assertEqual(b.ten_goc("@scope/x@1.2"), "@scope/x")
        self.assertEqual(b.ten_goc("x[mcp]==1"), "x[mcp]")


if __name__ == "__main__":
    unittest.main(verbosity=1)

"""GitHub pack <-> GitHub's own MCP release watch (`chinh-chu/github.json`, `tools/chinh_chu.py`).

    NAOTA_OS_DIR=../naota python tests/naota.github/test_chinh_chu_github.py   (no network)

What this guards:
  - the REVIEWED tool set stays cleanly classified by the template, so a template edit that lets
    a reviewed tool slip into the wrong group fails on the pull request, not a day later;
  - the vendor's own label beats the name rules (`hide_issue_comment`, the real case);
  - snapshot variants of one tool merge to the HEAVIEST label;
  - added / removed / relabelled tools and commands are each reported;
  - the on-disk layout (tools grouped by label) round-trips, and the daily run goes red or green
    as it should, with the network replaced by fakes.
"""
from pathlib import Path
import importlib.util, io, json, os, shutil, sys, tarfile, tempfile, unittest  # noqa: E401

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")  # Vietnamese messages on a Windows console

KHO = Path(__file__).resolve().parents[2]
NAOTA = Path(os.environ.get("NAOTA_OS_DIR") or (KHO.parent / "naota")).resolve()
if not (NAOTA / "server" / "mcp_catalog.py").is_file():
    raise SystemExit(f"cannot find the NAOTA checkout at {NAOTA} (set NAOTA_OS_DIR)")
os.environ["NAOTA_OS_DIR"] = str(NAOTA)
os.environ.setdefault("NAOTA_STATE_DIR", tempfile.mkdtemp(prefix="naota-test-github-watch-"))
sys.path.insert(0, str(KHO / "tools"))

import chinh_chu  # noqa: E402 (after the sys.path line)

_spec = importlib.util.spec_from_file_location("soi_ban_moi", KHO / "tools" / "soi-ban-moi.py")
soi = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(soi)
classify = soi._nap_classify()

WATCH = KHO / "chinh-chu" / "github.json"
PACK = KHO / "packs" / "naota.github"
SNAP_DIR = "pkg/github/__toolsnaps__"


def _watch():
    return chinh_chu.doc(WATCH)


def _connector():
    return json.loads((KHO / _watch()["connector"]).read_text(encoding="utf-8"))


def _fake_tarball(files):
    """gzip tarball shaped like GitHub's source download: one `<repo>-<sha>/` top folder."""
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w:gz") as tar:
        for rel, body in files.items():
            data = json.dumps(body).encode()
            info = tarfile.TarInfo("github-github-mcp-server-0f1e2d3/" + rel)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return raw.getvalue()


class PackContract(unittest.TestCase):
    """Fields other code relies on must not drift."""

    def test_manifest(self):
        text = (PACK / "naota-pack.yaml").read_text(encoding="utf-8")
        for line in ("id: naota.github", "format: naota-pack", "connectors: [connectors/github.json]"):
            self.assertIn(line, text)

    def test_connector_behaviour_fields(self):
        con = _connector()
        self.assertEqual(con["id"], "github")
        self.assertEqual(con["transport"], "http")
        self.assertEqual(con["url"], "https://api.githubcopilot.com/mcp/x/all")
        self.assertEqual(con["default_perm"], "readonly")
        self.assertEqual(con["validate"], {"tool": "get_me", "args": {}, "label_paths": ["login"]})
        field = con["auth"]["fields"][0]
        self.assertEqual((con["auth"]["type"], field["key"], field["header"]),
                         ("apikey", "pat", "Authorization: Bearer {pat}"))
        self.assertTrue((PACK / con["icon"]).is_file())
        self.assertNotIn(chr(0x2014), json.dumps(con, ensure_ascii=False))

    def test_watch_file_points_at_this_connector(self):
        d = _watch()
        self.assertEqual(d["connector"], "packs/naota.github/connectors/github.json")
        self.assertEqual(d["repo"], "github/github-mcp-server")
        self.assertEqual(d["snapshots"], SNAP_DIR)


class ReviewedSet(unittest.TestCase):
    def test_structure_is_valid(self):
        self.assertEqual(chinh_chu.loi_cau_truc(_watch()), [])

    def test_every_reviewed_tool_is_classified_cleanly(self):
        d, con = _watch(), _connector()
        names = sorted(set(d["tools"]) | set(d.get("tool_chi_o_ban_tu_xa") or []))
        red, guessed = soi.soi_ten(classify, con, "github", names, d["tools"])
        self.assertEqual(red, [])
        self.assertEqual(guessed, [], "a reviewed tool is only read because of a name guess")

    def test_vendor_write_labels_never_land_in_read(self):
        d, con = _watch(), _connector()
        leaked = [t for t, lab in d["tools"].items()
                  if lab in ("write", "destructive") and classify(con, t, {}) == "read"]
        self.assertEqual(leaked, [])

    def test_v2_4_2_tools_have_the_reviewed_class(self):
        # Reviewed 2026-12-22. run_automation was the case that forced this: GitHub marks it
        # destructive, while the name rules alone filed it under read.
        con = _connector()
        want = {
            "danger": ["run_automation", "create_automation", "create_automation_group",
                       "update_automation", "add_automation_to_group", "delete_automation",
                       "remove_automation_from_group", "pull_request_artifact_write",
                       "update_code_scanning_alert", "update_dependabot_alert",
                       "update_secret_scanning_alert", "enable_pull_request_auto_merge"],
            "read": ["pull_request_artifact_read", "get_automation", "get_automation_group",
                     "get_automation_revision", "list_automations", "list_automation_groups",
                     "list_automation_revisions", "list_available_automation_tools",
                     "list_available_automation_triggers", "list_code_quality_findings",
                     "get_automations_configuration_for_repository", "get_copilot_task_status"],
            "write": ["update_issue_status"],
        }
        for cls, tools in want.items():
            for t in tools:
                self.assertEqual(classify(con, t, {}), cls, t)
                self.assertIn(t, _watch()["tools"], f"{t} missing from the reviewed set")
        self.assertIn("list_available_automation_triggers", con["ghi_da_can_nhac"])

    def test_per_command_tools_match_call_rules(self):
        d, con = _watch(), _connector()
        tracked = chinh_chu.lenh_can_theo_doi(con)
        # v2.1.0 (2026-11-04) brought the fourth one, issue_artifact_write.
        self.assertEqual(tracked, dict.fromkeys(
            ["discussion_comment_write", "issue_artifact_write", "label_write", "projects_write"],
            "method"))
        self.assertEqual(set(d.get("lenh") or {}), set(tracked))
        for tool, commands in d["lenh"].items():
            rule = con["call_rules"][tool]
            declared = set()
            for key in ("read_values", "write_values", "danger_values"):
                declared.update(rule.get(key) or [])
            self.assertEqual(set(commands) - declared, set(), tool)
            for c in commands:
                if "delete" in c:
                    self.assertEqual(classify(con, tool, {"method": c}), "danger", (tool, c))


class VendorLabels(unittest.TestCase):
    EMPTY = {"id": "x", "tool_meta": {}}

    def test_annotation_to_label(self):
        cases = [
            (None, "?"),
            ({}, "?"),
            ({"destructiveHint": True}, "?"),
            ({"readOnlyHint": True}, "read"),
            ({"readOnlyHint": False}, "write"),  # a missing destructiveHint is NOT read as destructive
            ({"readOnlyHint": False, "destructiveHint": False}, "write"),
            ({"readOnlyHint": False, "destructiveHint": True}, "destructive"),
        ]
        for ann, want in cases:
            self.assertEqual(chinh_chu.nhan_tu_chu_thich(ann), want, ann)

    def test_vendor_write_label_beats_harmless_name(self):
        red, _ = soi.soi_ten(classify, self.EMPTY, "x", ["hide_issue_comment"],
                             {"hide_issue_comment": "write"})
        self.assertEqual(len(red), 1)
        self.assertIn("KHÔNG chỉ đọc", red[0])

    def test_no_label_leaves_only_name_rules(self):
        red, _ = soi.soi_ten(classify, self.EMPTY, "x", ["hide_issue_comment"], {})
        self.assertEqual(red, [])

    def test_destructive_label_on_write_tool_is_red_unless_reviewed(self):
        con = {"id": "x", "tool_meta": {"write": ["label_write"]}}
        red, _ = soi.soi_ten(classify, con, "x", ["label_write"], {"label_write": "destructive"})
        self.assertEqual(len(red), 1)
        self.assertIn("PHÁ HUỶ", red[0])
        con["ghi_da_can_nhac"] = ["label_write"]
        red, _ = soi.soi_ten(classify, con, "x", ["label_write"], {"label_write": "destructive"})
        self.assertEqual(red, [])

    def test_name_rule_still_fires_without_labels(self):
        con = {"id": "x", "tool_meta": {"write": ["label_write"]}, "ghi_da_can_nhac": ["label_write"]}
        red, _ = soi.soi_ten(classify, con, "x", ["remove_reaction"], {})
        self.assertEqual(len(red), 1)


class ReleaseReader(unittest.TestCase):
    def setUp(self):
        self._real = chinh_chu._tai_ve
        self.urls = []

    def tearDown(self):
        chinh_chu._tai_ve = self._real

    def _serve(self, files):
        def fake(url, timeout):
            self.urls.append(url)
            return _fake_tarball(files)
        chinh_chu._tai_ve = fake

    def test_variants_merge_to_heaviest_and_commands_union(self):
        s = SNAP_DIR + "/"
        self._serve({
            s + "list_branches.snap": {"name": "list_branches", "annotations": {"readOnlyHint": True}},
            s + "list_branches_output.snap": {"name": "list_branches"},
            s + "x.snap": {"name": "x", "annotations": {"readOnlyHint": False},
                           "inputSchema": {"properties": {"method": {"enum": ["delete", "create"]}}}},
            s + "x_output.snap": {"name": "x", "inputSchema": {
                "properties": {"method": {"enum": ["archive", "create"]}}}},
            s + "x_ff_flag.snap": {"name": "x", "annotations": {"readOnlyHint": False,
                                                                "destructiveHint": True}},
            s + "nameless.snap": {"annotations": {"readOnlyHint": True}},
            "docs/README.snap": {"name": "outside_folder"},
            "README.md": {"name": "not_a_snapshot"},
        })
        tools, commands = chinh_chu.bo_tool("github/github-mcp-server", "v9.9.9", SNAP_DIR,
                                            {"x": "method"})
        self.assertEqual(tools, {"list_branches": "read", "x": "destructive"})
        self.assertEqual(commands, {"x": ["archive", "create", "delete"]})
        self.assertEqual(self.urls, ["https://codeload.github.com/github/github-mcp-server"
                                     "/tar.gz/refs/tags/v9.9.9"])

    def test_empty_snapshot_folder_raises(self):
        self._serve({"README.md": {"name": "x"}})
        with self.assertRaises(RuntimeError):
            chinh_chu.bo_tool("github/github-mcp-server", "v1", SNAP_DIR)

    def test_latest_tag_from_redirect(self):
        real = chinh_chu._dia_chi_cuoi
        try:
            chinh_chu._dia_chi_cuoi = lambda url, timeout: (
                "https://github.com/github/github-mcp-server/releases/tag/v2.1.0")
            self.assertEqual(chinh_chu.ban_moi_nhat("github/github-mcp-server"), "v2.1.0")
            chinh_chu._dia_chi_cuoi = lambda url, timeout: "https://github.com/o/r/releases"
            with self.assertRaises(RuntimeError):
                chinh_chu.ban_moi_nhat("o/r")
        finally:
            chinh_chu._dia_chi_cuoi = real


class Differences(unittest.TestCase):
    def test_tool_set_difference(self):
        added, removed, relabelled = chinh_chu.khac_biet(
            {"a": "read", "b": "write", "c": "read"}, {"a": "read", "b": "destructive", "d": "write"})
        self.assertEqual((added, removed, relabelled), (["d"], ["c"], ["b"]))
        tools = _watch()["tools"]
        self.assertEqual(chinh_chu.khac_biet(tools, dict(tools)), ([], [], []))

    def test_command_difference(self):
        lines = chinh_chu.khac_biet_lenh({"x": ["create", "delete"]}, {"x": ["archive", "create"]})
        self.assertEqual(len(lines), 2)
        self.assertIn("archive", lines[0])
        self.assertIn("delete", lines[1])
        reviewed = _watch().get("lenh") or {}
        self.assertEqual(chinh_chu.khac_biet_lenh(reviewed, reviewed), [])


class WatchFileFormat(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="naota-watch-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_round_trip_keeps_everything(self):
        d = _watch()
        out = self.tmp / "github.json"
        chinh_chu.ghi(out, d)
        self.assertEqual(chinh_chu.doc(out), d)
        on_disk = json.loads(out.read_text(encoding="utf-8"))
        self.assertTrue(all(isinstance(v, list) for v in on_disk["tools"].values()))
        self.assertLessEqual(set(on_disk["tools"]), set(chinh_chu.NHAN))

    def test_flat_layout_is_still_read(self):
        flat = dict(json.loads(WATCH.read_text(encoding="utf-8")), tools={"a": "read", "b": "write"})
        p = self.tmp / "flat.json"
        p.write_text(json.dumps(flat), encoding="utf-8")
        self.assertEqual(chinh_chu.doc(p)["tools"], {"a": "read", "b": "write"})

    def test_bad_files_are_named(self):
        d = _watch()
        self.assertTrue(any("repo" in x for x in chinh_chu.loi_cau_truc(
            dict(d, repo="https://github.com/github/github-mcp-server"))))
        self.assertTrue(any("không tồn tại" in x for x in chinh_chu.loi_cau_truc(
            dict(d, connector="packs/naota.github/connectors/khong-co.json"))))
        self.assertTrue(any("`tools`" in x for x in chinh_chu.loi_cau_truc(
            dict(d, tools={"a": "maybe"}))))
        self.assertTrue(any("`da_soat`" in x for x in chinh_chu.loi_cau_truc(dict(d, da_soat=""))))
        p = self.tmp / "twice.json"
        p.write_text(json.dumps(dict(json.loads(WATCH.read_text(encoding="utf-8")),
                                     tools={"read": ["a"], "write": ["a"]})), encoding="utf-8")
        self.assertNotEqual(chinh_chu.loi_cau_truc(chinh_chu.doc(p)), [])


class DailyRun(unittest.TestCase):
    """`soi_chinh_chu` with the network replaced by the reviewed set itself."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="naota-watch-run-"))
        self.copy = self.tmp / "github.json"
        shutil.copyfile(WATCH, self.copy)
        self._saved = (chinh_chu.cac_tep, chinh_chu.ban_moi_nhat, chinh_chu.bo_tool)
        chinh_chu.cac_tep = lambda: [self.copy]
        d = _watch()
        self.release = (dict(d["tools"]), {k: list(v) for k, v in (d.get("lenh") or {}).items()})
        chinh_chu.ban_moi_nhat = lambda repo: "v9.0.0"
        chinh_chu.bo_tool = lambda repo, tag, snaps, lenh_can=None: self.release

    def tearDown(self):
        chinh_chu.cac_tep, chinh_chu.ban_moi_nhat, chinh_chu.bo_tool = self._saved
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_same_tools_on_a_new_tag_is_green(self):
        red, warnings, count = soi.soi_chinh_chu(classify)
        self.assertEqual((red, count), ([], 1))
        self.assertEqual([w for w in warnings if "chưa đọc được" in w], [], warnings)

    def test_new_tool_is_red_then_stored_after_review(self):
        self.release[0]["get_new_thing"] = "read"
        red, warnings, _ = soi.soi_chinh_chu(classify)
        self.assertEqual(warnings, [])
        self.assertEqual(len(red), 1)
        self.assertIn("get_new_thing", red[0])
        red, _, _ = soi.soi_chinh_chu(classify, ghi_da_soat=True)
        self.assertEqual(red, [])
        stored = chinh_chu.doc(self.copy)
        self.assertEqual(stored["da_soat"], "v9.0.0")
        self.assertEqual(stored["tools"].get("get_new_thing"), "read")
        # The real watch file is untouched.
        self.assertNotIn("get_new_thing", _watch()["tools"])

    def test_misclassified_tool_blocks_storing(self):
        self.release[0]["get_thing_done"] = "write"
        red, _, _ = soi.soi_chinh_chu(classify, ghi_da_soat=True)
        self.assertTrue(any("get_thing_done" in x and "KHÔNG chỉ đọc" in x for x in red), red)
        self.assertNotIn("get_thing_done", chinh_chu.doc(self.copy)["tools"])


if __name__ == "__main__":
    sys.exit(0 if unittest.main(exit=False, verbosity=1).result.wasSuccessful() else 1)

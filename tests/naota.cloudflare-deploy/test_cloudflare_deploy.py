"""Contract tests for the naota.cloudflare-deploy pack (plugin + skill).

    python tests/naota.cloudflare-deploy/test_cloudflare_deploy.py

No network, no Node, no NAOTA checkout needed: `mcp_store`, `coding_store` and the process runner
are replaced by fakes, so nothing is ever spawned and no real connection is read. What is pinned:

* the three tool names, their min_mode, and every schema property and `required` list;
* plugin.yaml and naota-pack.yaml point at what the code really provides;
* the pure helpers (name patterns, timeout clamp, output masking and trimming, config summary);
* the guard order of each tool (no Full access, path outside the brain, bad names);
* the exact Wrangler argv each tool would run, including the Pages create-then-retry path.
"""
import asyncio
import importlib.util
import inspect
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path

import yaml

STORE = Path(__file__).resolve().parents[2]
PACK = STORE / "packs" / "naota.cloudflare-deploy"
PLUGIN_DIR = PACK / "plugins" / "cloudflare-deploy"
SKILL = PACK / "skills" / "deploy-cloudflare" / "SKILL.md"
TOOL_NAME_RE = r"^[a-z][a-z0-9_]{0,63}$"   # same rule as plugins_host._TOOL_RE in NAOTA core


# --- fakes for the NAOTA modules the plugin imports lazily -------------------------------------

class FakeConnections:
    """Stands in for mcp_store: a list of connections plus their secrets."""

    def __init__(self):
        self.rows, self.secrets = [], {}

    def list_connections(self):
        return [dict(r) for r in self.rows]

    def connection_secrets(self, cid):
        return dict(self.secrets.get(cid) or {})


FAKE_STORE = FakeConnections()
FAKE_CODING = types.SimpleNamespace(folders=[])


def _install_fakes():
    store_mod = types.ModuleType("mcp_store")
    store_mod.list_connections = FAKE_STORE.list_connections
    store_mod.connection_secrets = FAKE_STORE.connection_secrets
    coding_mod = types.ModuleType("coding_store")
    coding_mod.danh_sach_thu_muc = lambda brain="": [dict(f) for f in FAKE_CODING.folders]
    sys.modules["mcp_store"] = store_mod
    sys.modules["coding_store"] = coding_mod


def _load_plugin():
    _install_fakes()
    spec = importlib.util.spec_from_file_location("naota_cf_deploy_plugin", PLUGIN_DIR / "plugin.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


plugin = _load_plugin()


class Recorder:
    """Collects register_tool calls the way NAOTA's plugin context does."""

    def __init__(self, vault_root=None):
        self.vault_root = vault_root
        self.tools = {}

    def register_tool(self, name, description, handler, schema=None, min_mode="readonly",
                      emoji="", **_rest):
        self.tools[name] = {"description": description, "handler": handler, "schema": schema,
                            "min_mode": min_mode, "emoji": emoji}


class FakeRunner:
    """Replaces plugin.run: records argv and answers from a queue of Outcomes."""

    def __init__(self, *answers):
        self.calls, self.answers = [], list(answers)

    async def __call__(self, argv, cwd, env, timeout):
        self.calls.append({"argv": list(argv), "cwd": Path(cwd), "env": dict(env),
                           "timeout": timeout})
        if self.answers:
            return self.answers.pop(0)
        return plugin.Outcome(0, "Deployed to https://demo.acc.workers.dev ok", False, 1.0)


def call(handler, args, ctx):
    return asyncio.run(handler(args, ctx))


TOKEN = "tok-test-not-real-0123456789"


def use_connection(perm="full", token=TOKEN, account_id="", **extra):
    row = {"id": "c1", "connector_id": "cloudflare", "label": "Chinh", "perm": perm, **extra}
    FAKE_STORE.rows = [row]
    FAKE_STORE.secrets = {"c1": {"api_token": token, "account_id": account_id}}


# --- registration and manifests ----------------------------------------------------------------

class Registration(unittest.TestCase):
    def setUp(self):
        self.ctx = Recorder()
        plugin.register(self.ctx)

    def test_tool_names_and_levels(self):
        self.assertEqual(set(self.ctx.tools), {"cf_deploy_check", "cf_worker_deploy",
                                               "cf_pages_deploy"})
        levels = {n: t["min_mode"] for n, t in self.ctx.tools.items()}
        self.assertEqual(levels, {"cf_deploy_check": "readonly", "cf_worker_deploy": "full",
                                  "cf_pages_deploy": "full"})
        for name, tool in self.ctx.tools.items():
            self.assertRegex(name, TOOL_NAME_RE)
            self.assertTrue(callable(tool["handler"]))
            self.assertTrue(inspect.iscoroutinefunction(tool["handler"]), name)
            self.assertTrue(tool["description"].strip())
            self.assertNotIn("\u2014", tool["description"])

    def test_schemas(self):
        expect = {
            "cf_deploy_check": ({"path": "string", "account": "string", "timeout_s": "number"},
                                None),
            "cf_worker_deploy": ({"path": "string", "env": "string", "dry_run": "boolean",
                                  "install": "boolean", "account": "string",
                                  "timeout_s": "number"}, ["path"]),
            "cf_pages_deploy": ({"path": "string", "project_name": "string", "branch": "string",
                                 "account": "string", "timeout_s": "number"},
                                ["path", "project_name"]),
        }
        for name, (props, required) in expect.items():
            schema = self.ctx.tools[name]["schema"]
            self.assertEqual(schema["type"], "object", name)
            got = {k: v["type"] for k, v in schema["properties"].items()}
            self.assertEqual(got, props, name)
            for prop in schema["properties"].values():
                self.assertTrue(prop.get("description"), name)
            self.assertEqual(schema.get("required"), required, name)

    def test_plugin_yaml_matches_code(self):
        manifest = yaml.safe_load((PLUGIN_DIR / "plugin.yaml").read_text(encoding="utf-8"))
        self.assertEqual(manifest["slug"], "cloudflare-deploy")
        self.assertEqual(manifest["min_mode"], "full")
        self.assertIs(manifest["enabled"], True)
        self.assertEqual(manifest["hooks"], [])
        self.assertEqual(sorted(manifest["tools"]), sorted(self.ctx.tools))

    def test_pack_manifest(self):
        manifest = yaml.safe_load((PACK / "naota-pack.yaml").read_text(encoding="utf-8"))
        self.assertEqual(manifest["id"], "naota.cloudflare-deploy")
        self.assertEqual(manifest["format"], "naota-pack")
        self.assertEqual(manifest["provides"]["plugins"], ["plugins/cloudflare-deploy"])
        self.assertEqual(manifest["provides"]["skills"], ["skills/deploy-cloudflare"])
        for rel in manifest["provides"]["plugins"] + manifest["provides"]["skills"]:
            self.assertTrue((PACK / rel).is_dir(), rel)

    def test_skill_front_matter(self):
        # NAOTA reads this header with a real YAML parser and silently drops it when it is
        # broken (an unquoted ": " inside the description is enough), so parse it strictly.
        text = SKILL.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\n"))
        front = yaml.safe_load(text.split("---", 2)[1])
        self.assertIsInstance(front, dict)
        self.assertEqual(front["name"], "Deploy lên Cloudflare")
        self.assertEqual(front["group"], "Lập trình")
        self.assertLessEqual(len(front["description"]), 150)
        self.assertLessEqual(len(front["description_en"]), 150)
        for tool in ("cf_deploy_check", "cf_worker_deploy", "cf_pages_deploy"):
            self.assertIn(tool, text)
        self.assertNotIn("\u2014", text)


# --- pure helpers ------------------------------------------------------------------------------

class Helpers(unittest.TestCase):
    def test_name_patterns(self):
        ok_names = ["trang-ban-hang", "a", "x" * 58, "9web"]
        bad_names = ["", "-dau", "Hoa", "co dau", "x" * 59, "a_b", "a;b"]
        for n in ok_names:
            self.assertTrue(plugin.PAGES_NAME_RE.match(n), n)
        for n in bad_names:
            self.assertFalse(plugin.PAGES_NAME_RE.match(n), n)
        self.assertTrue(plugin.BRANCH_RE.match("feature/new-page_1.2"))
        self.assertFalse(plugin.BRANCH_RE.match("-x"))
        self.assertFalse(plugin.BRANCH_RE.match("a&b"))
        self.assertFalse(plugin.BRANCH_RE.match("b" * 101))
        self.assertTrue(plugin.ENV_NAME_RE.match("staging_2"))
        self.assertFalse(plugin.ENV_NAME_RE.match("st.ag"))
        self.assertFalse(plugin.ENV_NAME_RE.match("e" * 65))

    def test_wait_seconds(self):
        self.assertEqual(plugin.wait_seconds({}), 600)
        self.assertEqual(plugin.wait_seconds(None), 600)
        self.assertEqual(plugin.wait_seconds({"timeout_s": 5}), 30)
        self.assertEqual(plugin.wait_seconds({"timeout_s": 5000}), 900)
        self.assertEqual(plugin.wait_seconds({"timeout_s": "120.7"}), 120)
        self.assertEqual(plugin.wait_seconds({"timeout_s": "abc"}), 600)

    def test_clean_output_masks_and_trims(self):
        self.assertEqual(plugin.clean_output("\x1b[32mxong\x1b[0m " + TOKEN, TOKEN),
                         "xong " + plugin.TOKEN_MASK)
        long_text = "A" * 3000 + "B" * 4000 + "C" * 3000
        out = plugin.clean_output(long_text, "")
        self.assertTrue(out.startswith("A" * 2000))
        self.assertTrue(out.endswith("C" * 3000))
        self.assertIn("2000", out)               # how many characters were dropped
        self.assertLess(len(out), len(long_text))
        self.assertEqual(plugin.clean_output("  ngắn  ", ""), "ngắn")

    def test_report_shape(self):
        good = plugin.report(plugin.Outcome(0, "see https://a-b.x.workers.dev/p and "
                                               "https://z.pages.dev " + TOKEN, False, 2.5),
                             TOKEN, step="s")
        self.assertEqual(list(good)[:3], ["ok", "exit_code", "seconds"])
        self.assertTrue(good["ok"])
        self.assertEqual(good["step"], "s")
        self.assertEqual(good["urls"], ["https://a-b.x.workers.dev/p", "https://z.pages.dev"])
        self.assertNotIn(TOKEN, good["output"])
        late = plugin.report(plugin.Outcome(None, "", True, 600.0), TOKEN)
        self.assertFalse(late["ok"])
        self.assertIn("error", late)
        self.assertNotIn("urls", late)
        failed = plugin.report(plugin.Outcome(1, "boom", False, 1.0), "")
        self.assertEqual((failed["ok"], failed["exit_code"], "error" in failed), (False, 1, False))

    def test_config_lookup_and_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertIsNone(plugin.find_config(root))
            (root / "wrangler.toml").write_text('name = "toml-site"\nmain = "src/a.js"\n'
                                                'compatibility_date = "2026-01-02"\n',
                                                encoding="utf-8")
            self.assertEqual(plugin.find_config(root).name, "wrangler.toml")
            self.assertEqual(plugin.summarize_config(root / "wrangler.toml"),
                             {"name": "toml-site", "main": "src/a.js",
                              "compatibility_date": "2026-01-02"})
            (root / "wrangler.jsonc").write_text(
                '{\n  // tĩnh\n  "name": "site",\n  "assets": {"directory": "./public"},\n'
                '  "compatibility_date": "2026-09-01"\n}\n', encoding="utf-8")
            self.assertEqual(plugin.find_config(root).name, "wrangler.jsonc")   # jsonc first
            self.assertEqual(plugin.summarize_config(root / "wrangler.jsonc"),
                             {"name": "site", "compatibility_date": "2026-09-01",
                              "assets": "./public"})
            (root / "wrangler.json").write_text("{ not json", encoding="utf-8")
            self.assertEqual(plugin.summarize_config(root / "wrangler.json"), {})
            (root / "wrangler.json").write_text("[1, 2]", encoding="utf-8")
            self.assertEqual(plugin.summarize_config(root / "wrangler.json"), {})

    def test_missing_project_detection(self):
        self.assertTrue(plugin.pages_project_missing("error code: 8000007"))
        self.assertTrue(plugin.pages_project_missing("Project not found"))
        self.assertTrue(plugin.pages_project_missing("Could not find project x"))
        # Texts copied from the code of wrangler 4.90.0 and 4.177.0.
        self.assertTrue(plugin.pages_project_missing('✘ [ERROR] The Pages project "site" does not exist.\nMaybe you'))
        self.assertTrue(plugin.pages_project_missing('Project "site" does not exist.'))
        self.assertTrue(plugin.pages_project_missing('The project you specified does not exist: "site".'))
        self.assertFalse(plugin.pages_project_missing('The directory "dist" does not exist.'))
        self.assertFalse(plugin.pages_project_missing("Authentication error [code: 10000]"))
        self.assertFalse(plugin.pages_project_missing(None))

    def test_child_env_is_allowlisted(self):
        os.environ["NAOTA_TEST_SECRET_KEY"] = "must-not-leak"
        try:
            env = plugin.child_env(TOKEN, "acc-1")
        finally:
            del os.environ["NAOTA_TEST_SECRET_KEY"]
        self.assertNotIn("NAOTA_TEST_SECRET_KEY", env)
        self.assertEqual(env["CLOUDFLARE_API_TOKEN"], TOKEN)
        self.assertEqual(env["CLOUDFLARE_ACCOUNT_ID"], "acc-1")
        self.assertEqual(env["CI"], "true")
        self.assertEqual(env["WRANGLER_SEND_METRICS"], "false")
        self.assertIn("PATH", env)
        bare = plugin.child_env("", "")
        self.assertNotIn("CLOUDFLARE_API_TOKEN", bare)
        self.assertNotIn("CLOUDFLARE_ACCOUNT_ID", bare)
        allowed = {k.upper() for k in plugin._PASS_THROUGH_ENV} | {k.upper() for k in
                                                                     plugin._FIXED_ENV}
        for key in bare:
            self.assertIn(key.upper(), allowed, key)


# --- connections and paths ---------------------------------------------------------------------

class Connections(unittest.TestCase):
    def tearDown(self):
        FAKE_STORE.rows, FAKE_STORE.secrets = [], {}

    def test_none_connected(self):
        FAKE_STORE.rows = [{"id": "g", "connector_id": "github"},
                           {"id": "off", "connector_id": "cloudflare", "enabled": False}]
        conn, problem = plugin.pick_connection("")
        self.assertIsNone(conn)
        self.assertTrue(problem)

    def test_pick_by_name_default_first(self):
        FAKE_STORE.rows = [
            {"id": "a", "connector_id": "cloudflare", "label": "Shop A"},
            {"id": "b", "connector_id": "cloudflare", "label": "Shop B", "is_default": True},
            {"id": "c", "connector_id": "cloudflare", "slug": "ban-hang"},
        ]
        self.assertEqual(plugin.pick_connection("")[0]["id"], "b")
        self.assertEqual(plugin.pick_connection(" shop a ")[0]["id"], "a")
        self.assertEqual(plugin.pick_connection("BAN-HANG")[0]["id"], "c")
        self.assertEqual(plugin.pick_connection("c")[0]["id"], "c")
        conn, problem = plugin.pick_connection("khong-co")
        self.assertIsNone(conn)
        self.assertIn("Shop A", problem)
        FAKE_STORE.rows = FAKE_STORE.rows[:1]
        self.assertEqual(plugin.pick_connection(None)[0]["id"], "a")

    def test_full_access_and_credentials(self):
        self.assertEqual(plugin.full_access_problem({"perm": "full"}), "")
        self.assertEqual(plugin.full_access_problem({}), "")
        self.assertIn("readonly", plugin.full_access_problem({"perm": "readonly"}))
        use_connection(token="  " + TOKEN + " ", account_id=" acc ")
        self.assertEqual(plugin.read_credentials({"id": "c1"}), (TOKEN, "acc"))
        self.assertEqual(plugin.read_credentials({"id": "other"}), ("", ""))


class Paths(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.brain, self.work, self.outside = base / "brain", base / "work", base / "outside"
        for d in (self.brain / "projects" / "web", self.work / "app", self.outside):
            d.mkdir(parents=True)
        FAKE_CODING.folders = [{"duong_dan": str(self.work)}, {"broken": True}]
        self.ctx = Recorder(vault_root=str(self.brain))

    def tearDown(self):
        FAKE_CODING.folders = []
        self.tmp.cleanup()

    def test_allowed_roots_order(self):
        roots = plugin.allowed_roots(self.ctx)
        self.assertEqual(roots, [self.brain.resolve(), self.work.resolve()])

    def test_resolve(self):
        folder, problem = plugin.resolve_project(self.ctx, "projects/web")
        self.assertEqual((folder, problem), ((self.brain / "projects" / "web").resolve(), ""))
        folder, problem = plugin.resolve_project(self.ctx, str(self.work / "app"))
        self.assertEqual(folder, (self.work / "app").resolve())
        for bad in ("", None, str(self.outside), "../outside", "projects/khong-co"):
            folder, problem = plugin.resolve_project(self.ctx, bad)
            self.assertIsNone(folder, bad)
            self.assertTrue(problem, bad)

    def test_no_brain_at_all(self):
        FAKE_CODING.folders = []
        folder, problem = plugin.resolve_project(Recorder(vault_root=None), "x")
        self.assertIsNone(folder)
        self.assertTrue(problem)


# --- tool flows with a fake runner -------------------------------------------------------------

class ToolFlows(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.brain = Path(self.tmp.name) / "brain"
        self.site = self.brain / "projects" / "site"
        self.site.mkdir(parents=True)
        (self.site / "wrangler.jsonc").write_text('{"name": "site", "main": "src/i.js"}',
                                                  encoding="utf-8")
        self.ctx = Recorder(vault_root=str(self.brain))
        self._saved = (plugin.run, plugin.npx_path)
        plugin.npx_path = lambda: "/fake/npx"
        use_connection()

    def tearDown(self):
        plugin.run, plugin.npx_path = self._saved
        FAKE_STORE.rows, FAKE_STORE.secrets = [], {}
        self.tmp.cleanup()

    def runner(self, *answers):
        fake = FakeRunner(*answers)
        plugin.run = fake
        return fake

    def test_no_node(self):
        plugin.npx_path = lambda: None
        fake = self.runner()
        for handler in (plugin.tool_worker_deploy, plugin.tool_pages_deploy):
            out = call(handler, {"path": "projects/site", "project_name": "site"}, self.ctx)
            self.assertEqual(out["ok"], False)
            self.assertIn("Node.js", out["error"])
        self.assertEqual(fake.calls, [])

    def test_worker_needs_full_access_unless_dry_run(self):
        use_connection(perm="readonly")
        fake = self.runner()
        out = call(plugin.tool_worker_deploy, {"path": "projects/site"}, self.ctx)
        self.assertFalse(out["ok"])
        self.assertEqual(fake.calls, [])
        out = call(plugin.tool_worker_deploy, {"path": "projects/site", "dry_run": True},
                   self.ctx)
        self.assertTrue(out["ok"])
        self.assertEqual(fake.calls[0]["argv"],
                         ["/fake/npx", "--yes", "wrangler@4", "deploy", "--dry-run"])

    def test_worker_deploy_argv_and_reply(self):
        fake = self.runner()
        out = call(plugin.tool_worker_deploy,
                   {"path": "projects/site", "env": "staging", "timeout_s": 100}, self.ctx)
        call_ = fake.calls[0]
        self.assertEqual(call_["argv"],
                         ["/fake/npx", "--yes", "wrangler@4", "deploy", "--env", "staging"])
        self.assertEqual(call_["cwd"], self.site.resolve())
        self.assertEqual(call_["timeout"], 100)
        self.assertEqual(call_["env"]["CLOUDFLARE_API_TOKEN"], TOKEN)
        for key in ("ok", "exit_code", "seconds", "dry_run", "dir", "config", "account", "name",
                    "main", "urls", "output"):
            self.assertIn(key, out)
        self.assertEqual((out["dry_run"], out["config"], out["account"], out["name"]),
                         (False, "wrangler.jsonc", "Chinh", "site"))
        self.assertEqual(out["urls"], ["https://demo.acc.workers.dev"])

    def test_worker_rejects_bad_input(self):
        fake = self.runner()
        out = call(plugin.tool_worker_deploy, {"path": "projects/site", "env": "a b"}, self.ctx)
        self.assertFalse(out["ok"])
        (self.site / "wrangler.jsonc").unlink()
        out = call(plugin.tool_worker_deploy, {"path": "projects/site"}, self.ctx)
        self.assertFalse(out["ok"])
        self.assertIn("wrangler.toml", out["error"])
        out = call(plugin.tool_worker_deploy, {"path": str(Path(self.tmp.name))}, self.ctx)
        self.assertFalse(out["ok"])
        use_connection(token="")
        (self.site / "wrangler.json").write_text("{}", encoding="utf-8")
        out = call(plugin.tool_worker_deploy, {"path": "projects/site"}, self.ctx)
        self.assertFalse(out["ok"])
        self.assertEqual(fake.calls, [])

    def test_worker_installs_packages_first(self):
        (self.site / "package.json").write_text("{}", encoding="utf-8")
        (self.site / "package-lock.json").write_text("{}", encoding="utf-8")
        saved_which = plugin.shutil.which
        plugin.shutil.which = lambda name: "/fake/" + name
        try:
            fake = self.runner()
            call(plugin.tool_worker_deploy, {"path": "projects/site"}, self.ctx)
            self.assertEqual(fake.calls[0]["argv"], ["/fake/npm", "ci", "--no-audit", "--no-fund"])
            self.assertEqual(fake.calls[1]["argv"][-1], "deploy")
            fake = self.runner(plugin.Outcome(1, "npm ERR!", False, 3.0))
            out = call(plugin.tool_worker_deploy, {"path": "projects/site"}, self.ctx)
            self.assertEqual((out["ok"], out["step"]), (False, "npm ci"))
            self.assertIn("hint", out)
            self.assertEqual(len(fake.calls), 1)
            fake = self.runner()
            call(plugin.tool_worker_deploy, {"path": "projects/site", "install": False}, self.ctx)
            self.assertEqual(len(fake.calls), 1)
            (self.site / "node_modules").mkdir()
            fake = self.runner()
            call(plugin.tool_worker_deploy, {"path": "projects/site"}, self.ctx)
            self.assertEqual(len(fake.calls), 1)
        finally:
            plugin.shutil.which = saved_which

    def test_pages_guards(self):
        fake = self.runner()
        use_connection(perm="safe")
        out = call(plugin.tool_pages_deploy,
                   {"path": "projects/site", "project_name": "site", "dry_run": True}, self.ctx)
        self.assertFalse(out["ok"])                      # Pages has no dry run: always Full
        use_connection()
        empty = self.brain / "projects" / "empty"
        empty.mkdir()
        out = call(plugin.tool_pages_deploy, {"path": "projects/empty", "project_name": "x"},
                   self.ctx)
        self.assertFalse(out["ok"])
        for args in ({"project_name": "Có Dấu"}, {"project_name": ""},
                     {"project_name": "site", "branch": "x&y"}):
            out = call(plugin.tool_pages_deploy, {"path": "projects/site", **args}, self.ctx)
            self.assertFalse(out["ok"], args)
        self.assertEqual(fake.calls, [])

    def test_pages_deploy_defaults_to_main(self):
        fake = self.runner()
        out = call(plugin.tool_pages_deploy, {"path": "projects/site", "project_name": " Site "},
                   self.ctx)
        self.assertEqual(fake.calls[0]["argv"],
                         ["/fake/npx", "--yes", "wrangler@4", "pages", "deploy", ".",
                          "--project-name", "site", "--commit-dirty=true", "--branch", "main"])
        self.assertEqual((out["project_name"], out["branch"], out["project_created"]),
                         ("site", "main", False))
        self.assertIn("account", out)
        self.assertIn("dir", out)

    def test_pages_creates_missing_project_then_retries(self):
        fake = self.runner(plugin.Outcome(1, "Project not found [code: 8000007]", False, 1.0))
        out = call(plugin.tool_pages_deploy,
                   {"path": "projects/site", "project_name": "site", "branch": "preview"},
                   self.ctx)
        argvs = [c["argv"][3:] for c in fake.calls]
        self.assertEqual(argvs[1], ["pages", "project", "create", "site",
                                    "--production-branch", "main"])
        self.assertEqual(argvs[0], argvs[2])
        self.assertEqual(len(argvs), 3)
        self.assertTrue(out["project_created"])
        self.assertEqual(out["branch"], "preview")

        fake = self.runner(plugin.Outcome(1, "Project not found", False, 1.0),
                           plugin.Outcome(1, "cannot create " + TOKEN, False, 1.0))
        out = call(plugin.tool_pages_deploy, {"path": "projects/site", "project_name": "site"},
                   self.ctx)
        self.assertEqual((out["ok"], out["step"], out["project_name"]),
                         (False, "pages project create", "site"))
        self.assertNotIn(TOKEN, out["output"])
        self.assertEqual(len(fake.calls), 2)

    def test_pages_creates_project_with_the_newer_wrangler_wording(self):
        fake = self.runner(plugin.Outcome(1, 'The Pages project "site" does not exist.', False, 1.0))
        out = call(plugin.tool_pages_deploy, {"path": "projects/site", "project_name": "site"}, self.ctx)
        self.assertEqual([c["argv"][3:6] for c in fake.calls][1], ["pages", "project", "create"])
        self.assertTrue(out["project_created"])

    def test_pages_other_failure_does_not_create(self):
        fake = self.runner(plugin.Outcome(1, "Authentication error [code: 10000]", False, 1.0))
        out = call(plugin.tool_pages_deploy, {"path": "projects/site", "project_name": "site"},
                   self.ctx)
        self.assertEqual(len(fake.calls), 1)
        self.assertFalse(out["ok"])
        self.assertFalse(out["project_created"])

    def test_check_reports_without_spawning_real_tools(self):
        saved = (plugin.shutil.which, plugin.run_blocking)
        plugin.shutil.which = lambda name: "/fake/" + name
        plugin.run_blocking = lambda *a, **k: plugin.Outcome(0, "v22.1.0\n", False, 0.1)
        try:
            fake = self.runner(plugin.Outcome(0, "You are logged in " + TOKEN, False, 2.0))
            out = call(plugin.tool_deploy_check, {"path": "projects/site"}, self.ctx)
            self.assertEqual(out["node"], "v22.1.0")
            self.assertEqual(out["connection"], {"name": "Chinh", "perm": "full",
                                                 "deploy_allowed": True,
                                                 "account_id_set": False})
            self.assertEqual(out["project"]["config"], "wrangler.jsonc")
            self.assertFalse(out["project"]["has_package_json"])
            self.assertEqual(out["project"]["name"], "site")
            self.assertTrue(out["ok"])
            self.assertEqual(fake.calls[0]["argv"][-1], "whoami")
            self.assertNotIn(TOKEN, out["whoami"]["output"])

            use_connection(perm="readonly", account_id="acc")
            out = call(plugin.tool_deploy_check, {"path": "/somewhere/else"}, self.ctx)
            self.assertFalse(out["connection"]["deploy_allowed"])
            self.assertTrue(out["connection"]["account_id_set"])
            self.assertIn("project_error", out)

            use_connection(token="")
            out = call(plugin.tool_deploy_check, {}, self.ctx)
            self.assertIn("error", out)
            self.assertNotIn("ok", out)

            plugin.shutil.which = lambda name: None
            out = call(plugin.tool_deploy_check, {}, self.ctx)
            self.assertEqual((out["node"], out["connection"]), (None, None))
            self.assertIn("error", out)
        finally:
            plugin.shutil.which, plugin.run_blocking = saved


if __name__ == "__main__":
    unittest.main(verbosity=1)

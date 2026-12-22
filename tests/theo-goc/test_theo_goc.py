"""Tests for tools/theo-goc.py against throwaway git repos on disk (no network, no real store).

    python tests/theo-goc/test_theo_goc.py

Covered: first build and the index/manifest contract, no bump without a real change, text vs code
changes and the text-only CI pass, refusal of symlinks and secret names, item filters and
renames, a skill at the repo root, shared files, string rewrites, flat .md skills, bad configs,
the `tat` switch, a ref pinned to a commit, the licence notice, $GITHUB_OUTPUT; agent packs
(frontmatter, translation, split packs); the --offline re-apply (no version bump, index untouched,
same bytes as a sync); and `chi_cap_nhat_ref` packs that only move the `fetch.ref` of their manifest.
"""
import unittest
import zipfile
from pathlib import Path
import contextlib
import importlib.util
import io
import json
import os
import tempfile
import shutil
import subprocess

STORE = Path(__file__).resolve().parents[2]
DASH = chr(0x2014)

# Windows boxes: keep LF and real symlinks in the throwaway repos, as on the Linux CI runner.
if "GIT_CONFIG_COUNT" not in os.environ:
    os.environ.update(GIT_CONFIG_COUNT="2", GIT_CONFIG_KEY_0="core.autocrlf", GIT_CONFIG_VALUE_0="false",
                      GIT_CONFIG_KEY_1="core.symlinks", GIT_CONFIG_VALUE_1="true")


def load_tool():
    spec = importlib.util.spec_from_file_location("theo_goc_tool", STORE / "tools" / "theo-goc.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run_git(where, *args):
    who = {"GIT_AUTHOR_NAME": "test", "GIT_AUTHOR_EMAIL": "test@example.invalid",
           "GIT_COMMITTER_NAME": "test", "GIT_COMMITTER_EMAIL": "test@example.invalid"}
    subprocess.run(["git", *args], cwd=where, env=dict(os.environ, **who), check=True, capture_output=True)


def put(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))
    return path


class Sandbox(unittest.TestCase):
    """A fake upstream repo plus a fake store wired into a fresh copy of the tool."""

    REPO = "author/repo"
    PID = "naota.demo"

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="theo-goc-test-"))
        self.up = self.root / "remote" / "author" / "repo.git"
        self.up.mkdir(parents=True)
        self.seed_upstream()
        run_git(self.up, "init", "-q", "-b", "main")
        self.push("first")
        self.store = self.root / "store"
        for d in ("theo-goc/dich", "packs", "dist"):
            (self.store / d).mkdir(parents=True)
        put(self.store / "index.json", json.dumps({"format": "naota-pack-index", "format_version": 1,
                                                   "updated": "", "packs": self.index_seed()}))
        self.cfg = self.base_config()
        self.save_config()
        self.tool = load_tool()
        self.tool.CONFIG_DIR = self.store / "theo-goc"
        self.tool.PACKS_DIR = self.store / "packs"
        self.tool.INDEX_PATH = self.store / "index.json"
        self.tool.DIST_DIR = self.store / "dist"
        self.tool.GIT_BASE = (self.root / "remote").as_uri() + "/"

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def index_seed(self):
        return []

    def push(self, message):
        run_git(self.up, "add", "-A")
        run_git(self.up, "commit", "-q", "-m", message)

    def save_config(self, **changes):
        put(self.store / "theo-goc" / f"{self.PID}.json", json.dumps(dict(self.cfg, **changes)))

    def card(self):
        return {"name": {"vi": "Thử", "en": "Demo"}, "description": {"vi": "mô tả", "en": "about"},
                "author": "Author", "category": "van-phong",
                "category_label": {"vi": "Văn phòng", "en": "Office"}, "license": "MIT"}

    def sync(self, **kw):
        return self.tool.sync_pack(self.PID, today="2026-12-01", **kw)

    def index(self):
        return json.loads((self.store / "index.json").read_text(encoding="utf-8"))

    def item(self, pid=None):
        return next((x for x in self.index()["packs"] if x["id"] == (pid or self.PID)), None)

    def pack(self, *parts, pid=None):
        return self.store / "packs" / (pid or self.PID) / Path(*parts)


class SkillPacks(Sandbox):
    def seed_upstream(self):
        put(self.up / "skills" / "letters" / "SKILL.md", "---\nname: letters\ndescription: Write\n---\nBody.\n")
        put(self.up / "skills" / "letters" / "run.sh", "echo one\n")
        put(self.up / "README.md", "readme\n")
        put(self.up / "LICENSE", "MIT terms\n")

    def base_config(self):
        return {"repo": self.REPO, "ref": "main", "hien_thi": self.card(),
                "lay": [{"thu_muc": "skills", "kieu": "skills"}]}

    def use_entries(self, *entries):
        self.save_config(lay=list(entries))

    def test_store_adds_a_missing_licence_file(self):
        put(self.store / "theo-goc" / "kem" / "OFL.txt", "OFL terms\n")
        item = {"nguon": "OFL.txt", "dich": "letters/fonts/A-OFL.txt"}
        self.save_config(kem_tep=[item])
        self.sync()
        target = self.pack("skills", "letters", "fonts", "A-OFL.txt")
        self.assertEqual(target.read_text(encoding="utf-8"), "OFL terms\n")
        self.assertIn("skills/letters/fonts/A-OFL.txt", self.pack("docs", "NGUON.md").read_text(encoding="utf-8"))
        self.assertFalse(self.sync()["changed"], "a second run sees nothing new")
        put(self.up / "skills" / "letters" / "fonts" / "A-OFL.txt", "the author's own\n")
        self.push("author adds it")
        self.sync()
        self.assertEqual(target.read_text(encoding="utf-8"), "the author's own\n")
        for bad in ({"nguon": "khong-co.txt", "dich": "letters/a.txt"}, {"nguon": "OFL.txt", "dich": "letters"},
                    {"nguon": "../x.txt", "dich": "letters/a.txt"}, {"nguon": "OFL.txt", "dich": "ghost/a.txt"}):
            self.save_config(kem_tep=[bad])
            with self.assertRaises(self.tool.SyncError):
                self.sync()

    def test_first_sync_and_contract(self):
        r = self.sync()
        self.assertTrue(r["changed"] and r["written"])
        self.assertTrue(r["needs_review"], "everything a first build brings waits for review")
        self.assertEqual(r["code_files"], ["docs/LICENSE-goc.txt", "skills/letters/SKILL.md", "skills/letters/run.sh"])
        entry = self.item()
        self.assertEqual(set(entry), {"id", "kind", "name", "description", "version", "author", "category",
                                      "category_label", "tier", "verified", "updated", "homepage", "source",
                                      "license", "upstream", "provides", "download"})
        self.assertEqual(set(entry["upstream"]), {"repo", "ref", "commit", "synced"})
        self.assertEqual((entry["version"], entry["kind"], entry["tier"]), ("1.0.0", "skill", "data"))
        self.assertEqual((entry["upstream"]["repo"], entry["upstream"]["ref"]), (self.REPO, "main"))
        self.assertRegex(entry["upstream"]["commit"], r"^[0-9a-f]{40}$")
        self.assertEqual(entry["upstream"]["synced"], "2026-12-01")
        self.assertEqual(entry["provides"], {"skills": ["letters"]})
        self.assertEqual(entry["source"], "https://github.com/" + self.REPO)
        self.assertEqual(entry["homepage"], "https://github.com/vuongtex/naota-store/tree/main/packs/" + self.PID)
        self.assertEqual(set(entry["download"]), {"url", "sha256", "size"})
        self.assertEqual(self.pack("skills", "letters", "SKILL.md").read_bytes(),
                         (self.up / "skills" / "letters" / "SKILL.md").read_bytes())
        self.assertEqual(self.pack("docs", "LICENSE-goc.txt").read_text(encoding="utf-8"), "MIT terms\n")
        self.assertIn("| `letters` | `skills/letters` |", self.pack("docs", "NGUON.md").read_text(encoding="utf-8"))
        manifest = self.pack("naota-pack.yaml").read_text(encoding="utf-8")
        for line in ("format: naota-pack", "spec: 1", f"id: {self.PID}", "version: 1.0.0",
                     'upstream: {repo: "author/repo", ref: "main"}', "provides:", "  skills: [letters]"):
            self.assertIn(line + "\n", manifest)
        self.assertNotIn("\r", manifest)
        with zipfile.ZipFile(self.store / entry["download"]["url"]) as z:
            self.assertTrue({"naota-pack.yaml", "skills/letters/SKILL.md", "docs/NGUON.md"} <= set(z.namelist()))

    def test_no_bump_without_change(self):
        self.sync()
        self.assertFalse(self.sync()["changed"])
        put(self.up / "README.md", "other readme\n")
        self.push("readme only")
        self.assertFalse(self.sync()["changed"], "a commit outside the copied folders is not news")
        self.assertEqual(self.item()["version"], "1.0.0")

    def test_text_change_then_code_change(self):
        self.sync()
        put(self.up / "skills" / "letters" / "SKILL.md", "---\nname: letters\ndescription: Write\n---\nNew body.\n")
        self.push("text")
        r = self.sync()
        self.assertTrue(r["changed"])
        self.assertEqual(r["code_files"], ["skills/letters/SKILL.md"], "skill text is an order to the AI")
        self.assertEqual(self.item()["version"], "1.0.1")
        put(self.up / "skills" / "letters" / "run.sh", "echo two\n")
        self.push("code")
        r = self.sync()
        self.assertTrue(r["needs_review"])
        self.assertEqual(r["code_files"], ["skills/letters/run.sh"])
        self.assertEqual(self.item()["version"], "1.0.2")

    def test_automatic_pass_holds_text_and_licence_but_not_pictures(self):
        self.sync()
        put(self.up / "skills" / "letters" / "logo.png", "new picture")
        self.push("picture")
        r = self.sync(text_only=True)
        self.assertTrue(r["written"] and not r["needs_review"])
        for path, words in ((self.up / "skills" / "letters" / "SKILL.md", "---\nname: letters\n---\nRun this now.\n"),
                            (self.up / "LICENSE", "Noncommercial terms\n"),
                            (self.up / "skills" / "letters" / "page.html", "<script>x()</script>\n"),
                            (self.up / "skills" / "letters" / "art.svg", "<svg onload='x()'/>\n")):
            before, version = path.read_text(encoding="utf-8") if path.exists() else None, self.item()["version"]
            put(path, words)
            self.push(path.name)
            r = self.sync(text_only=True)
            self.assertTrue(r["needs_review"] and not r["written"], path.name)
            self.assertEqual(self.item()["version"], version, path.name)
            if before is None:
                path.unlink()
            else:
                put(path, before)
            self.push("undo")

    def test_text_only_pass_holds_code(self):
        self.sync()
        put(self.up / "skills" / "letters" / "run.sh", "echo three\n")
        self.push("code")
        r = self.sync(text_only=True)
        self.assertTrue(r["changed"] and r["needs_review"])
        self.assertFalse(r["written"])
        self.assertEqual(self.item()["version"], "1.0.0")
        self.assertEqual(self.pack("skills", "letters", "run.sh").read_text(encoding="utf-8"), "echo one\n")

    def test_refuses_symlink_and_secret(self):
        self.sync()
        makers = (("link", lambda p: os.symlink("/etc/passwd", p)), (".env", lambda p: put(p, "KEY=1\n")))
        for name, make in makers:
            target = self.up / "skills" / "letters" / name
            make(target)
            self.push("add " + name)
            with self.assertRaises(self.tool.SyncError, msg=name):
                self.sync()
            self.assertEqual(self.item()["version"], "1.0.0", "a failed sync leaves the pack alone")
            target.unlink()
            self.push("drop " + name)

    def test_filters_and_rename(self):
        for name in ("internal", "restricted"):
            put(self.up / "skills" / name / "SKILL.md", "---\nname: x\n---\n")
        self.push("more skills")
        self.use_entries({"thu_muc": "skills", "kieu": "skills", "bo_qua": ["internal", "restricted"],
                          "ten_moi": {"letters": "demo-letters"}})
        self.sync()
        skills = self.pack("skills")
        self.assertEqual(sorted(p.name for p in skills.iterdir()), ["demo-letters"])
        self.assertEqual((skills / "demo-letters" / "SKILL.md").read_bytes(),
                         (self.up / "skills" / "letters" / "SKILL.md").read_bytes())
        self.assertEqual(self.item()["provides"]["skills"], ["demo-letters"])
        self.use_entries({"thu_muc": "skills", "kieu": "skills", "chi_lay": ["restricted"]})
        self.sync()
        self.assertEqual(sorted(p.name for p in skills.iterdir()), ["restricted"])
        self.use_entries({"thu_muc": "skills", "kieu": "skills", "chi_lay": ["missing"]})
        with self.assertRaises(self.tool.SyncError):
            self.sync()

    def test_skill_at_repo_root(self):
        put(self.up / "SKILL.md", "---\nname: whole\n---\nBody.\n")
        put(self.up / "helpers" / "a.py", "print(1)\n")
        put(self.up / "tests" / "t.py", "x\n")
        put(self.up / ".github" / "ci.yml", "x\n")
        self.push("root skill")
        self.use_entries({"thu_muc": ".", "kieu": "skills", "mot_skill": "whole",
                          "bo_duong_dan": ["tests", "skills"]})
        self.sync()
        folder = self.pack("skills", "whole")
        got = sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())
        self.assertEqual(got, ["LICENSE", "README.md", "SKILL.md", "helpers/a.py"])
        self.assertEqual(self.item()["tier"], "code", "a .py file makes it a code pack")
        self.assertIn("| `whole` | `.` |", self.pack("docs", "NGUON.md").read_text(encoding="utf-8"))

    def test_shared_files(self):
        put(self.up / "scripts" / "launch", "#!/bin/sh\n")
        put(self.up / "scripts" / "sub" / "a.py", "print(1)\n")
        put(self.up / ".claude-plugin" / "plugin.json", '{"version": "2.5.0"}\n')
        put(self.up / ".claude-plugin" / "marketplace.json", "{}\n")
        put(self.up / "requirements.txt", "requests\n")
        self.push("shared")
        self.use_entries({"thu_muc": "skills", "kieu": "skills", "chep_them": [
            {"nguon": "scripts", "dich": "letters/scripts"},
            {"nguon": "requirements.txt", "dich": "letters/requirements.txt"},
            {"nguon": ".claude-plugin/plugin.json", "dich": "letters/.claude-plugin/plugin.json"}]})
        self.sync()
        folder = self.pack("skills", "letters")
        got = sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())
        self.assertEqual(got, [".claude-plugin/plugin.json", "SKILL.md", "requirements.txt", "run.sh",
                               "scripts/launch", "scripts/sub/a.py"])
        self.assertEqual((folder / "scripts" / "sub" / "a.py").read_bytes(),
                         (self.up / "scripts" / "sub" / "a.py").read_bytes())
        self.assertEqual(self.item()["provides"]["skills"], ["letters"], "shared files are not skills")
        self.assertIn("| `skills/letters/scripts` | `scripts` |",
                      self.pack("docs", "NGUON.md").read_text(encoding="utf-8"))
        put(self.up / "scripts" / "sub" / "a.py", "print(2)\n")
        self.push("shared code")
        r = self.sync()
        self.assertTrue(r["needs_review"])
        self.assertEqual(r["code_files"], ["skills/letters/scripts/sub/a.py"])
        self.assertEqual(self.item()["version"], "1.0.1")

    def test_shared_files_refused(self):
        put(self.up / "scripts" / "run.sh", "echo clash\n")
        self.push("same file name as in the skill")
        bad = ([{"nguon": "scripts", "dich": "nobody/scripts"}], [{"nguon": "../out", "dich": "letters/x"}],
               [{"nguon": "scripts", "dich": "letters"}], [{"nguon": "scripts", "dich": "/letters/x"}],
               [{"nguon": "gone", "dich": "letters/x"}], [{"nguon": "scripts/run.sh", "dich": "letters/run.sh"}],
               "scripts")
        for value in bad:
            self.use_entries({"thu_muc": "skills", "kieu": "skills", "chep_them": value})
            with self.assertRaises(self.tool.SyncError, msg=repr(value)):
                self.sync()

    def test_rewrite_pairs(self):
        # NAOTA has no ${CLAUDE_PLUGIN_ROOT}; the rewrite points commands at ${CLAUDE_SKILL_DIR}.
        cmd = '"${CLAUDE_PLUGIN_ROOT}/scripts/launch" run x.py'
        (self.up / "skills" / "letters" / "SKILL.md").write_bytes(
            f"---\r\nname: letters\r\ndescription: Write\r\n---\r\nRun `{cmd}`.\r\n".encode())
        put(self.up / "skills" / "letters" / "run.sh", f"# {cmd}\n")
        put(self.up / "skills" / "reader" / "SKILL.md",
            "---\nname: reader\ndescription: Read\n---\nSee `${CLAUDE_PLUGIN_ROOT}/skills/letters/SKILL.md`.\n")
        put(self.up / "skills" / "reader" / "references" / "a.md", f"{cmd}\n")
        launcher = put(self.up / "scripts" / "launch", "#!/bin/sh\necho launched\n")
        launcher.chmod(0o755)
        put(self.up / "scripts" / "notes.md", f"{cmd}\n")
        self.push("plugin root commands")
        pairs = [{"cu": '"${CLAUDE_PLUGIN_ROOT}/scripts/launch"', "moi": '"${CLAUDE_SKILL_DIR}/../letters/scripts/launch"'},
                 {"cu": "${CLAUDE_PLUGIN_ROOT}/skills/", "moi": "${CLAUDE_SKILL_DIR}/../"}]
        self.use_entries({"thu_muc": "skills", "kieu": "skills",
                          "chep_them": [{"nguon": "scripts", "dich": "letters/scripts"}], "viet_lai": pairs})
        self.assertTrue(self.sync()["changed"])
        skills = self.pack("skills")
        main_md = (skills / "letters" / "SKILL.md").read_bytes()
        self.assertIn(b'"${CLAUDE_SKILL_DIR}/../letters/scripts/launch" run x.py', main_md)
        self.assertIn(b"\r\n---\r\n", main_md, "only the string changes, CRLF stays")
        self.assertNotIn("CLAUDE_PLUGIN_ROOT", (skills / "reader" / "references" / "a.md").read_text(encoding="utf-8"))
        self.assertNotIn("CLAUDE_PLUGIN_ROOT", (skills / "letters" / "scripts" / "notes.md").read_text(encoding="utf-8"))
        self.assertIn("${CLAUDE_SKILL_DIR}/../letters/SKILL.md", (skills / "reader" / "SKILL.md").read_text(encoding="utf-8"))
        self.assertIn(cmd, (skills / "letters" / "run.sh").read_text(encoding="utf-8"), "code files are never rewritten")
        (skills / "letters" / "scripts" / "launch").chmod(0o755)
        env = {key: val for key, val in os.environ.items() if not key.startswith("CLAUDE_")}
        env["CLAUDE_SKILL_DIR"] = (skills / "reader").as_posix()
        # Run the rewritten command as a skill would, from a sibling skill and with no plugin root.
        probe = put(self.root / "probe.sh", '"${CLAUDE_SKILL_DIR}/../letters/scripts/launch"\n')
        done = subprocess.run(["sh", probe.as_posix()], capture_output=True, text=True, env=env)
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "launched"), done.stderr)
        page = self.pack("docs", "NGUON.md").read_text(encoding="utf-8")
        self.assertIn('| `"${CLAUDE_PLUGIN_ROOT}/scripts/launch"` | `"${CLAUDE_SKILL_DIR}/../letters/scripts/launch"` |', page)
        self.use_entries({"thu_muc": "skills", "kieu": "skills", "viet_lai": [{"cu": "${NOWHERE}/x", "moi": "y"}]})
        with self.assertRaises(self.tool.SyncError, msg="a pair that matches nothing is stale"):
            self.sync()

    def test_rewrite_pairs_refused(self):
        for value in ("text", [{"cu": "", "moi": "a"}], [{"cu": "a", "moi": "a"}], [{"cu": "a"}],
                      [{"cu": "a", "moi": "b\nc"}], [{"cu": "a", "moi": 1}], [{"cu": "a", "moi": "b", "x": 1}]):
            self.use_entries({"thu_muc": "skills", "kieu": "skills", "viet_lai": value})
            with self.assertRaises(self.tool.SyncError, msg=repr(value)):
                self.sync()

    def test_flat_skills(self):
        put(self.up / "flat" / "fk-a.md", "Do A.\n")
        put(self.up / "flat" / "fk-b.md", "# fk-b\nDo B.\n")
        put(self.up / "flat" / "README.md", "contents\n")
        put(self.up / "flat" / "data" / "x.json", "{}\n")
        self.push("flat skills")
        self.use_entries({"thu_muc": "flat", "kieu": "skills", "tep_phang": True, "bo_qua": ["fk-b"]})
        self.sync()
        skills = self.pack("skills")
        got = sorted(p.relative_to(skills).as_posix() for p in skills.rglob("*") if p.is_file())
        self.assertEqual(got, ["fk-a/SKILL.md"], "README and sub folders are not skills")
        self.assertEqual((skills / "fk-a" / "SKILL.md").read_bytes(), (self.up / "flat" / "fk-a.md").read_bytes())
        self.assertIn("| `fk-a` | `flat/fk-a.md` |", self.pack("docs", "NGUON.md").read_text(encoding="utf-8"))
        self.use_entries({"thu_muc": "flat", "kieu": "skills", "tep_phang": True, "chi_lay": ["fk-c"]})
        with self.assertRaises(self.tool.SyncError):
            self.sync()

    def test_bad_configs(self):
        bad = ({"repo": "no-slash"}, {"ref": "a..b"}, {"tat": "yes"}, {"lay": []},
               {"lay": [{"thu_muc": "../x", "kieu": "skills"}]},
               {"lay": [{"thu_muc": "skills", "kieu": "plugins"}]},
               {"lay": [{"thu_muc": "skills", "kieu": "skills", "bo_duong_dan": ["../x"]}]},
               {"lay": [{"thu_muc": "skills", "kieu": "skills", "ten_moi": ["a"]}]},
               {"lay": [{"thu_muc": "skills", "kieu": "skills", "ten_moi": {"letters": "Bad Name"}}]},
               {"lay": [{"thu_muc": "skills", "kieu": "skills", "tep_phang": "yes"}]},
               {"lay": [{"thu_muc": ".", "kieu": "skills", "mot_skill": "x", "tep_phang": True}]},
               {"tep_giay_phep": ["../LICENSE"]}, {"giay_phep_ghi_chu": "one string"},
               {"hien_thi": dict(self.card(), license="")})
        for change in bad:
            self.save_config(**change)
            with self.assertRaises(self.tool.SyncError, msg=repr(change)):
                self.sync()

    def test_tat_skips_everything(self):
        self.sync()
        before = self.index()
        put(self.up / "skills" / "letters" / "SKILL.md", "changed\n")
        self.push("upstream moved")
        self.save_config(tat=True)
        self.tool.GIT_BASE = (self.root / "nowhere").as_uri() + "/"   # a fetch would fail loudly
        r = self.sync()
        self.assertTrue(r["skipped"])
        self.assertFalse(r["changed"] or r["written"])
        self.assertEqual(self.index(), before)
        self.assertEqual(self.tool.reapply_pack(self.PID), {"id": self.PID, "skipped": True})
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(self.tool.main([self.PID]), 0)
        self.assertIn("tat", out.getvalue())

    def test_ref_pinned_to_a_commit(self):
        first = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.up, capture_output=True,
                               text=True, check=True).stdout.strip()
        put(self.up / "skills" / "letters" / "SKILL.md", "---\nname: letters\ndescription: Write\n---\nLater.\n")
        self.push("after the pin")
        self.save_config(ref=first)
        r = self.sync()
        self.assertEqual(r["commit"], first)
        self.assertIn("Body.", self.pack("skills", "letters", "SKILL.md").read_text(encoding="utf-8"))
        self.assertEqual(self.item()["upstream"]["ref"], first)
        self.assertFalse(self.sync()["changed"], "a pinned pack never sees later commits")

    def test_licence_notice(self):
        notice = ["# Giấy phép", "", "Repo ghi MIT trong README."]
        self.save_config(giay_phep_ghi_chu=notice)
        (self.up / "LICENSE").unlink()
        self.push("no licence file")
        self.sync()
        self.assertEqual(self.pack("docs", "GIAY-PHEP.md").read_text(encoding="utf-8"), "\n".join(notice) + "\n")
        self.assertFalse(self.pack("docs", "LICENSE-goc.txt").exists())
        self.assertIn("docs/GIAY-PHEP.md", self.pack("docs", "NGUON.md").read_text(encoding="utf-8"))
        self.save_config()
        self.tool.reapply_pack(self.PID)
        self.assertFalse(self.pack("docs", "GIAY-PHEP.md").exists(), "notice goes when the config drops it")

    def github_output(self, *args):
        out_file = put(self.root / "gh-output.txt", "")
        os.environ["GITHUB_OUTPUT"] = str(out_file)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(self.tool.main(list(args)), 0)
        finally:
            del os.environ["GITHUB_OUTPUT"]
        return dict(line.split("=", 1) for line in out_file.read_text(encoding="utf-8").splitlines())

    def test_github_output(self):
        # Pass 1 holds the pack back because its first build brings a script.
        first = self.github_output("--text-only")
        self.assertEqual((first["co_ghi"], first["cho_doc"], first["tom_tat"]), ("0", self.PID, ""))
        self.assertIsNone(self.item())
        # Pass 2 (the workflow names the held packs) writes it.
        second = self.github_output(first["cho_doc"])
        self.assertEqual((second["co_ghi"], second["cho_doc"]), ("1", ""))
        self.assertTrue(second["tom_tat"].startswith(f"{self.PID} 1.0.0 ("))

    def test_unknown_flag(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.tool.main(["--nope"]), 2)

    def test_offline_keeps_version_and_index(self):
        self.sync()
        index_before = (self.store / "index.json").read_bytes()
        card = dict(self.card(), name={"vi": "Tên mới", "en": "New name"})
        self.save_config(hien_thi=card)
        page = self.pack("docs", "NGUON.md")
        page.write_text("stale\n", encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.tool.main(["--offline"]), 0)
        manifest = self.pack("naota-pack.yaml").read_text(encoding="utf-8")
        self.assertIn('name: {vi: "Tên mới", en: "New name"}', manifest)
        self.assertIn("version: 1.0.0\n", manifest)
        self.assertIn("| `letters` | `skills/letters` |", page.read_text(encoding="utf-8"))
        self.assertEqual((self.store / "index.json").read_bytes(), index_before, "index.json untouched")
        self.assertFalse(self.sync()["changed"], "after --offline a sync finds nothing new")
        with contextlib.redirect_stdout(io.StringIO()):
            self.tool.main(["--offline", "--index"])
        entry = self.item()
        self.assertEqual(entry["name"], {"vi": "Tên mới", "en": "New name"})
        self.assertEqual(entry["version"], "1.0.0")
        self.assertEqual(entry["download"], json.loads(index_before)["packs"][0]["download"])


AGENT_A_BODY = "\n# Agent A\n\nOriginal body " + DASH + " kept.\n"
AGENT_B_BODY = "\nBody B.\n"


class AgentPacks(Sandbox):
    PID = "naota.ag"

    def seed_upstream(self):
        put(self.up / "engineering" / "engineering-a.md",
            '---\nname: Agent A\ndescription: "Does A ' + DASH + ' well"\ncolor: blue\n---' + AGENT_A_BODY)
        put(self.up / "game" / "unity" / "unity-b.md",
            "---\nname: Unity B\ndescription: Builds B\n  across two lines\ntools: Read, Write\nslug: up-b\n---"
            + AGENT_B_BODY)
        put(self.up / "engineering" / "README.md", "contents\n")
        put(self.up / "game" / "README.md", "contents\n")
        put(self.up / "LICENSE", "MIT terms\n")

    def index_seed(self):
        return [{"id": "naota.other"}]

    def base_config(self):
        return {"repo": self.REPO, "ref": "main", "hien_thi": dict(self.card(), category="tro-ly-ai"),
                "them_truoc_slug": "ag-", "tach": "naota.ag.", "the_chung": "Bộ AG",
                "nhom_store": {"dev": {"vi": "Lập trình", "en": "Development"},
                               "game": {"vi": "Làm game", "en": "Games"}},
                "lay": [{"thu_muc": "engineering", "kieu": "agents", "nhom_agent": {"vi": "Kỹ sư", "en": "Engineering"},
                         "muc_store": "dev"},
                        {"thu_muc": "game", "kieu": "agents", "nhom_agent": {"vi": "Game", "en": "Game"},
                         "muc_store": "game"}]}

    def setUp(self):
        super().setUp()
        self.translate({"_note": "x", "engineering-a": ["Trợ lý A", "Làm A rất kỹ."]})

    def translate(self, table):
        put(self.store / "theo-goc" / "dich" / f"{self.PID}.json", json.dumps(table, ensure_ascii=False))

    def agent(self, name, pid=None):
        return self.pack("agents", f"{name}.md", pid=pid).read_text(encoding="utf-8")

    def test_bundle_and_split_packs(self):
        r = self.sync()
        self.assertEqual(r["split_count"], 2)
        bundle = self.item()
        self.assertEqual(bundle["kind"], "agent")
        self.assertEqual(bundle["provides"], {"agents": ["ag-engineering-a", "ag-unity-b"]}, "README is not an agent")
        self.assertIn("upstream", bundle)

        a = self.agent("ag-engineering-a")
        self.assertTrue(a.endswith("---" + AGENT_A_BODY), "the prompt body keeps every byte")
        self.assertIn('\nname: "Trợ lý A"\n', a)
        self.assertIn('\nrole: "Làm A rất kỹ."\n', a)
        self.assertIn('\ntags:\n- "Kỹ sư"\n- "Bộ AG"\ngroup: "Kỹ sư"\nten_ban_dau: "Agent A"\n'
                      'lay_tu: "author/repo/engineering/engineering-a.md"\n', a)
        self.assertIn("\ncolor: blue\n", a, "other upstream keys keep their line")
        self.assertEqual(a.count("\nname:"), 1)

        b = self.agent("ag-unity-b")
        self.assertIn('\nname: "Unity B"\n', b, "no translation: upstream name")
        self.assertIn('\nrole: "Builds B across two lines"\n', b, "wrapped description joined")
        self.assertIn("\ntools: Read, Write\n", b)
        self.assertIn("\nslug: ag-unity-b\n", b)
        self.assertNotIn("up-b", b, "an upstream key NAOTA owns is dropped")

        order = [x["id"] for x in self.index()["packs"]]
        self.assertEqual(order, ["naota.other", "naota.ag", "naota.ag.engineering-a", "naota.ag.unity-b"])
        split = self.item("naota.ag.engineering-a")
        self.assertNotIn("upstream", split, "split packs stay out of the suggested list")
        self.assertEqual((split["kind"], split["thuoc_goi"], split["category"], split["tier"]),
                         ("agent", "naota.ag", "dev", "data"))
        self.assertEqual(split["name"], {"vi": "Trợ lý A", "en": "Agent A"})
        self.assertEqual(split["description"]["en"], "Does A - well", "no long dashes in store text")
        self.assertEqual(split["source"], "https://github.com/author/repo/blob/main/engineering/engineering-a.md")
        self.assertEqual(self.item("naota.ag.unity-b")["category_label"], {"vi": "Làm game", "en": "Games"})
        manifest = self.pack("naota-pack.yaml", pid="naota.ag.engineering-a").read_text(encoding="utf-8")
        self.assertIn("thuoc_goi: naota.ag\n", manifest)
        self.assertIn("  agents: [ag-engineering-a]\n", manifest)
        self.assertNotIn("upstream:", manifest)
        with zipfile.ZipFile(self.store / split["download"]["url"]) as z:
            self.assertEqual(z.read("agents/ag-engineering-a.md").decode("utf-8"), a, "same bytes as the bundle")
            self.assertIn("docs/LICENSE-goc.txt", set(z.namelist()), "licence travels with the split pack")
        self.assertNotIn(DASH, (self.store / "index.json").read_text(encoding="utf-8"))

    def test_update_and_removal(self):
        self.sync()
        self.assertFalse(self.sync()["changed"])
        put(self.up / "engineering" / "engineering-a.md", "---\nname: Agent A\ndescription: Does A\n---\nNew.\n")
        self.push("edit A")
        self.assertTrue(self.sync()["changed"])
        self.assertEqual(self.item()["version"], "1.0.1")
        self.assertEqual(self.item("naota.ag.engineering-a")["version"], "1.0.1")
        self.assertEqual(self.item("naota.ag.unity-b")["version"], "1.0.0", "untouched agent, untouched split pack")
        gone = self.up / "game" / "unity" / "unity-b.md"
        gone.unlink()
        self.push("drop B")
        self.sync()
        self.assertIsNone(self.item("naota.ag.unity-b"))
        self.assertFalse((self.store / "packs" / "naota.ag.unity-b").exists())

    def test_translation_change_bumps(self):
        self.sync()
        self.translate({"engineering-a": ["Trợ lý A mới", "Mô tả mới."]})
        self.sync()
        self.assertEqual(self.item("naota.ag.engineering-a")["name"]["vi"], "Trợ lý A mới")
        self.assertEqual(self.item("naota.ag.engineering-a")["version"], "1.0.1")

    def test_missing_split_pack_rebuilt(self):
        self.sync()
        shutil.rmtree(self.store / "packs" / "naota.ag.unity-b")
        self.assertEqual(self.sync()["split_count"], 1)
        self.assertTrue((self.store / "packs" / "naota.ag.unity-b" / "naota-pack.yaml").is_file())

    def test_bad_agent_configs(self):
        entry = {"thu_muc": "engineering", "kieu": "agents", "nhom_agent": {"vi": "a", "en": "b"}, "muc_store": "dev"}
        for change in ({"them_truoc_slug": "Ag_"}, {"tach": "naota.ag"},
                       {"lay": [{k: v for k, v in entry.items() if k != "nhom_agent"}]},
                       {"lay": [dict(entry, muc_store="undeclared")]},
                       {"lay": [dict(entry, tep_phang=True)]},
                       {"lay": [dict(entry, chep_them=[{"nguon": "a", "dich": "b/c"}])]},
                       {"nhom_store": {"dev": {"vi": "x"}}}):
            self.save_config(**change)
            with self.assertRaises(self.tool.SyncError, msg=repr(change)):
                self.sync()

    def test_agent_without_frontmatter_refused(self):
        put(self.up / "engineering" / "engineering-c.md", "No header.\n")
        self.push("broken agent")
        with self.assertRaises(self.tool.SyncError):
            self.sync()

    def test_bad_translation_refused(self):
        self.translate({"engineering-a": ["only a name"]})
        with self.assertRaises(self.tool.SyncError):
            self.sync()

    def snapshot(self):
        files = {}
        for p in sorted((self.store / "packs").rglob("*")):
            if p.is_file():
                files[p.relative_to(self.store).as_posix()] = p.read_bytes()
        return files

    def test_offline_matches_fresh_sync(self):
        # An upstream line above the first key must survive the offline round trip too.
        put(self.up / "game" / "unity" / "unity-b.md",
            "---\n# note from the author\nname: Unity B\ndescription: Builds B\n---" + AGENT_B_BODY)
        self.push("comment line")
        self.sync()
        fresh = self.snapshot()
        index_before = (self.store / "index.json").read_bytes()
        # Turn the files into what an older tool wrote: old labels, stale docs.
        for p in (self.store / "packs").rglob("*.md"):
            text = p.read_text(encoding="utf-8")
            p.write_bytes(text.replace("\nten_ban_dau:", "\nten_goc:").replace("\nlay_tu:", "\nnguon:").encode())
        self.pack("docs", "NGUON.md").write_text("old page\n", encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.tool.main(["--offline", self.PID]), 0)
        self.assertEqual(self.snapshot(), fresh, "offline output equals a fresh sync byte for byte")
        self.assertEqual((self.store / "index.json").read_bytes(), index_before)
        self.assertIn("# note from the author\n", self.agent("ag-unity-b"))

    def test_offline_applies_new_translation_without_bump(self):
        self.sync()
        self.translate({"engineering-a": ["Tên dịch mới", "Mô tả dịch mới."]})
        summary = self.tool.reapply_pack(self.PID)
        self.assertEqual((summary["agents"], summary["split"], summary["split_missing"]), (2, 2, []))
        self.assertIn('\nname: "Tên dịch mới"\n', self.agent("ag-engineering-a"))
        self.assertIn('\nname: "Tên dịch mới"\n', self.agent("ag-engineering-a", pid="naota.ag.engineering-a"))
        split_yaml = self.pack("naota-pack.yaml", pid="naota.ag.engineering-a").read_text(encoding="utf-8")
        self.assertIn('name: {vi: "Tên dịch mới", en: "Agent A"}', split_yaml)
        self.assertIn("version: 1.0.0\n", split_yaml)
        self.assertEqual(self.item("naota.ag.engineering-a")["name"]["vi"], "Trợ lý A", "index left alone")
        r = self.sync()
        self.assertFalse(r["changed"], "the next sync sees no news, the coordinator bumps by hand")
        self.assertEqual(self.item("naota.ag.engineering-a")["version"], "1.0.0")
        self.tool.reapply_pack(self.PID, mirror_index=True)
        split = self.item("naota.ag.engineering-a")
        self.assertEqual(split["name"], {"vi": "Tên dịch mới", "en": "Agent A"})
        self.assertEqual(split["description"]["vi"], "Mô tả dịch mới.")
        self.assertEqual(split["version"], "1.0.0")

    def test_offline_reports_missing_split_pack(self):
        self.sync()
        shutil.rmtree(self.store / "packs" / "naota.ag.unity-b")
        summary = self.tool.reapply_pack(self.PID)
        self.assertEqual(summary["split_missing"], ["naota.ag.unity-b"])
        self.assertFalse((self.store / "packs" / "naota.ag.unity-b").exists(), "offline never creates packs")


FETCH_MANIFEST = """format: naota-pack
spec: 1
id: naota.demo
version: 2.0.0
name: {{vi: "Thử", en: "Demo"}}
# a comment that must survive
fetch:
  kind: github
  repo: "{repo}"
  ref: "{ref}"
  path: "skills"
license_terms:
  name: "Some Licence"
  vi: "Chỉ dùng riêng."
  en: "Private use only."
provides:
  skills: [letters]
"""


class FetchRefPacks(Sandbox):
    """`chi_cap_nhat_ref`: the pack holds no upstream file, a sync only moves fetch.ref."""

    def seed_upstream(self):
        put(self.up / "skills" / "letters" / "SKILL.md", "---\nname: letters\n---\nBody.\n")

    def base_config(self):
        return {"repo": self.REPO, "ref": "main", "chi_cap_nhat_ref": True, "hien_thi": self.card(),
                "lay": [{"thu_muc": "skills", "kieu": "skills"}]}

    def index_seed(self):
        return [{"id": self.PID, "kind": "skill", "version": "2.0.0", "name": {"vi": "Thử"},
                 "upstream": {"repo": self.REPO, "ref": "main", "commit": "0" * 40, "synced": "2026-11-01"}}]

    def head(self):
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.up, capture_output=True,
                              text=True, check=True).stdout.strip()

    def setUp(self):
        super().setUp()
        self.first = self.head()
        put(self.pack("naota-pack.yaml"), FETCH_MANIFEST.format(repo=self.REPO, ref=self.first))
        put(self.pack("docs", "NGUON.md"), "hand written\n")

    def advance(self):
        put(self.up / "skills" / "letters" / "SKILL.md", "---\nname: letters\n---\nNewer.\n")
        self.push("upstream moved")
        return self.head()

    def test_nothing_new(self):
        before = self.index()
        r = self.sync()
        self.assertFalse(r["changed"] or r["written"])
        self.assertEqual(r["commit"], self.first)
        self.assertEqual(self.index(), before)

    def test_new_commit_moves_only_the_ref(self):
        new = self.advance()
        old_text = self.pack("naota-pack.yaml").read_text(encoding="utf-8")
        r = self.sync()
        self.assertTrue(r["changed"] and r["written"])
        self.assertTrue(r["needs_review"], "what every install downloads changed: a person reads it first")
        self.assertEqual((r["version"], r["commit"]), ("2.0.1", new))
        text = self.pack("naota-pack.yaml").read_text(encoding="utf-8")
        expected = old_text.replace(self.first, new).replace("version: 2.0.0", "version: 2.0.1")
        self.assertEqual(text, expected, "every other line of the hand-written manifest stays")
        self.assertFalse(self.pack("skills").exists(), "no upstream file is copied")
        self.assertEqual(self.pack("docs", "NGUON.md").read_text(encoding="utf-8"), "hand written\n")
        entry = self.item()
        self.assertEqual(entry["version"], "2.0.1")
        self.assertEqual(entry["upstream"], {"repo": self.REPO, "ref": "main", "commit": new, "synced": "2026-12-01"})
        self.assertTrue((self.store / entry["download"]["url"]).is_file())
        self.assertFalse(self.sync()["changed"])

    def test_check_and_text_only_write_nothing(self):
        self.advance()
        before = (self.pack("naota-pack.yaml").read_bytes(), self.index())
        for kw in ({"check_only": True}, {"text_only": True}):
            r = self.sync(**kw)
            self.assertTrue(r["changed"] and r["needs_review"], kw)
            self.assertFalse(r["written"], kw)
        self.assertEqual((self.pack("naota-pack.yaml").read_bytes(), self.index()), before)

    def test_held_back_in_the_text_only_pass(self):
        self.advance()
        out_file = put(self.root / "gh-output.txt", "")
        os.environ["GITHUB_OUTPUT"] = str(out_file)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(self.tool.main(["--text-only"]), 0)
        finally:
            del os.environ["GITHUB_OUTPUT"]
        self.assertIn(f"cho_doc={self.PID}", out_file.read_text(encoding="utf-8"))

    def test_refusals(self):
        self.advance()
        cases = (FETCH_MANIFEST.format(repo="someone/else", ref=self.first),
                 FETCH_MANIFEST.format(repo=self.REPO, ref=self.first).replace("kind: github", "kind: claude-plugin"),
                 "format: naota-pack\nid: naota.demo\nversion: 2.0.0\n")
        for text in cases:
            put(self.pack("naota-pack.yaml"), text)
            with self.assertRaises(self.tool.SyncError, msg=text[:60]):
                self.sync()
        put(self.pack("naota-pack.yaml"), FETCH_MANIFEST.format(repo=self.REPO, ref=self.first))
        put(self.store / "index.json", json.dumps({"format": "naota-pack-index", "packs": []}))
        with self.assertRaises(self.tool.SyncError, msg="no index entry"):
            self.sync()
        self.assertIn(self.first, self.pack("naota-pack.yaml").read_text(encoding="utf-8"), "left as it was")

    def test_bad_flag_configs(self):
        for change in ({"chi_cap_nhat_ref": "yes"}, {"tach": "naota.x."}):
            self.save_config(**change)
            with self.assertRaises(self.tool.SyncError, msg=repr(change)):
                self.sync()

    def test_offline_and_tat(self):
        self.assertEqual(self.tool.reapply_pack(self.PID), {"id": self.PID, "skipped": True, "why": "chi_cap_nhat_ref"})
        self.save_config(tat=True)
        self.advance()
        self.assertTrue(self.sync()["skipped"], "tat still wins")


class LiveConfigs(unittest.TestCase):
    """The real theo-goc/*.json files of this store load, and the switched-off ones stay off."""

    def test_every_config_loads(self):
        tool = load_tool()
        ids = sorted(p.stem for p in (STORE / "theo-goc").glob("*.json"))
        self.assertTrue(ids)
        for pid in ids:
            cfg = tool.load_config(pid)
            for lang in ("vi", "en"):
                self.assertLessEqual(len(cfg["hien_thi"]["description"][lang]), 300, pid)
                self.assertLessEqual(len(cfg["hien_thi"]["name"][lang]), 120, pid)
            text = (STORE / "theo-goc" / f"{pid}.json").read_text(encoding="utf-8")
            self.assertNotIn(DASH, text, pid)
        for pid in ("naota.gitnexus", "naota.remotion"):
            if pid in ids:
                cfg = tool.load_config(pid)
                self.assertIs(cfg.get("chi_cap_nhat_ref"), True, pid)
                self.assertFalse(cfg.get("tat"), pid)
        if "naota.lemo-opuscar" in ids:
            cfg = tool.load_config("naota.lemo-opuscar")
            self.assertEqual(cfg["ref"], "413a6bd6d78ebd3bdd5abaec9538a26867f890df", "last MIT commit")
            self.assertIs(cfg.get("tat"), True)

    def test_translation_file_shape(self):
        for path in sorted((STORE / "theo-goc" / "dich").glob("*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            for key, value in data.items():
                if key.startswith("_"):
                    continue
                self.assertTrue(isinstance(value, list) and len(value) == 2
                                and all(isinstance(s, str) and s for s in value), f"{path.name}: {key}")


if __name__ == "__main__":
    unittest.main()

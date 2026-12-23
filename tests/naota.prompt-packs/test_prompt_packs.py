"""Contract test for the prompt-only store packs (agents, workflows and docs, no code).

    NAOTA_OS_DIR=/path/to/naota python tests/naota.prompt-packs/test_prompt_packs.py

These packs ship Markdown files that NAOTA copies into a brain. Nothing in them runs, so the only
way they break is a bad file: a header NAOTA cannot parse, a workflow step pointing at an agent the
pack does not carry, a role or description too long for the places NAOTA shows it, or a manifest
whose `provides` lists drift from the files on disk. The checks below use NAOTA's own parsers
(skill_router.split_frontmatter, workflow_graph.compile_workflow, packs._manifest_refusal,
pack_vault.liet_ke), so a pack that passes here is read the same way by the app.
"""
import os
import re
import sys
import unittest
from pathlib import Path

STORE = Path(__file__).resolve().parents[2]
NAOTA = Path(os.environ.get("NAOTA_OS_DIR") or (STORE.parent / "naota")).resolve()
SERVER = NAOTA / "server"
if not (SERVER / "skill_router.py").is_file():
    raise SystemExit(f"NAOTA checkout not found at {NAOTA} (set NAOTA_OS_DIR)")
if str(SERVER) not in sys.path:
    sys.path.insert(0, str(SERVER))

import fastyaml  # noqa: E402
import skill_router  # noqa: E402
import workflow_graph  # noqa: E402

# pack id -> (agent slugs, workflow slugs). Written out by hand on purpose: these slugs are what
# other packs, docs and users' saved chats refer to, so renaming one must fail this test.
PACKS = {
    "naota.ads-analytics": (
        {"qc-phan-tich-quang-cao", "qc-phan-tich-so-lieu", "qc-kiem-chung"},
        {"bao-cao-quang-cao-tuan", "san-ngan-sach-lang-phi", "doc-search-console-thang"},
    ),
    "naota.content-social": (
        {"nd-goc-nhin", "nd-viet-bai", "nd-bien-tap", "nd-kiem-chung"},
        {"y-tuong-thanh-bai-dang", "bai-dai-thanh-chuoi-post", "lich-noi-dung-thang"},
    ),
    "naota.digital-products": (
        {"bh-chien-luoc-offer", "bh-viet-ban-hang", "bh-cham-khach", "bh-kiem-chung"},
        {"y-tuong-thanh-san-pham-so", "dung-trang-ban-hang", "cham-khach-sau-mua"},
    ),
    "naota.email-funnel": (
        {"em-chien-luoc-pheu", "em-viet-email", "em-kiem-chung"},
        {"chuoi-email-sau-lead-magnet", "kich-hoat-lai-danh-sach", "chan-doan-pheu"},
    ),
    "naota.everyday-assistants": ({"tl-thu-ky", "tl-tom-tat", "tl-phan-bien"}, set()),
    "naota.research-assistants": ({"tl-nghien-cuu", "tl-dich-ban-dia", "tl-giai-thich"}, set()),
    "naota.naota-an-soul": ({"naota-an"}, set()),
}

# Which agent checks the last step of each workflow. The verifier carries the pack prefix so that
# two packs never write the same agent file (uninstalling one would delete the other's checker).
VERIFIER = {
    "naota.ads-analytics": "qc-kiem-chung",
    "naota.content-social": "nd-kiem-chung",
    "naota.digital-products": "bh-kiem-chung",
    "naota.email-funnel": "em-kiem-chung",
}

AGENT_KEYS = ("type", "name", "slug", "role", "skills", "model", "model_provider", "updated")
WORKFLOW_KEYS = ("type", "name", "slug", "status", "description", "steps", "updated")
MANIFEST_KEYS = ("format", "spec", "id", "version", "name", "description", "author", "license",
                 "compat", "provides")

ROLE_MAX = 150          # the agent card and team picker cut the role well before this
WORKFLOW_DESC_MAX = 150
PACK_DESC_MAX = 600     # the store card shows the whole manifest description
DASHES = ("\u2014", "\u2013")
# Names of the source this store was copied from; kept reversed so this file does not spell them.
BANNED = re.compile("|".join(word[::-1] for word in ("sivaj", "yuq hnim", "\u00fduq hnim")), re.IGNORECASE)


def _frontmatter(path: Path) -> tuple[dict, str]:
    return skill_router.split_frontmatter(path.read_text(encoding="utf-8"))


def _text_files(pack_dir: Path):
    return sorted(p for p in pack_dir.rglob("*") if p.is_file() and p.suffix in (".md", ".yaml"))


class PromptPackContract(unittest.TestCase):
    def _dir(self, pack_id: str) -> Path:
        folder = STORE / "packs" / pack_id
        self.assertTrue(folder.is_dir(), f"missing pack folder {pack_id}")
        return folder

    def _manifest(self, pack_id: str) -> dict:
        data = fastyaml.safe_load((self._dir(pack_id) / "naota-pack.yaml").read_text(encoding="utf-8"))
        self.assertIsInstance(data, dict, pack_id)
        return data

    def test_manifest_loads_and_lists_match_files(self):
        import pack_vault
        import packs
        for pack_id, (agents, workflows) in PACKS.items():
            with self.subTest(pack=pack_id):
                manifest = self._manifest(pack_id)
                for key in MANIFEST_KEYS:
                    self.assertIn(key, manifest, f"{pack_id}: manifest key {key}")
                self.assertEqual(packs._manifest_refusal(manifest, pack_id), "")
                for lang in ("vi", "en"):
                    self.assertTrue(str(manifest["name"].get(lang) or "").strip(), f"{pack_id} name.{lang}")
                    text = str(manifest["description"].get(lang) or "").strip()
                    self.assertTrue(text, f"{pack_id} description.{lang}")
                    self.assertLessEqual(len(text), PACK_DESC_MAX, f"{pack_id} description.{lang}")
                provides = manifest["provides"]
                self.assertEqual(set(provides.get("agents") or []), agents)
                self.assertEqual(set(provides.get("workflows") or []), workflows)
                on_disk = pack_vault.liet_ke(self._dir(pack_id))
                self.assertEqual(set(on_disk.get("agents") or []), agents)
                self.assertEqual(set(on_disk.get("workflows") or []), workflows)

    def test_agent_headers(self):
        for pack_id, (agents, _workflows) in PACKS.items():
            for slug in sorted(agents):
                with self.subTest(pack=pack_id, agent=slug):
                    meta, body = _frontmatter(self._dir(pack_id) / "agents" / f"{slug}.md")
                    for key in AGENT_KEYS:
                        self.assertIn(key, meta, f"{slug}: key {key}")
                    self.assertEqual(meta["type"], "agent")
                    self.assertEqual(meta["slug"], slug)
                    self.assertTrue(skill_router.valid_slug(slug))
                    self.assertTrue(str(meta["name"]).strip())
                    role = str(meta["role"]).strip()
                    self.assertTrue(role)
                    self.assertLessEqual(len(role), ROLE_MAX, f"{slug} role is {len(role)} chars")
                    self.assertIsInstance(meta["skills"], list)
                    if pack_id == "naota.naota-an-soul":
                        continue  # its guide is for a shop owner setting up a bot, who never picks skills
                    for skill in meta["skills"]:
                        self.assertTrue(skill_router.valid_slug(skill), f"{slug}: skill {skill!r}")
                    tags = meta.get("tags")
                    self.assertTrue(isinstance(tags, list) and tags, f"{slug}: tags must be a non-empty list")
                    # An empty model means "let NAOTA pick"; a pinned one can break on other machines.
                    self.assertEqual(meta["model"], "")
                    self.assertEqual(meta["model_provider"], "")
                    self.assertGreater(len(body.strip()), 200, f"{slug}: prompt body is too thin")

    def test_workflows_compile_and_reference_pack_agents(self):
        for pack_id, (agents, workflows) in PACKS.items():
            for slug in sorted(workflows):
                with self.subTest(pack=pack_id, workflow=slug):
                    meta, body = _frontmatter(self._dir(pack_id) / "workflows" / f"{slug}.md")
                    for key in WORKFLOW_KEYS:
                        self.assertIn(key, meta, f"{slug}: key {key}")
                    self.assertEqual(meta["type"], "workflow")
                    self.assertEqual(meta["slug"], slug)
                    self.assertTrue(str(meta.get("group") or "").strip(), f"{slug}: group")
                    self.assertEqual(workflow_graph.workflow_status(meta), "active")
                    description = str(meta["description"]).strip()
                    self.assertTrue(description)
                    self.assertLessEqual(len(description), WORKFLOW_DESC_MAX)
                    self.assertTrue(body.strip(), f"{slug}: body")

                    graph = workflow_graph.compile_workflow(meta, slug)
                    self.assertEqual(len(graph.nodes), len(meta["steps"]))
                    for index, node in enumerate(graph.nodes):
                        self.assertIn(node.agent, agents, f"{slug} step {index + 1}: unknown agent")
                        if node.verify_agent:
                            self.assertIn(node.verify_agent, agents)
                        marker = "{{input}}" if index == 0 else "{{prev}}"
                        self.assertIn(marker, node.task, f"{slug} step {index + 1} needs {marker}")
                    last = graph.nodes[-1]
                    self.assertEqual(last.verify_agent, VERIFIER[pack_id], f"{slug}: last step verifier")
                    self.assertGreaterEqual(last.max_retries, 1)

    def test_docs_name_every_agent_skill_and_workflow(self):
        for pack_id, (agents, workflows) in PACKS.items():
            with self.subTest(pack=pack_id):
                folder = self._dir(pack_id)
                guide = (folder / "docs" / "HUONG-DAN.md").read_text(encoding="utf-8")
                for slug in agents | workflows:
                    source = folder / "agents" / f"{slug}.md"
                    shown = _frontmatter(source)[0].get("name") if source.is_file() else None
                    # An owner looks for the name on screen; the file name is just as good.
                    self.assertTrue(f"`{slug}`" in guide or (shown and shown in guide),
                                    f"{pack_id}: guide does not mention {slug}")
                for slug in agents:
                    meta, _body = _frontmatter(folder / "agents" / f"{slug}.md")
                    if pack_id == "naota.naota-an-soul":
                        continue  # its guide is for a shop owner setting up a bot, who never picks skills
                    for skill in meta["skills"]:
                        self.assertIn(f"`{skill}`", guide, f"{pack_id}: guide does not list skill {skill}")

    def test_soul_keeps_the_owner_rules_section_name(self):
        # NAOTA stores rules the owner teaches in chat under this heading of the agent's memory
        # (agent_rules.OWNER_RULES_HEADER); the prompt must point the agent at the same name.
        import agent_rules
        title = agent_rules.OWNER_RULES_HEADER.lstrip("#").strip()
        _meta, body = _frontmatter(self._dir("naota.naota-an-soul") / "agents" / "naota-an.md")
        self.assertIn(title, body)

    def test_text_rules(self):
        for pack_id in PACKS:
            for path in _text_files(self._dir(pack_id)):
                with self.subTest(file=str(path.relative_to(STORE))):
                    text = path.read_text(encoding="utf-8")
                    for dash in DASHES:
                        self.assertNotIn(dash, text, f"long dash U+{ord(dash):04X}")
                    self.assertIsNone(BANNED.search(text))


if __name__ == "__main__":
    unittest.main(verbosity=2)

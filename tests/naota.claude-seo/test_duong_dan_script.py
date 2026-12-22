"""The launcher commands written in naota.claude-seo's skills must run where Naota installs skills.

    python tests/naota.claude-seo/test_duong_dan_script.py

Three ways this broke before, each covered here:

1. The upstream repo calls `"${CLAUDE_PLUGIN_ROOT}/scripts/claude-seo" run x.py`. That variable
   only exists when the skill runs as a Claude Code plugin. Naota copies skills to
   `skills/<slug>/` in the brain and never sets it, so the command became `/scripts/claude-seo`
   and failed with exit 127 (review of PR #53). The pack rewrites it to `${CLAUDE_SKILL_DIR}`,
   which Claude Code replaces with the folder of the loaded skill.
2. Naota installs every pack file with mode 0644 (`pack_install.py` ignores exec bits in the
   zip), so calling the launcher directly fails with exit 126 even on the right path. Commands
   therefore go through `bash`.
3. (1.0.2) Engines other than Claude Code (API, Codex, Grok, Antigravity) may receive the text
   `${CLAUDE_SKILL_DIR}` unreplaced. bash expands it to nothing and the path turns into
   `/../seo/scripts/claude-seo` (exit 127). The command must fall back to `skills/seo` under
   the brain root (the default working folder of Naota's terminal and of the CLI engines) when
   the variable is empty, while still spelling `${CLAUDE_SKILL_DIR}` so Claude Code can put the
   absolute path in as before.

The test rebuilds that setting: the skills copied into `skills/` of a temporary brain whose name
has a space, every file 0644, no `CLAUDE_PLUGIN_ROOT`. Then it runs each command exactly as
SKILL.md spells it, with `--help` (the launcher's argparse: no environment is built, nothing is
written), in the three ways an engine may receive it.
"""
from pathlib import Path
import os, re, shutil, subprocess, sys, tempfile, unittest  # noqa: E401

SKILLS = Path(__file__).resolve().parents[2] / "packs" / "naota.claude-seo" / "skills"
SKILL_VAR = "${CLAUDE_SKILL_DIR}"

# `bash "<path>/claude-seo"`, where the path may contain one `$(...)` (the empty-variable
# fallback described in point 3) but no quote or whitespace otherwise.
_FALLBACK = r"\$\([^)]*\)"
_PATH_CHAR = r'[^"\s]'
LAUNCHER = re.compile(rf'bash "(?:{_FALLBACK}|{_PATH_CHAR})*?/claude-seo"')
REFERENCE = re.compile(re.escape(SKILL_VAR) + r"(/[-A-Za-z0-9_./]+)")
# Upstream skills the pack leaves out on purpose (theo-goc/naota.claude-seo.json, `bo`). "See
# also" links to them never had a target, even before the rewrite.
LEFT_OUT = ("seo-image-gen", "seo-dataforseo")
HELP_BANNER = "Claude SEO managed Python runtime"


def markdown_files():
    return sorted(SKILLS.rglob("*.md"))


def owning_skill(md: Path) -> Path:
    return SKILLS / md.relative_to(SKILLS).parts[0]


def _clean_env():
    return {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE_")}


class LauncherPaths(unittest.TestCase):
    def test_no_plugin_only_variable_used_as_a_path(self):
        # Mentioning the variable in prose is harmless; using it as `${...}/` is not.
        offenders = [md.relative_to(SKILLS).as_posix() for md in markdown_files()
                     if "${CLAUDE_PLUGIN_ROOT}/" in md.read_text(encoding="utf-8")]
        self.assertEqual(offenders, [], "Naota never sets CLAUDE_PLUGIN_ROOT")

    def _run_all(self, mode):
        """Run every launcher command of every SKILL.md the way engine `mode` would."""
        mentions, ran = set(), set()
        with tempfile.TemporaryDirectory() as tmp:
            brain = Path(tmp) / "My Brain"
            installed = brain / "skills"
            shutil.copytree(SKILLS, installed)
            for f in installed.rglob("*"):
                if f.is_file():
                    f.chmod(0o644)  # what Naota's pack_install.py does
            for skill_md in sorted(installed.glob("*/SKILL.md")):
                skill = skill_md.parent
                text = skill_md.read_text(encoding="utf-8")
                if "scripts/claude-seo" in text:
                    mentions.add(skill.name)
                for command in sorted(set(LAUNCHER.findall(text))):
                    env, cwd = _clean_env(), brain
                    if mode == "env-set":
                        env["CLAUDE_SKILL_DIR"] = str(skill)
                    elif mode == "claude-code":
                        command = command.replace(SKILL_VAR, str(skill))
                        cwd = Path(tmp)  # not the brain root
                    # mode "raw": the text as written, run from the brain root
                    with self.subTest(mode=mode, skill=skill.name, command=command):
                        done = subprocess.run(["bash", "-c", command + " --help"], env=env,
                                              cwd=str(cwd), capture_output=True, text=True,
                                              timeout=60)
                        self.assertEqual(done.returncode, 0, done.stderr[-500:])
                        self.assertIn(HELP_BANNER, done.stdout)
                        ran.add(skill.name)
        # A skill that mentions the launcher must have at least one command in the form above
        # that ran: a differently written command would slip past the regex unnoticed otherwise.
        self.assertTrue(mentions)
        self.assertEqual(sorted(mentions - ran), [])

    def test_runs_with_the_variable_in_the_environment(self):
        self._run_all("env-set")

    def test_runs_after_claude_code_replaces_the_text(self):
        self._run_all("claude-code")

    def test_runs_when_the_engine_passes_the_text_unchanged(self):
        self._run_all("raw")

    def test_referenced_files_exist(self):
        missing = []
        for md in markdown_files():
            for tail in REFERENCE.findall(md.read_text(encoding="utf-8")):
                if "claude-seo" in tail.rsplit("/", 1)[-1]:
                    continue  # the launcher itself, checked by running it
                if any(f"/../{name}/" in tail for name in LEFT_OUT):
                    continue
                if not (owning_skill(md) / tail.lstrip("/")).resolve().exists():
                    missing.append(f"{md.relative_to(SKILLS).as_posix()}: {tail}")
        self.assertEqual(missing, [])


if __name__ == "__main__":
    sys.exit(0 if unittest.main(exit=False, verbosity=1).result.wasSuccessful() else 1)

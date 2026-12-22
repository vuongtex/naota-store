"""Guards the shape of the naota.zalo pack: a single plugin, zalo-extras, carrying all 22 Zalo tools.

    NAOTA_OS_DIR=../naota python tests/naota.zalo/test_zalo_extras.py

Background: up to pack 1.5.1 every Zalo feature added a plugin folder, four in the end, and the owner asked on
2026-11-08 for one plugin instead. The rules pinned here:

* A single plugin folder. A second folder under plugins/ means the split is coming back; a new Zalo feature
  belongs in a module of zalo-extras.
* All 22 tools register, each once, and plugin.yaml lists exactly them.
* Each tool keeps its permission level. Lowering "send a friend request" to readonly, say, would let a read-only
  loop act on Zalo.
* The plugin loads through NAOTA's own loader and through a bare file import, as the oldest loaders did.
"""
from _paths import PACK, SERVER  # noqa: F401  (puts NAOTA server/ on sys.path)

import importlib.util
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

import plugins_host  # noqa: E402  (NAOTA core loader)
import yaml  # noqa: E402

PLUGIN_DIR = PACK / "plugins" / "zalo-extras"

# Permission level of every tool, as each one had it in its own plugin before the merge.
EXPECTED_LEVEL = {}
for level, tools in {
    "readonly": ["zalo_group_members", "zalo_list_notes", "zalo_find_user", "zalo_find_phones", "zalo_search_friends",
                 "zalo_friend_status", "zalo_friend_requests", "zalo_sent_friend_requests", "zalo_friend_aliases"],
    "safe": ["zalo_read_images", "zalo_set_friend_alias", "zalo_remove_friend_alias"],
    "full": ["zalo_send_image", "zalo_send_mention", "zalo_create_note", "zalo_edit_note", "zalo_create_reminder",
             "zalo_create_poll", "zalo_add_friend", "zalo_accept_friend", "zalo_reject_friend",
             "zalo_undo_friend_request"],
}.items():
    for tool in tools:
        EXPECTED_LEVEL[tool] = level

problems = []


def expect(label, passed, detail=""):
    print(("ok   " if passed else "FAIL ") + label + (f"  [{detail}]" if detail and not passed else ""))
    if not passed:
        problems.append(label)


class Recorder:
    """Stands in for NAOTA's plugin context and keeps every register_tool call."""

    def __init__(self):
        self.calls = []

    def register_tool(self, **fields):
        self.calls.append(fields)

    def names(self):
        return [call["name"] for call in self.calls]


def read_yaml(path: Path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


pack = read_yaml(PACK / "naota-pack.yaml")
manifest = read_yaml(PLUGIN_DIR / "plugin.yaml")


def test_one_plugin_folder():
    expect("pack manifest: format, id, compat and the one plugin it provides",
           pack.get("format") == "naota-pack" and pack.get("id") == "naota.zalo"
           and (pack.get("compat") or {}).get("app") == ">=1.0.0"
           and (pack.get("provides") or {}).get("plugins") == ["plugins/zalo-extras"], pack.get("provides"))
    expect("pack has a name and a description in both languages",
           all((pack.get(key) or {}).get(lang) for key in ("name", "description") for lang in ("vi", "en")))
    subfolders = sorted(p.name for p in (PACK / "plugins").iterdir() if p.is_dir() and not p.name.startswith("__"))
    expect("plugins/ holds zalo-extras and nothing else (new Zalo features are modules of it)",
           subfolders == ["zalo-extras"], subfolders)
    expect("plugin.yaml: slug, enabled, highest level shown, no hooks",
           manifest.get("slug") == "zalo-extras" and manifest.get("enabled") is True
           and manifest.get("min_mode") == "full" and manifest.get("hooks") == [], manifest)
    expect("plugin.yaml version matches the pack version", manifest.get("version") == pack.get("version"),
           f"{manifest.get('version')} vs {pack.get('version')}")
    expect("plugin.yaml has names and descriptions in both languages",
           all(manifest.get(key) for key in ("name", "name_en", "description", "description_en")))


def test_real_loader():
    module = plugins_host._import_entry("zalo-extras", "pack", PLUGIN_DIR / "plugin.py")
    rec = Recorder()
    module.register(rec)
    names = rec.names()
    expect("no tool is registered twice", len(names) == len(set(names)), names)
    expect("exactly the 22 tools of the four former plugins", set(names) == set(EXPECTED_LEVEL) and len(names) == 22,
           sorted(set(names) ^ set(EXPECTED_LEVEL)))
    listed = manifest.get("tools") or []
    expect("plugin.yaml lists the registered tools, no more, no less", sorted(listed) == sorted(names),
           sorted(set(listed) ^ set(names)))
    moved = {call["name"]: call["min_mode"] for call in rec.calls if call["min_mode"] != EXPECTED_LEVEL.get(call["name"])}
    expect("CANARY: every tool kept its permission level", not moved, moved)
    expect("every tool comes with a handler, a readiness check, a description and an object schema",
           all(callable(c["handler"]) and callable(c.get("check_fn")) and c.get("description")
               and (c.get("schema") or {}).get("type") == "object" for c in rec.calls))


def test_bare_import():
    spec = importlib.util.spec_from_file_location("zalo_extras_as_plain_file", PLUGIN_DIR / "plugin.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    rec = Recorder()
    module.register(rec)
    expect("a plain file import (no package) still registers all 22 tools", sorted(rec.names()) == sorted(EXPECTED_LEVEL))
    expect("modules are loaded in a fixed order: media, group, images, friends",
           tuple(module.MODULES) == ("send_media", "group", "read_images", "friend"), module.MODULES)


def test_no_em_dash():
    for path in (PLUGIN_DIR / "plugin.py", PLUGIN_DIR / "plugin.yaml", PLUGIN_DIR / "send_media.py",
                 PLUGIN_DIR / "read_images.py", PACK / "naota-pack.yaml", Path(__file__)):
        expect(f"{path.name} has no em dash", "\u2014" not in path.read_text(encoding="utf-8"))


for step in (test_one_plugin_folder, test_real_loader, test_bare_import, test_no_em_dash):
    step()

if problems:
    print(f"\nFAIL - test_zalo_extras: {len(problems)} lỗi: " + ", ".join(problems))
    sys.exit(1)
print("\nOK - test_zalo_extras: tất cả pass")  # same last line as every pack test

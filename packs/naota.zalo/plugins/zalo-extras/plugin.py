"""Entry point of `zalo-extras`, the one plugin of the naota.zalo store pack.

Every Zalo tool the standard Zalo MCP does not offer lives in this single plugin. Up to pack 1.5.1 each new feature
shipped as a plugin folder of its own, and the Plugins page listed four Zalo entries for what the owner sees as one
thing. On 2026-11-08 the owner asked for one plugin, so the areas became modules side by side in this folder:

    send_media.py    zalo_send_image: photos and files
    group.py         group work: member list, tagging people, notes, reminders, polls
    read_images.py   zalo_read_images: photos posted in a chat, saved into the brain
    friend.py        finding people, friend requests, nicknames

Every module exposes its own `register(ctx)` and states the permission level (`min_mode`) of each tool it adds, so
the merge left every level as it was. The rule for later work: a new Zalo feature is a new module here (or a new
function in the module it belongs to), listed in `MODULES` below and in `tools` of plugin.yaml. It is never a new
plugin folder; tests/naota.zalo/test_zalo_extras.py fails when a second folder appears.

Modules are imported by file path, not with relative imports, because the oldest Naota loaders did not treat a
plugin folder as a package.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

FOLDER = Path(__file__).resolve().parent

# Order of registration. It only decides the order tools appear in; each tool name is unique across modules.
MODULES = ("send_media", "group", "read_images", "friend")


def _import_module(stem: str):
    """Import `<stem>.py` from this folder under a name private to this plugin."""
    qualified = f"{__name__}__{stem}"
    location = FOLDER / f"{stem}.py"
    spec = importlib.util.spec_from_file_location(qualified, location)
    if spec is None or spec.loader is None:
        raise ImportError(f"zalo-extras: {location.name} could not be imported")
    module = importlib.util.module_from_spec(spec)  # empty module, filled below
    # Registered before running, so code that looks itself up in sys.modules works; dropped again on failure, so a
    # broken module never lingers half loaded.
    sys.modules[qualified] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(qualified, None)
        raise
    return module


def register(ctx):
    for stem in MODULES:
        _import_module(stem).register(ctx)

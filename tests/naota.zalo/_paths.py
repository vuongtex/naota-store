"""Shared setup for the naota.zalo tests: where the pack is, and NAOTA's server/ folder importable.

The zalo-extras modules run inside a NAOTA server and import its modules (`zalo_cli`, `image_gen`, `image_vision`,
`conversations`), so these tests need a NAOTA checkout. CI clones one. Locally, set NAOTA_OS_DIR to yours; without
it, a folder named `naota` beside this repo is used.

    NAOTA_OS_DIR=/path/to/naota python tests/naota.zalo/test_zalo_extras.py

Exports: STORE (repo root), PACK (packs/naota.zalo), ROOT (the NAOTA checkout), SERVER (its server/ folder).
"""
import os
import sys
from pathlib import Path

STORE = Path(__file__).resolve().parents[2]
PACK = STORE / "packs" / "naota.zalo"
_given = os.environ.get("NAOTA_OS_DIR")
ROOT = (Path(_given) if _given else STORE.parent / "naota").resolve()
SERVER = ROOT / "server"

if not SERVER.joinpath("zalo_cli.py").is_file():
    raise SystemExit(f"No NAOTA checkout at {ROOT}: point NAOTA_OS_DIR at one")
_server_dir = str(SERVER)
if _server_dir not in sys.path:
    sys.path.insert(0, _server_dir)

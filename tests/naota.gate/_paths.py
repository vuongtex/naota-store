"""Import setup for the naota.gate tests.

The Gate plugin only works inside a running NAOTA server (it hands MCP calls to the core hub with
`gate=...`, available since Naota 1.1.0). These tests therefore import NAOTA's `server/` package
from a checkout: set NAOTA_OS_DIR to it, or keep it at ../naota beside this repository (CI does).

    NAOTA_OS_DIR=/path/to/naota python tests/naota.gate/test_gate.py
"""
import os
import sys
from pathlib import Path

STORE = Path(__file__).resolve().parents[2]
PACK = STORE / "packs" / "naota.gate"

_naota_root = Path(os.environ.get("NAOTA_OS_DIR") or STORE.parent / "naota").resolve()
SERVER = _naota_root / "server"

# chat_bridge.py holds the Gate chat tools; without it this is not a usable NAOTA (1.1.0+).
if not (SERVER / "chat_bridge.py").is_file():
    raise SystemExit(f"no NAOTA 1.1.0+ server found under {_naota_root}; set NAOTA_OS_DIR")
if str(SERVER) not in sys.path:
    sys.path.insert(0, str(SERVER))

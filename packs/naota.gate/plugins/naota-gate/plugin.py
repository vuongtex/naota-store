"""Naota Gate: lets an outside AI into this Naota after the owner said yes in the browser.

This file only wires addresses to handlers. The work is in the neighbouring files, see doors.py.
"""
import importlib
import sys
import types
from pathlib import Path

PARTS = "naota_gate_parts"


def _load(module: str):
    """Import a neighbour of this file, always the copy that is on disk now.

    Python remembers imported modules by name. After an update without a restart it would hand back
    the previous version, so the old ones are forgotten first.
    """
    for known in list(sys.modules):
        if known == PARTS or known.startswith(PARTS + "."):
            del sys.modules[known]
    importlib.invalidate_caches()
    package = types.ModuleType(PARTS)
    package.__path__ = [str(Path(__file__).resolve().parent)]
    sys.modules[PARTS] = package
    return importlib.import_module(f"{PARTS}.{module}")


def register(ctx):
    doors = _load("doors")

    def outside(path, handler, *methods):
        # Called by other people's servers: no session, and the core removes any cookie.
        ctx.register_http(path, handler, methods=methods, public=True, no_cookie=True)

    outside("mcp", doors.mcp, "POST")
    outside("mcp", doors.mcp_wrong_method, "GET", "DELETE")
    outside("oauth/register", doors.register_app, "POST")
    outside("oauth/token", doors.token, "POST")
    outside("oauth/revoke", doors.revoke, "POST")

    # Anyone may arrive here, but the cookie stays so that the owner is recognised.
    ctx.register_http("oauth/authorize", doors.consent_page, methods=("GET",), public=True)
    # Private routes: the core asks for the owner's session and refuses other sites.
    ctx.register_http("oauth/authorize", doors.consent_answer, methods=("POST",))
    ctx.register_http("", doors.owner_page, methods=("GET",))
    ctx.register_http("cai-dat", doors.set_level, methods=("POST",))
    ctx.register_http("ngat", doors.cut_all, methods=("POST",))

    ctx.register_well_known("oauth-protected-resource", doors.resource_document)
    ctx.register_well_known("oauth-authorization-server", doors.server_document)
    ctx.register_well_known("openid-configuration", doors.server_document)

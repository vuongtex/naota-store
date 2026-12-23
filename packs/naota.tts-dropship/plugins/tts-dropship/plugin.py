"""TTS Dropship: find goods, look after customers and create orders at dropship.thitruongsi.com.

This file only loads the parts in `cho/` and registers the tools. Start reading at cho/len_don.py for
orders, cho/cong.py for what may be sent."""

import importlib
import importlib.util
import sys
import time  # noqa: F401 - the clock of all parts, read through this name
from pathlib import Path

_PARTS = ("mang", "ngu_phap", "tai_khoan", "cong", "kho_truy_van", "dia_chi", "khach", "hang", "so_don", "ban_hang", "tim_don",
          "len_don", "bang_tool")


def _load_parts():
    """Load `cho/` as a package private to this copy of the plugin.

    plugin.py is loaded by path and may be loaded several times in one process, so the parts must not
    stay in sys.modules, where a second copy would pick up the first one's state."""
    folder = Path(__file__).resolve().parent / "cho"
    package = f"_naota_tts_{id(globals()):x}"
    spec = importlib.util.spec_from_file_location(package, folder / "__init__.py", submodule_search_locations=[str(folder)])
    root = importlib.util.module_from_spec(spec)
    sys.modules[package] = root
    try:
        spec.loader.exec_module(root)
        return {name: importlib.import_module(f"{package}.{name}") for name in _PARTS}
    finally:
        for name in [n for n in sys.modules if n == package or n.startswith(package + ".")]:
            del sys.modules[name]


_cho = _load_parts()
_cho["mang"].san.attach(globals())

# === Names other code relies on (the store's own test replaces or calls them) =====================================
# The parts read _GAP_SECONDS, _run_query, _build_order, _write_new and `time` from here at the moment of use.
_GAP_SECONDS = 0.25                                    # pause between two requests to the site
_fresh = _cho["tai_khoan"].fresh
_account_key = _cho["tai_khoan"].account_key
_token_expiry = _cho["tai_khoan"].token_expiry
_seconds_left = _cho["tai_khoan"].seconds_left
_scrub = _cho["tai_khoan"].scrub
_call = _cho["cong"].attempt
_run_query = _cho["kho_truy_van"].run_query
_bundled_ops = _cho["kho_truy_van"].bundled
_ops = _cho["kho_truy_van"].operations
_is_shape_error = _cho["kho_truy_van"].is_shape_error
_split_document = _cho["ngu_phap"].split_document
_render = _cho["ngu_phap"].render
_query_string = _cho["ban_hang"].query_string
_phone = _cho["dia_chi"].phone
_fold = _cho["dia_chi"].fold
_split_kind = _cho["dia_chi"].split_kind
_scan_address = _cho["dia_chi"].scan
_verify_address = _cho["dia_chi"].verify
_write_new = _cho["so_don"].write_new
_build_order = _cho["len_don"].build_order
_rate_to_line = _cho["len_don"].rate_to_line
# === End of that section ==========================================================================================


def register(ctx):
    _cho["mang"].san.data_dir = lambda: ctx.data_dir
    table = _cho["bang_tool"]

    def handler_of(name):
        async def handler(args, _ctx):
            return await table.run(name, args)
        return handler

    for tool in table.TOOLS:
        ctx.register_tool(name=tool.name, description=tool.words, handler=handler_of(tool.name), schema=tool.schema,
                          min_mode=tool.level, check_fn=_cho["tai_khoan"].missing_setup, emoji=tool.emoji)

"""Entry of the Zalo extras plugin. The work lives in the `viec_zalo` package next to this file."""

import importlib.util
import sys
from pathlib import Path

# A name of our own: no import path is changed, and nothing here can stand in for a NAOTA core module.
_INSIDE = 'naota_zalo_extras_viec_zalo'


def _forget():
    for name in [m for m in sys.modules if m == _INSIDE or m.startswith(_INSIDE + '.')]:
        del sys.modules[name]


def _load():
    # Parts of an earlier version may still be in memory after an update, so they go first.
    _forget()
    folder = Path(__file__).resolve().parent / 'viec_zalo'
    spec = importlib.util.spec_from_file_location(
        _INSIDE, folder / '__init__.py', submodule_search_locations=[str(folder)]
    )
    package = importlib.util.module_from_spec(spec)
    sys.modules[_INSIDE] = package
    try:
        spec.loader.exec_module(package)
    except BaseException:
        _forget()
        raise
    return package


_package = _load()


def register(ctx):
    _package.register_all(ctx)

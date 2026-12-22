"""Shared helper for the naota.founder tests: import a script from the pack's own skill folders.

The skill folders have dashes in their names (`founder-cfo`), so `import` cannot reach them.
These tests load the exact files a user downloads with the pack, under `packs/naota.founder/`.

    python tests/naota.founder/test_unit_economics.py   (no network, no NAOTA_OS_DIR needed)
"""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

SKILLS = Path(__file__).resolve().parents[2] / "packs" / "naota.founder" / "skills"


def script(skill, module):
    """Load `<skill>/<module>.py` from the pack and return the module object."""
    path = SKILLS / skill / f"{module}.py"
    spec = spec_from_file_location(f"naota_founder_{skill.replace('-', '_')}_{module}", path)
    mod = module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def sample(skill, filename):
    """Absolute path (str) of a sample file the pack ships next to a skill."""
    return str(SKILLS / skill / filename)

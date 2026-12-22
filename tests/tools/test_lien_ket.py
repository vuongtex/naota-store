"""Relative links between the skill files of naota.anthropic-small-business lead somewhere.

Run: python tests/tools/test_lien_ket.py
The files its skills share sit outside every skill in the author's repo; the store keeps one copy
inside smb-router (see theo-goc/naota.anthropic-small-business.json).
"""
import re
import unittest
from pathlib import Path

SKILLS = Path(__file__).resolve().parents[2] / "packs" / "naota.anthropic-small-business" / "skills"
LINK = re.compile(r"\]\(([^)#\s]+)|`((?:\.\./)+[\w./-]+\.md)")


class Links(unittest.TestCase):
    def test_every_relative_link_exists(self):
        checked, dead = 0, []
        for page in SKILLS.rglob("*.md"):
            # Paths inside shared pages are written from the point of view of the skill that reads them.
            base = SKILLS / "smb-router" if "shared" in page.relative_to(SKILLS).parts else page.parent
            for link in (a or b for a, b in LINK.findall(page.read_text(encoding="utf-8"))):
                if "://" in link or link.startswith(("mailto:", "design.canva.ai")) or not link.endswith(".md"):
                    continue
                checked += 1
                if not (base / link).is_file():
                    dead.append(f"{page.relative_to(SKILLS)} -> {link}")
        self.assertGreater(checked, 200)
        self.assertEqual(dead, [])


if __name__ == "__main__":
    unittest.main()

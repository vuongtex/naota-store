"""Vendor pictures stay exactly as they are: people recognise a brand by its own logo.

`anh-hang.json` keeps, for every picture that belongs to someone else, its sha256 and the connector
that shows it. A new vendor pack adds one line there. Changing a recorded hash needs the project owner's
yes. NAOTA's own pictures (CRM, Gate) are not listed.

Run: python tests/tools/test_anh_hang.py
"""
import hashlib
import json
import unittest
from pathlib import Path

STORE = Path(__file__).resolve().parents[2]
KNOWN = json.loads((Path(__file__).with_name("anh-hang.json")).read_text(encoding="utf-8"))
OWN = {"packs/naota.crm/assets/crm.png", "packs/naota.gate/assets/naota-gate.png"}


class VendorPictures(unittest.TestCase):
    def test_every_recorded_picture_is_untouched(self):
        for name, known in KNOWN.items():
            with self.subTest(name):
                path = STORE / name
                self.assertTrue(path.is_file(), "ảnh của hãng bị mất hoặc đổi tên")
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), known["sha256"],
                                 "ảnh của hãng bị đổi, hãy trả lại ảnh cũ")

    def test_connectors_still_show_the_recorded_picture(self):
        for name, known in KNOWN.items():
            if known["connector"]:
                with self.subTest(known["connector"]):
                    card = json.loads((STORE / known["connector"]).read_text(encoding="utf-8"))
                    self.assertEqual("/".join(name.split("/")[2:]), card["icon"])

    def test_no_picture_is_left_out(self):
        here = {p.relative_to(STORE).as_posix() for p in (STORE / "packs").glob("*/assets/*") if p.is_file()}
        self.assertEqual(here - OWN - set(KNOWN), set(), "ảnh mới chưa ghi vào tests/tools/anh-hang.json")


if __name__ == "__main__":
    unittest.main()

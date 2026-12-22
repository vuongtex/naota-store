"""founder-pricing/van_westendorp.py: price sensitivity points from four price answers per buyer."""
import csv
import shutil
import tempfile
import unittest
from pathlib import Path

from _load import script

vw = script("founder-pricing", "van_westendorp")


def survey(count=40):
    """`count` tidy answers that spread evenly: too cheap < bargain < expensive < too expensive."""
    answers = []
    for i in range(count):
        f = i / float(count - 1)
        answers.append((2.5 + f, 4.0 + f, 6.0 + 1.5 * f, 7.5 + 2.0 * f))
    return answers


class Points(unittest.TestCase):
    def setUp(self):
        self.result = vw.analyse(survey())

    def test_all_four_points_exist_within_the_answers(self):
        low = min(a[0] for a in survey())
        high = max(a[3] for a in survey())
        for name in ("PMC", "OPP", "IPP", "PME"):
            value = self.result["points"][name]
            self.assertIsNotNone(value, name)
            self.assertGreaterEqual(value, low, name)
            self.assertLessEqual(value, high, name)

    def test_points_come_in_the_expected_order(self):
        p = self.result["points"]
        self.assertLess(p["PMC"], p["PME"])
        self.assertTrue(p["PMC"] <= p["OPP"] <= p["PME"], p)
        self.assertEqual(self.result["range"], [p["PMC"], p["PME"]])
        self.assertEqual(self.result["n"], 40)

    def test_fewer_than_five_answers_is_an_error(self):
        with self.assertRaises(vw.PricingError):
            vw.analyse(survey(4))

    def test_report_says_where_a_price_sits(self):
        self.assertIn("**inside** the acceptable range", vw.report(self.result, 0, price=6.5))
        self.assertIn("**above** the acceptable range", vw.report(self.result, 0, price=40))
        self.assertIn("**below** the acceptable range", vw.report(self.result, 0, price=1))


class ReadingAnswers(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="founder-pricing-"))

    def tearDown(self):
        shutil.rmtree(self.folder, ignore_errors=True)

    def test_csv_drops_rows_out_of_order_or_with_blanks(self):
        path = self.folder / "answers.csv"
        with open(path, "w", newline="", encoding="utf-8") as fh:
            out = csv.writer(fh)
            out.writerow(vw.KEYS)
            out.writerows(survey(10))
            out.writerow((9, 4, 6, 8))   # "too cheap" above "a bargain"
            out.writerow((3, "", 6, 8))  # one answer left blank
        rows, dropped = vw.read(str(path))
        self.assertEqual(len(rows), 10)
        self.assertEqual(dropped, 2)

    def test_other_file_types_are_refused(self):
        with self.assertRaises(vw.PricingError):
            vw.read(str(self.folder / "answers.txt"))


if __name__ == "__main__":
    unittest.main()

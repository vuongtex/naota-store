"""founder-cfo/unit_economics.py: margins, break-even, year 1 and cash need from numbers.json."""
import json
import math
import unittest
from pathlib import Path

from _load import sample, script

ue = script("founder-cfo", "unit_economics")


def example_spec():
    return json.loads(Path(sample("founder-cfo", "example.json")).read_text(encoding="utf-8"))


class ExampleNumbers(unittest.TestCase):
    """The shipped example must keep giving the figures its SKILL.md walks through."""

    def setUp(self):
        self.a = ue.analyse(example_spec())

    def test_per_cup_figures(self):
        self.assertAlmostEqual(self.a["contribution"], 4.76, places=2)
        self.assertEqual(round(self.a["margin_at_plan"] * 100), 38)
        self.assertEqual(math.ceil(self.a["breakeven_per_day"]), 186)

    def test_year_one_and_cash(self):
        expected = {"startup": 25280, "payback_month": 8}
        for key, value in expected.items():
            self.assertEqual(self.a[key], value, key)
        self.assertEqual(round(self.a["year1_profit"]), 93926)
        self.assertEqual(round(self.a["cash_needed"]), 34092)
        self.assertEqual(self.a["flags"], [])

    def test_report_carries_the_headline_numbers(self):
        text = ue.report(example_spec(), self.a)
        for piece in ("$4.76", "186 cups a day", "**38%**", "$93,926", "month 8"):
            self.assertIn(piece, text, piece)


class Warnings(unittest.TestCase):
    def test_price_under_variable_cost(self):
        spec = example_spec()
        spec["price"] = 1.50
        a = ue.analyse(spec)
        self.assertTrue(math.isinf(a["breakeven_per_day"]))
        self.assertTrue([f for f in a["flags"] if "loses money" in f], a["flags"])

    def test_breakeven_beyond_capacity(self):
        spec = example_spec()
        spec["capacity_per_day"] = 150
        flags = ue.analyse(spec)["flags"]
        self.assertTrue([f for f in flags if "capacity is 150" in f], flags)


class WhatIf(unittest.TestCase):
    def test_lower_price_and_lower_volume_both_hurt(self):
        base = ue.analyse(example_spec())
        cut_price = ue.analyse(example_spec(), price=base["price"] * 0.9)
        less_sold = ue.analyse(example_spec(), volume=0.8)
        self.assertLess(cut_price["year1_profit"], base["year1_profit"])
        self.assertGreater(cut_price["breakeven_per_day"], base["breakeven_per_day"])
        self.assertLess(less_sold["year1_profit"], base["year1_profit"])

    def test_sensitivity_has_four_scenarios(self):
        self.assertEqual(len(ue.sensitivity(example_spec())), 4)


class BadInput(unittest.TestCase):
    """Wrong numbers are refused, never guessed."""

    def _refused(self, change):
        spec = example_spec()
        change(spec)
        with self.assertRaises(ue.NumbersError):
            ue.analyse(spec)

    def test_ramp_must_cover_twelve_months(self):
        self._refused(lambda s: s.__setitem__("ramp_per_day", [100] * 11))

    def test_price_is_required(self):
        self._refused(lambda s: s.pop("price"))

    def test_costs_must_be_numbers(self):
        self._refused(lambda s: s["variable"][0].__setitem__("cost", "lots"))


if __name__ == "__main__":
    unittest.main()

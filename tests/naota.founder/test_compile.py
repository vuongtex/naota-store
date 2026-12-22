"""founder-plan/compile.py: the business plan and its verdict, built from the files other skills write."""
from pathlib import Path
import json, shutil, tempfile, unittest  # noqa: E401

from _load import sample, script

compile_ = script("founder-plan", "compile")


class PlanFolder:
    """A throwaway `founder/` folder with just the files a test asks for."""

    def __init__(self):
        self.root = Path(tempfile.mkdtemp(prefix="founder-plan-"))

    def idea(self, text="# Moss Matcha Bar\n\nA walk-in matcha cafe on King St W.\n"):
        (self.root / "idea.md").write_text(text, encoding="utf-8")

    def numbers(self, **override):
        spec = json.loads(Path(sample("founder-cfo", "example.json")).read_text(encoding="utf-8"))
        spec.update(override)
        (self.root / "numbers.json").write_text(json.dumps(spec), encoding="utf-8")

    def panel_result(self, buyers, out_of=100):
        folder = self.root / "panel"
        folder.mkdir(exist_ok=True)
        result = {"answered": out_of, "buys": buyers, "passes": out_of - buyers,
                  "buy_rate": buyers / float(out_of)}
        (folder / "results.json").write_text(json.dumps(result), encoding="utf-8")

    def build(self, **kw):
        return compile_.compile_plan(str(self.root), **kw)

    def remove(self):
        shutil.rmtree(self.root, ignore_errors=True)


class Verdicts(unittest.TestCase):
    def setUp(self):
        self.plan = PlanFolder()
        self.plan.idea()

    def tearDown(self):
        self.plan.remove()

    def test_without_numbers_the_plan_is_incomplete(self):
        verdict, text = self.plan.build()
        self.assertEqual(verdict, "Incomplete")
        self.assertIn("run /founder-cfo", text)

    def test_example_numbers_and_strong_panel_are_profitable(self):
        self.plan.numbers()
        self.plan.panel_result(40)
        verdict, text = self.plan.build()
        self.assertEqual(verdict, "Profitable")
        self.assertEqual(text.splitlines()[0], "# Moss Matcha Bar · Business plan")
        for piece in ("**Verdict: Profitable**", "| Profit margin at plan | 38% per cup |",
                      "| Buyer panel | 40 buy · 60 pass |"):
            self.assertIn(piece, text)
        # Only results.json exists, so the panel write-up is still listed as missing.
        todo = text.split("## Not done yet", 1)[1]
        self.assertIn("- The buyer panel: run /founder-consumer", todo)

    def test_weak_panel_holds_the_plan_back(self):
        self.plan.numbers()
        self.plan.panel_result(12)
        verdict, text = self.plan.build()
        self.assertEqual(verdict, "Not yet")
        self.assertIn("- ✗ 12 of 100 simulated buyers buy", text)

    def test_the_bar_for_the_panel_can_be_lowered(self):
        self.plan.numbers()
        self.plan.panel_result(12)
        verdict, _ = self.plan.build(min_buy_rate=0.10)
        self.assertEqual(verdict, "Profitable")

    def test_a_losing_price_is_not_yet(self):
        self.plan.numbers(price=3.00)
        verdict, text = self.plan.build()
        self.assertEqual(verdict, "Not yet")
        self.assertIn("✗", text)

    def test_title_falls_back_to_the_business_name(self):
        (self.plan.root / "idea.md").unlink()
        self.plan.numbers(business="Tea Corner")
        _, text = self.plan.build()
        self.assertTrue(text.startswith("# Tea Corner · Business plan"))


if __name__ == "__main__":
    unittest.main()

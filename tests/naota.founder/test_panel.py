"""founder-consumer/panel.py: deal buyer cards, write briefs, file and count the answers."""
from collections import Counter
from pathlib import Path
import json, shutil, tempfile, unittest  # noqa: E401

from _load import sample, script

panel = script("founder-consumer", "panel")
PROFILE = sample("founder-consumer", "customer.example.json")
PITCH = sample("founder-consumer", "pitch.example.md")


def profile():
    return json.loads(Path(PROFILE).read_text(encoding="utf-8"))


class Dealing(unittest.TestCase):
    def test_a_seed_always_deals_the_same_cards(self):
        first = panel.deal(profile(), 100, 7)
        self.assertEqual(first, panel.deal(profile(), 100, 7))
        self.assertNotEqual(first, panel.deal(profile(), 100, 8))

    def test_segment_shares_are_met_exactly(self):
        cards = panel.deal(profile(), 100, 3)
        self.assertEqual(Counter(c["segment"] for c in cards), {
            "Early-career professional": 45, "Mid-career professional": 40, "High earner": 15})

    def test_each_card_is_unique_and_true_to_its_segment(self):
        cards = panel.deal(profile(), 100, 3)
        p = profile()
        income_of = {s["name"]: s["income"] for s in p["segments"]}
        self.assertEqual(len({c["name"] for c in cards}), len(cards))
        self.assertEqual((cards[0]["id"], cards[-1]["id"]), ("P001", "P100"))
        for c in cards:
            low, high = income_of[c["segment"]]
            self.assertTrue(low - 500 <= c["income"] <= high + 500, c)
            self.assertIn(c["objection"], p["objections"])

    def test_profile_without_objections_is_refused(self):
        p = profile()
        p.pop("objections")
        with self.assertRaises(panel.PanelError):
            panel.deal(p)


class PanelRun(unittest.TestCase):
    SIZE = 20

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="founder-panel-"))
        panel.init(str(self.dir), PROFILE, PITCH, n=self.SIZE, seed=5)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def give(self, pid, buys, why="price", **more):
        answer = {"id": pid, "buys": buys, "reason_code": why, "reason": f"{pid} says so",
                  "purchases_first_month": 4 if buys else 0,
                  "would_change_my_mind": "" if buys else "a lower price"}
        answer.update(more)
        (self.dir / "answers" / f"{pid}.json").write_text(json.dumps(answer), encoding="utf-8")

    def problems(self):
        return dict(panel.check(str(self.dir)))

    def test_init_writes_the_panel_files(self):
        for name in ("panel.json", "personas.json"):
            self.assertTrue((self.dir / name).is_file(), name)
        for name in ("briefs", "answers"):
            self.assertTrue((self.dir / name).is_dir(), name)

    def test_briefs_hold_the_card_and_the_pitch(self):
        waves = panel.write_briefs(str(self.dir), wave=10)
        self.assertEqual([len(w) for w in waves], [10, 10])
        brief = Path(waves[0][0][1]).read_text(encoding="utf-8")
        for piece in ("Moss Matcha Bar", '"id": "P001"', "Do not be agreeable"):
            self.assertIn(piece, brief)
        self.assertEqual([len(w) for w in panel.write_briefs(str(self.dir), wave=7)], [7, 7, 6])

    def test_buyers_who_answered_get_no_new_brief(self):
        self.give("P001", True, "quality")
        pending = [pid for wave in panel.write_briefs(str(self.dir)) for pid, _ in wave]
        self.assertNotIn("P001", pending)
        self.assertEqual(len(pending), self.SIZE - 1)

    def test_tally_counts_valid_answers_and_skips_broken_ones(self):
        for i in range(1, self.SIZE + 1):
            why = "quality" if i <= 8 else ("price" if i <= 15 else "habit")
            self.give(f"P{i:03d}", i <= 8, why)
        self.give("P020", False, "vibes")  # not an allowed reason code
        self.assertEqual(list(self.problems()), ["P020"])

        res = panel.tally(str(self.dir))
        self.assertEqual((res["buys"], res["passes"], res["answered"]), (8, 11, 19))
        top_reason, top_count = res["why_not"][0][:2]
        self.assertEqual((top_reason, top_count), ("price", 7))
        self.assertEqual([pid for pid, _ in res["skipped"]], ["P020"])

        summary = panel.results_md(res)
        for piece in ("**8 buy · 11 pass**", "not customers"):
            self.assertIn(piece, summary)

    def test_save_files_a_printed_answer(self):
        reply = ('My answer:\n```json\n{"id": "P002", "buys": false, "reason_code": "price", '
                 '"reason": "too much"}\n```')
        panel.save(str(self.dir), "P002", reply)
        self.assertNotIn("P002", self.problems())

    def test_save_refuses_bad_answers_and_unknown_buyers(self):
        with self.assertRaises(panel.PanelError):
            panel.save(str(self.dir), "P003",
                       '{"id": "P003", "buys": "maybe", "reason_code": "price", "reason": "x"}')
        self.assertEqual(self.problems()["P003"], "missing")  # the bad file was not kept
        with self.assertRaises(panel.PanelError):
            panel.save(str(self.dir), "P999", '{"id": "P999"}')
        with self.assertRaises(panel.PanelError):
            panel.save(str(self.dir), "P004", "no json here")

    def test_tally_without_any_answer_is_refused(self):
        with self.assertRaises(panel.PanelError):
            panel.tally(str(self.dir))


if __name__ == "__main__":
    unittest.main()

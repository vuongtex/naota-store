"""The CI jobs that run other people's code keep no token on disk.

Run: python tests/tools/test_ci.py
"""
import unittest
from pathlib import Path

import yaml

FLOW = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "kiem-tra.yml"


class Checkouts(unittest.TestCase):
    def test_no_credentials_are_left_behind(self):
        flow = yaml.load(FLOW.read_text(encoding="utf-8"), yaml.BaseLoader)
        self.assertEqual(flow["permissions"], {"contents": "read"})
        steps = [s for job in flow["jobs"].values() for s in job["steps"]
                 if str(s.get("uses") or "").startswith("actions/checkout")]
        self.assertGreaterEqual(len(steps), 5)
        for step in steps:
            self.assertEqual((step.get("with") or {}).get("persist-credentials"), "false", step)

    def test_the_token_never_reaches_a_step_that_runs_code(self):
        flow = yaml.load(FLOW.read_text(encoding="utf-8"), yaml.BaseLoader)
        for name, job in flow["jobs"].items():
            for step in job["steps"]:
                if "NAOTA_TOKEN" in str(step.get("env")):
                    self.assertEqual(name, "co-naota")
                    self.assertNotIn("python", step["run"])


if __name__ == "__main__":
    unittest.main()

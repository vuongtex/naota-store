"""The CI jobs that run other people's code keep no token on disk.

Run: python tests/tools/test_ci.py
"""
import unittest
from pathlib import Path

import yaml

FLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"


def _flow(name):
    return yaml.load((FLOWS / name).read_text(encoding="utf-8"), yaml.BaseLoader)


class Checkouts(unittest.TestCase):
    def test_no_credentials_are_left_behind(self):
        for name, at_least in (("kiem-tra.yml", 3), ("soi-ban-moi.yml", 3)):
            flow = _flow(name)
            self.assertEqual(flow["permissions"], {"contents": "read"}, name)
            steps = [s for job in flow["jobs"].values() for s in job["steps"]
                     if str(s.get("uses") or "").startswith("actions/checkout")]
            self.assertGreaterEqual(len(steps), at_least, name)
            for step in steps:
                self.assertEqual((step.get("with") or {}).get("persist-credentials"), "false", step)

    def test_the_token_never_reaches_a_step_that_runs_code(self):
        for name, allowed in (("kiem-tra.yml", "co-naota"), ("soi-ban-moi.yml", "soi-ban-moi")):
            for job_name, job in _flow(name)["jobs"].items():
                for step in job["steps"]:
                    if "NAOTA_TOKEN" in str(step.get("env")):
                        self.assertEqual(job_name, allowed)
                        self.assertNotIn("python", step["run"])

    def test_the_job_that_starts_third_party_code_has_no_secret_and_no_naota(self):
        job = str(_flow("soi-ban-moi.yml")["jobs"]["liet-ke"])
        self.assertNotIn("secrets.", job)
        self.assertNotIn("vuongtex/naota", job)


if __name__ == "__main__":
    unittest.main()

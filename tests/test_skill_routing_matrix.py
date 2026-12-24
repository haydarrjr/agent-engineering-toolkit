import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import test_skill_routing as routing  # noqa: E402


class RoutingMatrixTests(unittest.TestCase):
    def test_fixture_shape(self):
        data = json.loads(routing.FIXTURE.read_text(encoding="utf-8"))
        self.assertEqual(len(data["cases"]), 72)
        for skill in routing.load_skills():
            cases = [c for c in data["cases"] if c["skill"] == skill]
            self.assertEqual([c["kind"] for c in cases].count("positive"), 6, skill)
            self.assertEqual([c["kind"] for c in cases].count("near-negative"), 6, skill)

    def test_all_cases_route_with_margin(self):
        self.assertEqual(routing.run(), [])

    def test_explicit_skills_need_mention(self):
        skills = routing.load_skills()
        names = routing.candidates("optimize the whole repository", skills)
        self.assertNotIn("repo-sculptor", names)
        self.assertIn("repo-sculptor", routing.candidates("use $repo-sculptor", skills))


if __name__ == "__main__":
    unittest.main()

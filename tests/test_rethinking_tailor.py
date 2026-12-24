import json
import tempfile
import unittest
from pathlib import Path

from skills.rethinking.scripts.audit_repository import build_plan, tailor

BLOATED = """# Project

A demo service for orders.

## Testing

Run `python -m unittest` after changes. Every change must run all tests three times.

## Conventions

Before every task read all docs files in docs/.

## Release process

Tag, build and publish the package.
"""


class TailorTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "AGENTS.md").write_text(BLOATED, encoding="utf-8")

    def test_plan_flags_antipatterns_and_tiers(self):
        plan = build_plan(self.root)
        kinds = {a["kind"] for a in plan["antipatterns"]}
        self.assertEqual(kinds, {"unconditional-preread", "excess-verification-loop"})
        self.assertIn("python -m unittest", plan["tier1"]["commands"])
        self.assertEqual([e["slug"] for e in plan["tier3"]], ["release-process"])

    def test_tailor_compiles_tiers(self):
        result = tailor(self.root)
        agents = (self.root / ".aet-tailoring/AGENTS.proposed.md").read_text(encoding="utf-8")
        self.assertLessEqual(len(agents.splitlines()), 100)
        self.assertIn("## Safe Autonomy", agents)
        self.assertIn("## Stop / Escalation Boundary", agents)
        self.assertIn("Testing (AGENTS.md)", agents)
        self.assertEqual((self.root / "AGENTS.md").read_text(encoding="utf-8"), BLOATED)
        self.assertIn("read all docs", "".join(
            p.read_text(encoding="utf-8") for p in (self.root / ".aet-tailoring/guides").glob("*.md")))
        self.assertEqual(result["status"], "PROPOSAL_WRITTEN")
        self.assertEqual(tailor(self.root), result)
        json.dumps(result)


if __name__ == "__main__":
    unittest.main()

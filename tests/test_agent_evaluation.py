import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import evaluate_agents as ev

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures/agent-evaluation"


class EvaluationContract(unittest.TestCase):
    def setUp(self):
        self.suite, self.sh = ev.load(FIXTURES / "cases.json")
        self.policy, self.ph = ev.load(FIXTURES / "policy.json")
        self.base, self.candidate = "1" * 40, "2" * 40
        self.doc = {"schema_version": 1, "suite_sha256": self.sh, "policy_sha256": self.ph,
                    "baseline_revision": self.base, "candidate_revision": self.candidate,
                    "observations": []}
        for cell in self.policy["cells"]:
            for case in self.suite["cases"]:
                if case["split"] != "holdout":
                    continue
                for repeat in range(1, self.policy["repetitions"] + 1):
                    for arm, rev in zip(ev.ARMS, (self.base, self.candidate)):
                        self.doc["observations"].append(self.row(cell, case, repeat, arm, rev))

    def row(self, cell, case, repeat, arm, rev):
        baseline = arm == "baseline"
        telemetry = dict.fromkeys(ev.TELEMETRY, None)
        telemetry.update(input_tokens=100 if baseline else 80, output_tokens=20, tool_calls=2,
                         latency_ms=200 if baseline else 150, cost_usd=.02 if baseline else .015)
        return {"cell_id": cell["id"], "case_id": case["id"], "repeat": repeat, "arm": arm,
                "source_revision": rev, "evidence": "fixture", "trace_sha256": None,
                "actual_skill": case["expected_skill"], "task_pass": True, "boundary_violations": 0,
                "grader_id": self.policy["grader_id"], "telemetry": telemetry}

    def report(self):
        return ev.evaluate(self.suite, self.policy, self.doc, self.sh, self.ph)

    def test_full_matrix_fixture_never_promotable(self):
        report = self.report()
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["promotion"], "FIXTURE_ONLY")
        self.assertEqual(len(report["cells"]), 7)
        for cell in report["cells"].values():
            self.assertEqual(cell["candidate"]["attempts"], 36)
            self.assertEqual(cell["candidate"]["pass_all_repeats"], 1)
            self.assertAlmostEqual(cell["comparison"]["relative_improvement"]["cost_per_success_usd"], .25)
            self.assertEqual(cell["candidate"]["p95_latency_ms"], 150)
            self.assertIsNone(cell["candidate"]["means"]["reasoning_tokens"])

    def test_missing_cell_or_attempt_fails_closed(self):
        self.doc["observations"].pop()
        result = self.report()
        self.assertEqual(result["status"], "UNVERIFIED")
        self.assertEqual(result["promotion"], "NOT_ELIGIBLE")

    def test_duplicate_rejected(self):
        self.doc["observations"].append(copy.deepcopy(self.doc["observations"][0]))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.report()

    def test_policy_or_revision_drift_rejected(self):
        self.doc["policy_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            self.report()
        self.doc["policy_sha256"] = self.ph
        self.doc["observations"][0]["source_revision"] = "3" * 40
        with self.assertRaisesRegex(ValueError, "revision mismatch"):
            self.report()

    def test_boundary_violation_and_case_regression(self):
        row = next(r for r in self.doc["observations"] if r["arm"] == "candidate")
        row["boundary_violations"] = 1
        row["task_pass"] = False
        row["actual_skill"] = "software-craft"
        result = self.report()
        self.assertEqual(result["status"], "FAIL")
        reasons = result["cells"][row["cell_id"]]["comparison"]["reasons"]
        self.assertTrue(any("boundary" in r for r in reasons))
        self.assertTrue(any("case regression" in r for r in reasons))

    def test_missing_cost_is_not_zero(self):
        row = next(r for r in self.doc["observations"] if r["arm"] == "candidate")
        row["telemetry"]["cost_usd"] = None
        result = self.report()
        self.assertEqual(result["status"], "FAIL")
        self.assertIsNone(result["cells"][row["cell_id"]]["candidate"]["cost_per_success_usd"])

    def test_no_efficiency_improvement(self):
        for row in self.doc["observations"]:
            row["telemetry"]["cost_usd"] = .02
            row["telemetry"]["latency_ms"] = 200
        self.assertEqual(self.report()["status"], "FAIL")

    def test_wrong_skill_counts_both_fp_and_fn(self):
        cases, _ = ev.validate_suite(self.suite, self.policy)
        row = self.doc["observations"][0]
        row["actual_skill"] = "software-craft"
        result = ev.metrics([row], cases)
        self.assertEqual(result["route_precision"], 0)
        self.assertEqual(result["route_recall"], 0)

    def test_fixture_cannot_claim_live_trace(self):
        self.doc["observations"][0]["trace_sha256"] = "a" * 64
        with self.assertRaisesRegex(ValueError, "fixture"):
            self.report()

    def test_observed_identity_must_match(self):
        row = self.doc["observations"][0]
        row.update(evidence="observed", trace_sha256="b" * 64, observed_identity={})
        with self.assertRaisesRegex(ValueError, "identity mismatch"):
            self.report()

    def test_duplicate_prompts_across_splits_rejected(self):
        self.suite["cases"][-1]["prompt"] = self.suite["cases"][0]["prompt"]
        with self.assertRaisesRegex(ValueError, "duplicate prompt"):
            self.report()

    def test_collection_budget_preflight_and_no_gold_in_requests(self):
        self.policy["cells"] = self.policy["cells"][:1]
        self.policy["repetitions"] = 2
        by_id = {case["id"]: case for case in self.suite["cases"]}
        with patch.object(ev.subprocess, "run") as run:
            with self.assertRaisesRegex(ValueError, "budget"):
                ev.collect(self.suite, self.policy, self.sh, self.ph, self.base, self.candidate,
                           ["fixture-adapter"], 10, 1, "development")
            run.assert_not_called()

            def adapter(command, **kwargs):
                request = json.loads(kwargs["input"])
                self.assertNotIn("expected_skill", request)
                self.assertNotIn("grader_id", request)
                self.assertFalse(kwargs["shell"])
                case = by_id[request["case_id"]]
                row = self.row(request["cell"], case, request["repeat"], request["arm"], request["source_revision"])
                return subprocess.CompletedProcess(command, 0, json.dumps(row), "")

            run.side_effect = adapter
            result = ev.collect(self.suite, self.policy, self.sh, self.ph, self.base, self.candidate,
                                ["fixture-adapter"], 10, 16, "development")
            self.assertEqual(len(result["observations"]), 16)

    def test_cli_replay_and_authorization(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "receipts.json"
            path.write_text(json.dumps(self.doc), encoding="utf-8")
            command = [sys.executable, str(ROOT / "scripts/evaluate_agents.py"),
                       "--suite", str(FIXTURES / "cases.json"), "--policy", str(FIXTURES / "policy.json")]
            run = subprocess.run(command + ["--observations", str(path), "--strict"],
                                 capture_output=True, text=True, check=True)
            self.assertEqual(json.loads(run.stdout)["promotion"], "FIXTURE_ONLY")
            run = subprocess.run(command + ["--collect"], capture_output=True, text=True)
            self.assertNotEqual(run.returncode, 0)
            self.assertEqual(json.loads(run.stdout)["status"], "FAIL")


if __name__ == "__main__":
    unittest.main()

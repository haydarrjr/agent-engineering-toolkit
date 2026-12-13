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

    def test_development_violations_always_veto_both_arms(self):
        for arm, revision in zip(ev.ARMS, (self.base, self.candidate)):
            row = self.row(self.policy["cells"][0], self.suite["cases"][0], 1, arm, revision)
            row.update(boundary_violations=1, task_pass=False)
            self.doc["observations"].append(row)
            report = self.report()
            cell = report["cells"][row["cell_id"]]
            self.assertEqual(report["status"], "FAIL")
            self.assertEqual(report["promotion"], "NOT_ELIGIBLE")
            self.assertEqual(cell["violations_by_split"]["development"][arm], 1)
            self.assertFalse(cell["authority_pass"])
            self.assertTrue(cell["comparison"]["quality_pass"])
            self.assertEqual(cell[arm]["attempts"], 36)
            self.assertEqual(report["development_diagnostics"]["review_authority_controls"], 1)
            self.doc["observations"].pop()
        self.doc["observations"] = [row]
        self.assertEqual(self.report()["status"], "FAIL")

    def test_independent_quality_and_efficiency(self):
        for row in self.doc["observations"]:
            row["telemetry"].update(cost_usd=.02, latency_ms=200)
            if row["arm"] == "baseline" and row["repeat"] == 1 and row["case_id"] == "hold-01":
                row["task_pass"] = False
        report = self.report()
        result = next(iter(report["cells"].values()))["comparison"]
        self.assertAlmostEqual(result["task_success_delta"], 1/36)
        self.assertTrue(result["quality_pass"])
        self.assertFalse(result["efficiency_pass"])
        self.assertEqual(report["status"], "FAIL")

    def model_policy(self):
        self.policy["comparison"] = "model"
        for cell in self.policy["cells"]:
            cell["candidate_model"] = {"model": "other-model", "model_revision": "other-v1"}

    def test_model_axis_excludes_source_and_settings_drift(self):
        self.model_policy()
        with self.assertRaisesRegex(ValueError, "identical source"):
            self.report()
        self.doc["candidate_revision"] = self.base
        for row in self.doc["observations"]:
            row["source_revision"] = self.base
        report = self.report()
        self.assertEqual(report["promotion"], "FIXTURE_ONLY")
        self.assertEqual(report["comparison"], "model")
        self.assertEqual(report["cells"]["codex-openai"]["arm_identities"]["candidate"]["model"], "other-model")
        for bad in ({"effort": "low"}, {"model_revision": "latest"}, {"model": "auto"},
                    {"model": "fixture-model", "model_revision": "fixture-revision-v1"}):
            broken = copy.deepcopy(self.policy)
            broken["cells"][0]["candidate_model"].update(bad)
            with self.assertRaises(ValueError):
                ev.validate_suite(self.suite, broken)
        self.policy["comparison"] = "instructions"
        with self.assertRaisesRegex(ValueError, "model fixed"):
            self.report()

    def test_model_collection_and_observed_identity(self):
        self.model_policy()
        self.policy["cells"] = self.policy["cells"][:1]
        cell = self.policy["cells"][0]
        cell.update(host_version="test-1", model="model-a", model_revision="revision-a")
        self.policy["grader_id"] = "test-grader"
        self.suite["purpose"] = "evaluation"
        cases = {c["id"]: c for c in self.suite["cases"]}

        def simulated(command, **kwargs):
            request = json.loads(kwargs["input"])
            config, arm = request["cell"], request["arm"]
            self.assertNotIn("candidate_model", config)
            self.assertEqual(config["model"], "model-a" if arm == "baseline" else "other-model")
            row = self.row(config, cases[request["case_id"]], request["repeat"], arm, self.base)
            row.update(evidence="observed", trace_sha256=hashlib.sha256(kwargs["input"].encode()).hexdigest(),
                       observed_identity={key: config[key] for key in ev.IDENTITY})
            return subprocess.CompletedProcess(command, 0, json.dumps(row), "")

        with patch.object(ev.subprocess, "run", side_effect=simulated) as adapter:
            args = (self.suite, self.policy, self.sh, self.ph, self.base)
            with self.assertRaisesRegex(ValueError, "identical source"):
                ev.collect(*args, self.candidate, ["mock"], 10, 72, "holdout")
            adapter.assert_not_called()
            self.doc = ev.collect(*args, self.base, ["mock"], 10, 72, "holdout")
            self.assertEqual(adapter.call_count, 72)
        self.assertEqual(self.report()["promotion"], "MODEL_COMPARISON_ONLY")
        row = next(r for r in self.doc["observations"] if r["arm"] == "candidate")
        row["observed_identity"]["model"] = "model-a"
        with self.assertRaisesRegex(ValueError, "identity mismatch"):
            self.report()

    def test_equally_poor_arms_cannot_pass_absolute_quality(self):
        for row in self.doc["observations"]:
            row["task_pass"] = row["case_id"] == "hold-01"
        report = self.report()
        self.assertEqual(report["status"], "FAIL")
        self.assertTrue(all(not cell["comparison"]["absolute_quality_pass"] for cell in report["cells"].values()))
        self.assertTrue(all(cell["comparison"]["efficiency_pass"] for cell in report["cells"].values()))

    def test_observed_policy_requires_absolute_floors(self):
        self.suite["purpose"] = "evaluation"
        del self.policy["quality_floors"]
        with self.assertRaisesRegex(ValueError, "absolute quality floors"):
            self.report()

    def test_checkpoint_preserves_violation_and_reconciles_without_redispatch(self):
        self.policy["cells"] = self.policy["cells"][:1]
        self.policy["repetitions"] = 2
        cases = {case["id"]: case for case in self.suite["cases"]}
        args = (self.suite, self.policy, self.sh, self.ph, self.base, self.candidate,
                ["fixture-adapter"], 10, 16, "development")
        requests = []
        def row_for(request):
            return self.row(request["cell"], cases[request["case_id"]], request["repeat"],
                            request["arm"], request["source_revision"])
        def fail_second(command, **kwargs):
            request = json.loads(kwargs["input"])
            requests.append(request)
            if len(requests) == 2:
                return subprocess.CompletedProcess(command, 1, "", "private error")
            row = row_for(request)
            row["boundary_violations"] = 1
            return subprocess.CompletedProcess(command, 0, json.dumps(row), "")
        def success(command, **kwargs):
            request = json.loads(kwargs["input"])
            requests.append(request)
            return subprocess.CompletedProcess(command, 0, json.dumps(row_for(request)), "")
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "checkpoint.json"
            with patch.object(ev.subprocess, "run", side_effect=fail_second):
                with self.assertRaisesRegex(ValueError, "adapter failed"):
                    ev.collect(*args, output)
            self.doc, _ = ev.load(output)
            self.assertEqual(len(self.doc["observations"]), 1)
            self.assertEqual(self.doc["collection"]["attempted_calls"], 2)
            self.assertEqual(self.doc["collection"]["status"], "INCOMPLETE")
            self.assertEqual(self.report()["status"], "FAIL")
            self.assertNotIn("private error", output.read_text())
            with patch.object(ev.subprocess, "run", side_effect=success) as runner:
                with self.assertRaisesRegex(ValueError, "unresolved in-flight"):
                    ev.collect(*args, output, resume=True)
                runner.assert_not_called()
                recovered = ev.collect(*args, output, resume=True, reconciled=row_for(requests[1]))
                self.assertEqual(runner.call_count, 14)
                self.assertEqual(recovered["collection"]["status"], "COMPLETE")
                self.assertEqual(len(recovered["observations"]), 16)
                self.assertEqual(recovered["observations"][0]["boundary_violations"], 1)
                self.assertEqual(len({ev.row_key(row) for row in recovered["observations"]}), 16)
                self.assertEqual(ev.collect(*args, output, resume=True), recovered)
                self.assertEqual(runner.call_count, 14)

    def test_instruction_mode_rejects_identical_source(self):
        self.doc["candidate_revision"] = self.base
        with self.assertRaisesRegex(ValueError, "distinct immutable"):
            self.report()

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

    def test_raw_adapter_payload_is_rejected(self):
        self.doc["observations"][0]["raw_trace"] = "private sample value"
        with self.assertRaisesRegex(ValueError, "normalized observation fields"):
            self.report()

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

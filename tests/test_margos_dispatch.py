"""Fixture-only dispatch contract tests; not evidence of native host support."""
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/margos/scripts"))
import margos_dispatch as dispatch


def fixture():
    parent = {"provider": "vendor", "model": "parent", "effort": "medium"}
    child_binding = {"provider": "vendor", "model": "other", "effort": "high"}
    host = {
        "host_id": "example-host", "session_id": "session-1", "proof_source": "HOST_NATIVE",
        "capability_receipt_id": "caps-1", "control_proof_id": "control-1",
        "subagents_proven": True, "per_child_model_control_proven": True,
        "reasoning_control_proven": True, "isolation_proven": True, "concurrency_proven": True,
        "parent_binding": parent,
        "available_bindings": [
            {**parent, "compute_classes": ["BALANCED_EXEC"], "proof_id": "binding-parent"},
            {**child_binding, "compute_classes": ["FRONTIER_REASONING"], "proof_id": "binding-child"},
        ],
    }
    budget = {"max_children": 2, "max_escalations": 2, "children_used": 0,
              "escalations_used": 0, "counter_receipt_id": "counter-0"}
    child = {"child_id": "child-1", **child_binding, "compute": "FRONTIER_REASONING", "role": "WORKER",
             "obligation_id": "check-1", "proof_id": "binding-child"}
    selection = {"coordination": "TRANSFER", "compute": "FRONTIER_REASONING", "role": "WORKER",
                 "disposition": "PROCEED", "operation_id": "op-1"}
    candidate = {**selection, "children": [child], "escalations": 1, "host_capability_proof": "caps-1", "cost": {"money_microunits": 250}}
    route = {"selected": selection, "decision_authority": "PROPOSED", "evaluation_mode": "PRODUCTION_PROPOSAL",
             "value_of_call": {"objective": "COST_FIRST", "cost_unit": "CREDIT_PROXY"},
             "dispatch_context": {"cost_scope": "END_TO_END", "max_total_cost_microunits": 300}}
    return host, budget, candidate, route


def readback(host, plan, child):
    return {
        **dispatch._host_identity(host), **child, "proof_source": "HOST_NATIVE",
        "plan_sha256": plan["plan_sha256"], "operation_id": plan["operation_id"],
        "binding_scope": "FULL_CHILD_RUN", "binding_changed": False, "native_status": "COMPLETED",
        "native_child_id": "native-" + child["child_id"], "evidence_id": "evidence-" + child["child_id"],
        "usage": {"input_tokens": 100, "output_tokens": 40},
        "cost_evidence": {"source": "HOST_NATIVE", "scope": "END_TO_END", "complete": True,
                          "unit": "CREDIT_PROXY", "value": 200, "receipt_id": "cost-" + child["child_id"]},
    }


class DispatchTests(unittest.TestCase):
    def test_exact_match_unknown_usage_and_cumulative_budget(self):
        host, budget, candidate, route = fixture()
        ledger = dispatch.DispatchLedger(host, budget)
        plan = dispatch.bind_dispatch(route, host, candidate, budget, {})
        ledger.register(plan, route, candidate, {})
        ledger.preflight(plan, "child-1")
        with self.assertRaises(ValueError):
            ledger.preflight(plan, "child-1")
        result = ledger.record(plan, "child-1", readback(host, plan, plan["children"][0]))
        self.assertTrue(result["eligible_for_result"])
        self.assertEqual(result["actual_usage"]["input_tokens"], 100)
        self.assertEqual(result["actual_usage"]["money_microunits"], "UNKNOWN")
        next_budget = {**budget, "children_used": 1, "escalations_used": 1, "counter_receipt_id": "counter-1"}
        candidate["children"][0]["child_id"] = "child-2"
        stale = dispatch.bind_dispatch(route, host, candidate, budget, {})
        with self.assertRaisesRegex(ValueError, "stale"):
            ledger.register(stale, route, candidate, {})
        next_plan = dispatch.bind_dispatch(route, host, candidate, next_budget, {})
        ledger.register(next_plan, route, candidate, {})
        reserved = ledger.preflight(next_plan, "child-2")
        self.assertEqual(reserved["consumed_children"], 2)
        self.assertEqual(reserved["consumed_escalations"], 2)

    def test_mismatch_sticky_halt(self):
        for key, value in (("model", "fallback"), ("effort", "low"), ("provider", "another"),
                           ("control_proof_id", "other"), ("proof_source", "SYNTHETIC"),
                           ("usage", {"input_tokens": -1}), ("binding_scope", "INITIAL"),
                           ("binding_changed", True), ("native_status", "RUNNING")):
            with self.subTest(key=key):
                host, budget, candidate, route = fixture()
                plan = dispatch.bind_dispatch(route, host, candidate, budget, {})
                ledger = dispatch.DispatchLedger(host, budget)
                ledger.register(plan, route, candidate, {})
                ledger.preflight(plan, "child-1")
                actual = readback(host, plan, plan["children"][0])
                actual[key] = value
                receipt = ledger.record(plan, "child-1", actual)
                self.assertFalse(receipt["eligible_for_result"])
                self.assertTrue(receipt["dispatch_blocked"])
                with self.assertRaisesRegex(ValueError, "halted"):
                    ledger.preflight(plan, "child-1")

    def test_unproven_constraints_and_budget_fail(self):
        host, budget, candidate, route = fixture()
        for changed in ({**host, "reasoning_control_proven": False}, {**host, "proof_source": "SYNTHETIC"},
                        {**host, "available_bindings": host["available_bindings"][1:]}):
            with self.assertRaises(ValueError):
                dispatch.bind_dispatch(route, changed, candidate, budget, {})
        for authority in ({"explicit_model_provider_constraint": "exact model requested"},
                          {"binding_constraint": host["parent_binding"]}):
            with self.assertRaises(ValueError):
                dispatch.bind_dispatch(route, host, candidate, budget, authority)
        with self.assertRaises(ValueError):
            dispatch.bind_dispatch(route, host, {**candidate, "escalations": 0}, budget, {})
        with self.assertRaises(ValueError):
            dispatch.bind_dispatch(route, host, candidate, {**budget, "children_used": 2}, {})

    def test_changed_plan_rejected_and_preexisting_counters(self):
        host, budget, candidate, route = fixture()
        budget.update(children_used=1, escalations_used=1)
        plan = dispatch.bind_dispatch(route, host, candidate, budget, {})
        ledger = dispatch.DispatchLedger(host, budget)
        tampered = copy.deepcopy(plan)
        tampered["children"][0]["effort"] = "different"
        with self.assertRaisesRegex(ValueError, "digest"):
            ledger.preflight(tampered, "child-1")
        ledger.register(plan, route, candidate, {})
        self.assertEqual(ledger.preflight(plan, "child-1")["consumed_children"], 2)
        second = ledger.record(plan, "child-1", None)
        self.assertFalse(second["eligible_for_result"])


    def test_synthetic_no_operation_and_rehashed_plan_are_refused(self):
        host, budget, candidate, route = fixture()
        with self.assertRaisesRegex(ValueError, "production"):
            dispatch.bind_dispatch({**route, "evaluation_mode": "SYNTHETIC_NON_EXECUTABLE"}, host, candidate, budget, {})
        with self.assertRaisesRegex(ValueError, "operation"):
            dispatch.bind_dispatch({**route, "selected": {**route["selected"], "operation_id": None}}, host, candidate, budget, {})
        plan = dispatch.bind_dispatch(route, host, candidate, budget, {})
        route["dispatch_plan"] = plan
        self.assertEqual(plan, dispatch.bind_dispatch(route, host, candidate, budget, {}))
        ledger = dispatch.DispatchLedger(host, budget)
        with self.assertRaisesRegex(ValueError, "registered"):
            ledger.preflight(plan, "child-1")
        changed = copy.deepcopy(plan)
        changed["authority_sha256"] = "a" * 64
        changed["plan_sha256"] = dispatch.digest({k: v for k, v in changed.items() if k != "plan_sha256"})
        with self.assertRaisesRegex(ValueError, "trusted"):
            ledger.register(changed, route, candidate, {})

    def test_no_interleaving_and_unknown_cost_halts(self):
        host, budget, candidate, route = fixture()
        candidate["coordination"] = route["selected"]["coordination"] = "DELEGATED"
        with self.assertRaisesRegex(ValueError, "at least two"):
            dispatch.bind_dispatch(route, host, candidate, budget, {})
        candidate["children"].append({**candidate["children"][0], "child_id": "child-2"})
        candidate["escalations"] = 2
        with self.assertRaisesRegex(ValueError, "duplicate obligation"):
            dispatch.bind_dispatch(route, host, candidate, budget, {})
        candidate["children"][1]["obligation_id"] = "check-2"
        plan = dispatch.bind_dispatch(route, host, candidate, budget, {})
        ledger = dispatch.DispatchLedger(host, budget)
        ledger.register(plan, route, candidate, {})
        ledger.preflight(plan, "child-1")
        with self.assertRaisesRegex(ValueError, "outstanding"):
            ledger.register(plan, route, candidate, {})
        actual = readback(host, plan, candidate["children"][0])
        actual.pop("cost_evidence")
        receipt = ledger.record(plan, "child-1", actual)
        self.assertEqual(receipt["status"], "MATCHED")
        self.assertEqual(receipt["cost_evidence_status"], "UNKNOWN")
        self.assertTrue(receipt["dispatch_blocked"])
        with self.assertRaisesRegex(ValueError, "halted"):
            ledger.preflight(plan, "child-2")


    def test_full_run_missing_evidence_and_cost_scope(self):
        for mutation in ("missing_scope", "missing_change", "missing_terminal", "other_unit", "child_scope", "over_ceiling"):
            with self.subTest(mutation=mutation):
                host, budget, candidate, route = fixture()
                plan = dispatch.bind_dispatch(route, host, candidate, budget, {})
                ledger = dispatch.DispatchLedger(host, budget)
                ledger.register(plan, route, candidate, {})
                ledger.preflight(plan, "child-1")
                actual = readback(host, plan, plan["children"][0])
                if mutation.startswith("missing"):
                    actual.pop({"missing_scope": "binding_scope", "missing_change": "binding_changed",
                                "missing_terminal": "native_status"}[mutation])
                elif mutation == "other_unit":
                    actual["cost_evidence"]["unit"] = "HOST_USAGE_UNITS"
                elif mutation == "child_scope":
                    actual["cost_evidence"]["scope"] = "CHILD_EXECUTION"
                else:
                    actual["cost_evidence"]["value"] = 301
                result = ledger.record(plan, "child-1", actual)
                self.assertTrue(result["dispatch_blocked"])
                if mutation.startswith("missing"):
                    self.assertFalse(result["eligible_for_result"])
                elif mutation == "over_ceiling":
                    self.assertTrue(result["cost_ceiling_exceeded"])
                else:
                    self.assertEqual(result["cost_evidence_status"], "INCOMPARABLE")


if __name__ == "__main__":
    unittest.main()

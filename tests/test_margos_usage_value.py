import sys
import unittest
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/margos/scripts"))
from margos_value import admit_operations, choose_sufficient_candidate, evaluate_value_of_call

def candidate(name, money, latency, tokens, **kwargs):
    return {"operation_id": name, "host_capability_proof": "host-receipt",
            "equivalence_proof_id": "equivalence",
            "cost": {"money_microunits": money, "model_tokens": tokens,
                     "latency_ms_p50": latency, "latency_ms_p95": latency,
                     "retrieval_bytes": 2, "verification_cost_units": 1}, **kwargs}


def opportunity(**kwargs):
    base = {"opportunity_id": "usage", "fallback_operation_id": "direct",
            "host_can_exploit_result": True,
            "cost_basis": "MEASURED", "cost_evidence_id": "observed:123",
            "cost_scope": "END_TO_END", "scope_evidence_id": "scope:123", "cost_unit": "MONEY",
            "cost_model_version": "v1", "jev_latency_budget_ms": 10,
            "jev_cost_budget_microunits": 20, "jev_incremental_cost_microunits": 10,
            "candidates": [candidate("direct", 100, 100, 100), candidate("cheaper", 50, 80, 50)]}
    base.update(kwargs)
    return base


def evaluate(raw, **kwargs):
    return evaluate_value_of_call(raw, calibration_status="CALIBRATED_FOR_FROZEN_SUITE", **kwargs)


class UsageValueTests(unittest.TestCase):
    def test_cost_first_respects_net_money_and_signed_loss(self):
        raw = opportunity(candidates=[candidate("direct",100,100,100),candidate("fast",120,10,80)])
        result = evaluate(raw)
        self.assertFalse(result.admitted)
        self.assertEqual(result.max_possible_saving["money_microunits"], -20)
        self.assertEqual(result.max_possible_saving["latency_ms_p95"], 90)
        self.assertTrue(evaluate(opportunity()).admitted)
        self.assertFalse(evaluate(opportunity(jev_incremental_cost_microunits=25)).admitted)
        self.assertFalse(evaluate(opportunity(jev_cost_budget_microunits=0)).admitted)

    def test_missing_and_unknown_evidence(self):
        self.assertFalse(evaluate_value_of_call(opportunity()).admitted)
        self.assertFalse(evaluate(opportunity(cost_basis="UNKNOWN")).admitted)
        self.assertFalse(evaluate(opportunity(cost_unit="UNKNOWN")).admitted)
        self.assertFalse(evaluate(opportunity(cost_scope="UNKNOWN")).admitted)
        self.assertFalse(evaluate(opportunity(cost_basis="SYNTHETIC")).admitted)
        self.assertTrue(evaluate(opportunity(cost_basis="SYNTHETIC"), synthetic=True).admitted)
        raw = opportunity()
        del raw["candidates"][0]["cost"]["model_tokens"]
        self.assertFalse(evaluate(raw).admitted)

    def test_admitted_candidates_not_latency_ranking(self):
        raw = opportunity(candidates=[candidate("direct",100,100,100),candidate("expensive",101,2,40),
                                     candidate("cheaper",50,80,50),candidate("cheap",40,90,40)])
        result = evaluate(raw)
        self.assertEqual(set(result.candidate_operation_ids), {"cheaper", "cheap"})
        chosen = choose_sufficient_candidate(raw, {"expensive":1,"cheaper":1,"cheap":1}, .8,
                                            admitted_operation_ids=result.candidate_operation_ids)
        self.assertEqual(chosen["operation_id"], "cheap")
        self.assertEqual(choose_sufficient_candidate(raw, {"expensive":1}, .8,
                         admitted_operation_ids=result.candidate_operation_ids)["operation_id"], "direct")

    def test_non_cost_objective_explicit_ceiling(self):
        raw = opportunity(candidates=[candidate("direct",100,100,100),candidate("fast",120,10,100)],
                          objective="LATENCY_FIRST", max_total_cost_microunits=140)
        self.assertFalse(evaluate(raw).admitted)
        raw["objective_approved"] = True
        self.assertTrue(evaluate(raw).admitted)
        raw["max_total_cost_microunits"] = 129
        self.assertFalse(evaluate(raw).admitted)
        raw["objective"] = "QUALITY"
        self.assertFalse(evaluate(raw).admitted)

    def test_deterministic_independent_of_jev_but_requires_equivalence(self):
        raw = opportunity(jev_cost_budget_microunits=0)
        self.assertEqual(admit_operations(raw), ("cheaper",))
        copied = deepcopy(raw)
        copied["candidates"][1]["equivalence_proof_id"] = ""
        self.assertEqual(admit_operations(copied), ())
        self.assertEqual(admit_operations(opportunity(cost_basis="SYNTHETIC")), ())


if __name__ == "__main__":
    unittest.main()

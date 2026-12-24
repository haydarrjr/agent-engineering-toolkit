"""Host-shaped input tests; all host/account evidence is mocked, never live."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/margos/scripts"))
import margos_decide as routing
import margos_dispatch as dispatch


def example(provider="openai"):
    parent = {"provider": provider, "model": "observed-root-model", "effort": "low"}
    scout = {"provider": provider, "model": "observed-cheap-model", "effort": "high"}
    cap = "host-receipt-1"
    def cost(money,tokens,latency):
        return dict(money_microunits=money,model_tokens=tokens,latency_ms_p50=latency,
                    latency_ms_p95=latency,retrieval_bytes=25,verification_cost_units=1)
    def binding(value, classes, proof):
        return {**value,"compute_classes":classes,"proof_id":proof}
    host = dict(host_id=provider + "-host",session_id="demo",capability_receipt_id=cap,control_proof_id="ctrl",
                proof_source="HOST_NATIVE",subagents_proven=True,per_child_model_control_proven=True,
                reasoning_control_proven=True,concurrency_proven=True,isolation_proven=True,
                available_compute_classes=["ECONOMY_READ","BALANCED_EXEC","FRONTIER_REASONING"],
                parent_binding=parent,available_bindings=[
                    binding(parent,["ECONOMY_READ","BALANCED_EXEC"],"root-proof"),
                    binding(scout,["ECONOMY_READ"],"scout-proof")],
                cost_evidence_ids=["measured-1"],scope_evidence_ids=["scope-1"],
                equivalence_evidence_ids=["equal-1"],quality_evidence_ids=["quality-1"])
    child = dict(child_id="scout-1",role="SCOUT",**scout,compute="ECONOMY_READ",
                 obligation_id="map",proof_id="scout-proof")
    return dict(task={"mutation_kind":"READ_ONLY"},host=host,authority={},work_shape={"parallel_safe":True,"obligation_count":3},
                evidence={},budget={"max_children":1,"max_escalations":0,"children_used":0,"escalations_used":0,"counter_receipt_id":"count"},
                execution_opportunity=dict(opportunity_id="case",fallback_operation_id="direct",host_can_exploit_result=True,
                    cost_basis="MEASURED",cost_evidence_id="measured-1",cost_scope="END_TO_END",
                    scope_evidence_id="scope-1",cost_unit="CREDIT_PROXY",cost_model_version="proxy-v1",
                    candidates=[dict(operation_id="direct",coordination="DIRECT",compute="ECONOMY_READ",role="PRIMARY",
                                     parent_binding=parent,host_capability_proof=cap,children=[],escalations=0,cost=cost(50,500,500)),
                                dict(operation_id="scout",coordination="TRANSFER",compute="ECONOMY_READ",role="SCOUT",
                                     host_capability_proof=cap,children=[child],escalations=0,
                                     equivalence_proof_id="equal-1",cost=cost(20,200,250))]))


class ProductionRouting(unittest.TestCase):
    def test_exact_economic_binding_both_hosts(self):
        for provider in ("openai","anthropic"):
            with self.subTest(provider=provider):
                raw=example(provider)
                result=routing.decide(raw)
                self.assertEqual(result["selected"]["operation_id"],"scout")
                plan=result["dispatch_plan"]
                self.assertEqual(plan["children"][0]["provider"],provider)
                self.assertEqual(result["admission"]["decision"],"SKIP")
                self.assertEqual(result["host_execution"]["status"],"PENDING")
                self.assertEqual(result["evaluation_mode"],"PRODUCTION_PROPOSAL")

    def test_missing_cost_binding_usage_proof_and_same_model_direct(self):
        for changed in ("cost","proof_source","per_child_model_control_proven","reasoning_control_proven",
                        "counter_receipt_id","cost_evidence_ids","scope_evidence_ids","equivalence_evidence_ids",
                        "same_binding"):
            with self.subTest(changed=changed):
                raw=example()
                if changed == "cost":
                    raw["execution_opportunity"]["cost_basis"]="UNKNOWN"
                elif changed == "counter_receipt_id":
                    raw["budget"].pop(changed)
                elif changed == "same_binding":
                    child=raw["execution_opportunity"]["candidates"][1]["children"][0]
                    child.update(raw["host"]["parent_binding"],proof_id="root-proof")
                elif changed.endswith("_ids"):
                    raw["host"][changed]=[]
                else:
                    raw["host"].pop(changed)
                result=routing.decide(raw)
                self.assertEqual(result["selected"]["coordination"],"DIRECT")
                self.assertNotIn("dispatch_plan",result)

    def test_budget_and_hard_evidence_mandatory(self):
        raw=example();raw["budget"]["max_children"]=0
        self.assertEqual(routing.decide(raw)["selected"]["coordination"],"DIRECT")
        raw["evidence"]["verification_failed"]=True
        self.assertEqual(routing.decide(raw)["selected"]["disposition"],"HALT")
        raw["host"]["available_bindings"][0]["compute_classes"].append("FRONTIER_REASONING")
        self.assertEqual(routing.decide(raw)["selected"]["coordination"],"DIRECT")
        raw["task"]["independent_review_required"]=True
        self.assertEqual(routing.decide(raw)["selected"]["disposition"],"HALT")
        raw=example();raw["budget"]["children_used"]=1
        self.assertEqual(routing.decide(raw)["selected"]["coordination"],"DIRECT")

    def test_no_abstract_fanout_or_unresolved_user_constraint(self):
        raw=example()
        child2=deepcopy(raw["execution_opportunity"]["candidates"][1]["children"][0])
        child2.update(child_id="scout-2",obligation_id="check")
        raw["execution_opportunity"]["candidates"][1]["coordination"]="DELEGATED"
        raw["execution_opportunity"]["candidates"][1]["children"].append(child2)
        self.assertEqual(routing.decide(raw)["selected"]["coordination"],"DIRECT")
        raw=example();raw["authority"]["explicit_model_provider_constraint"]="user insists model X"
        self.assertEqual(routing.decide(raw)["selected"]["disposition"],"HALT")

    def test_explicit_quality_mode_with_receipt_and_ceiling(self):
        raw=example("anthropic")
        opp=raw["execution_opportunity"]
        opp.update(objective="QUALITY",objective_approved=True,max_total_cost_microunits=25)
        candidate=opp["candidates"][1]
        candidate["quality_gain_proof_id"]="quality-1"
        candidate["role"]="INDEPENDENT_CRITIC"
        candidate["children"][0]["role"]="INDEPENDENT_CRITIC"
        raw["task"]["independent_review_required"]=True
        self.assertEqual(routing.decide(raw)["selected"]["disposition"],"HALT")
        raw["authority"]["objective_approved"]=True
        self.assertEqual(routing.decide(raw)["selected"]["role"],"INDEPENDENT_CRITIC")
        opp["max_total_cost_microunits"]=19
        self.assertEqual(routing.decide(raw)["selected"]["disposition"],"HALT")


if __name__ == "__main__":
    unittest.main()

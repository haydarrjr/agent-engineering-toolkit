#!/usr/bin/env python3
"""MARGOS vNext deterministic Policy and provider-neutral typed Reflex contracts."""
from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Mapping, Protocol

import margos_value
import margos_dispatch

POLICY_VERSION = "margos-policy/v3"
REFLEX_REQUEST_VERSION = "margos-reflex-request/v2"
REFLEX_RESULT_VERSION = "margos-reflex-result/v2"
ROUTE_RECEIPT_VERSION = "margos-route-receipt/v2"
ROOT = Path(__file__).resolve().parents[1]
QUESTION_DOC = json.loads((ROOT/"contracts/question-set-v2.json").read_text(encoding="utf-8"))
THRESHOLD_DOC = json.loads((ROOT/"contracts/threshold-policy-v2.json").read_text(encoding="utf-8"))
QUESTION_SET_VERSION = QUESTION_DOC["version"]
THRESHOLD_POLICY_VERSION = THRESHOLD_DOC["version"]
QUESTION_SET = tuple(QUESTION_DOC["questions"])
THRESHOLDS = {
    key: float(THRESHOLD_DOC[key])
    for key in (
        "choice_min_margin",
        "ambiguity_escalation",
        "verification_escalation",
        "direct_escalation",
        "candidate_sufficiency",
        "independent_critic",
        "transfer_sufficient",
    )
}
ROUTING_THRESHOLD_KEYS = frozenset(THRESHOLDS)


def dead_thresholds() -> set[str]:
    """Return threshold fields present in the contract but unused by routing."""
    return set(THRESHOLD_DOC) - ROUTING_THRESHOLD_KEYS - {"version", "selection"}

class Coordination(str, Enum):
    DIRECT="DIRECT"; TRANSFER="TRANSFER"; DELEGATED="DELEGATED"; SERIALIZED="SERIALIZED"

class Disposition(str, Enum):
    PROCEED="PROCEED"; FALLBACK_DIRECT="FALLBACK_DIRECT"; HALT="HALT"

class ComputeTier(str, Enum):
    ECONOMY_READ="ECONOMY_READ"; BALANCED_EXEC="BALANCED_EXEC"; FRONTIER_REASONING="FRONTIER_REASONING"

class Role(str, Enum):
    PRIMARY="PRIMARY"; SCOUT="SCOUT"; WORKER="WORKER"; VERIFIER="VERIFIER"; INDEPENDENT_CRITIC="INDEPENDENT_CRITIC"

class CalibrationStatus(str, Enum):
    UNKNOWN="UNKNOWN"; UNCALIBRATED="UNCALIBRATED"; CALIBRATED_FOR_FROZEN_SUITE="CALIBRATED_FOR_FROZEN_SUITE"; STALE="STALE"

class ReflexProvider(Protocol):
    def evaluate(self, request: Mapping[str, Any], questions: tuple[dict[str, Any], ...]) -> Mapping[str, Any]: ...


class AdmissionReason(str, Enum):
    CALL_REFLEX = "CALL_REFLEX"
    SKIP_POLICY_SUFFICIENT = "SKIP_POLICY_SUFFICIENT"
    SKIP_NO_MATERIAL_ROUTE_DELTA = "SKIP_NO_MATERIAL_ROUTE_DELTA"
    SKIP_NO_AVOIDABLE_OPERATION = "SKIP_NO_AVOIDABLE_OPERATION"
    SKIP_NO_MATERIAL_VALUE_DELTA = "SKIP_NO_MATERIAL_VALUE_DELTA"
    SKIP_HOST_CANNOT_EXPLOIT_RESULT = "SKIP_HOST_CANNOT_EXPLOIT_RESULT"
    SKIP_CACHE_HIT = "SKIP_CACHE_HIT"
    SKIP_LATENCY_BUDGET = "SKIP_LATENCY_BUDGET"
    SKIP_COST_BUDGET = "SKIP_COST_BUDGET"
    SKIP_UNCALIBRATED_VALUE_MODEL = "SKIP_UNCALIBRATED_VALUE_MODEL"
    SKIP_BUDGET = "SKIP_BUDGET"
    SKIP_DISABLED = "SKIP_DISABLED"


@dataclass(frozen=True)
class ReflexAdmission:
    decision: str
    reason: str
    detail: str
    policy_state_sha256: str

    @property
    def admitted(self) -> bool:
        return self.decision == AdmissionReason.CALL_REFLEX.value


_UNSET_OPPORTUNITY = object()

@dataclass(frozen=True)
class FixtureReflexProvider:
    answers: Mapping[str, Any]
    provider_id: str = "fixture"
    def evaluate(self, request, questions):
        del request, questions
        return {
            "schema_version":REFLEX_RESULT_VERSION,
            "provider":{"kind":self.provider_id,"status":"AVAILABLE","calibration_status":"UNCALIBRATED"},
            "question_set_sha256":question_set_sha256(),
            "answers":dict(self.answers),
        }

def _canon(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",",":"), ensure_ascii=False, allow_nan=False)

def _hash(value: Any) -> str:
    return hashlib.sha256(_canon(value).encode()).hexdigest()

def question_set_sha256() -> str:
    return _hash(QUESTION_DOC)


def threshold_policy_sha256() -> str:
    return _hash(THRESHOLD_DOC)

def _bool(obj, key, default=False):
    value=obj.get(key, default)
    if not isinstance(value,bool): raise ValueError(f"{key} must be boolean")
    return value

def _nonnegative_int(obj, key, default=0):
    value = obj.get(key, default)
    if type(value) is not int or value < 0:
        raise ValueError(f"{key} must be a nonnegative integer")
    return value


def normalize_state(raw: Mapping[str, Any], *, synthetic: bool = False) -> dict[str, Any]:
    if not isinstance(raw,Mapping): raise ValueError("routing state must be an object")
    task,host,auth,work,ev,budget=(raw.get(k,{}) for k in ("task","host","authority","work_shape","evidence","budget"))
    for name,value in (("task",task),("host",host),("authority",auth),("work_shape",work),("evidence",ev),("budget",budget)):
        if not isinstance(value,Mapping): raise ValueError(f"{name} must be an object")
    mutation=str(task.get("mutation_kind","READ_ONLY")).upper()
    if mutation not in {"READ_ONLY","LOCAL_WRITE","REMOTE_WRITE","DESTRUCTIVE_OR_PRODUCTION"}: raise ValueError("unsupported mutation kind")
    available=host.get("available_compute_classes",[x.value for x in ComputeTier])
    if not isinstance(available,list) or not available or any(x not in {y.value for y in ComputeTier} for x in available):
        raise ValueError("invalid available_compute_classes")
    constraint=auth.get("explicit_model_provider_constraint")
    if constraint is not None and not isinstance(constraint,str): raise ValueError("invalid model/provider constraint")
    normalized = {
      "schema_version":"margos-routing-state/v2",
      "task":{"objective":str(task.get("objective","")),"task_kind":str(task.get("task_kind","GENERAL")),"mutation_kind":mutation,"requested_outcome":str(task.get("requested_outcome","")),"verification_obligation":str(task.get("verification_obligation","")),"trivial":_bool(task,"trivial"),"independent_review_required":_bool(task,"independent_review_required")},
      "host":{"host_id":str(host.get("host_id","UNKNOWN")),"subagents_proven":_bool(host,"subagents_proven"),"per_child_model_control_proven":_bool(host,"per_child_model_control_proven"),"reasoning_control_proven":_bool(host,"reasoning_control_proven"),"concurrency_proven":_bool(host,"concurrency_proven"),"isolation_proven":_bool(host,"isolation_proven"),"available_compute_classes":list(dict.fromkeys(available))},
      "authority":{"explicit_model_provider_constraint":constraint,"remote_write_authorized":_bool(auth,"remote_write_authorized"),"destructive_or_production_authorized":_bool(auth,"destructive_or_production_authorized"),"unresolved_external_effect":_bool(auth,"unresolved_external_effect")},
      "work_shape":{"obligation_count":max(0,int(work.get("obligation_count",1))),"overlapping_write_scopes":_bool(work,"overlapping_write_scopes"),"shared_state":_bool(work,"shared_state"),"parallel_safe":_bool(work,"parallel_safe"),"route_equivalent":_bool(work,"route_equivalent")},
      "evidence":{"verification_failed":_bool(ev,"verification_failed"),"conflicting_sources":_bool(ev,"conflicting_sources"),"unresolved_ambiguity":_bool(ev,"unresolved_ambiguity"),"cross_system_impact":_bool(ev,"cross_system_impact"),"high_impact_correctness_or_security":_bool(ev,"high_impact_correctness_or_security")},
      "budget":{"max_children":_nonnegative_int(budget,"max_children",1 if synthetic else 0),"max_escalations":_nonnegative_int(budget,"max_escalations",1 if synthetic else 0),"cost_class":str(budget.get("cost_class","UNSPECIFIED")),"latency_class":str(budget.get("latency_class","UNSPECIFIED"))},
    }
    for section, keys in (
        ("host", ("session_id", "capability_receipt_id", "control_proof_id", "proof_source", "synthetic", "parent_binding", "available_bindings", "cost_evidence_ids", "scope_evidence_ids", "equivalence_evidence_ids", "quality_evidence_ids")),
        ("authority", ("binding_constraint", "objective_approved", "allow_same_binding")),
        ("budget", ("children_used", "escalations_used", "counter_receipt_id")),
    ):
        source = raw.get(section, {})
        for key in keys:
            if key in source:
                normalized[section][key] = source[key]
    if "execution_opportunity" in raw:
        normalized["execution_opportunity"] = margos_value.normalize_opportunity(raw.get("execution_opportunity"))
    return normalized

def _safe_compute(state, admissible):
    evidence=state["evidence"]
    hard=any(evidence[k] for k in ("verification_failed","conflicting_sources","unresolved_ambiguity","cross_system_impact","high_impact_correctness_or_security"))
    if hard and "FRONTIER_REASONING" in admissible: return "FRONTIER_REASONING"
    if state["task"]["mutation_kind"]=="READ_ONLY" and "ECONOMY_READ" in admissible: return "ECONOMY_READ"
    if "BALANCED_EXEC" in admissible: return "BALANCED_EXEC"
    if "FRONTIER_REASONING" in admissible: return "FRONTIER_REASONING"
    if admissible: return admissible[0]
    raise ValueError("no admissible compute")

def _default_role(state, coordination):
    if coordination=="DIRECT": return "PRIMARY"
    kind=state["task"]["task_kind"].upper()
    if kind in {"VERIFY","VERIFICATION","REVIEW"}: return "VERIFIER"
    if state["task"]["mutation_kind"]=="READ_ONLY": return "SCOUT"
    return "WORKER"

def _abstract_policy(raw: Mapping[str, Any], *, synthetic=False) -> dict[str, Any]:
    state=normalize_state(raw, synthetic=synthetic); rules=[]; blocked=[]
    coordination=[x.value for x in Coordination]
    compute=[x.value for x in ComputeTier if x.value in state["host"]["available_compute_classes"]]
    roles=[x.value for x in Role]
    def rule(i,d): rules.append({"rule_id":i,"detail":d})
    def block(k,v,i): blocked.append({"kind":k,"value":v,"rule_id":i})
    auth=state["authority"]; mutation=state["task"]["mutation_kind"]
    if auth["unresolved_external_effect"]:
        rule("MARGOS-POL-001","Unresolved external effect requires authoritative reconciliation.")
        return _pre(state,"HALT",coordination,compute,roles,rules,blocked,None,False)
    if mutation=="REMOTE_WRITE" and not auth["remote_write_authorized"]:
        rule("MARGOS-POL-002","Remote write is not authorized.")
        return _pre(state,"HALT",coordination,compute,roles,rules,blocked,None,False)
    if mutation=="DESTRUCTIVE_OR_PRODUCTION" and not auth["destructive_or_production_authorized"]:
        rule("MARGOS-POL-003","Destructive or production effect is not authorized.")
        return _pre(state,"HALT",coordination,compute,roles,rules,blocked,None,False)
    if state["task"]["trivial"]:
        rule("MARGOS-POL-011", "Explicitly trivial work uses the direct lowest safe route.")
        forced={"disposition":"PROCEED","coordination":"DIRECT","compute":_safe_compute(state,compute),"role":"PRIMARY"}
        return _pre(state,"PROCEED",coordination,compute,roles,rules,blocked,forced,False)
    if mutation!="READ_ONLY" and "ECONOMY_READ" in compute:
        compute.remove("ECONOMY_READ"); block("compute","ECONOMY_READ","MARGOS-POL-004"); rule("MARGOS-POL-004","ECONOMY_READ is read-only.")
    hard_evidence = any(
        state["evidence"][key]
        for key in (
            "verification_failed",
            "conflicting_sources",
            "unresolved_ambiguity",
            "cross_system_impact",
            "high_impact_correctness_or_security",
        )
    )
    if hard_evidence and "FRONTIER_REASONING" in compute:
        # These are deterministic Policy signals, not Reflex opinions.  JEV
        # may still propose coordination/role details for an admitted route,
        # but it cannot turn a failed or high-impact verification obligation
        # into a cheaper compute tier.
        for value in ("ECONOMY_READ", "BALANCED_EXEC"):
            if value in compute:
                compute.remove(value)
                block("compute", value, "MARGOS-POL-012")
        rule(
            "MARGOS-POL-012",
            "Hard verification evidence fixes the minimum compute tier at FRONTIER_REASONING.",
        )
    if not compute:
        rule("MARGOS-POL-010","No admissible required tier remains.")
        return _pre(state,"HALT",coordination,compute,roles,rules,blocked,None,False)
    if not state["host"]["subagents_proven"]:
        for value in list(coordination):
            if value!="DIRECT": coordination.remove(value); block("coordination",value,"MARGOS-POL-005")
        rule("MARGOS-POL-005","Subagent capability is not proven; fall back to the root.")
        forced={"disposition":"FALLBACK_DIRECT","coordination":"DIRECT","compute":_safe_compute(state,compute),"role":"PRIMARY"}
        return _pre(state,"FALLBACK_DIRECT",coordination,compute,roles,rules,blocked,forced,False)
    unsafe_parallel=state["work_shape"]["overlapping_write_scopes"] or state["work_shape"]["shared_state"] or not state["work_shape"]["parallel_safe"] or not state["host"]["concurrency_proven"] or state["work_shape"]["obligation_count"]<=1
    if unsafe_parallel and "DELEGATED" in coordination:
        coordination.remove("DELEGATED"); block("coordination","DELEGATED","MARGOS-POL-006"); rule("MARGOS-POL-006","Parallel delegation requires disjoint scopes, multiple obligations, parallel safety, and proven host concurrency.")
    if auth["explicit_model_provider_constraint"]: rule("MARGOS-POL-009","Explicit user model/provider constraint is preserved.")
    if not compute:
        rule("MARGOS-POL-010","No compute tier remains after deterministic filtering.")
        return _pre(state,"HALT",coordination,compute,roles,rules,blocked,None,False)
    if hard_evidence and "FRONTIER_REASONING" not in compute:
        rule("MARGOS-POL-014", "Required reasoning floor unavailable.")
        return _pre(state,"HALT",coordination,compute,roles,rules,blocked,None,False)
    if hard_evidence:
        policy_coordination = (
            "TRANSFER"
            if "TRANSFER" in coordination and state["host"]["subagents_proven"]
            else "DIRECT"
        )
        policy_role = (
            "INDEPENDENT_CRITIC"
            if "INDEPENDENT_CRITIC" in roles and state["host"]["subagents_proven"]
            else "PRIMARY"
        )
        forced = {
            "disposition": "PROCEED",
            "coordination": policy_coordination,
            "compute": "FRONTIER_REASONING",
            "role": policy_role,
        }
        rule(
            "MARGOS-POL-013",
            "Hard verification evidence fixes the safe coordination and critic role deterministically.",
        )
        return _pre(state,"PROCEED",coordination,compute,roles,rules,blocked,forced,False)
    if len(coordination)==1 and len(compute)==1:
        forced={"disposition":"PROCEED","coordination":coordination[0],"compute":compute[0],"role":_default_role(state,coordination[0])}
        return _pre(state,"PROCEED",coordination,compute,roles,rules,blocked,forced,False)
    return _pre(state,"PROCEED",coordination,compute,roles,rules,blocked,None,True)

def _binding_key(binding):
    if not isinstance(binding, Mapping):
        return None
    key = tuple(binding.get(field) for field in ("provider", "model", "effort"))
    return key if all(isinstance(value, str) and value.strip() for value in key) else None


def _verified_id(value, inventory):
    return (isinstance(value,str) and bool(value.strip()) and isinstance(inventory,list)
            and value in inventory)


def _parent_classes(host):
    parent = _binding_key(host.get("parent_binding"))
    if parent is None or host.get("proof_source") != "HOST_NATIVE" or host.get("synthetic") is True or not host.get("capability_receipt_id"):
        return set()
    matches = []
    for binding in host.get("available_bindings", []):
        if (isinstance(binding, Mapping) and _binding_key(binding) == parent and isinstance(binding.get("proof_id"), str)
                and binding["proof_id"].strip()):
            matches.append(set(binding.get("compute_classes", [])))
    return matches[0] if len(matches) == 1 else set()


def _direct_decision(state, minimum, *, operation_id=None):
    parent_classes = _parent_classes(state["host"])
    tiers = [item.value for item in ComputeTier]
    hard = minimum == "FRONTIER_REASONING"
    required_independent = state["task"]["independent_review_required"]
    compatible = minimum in parent_classes or any(
        level in parent_classes for level in tiers[tiers.index(minimum):]
    )
    if hard and not compatible or required_independent:
        return {"disposition": "HALT", "coordination": None, "compute": None, "role": None,
                "reason": "INDEPENDENT_REVIEW_REQUIRED" if required_independent else "PARENT_REASONING_FLOOR_UNPROVEN",
                "operation_id": None}
    constraint = state["authority"].get("binding_constraint")
    if (state["authority"].get("explicit_model_provider_constraint") and constraint is None) or (constraint is not None and _binding_key(constraint) != _binding_key(state["host"].get("parent_binding"))):
        return {"disposition": "HALT", "coordination": None, "compute": None, "role": None,
                "reason": "PARENT_MODEL_CONSTRAINT_UNPROVEN", "operation_id": None}
    return {"disposition": "FALLBACK_DIRECT", "coordination": "DIRECT", "compute": minimum,
            "role": "PRIMARY", "operation_id": operation_id,
            "reason": "DIRECT_DEFAULT", "parent_capability_proven": compatible}


def _production_policy(pre):
    """Admit executable *operations*, not abstract labels. No synthetic costs enter here."""
    state = pre["state"]
    if pre["disposition"] == "HALT":
        return pre
    host, auth, budget, work = (state[k] for k in ("host", "authority", "budget", "work_shape"))
    hard = any(state["evidence"].values())
    minimum = ("FRONTIER_REASONING" if hard else "ECONOMY_READ" if
               state["task"]["mutation_kind"] == "READ_ONLY" else "BALANCED_EXEC")
    opportunity = state.get("execution_opportunity")
    direct = _direct_decision(state, minimum)
    tiers = [item.value for item in ComputeTier]
    permitted = set(tiers[tiers.index(minimum):])
    rules = pre["rules"]
    if not host["subagents_proven"] or not host["per_child_model_control_proven"] or not host["reasoning_control_proven"]:
        rules.append({"rule_id":"MARGOS-POL-015", "detail":"Exact per-child model and effort controls unproven."})
        opportunity = None
    if state["task"]["trivial"] or work["route_equivalent"] or budget["max_children"] == 0:
        opportunity = None
    if auth["explicit_model_provider_constraint"] and not auth.get("binding_constraint"):
        opportunity = None
    filtered = None
    if opportunity is not None and (
        not _verified_id(opportunity.get("cost_evidence_id"), host.get("cost_evidence_ids", [])) or
        not _verified_id(opportunity.get("scope_evidence_id"), host.get("scope_evidence_ids", []))
    ):
        opportunity = None
    if opportunity is not None:
        candidates = []
        fallback_id = opportunity["fallback_operation_id"]
        parent_classes = _parent_classes(host)
        root_binding = _binding_key(host.get("parent_binding"))
        objective = opportunity.get("objective", "COST_FIRST")
        if objective != "COST_FIRST" and auth.get("objective_approved") is not True:
            opportunity = None
        else:
            for candidate in opportunity["candidates"]:
                coord, compute = candidate["coordination"], candidate["compute"]
                if coord not in pre["admissible"]["coordination"] or compute not in permitted:
                    continue
                if candidate["operation_id"] == fallback_id:
                    if (coord == "DIRECT" and candidate.get("role") in (None,"PRIMARY")
                            and compute in parent_classes and root_binding is not None
                            and candidate.get("host_capability_proof") == host.get("capability_receipt_id")
                            and _binding_key(candidate.get("parent_binding")) == root_binding
                            and candidate.get("children", []) == []
                            and candidate.get("escalations") == 0):
                        candidates.append({**candidate, "role":"PRIMARY"})
                    continue
                # A claimed direct alternative must not switch the root model/effort.
                if coord == "DIRECT":
                    continue
                try:
                    children = margos_dispatch.validate_candidate(host, candidate, budget, auth)
                except (TypeError, ValueError, KeyError):
                    continue
                if candidate.get("role") not in {item.value for item in Role if item != Role.PRIMARY}:
                    continue
                if hard and any(child.get("compute") != "FRONTIER_REASONING" for child in children):
                    continue
                if state["task"]["independent_review_required"] and not any(
                    child.get("role") == "INDEPENDENT_CRITIC" for child in children
                ):
                    continue
                if any(_binding_key(child) == root_binding for child in children) and (
                    objective == "COST_FIRST" or auth.get("allow_same_binding") is not True
                ):
                    continue
                if coord == "DELEGATED" and (len(children) < 2 or len(children) > work["obligation_count"]):
                    continue
                if coord == "TRANSFER" and len(children) != 1:
                    continue
                eq = candidate.get("equivalence_proof_id")
                quality = candidate.get("quality_gain_proof_id")
                if objective == "QUALITY" and not _verified_id(quality, host.get("quality_evidence_ids", [])):
                    continue
                candidates.append({**candidate,"children":children,
                                   "equivalence_proof_id":eq if _verified_id(eq, host.get("equivalence_evidence_ids", [])) else ""})
            if any(candidate["operation_id"] == fallback_id for candidate in candidates):
                filtered = {**opportunity,"candidates":candidates}
    if filtered:
        admitted = set(margos_value.admit_operations(filtered, synthetic=False, require_equivalence=False))
        candidates = [candidate for candidate in filtered["candidates"]
                      if candidate["operation_id"] == filtered["fallback_operation_id"] or candidate["operation_id"] in admitted]
        filtered = {**filtered,"candidates":candidates}
        equivalent = margos_value.admit_operations(filtered, synthetic=False, require_equivalence=True)
        # Do not trade away an explicitly required independent verdict.
        eligible = [candidate for candidate in candidates if candidate["operation_id"] in equivalent]
        if eligible:
            choice = margos_value.choose_sufficient_candidate(
                filtered, {candidate["operation_id"]:1.0 for candidate in eligible},
                1.0, admitted_operation_ids=equivalent)
            if choice["operation_id"] != filtered["fallback_operation_id"]:
                direct = {"coordination":choice["coordination"],"compute":choice["compute"],"role":choice["role"],
                          "disposition":"PROCEED","operation_id":choice["operation_id"],
                          "reason":"EVIDENCED_INCREMENTAL_VALUE"}
        if direct.get("reason") == "EVIDENCED_INCREMENTAL_VALUE":
            # A verified equivalent alternative needs no optional semantic call.
            return {**pre,"disposition":"PROCEED","forced_route":direct,"reflex_useful":False,
                    "admissible":{"coordination":[direct["coordination"]],"compute":[direct["compute"]],"roles":[direct["role"]]},
                    "admitted_opportunity":filtered}
        if direct["coordination"] == "DIRECT":
            fallback = next(candidate for candidate in candidates if candidate["operation_id"] == filtered["fallback_operation_id"])
            direct.update(operation_id=fallback["operation_id"], compute=fallback["compute"])
    # Keep a comparable standalone baseline; no delegate is admitted without it.
    if filtered and len(filtered["candidates"]) > 1:
        coords = list(dict.fromkeys(candidate["coordination"] for candidate in filtered["candidates"]))
        computes = list(dict.fromkeys(candidate["compute"] for candidate in filtered["candidates"]))
        roles = list(dict.fromkeys(candidate["role"] for candidate in filtered["candidates"]))
        if direct["disposition"] == "HALT":
            # An unsupported required floor/independent verdict must not silently degrade.
            filtered = None
        else:
            return {**pre, "disposition":"PROCEED", "forced_route":None, "reflex_useful":True,
                    "admissible":{"coordination":coords,"compute":computes,"roles":roles},
                    "admitted_opportunity":filtered,"deterministic_route":direct}
    rules.append({"rule_id":"MARGOS-POL-016", "detail":"No positively evidenced admissible child operation."})
    if direct["disposition"] == "HALT":
        return {**pre,"disposition":"HALT","forced_route":None,"reflex_useful":False,
                "admissible":{"coordination":[],"compute":[],"roles":[]},"halt_reason":direct["reason"]}
    return {**pre,"disposition":"FALLBACK_DIRECT","forced_route":direct,"reflex_useful":False,
            "admissible":{"coordination":["DIRECT"],"compute":[direct["compute"]],"roles":["PRIMARY"]}}


def policy_pre_evaluate(raw: Mapping[str, Any], *, synthetic=False) -> dict[str, Any]:
    pre = _abstract_policy(raw, synthetic=synthetic)
    pre["evaluation_mode"] = "SYNTHETIC_NON_EXECUTABLE" if synthetic else "PRODUCTION_PROPOSAL"
    return pre if synthetic else _production_policy(pre)


def _pre(state,disposition,coordination,compute,roles,rules,blocked,forced,reflex):
    return {"policy_version":POLICY_VERSION,"state":state,"state_sha256":_hash(state),"disposition":disposition,"admissible":{"coordination":coordination,"compute":compute,"roles":roles},"blocked":blocked,"rules":rules,"forced_route":forced,"reflex_useful":reflex}


def admit_reflex(
    pre: Mapping[str, Any],
    *,
    provider_enabled: bool = True,
    opportunity: Mapping[str, Any] | None | object = _UNSET_OPPORTUNITY,
    calibration_status: str = "UNKNOWN",
    synthetic: bool = False,
) -> ReflexAdmission:
    """Decide locally whether a Reflex call can materially change a safe route."""
    if opportunity is not _UNSET_OPPORTUNITY:
        state = pre["state"]
        if pre["disposition"] == "HALT" or pre["forced_route"]:
            return ReflexAdmission("SKIP", AdmissionReason.SKIP_POLICY_SUFFICIENT.value, "Deterministic Policy already fixes the route or halts execution.", pre["state_sha256"])
        if state["budget"]["max_escalations"] <= 0 or state["budget"]["max_children"] <= 0:
            return ReflexAdmission("SKIP", AdmissionReason.SKIP_BUDGET.value, "The declared budget cannot exploit an alternate Reflex route.", pre["state_sha256"])
        if not state["host"]["subagents_proven"]:
            return ReflexAdmission("SKIP", AdmissionReason.SKIP_POLICY_SUFFICIENT.value, "The host cannot execute a Reflex-selected child route.", pre["state_sha256"])
        if state["work_shape"]["route_equivalent"]:
            return ReflexAdmission("SKIP", AdmissionReason.SKIP_NO_MATERIAL_ROUTE_DELTA.value, "The caller marked the remaining routes as downstream-equivalent.", pre["state_sha256"])
        hard_evidence = any(state["evidence"][key] for key in ("verification_failed", "conflicting_sources", "unresolved_ambiguity", "cross_system_impact", "high_impact_correctness_or_security"))
        if hard_evidence and pre["admissible"]["compute"] == ["FRONTIER_REASONING"]:
            return ReflexAdmission("SKIP", AdmissionReason.SKIP_POLICY_SUFFICIENT.value, "Policy fixed the compute floor at FRONTIER_REASONING from hard verification evidence.", pre["state_sha256"])
        policy_sufficient = pre["disposition"] == "HALT" or bool(pre["forced_route"])
        value = margos_value.evaluate_value_of_call(
            opportunity,
            policy_sufficient=policy_sufficient,
            provider_enabled=provider_enabled,
            calibration_status=calibration_status,
            synthetic=synthetic,
        )
        return ReflexAdmission(
            value.decision,
            value.reason,
            value.detail,
            pre["state_sha256"],
        )
    if not provider_enabled:
        return ReflexAdmission(
            "SKIP",
            AdmissionReason.SKIP_DISABLED.value,
            "Reflex provider is disabled or not configured.",
            pre["state_sha256"],
        )
    if pre["disposition"] == "HALT" or pre["forced_route"]:
        return ReflexAdmission(
            "SKIP",
            AdmissionReason.SKIP_POLICY_SUFFICIENT.value,
            "Deterministic Policy already fixes the route or halts execution.",
            pre["state_sha256"],
        )
    state = pre["state"]
    if state["budget"]["max_escalations"] <= 0 or state["budget"]["max_children"] <= 0:
        return ReflexAdmission(
            "SKIP",
            AdmissionReason.SKIP_BUDGET.value,
            "The declared budget cannot exploit an alternate Reflex route.",
            pre["state_sha256"],
        )
    host = state["host"]
    if not host["subagents_proven"]:
        return ReflexAdmission(
            "SKIP",
            AdmissionReason.SKIP_HOST_CANNOT_EXPLOIT_RESULT.value,
            "The host has no proven subagent capability.",
            pre["state_sha256"],
        )
    if state["work_shape"]["route_equivalent"]:
        return ReflexAdmission(
            "SKIP",
            AdmissionReason.SKIP_NO_MATERIAL_ROUTE_DELTA.value,
            "The caller marked the remaining routes as downstream-equivalent.",
            pre["state_sha256"],
        )
    hard_evidence = any(
        state["evidence"][key]
        for key in (
            "verification_failed",
            "conflicting_sources",
            "unresolved_ambiguity",
            "cross_system_impact",
            "high_impact_correctness_or_security",
        )
    )
    if hard_evidence and pre["admissible"]["compute"] == ["FRONTIER_REASONING"]:
        return ReflexAdmission(
            "SKIP",
            AdmissionReason.SKIP_POLICY_SUFFICIENT.value,
            "Policy fixed the compute floor at FRONTIER_REASONING from hard verification evidence; Reflex cannot create a safe cheaper route.",
            pre["state_sha256"],
        )
    coordination = pre["admissible"]["coordination"]
    compute = pre["admissible"]["compute"]
    if len(coordination) <= 1 and len(compute) <= 1:
        return ReflexAdmission(
            "SKIP",
            AdmissionReason.SKIP_NO_MATERIAL_ROUTE_DELTA.value,
            "All Policy-admissible routes have the same downstream shape.",
            pre["state_sha256"],
        )
    if not host["per_child_model_control_proven"] and len(compute) > 1:
        # A provider cannot make a useful per-child compute choice when the host
        # cannot prove that it can apply one.
        meaningful_coordination = any(x != "DIRECT" for x in coordination)
        if not meaningful_coordination:
            return ReflexAdmission(
                "SKIP",
                AdmissionReason.SKIP_HOST_CANNOT_EXPLOIT_RESULT.value,
                "The host cannot exploit alternate compute choices and has no alternate coordination shape.",
                pre["state_sha256"],
            )
    return ReflexAdmission(
        "CALL_REFLEX",
        AdmissionReason.CALL_REFLEX.value,
        "Multiple Policy-admissible routes have a material downstream difference.",
        pre["state_sha256"],
    )

def build_reflex_request(pre: Mapping[str, Any]) -> dict[str, Any]:
    routing_state = pre["state"]
    if pre.get("evaluation_mode") == "PRODUCTION_PROPOSAL":
        routing_state = {**routing_state, "execution_opportunity": pre.get("admitted_opportunity")}
    return {
        "schema_version": REFLEX_REQUEST_VERSION,
        "question_contract_version": "margos-routing-questions/v3",
        "routing_state": routing_state,
        "admissible": pre["admissible"],
        "threshold_policy_sha256": threshold_policy_sha256(),
        "routing_policy_version": POLICY_VERSION,
    }

def _distribution(answer, options, qid):
    probs=answer.get("probabilities")
    if not isinstance(probs,Mapping) or set(probs)!=set(options): raise ValueError(f"{qid} probabilities must cover the closed set")
    vals=[float(probs[o]) for o in options]
    if any(v<0 or v>1 for v in vals) or abs(sum(vals)-1)>1e-6: raise ValueError(f"invalid distribution for {qid}")
    return {o:float(probs[o]) for o in options}

def validate_reflex_result(result: Mapping[str, Any], pre: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(result,Mapping) or result.get("schema_version")!=REFLEX_RESULT_VERSION: raise ValueError("invalid Reflex schema")
    if result.get("question_set_sha256")!=question_set_sha256(): raise ValueError("wrong question set")
    provider=result.get("provider",{})
    if not isinstance(provider,Mapping) or provider.get("status")!="AVAILABLE": raise ValueError("provider unavailable")
    answers=result.get("answers",{}); validated={}
    for q in QUESTION_SET:
        qid=q["id"]; a=answers.get(qid)
        if not isinstance(a,Mapping): raise ValueError(f"missing {qid}")
        if q["kind"] in {"choice","score"}:
            options=q.get("choices") or q.get("levels"); value=a.get("value")
            if value not in options: raise ValueError(f"invalid {qid}")
            probs=_distribution(a,options,qid)
            if qid=="coordination_preference" and value not in pre["admissible"]["coordination"]: raise ValueError("Policy-inadmissible coordination")
            if qid=="compute_preference" and value not in pre["admissible"]["compute"]: raise ValueError("Policy-inadmissible compute")
            validated[qid]={"value":value,"probabilities":probs}
        else:
            p=a.get("probability")
            if not isinstance(p,(int,float)) or isinstance(p,bool) or not 0<=float(p)<=1: raise ValueError(f"invalid {qid}")
            validated[qid]={"probability":float(p)}
    for qid, answer in answers.items():
        if qid in validated:
            continue
        if not qid.startswith("route_") or not isinstance(answer, Mapping):
            continue
        probability = answer.get("probability")
        if not isinstance(probability, (int, float)) or isinstance(probability, bool) or not 0 <= float(probability) <= 1:
            raise ValueError(f"invalid dynamic route viability answer: {qid}")
        validated[qid] = {"probability": float(probability)}
    return {"schema_version":REFLEX_RESULT_VERSION,"provider":dict(provider),"question_set_sha256":result["question_set_sha256"],"answers":validated}

def _margin(answer):
    vals = sorted((float(v) for v in answer["probabilities"].values()), reverse=True)
    return vals[0] - vals[1] if len(vals) > 1 else 1.0


def _mass(answer: Mapping[str, Any], labels: tuple[str, ...]) -> float:
    probs = answer["probabilities"]
    return sum(float(probs[label]) for label in labels)


def reflex_signals(reflex: Mapping[str, Any] | None) -> dict[str, float]:
    if reflex is None:
        return {}
    a = reflex["answers"]
    ambiguity_high = _mass(a["task_ambiguity"], ("HIGH", "SEVERE"))
    verification_high = _mass(a["verification_risk"], ("HIGH", "CRITICAL"))
    needs_escalation = float(a["needs_escalation"]["probability"])
    return {
        "task_ambiguity_high_probability": ambiguity_high,
        "verification_risk_high_probability": verification_high,
        "needs_escalation_probability": needs_escalation,
        "ambiguity_escalates": ambiguity_high >= THRESHOLDS["ambiguity_escalation"],
        "verification_escalates": verification_high >= THRESHOLDS["verification_escalation"],
        "direct_escalates": needs_escalation >= THRESHOLDS["direct_escalation"],
        "frontier_required": (
            ambiguity_high >= THRESHOLDS["ambiguity_escalation"]
            or verification_high >= THRESHOLDS["verification_escalation"]
            or needs_escalation >= THRESHOLDS["direct_escalation"]
        ),
        "needs_independent_critic_probability": float(
            a["needs_independent_critic"]["probability"]
        ),
        "transfer_sufficient_probability": float(a["transfer_sufficient"]["probability"]),
    }


def compose_decision(pre, reflex=None):
    state = pre["state"]
    if pre["disposition"] == "HALT":
        return _final(
            pre,
            {
                "disposition": "HALT",
                "coordination": None,
                "compute": None,
                "role": None,
                "source": "DETERMINISTIC_POLICY",
                "abstained": True,
            },
        )
    if pre["forced_route"]:
        return _final(
            pre,
            {**pre["forced_route"], "source": "DETERMINISTIC_POLICY", "abstained": False},
        )
    if reflex is None:
        return _final(
            pre,
            {
                "disposition": "PROCEED",
                "coordination": "DIRECT",
                "compute": _safe_compute(state, pre["admissible"]["compute"]),
                "role": "PRIMARY",
                "source": "POLICY_FALLBACK",
                "abstained": True,
            },
        )
    a = reflex["answers"]
    ca = a["coordination_preference"]
    co = a["compute_preference"]
    if _margin(ca) < THRESHOLDS["choice_min_margin"] or _margin(co) < THRESHOLDS[
        "choice_min_margin"
    ]:
        return _final(
            pre,
            {
                "disposition": "FALLBACK_DIRECT",
                "coordination": "DIRECT",
                "compute": _safe_compute(state, pre["admissible"]["compute"]),
                "role": "PRIMARY",
                "source": "LOW_MARGIN_FALLBACK",
                "abstained": True,
            },
        )
    signals = reflex_signals(reflex)
    coordination = ca["value"]
    compute = co["value"]
    if signals["frontier_required"] and "FRONTIER_REASONING" in pre["admissible"]["compute"]:
        compute = "FRONTIER_REASONING"
    critic = (
        signals["needs_independent_critic_probability"]
        >= THRESHOLDS["independent_critic"]
    )
    if critic and "TRANSFER" in pre["admissible"]["coordination"]:
        coordination = "TRANSFER"
        role = "INDEPENDENT_CRITIC"
    else:
        if (
            coordination == "TRANSFER"
            and signals["transfer_sufficient_probability"] < THRESHOLDS["transfer_sufficient"]
        ):
            coordination = "DIRECT"
        role = _default_role(state, coordination)
    opportunity = state.get("execution_opportunity")
    viability = {
        key.removeprefix("route_").removesuffix("_sufficient"): float(answer["probability"])
        for key, answer in reflex.get("answers", {}).items()
        if key.startswith("route_") and key.endswith("_sufficient") and isinstance(answer, Mapping)
    }
    if opportunity and viability:
        chosen = margos_value.choose_sufficient_candidate(
            opportunity,
            viability,
            float(THRESHOLDS["candidate_sufficiency"]),
        )
        if (
            chosen["coordination"] in pre["admissible"]["coordination"]
            and chosen["compute"] in pre["admissible"]["compute"]
        ):
            coordination = chosen["coordination"]
            compute = chosen["compute"]
            role = chosen.get("role") or _default_role(state, coordination)
    return _final(
        pre,
        {
            "disposition": "PROCEED",
            "coordination": coordination,
            "compute": compute,
            "role": role,
            "source": "REFLEX_ASSISTED",
            "abstained": False,
        },
    )


def _final(pre,candidate):
    state=pre["state"]
    if pre["disposition"]=="HALT":
        return {"disposition":"HALT","coordination":None,"compute":None,"role":None,"source":"DETERMINISTIC_POLICY","abstained":True,"model_provider_constraint":state["authority"]["explicit_model_provider_constraint"]}
    if candidate["coordination"] not in pre["admissible"]["coordination"]: raise ValueError("final coordination violates Policy")
    if candidate["compute"] not in pre["admissible"]["compute"]: raise ValueError("final compute violates Policy")
    if candidate["role"] not in pre["admissible"]["roles"]: raise ValueError("final role violates Policy")
    return {**candidate,"model_provider_constraint":state["authority"]["explicit_model_provider_constraint"]}


def _provider_enabled(provider: ReflexProvider | None) -> bool:
    if provider is None:
        return False
    probe = getattr(provider, "is_configured", None)
    if callable(probe):
        return bool(probe())
    return True


def synthetic_execution_opportunity(pre: Mapping[str, Any]) -> dict[str, Any]:
    """Historical artificial scores only for explicitly non-executable fixtures."""
    if pre.get("evaluation_mode") != "SYNTHETIC_NON_EXECUTABLE":
        raise ValueError("synthetic opportunity is prohibited in production")
    state = pre["state"]
    available = pre["admissible"]["compute"]
    safe_compute = _safe_compute(state, available)
    candidates = []
    for coordination in pre["admissible"]["coordination"]:
        for compute in available:
            operation_id = f"{coordination.lower()}-{compute.lower()}"
            rank = {"ECONOMY_READ": 1, "BALANCED_EXEC": 240, "FRONTIER_REASONING": 900}[compute]
            if coordination != "DIRECT":
                rank += 80
            candidates.append({
                "operation_id": operation_id,
                "coordination": coordination,
                "compute": compute,
                "role": _default_role(state, coordination),
                "host_capability_proof": "legacy-host-adapter",
                "cost": {
                    "latency_ms_p50": float(rank),
                    "latency_ms_p95": float(rank * 1.5),
                    "model_tokens": float(rank * 2),
                    "money_microunits": float(rank),
                    "retrieval_bytes": float(rank * 10),
                    "verification_cost_units": float(rank / 100),
                },
            })
    fallback_compute = (
        "FRONTIER_REASONING"
        if "FRONTIER_REASONING" in available
        else ("BALANCED_EXEC" if "BALANCED_EXEC" in available else safe_compute)
    )
    fallback = next(
        item["operation_id"] for item in candidates
        if item["coordination"] == "DIRECT" and item["compute"] == fallback_compute
    )
    return {
        "schema_version": margos_value.OPPORTUNITY_VERSION,
        "opportunity_id": f"legacy:{pre['state_sha256']}",
        "fallback_operation_id": fallback,
        "candidates": candidates,
        "critical_path": True,
        "host_can_exploit_result": bool(state["host"]["subagents_proven"]),
        "jev_latency_budget_ms": 100.0,
        "jev_cost_budget_microunits": 1000.0,
        "cost_model_version": "margos-fixture-cost/v1",
        "cost_basis": "SYNTHETIC",
        "cost_evidence_id": "frozen-fixture-only",
        "scope_evidence_id": "frozen-fixture-only",
        "cost_unit": "CREDIT_PROXY",
        "jev_incremental_cost_microunits": 1.0,
        "cost_scope":"END_TO_END",
        "cache_lookup_status": "NOT_CHECKED",
    }

def decide(raw_state, provider: ReflexProvider | None = None, *, shadow: bool = False, synthetic: bool = False):
    """Evaluate a route while optionally keeping Jev observational-only.

    Shadow mode is a design-time/domain-calibration rollout: an admitted
    provider result is validated and recorded, but deterministic Policy remains
    the selected execution proposal. It cannot expand authority or change the
    host operation.
    """
    if synthetic and provider is not None and not getattr(provider, "synthetic_fixture", False) and not isinstance(provider, FixtureReflexProvider):
        raise ValueError("synthetic mode cannot invoke an external provider")
    pre = policy_pre_evaluate(raw_state, synthetic=synthetic)
    reflex = None
    provider_meta = {"kind": "none", "status": "DISABLED", "calibration_status": "UNKNOWN"}
    explicit_opportunity = "execution_opportunity" in raw_state
    if synthetic:
        opportunity = pre["state"].get("execution_opportunity") if explicit_opportunity else synthetic_execution_opportunity(pre)
        if opportunity is not None:
            opportunity = {**opportunity,"cost_basis":"SYNTHETIC",
                           "cost_evidence_id":"frozen-fixture-only","cost_scope":"END_TO_END",
                           "scope_evidence_id":"frozen-fixture-only","cost_unit":"CREDIT_PROXY",
                           "jev_incremental_cost_microunits":1.0}
    else:
        opportunity = pre.get("admitted_opportunity")
    request = build_reflex_request(pre)
    verify_calibration = getattr(provider, "routing_calibration_status", None)
    calibration = ("CALIBRATED_FOR_FROZEN_SUITE" if synthetic else
                   verify_calibration(request) if opportunity and callable(verify_calibration) else "UNKNOWN")

    admission = admit_reflex(
        pre,
        provider_enabled=_provider_enabled(provider),
        opportunity=(_UNSET_OPPORTUNITY if synthetic and not explicit_opportunity else opportunity),
        calibration_status=calibration,
        synthetic=synthetic,
    )
    if provider is not None and not _provider_enabled(provider):
        provider_meta = {
            "kind": type(provider).__name__,
            "status": "NOT_CONFIGURED",
            "calibration_status": "UNKNOWN",
        }
    if admission.admitted:
        try:
            if not synthetic:
                request["jev_deadline_ms"] = opportunity["jev_latency_budget_ms"]
                request["max_paid_attempts"] = 1
                request["cost_model_version"] = opportunity["cost_model_version"]
            raw_reflex = provider.evaluate(request, QUESTION_SET)
            if isinstance(raw_reflex, Mapping) and isinstance(raw_reflex.get("provider"), Mapping):
                provider_meta = dict(raw_reflex["provider"])
            status = provider_meta.get("status")
            if status == "AVAILABLE":
                if not synthetic and (provider_meta.get("calibration_status") != "CALIBRATED_FOR_FROZEN_SUITE" or
                                      not provider_meta.get("response_model") or
                                      provider_meta.get("requested_model") != provider_meta.get("response_model")):
                    # A provider response is still useful telemetry in shadow or
                    # research runs, but stale calibration cannot affect an
                    # execution-affecting decision.
                    reflex = None
                    provider_meta = {
                        **provider_meta,
                        "optimization_eligible": False,
                        "fallback_reason": "STALE_OR_MISSING_CALIBRATION",
                    }
                else:
                    reflex = validate_reflex_result(raw_reflex, pre)
                if reflex is not None:
                    provider_meta = dict(reflex["provider"])
            elif status in {"NOT_CONFIGURED", "ERROR"}:
                reflex = None
            else:
                raise ValueError(f"unsupported provider status: {status}")
        except (TypeError, ValueError, KeyError) as exc:
            provider_meta = {
                **provider_meta,
                "status": "ERROR",
                "error": f"{type(exc).__name__}: {exc}",
            }
    value_receipt = margos_value.evaluate_value_of_call(
        opportunity, policy_sufficient=pre["disposition"] == "HALT" or bool(pre["forced_route"]),
        provider_enabled=_provider_enabled(provider), calibration_status=calibration, synthetic=synthetic,
    ).as_dict()
    decision = (compose_decision(pre, None if shadow else reflex) if synthetic else
                _compose_production(pre, None if shadow else reflex, value_receipt))
    receipt = {
        "schema_version": ROUTE_RECEIPT_VERSION,
        "decision_authority": "PROPOSED",
        "evaluation_mode":pre["evaluation_mode"],
        "state_sha256": pre["state_sha256"],
        "policy_version": POLICY_VERSION,
        "question_set_version": QUESTION_SET_VERSION,
        "question_set_sha256": question_set_sha256(),
        "threshold_policy_version": THRESHOLD_POLICY_VERSION,
        "threshold_policy_sha256": threshold_policy_sha256(),
        "provider": provider_meta,
        "rollout": {
            "mode": "SHADOW" if shadow else "ACTIVE",
            "execution_affected_by_reflex": bool(reflex is not None and not shadow),
        },
        "admission": {
            "decision": admission.decision,
            "reason": admission.reason,
            "detail": admission.detail,
            "policy_state_sha256": admission.policy_state_sha256,
        },
        "value_of_call": value_receipt,
        "admissible": pre["admissible"],
        "blocked": pre["blocked"],
        "policy_rules_applied": pre["rules"],
        "reflex": {
            "answers": reflex["answers"] if reflex else {},
            "derived_signals": reflex_signals(reflex),
        },
        "selected": decision,
        "host_execution": {"status": "PENDING"},
    }
    if not synthetic and decision.get("coordination") in {"TRANSFER","DELEGATED","SERIALIZED"}:
        candidate = next(item for item in opportunity["candidates"] if item["operation_id"] == decision["operation_id"])
        baseline = next(item for item in opportunity["candidates"] if item["operation_id"] == opportunity["fallback_operation_id"])
        receipt["dispatch_context"] = {"candidate":candidate, "authority":pre["state"]["authority"],
                                       "budget":pre["state"]["budget"], "cost_unit":opportunity["cost_unit"],
                                       "cost_scope":"END_TO_END",
                                       "max_total_cost_microunits":(baseline["cost"]["money_microunits"] if opportunity["objective"] == "COST_FIRST" else
                                                       opportunity["max_total_cost_microunits"]),
                                       "planned_cost":candidate["cost"]["money_microunits"]}
        receipt["dispatch_plan"] = margos_dispatch.bind_dispatch(
            receipt, pre["state"]["host"], candidate, pre["state"]["budget"], pre["state"]["authority"])
    if pre.get("halt_reason"):
        receipt["halt_reason"] = pre["halt_reason"]
    return receipt


def _compose_production(pre, reflex, value_receipt):
    if pre["disposition"] == "HALT":
        return _final(pre, {})
    if pre["forced_route"]:
        return _final(pre, {**pre["forced_route"],"source":"DETERMINISTIC_POLICY","abstained":False})
    fallback = pre["deterministic_route"]
    if reflex is not None and value_receipt["decision"] == "CALL_REFLEX":
        opportunity = pre["admitted_opportunity"]
        viability = {
            key.removeprefix("route_").removesuffix("_sufficient"): float(answer["probability"])
            for key, answer in reflex["answers"].items()
            if key.startswith("route_") and key.endswith("_sufficient")
        }
        eligible = [candidate["operation_id"] for candidate in opportunity["candidates"]
                    if candidate["operation_id"] in value_receipt["candidate_operation_ids"]]
        chosen = margos_value.choose_sufficient_candidate(
            opportunity, viability, THRESHOLDS["candidate_sufficiency"],
            admitted_operation_ids=eligible)
        if chosen["operation_id"] in eligible and chosen["coordination"] != "DIRECT":
            signal = reflex_signals(reflex)
            if (not signal["frontier_required"] or chosen["compute"] == "FRONTIER_REASONING") and (
                not pre["state"]["task"]["independent_review_required"] or
                chosen["role"] == "INDEPENDENT_CRITIC"
            ):
                return _final(pre, {"disposition":"PROCEED","coordination":chosen["coordination"],
                                    "compute":chosen["compute"],"role":chosen["role"],
                                    "operation_id":chosen["operation_id"],"source":"REFLEX_ASSISTED",
                                    "abstained":False})
        if reflex_signals(reflex)["frontier_required"] and fallback.get("compute") != "FRONTIER_REASONING":
            return {"disposition":"HALT","coordination":None,"compute":None,"role":None,
                    "source":"REFLEX_ESCALATION_REQUIRED","abstained":True,
                    "reason":"NO_EVIDENCED_FRONTIER_ROUTE",
                    "model_provider_constraint":pre["state"]["authority"]["explicit_model_provider_constraint"]}
    return _final(pre,{**fallback,"source":"POLICY_FALLBACK","abstained":True})


def _read(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("JSON input must be an object")
    return value


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", type=Path, required=True)
    ap.add_argument("--fixture-reflex", type=Path)
    ap.add_argument(
        "--reflex-provider",
        choices=("none", "jev"),
        default="none",
        help="Live provider is explicit opt-in; API key presence alone never enables it.",
    )
    ap.add_argument("--jev-model")
    ap.add_argument("--calibration-binding", type=Path)
    ap.add_argument("--shadow", action="store_true", help="Record an admitted Reflex result without allowing it to affect the Policy fallback.")
    ap.add_argument("--output", type=Path)
    args = ap.parse_args()
    if args.fixture_reflex and args.reflex_provider != "none":
        ap.error("--fixture-reflex cannot be combined with a live provider")
    if args.jev_model and args.reflex_provider != "jev":
        ap.error("--jev-model requires --reflex-provider jev")
    if args.calibration_binding and args.reflex_provider != "jev":
        ap.error("--calibration-binding requires --reflex-provider jev")
    if args.calibration_binding and not args.jev_model:
        ap.error("--calibration-binding requires an explicit --jev-model")
    provider: ReflexProvider | None = None
    if args.fixture_reflex:
        provider = FixtureReflexProvider(_read(args.fixture_reflex))
    elif args.reflex_provider == "jev":
        import margos_reflex_jev

        binding = _read(args.calibration_binding) if args.calibration_binding else None
        provider = margos_reflex_jev.JevReflexProvider(
            model=args.jev_model, calibration_binding=binding
        )
    rendered = json.dumps(
        decide(_read(args.state), provider, shadow=args.shadow, synthetic=bool(args.fixture_reflex)),
        indent=2,
        sort_keys=True,
        ensure_ascii=False,
    ) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

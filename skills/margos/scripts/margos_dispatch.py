#!/usr/bin/env python3
"""Provider-neutral offline preflight and host-readback ledger.

The host adapter must retain ONE ledger per root session and invoke it before
each native spawn. This module neither spawns agents nor controls the host.
Caller-supplied receipts are not independently authenticated by this module.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
from pathlib import Path

PLAN_VERSION = "margos-dispatch-plan/v1"
RESULT_VERSION = "margos-dispatch-result/v1"
CHILD_FIELDS = ("child_id", "role", "provider", "model", "effort", "compute", "obligation_id", "proof_id")
BINDING_FIELDS = ("provider", "model", "effort")
USAGE_FIELDS = (
    "input_tokens", "output_tokens", "reasoning_tokens", "cached_input_tokens",
    "money_microunits", "latency_ms",
)
CHILD_ROLES = {"SCOUT", "WORKER", "VERIFIER", "INDEPENDENT_CRITIC"}
CHILD_COORDINATION = {"TRANSFER", "DELEGATED", "SERIALIZED"}


def digest(value):
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _text(value, label):
    if not isinstance(value, str) or not value.strip() or value.strip() != value or value.upper() in {
        "UNKNOWN", "UNPROVEN", "AUTO", "DEFAULT"
    }:
        raise ValueError(f"{label} must be an exact nonempty identity")
    return value


def _count(value, label):
    if type(value) is not int or value < 0:
        raise ValueError(f"{label} must be a nonnegative integer")
    return value


def _binding(value):
    if not isinstance(value, dict):
        raise ValueError("exact provider/model/effort binding required")
    return {key: _text(value.get(key), key) for key in BINDING_FIELDS}


def _amount(value, label):
    if value is None:
        return None
    if type(value) not in (int, float) or value < 0 or not math.isfinite(value):
        raise ValueError(f"{label} must be a finite nonnegative amount")
    return value


def _planned_cost(route, candidate):
    context = route.get("dispatch_context", {})
    if not isinstance(context, dict):
        raise ValueError("invalid dispatch cost context")
    value_receipt = route.get("value_of_call", {})
    cost = candidate.get("cost", {})
    if not isinstance(cost, dict):
        raise ValueError("invalid candidate cost estimate")
    unit = value_receipt.get("cost_unit", "UNKNOWN")
    scope = context.get("cost_scope", "UNKNOWN")
    if unit not in {"MONEY", "CREDIT_PROXY", "UNKNOWN"} or scope not in {"END_TO_END", "UNKNOWN"}:
        raise ValueError("invalid planned cost unit or scope")
    return {
        "estimate_microunits": _amount(cost.get("money_microunits"), "planned estimate"),
        "unit": unit,
        "scope": scope,
        "authorized_ceiling_microunits": _amount(context.get("max_total_cost_microunits"), "authorized cost ceiling"),
    }


def _budget(budget):
    return {key: _count(budget.get(key), key) for key in ("max_children", "max_escalations")}


def _counters(budget):
    result = {key: _count(budget.get(key), key) for key in ("children_used", "escalations_used")}
    result["counter_receipt_id"] = _text(budget.get("counter_receipt_id"), "counter_receipt_id")
    return result


def _host_identity(host):
    if host.get("proof_source") != "HOST_NATIVE" or host.get("synthetic") is True:
        raise ValueError("dispatch requires native host proof, not synthetic evidence")
    return {key: _text(host.get(key), key) for key in (
        "host_id", "session_id", "capability_receipt_id", "control_proof_id",
    )}


def validate_candidate(host, candidate, budget, authority):
    """Return normalized children for an exactly executable candidate or refuse."""
    children = candidate.get("children")
    if not isinstance(children, list):
        raise ValueError("candidate must explicitly declare children")
    limits = _budget(budget)
    escalations = _count(candidate.get("escalations"), "escalations")
    if len(children) > limits["max_children"] or escalations > limits["max_escalations"]:
        raise ValueError("candidate exceeds declared budget")
    coordination = candidate.get("coordination")
    if coordination == "DIRECT":
        if children or escalations:
            raise ValueError("DIRECT cannot reserve child work")
        return []
    if coordination == "DELEGATED" and len(children) < 2:
        raise ValueError("DELEGATED requires at least two obligations")
    if coordination == "TRANSFER" and len(children) != 1:
        raise ValueError("TRANSFER requires exactly one child")
    if coordination not in CHILD_COORDINATION or not children:
        raise ValueError("child coordination requires children")
    counters = _counters(budget)
    if counters["children_used"] + len(children) > limits["max_children"] or counters["escalations_used"] + escalations > limits["max_escalations"]:
        raise ValueError("candidate exceeds remaining cumulative budget")
    identity = _host_identity(host)
    if candidate.get("host_capability_proof") != identity["capability_receipt_id"]:
        raise ValueError("candidate capability receipt does not match current host")
    for flag in ("subagents_proven", "per_child_model_control_proven", "reasoning_control_proven"):
        if host.get(flag) is not True:
            raise ValueError(f"host has not proven {flag}")
    if coordination == "DELEGATED" and len(children) > 1:
        if host.get("concurrency_proven") is not True or host.get("isolation_proven") is not True:
            raise ValueError("parallel delegation requires concurrency and isolation proof")
    parent = _binding(host.get("parent_binding"))
    exact_constraint = authority.get("binding_constraint")
    if authority.get("explicit_model_provider_constraint") is not None and exact_constraint is None:
        raise ValueError("unresolved explicit binding constraint")
    if exact_constraint is not None:
        exact_constraint = _binding(exact_constraint)
    available = host.get("available_bindings")
    if not isinstance(available, list) or not available:
        raise ValueError("no exact available binding inventory")
    parents = [
        item for item in available if isinstance(item, dict) and _binding(item) == parent
        and isinstance(item.get("compute_classes"), list) and item["compute_classes"]
        and _text(item.get("proof_id"), "parent proof_id")
    ]
    if len(parents) != 1:
        raise ValueError("parent binding needs unique host capability proof")
    seen = set()
    obligations = set()
    normalized = []
    escalation_floor = 0
    for child in children:
        if not isinstance(child, dict) or set(child) != set(CHILD_FIELDS):
            raise ValueError("invalid child binding fields")
        row = {key: _text(child.get(key), key) for key in CHILD_FIELDS}
        if row["child_id"] in seen:
            raise ValueError("duplicate immutable child identity")
        seen.add(row["child_id"])
        if row["obligation_id"] in obligations:
            raise ValueError("duplicate obligation identity")
        obligations.add(row["obligation_id"])
        if row["role"] not in CHILD_ROLES:
            raise ValueError("invalid child role")
        if row["compute"] not in {"ECONOMY_READ", "BALANCED_EXEC", "FRONTIER_REASONING"}:
            raise ValueError("invalid child compute class")
        if row["compute"] != candidate.get("compute") or row["role"] != candidate.get("role"):
            raise ValueError("child role or compute differs from proposed route")
        binding = _binding(row)
        if exact_constraint is not None and binding != exact_constraint:
            raise ValueError("child binding violates explicit constraint")
        matched = [
            item for item in available if isinstance(item, dict) and _binding(item) == binding
            and item.get("proof_id") == row["proof_id"]
            and isinstance(item.get("compute_classes"), list)
            and row["compute"] in item["compute_classes"]
        ]
        if len(matched) != 1:
            raise ValueError("child requires a unique exact capability proof")
        tiers = ("ECONOMY_READ", "BALANCED_EXEC", "FRONTIER_REASONING")
        parent_classes = parents[0]["compute_classes"]
        if any(tier not in tiers for tier in parent_classes):
            raise ValueError("unknown parent compute class")
        higher_tier = tiers.index(row["compute"]) > min(tiers.index(tier) for tier in parent_classes)
        if binding != parent and (higher_tier or row["compute"] == "FRONTIER_REASONING"):
            escalation_floor += 1
        normalized.append(row)
    if escalations < escalation_floor:
        raise ValueError("candidate undercounts frontier binding escalations")
    return normalized


def bind_dispatch(route, host, candidate, budget, authority):
    """Bind a proposed route receipt to exact children, operation and controls."""
    if route.get("evaluation_mode") != "PRODUCTION_PROPOSAL" or route.get("decision_authority") != "PROPOSED":
        raise ValueError("dispatch requires a production proposal, not synthetic evaluation")
    selected = route.get("selected", route)
    if selected.get("disposition") != "PROCEED":
        raise ValueError("only a proceeding route may dispatch")
    for key in ("coordination", "compute", "role"):
        if selected.get(key) != candidate.get(key):
            raise ValueError(f"candidate {key} differs from selected route")
    operation_id = _text(candidate.get("operation_id"), "operation_id")
    if selected.get("operation_id") != operation_id:
        raise ValueError("selected operation differs from candidate")
    children = validate_candidate(host, candidate, budget, authority)
    if not children:
        raise ValueError("direct work has no native child dispatch plan")
    # Exclude the derived plan itself from the route digest; it is not route authority.
    route_copy = copy.deepcopy(route)
    route_copy.pop("dispatch_plan", None)
    route_copy.get("selected", route_copy).pop("dispatch_plan", None)
    plan = {
        "schema_version": PLAN_VERSION,
        **_host_identity(host),
        "operation_id": operation_id,
        "objective": route.get("value_of_call", {}).get("objective", "COST_FIRST"),
        "planned_cost": _planned_cost(route, candidate),
        "route_sha256": digest(route_copy),
        "candidate_sha256": digest(candidate),
        "authority_sha256": digest(authority),
        "coordination": selected["coordination"],
        "compute": selected["compute"],
        "role": selected["role"],
        **_budget(budget),
        **_counters(budget),
        "escalations": candidate["escalations"],
        "children": children,
    }
    return {**plan, "plan_sha256": digest(plan)}


class DispatchLedger:
    """Single-session, in-process preflight/readback gate.

    Reservations are cumulative, including failed/missing readbacks. The adapter
    must call this gate before native spawn and stop on refusal. A fresh process
    alone cannot recover consumed budget; retain/replay the journal instead.
    """

    def __init__(self, host, budget):
        self.identity = _host_identity(host)
        self.limits = _budget(budget)
        self.host = copy.deepcopy(host)
        self.reservations = {}
        self.plan_reservations = set()
        self.native_ids = set()
        self.evidence_ids = set()
        counters = _counters(budget)
        self.initial_children = counters["children_used"]
        self.escalations = counters["escalations_used"]
        self.counter_receipt_id = counters["counter_receipt_id"]
        if self.initial_children > self.limits["max_children"] or self.escalations > self.limits["max_escalations"]:
            raise ValueError("host counters exceed budget")
        self.blocked = False
        self.active_plan = None
        self.registered = {}
        self.cost_evidence_ids = set()

    def register(self, plan, route, candidate, authority):
        """Register an authorized route/candidate before exposing a preflight.

        Caller supplies original trusted proposal and authority, not merely a
        rehashed plan. Do not register another plan while obligations remain.
        """
        if self.blocked:
            raise ValueError("dispatch halted pending authoritative reconciliation")
        if self.active_plan is not None:
            raise ValueError("prior plan has outstanding child obligations")
        counters = _counters(plan)
        if counters["children_used"] != self.initial_children + len(self.reservations) or counters["escalations_used"] != self.escalations:
            raise ValueError("stale cumulative host counters")
        if not self.reservations and counters["counter_receipt_id"] != self.counter_receipt_id:
            raise ValueError("initial host counter receipt mismatch")
        expected = bind_dispatch(route, self.host, candidate, {**self.limits, **counters}, authority)
        if expected != plan:
            raise ValueError("plan differs from trusted route/candidate/authority")
        if plan["plan_sha256"] in self.registered or any(
            row["child_id"] in self.reservations for row in plan["children"]
        ):
            raise ValueError("plan or child identity already consumed")
        self.active_plan = plan["plan_sha256"]
        self.registered[self.active_plan] = copy.deepcopy(plan)
        return {"status": "REGISTERED", "plan_sha256": self.active_plan}

    def preflight(self, plan, child_id):
        if self.blocked:
            raise ValueError("dispatch halted pending authoritative reconciliation")
        if plan.get("schema_version") != PLAN_VERSION:
            raise ValueError("unknown dispatch plan version")
        plan_sha256 = plan.get("plan_sha256")
        if plan_sha256 != digest({k: v for k, v in plan.items() if k != "plan_sha256"}):
            raise ValueError("dispatch plan digest mismatch")
        for key, value in {**self.identity, **self.limits}.items():
            if plan.get(key) != value:
                raise ValueError("dispatch plan host/session/control/budget mismatch")
        if self.active_plan != plan_sha256 or self.registered.get(plan_sha256) != plan:
            raise ValueError("dispatch plan is not registered with trusted proposal")
        children = plan.get("children")
        if not isinstance(children, list) or not children:
            raise ValueError("missing plan children")
        matching = [row for row in children if row.get("child_id") == child_id]
        if len(matching) != 1:
            raise ValueError("child is not uniquely bound to plan")
        if child_id in self.reservations:
            raise ValueError("child preflight already consumed")
        if plan_sha256 not in self.plan_reservations:
            counters = _counters(plan)
            if counters["children_used"] != self.initial_children + len(self.reservations) or counters["escalations_used"] != self.escalations:
                raise ValueError("stale cumulative host counters")
            if not self.reservations and counters["counter_receipt_id"] != self.counter_receipt_id:
                raise ValueError("initial host counter receipt mismatch")
        if self.initial_children + len(self.reservations) >= self.limits["max_children"]:
            raise ValueError("cumulative child budget exhausted")
        reserve_escalations = (
            _count(plan.get("escalations"), "escalations")
            if plan_sha256 not in self.plan_reservations else 0
        )
        if self.escalations + reserve_escalations > self.limits["max_escalations"]:
            raise ValueError("cumulative escalation budget exhausted")
        self.plan_reservations.add(plan_sha256)
        self.escalations += reserve_escalations
        self.reservations[child_id] = {
            "plan_sha256": plan_sha256, "operation_id": plan["operation_id"], "child": copy.deepcopy(matching[0]), "result": None,
        }
        return {
            "status": "RESERVED", "plan_sha256": plan_sha256,
            "child": copy.deepcopy(matching[0]), "consumed_children": self.initial_children + len(self.reservations),
            "consumed_escalations": self.escalations,
        }

    def record(self, plan, child_id, readback):
        """Record actual host evidence; mismatches halt all later preflights."""
        reservation = self.reservations.get(child_id)
        if reservation is None or reservation["result"] is not None:
            self.blocked = True
            raise ValueError("unknown or completed child reservation")
        usage = {key: "UNKNOWN" for key in USAGE_FIELDS}
        try:
            expected = {
                **self.identity, **reservation["child"],
                "plan_sha256": reservation["plan_sha256"], "operation_id": reservation["operation_id"],
            }
            if (
                plan.get("plan_sha256") != reservation["plan_sha256"]
                or digest({k: v for k, v in plan.items() if k != "plan_sha256"}) != reservation["plan_sha256"]
                or not isinstance(readback, dict)
                or readback.get("proof_source") != "HOST_NATIVE" or readback.get("synthetic") is True
                or readback.get("binding_scope") != "FULL_CHILD_RUN"
                or readback.get("binding_changed") is not False
                or readback.get("native_status") != "COMPLETED"
                or any(readback.get(key) != value for key, value in expected.items())
            ):
                raise ValueError("actual host binding or control proof differs")
            native_id = _text(readback.get("native_child_id"), "native_child_id")
            evidence_id = _text(readback.get("evidence_id"), "evidence_id")
            if native_id in self.native_ids or evidence_id in self.evidence_ids:
                raise ValueError("reused native identity or evidence")
            usage_data = readback.get("usage", {})
            if not isinstance(usage_data, dict):
                raise ValueError("invalid actual usage")
            for key in USAGE_FIELDS:
                value = usage_data.get(key)
                if value is not None and value != "UNKNOWN":
                    usage[key] = _count(value, key)
            cost = readback.get("cost_evidence")
            cost_complete = (
                isinstance(cost, dict) and cost.get("source") == "HOST_NATIVE"
                and cost.get("scope") in {"CHILD_EXECUTION", "END_TO_END"} and cost.get("complete") is True
                and cost.get("unit") in {"HOST_USAGE_UNITS", "MONEY", "CREDIT_PROXY"}
                and type(cost.get("value")) is int and cost["value"] >= 0
                and isinstance(cost.get("receipt_id"), str) and bool(cost["receipt_id"].strip())
                and cost["receipt_id"] not in self.cost_evidence_ids
            )
            if cost_complete:
                self.cost_evidence_ids.add(cost["receipt_id"])
            planned = plan["planned_cost"]
            comparable = (
                cost_complete and planned["estimate_microunits"] is not None
                and planned["unit"] in {"MONEY", "CREDIT_PROXY"}
                and planned["scope"] == "END_TO_END"
                and cost["unit"] == planned["unit"] and cost["scope"] == planned["scope"]
            )
            ceiling = planned["authorized_ceiling_microunits"]
            ceiling_exceeded = cost["value"] > ceiling if comparable and ceiling is not None else None
            if (not comparable and (plan.get("objective") == "COST_FIRST" or ceiling is not None)) or ceiling_exceeded:
                self.blocked = True
            self.native_ids.add(native_id)
            self.evidence_ids.add(evidence_id)
            status = "MATCHED"
            detail = "Supplied native readback matches reserved exact binding."
        except (ValueError, TypeError, KeyError) as exc:
            self.blocked = True
            status, detail = "MISMATCH", str(exc)
            usage = {key: "UNKNOWN" for key in USAGE_FIELDS}
            cost_complete = comparable = False
            ceiling_exceeded = None
        result = {
            "schema_version": RESULT_VERSION, "plan_sha256": reservation["plan_sha256"],
            "child_id": child_id, "status": status, "eligible_for_result": status == "MATCHED",
            "detail": detail, "actual_usage": usage,
            "actual_binding": {
                key: readback.get(key) if isinstance(readback, dict) and isinstance(readback.get(key), str) else None
                for key in BINDING_FIELDS
            },
            "cost_evidence_status": "COMPLETE" if comparable else "INCOMPARABLE" if cost_complete else "UNKNOWN",
            "planned_cost": copy.deepcopy(self.registered[reservation["plan_sha256"]]["planned_cost"]),
            "cost_ceiling_exceeded": ceiling_exceeded,
            "cost_evidence": copy.deepcopy(cost) if cost_complete else None,
            "native_child_id": readback.get("native_child_id") if isinstance(readback, dict) and isinstance(readback.get("native_child_id"), str) else None,
            "evidence_id": readback.get("evidence_id") if isinstance(readback, dict) and isinstance(readback.get("evidence_id"), str) else None,
            "consumed_children": self.initial_children + len(self.reservations), "consumed_escalations": self.escalations,
            "dispatch_blocked": self.blocked,
        }
        reservation["result"] = copy.deepcopy(result)
        registered = self.registered.get(reservation["plan_sha256"], {})
        if self.active_plan == reservation["plan_sha256"] and all(
            row["child_id"] in self.reservations and self.reservations[row["child_id"]]["result"] is not None
            for row in registered.get("children", [])
        ):
            self.active_plan = None
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("journal", type=Path, help="JSON host/budget and ordered preflight/readback events")
    args = parser.parse_args()
    raw = json.loads(args.journal.read_text(encoding="utf-8"))
    ledger = DispatchLedger(raw["host"], raw["budget"])
    results = []
    for event in raw["events"]:
        if event["kind"] == "register":
            value = ledger.register(event["plan"], event["route"], event["candidate"], event["authority"])
        elif event["kind"] == "preflight":
            value = ledger.preflight(event["plan"], event["child_id"])
        elif event["kind"] == "readback":
            value = ledger.record(event["plan"], event["child_id"], event["readback"])
        else:
            raise ValueError("unknown dispatch journal event")
        results.append(value)
    print(json.dumps({"results": results, "dispatch_blocked": ledger.blocked}, indent=2))


if __name__ == "__main__":
    main()

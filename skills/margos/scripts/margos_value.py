#!/usr/bin/env python3
"""Deterministic value-of-call admission for MARGOS Reflex decisions."""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from typing import Any, Mapping

VERSION = "margos-value-of-call/v1"
RECEIPT_VERSION = "margos-value-of-call-receipt/v1"
OPPORTUNITY_VERSION = "margos-execution-opportunity/v1"


def _canon(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def sha256(value: Any) -> str:
    return hashlib.sha256(_canon(value).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class ValueOfCallDecision:
    decision: str
    reason: str
    detail: str
    opportunity_id: str
    operation_that_can_be_avoided: str | None
    fallback_operation_id: str | None
    candidate_operation_ids: tuple[str, ...]
    max_possible_saving: Mapping[str, float]
    jev_latency_budget_ms: float
    host_can_exploit_result: bool
    critical_path: bool
    cache_lookup_status: str
    policy_fallback: str
    calibration_status: str
    cost_basis: str = "UNKNOWN"
    cost_evidence_id: str = ""
    objective: str = "COST_FIRST"
    jev_incremental_cost_microunits: float = 0.0
    jev_cost_budget_microunits: float = 0.0
    cost_unit: str = "UNKNOWN"
    scope_evidence_id: str = ""

    @property
    def admitted(self) -> bool:
        return self.decision == "CALL_REFLEX"

    def as_dict(self) -> dict[str, Any]:
        return {
            "schema_version": RECEIPT_VERSION,
            "decision": self.decision,
            "reason": self.reason,
            "detail": self.detail,
            "opportunity_id": self.opportunity_id,
            "operation_that_can_be_avoided": self.operation_that_can_be_avoided,
            "fallback_operation_id": self.fallback_operation_id,
            "candidate_operation_ids": list(self.candidate_operation_ids),
            "max_possible_saving": dict(self.max_possible_saving),
            "jev_latency_budget_ms": self.jev_latency_budget_ms,
            "host_can_exploit_result": self.host_can_exploit_result,
            "critical_path": self.critical_path,
            "cache_lookup_status": self.cache_lookup_status,
            "policy_fallback": self.policy_fallback,
            "calibration_status": self.calibration_status,
            "cost_basis": self.cost_basis,
            "cost_evidence_id": self.cost_evidence_id,
            "objective": self.objective,
            "jev_incremental_cost_microunits": self.jev_incremental_cost_microunits,
            "jev_cost_budget_microunits": self.jev_cost_budget_microunits,
            "cost_unit": self.cost_unit,
            "scope_evidence_id": self.scope_evidence_id,
        }


COST_KEYS = ("latency_ms_p50", "latency_ms_p95", "model_tokens", "money_microunits", "retrieval_bytes", "verification_cost_units")


def _nonnegative(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise ValueError("cost must be a finite nonnegative number")
    return float(value)


def _cost(candidate: Mapping[str, Any]) -> Mapping[str, float | None]:
    raw = candidate.get("cost", {})
    if not isinstance(raw, Mapping):
        raise ValueError("candidate cost must be an object")
    result = {key: None if raw.get(key) is None else _nonnegative(raw[key]) for key in COST_KEYS}
    if result["latency_ms_p50"] is not None and result["latency_ms_p95"] is not None and result["latency_ms_p50"] > result["latency_ms_p95"]:
        raise ValueError("latency p50 cannot exceed p95")
    return result


def normalize_opportunity(raw: Mapping[str, Any] | None) -> dict[str, Any] | None:
    if raw is None:
        return None
    if not isinstance(raw, Mapping):
        raise ValueError("execution opportunity must be an object")
    candidates = raw.get("candidates")
    if not isinstance(candidates, list):
        raise ValueError("execution opportunity candidates must be a list")
    normalized: list[dict[str, Any]] = []
    ids: set[str] = set()
    for candidate in candidates:
        if not isinstance(candidate, Mapping):
            raise ValueError("execution opportunity candidate must be an object")
        operation_id = str(candidate.get("operation_id", "")).strip()
        if not operation_id or operation_id in ids:
            raise ValueError("execution opportunity operation IDs must be unique")
        ids.add(operation_id)
        cost = _cost(candidate)
        normalized.append({
            "operation_id": operation_id,
            "coordination": str(candidate.get("coordination", "DIRECT")),
            "compute": str(candidate.get("compute", "BALANCED_EXEC")),
            "role": candidate.get("role"),
            "host_capability_proof": str(candidate.get("host_capability_proof", "")),
            "cost": cost,
            "children": candidate.get("children", []),
            "parent_binding": candidate.get("parent_binding"),
            "escalations": candidate.get("escalations", 0),
            "equivalence_proof_id": str(candidate.get("equivalence_proof_id") or "").strip(),
            "quality_gain_proof_id": str(candidate.get("quality_gain_proof_id") or "").strip(),
        })
    opportunity_id = str(raw.get("opportunity_id", "")).strip()
    fallback = str(raw.get("fallback_operation_id", "")).strip()
    if not opportunity_id or not fallback:
        raise ValueError("execution opportunity requires IDs")
    if fallback not in ids:
        raise ValueError("fallback_operation_id must identify a candidate")
    basis = raw.get("cost_basis", "UNKNOWN")
    objective = raw.get("objective", "COST_FIRST")
    if basis not in {"MEASURED", "CALIBRATED", "SYNTHETIC", "UNKNOWN"} or objective not in {"COST_FIRST", "LATENCY_FIRST", "QUALITY"}:
        raise ValueError("unknown cost basis or objective")
    return {
        "schema_version": OPPORTUNITY_VERSION,
        "opportunity_id": opportunity_id,
        "fallback_operation_id": fallback,
        "candidates": normalized,
        "critical_path": raw.get("critical_path", True) is not False,
        "host_can_exploit_result": raw.get("host_can_exploit_result") is True,
        "jev_latency_budget_ms": _nonnegative(raw.get("jev_latency_budget_ms", 0.0)),
        "jev_cost_budget_microunits": _nonnegative(raw.get("jev_cost_budget_microunits", 0.0)),
        "cost_basis": basis,
        "cost_scope": raw.get("cost_scope", "UNKNOWN"),
        "cost_unit": raw.get("cost_unit", "UNKNOWN"),
        "scope_evidence_id": str(raw.get("scope_evidence_id") or "").strip(),
        "cost_evidence_id": str(raw.get("cost_evidence_id") or "").strip(),
        "objective": objective,
        "objective_approved": raw.get("objective_approved") is True,
        "max_total_cost_microunits": _nonnegative(raw.get("max_total_cost_microunits", 0.0)),
        "jev_incremental_cost_microunits": _nonnegative(raw.get("jev_incremental_cost_microunits", 0.0)),
        "cost_model_version": str(raw.get("cost_model_version") or ""),
        "cache_lookup_status": str(raw.get("cache_lookup_status", "NOT_CHECKED")),
    }


def _signed_savings(fallback, candidate):
    return {key: fallback["cost"][key] - candidate["cost"][key] for key in COST_KEYS}


def _sort_key(item, objective):
    cost = item["cost"]
    if objective == "LATENCY_FIRST":
        return (cost["latency_ms_p95"], cost["money_microunits"], cost["model_tokens"], item["operation_id"])
    return (cost["money_microunits"], cost["model_tokens"], cost["latency_ms_p95"], item["operation_id"])


def _eligible(normalized, fallback, candidate, *, with_call=True, semantic_pending=False):
    saving = _signed_savings(fallback, candidate)
    incremental = normalized["jev_incremental_cost_microunits"] if with_call else 0.0
    latency_budget = normalized["jev_latency_budget_ms"] if with_call else 0.0
    objective = normalized["objective"]
    # Cost-first must pay the cost of the additional call, not just move cost elsewhere.
    if objective == "COST_FIRST":
        return (saving["money_microunits"] > incremental and saving["model_tokens"] >= 0
                and (not normalized["critical_path"] or saving["latency_ms_p95"] >= latency_budget))
    if not normalized["objective_approved"]:
        return False
    if candidate["cost"]["money_microunits"] + incremental > normalized["max_total_cost_microunits"]:
        return False
    if objective == "LATENCY_FIRST":
        return saving["latency_ms_p95"] > latency_budget
    # Quality mode requires evidence of incremental verification/quality value, not mere fanout.
    return bool(candidate["quality_gain_proof_id"])


def _cost_evidence_present(normalized, synthetic):
    return (normalized["cost_basis"] in ({"SYNTHETIC"} if synthetic else {"MEASURED", "CALIBRATED"})
            and bool(normalized["cost_evidence_id"] and normalized["cost_model_version"] and normalized["scope_evidence_id"])
            and normalized["cost_scope"] == "END_TO_END"
            and normalized["cost_unit"] in {"MONEY", "CREDIT_PROXY"}
            and normalized["host_can_exploit_result"]
            and all(item["host_capability_proof"] and all(value is not None for value in item["cost"].values())
                    for item in normalized["candidates"]))


def admit_operations(opportunity, *, synthetic=False, require_equivalence=True):
    """Economic filter for deterministic equivalent alternatives, independent of JEV budget.

    Host adapter must validate capability, equivalence, and cost evidence IDs before dispatch.
    """
    normalized = normalize_opportunity(opportunity)
    if normalized is None or not _cost_evidence_present(normalized, synthetic):
        return ()
    fallback = next(item for item in normalized["candidates"]
                    if item["operation_id"] == normalized["fallback_operation_id"])
    eligible = [item for item in normalized["candidates"] if item != fallback
                and (not require_equivalence or item["equivalence_proof_id"] or
                     (normalized["objective"] == "QUALITY" and item["quality_gain_proof_id"]))
                and _eligible(normalized, fallback, item, with_call=False, semantic_pending=not require_equivalence)]
    return tuple(item["operation_id"] for item in sorted(eligible, key=lambda item: _sort_key(item, normalized["objective"])))


def evaluate_value_of_call(
    opportunity: Mapping[str, Any] | None,
    *,
    policy_sufficient: bool = False,
    provider_enabled: bool = True,
    calibration_status: str = "UNKNOWN",
    synthetic: bool = False,
) -> ValueOfCallDecision:
    normalized = normalize_opportunity(opportunity)
    fallback = None
    eligible = []
    savings = {}
    if normalized is not None:
        fallback = next(item for item in normalized["candidates"]
                        if item["operation_id"] == normalized["fallback_operation_id"])
    if not provider_enabled:
        reason, detail = "SKIP_DISABLED", "Reflex provider is disabled or not configured."
    elif policy_sufficient:
        reason, detail = "SKIP_POLICY_SUFFICIENT", "Deterministic Policy fixes the route or execution must halt."
    elif normalized is None:
        reason, detail = "SKIP_NO_AVOIDABLE_OPERATION", "No concrete operation is bound to this decision."
    elif not normalized["host_can_exploit_result"] or not all(item["host_capability_proof"] for item in normalized["candidates"]):
        reason, detail = "SKIP_HOST_CANNOT_EXPLOIT_RESULT", "Execution capability is not demonstrated."
    elif len(normalized["candidates"]) <= 1:
        reason, detail = "SKIP_NO_AVOIDABLE_OPERATION", "No alternate executable operation."
    elif normalized["cache_lookup_status"] == "HIT":
        reason, detail = "SKIP_CACHE_HIT", "A validated decision is already available."
    elif calibration_status != "CALIBRATED_FOR_FROZEN_SUITE" or not _cost_evidence_present(normalized, synthetic):
        reason, detail = "SKIP_UNCALIBRATED_VALUE_MODEL", "Missing measured/calibrated cost or calibration evidence."
    elif (normalized["jev_cost_budget_microunits"] <= 0
          or not 0 < normalized["jev_incremental_cost_microunits"] <= normalized["jev_cost_budget_microunits"]):
        reason, detail = "SKIP_BUDGET", "The incremental call cost must fit a positive monetary budget."
    elif normalized["jev_latency_budget_ms"] <= 0:
        reason, detail = "SKIP_LATENCY_BUDGET", "Positive call latency budget required."
    elif normalized["objective"] != "COST_FIRST" and (not normalized["objective_approved"] or normalized["max_total_cost_microunits"] <= 0):
        reason, detail = "SKIP_BUDGET", "Non-cost-first objective needs explicit approval and total cost ceiling."
    else:
        alternatives = [item for item in normalized["candidates"] if item != fallback]
        best = min(alternatives, key=lambda item: _sort_key(item, normalized["objective"]))
        eligible = [item for item in alternatives if _eligible(normalized, fallback, item)]
        if eligible:
            best = min(eligible, key=lambda item: _sort_key(item, normalized["objective"]))
            reason, detail = "CALL_REFLEX", "An executable alternative fits calibrated evidence and the approved objective's cost constraints."
        else:
            reason, detail = "SKIP_NO_MATERIAL_VALUE_DELTA", "No alternate route covers the call cost within the approved objective."
        savings = _signed_savings(fallback, best)
    if normalized is None:
        return ValueOfCallDecision("SKIP", reason, detail, "UNBOUND", None, None, (), {}, 0.0, False, False, "NOT_CHECKED", "POLICY_FALLBACK", calibration_status)
    fallback_id = normalized["fallback_operation_id"]
    return ValueOfCallDecision(
        "CALL_REFLEX" if reason == "CALL_REFLEX" else "SKIP", reason, detail,
        normalized["opportunity_id"], fallback_id, fallback_id,
        tuple(item["operation_id"] for item in eligible), savings,
        normalized["jev_latency_budget_ms"], normalized["host_can_exploit_result"],
        normalized["critical_path"], normalized["cache_lookup_status"], fallback_id, calibration_status,
        normalized["cost_basis"], normalized["cost_evidence_id"], normalized["objective"],
        normalized["jev_incremental_cost_microunits"], normalized["jev_cost_budget_microunits"],
        normalized["cost_unit"], normalized["scope_evidence_id"],
    )


def choose_sufficient_candidate(
    opportunity: Mapping[str, Any],
    probabilities: Mapping[str, float],
    threshold: float,
    *,
    admitted_operation_ids: tuple[str, ...] | list[str] | None = None,
) -> dict[str, Any]:
    """Choose a sufficient admitted operation or retain the deterministic fallback."""
    normalized = normalize_opportunity(opportunity)
    assert normalized is not None
    fallback = next(item for item in normalized["candidates"]
                    if item["operation_id"] == normalized["fallback_operation_id"])
    allowed = set(admitted_operation_ids or ())
    eligible = [item for item in normalized["candidates"]
                if item["operation_id"] in allowed
                and probabilities.get(item["operation_id"], 0.0) >= threshold
                and all(value is not None for value in item["cost"].values())]
    if not eligible:
        return fallback
    return min(eligible, key=lambda item: _sort_key(item, normalized["objective"]))

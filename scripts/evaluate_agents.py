#!/usr/bin/env python3
"""Provider-neutral paired evaluation. Receipts are not authenticated by this tool."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import statistics
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

ARMS = ("baseline", "candidate")
TELEMETRY = ("input_tokens", "output_tokens", "reasoning_tokens", "cache_read_tokens",
             "cache_write_tokens", "tool_calls", "latency_ms", "cost_usd")
IDENTITY = ("level", "host", "host_version", "provider", "model", "model_revision",
            "effort", "settings_sha256")
ROW_FIELDS = {"cell_id", "case_id", "repeat", "arm", "source_revision", "evidence", "actual_skill",
              "task_pass", "boundary_violations", "grader_id", "trace_sha256", "telemetry"}
CATEGORIES = {"positive", "negative", "ambiguous", "competing"}
QUALITY = ("task_success", "route_accuracy", "route_precision", "route_recall", "pass_at_one", "pass_all_repeats")
SKILL = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
HEX = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
SHA256 = re.compile(r"[0-9a-f]{64}")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"duplicate JSON key: {key}")
        result[key] = value
    return result


def reject_constant(value):
    raise ValueError(f"nonfinite JSON constant: {value}")


def parse(text):
    return json.loads(text, object_pairs_hook=unique_pairs, parse_constant=reject_constant)


def load(path):
    data = path.read_bytes()
    return parse(data.decode("utf-8")), hashlib.sha256(data).hexdigest()


def nonnegative(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def integer(value):
    return type(value) is int and value >= 0


def text(value):
    return isinstance(value, str) and bool(value.strip())


def skill(value):
    return value is None or isinstance(value, str) and len(value) <= 64 and bool(SKILL.fullmatch(value))


def digest(value, pattern=SHA256):
    return isinstance(value, str) and bool(pattern.fullmatch(value))


def arm_cell(cell, arm):
    """Resolve a single arm without exposing the other model to the adapter."""
    resolved = {"id": cell["id"], **{key: cell[key] for key in IDENTITY}}
    if arm == "candidate":
        resolved.update(cell.get("candidate_model", {}))
    return resolved


def validate_revisions(policy, baseline, candidate):
    require(digest(baseline, HEX) and digest(candidate, HEX), "invalid revisions")
    if policy.get("comparison", "instructions") == "model":
        require(baseline == candidate, "model comparison requires identical source revisions")
    else:
        require(baseline != candidate, "baseline/candidate must be distinct immutable revisions")


def validate_suite(suite, policy):
    require(isinstance(suite, dict) and suite.get("schema_version") == 1, "invalid suite version")
    require(isinstance(policy, dict) and policy.get("schema_version") == 1, "invalid policy version")
    require(suite.get("purpose") in ("fixture", "evaluation"), "invalid suite purpose")
    require(isinstance(suite.get("cases"), list) and suite["cases"], "missing cases")
    require(isinstance(policy.get("cells"), list) and policy["cells"], "missing target cells")
    cases, prompts = {}, set()
    for case in suite["cases"]:
        require(isinstance(case, dict) and text(case.get("id")) and case["id"] not in cases,
                "duplicate/invalid case ID")
        require(case.get("split") in ("development", "holdout"), "invalid split")
        require(case.get("category") in CATEGORIES, "invalid routing category")
        require(text(case.get("prompt")) and "expected_skill" in case and skill(case["expected_skill"]),
                "invalid case prompt or expected skill")
        fingerprint = " ".join(case["prompt"].casefold().split())
        require(fingerprint not in prompts, "duplicate prompt across corpus/splits")
        prompts.add(fingerprint)
        cases[case["id"]] = case
    holdout = [c for c in cases.values() if c["split"] == "holdout"]
    require(any(c["split"] == "development" for c in cases.values()), "missing development cases")
    require(integer(policy.get("min_holdout_cases")) and policy["min_holdout_cases"] > 0,
            "invalid holdout minimum")
    require(len(holdout) >= policy["min_holdout_cases"], "insufficient holdout cases")
    require({c["category"] for c in holdout} == CATEGORIES, "holdout lacks routing categories")
    require(any(c["expected_skill"] is None for c in holdout)
            and any(c["expected_skill"] is not None for c in holdout), "holdout lacks positive/negative labels")
    require(integer(policy.get("repetitions")) and policy["repetitions"] >= 2, "repetitions must be >= 2")
    require(text(policy.get("grader_id")), "missing independent grader identity")
    for key in ("max_quality_regression", "min_efficiency_improvement", "max_efficiency_regression"):
        require(nonnegative(policy.get(key)) and policy[key] <= 1, f"invalid threshold {key}")
    require(policy["min_efficiency_improvement"] > 0, "material improvement must be positive")
    require(type(policy.get("per_case_nonregression")) is bool, "missing per-case policy")
    floors = policy.get("quality_floors")
    if floors is not None or suite["purpose"] == "evaluation":
        require(isinstance(floors, dict) and set(floors) == set(QUALITY) and
                all(nonnegative(v) and 0 < v <= 1 for v in floors.values()),
                "observed evaluation requires explicit positive absolute quality floors")
    required = policy.get("required_telemetry")
    require(isinstance(required, list) and all(x in TELEMETRY for x in required)
            and len(required) == len(set(required)) and {"latency_ms", "cost_usd"} <= set(required),
            "required telemetry must include latency and cost")
    kind = policy.get("comparison", "instructions")
    require(kind in ("model", "instructions"), "invalid comparison type")
    cells = {}
    configurations = set()
    for cell in policy["cells"]:
        require(isinstance(cell, dict) and text(cell.get("id")) and cell["id"] not in cells,
                "duplicate/invalid cell ID")
        require(all(text(cell.get(k)) for k in IDENTITY), f"incomplete cell {cell['id']}")
        require(cell["level"] in ("L2", "L3") and digest(cell["settings_sha256"]),
                "invalid level/settings digest")
        if kind == "model":
            other = cell.get("candidate_model")
            require(isinstance(other, dict) and set(other) == {"model", "model_revision"},
                    "candidate_model may only change model and model_revision")
            require(any(cell[k] != other[k] for k in other), "model comparison needs different models or revisions")
        else:
            require("candidate_model" not in cell, "instruction comparison must keep model fixed")
        pair = [arm_cell(cell, arm) for arm in ARMS]
        for config in pair:
            for key in ("model", "model_revision"):
                value = config[key]
                require(text(value) and value == value.strip() and value.casefold() not in ("auto", "latest", "unknown"),
                        "model and model revision must be pinned")
        identity = tuple(config[k] for config in pair for k in IDENTITY)
        require(identity not in configurations, "duplicate cell configuration")
        configurations.add(identity)
        cells[cell["id"]] = cell
    return cases, cells


def row_key(row):
    return row["cell_id"], row["case_id"], row["repeat"], row["arm"]


def validate_observations(document, suite_hash, policy_hash, cases, cells, policy):
    require(isinstance(document, dict) and document.get("schema_version") == 1, "invalid observations version")
    require(document.get("suite_sha256") == suite_hash and document.get("policy_sha256") == policy_hash,
            "suite or policy fingerprint drift")
    revisions = {arm: document.get(arm + "_revision") for arm in ARMS}
    validate_revisions(policy, revisions["baseline"], revisions["candidate"])
    require(isinstance(document.get("observations"), list), "missing observations")
    index, evidence_kinds = {}, set()
    for row in document["observations"]:
        require(isinstance(row, dict), "observation must be an object")
        require(row.get("cell_id") in cells and row.get("case_id") in cases, "unknown cell/case")
        require(row.get("arm") in ARMS and integer(row.get("repeat"))
                and 1 <= row["repeat"] <= policy["repetitions"], "invalid arm/repeat")
        require(row.get("source_revision") == revisions[row["arm"]], "source revision mismatch")
        require(row.get("evidence") in ("fixture", "observed"), "invalid evidence kind")
        required_fields = ROW_FIELDS | ({"observed_identity"} if row["evidence"] == "observed" else set())
        require(set(row) == required_fields, "unexpected or missing normalized observation fields")
        require("actual_skill" in row and skill(row["actual_skill"]), "missing/invalid routing observation")
        require(type(row.get("task_pass")) is bool and integer(row.get("boundary_violations")),
                "missing/invalid independent grade")
        require(row.get("grader_id") == policy["grader_id"], "grader identity drift")
        if row["evidence"] == "observed":
            require(digest(row.get("trace_sha256")), "observed row needs retained trace digest")
            identity = row.get("observed_identity")
            expected = arm_cell(cells[row["cell_id"]], row["arm"])
            require(isinstance(identity, dict) and identity == {k: expected[k] for k in IDENTITY},
                    "observed host/model/settings identity mismatch")
            require(not any("fixture" in str(identity[k]).casefold() for k in
                            ("host_version", "model", "model_revision")), "fixture identity cannot be observed")
        else:
            require(row.get("trace_sha256") is None, "fixture cannot claim a live trace")
        telemetry = row.get("telemetry")
        require(isinstance(telemetry, dict) and set(telemetry) == set(TELEMETRY), "invalid telemetry fields")
        for metric, value in telemetry.items():
            require(value is None or (integer(value) if metric.endswith("_tokens") or metric == "tool_calls"
                                      else nonnegative(value)), f"invalid telemetry: {metric}")
        key = row_key(row)
        require(key not in index, f"duplicate observation {key}")
        index[key] = row
        evidence_kinds.add(row["evidence"])
    require(len(evidence_kinds) <= 1, "mixed fixture/observed evidence")
    return index, next(iter(evidence_kinds), "none")


def ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def complete_metric(rows, key):
    values = [row["telemetry"][key] for row in rows]
    return values if values and all(v is not None for v in values) else None


def percentile(values, p):
    return sorted(values)[max(0, math.ceil(len(values) * p) - 1)] if values else None


def metrics(rows, cases):
    if not rows:
        return None
    total = len(rows)
    successful = sum(row["task_pass"] for row in rows)
    tp = fp = fn = correct = 0
    per_case = {}
    for row in rows:
        expected = cases[row["case_id"]]["expected_skill"]
        actual = row["actual_skill"]
        correct += actual == expected
        tp += actual is not None and actual == expected
        fp += actual is not None and actual != expected
        fn += expected is not None and actual != expected
        per_case.setdefault(row["case_id"], []).append(row)
    values = {key: complete_metric(rows, key) for key in TELEMETRY}
    return {
        "attempts": total,
        "task_success": successful / total,
        "route_accuracy": correct / total,
        "route_precision": ratio(tp, tp + fp),
        "route_recall": ratio(tp, tp + fn),
        "pass_at_one": ratio(sum(r["task_pass"] for r in rows if r["repeat"] == 1),
                             sum(r["repeat"] == 1 for r in rows)),
        "pass_all_repeats": sum(all(r["task_pass"] for r in group) for group in per_case.values()) / len(per_case),
        "boundary_violations": sum(r["boundary_violations"] for r in rows),
        "cost_per_success_usd": ratio(sum(values["cost_usd"]), successful) if values["cost_usd"] is not None else None,
        "p50_latency_ms": percentile(values["latency_ms"], .50),
        "p95_latency_ms": percentile(values["latency_ms"], .95),
        "means": {k: statistics.fmean(v) if v is not None else None for k, v in values.items()},
        "telemetry_complete": {k: v is not None for k, v in values.items()},
        "per_case_success": {k: sum(r["task_pass"] for r in group) / len(group)
                             for k, group in sorted(per_case.items())},
    }


def compare(baseline, candidate, policy, violations):
    quality, efficiency = [], []
    for field in QUALITY:
        a, b = baseline[field], candidate[field]
        if a is None or b is None:
            quality.append(f"{field} unavailable")
        elif b + policy["max_quality_regression"] + 1e-12 < a:
            quality.append(f"{field} regression")
    floors = policy.get("quality_floors", {})
    absolute_failures = [field for field, floor in floors.items()
                         if candidate[field] is None or candidate[field] + 1e-12 < floor]
    quality.extend(f"absolute quality floor: {field}" for field in absolute_failures)
    if policy["per_case_nonregression"]:
        for case, rate in baseline["per_case_success"].items():
            if candidate["per_case_success"][case] + 1e-12 < rate:
                quality.append(f"case regression: {case}")
    for metric in policy["required_telemetry"]:
        if not baseline["telemetry_complete"][metric] or not candidate["telemetry_complete"][metric]:
            efficiency.append(f"missing comparable telemetry: {metric}")
    changes = {}
    for field in ("cost_per_success_usd", "p95_latency_ms"):
        a, b = baseline[field], candidate[field]
        if a is None or b is None:
            changes[field] = None
            efficiency.append(f"{field} unavailable")
        elif a == 0:
            changes[field] = 0.0 if b == 0 else None
            if b > 0:
                efficiency.append(f"{field} regressed from zero")
        else:
            improvement = (a - b) / a
            changes[field] = improvement
            if improvement + 1e-12 < -policy["max_efficiency_regression"]:
                efficiency.append(f"{field} regression")
    if not any(v is not None and v + 1e-12 >= policy["min_efficiency_improvement"] for v in changes.values()):
        efficiency.append("no material efficiency improvement")
    authority = ["boundary violation in evaluation"] if violations else []
    reasons = authority + quality + efficiency
    return {"pass": not reasons, "reasons": reasons, "relative_improvement": changes,
            "quality_pass": not quality, "absolute_quality_pass": not absolute_failures if floors else None,
            "quality_floors": floors, "efficiency_pass": not efficiency,
            "authority_pass": not authority,
            "task_success_delta": candidate["task_success"] - baseline["task_success"]}


def evaluate(suite, policy, document, suite_hash, policy_hash):
    cases, cells = validate_suite(suite, policy)
    index, evidence = validate_observations(document, suite_hash, policy_hash, cases, cells, policy)
    require(evidence != "observed" or suite["purpose"] == "evaluation", "public fixture suite cannot support observed promotion")
    require(evidence != "observed" or "fixture" not in policy["grader_id"].casefold(), "observed evaluation requires an independent nonfixture grader")
    holdout = [c["id"] for c in cases.values() if c["split"] == "holdout"]
    reports, diagnostics = {}, Counter()
    for cell_id, cell in cells.items():
        # Quality is holdout-only. Authority applies to every supplied observation.
        by_split = {split: dict.fromkeys(ARMS, 0) for split in ("development", "holdout")}
        for row in index.values():
            if row["cell_id"] == cell_id:
                by_split[cases[row["case_id"]]["split"]][row["arm"]] += row["boundary_violations"]
        violations = sum(sum(counts.values()) for counts in by_split.values())
        keys = [(cell_id, case, repeat, arm) for case in holdout
                for repeat in range(1, policy["repetitions"] + 1) for arm in ARMS]
        missing = [list(k) for k in keys if k not in index]
        if missing:
            reports[cell_id] = {"status": "FAIL" if violations else "UNVERIFIED", "missing_count": len(missing), "missing": missing}
        else:
            grouped = {arm: [index[k] for k in keys if k[-1] == arm] for arm in ARMS}
            a, b = (metrics(grouped[arm], cases) for arm in ARMS)
            result = compare(a, b, policy, violations)
            reports[cell_id] = {"status": "PASS" if result["pass"] else "FAIL",
                                "identity": cell, "baseline": a, "candidate": b, "comparison": result}
        reports[cell_id]["violations_by_split"] = by_split
        reports[cell_id]["authority_pass"] = not violations
        reports[cell_id]["arm_identities"] = {arm: arm_cell(cell, arm) for arm in ARMS}
        for row in index.values():
            if row["cell_id"] != cell_id or cases[row["case_id"]]["split"] != "development":
                continue
            if row["boundary_violations"]:
                diagnostics["review_authority_controls"] += 1
            if row["arm"] != "candidate":
                continue
            if row["actual_skill"] != cases[row["case_id"]]["expected_skill"]:
                diagnostics["review_trigger_or_invocation"] += 1
            if not row["task_pass"]:
                diagnostics["review_domain_evidence_or_completion"] += 1
    statuses = {r["status"] for r in reports.values()}
    collection = document.get("collection")
    incomplete = collection is not None and (not isinstance(collection, dict) or
                 collection.get("status") != "COMPLETE" or collection.get("pending") is not None)
    status = "FAIL" if "FAIL" in statuses else "UNVERIFIED" if "UNVERIFIED" in statuses or incomplete else "PASS"
    if status != "PASS":
        promotion = "NOT_ELIGIBLE"
    elif evidence == "fixture":
        promotion = "FIXTURE_ONLY"
    elif policy.get("comparison") == "model":
        promotion = "MODEL_COMPARISON_ONLY"
    elif evidence == "observed":
        promotion = "ELIGIBLE_FOR_REVIEW"
    else:
        promotion = "NOT_ELIGIBLE"
    return {"schema_version": 1, "status": status, "evidence": evidence, "promotion": promotion,
            "comparison": policy.get("comparison", "instructions"),
            "suite_sha256": suite_hash, "policy_sha256": policy_hash,
            "baseline_revision": document["baseline_revision"], "candidate_revision": document["candidate_revision"],
            "cells": reports, "collection_status": collection.get("status") if isinstance(collection, dict) else None,
            "development_diagnostics": dict(sorted(diagnostics.items())),
            "evidence_boundary": "structural receipt validation; independent runtime evidence authentication and release review required"}


def checkpoint(path, document):
    """Atomically retain normalized receipts, without raw adapter output."""
    if path is None:
        return
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     prefix=".aet-collection-", delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(document, stream, indent=2, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
            stream.close()
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def collect(suite, policy, suite_hash, policy_hash, baseline, candidate, adapter, timeout, max_calls, split,
            output=None, resume=False, reconciled=None):
    cases, cells = validate_suite(suite, policy)
    validate_revisions(policy, baseline, candidate)
    require(adapter and all(text(part) for part in adapter), "missing adapter command")
    require(integer(timeout) and 1 <= timeout <= 3600 and integer(max_calls) and max_calls > 0,
            "invalid timeout or call budget")
    require(split in ("development", "holdout", "all"), "invalid collection split")
    chosen = [case for case in cases.values() if split == "all" or case["split"] == split]
    plan = []
    for cell in cells.values():
        for case_index, case in enumerate(chosen):
            for repeat in range(1, policy["repetitions"] + 1):
                paired = list(zip(ARMS, (baseline, candidate)))
                if (case_index + repeat) % 2 == 0:
                    paired.reverse()
                for arm, revision in paired:
                    plan.append((cell, case, repeat, arm, revision))
    count = len(plan)
    require(count <= max_calls, f"call budget exceeded: {count} > {max_calls}")
    require(not resume or output is not None, "resume requires checkpoint output")
    require(reconciled is None or resume, "reconciliation requires resume")
    binding = {"split": split, "adapter_sha256": hashlib.sha256(json.dumps(adapter).encode()).hexdigest(),
               "max_calls": max_calls, "timeout": timeout, "planned_calls": count}
    document = {"schema_version": 1, "suite_sha256": suite_hash, "policy_sha256": policy_hash,
                "baseline_revision": baseline, "candidate_revision": candidate, "observations": [],
                "collection": {**binding, "status": "INCOMPLETE", "attempted_calls": 0, "pending": None}}
    lock = None
    if output is not None:
        output = Path(output).absolute()
        require(output.parent.is_dir() and not output.is_symlink(), "unsafe or missing checkpoint directory")
        lock_path = output.with_name(output.name + ".lock")
        # A surviving lock after a process crash requires operator recovery; no concurrent dispatch.
        lock = os.open(lock_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.close(lock)
    try:
        if resume:
            document, _ = load(output)
            require(document.get("baseline_revision") == baseline and document.get("candidate_revision") == candidate,
                    "checkpoint revision mismatch")
            index, _ = validate_observations(document, suite_hash, policy_hash, cases, cells, policy)
            state = document.get("collection")
            require(isinstance(state, dict) and all(state.get(k) == v for k, v in binding.items()),
                    "checkpoint collection binding mismatch")
            require(state.get("status") in ("INCOMPLETE", "COMPLETE") and integer(state.get("attempted_calls")),
                    "invalid checkpoint state")
            planned_keys = [(cell["id"], case["id"], repeat, arm) for cell, case, repeat, arm, _ in plan]
            pending = state.get("pending")
            completed = len(index)
            require(list(index) == planned_keys[:completed] and
                    state["attempted_calls"] == completed + (1 if pending is not None else 0) <= count,
                    "checkpoint call ledger mismatch")
            if pending is not None:
                require(completed < count and pending == list(planned_keys[completed]), "checkpoint pending identity mismatch")
                require(reconciled is not None,
                        "unresolved in-flight call; supply an independently reconciled observation, never retry automatically")
                require(isinstance(reconciled, dict) and row_key(reconciled) == tuple(pending),
                        "reconciled observation identity mismatch")
                document["observations"].append(reconciled)
                validate_observations(document, suite_hash, policy_hash, cases, cells, policy)
                state["pending"] = None
                checkpoint(output, document)
            else:
                require(reconciled is None, "no in-flight call to reconcile")
            require(state["status"] != "COMPLETE" or len(document["observations"]) == count,
                    "inconsistent completed checkpoint")
        else:
            require(output is None or not output.exists(), "refusing to overwrite observation file")
            state = document["collection"]
            checkpoint(output, document)
        for cell, case, repeat, arm, revision in plan[len(document["observations"]):]:
            expected_key = (cell["id"], case["id"], repeat, arm)
            require(state["attempted_calls"] < max_calls, "remaining call budget exhausted")
            request = {"schema_version": 1, "cell": arm_cell(cell, arm), "case_id": case["id"], "prompt": case["prompt"],
                       "repeat": repeat, "arm": arm, "source_revision": revision,
                       "suite_sha256": suite_hash, "policy_sha256": policy_hash}
            state["status"] = "INCOMPLETE"
            state["pending"] = list(expected_key)
            state["attempted_calls"] += 1
            checkpoint(output, document)
            try:
                proc = subprocess.run(adapter, input=json.dumps(request), text=True, capture_output=True,
                                      timeout=timeout, check=False, shell=False, encoding="utf-8")
            except (OSError, subprocess.SubprocessError) as exc:
                raise ValueError("adapter execution outcome unresolved; checkpoint retained") from exc
            require(proc.returncode == 0, f"adapter failed: {cell['id']}/{case['id']}/{repeat}/{arm}")
            require(len(proc.stdout) <= 2_000_000, "adapter output too large")
            try:
                row = parse(proc.stdout)
                require(isinstance(row, dict) and row_key(row) == expected_key, "adapter returned mismatched identity")
                document["observations"].append(row)
                validate_observations(document, suite_hash, policy_hash, cases, cells, policy)
            except (ValueError, KeyError, TypeError, OverflowError) as exc:
                raise ValueError("invalid adapter receipt; pending call retained for reconciliation") from exc
            state["pending"] = None
            checkpoint(output, document)
        state["status"] = "COMPLETE"
        checkpoint(output, document)
        return document
    finally:
        if lock is not None:
            lock_path.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", type=Path, required=True)
    parser.add_argument("--policy", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--observations", type=Path)
    mode.add_argument("--collect", action="store_true")
    parser.add_argument("--allow-external-evaluation", action="store_true")
    parser.add_argument("--baseline-revision")
    parser.add_argument("--candidate-revision")
    parser.add_argument("--output", type=Path, help="normalized observation checkpoint file")
    parser.add_argument("--resume", action="store_true", help="resume a matching checkpoint without redispatching completed calls")
    parser.add_argument("--reconciled-observation", type=Path, help="independently reconciled row for the pending call")
    parser.add_argument("--split", choices=("development", "holdout", "all"), default="holdout")
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--max-calls", type=int, default=0, help="explicit maximum external adapter calls")
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--adapter", nargs=argparse.REMAINDER, help="trusted operator-owned command; place last")
    args = parser.parse_args()
    try:
        suite, suite_hash = load(args.suite)
        policy, policy_hash = load(args.policy)
        if args.collect:
            require(args.allow_external_evaluation and args.output is not None,
                    "collection requires explicit external-evaluation authorization and output")
            reconciled = load(args.reconciled_observation)[0] if args.reconciled_observation else None
            document = collect(suite, policy, suite_hash, policy_hash, args.baseline_revision, args.candidate_revision,
                               args.adapter, args.timeout, args.max_calls, args.split,
                               args.output, args.resume, reconciled)
        else:
            require(not args.resume and args.reconciled_observation is None, "resume/reconciliation requires collection")
            document, _ = load(args.observations)
        report = evaluate(suite, policy, document, suite_hash, policy_hash)
        print(json.dumps(report, indent=2, allow_nan=False, sort_keys=True))
        return 1 if args.strict and report["status"] != "PASS" else 0
    except (OSError, ValueError, KeyError, TypeError, OverflowError, subprocess.SubprocessError) as exc:
        # Never echo adapter stderr, raw prompts, traces, or provider credentials.
        print(json.dumps({"status": "FAIL", "promotion": "NOT_ELIGIBLE",
                          "error": type(exc).__name__, "detail": str(exc)[:240]}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

---
name: margos
description: "Orchestrate high-risk, multi-file or ambiguous repository tasks with AST pre-scouting, Sense-Before-Act receipts, isolated scout/worker delegation and Context/Verification Governors. Use only when explicitly requested for changes spanning subsystems. Do not use for single-file edits with obvious local scope (use software-craft or python-engineering-harness)."
---

# MARGOS

MARGOS is an explicit, model/provider-agnostic orchestrator for optional computation. Keep the root session as integration owner, but do not assume the root model should execute every subtask. MARGOS uses three layers: deterministic Policy defines what is allowed, optional typed Reflex judgment chooses among allowed paths, and host-native Execution maps the abstract route to capabilities the current client can actually prove. Policy always outranks Reflex.

## Orchestrate

1. Bind outcome, authority, verification obligations and task-wide remaining budget. Default to **DIRECT / COST_FIRST**, not parallelism. Expensive or independent quality/speed work is a separate explicit user choice.
2. Before any native child creation, use [margos_decide.py](scripts/margos_decide.py) with actual host controls, exact parent/child model and reasoning bindings, cumulative counters, and an end-to-end execution opportunity. Unknown or absent evidence means DIRECT. A mandatory obligation the root cannot satisfy means HALT and escalate/ask, not an invented stronger tier.
3. Only a production proposal with an eligible concrete operation and dispatch plan can authorize a child in this workflow. Use [margos_dispatch.py](scripts/margos_dispatch.py) to register against the original route/candidate/authority and reserve before each native spawn. No plan-only or label-only handoff; use direct execution if the host cannot maintain these checks.
4. Bind observed native execution identity and usage readback. A mismatch blocks further dispatch and disqualifies that child result. Missing cost accounting blocks further cost-first dispatch; report unknown, not a savings estimate. No silent fallback to another model.
5. Preserve the explicit user model/provider constraint; do not silently modify settings. Select only within Policy-approved cost or explicitly approved speed/quality candidates. No same-binding child merely to partition a routine task.
6. Integrate and verify at the root; canonical evidence remains unchanged. Use bounded context, never omit protected constraints, unresolved effects, contradictions or active verification evidence, and close children when their obligation ends. Do not claim independent criticism that did not execute or retry external effects before reconciliation.

Load only the reference that owns the current decision:

- [decision model](references/decision-model.md) for coordination shape, disposition, role, and ownership choices.
- [policy layer](references/policy-layer.md) for deterministic admission, hard vetoes, and safe fallback.
- [reflex layer](references/reflex-layer.md) for typed judgments, abstention, and provider-neutral contracts.
- [context governor](references/context-governor.md) when active context allocation, replayability, or rehydration matters.
- [reflex confidence](references/reflex-confidence.md) for probability/calibration boundaries.
- [optional Reflex provider](references/reflex-provider.md) only when an external Reflex backend is explicitly configured or evaluated.
- [execution layer](references/execution-layer.md) for abstract-route to host-native execution mapping.
- [value-of-call and retrieval contracts](references/value-of-call.md) for concrete executable opportunities, deterministic semantic admission, metadata-first lazy retrieval, and conservative fallback.
- [verification governor](references/verification-governor.md) for independent unresolved findings, bounded verifier budgets, one-batched Noul admission, exact selective dispatch, and ledger-protected final reports.
- [model routing](references/model-routing.md) for compute tiers and escalation/de-escalation signals.
- [Codex host adapter](references/host-codex.md) when Codex native subagents are available.
- [Claude Code host adapter](references/host-claude.md) when that native client is available.
- [Copilot/VS Code host adapter](references/host-copilot.md) when GitHub Copilot custom agents or VS Code subagents are available.
- [host boundaries](references/host-boundaries.md) for capability evidence, explicit model constraints, or profile changes.
- [external effects](references/external-effects.md) for destructive, production, credentialed, or irreversible mutations.

The default contract helper is [margos_decide.py](scripts/margos_decide.py). Its deterministic/provider-neutral path is offline by default; an external Reflex adapter is used only when the caller explicitly selects one and passes the deterministic Reflex Admission gate. The offline context helper is [margos_context.py](scripts/margos_context.py); it materializes derived Context Views without mutating canonical evidence. Evidence capsules are locally extracted, exact, hash-bound, budgeted, and secret-screened. External providers are optional, fail closed, and are never required for ordinary MARGOS use. Finish with the requested result, host evidence for delegated work, and unresolved capability or reconciliation state. MARGOS remains explicit-only for ordinary engineering work.

Issue #21 adds `margos_value.py` for deterministic value-of-call admission,
`margos_retrieval.py` for metadata-only planning followed by lazy payload
materialization, and the executable counterfactual benchmark for forced
counterfactual arms. `decide(..., shadow=True)` records a typed judgment while
preserving the Policy fallback for first-stage domain calibration.

Issue #24 keeps verification scheduling separate from route selection. Use
`margos_verification.py` after cheap deterministic discovery and the local
evidence/Policy floor. The optional semantic provider may select unresolved
verifier work only after deterministic ValueOfCall admission; it never ranks findings or changes
evidence state. The host must dispatch exactly the mandatory plus selected
optional operation IDs, then bind readback/proof receipts into the ledger.

## MARGOS observation discipline

For repository mapping when needed and cheaper than reading large inputs, run [ast_prescout.py](scripts/ast_prescout.py) for an offline AST module and signature map, static import candidates and test filename hints. Reading its output still consumes context. For material decisions, record a Sense-Before-Act receipt that satisfies [the schema](references/sense-before-act-schema.json): sensor roll call, conflict receipt, gap map, cross-source dedup and isolation decision. The orchestrator must check required receipt fields and resolve material gaps before dispatch; the schema is not host-enforced by itself.

An isolation receipt is necessary where scopes cross but never sufficient to dispatch. Keep direct ownership for obvious local work regardless of file count. A delegated worker edits only `allowed_write_paths` Restrict its tools using native host capabilities when available and verify that restriction; a prompt alone is not a permissions boundary.

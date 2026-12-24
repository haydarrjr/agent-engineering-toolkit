# MARGOS Execution layer

Execution consumes a finalized abstract route after Policy has revalidated it and maps coordination, disposition, compute tier, role, explicit model/provider constraints, and role-aware derived context to host-native mechanisms.

Execution cannot infer a child/model switch from configuration text. Missing runtime capability uses the Policy fallback; approval, sandbox, credentials, connectors, and mutation authority remain unchanged.

## Usage admission and native dispatch

A production proposal must name an operation, a real comparable DIRECT baseline (exact parent model and effort), a measured/calibrated cost basis, identical completion scope, children with exact bindings and unique obligation IDs, and total remaining child/escalation caps. Use the versioned routing, execution-opportunity and route-receipt schemas. Synthetic fixture proposals cannot register for dispatch. Arbitrary rank weights are fixture-only, never cost evidence.

Build and validate exact host evidence outside the planner. `proof_source=HOST_NATIVE`, current session/capability/control receipt IDs and exact `available_bindings` identify observations, not a self-attestation. The host executor verifies provenance of the cost/scope/equivalence/quality IDs against its receipts; never fill them from model prose. Missing required information means direct (or halt when mandatory work is unsatisfied).

For a proceeding child route with a `dispatch_plan`, keep one `DispatchLedger` for the session. Register the plan with the original route, exact `dispatch_context.candidate` and authority before native spawn. Preflight each immutable child ID; reserve against cumulative caps, not merely active concurrency. Reconcile every actual readback against plan and host identity. A changed or unknown provider/model/effort/control blocks dispatch and invalidates that child's result; unknown or incomparable end-to-end cost blocks subsequent cost-first dispatch. The actual complete cost must match the declared unit/operation scope; partial child or final-call usage cannot be substituted for it. A known ceiling breach blocks later dispatch. This conservative gate can leave a serial child plan unresolved; finish directly or halt on an unmet mandatory obligation. Keep the original admissions and reservations in a trusted journal across processes. Do not recreate a ledger from guessed counters or report measured usage from final response tokens.

This is a local admission/receipt contract; it cannot intercept host operations. If the current client cannot retain a ledger and collect authoritative evidence, do not spawn via MARGOS. A user may explicitly request separate quality-first independent work or faster parallel work with a declared total cost ceiling and verified native bindings. Do not rename it usage savings.

## Context materialization

`margos_context.py` produces a `DERIVED_VIEW`; canonical evidence remains authoritative. Exact payloads are hash-checked, references retain rehydration metadata, and rehydration cannot widen permission or silently repeat an external mutation.

## Phase 3 child handoff

Before `TRANSFER`, `DELEGATED`, or `SERIALIZED` child execution, use `margos_handoff.py` to build a role-aware child bundle and child-context receipt.

Portable order:
1. consume the finalized proposed route;
2. materialize one parent Context View/receipt;
3. validate a child contract whose role matches the route;
4. build the smallest role-aware evidence-sufficient child bundle;
5. create a child-context receipt bound to route/context hashes;
6. create a derived route-receipt copy with `context_binding`;
7. invoke the host-native child;
8. consume runtime evidence and structured rehydration requests;
9. reconcile and verify at the root.

A `DIRECT` / `PRIMARY` route does not create a child bundle. Load [role-aware child context](child-context.md) for role policy, bindings, and rehydration.

Route/context receipts remain proposed/derived artifacts; they do not prove a child or exact model actually ran.


## Phase 4 optional root compaction

Portable MARGOS does not assume control over the root transcript. Load [optional host compaction](host-compaction.md) only when the current host exposes a proven root-compaction surface and the user/deployment has explicitly enabled the experimental adapter.

The portable proposal helper is `margos_host_compaction.py`. It can only return `NO_AET_INTERCEPTION`, `DEFER_HOST_NATIVE`, or `OFFER_DERIVED_VIEW`. The result remains `PROPOSED`; applying a view requires separate host runtime evidence.

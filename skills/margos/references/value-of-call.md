# ValueOfCall and pre-retrieval contracts

Issue #21 separates semantic judgment from economic and authority decisions.
COST_FIRST is default. Evaluate a complete comparable DIRECT baseline before optional child operations. Cost vectors cover root, child context and model work, coordination, verification, retries and tool work, with the same cost unit and verified scope. Signed deltas preserve increases; faster but more expensive is not cost reduction. Unknown basis, cost, proof, calibration or zero call budget blocks optional calls. A verified equivalent cheaper operation is deterministic and needs no Reflex call. LATENCY_FIRST/QUALITY require explicit approval, recorded incremental value and total cost ceiling. Neither mode proves included allowance savings.

Hosts first compile an `ExecutionOpportunity` or metadata-only
`RetrievalCandidate` set. Deterministic code then checks whether a concrete
operation can be avoided, whether the host can exploit the result, whether the
latency/cost ceiling can pay for Jev, and whether calibration is current. Only
then may a provider receive the minimized state.

For context, `margos_retrieval.py` sends bounded metadata before any payload is
loaded. Mandatory/protected candidates remain in the Policy floor. A validated
plan selects optional IDs; `PayloadLoader` materializes only those IDs and
checks content hashes before producing payload artifacts. Provider failure,
stale calibration, privacy suppression, low confidence, or budget exhaustion
returns the safe Policy set.

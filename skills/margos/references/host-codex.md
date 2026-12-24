# Codex host adapter

Use Codex native subagents; do not add an MCP server or background runtime for MARGOS.

The [Codex subagent guide](https://learn.chatgpt.com/docs/agent-configuration/subagents) (checked 2026-12-24) documents inheritance of parent model and reasoning when no override is configured; child work consumes model/tool tokens independently. The generic default is appropriate for quality/speed but not proof of cost reduction.

MARGOS defaults to the root. Use the actual model catalog, effective role settings, explicit spawn model and effort, and host-observed binding. Do not infer from a UI model label, a role name, or the configured default. Standalone role TOML settings override resolved spawn/default/parent values; select both model and effort so inheritance cannot silently change the requested binding. Project-local role definitions are optional, generated from a trusted full AET source using `scripts/materialize_margos_agents.py` after explicit authorization. Never overwrite user-owned settings. A host concurrency cap is not a cumulative child budget.

For example, where confirmed available, a bounded Scout may use Luna, a routine Worker may use Sol, and a critical obligation may need Astra at sufficient reasoning. These are examples, not baked-in model IDs or entitlements. Unknown cost, controls, or actual model/effort means direct or halt if a mandatory obligation remains. [Pricing](https://learn.chatgpt.com/docs/pricing) and included quota are distinct.

- `ECONOMY_READ`: prefer a read-focused/explorer child with the lowest sufficient proven capability.
- `BALANCED_EXEC`: use an execution-focused worker with task-appropriate reasoning.
- `FRONTIER_REASONING`: use a fresh strongest available reasoning configuration only after escalation.
- `INDEPENDENT_CRITIC`: prefer fresh read-only context.

Use the host-native controls and the dispatch register/preflight/readback contract in [execution layer](execution-layer.md). A route receipt remains `PROPOSED`.

## Phase 3 bounded child context

For `TRANSFER`, `DELEGATED`, or `SERIALIZED`, build a `margos-child-context-bundle/v1` before invoking the native subagent. Pass the bounded task + bundle, not an assumed copy of the whole root transcript.

Preserve Policy-protected state, role-specific requirements, Worker owned paths, Verifier implementation/verification evidence, Critic fresh bounded evidence, and rehydration references.

The bound route receipt carries child-context receipt/bundle hashes. These identify the proposed handoff, not execution.

If exact content behind `KEEP_REF`/`KEEP_HEAD` is needed, the child returns a structured rehydration request. The parent resolves it through deterministic safety checks; the child must not silently rerun mutable/external effects.

Do not invent a Codex transcript-compaction hook. Exact model names remain host state. If only the parent model is available, run directly rather than pretending a tier change occurred.

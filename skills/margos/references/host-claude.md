# Claude Code host adapter

Use Claude Code native subagents only if the exact model ID and effort, native role and controls are available and observed. The [official subagent guide](https://code.claude.com/docs/en/sub-agents) documents project-local `.claude/agents/*.md` role definitions: model and effort can be inherited, while invocation settings, global environment and fallback rules can override them. Family aliases are not exact resolved model IDs. A configured role is not a receipt.

MARGOS defaults to direct. Provide a measured/calibrated end-to-end operation comparison to the same deterministic Policy. For lower-cost bounded reading, a supported lighter model may be sufficient; ordinary work may need a mid-tier model and high-consequence review a more capable model. Do not infer account entitlements, effort compatibility, usage or prices from a family name.

For an explicitly authorized project-local configuration, use `scripts/materialize_margos_agents.py` from the trusted full checkout/release, preview the generated files, and write only on request. No automatic configuration changes, environment overrides, hook registration or model selection outside user scope.

Verify actual child model identity, role, effort and run IDs via the native subagent UI/events where exposed. [Agent hook telemetry](https://code.claude.com/docs/en/hooks) may show resolved model or models used; a launch identity, final request usage or a child's prose is not end-to-end execution evidence. If actual effort, throughput or cost is unknown, preserve unknown; a COST_FIRST plan cannot continue blind. [API pricing](https://platform.claude.com/docs/en/about-claude/pricing) is not subscription allowance.

Apply the common [execution contract](execution-layer.md) before native spawn. MARGOS does not install a Claude hook or intercept arbitrary host calls; use direct execution when the required preflight/readback cannot be maintained. See `docs/MARGOS_NATIVE_AGENTS.md` and `docs/MARGOS_USAGE_EVIDENCE.md` in the full package.

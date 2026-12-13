# Evidence-driven instruction optimization

Use [harness-aware evaluation](https://developers.openai.com/cookbook/examples/partners/harness_aware_plugin_evals/harness_aware_plugin_evals) and [Anthropic's evaluation-first skill guidance](https://www.anthropic.com/research/equipping-agents-for-the-real-world-with-agent-skills) as complementary methods. The AET evaluation contract is provider-neutral.

- L1: deterministic source, schema, security, fixture and tool tests. Run affected checks locally/CI.
- L2: standalone agent behavior with the actual provider/model, tools and independently graded outcomes.
- L3: real target product harness, installed/discovered plugin and actual model selection, tools, permissions and task outcome. Test each relevant host/model combination, including Copilot with Claude and native Claude Code separately.

Predeclare case IDs, expected routing, task acceptance, effect boundaries, target cells, repeated runs, absolute quality floors and relative thresholds. Freeze development vs holdout prompts and baseline/candidate source identities. Pair identical cases and run settings; use independent trace/artifact grading, not model self-report. Give the execution adapter only the case prompt and run identity, never expected answers. Tune on development cases only; changes after inspecting holdout require a new untouched holdout.

Use the package's optional `scripts/evaluate_agents.py` for normalized observation collection/replay and paired evaluation when the full package is available. See `docs/AGENT_EVALUATION.md` for the input contract, operator-owned adapter protocol, metrics and promotion rules. If only this skill is installed, use an equivalent external evaluator or report missing capability; do not download or invoke paid tools implicitly.

Track task success, routing precision/recall, pass-at-one and all-repeat success, total input/output/reasoning and cache telemetry when exposed, cost per successful task, tool calls, p50/p95 elapsed time and violations. Unknown usage stays null, not zero. Compare cost only within a comparable model/host/price basis. Never promote a change from synthetic fixtures, incomplete cells, mismatched settings or boundary violations. Efficiency improvements require evidence without quality regression. A local evaluator can establish eligibility for review, not authenticate host observations or authorize release.

Derive bounded candidate hypotheses from development failures (wrong routing, excess context, unnecessary tool calls, avoidable pauses, failed verification). Change one coherent surface, preserve safety, rerun affected tests and evaluate on holdout. Do not automatically rewrite skills from raw traces or accept a model-generated verdict as independent evidence. Keep private prompts/traces and provider credentials out of public repositories.

## Change one axis

With `comparison: model`, use one source revision and a distinct pinned candidate model or revision per cell. Keep provider, host, effort, speed, prompts, tools and permissions matched. With `comparison: instructions` (default), use two immutable source revisions under one pinned model. A model result cannot promote an instruction change. See the full-package guide for the JSON contract.

A development violation in either arm vetoes the submitted experiment even when holdout quality passes. Include all relevant receipts. A quality gain below an efficiency threshold is still worth reporting. Do not claim savings from unknown cost or from dissimilar billing units.

Keep validated receipts as they arrive. An interrupted collection must retain its pending identity, budget and known violations; only independent reconciliation may resolve an ambiguous external call. Resume the same immutable experiment, not a new unbound run. A cheaper but inadequate candidate is not eligible for promotion.

# MARGOS usage and cost evidence

Evidence reviewed 2026-12-24. MARGOS suggests work coordination, context selection, and model capability classes; it is not a billing engine. A proposed route is not proof that a host used that model, delegated, completed work, reduced cost, or avoided a charge.

## Official telemetry sources and boundaries

- [ChatGPT/Codex pricing and limits](https://learn.chatgpt.com/docs/pricing): local message counts are estimates that vary with task complexity, model, context and execution surface. Account allowances are shared where applicable. Codex API-key billing, purchased credits, and subscription allowance are distinct accounting regimes; do not extrapolate one into another. A smaller candidate context is not a measured percentage saving in five-hour or weekly allowance.
- [OpenAI Agents observability](https://developers.openai.com/api/docs/guides/agents-api/observability) and [tracing](https://developers.openai.com/api/docs/guides/agents-api/tracing): collect actual root and child usage including retries; root session usage alone excludes children. Missing usage is unknown. Where cached input counts are subsets of total input, subtract the cached count before applying the uncached input rate. Do not add output reasoning counts to output totals a second time. Include tools, sandbox and third-party costs when reporting total API cost. These API sources do not assert that equal telemetry is accessible from Codex/ChatGPT sessions.
- [Claude API pricing](https://platform.claude.com/docs/en/about-claude/pricing) and [prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching): separate uncached input, cache creation, cache reads and output under the applicable model/version and pricing regime. [Usage and cost API](https://platform.claude.com/docs/en/manage-claude/usage-cost-api) is a separately permissioned API source, not a Claude subscription allowance meter. Never translate token counts into subscription allowance without supported account evidence.

## Usage evidence classes

1. **Synthetic fixture**: deterministic, non-executable policy and admission regression; costs, latency, provider request counts, and routing confidence may be scripted. They demonstrate behavior of the test fixtures only.
2. **Measured local engineering**: recorded monotonic timings and exact serialized bytes for a running operation; actual calls and usage when exposed; unknown metrics stay unknown. Character/4 estimates and excluded context bytes are analysis proxies, not charged tokens.
3. **Observed host execution**: externally obtained authorized execution receipts proving model binding, actions, each child/retry and verification outcome. Distinguish cache-hit vs cache-write vs uncached usage. Count coalesced calls once; separate request intent from billable execution.
4. **Billing evidence**: match recorded usage to the applicable effective pricing table or account-reported charges; preserve model, provider, time and billing mode. Cost forecasts and synthetic savings are not billing evidence.

## Measurement protocol

Freeze a representative task corpus, source revision, acceptance checks and host/model controls before evaluating. Compare direct single-agent baseline with MARGOS using the same evidence access and completion requirements. Count all root/child turns, failed attempts, rehydration and retry calls; account for actual model and reasoning settings when observable. Match cold/warm cache conditions, record elapsed wall time and p50/p95 with sample counts, task success and reopened failures. Separate policy correctness from the quality of actual completed work. Do not infer actual cost savings, quota multiplier, or quality equivalence from synthetic regressions. Unknown host binding, usage, or charges must remain explicitly unknown.

Only enable a real paid provider decision where a concrete not-yet-executed avoidable operation and applicable evidence support a useful change. A scripted rank-based opportunity, a fixture confidence score, and a declared model name are not evidence of production execution capability or cost. Default to deterministic policy when evidence is incomplete; keep the synthetic regression path separate from host dispatch and runtime authorization.

No live usage, installed-host execution, account quota, or cost savings were measured by this upgrade.

## Policy v3 acceptance
Production admission checks a host-native capability record, exact parent baseline, scope and cost proof IDs, and session counters. Equivalent lower-cost operations need no Reflex call; an explicit independent-quality objective needs verified incremental quality evidence and cost ceiling. Legacy synthetic gold labels are kept for logic regression only and cannot register in the dispatch ledger. Host input receipts must come from actual authorized observations; the local library cannot authenticate remote billing.

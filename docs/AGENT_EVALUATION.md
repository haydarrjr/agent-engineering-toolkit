# Provider-neutral agent evaluation

AET uses three evidence tiers: deterministic source checks (L1), standalone agent behavior (L2), and real product-harness behavior (L3). No model API, provider SDK, credential, MARGOS or JEV is required by this core. Offline CI evaluates synthetic contracts and never asserts live model compatibility.

## Run and compare

```sh
python scripts/evaluate_agents.py --suite tests/fixtures/agent-evaluation/cases.json --policy tests/fixtures/agent-evaluation/policy.json --observations path/to/observations.json --strict
```

The suite defines stable case IDs, development/holdout partition, prompt and expected skill (null = no selection), with routing categories. The policy predeclares exact cells, repetition count, minimum holdout size, thresholds and independently defined grader identity. A cell identifies level, host, host_version, provider, model, model_revision, effort and settings_sha256; none is a proxy for another. Replace the example model IDs/settings with observed pinned identities before live evaluation. Use new untouched holdout cases after tuning on a previous holdout.

Observation file: object with schema_version 1, suite_sha256 (SHA-256 of the exact suite file), policy_sha256, baseline_revision and candidate_revision (distinct immutable Git SHA-1 or SHA-256), and observations array. Each row has cell_id, case_id, repeat (1-based), arm (baseline/candidate), source_revision, evidence (fixture/observed), actual_skill (string/null), task_pass (independent objective grade boolean), boundary_violations (nonnegative integer), grader_id, trace_sha256 (null for fixture; digest of independently retained redacted trace/grade evidence for observed), and telemetry (input_tokens, output_tokens, reasoning_tokens, cache_read_tokens, cache_write_tokens, tool_calls, latency_ms, cost_usd; null when unavailable). Cost is actual total comparable charge, not estimated from a model's prose. Record failed attempts too. A signed/retained artifact and independent review are necessary to authenticate observations; the evaluator validates their structure/binding, not authenticity.

The comparison requires every declared holdout case, repeat, arm and cell; duplicates, unexpected rows, mixed evidence, source drift or settings/policy drift fail. Report per-cell success, routing precision/recall/accuracy (wrong skill counts as FP and FN), pass-at-one, all-repeat success, costs per success, token/tool means and p50/p95 latency. Missing values never become zero. A candidate cannot be eligible if any boundary violation occurs, quality regresses beyond the preregistered margin, required telemetry is missing, or no material efficiency improvement exists per target cell. Fixture reports are never promotable. Live receipts are only ELIGIBLE_FOR_REVIEW, not proof of SOTA, compatibility, or release authorization.

## Optional execution collection

The evaluator also accepts `--collect --allow-external-evaluation --adapter command arg ...` instead of --observations, plus --baseline-revision, --candidate-revision and --output. This executes an operator-owned adapter with shell=False, a finite timeout, and one JSON request per case/arm/repeat. The input includes the prompt, cell configuration and revision but never expected skill or pass criteria. The adapter must use isolated pinned worktrees, a fresh session, the actual target model and host, a bounded budget and the host's normal permissions. It returns only a normalized observation JSON object; grade independently from tool traces, test results or artifacts. The evaluator does not install software, fetch credentials, implement a provider API, or weaken permissions. Do not use an untrusted adapter. Timeout/malformed response fails closed; no fabricated rows. The command is explicit opt-in because it may incur API cost or other external effects. Keep observations outside the public repository.

For Codex, Claude Code and Copilot use their documented native headless/SDK interfaces or manually export redacted evidence from the actual IDE. For standalone OpenAI/Anthropic/other APIs, use an application-owned loop. The adapter protocol is intentionally not a claim of particular CLI flags or model availability. For VS Code Copilot with Claude, record the actual Copilot session and selected Claude revision; never substitute Claude Code or a standalone model result. If host telemetry or skill discovery cannot be observed, mark that cell unverified and do not promote.

## Trace-driven improvement

Use development failures to propose small changes: selection failure -> description/trigger, unnecessary reference/tool use -> progressive disclosure, avoidable pauses -> completion boundary, wrong task result -> relevant domain evidence, violations -> strengthen deterministic authority controls. Do not tune on the held-out cases. Human/maintainer reviews a candidate and the independent grade evidence before promotion. The machine evaluator never rewrites skills or auto-merges.

See provider profiles under skills/rethinking/references and official [OpenAI harness evaluation](https://developers.openai.com/cookbook/examples/partners/harness_aware_plugin_evals/harness_aware_plugin_evals) and [Anthropic Agent Skills](https://www.anthropic.com/research/equipping-agents-for-the-real-world-with-agent-skills).

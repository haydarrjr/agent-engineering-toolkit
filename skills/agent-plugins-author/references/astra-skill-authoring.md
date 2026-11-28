# Provider-neutral skill authoring

Use the [Agent Skills specification](https://agentskills.io/specification) as the portable baseline. OpenAI's [ReThinking guidance](https://developers.openai.com/blog/rethinking-skills-and-prompts-for-gpt-6-astra) and Anthropic's [skill authoring best practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices) independently support concise, discriminating metadata, progressive disclosure, representative evaluations and narrowly scoped knowledge. Select current model guidance only for the target.

Lead with the job and trigger, include negative/competing cases in the eval corpus, and test natural prompts in supported languages. Local character and line budgets are warnings, not the portable standard. Do not turn lexical overlap into routing evidence.

Keep SKILL.md focused on outcome, boundaries and contextual links. Put specialized knowledge into references and reproducible validation into scripts. Preserve necessary permissions and completion boundaries; remove generic or duplicated procedural scaffolding. Avoid provider/model-specific required fields and APIs in portable content. Keep invocation policy in host adapters when supported; descriptive explicit-only intent is not a substitute for host enforcement.

Use deterministic L1 checks, L2 standalone agent evaluation and L3 product-harness tests as appropriate. Compare baseline/candidate on frozen cases and identical settings, track quality, cost, tokens, latency, tool calls and boundary violations, and report unavailable telemetry honestly. Real model/host behavior is not established by lint. See the package evaluation guide when available.

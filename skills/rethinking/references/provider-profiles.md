# Provider and harness profiles

Portable defaults: precise trigger scope, progressive disclosure, outcome-oriented instructions, repository-specific constraints, explicit authority and completion boundaries, and empirical evaluation. Preserve effective instruction precedence and user control. The same provider can behave differently in different harnesses; a model name is not a host capability.

## Select the actual surface

| Surface | Current primary guidance | Scope |
| --- | --- | --- |
| OpenAI models / Codex | [ReThinking](https://developers.openai.com/blog/rethinking-skills-and-prompts-for-gpt-6-astra) | Instruction economy, skill index, scoped rules and autonomy |
| OpenAI Responses API | [Current migration guide](https://developers.openai.com/api/docs/guides/latest-model) | Application-owned prompt placement, reasoning continuity and cache behavior |
| Anthropic models | [Skill authoring](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices), [Agent Skills](https://www.anthropic.com/research/equipping-agents-for-the-real-world-with-agent-skills) | Concision, progressive disclosure, evaluation-first iteration |
| Anthropic Messages API | [Prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching), [Context editing](https://platform.claude.com/docs/en/build-with-claude/context-editing) | Provider-specific prefix, cache reads/writes, supported context operations |
| Claude Code | [Skills](https://code.claude.com/docs/en/skills), [plugin manifest](https://code.claude.com/docs/en/plugins/manifest-reference) | CLAUDE.md, native invocation controls, adapter and permissions |
| GitHub Copilot / VS Code | [Agent plugin reference](https://code.visualstudio.com/docs/agents/reference/agent-plugin-reference), [CLI reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference) | Host discovery, instructions, client extensions, selected model and tools |
| Other providers / hosts | [Agent Skills specification](https://agentskills.io/specification) plus the actual provider and host's official docs | Confirm capabilities and measure; do not assume support |

Read only the profiles that match the task. Record URL, accessed date, scope and verified/unknown status. These are links, not cached claims that future versions conform.

## API-owned vs host-owned

### OpenAI profile checked 2026-12-13

The [migration guide](https://developers.openai.com/api/docs/guides/latest-model) covered GPT-6.3 Astra on this date. Recheck its heading when the target changes. Preserve the existing prompt for the first run. Test one deletion or change at a time. Keep task-specific output, verification and permission constraints. Probe responses to a mistaken premise, a recoverable blocker and an incomplete first attempt. Define progress updates and audience only when the client needs them.

For application-owned Responses or Agents API migration, check incompatible Pro and Ultrafast settings, including saved sessions. Preserve supported effort and tool settings. [Persistent reasoning](https://developers.openai.com/api/docs/guides/persistent-reasoning) excludes fixed effort. Compare it separately from High. Keep cache continuity and request serialization specific to the actual API.

For managed clients, capture actual host build, model revision, effort, [speed mode](https://learn.chatgpt.com/docs/agent-configuration/speed), available tools and permission settings. Verify [instruction precedence](https://learn.chatgpt.com/docs/agent-configuration/agents-md) and [subagent inheritance](https://learn.chatgpt.com/docs/agent-configuration/subagents) for the active client. An Auto selection or a displayed alias cannot establish a pinned runtime identity. If the old model is unavailable, label any substitute as a different comparison.

For a confirmed Anthropic Messages API integration, review stable tools/system/messages prefixes and supported cache_control breakpoints; account separately for cache writes and reads. Check context editing/compaction support, thinking-block continuity, and actual provider usage fields. Do not map OpenAI reasoning or caching fields onto Claude. Preserve stable prefixes unless a measured change is worthwhile.

For Copilot with Claude selected, use Copilot discovery, permissions and context contracts plus the relevant Claude model guidance, not Claude Code configuration. For native Claude Code, audit CLAUDE.md and host settings; for Codex audit AGENTS.md and native metadata. For other hosts discover equivalent effective surfaces. Managed hosts own prompt assembly, caching and compaction; inspect readback if exposed, otherwise mark unknown rather than modifying unsupported settings.

Keep provider and model profiles optional, versioned and scoped. Do not force a model, reasoning tier, proprietary API, provider-specific syntax, global prompt change or hidden tool permission into portable skills.

For Copilot/VS Code instruction discovery use the [custom instructions reference](https://code.visualstudio.com/docs/agents/reference/custom-instructions-reference) (checked 2026-12-13). Copilot combines applicable instructions; Codex builds a working-directory chain; Claude uses native rules and path globs. Distinguish deprecated Local harness controls from the selected current harness. Inspect actual inclusion and activation, not filename alone. For manual skill invocation use the [Agent Skills reference](https://code.visualstudio.com/docs/agents/reference/agent-skills-reference) and [Copilot CLI command reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference); native fields belong in an isolated adapter, not the portable skill source.

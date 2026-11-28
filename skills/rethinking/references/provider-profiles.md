# Provider and harness profiles

Portable defaults: precise trigger scope, progressive disclosure, outcome-oriented instructions, repository-specific constraints, explicit authority and completion boundaries, and empirical evaluation. Preserve effective instruction precedence and user control. The same provider can behave differently in different harnesses; a model name is not a host capability.

## Select the actual surface

| Surface | Current primary guidance | Scope |
| --- | --- | --- |
| OpenAI models / Codex | [ReThinking](https://developers.openai.com/blog/rethinking-skills-and-prompts-for-gpt-6-astra) | Instruction economy, skill index, scoped rules and autonomy |
| OpenAI Responses API | [GPT-6.2 migration](https://developers.openai.com/api/docs/guides/latest-model) | Application-owned prompt placement, reasoning continuity and cache behavior |
| Anthropic models | [Skill authoring](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices), [Agent Skills](https://www.anthropic.com/research/equipping-agents-for-the-real-world-with-agent-skills) | Concision, progressive disclosure, evaluation-first iteration |
| Anthropic Messages API | [Prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching), [Context editing](https://platform.claude.com/docs/en/build-with-claude/context-editing) | Provider-specific prefix, cache reads/writes, supported context operations |
| Claude Code | [Skills](https://code.claude.com/docs/en/skills), [plugin manifest](https://code.claude.com/docs/en/plugins/manifest-reference) | CLAUDE.md, native invocation controls, adapter and permissions |
| GitHub Copilot / VS Code | [Agent plugin reference](https://code.visualstudio.com/docs/agents/reference/agent-plugin-reference), [CLI reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference) | Host discovery, instructions, client extensions, selected model and tools |
| Other providers / hosts | [Agent Skills specification](https://agentskills.io/specification) plus the actual provider and host's official docs | Confirm capabilities and measure; do not assume support |

Read only the profiles that match the task. Record URL, accessed date, scope and verified/unknown status. These are links, not cached claims that future versions conform.

## API-owned vs host-owned

For a confirmed GPT-6.2 Responses API integration, review reusable developer messages at the beginning of input vs request-local instructions; avoid edits that invalidate prior reasoning and cache eligibility. Do not prescribe this serialization to Claude or to managed IDE hosts.

For a confirmed Anthropic Messages API integration, review stable tools/system/messages prefixes and supported cache_control breakpoints; account separately for cache writes and reads. Check context editing/compaction support, thinking-block continuity, and actual provider usage fields. Do not map OpenAI reasoning or caching fields onto Claude. Preserve stable prefixes unless a measured change is worthwhile.

For Copilot with Claude selected, use Copilot discovery, permissions and context contracts plus the relevant Claude model guidance, not Claude Code configuration. For native Claude Code, audit CLAUDE.md and host settings; for Codex audit AGENTS.md and native metadata. For other hosts discover equivalent effective surfaces. Managed hosts own prompt assembly, caching and compaction; inspect readback if exposed, otherwise mark unknown rather than modifying unsupported settings.

Keep provider and model profiles optional, versioned and scoped. Do not force a model, reasoning tier, proprietary API, provider-specific syntax, global prompt change or hidden tool permission into portable skills.

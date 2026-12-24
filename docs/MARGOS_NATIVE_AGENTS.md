# MARGOS native project agent definitions (opt-in)

These templates give each MARGOS role its own explicit model and reasoning
configuration when the local client supports custom agents. They do not change
the Marketplace plugin, add another agent runtime, configure a billing plan, or
establish model availability. Ordinary skills remain provider-neutral.

## Select and materialize

Use the model IDs and effort levels exposed to the **current** client/account.
Choose the smallest sufficient model/effort for each task; use the parent
configuration as the baseline, especially when stronger reasoning could avoid
rework. The names below are placeholders, not supported model recommendations.

```sh
python scripts/materialize_margos_agents.py --host codex --project /path/to/project \
  --binding scout=SCOUT_MODEL_ID@high \
  --binding worker=WORKER_MODEL_ID@medium \
  --binding critic=CRITIC_MODEL_ID@high \
  --binding verifier=VERIFIER_MODEL_ID@high
```

Use `--host claude` to render Claude Code definitions instead. Replace each
placeholder with the appropriate full model ID and effort supported by that
model. Supply all four bindings; they may select the same model. The command
only previews paths and SHA-256 digests unless `--write` is explicitly added.
The target must be a Git project root or worktree, not a home directory.
Existing target files and redirected project config directories are rejected;
an interrupted write may leave a subset of newly created files. Inspect them
before retrying. Review changes before committing project-specific model choices.
Neither global configuration nor existing plugin adapters are modified.

The definitions reuse MARGOS role responsibilities from the repository's
existing Copilot agent files. They are not a new routing engine: continue to
apply Policy, isolation and independent verification before dispatch. A
definition is not permission to delegate, change models, consume more usage,
or authorize external effects.

## Codex local clients

The current [OpenAI custom subagent guide](https://learn.chatgpt.com/docs/agent-configuration/subagents)
documents one TOML file per project agent in `.codex/agents/`. The minimum
fields are `name`, `description` and `developer_instructions`; these templates
also specify `model` and `model_reasoning_effort`.

The native role file wins over the spawn request, the agent defaults and the
parent configuration for model/effort when those fields are set. In the
absence of role-file values, the settings resolve from the spawn request, then
configured agent defaults, then the parent. When an explicit spawn/default
model has no effort override, that model's default can apply. A role file
setting only the model preserves the previously resolved effort, so pairing
both fields avoids an accidental incompatible inherited effort. Agent defaults
do not establish model availability or entitlement.

Codex inherits provider, sandbox, approval, MCP and service-tier settings from
the parent; the templates do not attempt to replace them. Scout and Critic
disable the documented shell and permission-request features in their local
agent files. This reduces capabilities but is not a comprehensive read-only
sandbox. Worker write ownership and Verifier read-only production-code intent
must still be checked against actual host restrictions and the resulting diff.
The ChatGPT web-hosted workflow does not read arbitrary local agent TOML files
through this materializer.

For runtime readback, inspect the child in the host's subagent interface (CLI
`/subagents`, or the corresponding app/IDE activity). When the actual executor
uses Codex app-server, its
[thread protocol](https://github.com/openai/codex/blob/main/codex-rs/app-server-protocol/schema/json/v2/ThreadListResponse.json)
exposes child thread identity, `agentRole` and spawn source linking it to a
parent. Its
[thread-start response](https://github.com/openai/codex/blob/main/codex-rs/app-server-protocol/schema/json/v2/ThreadStartResponse.json)
includes resolved configuration such as model and reasoning effort. These may
be configuration or latest observed thread state, not per-turn inference
telemetry. Use run-bound host evidence when available; otherwise record the
effective model/effort as unverified. Never use private session files as a
fallback for this materializer.

## Claude Code

The [Claude Code custom subagent guide](https://code.claude.com/docs/en/sub-agents)
documents Markdown files under `.claude/agents/` with YAML frontmatter.
The templates use name, description, full model identifier, effort, and a
role-specific built-in tool allowlist. They do not set permission modes,
install hooks, change environment variables or create worktrees.

A full model identifier in the definition is a configuration request, not an
invariant. Claude can supply an invocation model alias which supersedes that
definition; environment force-model settings, an allowlist or a configured
fallback can change which model actually runs. Do not supply an invocation
alias when the role requires its selected exact identifier. A subagent's
definition can set effort, but the invocation effort or global environment can
override it. Extended-thinking configuration is inherited. Available effort
levels vary by model and client. On recent Claude Code releases the `/tasks`
view identifies the displayed model and effort for a running subagent
(documented since v2.1.242).

The [Claude Code hook reference](https://code.claude.com/docs/en/hooks) documents
native Agent tool telemetry: for a completed foreground child the host's
`PostToolUse` event identifies the role in `tool_input.subagent_type`, the
child in `tool_response.agentId`, and the observed model in
`tool_response.resolvedModel` (initial model); optional `modelsUsed` reports
model switches. A background launch's `resolvedModel` identifies the model
at the background transition, not the final run. The foreground `usage` and
`totalTokens` describe the final request, not the whole child run. Use
host-provided subagent token/cost rollups for totals when available. This
materializer does not enroll or receive those events.

## Execution proof and failure handling

For each delegated obligation, the host executor should record the requested
role/model/effort, parent and child IDs, host/version, observed role and
resolved model/effort (and model changes), lifecycle status, and reference to
the exact task and returned evidence. Capture only metadata necessary for the
task, not private prompts or whole transcripts. Keep proposed configuration
separate from observed execution. Unknown or conflicting values stay unknown;
a child claiming a model in its prose is not independent evidence. If an
explicit model constraint cannot be satisfied, stop that delegated obligation
and ask for a permitted alternative. Do not retry with a substitute merely
to mark a receipt complete.

The generator's offline tests validate output format, explicit bindings and
non-overwrite behavior. Actual host loading, per-model entitlement, native
dispatch, restrictions, usage and runtime model selection remain unverified
until the actual executor observes them.

Sources checked 2026-12-24: the official guides and protocol schema linked
above. Host documentation can evolve; validate against the installed version.

## MARGOS dispatch integration
Role files are opt-in configuration only. Before spawning, register the production receipt and exact candidate/authority in one session-bound `DispatchLedger`; use preflight and actual readback for every child. Preserve cumulative reservations and halt on missing binding or cost evidence. If the client cannot support this workflow, keep work direct. No host tool interceptor is installed.

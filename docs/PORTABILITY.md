# Portability

AET targets portable Agent Plugins 1.0 for the canonical plugin surface. The root `plugin.json` and immediate `skills/` children remain portable authority.

The optional local runtime ZIP is an alternate projection of the same revision. Its root 1.1.0 manifest discovers hooks and a local MCP server; neither the Marketplace profile nor the native Claude/Copilot adapters register them. Host-native hook payloads are not interchangeable. See the [audit and evidence matrix](V2_PROFILE_AUDIT.md).

## Codex

`.codex-plugin/plugin.json` is a native adapter, and `.agents/plugins/marketplace.json` is the repository-scoped Codex catalog. MARGOS uses native subagent/model controls only when the effective host exposes them. AET does not install project or global profiles merely to force orchestration.

## GitHub Copilot / VS Code

GitHub Copilot consumes the portable Agent Plugins package plus optional client-specific components under `com.github.copilot/`. AET ships only four bounded MARGOS leaf agents under `com.github.copilot/agents/`, each with host-owned `model: auto` binding and no recursive agent tool.

The Copilot marketplace lives at `.github/plugin/marketplace.json` and keeps strict Agent Plugins 1.0 validation enabled. Portable explicit-only descriptions are not native invocation guarantees. For a native Copilot-format alternative with manual-only flags (documented by [VS Code](https://code.visualstudio.com/docs/agents/reference/agent-skills-reference) and [Copilot CLI](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference)), generate and check a separate package:

```sh
python scripts/materialize_claude_adapter.py --target copilot --output dist/copilot
python scripts/materialize_claude_adapter.py --target copilot --output dist/copilot --check
```

Use the client's supported local-plugin installation flow only when authorized. Do not install it alongside the portable package with the same name; project/personal overrides may take precedence. The portable marketplace is unchanged. Actual manual invocation and negative-routing behavior remain unverified. Leaf agent frontmatter uses a restricted YAML subset (JSON-quoted description, exact scalar and flow-list forms); arbitrary YAML is not accepted by the leaf validator.

## Claude Code and other model providers

Claude models in Copilot use Copilot's client surfaces; do not apply Claude Code settings to VS Code. Native Claude Code can use a generated isolated adapter:

```sh
python scripts/materialize_claude_adapter.py --output dist/claude-code
claude plugin validate dist/claude-code
claude --plugin-dir dist/claude-code
```

Both generators read hash-verified committed sources. For an exported release verify SHA256SUMS first, then pass --source-manifest SOURCE-MANIFEST.json. Generation is source-only and does not install or run a client. The generated native skill roots enforce explicit-only invocation via Claude's documented field, without changing portable sources. Other hosts can consume the portable skills where supported. Determine effective model and tool permissions from actual host readback, not from provider name. See [evaluation](AGENT_EVALUATION.md) and [upstream](AGENT_PLUGIN_UPSTREAM.md).

## Evidence boundary

Compatibility claims are bounded:

- source structure and marketplace syntax can be validated locally;
- client-specific adapter structure can be validated locally;
- a real host installation requires host evidence;
- a delegated child run requires runtime evidence;
- the exact model selected by a host `auto` policy requires runtime readback.

The project avoids absolute developer paths, credentials, machine-local state, hidden dependency installation, implicit remote MCP connections, and background orchestration daemons.

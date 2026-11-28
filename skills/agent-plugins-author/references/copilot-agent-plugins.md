# GitHub Copilot and VS Code

Use the [VS Code reference](https://code.visualstudio.com/docs/agents/reference/agent-plugin-reference) and [Copilot CLI reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference) separately. As observed 2026-11-28, VS Code documents Agent Plugins 1.0; Copilot CLI recognizes 1.0.0 and 1.1.0. The 1.1.0 upstream remains a working draft; support in CLI is not universal production adoption.

Keep the portable root manifest at 1.0.0, skills/ and optional MCP canonical; client-specific agents/hooks/rules belong under com.github.copilot and its extension namespace. Keep .github/plugin/marketplace.json strict. Never add placeholder client components or model pins merely for compatibility. Existing bounded MARGOS agents use host-owned auto selection.

For Copilot with Anthropic Claude, OpenAI, or another supported model, test the actual model and harness combination. Do not apply Claude Code's native manifest or API caching settings to VS Code. Source/marketplace validation, installation, enablement, skill discovery, explicit invocation enforcement, model readback and task execution are distinct. If a host does not expose invocation enforcement, record that boundary and retain descriptive explicit-only guidance; do not infer it from agents/openai.yaml.

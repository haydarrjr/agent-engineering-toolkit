# Agent Plugins upstream and host compatibility

The marketplace profile stays on Agent Plugins **1.0.0**. The opt-in portable runtime profile uses **1.1.0**. The standard and a specific host's supported versions are separate facts.

The 2026-12-24 live upstream observation verified `agentplugins/agent-plugins-spec` commit
[`3d00b03add3144cf21697ece5b233cb2af41d886`](https://github.com/agentplugins/agent-plugins-spec/tree/3d00b03add3144cf21697ece5b233cb2af41d886), tree `d72ee1c7961a12b5381d65b155a3299c86b21cf5`. Both 1.0.0 and 1.1.0 are published. The adopted 1.0.0 specification and schema blobs have not changed; the 1.1.0 specification changed from working draft to published, while its plugin, MCP and hooks schema blobs match the December 13 observation. The exact identities are checked in `provenance/agent-plugins-upstream.json`; vendored schema copies in `provenance/schemas` allow reproducible offline validation.

- [OpenAI plugin submission requirements](https://developers.openai.com/plugins/deploy/submission) document the 1.0.0 manifest schema. Publication of 1.1.0 upstream is not evidence of ChatGPT Marketplace support.
- [VS Code plugin reference](https://code.visualstudio.com/docs/agents/reference/agent-plugin-reference) and [Copilot CLI plugin reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference) document host-specific packaging contracts. Do not infer identical component enforcement across hosts.
- The opt-in portable profile's hooks and MCP must not become automatically discovered root components in the marketplace profile. Check host support before enabling the portable profile; JSON schema checks are not proof of native runtime enforcement.

```sh
python scripts/refresh_agent_plugins.py
python scripts/refresh_agent_plugins.py --online
python scripts/refresh_agent_plugins.py --profile-probe . --profile-version 1.0.0 --schema-dir provenance/schemas/1.0.0
python scripts/refresh_agent_plugins.py --profile-probe /path/to/extracted/runtime-plugin --profile-version 1.1.0 --schema-dir provenance/schemas/1.1.0
```

Offline observation reports recorded facts only. Online observation explicitly retrieves allowlisted GitHub public API sources, binds commit/tree/blob identities, and compares all recorded published normative blobs, reporting newly published versions, changes or withdrawn status. It never automatically updates the lock or adopts a revision. The JSON-only profile probe requires the optional `jsonschema` validator and either pinned local schemas or explicit online mode; it verifies schema blob identity and package manifest plus any applicable MCP/hooks JSON, and never executes components. `--draft-probe` remains an alias for the now-published isolated 1.1 profile. All reported gates are schema-only evidence: verify native installation and behavior separately.

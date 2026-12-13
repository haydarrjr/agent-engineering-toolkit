# Agent Plugins upstream and host compatibility

Production remains Agent Plugins 1.0.0. The exact upstream lock in provenance/agent-plugins-upstream.json separates the adopted published spec/schema blobs from observed main and the 1.1.0 working draft. The 2026-12-13 observation at a22c4937fb463d79e4a9d361580aa56d2116a631 found no changes in the adopted published 1.0.0 normative blobs. The 1.1.0 working draft's plugin, MCP, hooks and specification blobs changed since the 2026-11-28 snapshot. The latest observed draft includes hook input-rewrite clarifications; it remains observation-only. Copilot CLI recognizes the draft schema; VS Code documents 1.0.0. Neither implies general host conformance.

```sh
python scripts/refresh_agent_plugins.py
python scripts/refresh_agent_plugins.py --online
python scripts/refresh_agent_plugins.py --draft-probe /path/to/isolated/plugin
```

Offline reports recorded observation only. Online explicitly retrieves allowlisted GitHub public API sources, binds commits/trees/blobs, compares published blobs and reports observed draft status; it never updates the lock. The draft probe is JSON-only, uses the recorded observed commit and an operator-supplied optional jsonschema installation, verifies schema blob identity, checks manifest and optional MCP/hooks JSON and never runs any component. It requires online access or a directory of exact pinned schema files (--schema-dir); does not prove semantic/host conformance. Keep draft artifacts outside production package; no silent adoption. See official [specification](https://github.com/agentplugins/agent-plugins-spec), [VS Code](https://code.visualstudio.com/docs/agents/reference/agent-plugin-reference) and [Copilot CLI](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference).

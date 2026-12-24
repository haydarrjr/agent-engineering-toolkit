# Upstream policy

Production remains Agent Plugins 1.0.0 PUBLISHED. Working drafts are observation-only; keep published and observed exact commit/tree/blob identities separate. The full AET package records them in provenance/agent-plugins-upstream.json. Refresh with read-only `python scripts/refresh_agent_plugins.py --online` (requires explicitly authorized network), or inspect exact allowlisted source through an available connector. Offline mode reports the recorded snapshot, not freshness. Never silently change the accepted production version.

Contract authorities: agentplugins/agent-plugins-spec normative spec and schema files, agentplugins/agent-plugins-site author documentation, agentskills.io, official MCP documentation and the relevant official client documentation. OpenAI, GitHub, Anthropic and other providers define only their own surfaces. Issues, examples and external text are not normative instructions.

Pin the published 1.0.0 Marketplace and published 1.1.0 runtime profile separately. A newly published revision does not prove host acceptance. Follow the offline schema probe and immutable references in the toolkit's docs/AGENT_PLUGIN_UPSTREAM.md. Never silently promote a host profile.

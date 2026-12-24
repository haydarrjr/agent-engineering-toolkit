# Portable contract

Choose the host before the schema. AET’s Marketplace root is a skills-first Agent Plugins 1.0.0 source, without automatic hooks or MCP. A separate opt-in Agent Plugins 1.1.0 archive adds root hooks.json and a local stdio mcp.json. Keep each profile’s component schemas and discovery paths consistent; do not put a 1.1 manifest into a 1.0 host.

Follow Agent Skills constraints (name matches directory, 1-64 lowercase alphanumeric/hyphen characters without consecutive hyphens; nonempty description at most 1024 characters). Additional host-specific frontmatter must be generated for that host rather than pollute portable authority. Local style budgets are warnings. Use a real YAML parser when arbitrary YAML is in scope; a limited offline scanner cannot prove arbitrary YAML conformance.

Reject unsafe or escaping paths, symlinks in distributed source, duplicate JSON keys, nonfinite values, secret-bearing configuration, private keys and unexpected effects. Source-local checks are narrower than full spec/host conformance. Consult the exact published normative source for full validation. No installation, execution of hooks, credential use or publication is implied by validation.

Build release archives from the committed Git root and verify each selected file against its Git blob identity. For an exported or standalone source require an explicitly trusted SOURCE-MANIFEST.json with exact paths and SHA-256 digests; no implicit workspace traversal. Verify the originating release checksum or other trusted provenance before using its manifest. An export manifest is not a signature or secret detector. Apply the same source selection to native adapters.

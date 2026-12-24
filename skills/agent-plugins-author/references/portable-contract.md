# Portable contract

AET 2.0 uses Agent Plugins 1.1.0: a root hooks.json may carry placeholders only in args, never in command. Earlier packages used the published 1.0.0 root plugin.json and immediate skills/<name>/SKILL.md directories. The schema is closed; keep native fields, hooks and client configuration out of portable metadata. Optional portable MCP belongs in root mcp.json when intentionally included and must match the manifest schema version.

Follow Agent Skills constraints (name matches directory, 1-64 lowercase alphanumeric/hyphen characters without consecutive hyphens; nonempty description at most 1024 characters). Additional host-specific frontmatter must be generated for that host rather than pollute portable authority. Local style budgets are warnings. Use a real YAML parser when arbitrary YAML is in scope; a limited offline scanner cannot prove arbitrary YAML conformance.

Reject unsafe or escaping paths, symlinks in distributed source, duplicate JSON keys, nonfinite values, secret-bearing configuration, private keys and unexpected effects. Source-local checks are narrower than full spec/host conformance. Consult the exact published normative source for full validation. No installation, execution of hooks, credential use or publication is implied by validation.

Build release archives from the committed Git root and verify each selected file against its Git blob identity. For an exported or standalone source require an explicitly trusted SOURCE-MANIFEST.json with exact paths and SHA-256 digests; no implicit workspace traversal. Verify the originating release checksum or other trusted provenance before using its manifest. An export manifest is not a signature or secret detector. Apply the same source selection to native adapters.

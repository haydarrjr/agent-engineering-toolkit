# Architecture

## Authority

The root `plugin.json` and `skills/` tree are the portable source of truth. Distribution surfaces translate that authority for hosts; they do not own behavior.

## Skill ownership

- Software Craft: cross-language engineering owner.
- Python Engineering Harness: Python-specific owner; narrower than Software Craft.
- MARGOS: explicit coordination and effect-boundary advisor.
- ReThinking: explicit provider-neutral instruction audit/repair and evaluation workflow.
- Agent Plugins Author: explicit plugin authoring/portability workflow.
- Repo Sculptor: explicit simplification coordinator; yields a reviewable plan rather than implicit deletion.

The Marketplace profile is skills-first (Agent Plugins 1.0.0). A separate 1.1.0 archive includes native hooks and an optional local Skills MCP endpoint; see [the host acceptance matrix](V2_PROFILE_AUDIT.md).

Only one engineering skill should normally own an implementation task. Explicit skills may advise a distinct requested concern but should not silently become background ceremony.

## Failure model

Source-local validators fail closed on malformed manifests, missing skill metadata, activation-policy drift, proprietary markers, unsafe repository artifacts, or version mismatch. They do not claim external installation or runtime success.

## Dependencies

Core validation uses the Python standard library. The toolkit should not need network access merely to validate its own source tree. Tasks that claim conformance to current external guidance must fetch and cite the current source at execution time.

The optional evaluation core consumes normalized evidence without provider SDKs. Native adapters are generated from portable sources; provider-specific rules are scoped references. L1 checks, L2 standalone behavior and L3 target-harness evidence are distinct. No runtime dependency on MARGOS or JEV is added.

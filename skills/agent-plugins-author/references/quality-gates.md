# Quality gates

Select applicable gates, not a mandatory itinerary.

| Gate | Evidence |
| --- | --- |
| G0 provenance | Adopted published source identity, separately observed upstream; current provider/host docs |
| G1 portable contract | JSON manifest, schema version, contained paths, skill frontmatter, MCP only when in scope |
| G2 security | No secrets, unsafe filenames, escaping links, unwanted permission grants or external effects |
| G3 skill design | Entry point, name, references, scope, context budget; warnings are not behavioral proof |
| G4 routing | Positive, negative, ambiguous and competing multilingual prompts; actual model traces for semantic claims |
| G5 progressive disclosure | Conditional references, no redundant always-loaded material |
| G6 Codex | Native manifest and marketplace reconciliation |
| G7 Copilot | Portable 1.0 plus client namespace, strict marketplace, host-specific version compatibility |
| G8 Claude Code / other clients | Isolated generated native adapter when targeted; explicit-only controls where supported |
| G9 MCP/hooks | Validate the intended version and client support; draft hooks remain isolated, never execute during probe |
| G10 L1 checks | Source-local tests, deterministic package, parity |
| G11 L2 behavior | Standalone loop with pinned actual provider/model and independent outcome grading |
| G12 L3 behavior | Actual installation, discovery, selected model, permissions and task traces in the target harness |
| G13 promotion | Paired holdout runs, no quality/safety regression, measured efficiency, explicit review |

Use PASS, FAIL, UNVERIFIED or NOT_RUN per gate. Source success never upgrades a missing live gate. A fixture is synthetic. Evaluate all declared target cells independently, including Claude inside Copilot separately from native Claude Code. Preserve version, provider, harness, configuration, corpus and grader identities. Unknown token or cost telemetry stays null. Never require API keys for source CI; paid/live behavior needs explicit authority.

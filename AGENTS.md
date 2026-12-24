# Repository instructions

Marketplace root: skills-first Agent Plugins 1.0.0. The separate 1.1.0 runtime profile is opt-in; never publish its manifest to the Marketplace root. `plugin.json` and `skills/` are canonical portable sources.

## Verification

- `python scripts/validate_repository.py`
- `python scripts/validate_margos_host_adapters.py` when MARGOS is affected
- `python -m unittest discover -s tests -p "test_*.py"`
- `python scripts/test_skill_routing.py` when skill descriptions change

While editing run only the affected module's test; run the full set once before completion.

## Skill routing

- Use the narrowest matching skill; do not load all skills for ordinary work.
- `software-craft` owns cross-language repository engineering when no narrower owner applies.
- `python-engineering-harness` owns Python repository work.
- `margos`, `rethinking`, `agent-plugins-author` and `repo-sculptor` are explicit-only.

## Read when relevant

| When changing | Read |
| --- | --- |
| TypeSafe/Jev questions, projections, calibration, migration or benchmarks | use the optional official `typesafe-ai` design skill when installed, read the current targeted TypeSafe docs, record exact skill/doc provenance. It is design guidance only, never a MARGOS runtime dependency or authority source |
| Client adapters, marketplaces | Codex metadata stays in `.codex-plugin/`, Copilot agents in `com.github.copilot/`, catalogs at their documented paths; `docs/PORTABILITY.md` |
| MARGOS | keep the root model/provider agnostic; host-specific behavior goes in MARGOS references or client adapters; `docs/MARGOS_ARCHITECTURE.md` |
| Hooks, MCP, validators | `scripts/aet_core.py` is the single validation core; hook placeholders only in `args`; hooks use the standard library only |

## Safe Autonomy

Run local, non-production tests, linters and AST analysis, and repair failures, without asking. Safe source-local edits, tests and repairs may proceed together.

## Stop / Escalation Boundary

Stop and ask, with evidence, before destructive git or data operations, public API contract breaks, conflicting requirements, and any external, credentialed, publication or production effect.

## Constraints

- Keep portable skills model/provider agnostic; provider-specific guidance belongs in scoped references or generated adapters. Do not claim live cross-provider compatibility from fixtures.
- Preserve Apache-2.0 licensing, provenance records and the public/private boundary.
- Do not add credentials, tokens, private prompts, private tool output, private deployment topology or user-specific environment paths.
- Source validation does not prove installation, publication, host discovery, exact automatic model selection or live behavior.
- Only when promoting the Issue #18 live JEV benchmark: use only `TYPESAFE_API_KEY` from the environment, record `NOT_RUN` when unavailable, and do not merge on a missing live benchmark.

## Definition of done

Requested behavior works, affected checks pass, and unresolved risks are reported.

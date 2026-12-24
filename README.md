# Agent Engineering Toolkit

[![CI](https://github.com/haydarrjr/agent-engineering-toolkit/actions/workflows/ci.yml/badge.svg)](https://github.com/haydarrjr/agent-engineering-toolkit/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)

**Agent Engineering Toolkit (AET)** is an open-source, skills-first engineering plugin for agent-assisted software development. It combines focused repository engineering, a Python-specific engineering harness, explicit host-native MARGOS orchestration, provider-neutral, evidence-driven repository instruction audits, and Agent Plugins authoring/validation in one portable package.

AET is intentionally small at activation time: the host sees six skills and loads detailed references, client adapters, or scripts only when the task needs them.

> AET is an independent open-source project. It is not an OpenAI or GitHub product and is not endorsed by either company.

## Choose the right package

**ChatGPT Marketplace / Codex:** use this repository’s default branch or the `agent-engineering-toolkit-2.0.2.zip` asset. It uses the [OpenAI submission schema](https://developers.openai.com/plugins/deploy/submission) (1.0.0); its six skills do not need an MCP server. A new GitHub release is not proof that a previously installed plugin has updated.

**Opt-in local runtime:** only for hosts that implement [Agent Plugins 1.1.0](https://agent-plugins.org/specification) hooks and local stdio. Choose `aet-runtime-1.1-2.0.2.zip` instead; never install both profiles with the same identity into one host. The beta MCP Skills extension also requires a compatible MCP client. See [release evidence and remaining boundaries](docs/V2_PROFILE_AUDIT.md).

## Why this project exists

Modern coding agents can read repository instructions, skills, manifests, and tool configuration, but more context is not automatically better. AET gives maintainers reusable, reviewable engineering workflows while keeping task ownership, model-routing evidence, and external-effect boundaries explicit.

The project is designed for real maintainer work: implementation, debugging, test repair, PR review, instruction audits, plugin packaging, compatibility checks, release validation, and OSS maintenance automation.

## Skills

| Skill | Activation | Purpose |
| --- | --- | --- |
| `software-craft` | implicit | Cross-language repository engineering when no narrower owner applies |
| `python-engineering-harness` | implicit | Python implementation, debugging, tests, packaging, and architecture |
| `margos` | explicit only | Host-native subagent orchestration, compute-tier routing, ownership, and runtime/effect boundaries |
| `rethinking` | explicit only | Audit and repair repository instruction surfaces against applicable provider and host guidance |
| `agent-plugins-author` | explicit only | Author, audit, port, validate, package, and reconcile portable Agent Plugins |
| `repo-sculptor` | explicit only | Coordinate an evidence-based repository simplification review and scoped changes |

Explicit-only skills do not activate merely because a repository contains agent configuration.

## MARGOS adaptive orchestration

MARGOS keeps the root session as integration owner without forcing every subtask onto the root model.

```text
root / parent session
        |
        v
      MARGOS
        |
        +-- ECONOMY_READ
        |     bounded mapping, research, mechanical review
        |
        +-- BALANCED_EXEC
        |     ordinary implementation and debugging
        |
        +-- FRONTIER_REASONING
        |     contradictions, failed verification, high-impact synthesis
        |
        +-- INDEPENDENT_CRITIC
              fresh-context falsification
```

MARGOS 1.4 defaults to **direct, cost-first execution**. Native child dispatch requires a proven incremental end-to-end benefit, exact host model/effort binding and cumulative budget; no cheaper model/cost readback means the gate stays direct. Optional explicit speed/quality objectives require separate evidence and a ceiling. Codex and Claude Code role files are opt-in; see [native agent configuration](docs/MARGOS_NATIVE_AGENTS.md) and [usage evidence](docs/MARGOS_USAGE_EVIDENCE.md). No actual quota saving is claimed from offline fixtures.

Routing is evidence-driven. Prompt length, file count, or the words "research" and "review" are not escalation signals by themselves. An explicit user model/provider constraint remains authoritative. If a host cannot prove child/model-routing capability, MARGOS falls back to direct execution rather than claiming a model switch occurred.

MARGOS vNext separates deterministic Policy, optional typed Reflex judgment, and host-native Execution. MARGOS 1.2 adds probability-aware semantic escalation, explicit JEV state-path questions, pinned-model calibration bindings, privacy-bounded semantic context capsules, and a redacted Codex trace benchmark. Its Context Governor also builds bounded evidence-sufficient child bundles, preserves content-addressed rehydration, and evaluates full-vs-compacted context with frozen counterfactual fixtures. The Reflex shape is explicitly inspired by TypeSafe AI's Jev/System One typed-decision approach, but Jev is optional and experimental: AET does not implement TypeSafe's proprietary model/training stack, does not require a TypeSafe key, and does not treat provider confidence as execution authority. Root transcript compaction is not a portable dependency.

## Quick examples

```text
Fix the failing parser tests and preserve the public API.
```

Routes to the Python harness when the repository is Python.

```text
Use $margos to map this repository with a low-cost read-only child, then escalate only if verification exposes a hard contradiction.
```

```text
Use $rethinking to audit this repository's AGENTS.md and skills against applicable provider and host guidance.
```

```text
Use $agent-plugins-author to turn this repository into a portable Agent Plugins 1.0 package and validate the Codex and Copilot marketplace surfaces.
```

## Portable plugin layout

```text
agent-engineering-toolkit/
├── plugin.json
├── skills/
│   ├── software-craft/
│   ├── python-engineering-harness/
│   ├── margos/
│   ├── rethinking/
│   └── agent-plugins-author/
├── com.github.copilot/
│   └── agents/
│       ├── margos-scout.agent.md
│       ├── margos-worker.agent.md
│       ├── margos-verifier.agent.md
│       └── margos-critic.agent.md
├── .codex-plugin/plugin.json
├── .agents/plugins/marketplace.json
└── .github/plugin/marketplace.json
```

The root `plugin.json` and `skills/` directory are portable authority. Copilot custom agents and Codex/native metadata are client adapters, not a second source of portable policy. AET does not require an MCP server or background orchestration daemon.

## Install / use

### GitHub Copilot CLI

GitHub documents Agent Plugins 1.0 and repository-hosted marketplaces. Register the marketplace and install the plugin:

```bash
copilot plugin marketplace add haydarrjr/agent-engineering-toolkit
copilot plugin install agent-engineering-toolkit@agent-engineering-toolkit
```

The Copilot adapter exposes hidden `margos-*` leaf agents with `model: auto`; the host/account decides the exact available provider/model. The strict portable marketplace does not guarantee manual-only skill activation. For the isolated native Copilot adapter, see [portability](docs/PORTABILITY.md).

### ChatGPT / Codex-compatible hosts

Use the repository as an Agent Plugins source or marketplace in a compatible host. Codex-specific MARGOS guidance uses native subagents and host-reported child model/reasoning controls when available. Installation, discovery, authentication, child execution, and exact model selection remain separate runtime evidence from source validation.

#### Check an installed copy

AET 2.0.2 includes a read-only check for all six skill entry points, their invocation prompts and their activation policies. From a trusted AET checkout or extracted release, run the following commands with your own paths.

~~~bash
python scripts/validate_installation.py /path/to/installed-aet --expected-version 2.0.2
python scripts/validate_installation.py /path/to/installed-aet --reference /path/to/verified-release
~~~

The second command also checks the two manifests and every shipped skill file against an independently checksum-verified release of the same version. Only the observed Codex keyword mirror and trailing slash normalization are allowed. Python bytecode caches are excluded. Neither command invokes a model or tests the host UI.

Use the installation check for Marketplace copies. The repository test suite, package builder and native adapter generators require the original Git checkout or a verified release with its source manifest. A cache may lack that manifest and contain host-normalized metadata. Do not reconstruct a trusted manifest from the cache.

## Local validation

AET has no required third-party Python dependency for source validation.

```bash
python scripts/validate_repository.py
python scripts/validate_margos_host_adapters.py
python scripts/validate_margos_context.py
python scripts/validate_margos_handoff.py
python scripts/validate_margos_evaluation.py
python -m unittest discover -s tests -p 'test_*.py' -v
python scripts/benchmark_margos_routing.py --mode fixture --strict
python scripts/benchmark_margos_context.py --mode policy --strict
python scripts/benchmark_margos_context.py --mode fixture --strict
python scripts/benchmark_margos_trace.py --strict
python skills/python-engineering-harness/scripts/self_test.py
python skills/rethinking/scripts/audit_repository.py --root . --format text
python skills/agent-plugins-author/scripts/validate_agent_plugin.py .
python skills/agent-plugins-author/scripts/validate_skill_design.py .
python skills/agent-plugins-author/scripts/render_marketplace.py . --check
python skills/agent-plugins-author/scripts/render_copilot_marketplace.py . --check
python scripts/build_release.py --check-reproducible
```

## Open-source lineage

This repository starts a clean OSS lineage. It does **not** publish the private Git history of its source projects. Selected maintainer-owned concepts were transformed from `engineering-agent-toolkit`, while Agent Plugins authoring material was adapted from the MIT-licensed `agent-plugins-author` repository. Exact immutable source commits and treatment are recorded in [`provenance/imports.json`](provenance/imports.json).

Official OpenAI and GitHub documentation is referenced, not vendored as project-authored content.

## Maintainer model

Önder Türkan (`@haydarrjr`) is the founding primary maintainer. See [GOVERNANCE.md](GOVERNANCE.md), [MAINTAINERS.md](MAINTAINERS.md), and [CONTRIBUTING.md](CONTRIBUTING.md).

For the public maintenance roadmap and evidence model, see [docs/MAINTAINER_WORKFLOWS.md](docs/MAINTAINER_WORKFLOWS.md) and [docs/ROADMAP.md](docs/ROADMAP.md).

## License

Apache License 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).

## Provider-neutral evaluation and Claude Code

AET 1.6.1 adds durable evaluation checkpoints, absolute quality floors, verified-snapshot packaging and an optional native Copilot adapter. AET 1.6 separates same-source model comparisons from same-model instruction changes and keeps Agent Plugins 1.0 as the portable contract. ReThinking and Agent Plugins Author support distinct OpenAI, Anthropic, Copilot/VS Code and other host profiles. Claude models in Copilot and native Claude Code are separate evaluation cells. See [agent evaluation](docs/AGENT_EVALUATION.md), [upstream policy](docs/AGENT_PLUGIN_UPSTREAM.md) and [portability](docs/PORTABILITY.md). Source CI does not claim live model compatibility.

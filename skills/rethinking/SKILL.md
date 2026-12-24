---
name: rethinking
description: "Audit, prune and auto-tailor AGENTS.md, CLAUDE.md, prompt packs and local skill triggers into conditional context maps with explicit autonomy and completion boundaries. Use only when explicitly requested to optimize agent instructions. Do not use for application source refactoring or plugin manifest authoring (use agent-plugins-author)."
---

# ReThinking

Run only on an explicit request. Own instruction optimization, not unrelated engineering or plugin distribution.

Identify the requested hosts, providers, model/effort settings and instruction surfaces. Read the applicable current primary guidance in [provider profiles](references/provider-profiles.md); do not apply one vendor's API mechanics to another host. If a needed source is unavailable, qualify that claim as UNVERIFIED.

Inventory tracked root and scoped instructions, SKILL.md, linked references, host metadata, manifests, routing, tests and actual context/discovery behavior. Classify material guidance as KEEP, NARROW, RELOCATE, REMOVE or UNVERIFIED. Preserve architecture, unusual commands, evidence requirements and real security/authority boundaries. Remove duplicated or generic scaffolding, not institutional knowledge.

For instruction changes compare one coherent edit on the same tasks, model and harness. For a model migration freeze source and settings first. Separate quality, authority and efficiency. Use the least expensive relevant evidence tier in [evaluation](references/evaluation.md); do not mistake shorter text, lexical matches or fixture success for improved runtime behavior. Predeclare absolute quality floors and use held-out cases for promotion, not tuning. Preserve incomplete evaluation receipts; never retry an unresolved external effect automatically. Missing runtime evidence stays UNVERIFIED. Do not add provider dependencies or a mandatory MARGOS/JEV loop.

For implementation requests finish the authorized changes, affected checks, correction of failures and reconciliation. For audit-only requests do not edit. Installation, publication, destructive operations and paid/live evaluation require separate authorization. Report classifications, changed scope, preserved boundaries, source provenance, measured before/after results and missing evidence.

Optional read-only inventory: `python skills/rethinking/scripts/audit_repository.py --root <repository> --scope <relative-workdir>`. See [audit checklist](references/audit-checklist.md) for detailed evidence.

## Tailoring modes

`python skills/rethinking/scripts/audit_repository.py --root <repo> --emit-plan` stages a read-only analysis at `.aet-tailoring/PLAN.json`. `--tailor` compiles a nonactivated proposal under `.aet-tailoring/` with original source snapshots, conditional guides, on-demand candidate procedures and a source-bound review map. Neither command changes effective instructions or registered skills. Review mandatory commands, host-specific authority and conflicts before manually applying changes; never automatically weaken an existing policy. It refuses to replace a differing proposal. Budget targets are advisory (token count is unverified); no instruction is silently truncated. See [loading tiers](references/loading-tiers.md).

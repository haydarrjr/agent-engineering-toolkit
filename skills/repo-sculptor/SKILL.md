---
name: repo-sculptor
description: "Run an end-to-end repository optimization pipeline that audits structure, reviews dead-code and unused-dependency candidates, simplifies redundant Python abstractions, auto-tailors AGENTS.md and skill routing, and emits REPO_HEALTH_RECEIPT.json. Invoke explicitly via $repo-sculptor for full-project cleanup."
---

# Repo Sculptor

Explicit-only orchestrator. It guides six phases using read-only deterministic inventories and a reviewed implementation; it is not an automatic code-deletion pipeline. Stop and report if the working tree is dirty and the user has not approved a work branch.

1. **Safety and map (margos).** `git status --porcelain`; then `python skills/margos/scripts/ast_prescout.py --root .`. Record a Sense-Before-Act receipt ([schema](../margos/references/sense-before-act-schema.json)).
2. **Structure (software-craft).** Find stray one-off scripts, orphan configs and duplicate tool settings (for example overlapping flake8, setup.cfg and pyproject rules). Announce intent and show a move table before any move; consolidate only settings whose owning tools actually support the chosen configuration.
3. **Python minimization (python-engineering-harness).** `python skills/python-engineering-harness/scripts/py_minimize_audit.py --root . --run-external --format json`. Review evidence and public/dynamic callers first; apply confirmed changes in waves: unused imports and dead comments, unreachable symbols, single-method classes and pass-through wrappers, unused dependencies, then version-gated lazy imports. Run affected tests after each wave and isolate only the wave’s changes when correcting failures.
4. **Instruction tailoring (rethinking).** `python skills/rethinking/scripts/audit_repository.py --root . --tailor`. Review the nonactivated proposal and original source snapshots. Apply approved changes; do not shorten mandatory policy to meet the line target.
5. **Plugin and routing compliance (agent-plugins-author).** If the repository is a plugin or has `.agents/skills`, invoke the installed toolkit validator on the target repository, and run its own routing evaluation when available. The toolkit’s lexical regression fixture is specific to AET, not a general semantic router.
6. **Verification and receipt.** Run the full test and type-check suite. Write `REPO_HEALTH_RECEIPT.json` following [the receipt schema](references/repo-health-receipt.schema.json) with measured before and after metrics (omit claims if evidence is missing) and `verification_governor.mandatory_by_policy` set to true.

Do not claim a metric or command that was not observed. Destructive git operations and external effects stay separately authorized.

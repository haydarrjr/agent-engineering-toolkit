---
name: repo-sculptor
description: "Run an end-to-end repository optimization pipeline that audits structure, prunes dead code and unused dependencies, flattens bloated Python abstractions, auto-tailors AGENTS.md and skill routing, and emits REPO_HEALTH_RECEIPT.json. Invoke explicitly via $repo-sculptor for full-project cleanup."
---

# Repo Sculptor

Explicit-only orchestrator. It chains the deterministic scripts of the other skills in six fixed phases. Stop and report if the working tree is dirty and the user has not approved a work branch.

1. **Safety and map (margos).** `git status --porcelain`; then `python skills/margos/scripts/ast_prescout.py --root .`. Record a Sense-Before-Act receipt ([schema](../margos/references/sense-before-act-schema.json)).
2. **Structure (software-craft).** Find stray one-off scripts, orphan configs and duplicate tool settings (for example overlapping flake8, setup.cfg and pyproject rules). Announce intent and show a move table before any move; make `pyproject.toml` the single source of truth.
3. **Python minimization (python-engineering-harness).** `python skills/python-engineering-harness/scripts/py_minimize_audit.py --root . --run-external --format json`. Apply in waves: unused imports and dead comments, unreachable symbols, single-method classes and pass-through wrappers, unused dependencies, then version-gated lazy imports. Run tests after each wave and revert a failing wave.
4. **Instruction tailoring (rethinking).** `python skills/rethinking/scripts/audit_repository.py --root . --tailor`. Root `AGENTS.md` stays at most 100 lines; details move to `docs/agents/`.
5. **Plugin and routing compliance (agent-plugins-author).** If the repository is a plugin or has `.agents/skills`, run `python scripts/aet_core.py validate-skill-design .` and `python scripts/test_skill_routing.py`.
6. **Verification and receipt.** Run the full test and type-check suite. Write `REPO_HEALTH_RECEIPT.json` following [the receipt schema](references/repo-health-receipt.schema.json) with before and after metrics and `verification_governor.mandatory_by_policy` set to true.

Do not claim a metric or command that was not observed. Destructive git operations and external effects stay separately authorized.

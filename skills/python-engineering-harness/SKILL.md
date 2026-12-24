---
name: python-engineering-harness
description: "Implement, verify, type-check and minimize Python code with stdlib AST pruning, uv, ruff, ty, vulture and deptry. Use when creating, refactoring, testing or shrinking .py modules or pyproject.toml. Do not use for non-Python repositories (use software-craft) or AGENTS.md and skill audits (use rethinking)."
---

# Python Engineering Harness

Own Python repository work with project-native tools and evidence. Choose the smallest workflow that fits the request; the references below are routing hints, not a mandatory sequence.

## Choose context when needed

- Use [tooling](references/tooling.md) when the environment, formatter, linter, or test command is not obvious.
- Use [debugging](references/debugging.md) for a reproducible failure or wrong result.
- Use [architecture](references/architecture.md) for ownership, public API, or module-boundary decisions.
- Use [testing](references/testing.md) for regression design or test strategy.
- Use [review](references/review.md) for an existing change.
- Use [quality gates](references/quality-gates.md) only when verification depth is unclear.

Optional indexing or localization helpers are diagnostics. Use them for a named uncertainty, not as mandatory ceremony. Do not install dependencies merely to activate this skill.

## Ownership and completion

Preserve supported Python versions, dependency policy, public contracts, and local conventions. Safe local tests and fixes may continue without a confirmation pause. Production, destructive, credentialed, irreversible, or external actions remain separately authorized.

Finish with the requested Python behavior, relevant evidence, and unresolved risks. A failed affected check means the work is not complete.

## Minimization

For requests to shrink or clean a Python codebase, run `python skills/python-engineering-harness/scripts/py_minimize_audit.py --root . --format json` (add `--run-external` when ruff, vulture, deptry or ty are available). Follow [minimization patterns](references/minimization-patterns.md): prune first, then flatten, verify after every wave. Never use cryptic names or nested comprehensions to save lines. Use PEP 810 `lazy import` only when `requires-python` is 3.15 or newer.

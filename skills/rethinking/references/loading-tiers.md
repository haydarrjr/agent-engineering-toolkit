# Loading tiers

| Tier | Location | Budget | Content |
| --- | --- | --- | --- |
| 1 always loaded | root `AGENTS.md` | at most 100 lines, 800 tokens | summary, exact verification commands, autonomy and stop boundaries, completion definition, conditional pointers to Tier 2 |
| 2 conditional | `docs/agents/<domain>.md` or subdirectory `AGENTS.md` | at most 1500 tokens each | read only when the named subsystem changes |
| 3 lazy | `.agents/skills/<name>/SKILL.md` plus scripts | zero body tokens until triggered | repeatable procedures such as releases |

## Antipatterns rewritten by `--tailor`

- Unconditional pre-reads ("read all docs before every task") become a path-pattern table.
- Excessive verification loops become: run the affected module's unit test while editing, run the full suite once before completion.
- Missing boundaries: add **Safe Autonomy** (run local tests, linters and AST analysis and iterate on failures without asking) and **Stop / Escalation Boundary** (stop and ask with evidence for destructive git or data operations, public API breaks and conflicting requirements).

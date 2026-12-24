# Loading tiers

| Tier | Location | Budget | Content |
| --- | --- | --- | --- |
| 1 always loaded | root `AGENTS.md` | at most 100 lines, 800 tokens | summary, exact verification commands, autonomy and stop boundaries, completion definition, conditional pointers to Tier 2 |
| 2 conditional | `docs/agents/<domain>.md` or subdirectory `AGENTS.md` | at most 1500 tokens each | read only when the named subsystem changes |
| 3 lazy | `.agents/skills/<name>/SKILL.md` plus scripts | zero body tokens until triggered | repeatable procedures such as releases |

## Antipatterns proposed for review by `--tailor`

- Unconditional pre-reads ("read all docs before every task") may become a path-pattern table if not mandatory.
- Excessive verification loops may become: run the affected module's unit test while editing, run the full suite once before completion.
- Missing boundaries: propose **Safe Autonomy** (run local tests, linters and AST analysis and iterate on failures without asking) and **Stop / Escalation Boundary** (stop and ask with evidence for destructive git or data operations, public API breaks and conflicting requirements).

The map is a nonactivated proposal, not a replacement for existing host instructions. Original full source snapshots and attributed sections remain in the stage. Review the actual loading precedence, approved boundaries and linked procedures, then apply only approved changes. The 100-line target is reported; token budgets are not measured, and content is never discarded to meet a budget. See [OpenAI ReThinking guidance](https://developers.openai.com/blog/rethinking-skills-and-prompts-for-gpt-6-astra).

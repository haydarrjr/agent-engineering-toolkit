import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from skills.rethinking.scripts.audit_repository import inventory


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)

    def create(self, paths):
        for name, body in paths.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body, encoding="utf-8")
        subprocess.run(["git", "-C", str(self.root), "add", "-f", "."], check=True)

    def test_tracked_surfaces_and_non_disclosure(self):
        paths = ["AGENTS.md", "component/AGENTS.override.md", ".codex/config.toml",
                 ".codex/agents/audit.toml", ".github/workflows/ci.yml", ".github/workflows/check.yaml",
                 ".github/agents/worker.agent.md", "skills/foo/SKILL.md", "skills/foo/agents/openai.yaml",
                 ".github/copilot-instructions.md", ".github/instructions/check.instructions.md",
                 ".claude/settings.json", "CLAUDE.md", "plugin.json", ".github/prompts/run.prompt.md",
                 ".agents/plugins/marketplace.json"]
        self.create(dict.fromkeys(paths, "private sample value"))
        (self.root / "AGENTS.override.md").write_text("untracked", encoding="utf-8")
        report = inventory(self.root, "component")
        self.assertEqual(report["inventory_mode"], "tracked")
        self.assertCountEqual(report["instruction_files"], paths)
        self.assertEqual(len(report["by_kind"]["workflows"]), 2)
        self.assertEqual(len(report["by_kind"]["configuration"]), 2)
        self.assertEqual(report["codex_project_candidates"], paths[:2])
        self.assertNotIn("private sample value", json.dumps(report))

    def test_default_precedence_and_scope(self):
        self.create({"AGENTS.md": "default", "AGENTS.override.md": "override", "a/AGENTS.md": "a",
                     "a/AGENTS.override.md": "  ", "a/b/AGENTS.md": "b", "other/AGENTS.md": "sibling"})
        self.assertEqual(inventory(self.root, "a/b")["codex_project_candidates"],
                         ["AGENTS.override.md", "a/AGENTS.md", "a/b/AGENTS.md"])
        with self.assertRaises(ValueError):
            inventory(self.root, "..")

    def test_no_noise_from_tests_links_or_source(self):
        self.create({"tests/test.py": "read all docs", "scripts/audit.py": "ask approval before",
                     "skills/a/references/guide.md": "[best practices](https://example.org)",
                     "AGENTS.md": "read every file", ".agent-evaluation/AGENTS.md": "read all docs"})
        report = inventory(self.root)
        self.assertEqual(report["findings"], [{"path": "AGENTS.md", "signal": "blanket-reading"}])
        self.assertEqual(report["by_kind"]["tests"], ["tests/test.py"])
        self.assertNotIn(".agent-evaluation/AGENTS.md", report["instruction_files"])

    def test_fixture_precedence_and_host_scoped_rules(self):
        fixtures = ["tests/fixtures/example/AGENTS.md", "tests/fixtures/example/.github/workflows/ci.yml",
                    "tests/fixtures/example/.claude/rules/rule.md", "fixtures/plugin.json"]
        rules = [".claude/rules/backend.md", ".claude/rules/deep/api.md",
                 "com.github.copilot/rules/review.md", "CLAUDE.local.md"]
        settings = [".vscode/settings.json", ".github/copilot/settings.json", "workspace.code-workspace",
                    ".vscode/mcp.json"]
        self.create({**dict.fromkeys(fixtures, "read all docs"), **dict.fromkeys(rules, "scoped rule"),
                     **dict.fromkeys(settings, "private sample value")})
        report = inventory(self.root)
        self.assertCountEqual(report["by_kind"]["tests"], fixtures)
        self.assertCountEqual(report["by_kind"]["instructions"], rules)
        self.assertCountEqual(report["by_kind"]["configuration"], settings)
        self.assertEqual(report["findings"], [])
        self.assertNotIn("private sample value", json.dumps(report))
        self.assertEqual(report["codex_project_candidates"], [])

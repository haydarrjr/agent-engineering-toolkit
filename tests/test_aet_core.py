import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import aet_core  # noqa: E402
from aet_core import FrontmatterParser, PluginSchemaValidator  # noqa: E402


class FrontmatterTests(unittest.TestCase):
    def test_folded_block_and_scalars(self):
        text = "---\nname: demo\ndescription: >-\n  first line\n  second line\nflag: true\nitems: [a, b]\n---\nbody\n"
        meta = FrontmatterParser.parse(text)
        self.assertEqual(meta["name"], "demo")
        self.assertEqual(meta["description"], "first line second line")
        self.assertIs(meta["flag"], True)
        self.assertEqual(meta["items"], ["a", "b"])

    def test_nested_mapping_and_block_list(self):
        text = "---\nmetadata:\n  a: 1\n  b: two\nitems:\n  - x\n  - y\n---\n"
        meta = FrontmatterParser.parse(text)
        self.assertEqual(meta["metadata"], {"a": 1, "b": "two"})
        self.assertEqual(meta["items"], ["x", "y"])

    def test_duplicate_keys_rejected(self):
        with self.assertRaises(ValueError):
            FrontmatterParser.parse("---\nname: a\nname: b\n---\n")

    def test_shipped_skills_parse(self):
        for entry in (ROOT / "skills").glob("*/SKILL.md"):
            meta = FrontmatterParser.parse(entry.read_text(encoding="utf-8"))
            self.assertEqual(meta["name"], entry.parent.name)


class HooksSchemaTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "hooks").mkdir()
        (self.root / "hooks/run.py").write_text("print()\n")
        self.valid = {
            "$schema": aet_core.PREFIX + "hooks.schema.json",
            "hooks": {"Stop": [{"command": "python3", "args": ["${PLUGIN_ROOT}/hooks/run.py"]}]},
        }

    def test_valid(self):
        self.assertEqual(PluginSchemaValidator.hooks_errors(self.root, self.valid), [])

    def test_placeholder_in_command_rejected(self):
        self.valid["hooks"]["Stop"][0]["command"] = "${PLUGIN_ROOT}/hooks/run.py"
        self.assertTrue(PluginSchemaValidator.hooks_errors(self.root, self.valid))

    def test_extra_root_key_and_traversal_rejected(self):
        self.assertTrue(PluginSchemaValidator.hooks_errors(self.root, dict(self.valid, extra=1)))
        self.valid["hooks"]["Stop"][0]["args"] = ["${PLUGIN_ROOT}/../x.py"]
        self.assertTrue(PluginSchemaValidator.hooks_errors(self.root, self.valid))

    def test_missing_target_rejected(self):
        self.valid["hooks"]["Stop"][0]["args"] = ["${PLUGIN_ROOT}/hooks/missing.py"]
        self.assertTrue(PluginSchemaValidator.hooks_errors(self.root, self.valid))


class RepositoryTests(unittest.TestCase):
    def test_repository_validates(self):
        errors, version = aet_core.validate_repository(ROOT)
        self.assertEqual(errors, [])
        self.assertEqual(version, "2.0.2")

    def test_wrapper_cli(self):
        result = subprocess.run([sys.executable, str(ROOT / "scripts/validate_repository.py")],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("PASS", result.stdout)

    def test_skill_budgets(self):
        errors, _, unknown = aet_core.SkillDesignValidator.validate(ROOT)
        self.assertEqual((errors, unknown), ([], []))

    def test_marketplace_listing_icon_and_prompts(self):
        import xml.etree.ElementTree as ET
        plugin = json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))
        interface = plugin["extensions"]["com.openai"]["interface"]
        self.assertLessEqual(len(interface["shortDescription"]), 30)
        self.assertTrue(all(len(p) <= 128 for p in interface["defaultPrompt"]))
        for key in ("composerIcon", "logo"):
            svg = ET.parse(ROOT / interface[key]).getroot()
            self.assertEqual(svg.get("viewBox"), "0 0 96 96")

    def test_mcp_manifest(self):
        data = json.loads((ROOT / "profiles/portable-1.1/mcp.json").read_text(encoding="utf-8"))
        self.assertEqual(PluginSchemaValidator.mcp_errors(ROOT, data), [])


if __name__ == "__main__":
    unittest.main()

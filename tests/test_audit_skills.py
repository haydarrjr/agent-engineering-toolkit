import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

from skills.rethinking.scripts.audit_repository import tailor


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import test_skill_routing as routing  # noqa: E402


class AuditRegressionTests(unittest.TestCase):
    def test_literal_explicit_skill_token(self):
        skills = routing.load_skills()
        self.assertNotIn("margos", routing.candidates("use $margos-other", skills))
        self.assertIn("margos", routing.candidates("use ($margos).", skills))

    def test_tailoring_keeps_same_heading_and_preamble_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = "Required instruction from first host.\n# Checks\nRun build.\n# Checks\nRun integration tests.\n"
            second = "# Checks\nRun release test for second host.\n"
            (root / "AGENTS.md").write_text(first, encoding="utf-8")
            (root / "CLAUDE.md").write_text(second, encoding="utf-8")
            result = tailor(root)
            self.assertFalse(result["active_instructions_changed"])
            text = "\n".join(p.read_text(encoding="utf-8") for p in (root / ".aet-tailoring/guides").glob("*.md"))
            for excerpt in ["Required instruction", "Run build.", "Run integration tests.", "second host"]:
                self.assertIn(excerpt, text)
            self.assertEqual((root / "AGENTS.md").read_text(encoding="utf-8"), first)
            (root / "AGENTS.md").write_text(first + "New obligation.\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "different content"):
                tailor(root)

    def test_python_lazy_gate_and_eager_switch(self):
        spec = importlib.util.spec_from_file_location("minimize", ROOT / "skills/python-engineering-harness/scripts/py_minimize_audit.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual(module.min_python_minor(">=3.15,<4"), 15)
        self.assertIsNone(module.min_python_minor(">=3.15; python_version != '3.14'"))
        self.assertIsNone(module.min_python_minor(">=3.15 || >=3.11"))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pyproject.toml").write_text('[project]\nrequires-python = ">=3.15"\n', encoding="utf-8")
            result = module.audit(root)["pep810"]
            self.assertTrue(result["allowed"])
            self.assertIn("PYTHON_LAZY_IMPORTS=none", result["test_note"])


    def test_prescout_does_not_confuse_equal_module_stems(self):
        from skills.margos.scripts.ast_prescout import prescout
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("first", "second"):
                folder = root / name
                folder.mkdir()
                (folder / "__init__.py").write_text("", encoding="utf-8")
                (folder / "helpers.py").write_text("VALUE = 1\n", encoding="utf-8")
            (root / "first/worker.py").write_text("from . import helpers\n", encoding="utf-8")
            result = prescout(root)
            self.assertIn("first.helpers", result["import_graph"]["first.worker"])
            self.assertNotIn("second.helpers", result["import_graph"]["first.worker"])
            self.assertIn("Static", result["evidence_boundary"])

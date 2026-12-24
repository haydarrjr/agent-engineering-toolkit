import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "py_minimize_audit", ROOT / "skills/python-engineering-harness/scripts/py_minimize_audit.py")
audit_module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(audit_module)

BLOATED = '''import os.path
import tomli

class Runner:
    def run(self):
        return os.path.join("a", "b")

def _unused_helper():
    return 1

def used(a, b):
    return forward(a, b)

def forward(a, b):
    return a + b

def clone_one(items):
    total = 0
    for item in items:
        if item > 0:
            total += item
        else:
            total -= item
    result = total * 2
    return result
'''
OTHER = '''def clone_two(values):
    total = 0
    for value in values:
        if value > 0:
            total += value
        else:
            total -= value
    result = total * 2
    return result
'''


class MinimizeAuditTests(unittest.TestCase):
    def make(self, requires):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / "pyproject.toml").write_text(f'[project]\nname = "x"\nrequires-python = "{requires}"\n')
        (root / "a.py").write_text(BLOATED)
        (root / "b.py").write_text(OTHER)
        (root / "test_a.py").write_text("import a\n\ndef test_it():\n    a.used(1, 2)\n    a.clone_one([1])\n")
        return root

    def test_structural_findings(self):
        report = audit_module.audit(self.make(">=3.12"))
        self.assertIn("_unused_helper", {d["symbol"] for d in report["dead_symbols"]})
        self.assertEqual([c["class"] for c in report["single_method_classes"]], ["Runner"])
        self.assertEqual(len(report["ast_clones"]), 1)
        kinds = {s["kind"] for s in report["stdlib_replacements"]}
        self.assertTrue({"pathlib", "tomllib"} <= kinds)

    def test_pep810_gate(self):
        self.assertFalse(audit_module.audit(self.make(">=3.12"))["pep810"]["allowed"])
        self.assertTrue(audit_module.audit(self.make(">=3.15"))["pep810"]["allowed"])

    def test_markdown_and_external_degrade(self):
        root = self.make(">=3.12")
        self.assertIn("dead_symbols", audit_module.to_markdown(audit_module.audit(root)))
        external = audit_module.run_external(root)
        self.assertEqual(set(external), {"ruff", "vulture", "ty", "deptry"})


if __name__ == "__main__":
    unittest.main()

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOKS = ROOT / "hooks"


def run_hook(name, state_dir, payload, raw=None):
    proc = subprocess.run(
        [sys.executable, str(HOOKS / name), "--state-dir", str(state_dir)],
        input=raw if raw is not None else json.dumps(payload),
        capture_output=True, text=True,
    )
    return proc.returncode, proc.stdout.strip()


class HookRuntimeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.state = self.dir / "state"
        self.state.mkdir()

    def test_unknown_fields_and_empty_stdin_are_silent(self):
        for name in ("pre_tool_guard.py", "post_tool_entropy_gate.py", "stop_verification_gate.py"):
            self.assertEqual(run_hook(name, self.state, {"future_field": 1}), (0, ""))
            self.assertEqual(run_hook(name, self.state, None, raw=""), (0, ""))

    def test_destructive_shell_denied(self):
        code, out = run_hook("pre_tool_guard.py", self.state,
                             {"tool_profile": "shell", "tool_input": {"command": "git reset --hard HEAD~1"}})
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["decision"], "deny")
        self.assertEqual(run_hook("pre_tool_guard.py", self.state,
                                  {"tool_profile": "shell", "tool_input": {"command": "git status"}}), (0, ""))

    def test_file_modify_tracks_dirty_and_stop_blocks_until_verified(self):
        target = self.dir / "mod.py"
        target.write_text("import os\n\ndef f():\n    return 1\n", encoding="utf-8")
        run_hook("pre_tool_guard.py", self.state, {"tool_profile": "file.modify", "tool_input": {"path": str(target)}})
        self.assertTrue((self.state / "pre_edit_metrics.json").is_file())
        self.assertEqual(len(json.loads((self.state / "dirty_python_files.json").read_text())), 1)
        _, out = run_hook("stop_verification_gate.py", self.state, {})
        self.assertEqual(json.loads(out)["decision"], "continue")
        self.assertEqual(run_hook("stop_verification_gate.py", self.state, {"continuation_active": True}), (0, ""))
        run_hook("post_tool_entropy_gate.py", self.state,
                 {"tool_profile": "shell", "tool_input": {"command": "python -m unittest"}, "exit_code": 0})
        self.assertEqual(run_hook("stop_verification_gate.py", self.state, {}), (0, ""))

    def test_post_tool_reports_syntax_unused_import_and_wrapper(self):
        target = self.dir / "bad.py"
        target.write_text("def broken(:\n", encoding="utf-8")
        _, out = run_hook("post_tool_entropy_gate.py", self.state,
                          {"tool_profile": "file.modify", "tool_input": {"path": str(target)}})
        self.assertIn("syntax error", json.loads(out)["additionalContext"])
        target.write_text("import typing\n\nclass Wrapper:\n    def run(self):\n        return 1\n", encoding="utf-8")
        _, out = run_hook("post_tool_entropy_gate.py", self.state,
                          {"tool_profile": "file.modify", "tool_input": {"path": str(target)}})
        context = json.loads(out)["additionalContext"]
        self.assertIn("unused import `typing`", context)
        self.assertIn("Wrapper", context)

    def test_session_bootstrap_writes_fingerprint(self):
        (self.dir / "pyproject.toml").write_text('[project]\nrequires-python = ">=3.15"\n', encoding="utf-8")
        (self.dir / "AGENTS.md").write_text("line\n" * 150, encoding="utf-8")
        _, out = run_hook("session_bootstrap.py", self.state, {"cwd": str(self.dir)})
        self.assertIn("$rethinking --tailor", json.loads(out)["additionalContext"])
        fingerprint = json.loads((self.state / "repo_fingerprint.json").read_text())
        self.assertTrue(fingerprint["pep810_eligible"])
        self.assertIn("python", fingerprint["languages"])

    def test_hooks_json_uses_args_only_placeholders(self):
        data = json.loads((ROOT / "hooks.json").read_text(encoding="utf-8"))
        self.assertEqual(set(data), {"$schema", "hooks"})
        for handlers in data["hooks"].values():
            for handler in handlers:
                self.assertNotIn("${", handler["command"])
                self.assertTrue(any("${PLUGIN_ROOT}" in a for a in handler["args"]))


if __name__ == "__main__":
    unittest.main()

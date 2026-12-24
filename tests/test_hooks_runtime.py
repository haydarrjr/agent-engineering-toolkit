import json
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOKS = ROOT / "hooks"


def run_hook(name, state_dir, payload, raw=None):
    proc = subprocess.run(
        [sys.executable, str(HOOKS / name), "--state-dir", str(state_dir)],
        input=raw if raw is not None else json.dumps(payload),
        capture_output=True, text=True,
    )
    if proc.returncode:
        raise AssertionError(proc.stderr)
    return proc.returncode, proc.stdout.strip()


class HookRuntimeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name).resolve()
        self.state = self.dir / "state"
        self.state.mkdir()

    def run_event(self, event, **fields):
        name = {
            "SessionStart": "session_bootstrap.py",
            "PreToolUse": "pre_tool_guard.py",
            "PostToolUse": "post_tool_entropy_gate.py",
            "Stop": "stop_verification_gate.py",
        }[event]
        payload = dict(hook_event_name=event, session_id="root-session-1", cwd=str(self.dir))
        payload.update(fields)
        return run_hook(name, self.state, payload)[1]

    def shell(self, event, command, call_id="check", exit_code=0, output="2 passed in 0.01s"):
        fields = {
            "tool_use_id": call_id, "tool_name": "NativeShell", "tool_input": {"opaque": True},
            "tool_profile": {"name": "shell", "input": {"command": command}},
        }
        if event == "PostToolUse":
            fields["tool_result"] = "native output"
            fields["tool_profile"]["result"] = {"exit_code": exit_code, "output": output}
        return self.run_event(event, **fields)

    def file_event(self, event, *operations, call_id="edit", result=None):
        fields = {
            "tool_use_id": call_id, "tool_name": "NativeEdit", "tool_input": {"opaque": True},
            "tool_profile": {"name": "file.modify", "input": {"operations": list(operations)}},
        }
        if event == "PostToolUse":
            fields["tool_result"] = "native output"
            fields["tool_profile"]["result"] = {} if result is None else result
        return self.run_event(event, **fields)

    def stop(self, **fields):
        return self.run_event("Stop", **{"continuation_active": False, **fields})

    def edit(self, target, text, call_id="edit"):
        operation = {"kind": "write", "path": str(target)}
        self.file_event("PreToolUse", operation, call_id=call_id)
        target.write_text(text, encoding="utf-8")
        return self.file_event("PostToolUse", operation, call_id=call_id)

    def test_unknown_fields_and_empty_stdin_are_silent(self):
        for name in ("pre_tool_guard.py", "post_tool_entropy_gate.py", "stop_verification_gate.py"):
            self.assertEqual(run_hook(name, self.state, {"future_field": 1}), (0, ""))
            self.assertEqual(run_hook(name, self.state, None, raw=""), (0, ""))
        self.assertEqual(self.run_event("PreToolUse", tool_use_id="unknown", tool_name="Unknown",
                                       tool_input={"command": "git reset --hard HEAD~1"},
                                       tool_profile={"name": "mcp", "input": {"command": "ignored"}}), "")

    def test_destructive_shell_denied(self):
        out = self.shell("PreToolUse", "git reset --hard HEAD~1")
        self.assertEqual(json.loads(out)["decision"], "deny")
        self.assertEqual(self.shell("PreToolUse", "git status"), "")

    def test_file_modify_tracks_dirty_and_stop_requests_continuation_until_observed_check(self):
        self.edit(self.dir / "mod.py", "def f():\n    return 1\n")
        self.assertEqual(json.loads(self.stop())["decision"], "continue")
        self.assertEqual(self.stop(continuation_active=True), "")
        for command in ("python -m unittest", "ruff check .", "python -m pytest other.py"):
            self.shell("PreToolUse", command)
            self.shell("PostToolUse", command)
            self.assertEqual(json.loads(self.stop())["decision"], "continue")
        command = f'python -m pytest "{self.dir}"'
        self.shell("PreToolUse", command)
        self.shell("PostToolUse", command, exit_code=1)
        self.assertEqual(json.loads(self.stop())["decision"], "continue")
        self.shell("PreToolUse", command)
        self.shell("PostToolUse", command, exit_code=False)
        self.assertEqual(json.loads(self.stop())["decision"], "continue")
        self.shell("PreToolUse", command)
        self.shell("PostToolUse", command)
        self.assertEqual(self.stop(), "")

    def test_concurrent_and_superseded_edits_remain_tracked(self):
        target = self.dir / "mod.py"
        self.edit(target, "x = 1\n", "edit-1")
        self.edit(target, "x = 2\n", "edit-2")
        command = f'python -m pytest "{self.dir}"'
        self.shell("PreToolUse", command, call_id="first")
        self.edit(target, "x = 3\n", "edit-3")
        self.shell("PostToolUse", command, call_id="first")
        self.assertEqual(json.loads(self.stop())["decision"], "continue")
        self.shell("PreToolUse", command, call_id="second")
        self.shell("PostToolUse", command, call_id="second")
        self.assertEqual(self.stop(), "")

    def test_concurrent_handlers_and_real_unittest_output(self):
        targets = [self.dir / f"mod{i}.py" for i in range(6)]
        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(lambda pair: self.edit(pair[1], "x = 1\n", f"edit-{pair[0]}"), enumerate(targets)))
        self.assertEqual(results, [""] * 6)
        self.assertEqual(json.loads(self.stop())["decision"], "continue")
        (self.dir / "test_fixture.py").write_text(
            "import unittest\nclass Fixture(unittest.TestCase):\n    def test_equal(self):\n        self.assertEqual(1, 1)\n"
        )
        command = f'python -m unittest discover -s "{self.dir}"'
        self.shell("PreToolUse", command)
        proc = subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", str(self.dir)],
            cwd=self.dir, capture_output=True, text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.shell("PostToolUse", command, output=proc.stdout + proc.stderr)
        self.assertEqual(self.stop(), "")

    def test_multiple_operations_partial_failure_and_scope_isolation(self):
        first = self.dir / "first.py"
        second = self.dir / "second.py"
        first.write_text("x = 1\n")
        third = self.dir / "third.py"
        operations = [{"kind": "move", "from": str(first), "to": str(third)},
                      {"kind": "write", "path": str(second)}]
        self.file_event("PreToolUse", *operations)
        first.rename(third)
        second.write_text("def broken(:\n")
        out = self.file_event("PostToolUse", *operations, result={"error": "partial operation"})
        self.assertIn("syntax error", json.loads(out)["additional_context"])
        self.assertEqual(json.loads(self.stop())["decision"], "continue")
        self.assertEqual(self.stop(session_id="unrelated-session"), "")
        other = self.dir / "unrelated-repo"
        other.mkdir()
        self.assertEqual(self.stop(cwd=str(other)), "")

    def test_zero_tests_and_amended_command_do_not_clear(self):
        self.edit(self.dir / "module.py", "x = 1\n")
        command = f'python -m unittest discover -s "{self.dir}"'
        self.shell("PreToolUse", command)
        self.shell("PostToolUse", command, output="Ran 0 tests in 0.000s\n\nOK")
        self.assertEqual(json.loads(self.stop())["decision"], "continue")
        self.shell("PreToolUse", command)
        self.shell("PostToolUse", f'python -m pytest "{self.dir}"')
        self.assertEqual(json.loads(self.stop())["decision"], "continue")
        self.shell("PreToolUse", command)
        self.shell("PostToolUse", command, output="Ran 3 tests in 0.002s\n\nOK")
        self.assertEqual(self.stop(), "")

    def test_post_tool_reports_syntax_unused_import_and_wrapper(self):
        target = self.dir / "bad.py"
        out = self.edit(target, "def broken(:\n", "bad")
        self.assertIn("syntax error", json.loads(out)["additional_context"])
        out = self.edit(target, "import typing\n\nclass Wrapper:\n    def run(self):\n        return 1\n", "fixed")
        context = json.loads(out)["additional_context"]
        self.assertIn("unused import `typing`", context)
        self.assertIn("Wrapper", context)

    def test_session_bootstrap_writes_fingerprint(self):
        (self.dir / "pyproject.toml").write_text('[project]\nrequires-python = ">=3.15"\n', encoding="utf-8")
        (self.dir / "AGENTS.md").write_text("line\n" * 150, encoding="utf-8")
        out = self.run_event("SessionStart")
        self.assertIn("$rethinking --tailor", json.loads(out)["additional_context"])
        fingerprints = list(self.state.glob("*/repo_fingerprint.json"))
        self.assertEqual(len(fingerprints), 1)
        fingerprint = json.loads(fingerprints[0].read_text())
        self.assertTrue(fingerprint["pep810_eligible"])
        self.assertIn("python", fingerprint["languages"])

    def test_hooks_json_uses_args_only_placeholders(self):
        data = json.loads((ROOT / "profiles/portable-1.1/hooks.json").read_text(encoding="utf-8"))
        self.assertEqual(set(data), {"$schema", "hooks"})
        for handlers in data["hooks"].values():
            for handler in handlers:
                self.assertNotIn("${", handler["command"])
                self.assertTrue(any("${PLUGIN_ROOT}" in a for a in handler["args"]))


if __name__ == "__main__":
    unittest.main()

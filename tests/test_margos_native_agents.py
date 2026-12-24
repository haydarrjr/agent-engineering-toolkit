import importlib.util
import json
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "materialize_margos_agents.py"
spec = importlib.util.spec_from_file_location("materializer", SCRIPT)
materializer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(materializer)


class NativeAgentsTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name).resolve()
        (self.project / ".git").mkdir()

    def invoke(self, host, write=False):
        cmd = [sys.executable, str(SCRIPT), "--host", host, "--project", str(self.project)]
        for role in materializer.ROLE_NAMES:
            cmd.extend(["--binding", f"{role}=fixture-model-{role}@high"])
        if write:
            cmd.append("--write")
        return subprocess.run(cmd, capture_output=True, text=True)

    def test_preview_then_explicit_project_write_codex(self):
        preview = self.invoke("codex")
        self.assertEqual(preview.returncode, 0, preview.stderr)
        self.assertFalse((self.project / ".codex").exists())
        written = self.invoke("codex", True)
        self.assertEqual(written.returncode, 0, written.stderr)
        self.assertEqual(json.loads(written.stdout)["runtime_status"], "UNVERIFIED")
        self.assertEqual(json.loads(preview.stdout)["files"], json.loads(written.stdout)["files"])
        for role in materializer.ROLE_NAMES:
            path = self.project / ".codex" / "agents" / f"margos-{role}.toml"
            data = tomllib.loads(path.read_text())
            self.assertEqual(data["name"], f"margos-{role}")
            self.assertEqual(data["model"], f"fixture-model-{role}")
            self.assertEqual(data["model_reasoning_effort"], "high")
            self.assertIn("runtime receipt", data["developer_instructions"])
            self.assertNotIn("approval_policy", data)
            self.assertNotIn("sandbox_mode", data)

    def test_claude_fields(self):
        run = self.invoke("claude", True)
        self.assertEqual(run.returncode, 0, run.stderr)
        for role in materializer.ROLE_NAMES:
            path = self.project / ".claude" / "agents" / f"margos-{role}.md"
            text = path.read_text()
            opening, header, body = text.split("---", 2)
            self.assertEqual(opening, "")
            fields = dict(line.split(": ", 1) for line in header.strip().splitlines())
            self.assertEqual(json.loads(fields["name"]), f"margos-{role}")
            self.assertEqual(json.loads(fields["model"]), f"fixture-model-{role}")
            self.assertEqual(json.loads(fields["effort"]), "high")
            self.assertNotIn("permissionMode", fields)
            self.assertNotIn("Agent", fields["tools"].split(", "))
            if role in ("scout", "critic"):
                self.assertNotIn("Edit", fields["tools"].split(", "))
                self.assertNotIn("Bash", fields["tools"].split(", "))
            self.assertIn("runtime receipt", body)

    def test_existing_file_preflight_preserves_all(self):
        path = self.project / ".claude" / "agents" / "margos-worker.md"
        path.parent.mkdir(parents=True)
        path.write_text("existing")
        run = self.invoke("claude", True)
        self.assertNotEqual(run.returncode, 0)
        self.assertEqual(path.read_text(), "existing")
        self.assertEqual(list(path.parent.iterdir()), [path])

    def test_rejects_redirected_project_config(self):
        other = self.project / "outside"
        other.mkdir()
        try:
            (self.project / ".codex").symlink_to(other, target_is_directory=True)
        except OSError:
            self.skipTest("symlink creation unavailable")
        self.assertNotEqual(self.invoke("codex", True).returncode, 0)
        self.assertEqual(list(other.iterdir()), [])

    def test_invalid_bindings_and_missing_roles(self):
        values = [f"{role}=fixture-model@high" for role in materializer.ROLE_NAMES]
        for bad in ("scout=auto@high", "scout=fixture-model@ultra", "scout=fixture-model@high\n",
                    "scout=fixture-model@invalid", "worker=fixture-model@high"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                materializer.parse_bindings("claude", [bad, *values[1:]])
        with self.assertRaises(ValueError):
            materializer.parse_bindings("codex", values[:-1])
        with self.assertRaises(ValueError):
            materializer.build_plan(self.project / ".git", "codex", materializer.parse_bindings("codex", values))


if __name__ == "__main__":
    unittest.main()

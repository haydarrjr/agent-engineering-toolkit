import importlib.util
import hashlib
import subprocess
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from scripts import materialize_claude_adapter as claude
from scripts import refresh_agent_plugins as upstream

ROOT = Path(__file__).resolve().parents[1]
AUTHOR = ROOT / "skills/agent-plugins-author/scripts"
SOURCE_MANIFEST = ROOT / "SOURCE-MANIFEST.json" if (ROOT / "SOURCE-MANIFEST.json").is_file() else None


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


manifest_validator = module("manifest_validator", AUTHOR / "validate_agent_plugin.py")
skill_validator = module("skill_validator", AUTHOR / "validate_skill_design.py")
package_builder = module("package_builder", AUTHOR / "build_package.py")
audit = module("audit", ROOT / "skills/rethinking/scripts/audit_repository.py")


class PortabilityContract(unittest.TestCase):
    def test_native_claude_adapter_is_isolated_and_exact(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "claude"
            result = claude.materialize(ROOT, output, source_manifest=SOURCE_MANIFEST)
            self.assertEqual(result["status"], "PASS")
            self.assertFalse((output / "plugin.json").exists())
            self.assertFalse((output / "com.github.copilot").exists())
            native = json.loads((output / ".claude-plugin/plugin.json").read_text())
            portable = json.loads((ROOT / "plugin.json").read_text())
            self.assertEqual(native["version"], portable["version"])
            self.assertEqual(native["name"], portable["name"])
            for folder in (ROOT / "skills").iterdir():
                source = (folder / "SKILL.md").read_text()
                target = (output / "skills" / folder.name / "SKILL.md").read_text()
                self.assertNotIn("disable-model-invocation:", source)
                if folder.name in claude.EXPLICIT:
                    self.assertIn("disable-model-invocation: true", target)
                    self.assertEqual(target.replace("disable-model-invocation: true\n", "", 1), source)
                else:
                    self.assertEqual(target, source)
            self.assertEqual(claude.materialize(ROOT, output, check=True, source_manifest=SOURCE_MANIFEST)["status"], "PASS")
            with self.assertRaisesRegex(ValueError, "overwrite"):
                claude.materialize(ROOT, output, source_manifest=SOURCE_MANIFEST)
            (output / "skills/rethinking/SKILL.md").write_text("drift")
            with self.assertRaisesRegex(ValueError, "drift"):
                claude.materialize(ROOT, output, check=True, source_manifest=SOURCE_MANIFEST)

    def test_native_output_cannot_overwrite_source(self):
        with self.assertRaises(ValueError):
            claude.materialize(ROOT, ROOT / "skills/native")

    def test_production_manifest_and_skill_metadata(self):
        errors, _ = manifest_validator.validate(ROOT)
        self.assertEqual(errors, [])
        errors, _, unknown = skill_validator.validate(ROOT)
        self.assertEqual(errors, [])
        self.assertEqual(unknown, [])

    def test_portable_manifest_minimum_and_strict_fields(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "plugin.json"
            baseline = {"$schema": manifest_validator.PREFIX + "plugin.schema.json", "name": "example"}
            path.write_text(json.dumps(baseline))
            self.assertEqual(manifest_validator.validate(root)[0], [])
            path.write_text(json.dumps(dict(baseline, skills="./skills")))
            self.assertTrue(manifest_validator.validate(root)[0])
            path.write_text('{"name":"example","name":"duplicate"}')
            self.assertTrue(manifest_validator.validate(root)[0])
            path.write_text(json.dumps(baseline))
            (root / "hooks.json").write_text("{}")
            self.assertTrue(any("hooks" in x for x in manifest_validator.validate(root)[0]))

    def test_skill_rejects_native_metadata_and_name_drift(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            folder = root / "skills/example"
            folder.mkdir(parents=True)
            path = folder / "SKILL.md"
            path.write_text("---\nname: example\ndescription: A portable example.\n---\n")
            self.assertEqual(skill_validator.validate(root)[0], [])
            path.write_text("---\nname: wrong\ndescription: Example.\ndisable-model-invocation: true\n---\n")
            # A real YAML parser is optional; a complex/nonportable source must not pass.
            errors, _, unknown = skill_validator.validate(root)
            self.assertTrue(errors or unknown)
            path.write_text("---\nname: example\ndescription: Example.\n---\n[escape](references/../../outside.md)\n")
            self.assertTrue(skill_validator.validate(root)[0])

    def test_packaging_excludes_private_evaluation_and_rejects_symlinks(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "source"
            root.mkdir()
            (root / "plugin.json").write_text("{}")
            (root / ".agent-evaluation").mkdir()
            (root / ".agent-evaluation/receipts.json").write_text("private")
            output = Path(directory) / "test.zip"
            (root / "private-observations.json").write_text("private")
            (root / "private.db").write_text("private")
            (root / ".vscode").mkdir()
            (root / ".vscode/settings.json").write_text("private")
            with self.assertRaisesRegex(ValueError, "Git"):
                package_builder.build(root, output)
            manifest = Path(directory) / "manifest.json"
            manifest.write_bytes(package_builder.manifest_bytes(None, {"plugin.json": b"{}"}))
            package_builder.build(root, output, manifest)
            with zipfile.ZipFile(output) as archive:
                self.assertEqual(archive.namelist(), ["SOURCE-MANIFEST.json", "plugin.json"])
            (root / "plugin.json").unlink()
            (root / "plugin.json").symlink_to(output)
            with self.assertRaisesRegex(ValueError, "unsafe"):
                package_builder.build(root, output, manifest)

    def test_git_snapshot_excludes_untracked_and_rejects_dirty_tracked(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "source"
            root.mkdir()
            def git(*args):
                subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)
            git("init")
            git("config", "user.email", "fixture@example.invalid")
            git("config", "user.name", "Fixture")
            git("config", "commit.gpgsign", "false")
            (root / "plugin.json").write_bytes(b"{}")
            (root / ".gitignore").write_text("private*\n")
            git("add", ".")
            git("commit", "-m", "fixture")
            (root / "private-observations.json").write_text("private")
            (root / "untracked.txt").write_text("private")
            output = Path(directory) / "test.zip"
            package_builder.build(root, output)
            with zipfile.ZipFile(output) as archive:
                self.assertEqual(set(archive.namelist()), {"SOURCE-MANIFEST.json", ".gitignore", "plugin.json"})
            (root / "plugin.json").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                package_builder.build(root, output)

    def test_export_manifest_rebuild_and_output_symlink(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "export"
            root.mkdir()
            (root / "plugin.json").write_bytes(b"{}")
            manifest = root / "SOURCE-MANIFEST.json"
            manifest.write_bytes(package_builder.manifest_bytes("1" * 40, {"plugin.json": b"{}"}))
            output = Path(directory) / "package.zip"
            package_builder.build(root, output, manifest)
            with zipfile.ZipFile(output) as archive:
                self.assertEqual(archive.read("SOURCE-MANIFEST.json"), manifest.read_bytes())
            other = Path(directory) / "other.zip"
            other.symlink_to(output)
            with self.assertRaisesRegex(ValueError, "symlink"):
                package_builder.build(root, other, manifest)
            (root / "plugin.json").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                package_builder.build(root, output, manifest)

    def test_native_copilot_adapter_isolated_and_exact(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "copilot"
            result = claude.materialize(ROOT, output, source_manifest=SOURCE_MANIFEST, target="copilot")
            self.assertEqual(result["status"], "PASS")
            manifest = json.loads((output / "plugin.json").read_text())
            self.assertNotIn("$schema", manifest)
            self.assertEqual(manifest["version"], json.loads((ROOT / "plugin.json").read_text())["version"])
            for source in (ROOT / "com.github.copilot/agents").glob("*.agent.md"):
                self.assertEqual(source.read_bytes(), (output / "agents" / source.name).read_bytes())
            for folder in (ROOT / "skills").iterdir():
                source = (folder / "SKILL.md").read_text()
                actual = (output / "skills" / folder.name / "SKILL.md").read_text()
                self.assertEqual(actual, source.replace("---\n", "---\ndisable-model-invocation: true\n", 1)
                                 if folder.name in claude.EXPLICIT else source)
            self.assertEqual(claude.materialize(ROOT, output, check=True, source_manifest=SOURCE_MANIFEST, target="copilot")["status"], "PASS")

    def test_upstream_lock_separates_published_and_draft(self):
        lock = upstream.parse((ROOT / "provenance/agent-plugins-upstream.json").read_bytes())
        upstream.validate_lock(lock)
        self.assertEqual(lock["adopted"]["version"], "1.0.0")
        self.assertIn("schemas/1.1.0/hooks.schema.json", lock["observed"]["blobs"])
        self.assertEqual(upstream.git_blob_sha(b"hello\n"), "ce013625030ba8dba906f756967f9e9ca394464a")
        lock["observed"]["blobs"]["spec/1.0.0.md"] = "f" * 40
        with self.assertRaisesRegex(ValueError, "conflict"):
            upstream.validate_lock(lock)

    def test_read_only_upstream_and_draft_preflight(self):
        lock = upstream.parse((ROOT / "provenance/agent-plugins-upstream.json").read_bytes())
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(upstream, "fetch") as network:
                with self.assertRaisesRegex(ValueError, "pinned local schemas"):
                    upstream.draft_probe(lock, Path(directory), None, False)
                network.assert_not_called()
        with self.assertRaisesRegex(ValueError, "isolated"):
            upstream.draft_probe(lock, ROOT, None, False)

    def test_audit_inventory_includes_claude_and_copilot(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "CLAUDE.md").write_text("read all docs")
            (root / "copilot-instructions.md").write_text("example")
            (root / ".agent-evaluation").mkdir()
            (root / ".agent-evaluation/CLAUDE.md").write_text("private")
            result = audit.inventory(root)
            self.assertIn("CLAUDE.md", result["instruction_files"])
            self.assertIn("copilot-instructions.md", result["instruction_files"])
            self.assertNotIn(".agent-evaluation/CLAUDE.md", result["instruction_files"])
            self.assertEqual(result["status"], "REVIEW")


if __name__ == "__main__":
    unittest.main()

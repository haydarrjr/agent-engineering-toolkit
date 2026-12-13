"""Reproduce the observed Marketplace cache without requiring a live host."""
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts import validate_installation as install
from scripts.materialize_claude_adapter import package_builder

ROOT = Path(__file__).resolve().parents[1]


class InstallationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cache = Path(tmp.name) / "installed"
        self.reference = self.cache.parent / "release"
        for root in (self.cache, self.reference):
            (root / ".codex-plugin").mkdir(parents=True)
            for name in ("plugin.json", ".codex-plugin/plugin.json"):
                shutil.copyfile(ROOT / name, root / name)
        shutil.copytree(ROOT / "skills", self.cache / "skills",
                        ignore=shutil.ignore_patterns("__pycache__"))
        hashes = {p.relative_to(self.cache).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in (self.cache / "skills").rglob("*") if p.is_file()}
        (self.reference / "SOURCE-MANIFEST.json").write_text(json.dumps({"files": hashes}))
        self.portable = install.read_object(self.cache / "plugin.json")
        self.adapter = self.cache / ".codex-plugin/plugin.json"
        self.original = install.read_object(self.adapter)
        self.normalized = dict(self.original, skills="./skills", keywords=self.portable["keywords"])
        self.adapter.write_text(json.dumps(self.normalized))

    def test_normalized_install_and_source_both_readable(self):
        before = self.adapter.read_bytes()
        result = subprocess.run([sys.executable, str(ROOT / "scripts/validate_installation.py"),
                                 str(self.cache), "--reference", str(self.reference),
                                 "--expected-version", self.portable["version"]],
                                capture_output=True, text=True, check=True)
        self.assertEqual(result.stdout.count("implicit allowed"), 2)
        self.assertEqual(result.stdout.count("explicit only"), 3)
        self.assertEqual(before, self.adapter.read_bytes())
        self.assertFalse((self.cache / "SOURCE-MANIFEST.json").exists())
        with self.assertRaises(ValueError):
            package_builder.source_snapshot(self.cache)
        self.adapter.write_text(json.dumps(self.original))
        install.validate(self.cache, reference=self.reference)

    def test_mismatches_are_rejected(self):
        for key, value in [("skills", "../skills"), ("keywords", ["foreign"]),
                           ("version", "0.0.0"), ("name", "unrelated")]:
            with self.subTest(field=key), self.assertRaises(ValueError):
                self.adapter.write_text(json.dumps({**self.normalized, key: value}))
                install.validate(self.cache)
        self.adapter.write_text(json.dumps(self.normalized))
        with self.assertRaisesRegex(ValueError, "expected 0.0.0"):
            install.validate(self.cache, expected_version="0.0.0")
        self.adapter.write_text(json.dumps({**self.normalized, "interface": {}}))
        with self.assertRaisesRegex(ValueError, "metadata drift"):
            install.validate(self.cache, reference=self.reference)

    def test_each_skill_must_be_readable_and_correctly_routed(self):
        for name in install.SKILLS:
            folder = self.cache / "skills" / name
            for file in (folder / "SKILL.md", folder / "agents/openai.yaml"):
                original = file.read_bytes()
                with self.subTest(file=file), self.assertRaises(OSError):
                    file.unlink()
                    install.validate(self.cache)
                file.write_bytes(original)
            meta = folder / "agents/openai.yaml"
            flipped = "false" if name in install.IMPLICIT else "true"
            meta.write_text(meta.read_text().split("allow_implicit_invocation:")[0] +
                            "allow_implicit_invocation: " + flipped + "\n")
            with self.subTest(skill=name), self.assertRaisesRegex(ValueError, "activation policy"):
                install.validate(self.cache)
            meta.write_bytes(original)

    def test_release_comparison_catches_changed_missing_and_extra_files(self):
        script = self.cache / "skills/rethinking/scripts/audit_repository.py"
        data = script.read_bytes()
        script.write_bytes(data + b"\n")
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            install.validate(self.cache, reference=self.reference)
        script.unlink()
        with self.assertRaisesRegex(ValueError, "inventory drift"):
            install.validate(self.cache, reference=self.reference)
        script.write_bytes(data)
        (script.parent / "extra.py").touch()
        with self.assertRaisesRegex(ValueError, "inventory drift"):
            install.validate(self.cache, reference=self.reference)

    def test_reject_duplicate_keys_and_symlinked_entry(self):
        self.adapter.write_text('{"name":"a","name":"b"}')
        with self.assertRaisesRegex(ValueError, "duplicate JSON"):
            install.validate(self.cache)
        self.adapter.write_text(json.dumps(self.normalized))
        entry = self.cache / "skills/margos/SKILL.md"
        entry.unlink()
        try:
            entry.symlink_to(ROOT / "skills/margos/SKILL.md")
        except OSError as exc:
            self.skipTest(str(exc))
        with self.assertRaisesRegex(ValueError, "symbolic link"):
            install.validate(self.cache)

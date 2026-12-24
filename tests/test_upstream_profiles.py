"""Offline evidence and compatibility checks for the exact published schemas."""
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import refresh_agent_plugins as upstream

ROOT = upstream.ROOT
SCHEMAS = ROOT / "provenance/schemas"


def lock():
    return upstream.parse((ROOT / "provenance/agent-plugins-upstream.json").read_bytes())


class UpstreamProfiles(unittest.TestCase):
    def test_vendored_bytes_match_upstream(self):
        record = lock()
        upstream.validate_lock(record)
        expected = {path: sha for path, sha in record["observed"]["blobs"].items()
                    if path.startswith("schemas/")}
        self.assertEqual(len(expected), 5)
        actual = {p.relative_to(ROOT / "provenance").as_posix()
                  for p in SCHEMAS.glob("*/*.schema.json")}
        self.assertEqual(actual, set(expected))
        for path, sha in expected.items():
            self.assertEqual(upstream.git_blob_sha((ROOT / "provenance" / path).read_bytes()), sha)

    @unittest.skipUnless(importlib.util.find_spec("jsonschema"), "optional jsonschema not installed")
    def test_schema_version_profiles_have_independent_validated_components(self):
        with patch.object(upstream, "fetch") as network:
            marketplace = upstream.profile_probe(lock(), ROOT, SCHEMAS / "1.0.0", False, "1.0.0")
            self.assertEqual(marketplace["validated"], ["plugin.json"])
            self.assertFalse(marketplace["hooks_executed"])
            with TemporaryDirectory() as folder:
                package = Path(folder)
                manifest = json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))
                manifest["$schema"] = "https://agent-plugins.org/schemas/1.1.0/plugin.schema.json"
                (package / "plugin.json").write_text(json.dumps(manifest), encoding="utf-8")
                for component in ("hooks.json", "mcp.json"):
                    (package / component).write_bytes((ROOT / "profiles/portable-1.1" / component).read_bytes())
                portable = upstream.profile_probe(lock(), package, SCHEMAS / "1.1.0", False, "1.1.0")
                self.assertEqual(set(portable["validated"]), {"plugin.json", "hooks.json", "mcp.json"})
                self.assertFalse(portable["hooks_executed"])
                with self.assertRaises(ValueError):
                    upstream.profile_probe(lock(), package, SCHEMAS / "1.0.0", False, "1.0.0")
            network.assert_not_called()


if __name__ == "__main__":
    unittest.main()

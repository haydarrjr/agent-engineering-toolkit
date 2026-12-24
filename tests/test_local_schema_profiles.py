"""Static profile-validator regressions compared with published JSON schemas."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

from scripts.aet_core import MARKETPLACE_PREFIX, PREFIX, PluginSchemaValidator

ROOT = Path(__file__).resolve().parents[1]


class LocalSchemaProfiles(unittest.TestCase):
    def assert_schema(self, version, component, document, expected):
        if importlib.util.find_spec("jsonschema"):
            from jsonschema import Draft202012Validator
            schema = json.loads((ROOT / f"provenance/schemas/{version}/{component}.schema.json").read_text())
            self.assertEqual(Draft202012Validator(schema).is_valid(document), expected)

    def test_manifest_metadata_by_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for version, prefix, expected in (("1.0.0", MARKETPLACE_PREFIX, False), ("1.1.0", PREFIX, True)):
                manifest = {"$schema": prefix + "plugin.schema.json", "name": "demo",
                            "displayName": "Demo", "privacyPolicyUrl": "https://example.com/privacy",
                            "termsOfServiceUrl": "https://example.com/terms"}
                (root / "plugin.json").write_text(json.dumps(manifest))
                self.assert_schema(version, "plugin", manifest, expected)
                errors, _ = PluginSchemaValidator.validate(root)
                self.assertEqual(not errors, expected)

    def test_mcp_version_extensions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for version, prefix, expected in (("1.0.0", MARKETPLACE_PREFIX, False), ("1.1.0", PREFIX, True)):
                server = {"type": "stdio", "command": "python3", "extensions": {"org.example": {"mode": "local"}}}
                document = {"$schema": prefix + "mcp.schema.json", "mcpServers": {"demo": server}}
                self.assert_schema(version, "mcp", document, expected)
                self.assertEqual(not PluginSchemaValidator.mcp_errors(root, document), expected)
                server.pop("extensions")
                self.assert_schema(version, "mcp", document, True)
                self.assertEqual(PluginSchemaValidator.mcp_errors(root, document), [])
            manifest = {"$schema": MARKETPLACE_PREFIX + "plugin.schema.json", "name": "demo"}
            (root / "plugin.json").write_text(json.dumps(manifest))
            (root / "mcp.json").write_text(json.dumps(document))
            errors, _ = PluginSchemaValidator.validate(root)
            self.assertIn("MCP schema must match manifest schema version", errors)

    def test_native_hook_extension_fixed_fields_and_event_set(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for event, handler, expected in (
                ("Stop", {"command": "python3", "extensions": {"org.example": {"timeout_ms": 30000}}}, True),
                ("SubagentStart", {"command": "python3"}, False),
                ("Stop", {"command": "python3", "timeout": 30}, False),
                ("PreToolUse", {"command": "python3", "matcher": "all"}, False),
                ("Stop", {"command": "python3", "env": {}}, False),
                ("Stop", {"command": "python3", "extensions": {"org.example": 1}}, False),
            ):
                with self.subTest(event=event, handler=handler):
                    document = {"$schema": PREFIX + "hooks.schema.json", "hooks": {event: [handler]}}
                    self.assert_schema("1.1.0", "hooks", document, expected)
                    self.assertEqual(not PluginSchemaValidator.hooks_errors(root, document), expected)


if __name__ == "__main__":
    unittest.main()

"""Wire-level regression tests for the bundled read-only MCP Skills server."""
import base64
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import unittest
from urllib.parse import unquote, quote

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "scripts/mcp_skills_server.py"
META = {
    "io.modelcontextprotocol/protocolVersion": "2026-07-28",
    "io.modelcontextprotocol/clientInfo": {"name": "test-client", "version": "1"},
    "io.modelcontextprotocol/clientCapabilities": {},
}


def request(rid, method, **params):
    return {"jsonrpc": "2.0", "id": rid, "method": method, "params": {"_meta": META, **params}}


def call(*requests):
    lines = "\n".join(json.dumps(value) if not isinstance(value, str) else value for value in requests)
    run = subprocess.run([sys.executable, str(SERVER)], input=lines + "\n", text=True,
                         capture_output=True, check=True, timeout=30)
    return [json.loads(line) for line in run.stdout.splitlines()]


class TestMcpSkills(unittest.TestCase):
    def test_discovery_and_catalog(self):
        discover, listing, resources, templates = call(
            request(1, "server/discover"), request(2, "skills/list"), request(3, "resources/list"),
            request(4, "resources/templates/list"),
        )
        self.assertEqual(discover["result"]["capabilities"]["extensions"], {"io.modelcontextprotocol/skills": {}})
        self.assertIn("2026-07-28", discover["result"]["supportedVersions"])
        self.assertEqual(discover["result"]["_meta"]["io.modelcontextprotocol/serverInfo"]["version"],
                         json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))["version"])
        for response in (discover, listing, resources, templates):
            self.assertEqual(response["result"]["resultType"], "complete")
            self.assertIsInstance(response["result"]["ttlMs"], int)
            self.assertEqual(response["result"]["cacheScope"], "private")
        skills = listing["result"]["skills"]
        self.assertEqual(len(skills), 6)
        entries = {entry["uri"]: entry for skill in skills for entry in skill["resources"]}
        self.assertEqual(set(entries), {entry["uri"] for entry in resources["result"]["resources"]})
        self.assertEqual(templates["result"]["resourceTemplates"], [])
        manifest = ROOT / "SOURCE-MANIFEST.json"
        if manifest.is_file():
            paths = json.loads(manifest.read_text(encoding="utf-8"))["files"]
        else:
            paths = subprocess.run(
                ["git", "-C", str(ROOT), "ls-tree", "-r", "-z", "--name-only", "HEAD", "--", "skills"],
                stdout=subprocess.PIPE, check=True,
            ).stdout.decode().split("\0")
        expected_uris = {
            "skill://agent-engineering-toolkit/" + quote(path.removeprefix("skills/"), safe="/")
            for path in paths if path.startswith("skills/")
        }
        self.assertEqual(set(entries), expected_uris)
        self.assertGreater(len(entries), 100)
        actions = [request(i, "skills/get", uri=skill["uri"]) for i, skill in enumerate(skills)]
        reads = [request(1000 + i, "resources/read", uri=uri) for i, uri in enumerate(entries)]
        results = call(*actions, *reads)
        for skill, response in zip(skills, results[:len(skills)]):
            self.assertEqual(response["result"]["skill"], skill)
            self.assertEqual(set(skill["frontmatter"]), {"name", "description"})
            self.assertTrue(skill["uri"].endswith(f'/{skill["frontmatter"]["name"]}/SKILL.md'))
        for (uri, expected), result in zip(entries.items(), results[len(skills):]):
            content, = result["result"]["contents"]
            self.assertEqual(content["uri"], uri)
            data = content["text"].encode("utf-8") if "text" in content else base64.b64decode(content["blob"])
            relpath = unquote(uri.removeprefix("skill://agent-engineering-toolkit/"))
            self.assertEqual(data, (ROOT / "skills" / relpath).read_bytes())
            self.assertEqual(expected["size"], len(data))
            self.assertEqual(expected["digest"], "sha256:" + hashlib.sha256(data).hexdigest())

    def test_unsupported_version_and_invalid_requests(self):
        responses = call(
            request(1, "server/discover", _meta={**META, "io.modelcontextprotocol/protocolVersion": "1900-01-01"}),
            request(2, "skills/get", uri="skill://agent-engineering-toolkit/nonexistent/SKILL.md"),
            request(3, "resources/read", uri=42), request(4, "skills/list", cursor="unknown"),
            request(5, "unknown/method"), "{bad-json", [], request(6, "ping"),
        )
        self.assertEqual([r.get("error", {}).get("code") for r in responses],
                         [-32022, -32602, -32602, -32602, -32601, -32700, -32600, None])
        self.assertEqual(responses[-1]["result"], {"resultType": "complete"})

    def test_legacy_resources_only(self):
        start = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                 "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                            "clientInfo": {"name": "legacy", "version": "1"}}}
        notification = {"jsonrpc": "2.0", "method": "notifications/initialized"}
        list_resources = {"jsonrpc": "2.0", "id": 2, "method": "resources/list"}
        list_skills = {"jsonrpc": "2.0", "id": 3, "method": "skills/list"}
        initialized, listed, unavailable = call(start, notification, list_resources, list_skills)
        self.assertEqual(initialized["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual(initialized["result"]["capabilities"], {"resources": {}})
        self.assertGreater(len(listed["result"]["resources"]), 100)
        self.assertNotIn("resultType", listed["result"])
        self.assertEqual(unavailable["error"]["code"], -32601)


if __name__ == "__main__":
    unittest.main()

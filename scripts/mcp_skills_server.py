#!/usr/bin/env python3
"""Read-only stdio service for the beta MCP Skills extension (2026-07-28).

An installed distribution uses its SOURCE-MANIFEST.json; development uses
the committed file inventory. Only bundled skill resources are exposed.
"""
from __future__ import annotations

import base64
import hashlib
import json
import mimetypes
import math
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL_VERSION = "2026-07-28"
LEGACY_VERSIONS = ("2025-11-25", "2025-06-18")
VERSIONS = (PROTOCOL_VERSION, *LEGACY_VERSIONS)
PREFIX = "io.modelcontextprotocol/"
EXTENSION = PREFIX + "skills"
TTL = {"ttlMs": 300000, "cacheScope": "private"}
MAX_FILES = 512
MAX_BYTES = 16 * 1024 * 1024


def parse_frontmatter(data: bytes) -> dict:
    """Our bundled skills use YAML flat string mappings (JSON double quotes
    or plain strings). Reject other forms rather than silently lose metadata.
    The release test verifies the complete bundled mapping.
    """
    lines = data.decode("utf-8").splitlines()
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        raise ValueError("missing skill frontmatter")
    result = {}
    for line in lines[1:lines.index("---", 1)]:
        key, separator, value = line.partition(":")
        value = value.strip()
        if not separator or not re.fullmatch(r"[a-zA-Z0-9_-]+", key) or key in result:
            raise ValueError("unsupported bundled skill frontmatter")
        if value.startswith('"'):
            value = json.loads(value)
        elif not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9 -]*", value) or value.lower() in {
            "true", "false", "null", "yes", "no", "on", "off"
        }:
            raise ValueError("unsupported bundled skill frontmatter value")
        if not isinstance(value, str):
            raise ValueError("bundled skill frontmatter must contain strings")
        result[key] = value
    if not result.get("name") or not result.get("description"):
        raise ValueError("missing skill name or description")
    return result


def source_inventory(root: Path) -> dict[str, str | None]:
    manifest = root / "SOURCE-MANIFEST.json"
    if manifest.is_file():
        raw = json.loads(manifest.read_text(encoding="utf-8"))
        if raw.get("schema_version") != 1 or not isinstance(raw.get("files"), dict):
            raise ValueError("invalid source manifest")
        return {name: digest for name, digest in raw["files"].items() if name.startswith("skills/")}
    # Never enumerate an arbitrary working directory.
    listed = subprocess.run(
        ["git", "-C", str(root), "ls-tree", "-r", "-z", "--name-only", "HEAD", "--", "skills"],
        check=True, capture_output=True,
    ).stdout.decode("utf-8")
    return dict.fromkeys(name for name in listed.split("\0") if name)


def mime_type(path: PurePosixPath) -> str:
    if path.suffix == ".md":
        return "text/markdown"
    if path.suffix == ".py":
        return "text/x-python"
    return mimetypes.guess_type(path.name)[0] or "application/octet-stream"


class Catalog:
    def __init__(self, root: Path = ROOT):
        self.root = root.resolve()
        self.version = json.loads((self.root / "plugin.json").read_text(encoding="utf-8"))["version"]
        self.skills: dict[str, dict] = {}
        self.files: dict[str, bytes] = {}
        self.resources: dict[str, dict] = {}
        entries: dict[str, bytes] = {}
        total_sizes: dict[str, int] = {}
        total_counts: dict[str, int] = {}
        for name, expected in sorted(source_inventory(self.root).items()):
            rel = PurePosixPath(name)
            if (
                rel.as_posix() != name or len(rel.parts) < 3 or rel.parts[0] != "skills"
                or any(part.startswith(".") or part == "__pycache__" or "\\" in part for part in rel.parts)
            ):
                raise ValueError("invalid skill resource path")
            path = self.root.joinpath(*rel.parts)
            if any(p.is_symlink() for p in (path, *path.parents) if p.is_relative_to(self.root) and p != self.root):
                raise ValueError("symlinked skill resource")
            if not path.is_file() or not path.resolve().is_relative_to(self.root / "skills"):
                raise ValueError("missing skill resource")
            name_key = rel.parts[1]
            total_sizes[name_key] = total_sizes.get(name_key, 0) + path.stat().st_size
            total_counts[name_key] = total_counts.get(name_key, 0) + 1
            if total_sizes[name_key] > MAX_BYTES or total_counts[name_key] > MAX_FILES:
                raise ValueError("bundled skill exceeds published resource limits")
            data = path.read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            if expected is not None and expected != digest:
                raise ValueError("bundled skill resource digest mismatch")
            uri = "skill://agent-engineering-toolkit/" + quote(PurePosixPath(*rel.parts[1:]).as_posix(), safe="/")
            if uri in self.files:
                raise ValueError("duplicate resource URI")
            self.files[uri] = data
            self.resources[uri] = {"uri": uri, "name": rel.name, "mimeType": mime_type(rel), "size": len(data)}
            if rel.name == "SKILL.md":
                entries[uri] = data
        for uri, data in entries.items():
            frontmatter = parse_frontmatter(data)
            folder = uri.removesuffix("/SKILL.md")
            if folder.rsplit("/", 1)[-1] != frontmatter["name"]:
                raise ValueError("skill name does not match resource URI")
            resources = [
                {"uri": resource_uri, "digest": "sha256:" + hashlib.sha256(value).hexdigest(), "size": len(value)}
                for resource_uri, value in self.files.items() if resource_uri.startswith(folder + "/")
            ]
            self.skills[uri] = {"uri": uri, "frontmatter": frontmatter, "resources": resources}
            self.resources[uri].update(name=frontmatter["name"], description=frontmatter["description"])
        if not self.skills or any(
            not any(uri.startswith(entry.removesuffix("/SKILL.md") + "/") for entry in self.skills)
            for uri in self.files
        ):
            raise ValueError("skill inventory contains orphan resources")

    def read(self, uri: str) -> dict:
        if uri not in self.files:
            raise ValueError("unknown skill resource")
        data = self.files[uri]
        content = {"uri": uri, "mimeType": self.resources[uri]["mimeType"]}
        try:
            # No newline normalization: the raw UTF-8 bytes must round-trip.
            content["text"] = data.decode("utf-8")
        except UnicodeDecodeError:
            content["blob"] = base64.b64encode(data).decode("ascii")
        return content


def error(rid, code, message, data=None):
    value = {"code": code, "message": message}
    if data is not None:
        value["data"] = data
    return {"jsonrpc": "2.0", "id": rid, "error": value}


class Server:
    def __init__(self, catalog: Catalog):
        self.catalog = catalog
        self.legacy_version = None

    def handle(self, request):
        if not isinstance(request, dict) or request.get("jsonrpc") != "2.0" or not isinstance(request.get("method"), str):
            return error(None, -32600, "Invalid Request")
        if "id" not in request:  # Notifications receive no response.
            return None
        rid = request["id"]
        if type(rid) not in (str, int, float) or isinstance(rid, float) and not math.isfinite(rid):
            return error(None, -32600, "Invalid Request")
        method = request["method"]
        params = request.get("params", {})
        if not isinstance(params, dict):
            return error(rid, -32602, "Invalid params")
        meta = params.get("_meta", {})
        if not isinstance(meta, dict):
            return error(rid, -32602, "Invalid metadata")
        protocol = meta.get(PREFIX + "protocolVersion")
        if method == "initialize" and protocol is None:
            requested = params.get("protocolVersion")
            if not isinstance(requested, str):
                return error(rid, -32602, "Invalid protocol version")
            self.legacy_version = requested if requested in LEGACY_VERSIONS else LEGACY_VERSIONS[0]
            result = {
                "protocolVersion": self.legacy_version,
                "capabilities": {"resources": {}},
                "serverInfo": {"name": "aet-skills", "version": self.catalog.version},
            }
            return {"jsonrpc": "2.0", "id": rid, "result": result}
        if protocol is not None and protocol != PROTOCOL_VERSION:
            return error(
                rid, -32022, "Unsupported protocol version",
                {"supported": list(VERSIONS), "requested": protocol},
            )
        modern = protocol == PROTOCOL_VERSION
        if modern and not isinstance(meta.get(PREFIX + "clientCapabilities"), dict):
            return error(rid, -32602, "Missing client capabilities")
        if not modern and self.legacy_version is None:
            return error(rid, -32602, "Missing protocol metadata")
        if not modern and method.startswith("skills/"):
            return error(rid, -32601, "Skills extension requires protocol 2026-07-28")
        try:
            if method == "server/discover" and modern:
                result = {
                    "supportedVersions": list(VERSIONS),
                    "capabilities": {"resources": {}, "extensions": {EXTENSION: {}}},
                    "_meta": {PREFIX + "serverInfo": {"name": "aet-skills", "version": self.catalog.version}},
                }
            elif method == "ping":
                result = {}
            elif method in ("skills/list", "resources/list", "resources/templates/list"):
                if "cursor" in params:
                    raise ValueError("Unknown cursor; this catalog is returned in one page")
                if method == "skills/list":
                    result = {"skills": list(self.catalog.skills.values())}
                elif method == "resources/list":
                    result = {"resources": list(self.catalog.resources.values())}
                else:
                    result = {"resourceTemplates": []}
            elif method in ("skills/get", "resources/read"):
                uri = params.get("uri")
                if not isinstance(uri, str):
                    raise ValueError("URI must be a string")
                if method == "skills/get":
                    if uri not in self.catalog.skills:
                        raise ValueError("unknown skill URI")
                    result = {"skill": self.catalog.skills[uri]}
                else:
                    if not modern and uri not in self.catalog.files:
                        return error(rid, -32002, "Resource not found", {"uri": uri})
                    result = {"contents": [self.catalog.read(uri)]}
            else:
                return error(rid, -32601, "Method not found")
        except ValueError as exc:
            return error(rid, -32602, str(exc))
        if modern:
            result["resultType"] = "complete"
            if method != "ping":
                result.update(TTL)
        return {"jsonrpc": "2.0", "id": rid, "result": result}


def main() -> int:
    try:
        server = Server(Catalog())
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
        print(f"Cannot load bundled skill catalog: {exc}", file=sys.stderr)
        return 1
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            request = json.loads(line)
        except (json.JSONDecodeError, RecursionError):
            response = error(None, -32700, "Parse error")
        else:
            response = server.handle(request)
        if response is not None:
            print(json.dumps(response), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

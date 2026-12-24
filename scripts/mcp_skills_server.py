#!/usr/bin/env python3
"""Minimal SEP-2640 (skills over MCP) stdio JSON-RPC server for AET skills."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
AUTHORITY = "agent-engineering-toolkit"
PROTOCOL_VERSION = "2025-06-18"
TTL_MS = 300000


def parse_description(text: str) -> str:
    for line in text.splitlines():
        if line.startswith("description:"):
            raw = line.split(":", 1)[1].strip()
            try:
                return json.loads(raw)
            except json.JSONDecodeError:
                return raw.strip("'\"")
    return ""


def skill_uri(name: str, rel: str = "SKILL.md") -> str:
    return f"skill://{AUTHORITY}/{name}/{rel}"


def resolve(uri: str) -> Path:
    prefix = f"skill://{AUTHORITY}/"
    if not uri.startswith(prefix):
        raise ValueError("unknown URI scheme or authority")
    rel = uri[len(prefix):]
    path = (SKILLS / rel).resolve()
    if not path.is_relative_to(SKILLS.resolve()) or not path.is_file():
        raise ValueError("unknown or unsafe skill resource")
    return path


def list_skills() -> list[dict]:
    items = []
    for folder in sorted(p for p in SKILLS.iterdir() if p.is_dir()):
        entry = folder / "SKILL.md"
        if not entry.is_file():
            continue
        data = entry.read_bytes()
        items.append({
            "name": folder.name,
            "description": parse_description(data.decode("utf-8")),
            "uri": skill_uri(folder.name),
            "digest": "sha256:" + hashlib.sha256(data).hexdigest(),
            "ttlMs": TTL_MS,
            "cacheScope": "workspace",
        })
    return items


def get_skill(name: str) -> dict:
    folder = SKILLS / name
    if "/" in name or "\\" in name or not (folder / "SKILL.md").is_file():
        raise ValueError(f"unknown skill: {name}")
    refs = sorted(
        skill_uri(name, p.relative_to(folder).as_posix())
        for p in (folder / "references").rglob("*") if p.is_file()
    ) if (folder / "references").is_dir() else []
    return {
        "name": name,
        "uri": skill_uri(name),
        "content": (folder / "SKILL.md").read_text(encoding="utf-8"),
        "references": refs,
    }


def handle(request: dict) -> dict | None:
    method = request.get("method")
    params = request.get("params") or {}
    rid = request.get("id")
    if rid is None:
        return None
    try:
        if method == "initialize":
            result = {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"resources": {}, "experimental": {"io.modelcontextprotocol/skills": {}}},
                "serverInfo": {"name": "aet-skills", "version": "2.0.0"},
            }
        elif method == "skills/list":
            result = {"skills": list_skills()}
        elif method == "skills/get":
            result = get_skill(str(params.get("name", "")))
        elif method == "resources/read":
            uri = str(params.get("uri", ""))
            result = {"contents": [{"uri": uri, "mimeType": "text/markdown",
                                    "text": resolve(uri).read_text(encoding="utf-8")}]}
        else:
            return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"method not found: {method}"}}
    except ValueError as exc:
        return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32602, "message": str(exc)}}
    return {"jsonrpc": "2.0", "id": rid, "result": result}


def main() -> int:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError:
            response = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
        else:
            response = handle(request) if isinstance(request, dict) else None
        if response is not None:
            sys.stdout.write(json.dumps(response) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

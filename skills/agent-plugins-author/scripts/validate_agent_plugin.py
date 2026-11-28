#!/usr/bin/env python3
"""Deterministic production 1.0 manifest and package-structure checks."""
import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

PREFIX = "https://agent-plugins.org/schemas/1.0.0/"
FIELDS = {"$schema", "name", "version", "description", "author", "homepage",
          "repository", "license", "keywords", "extensions"}
NAME = re.compile(r"(?!.*(?:--|\.\.))[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?")
SKIP = {".git", "dist", "build", "__pycache__", ".venv", ".agent-evaluation"}


def pairs(items):
    output = {}
    for key, value in items:
        if key in output:
            raise ValueError("duplicate JSON key: " + key)
        output[key] = value
    return output


def reject_constant(value):
    raise ValueError("nonfinite JSON constant: " + value)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=pairs,
                      parse_constant=reject_constant)


def string_map(value):
    return isinstance(value, dict) and all(isinstance(v, str) for v in value.values())


def safe_config_map(value):
    # Credential-like fields must be runtime placeholders, not literal credentials.
    if not string_map(value):
        return False
    for key, item in value.items():
        if re.search(r"(?i)(authorization|token|secret|password|api[-_]?key|credential|cookie)", key):
            if not re.fullmatch(r"(?:Bearer )?\$\{[A-Za-z_][A-Za-z0-9_]*\}", item):
                return False
    return True


def mcp_errors(root, data):
    errors = []
    if not isinstance(data, dict) or set(data) != {"$schema", "mcpServers"} or data.get("$schema") != PREFIX + "mcp.schema.json":
        return ["invalid MCP 1.0 envelope"]
    if not isinstance(data["mcpServers"], dict):
        return ["mcpServers must be an object"]
    for name, server in data["mcpServers"].items():
        if not isinstance(server, dict):
            errors.append(name + ": invalid MCP server")
            continue
        kind = server.get("type")
        if kind == "stdio":
            if set(server) - {"type", "command", "args", "env", "cwd"}:
                errors.append(name + ": unsupported stdio fields")
            command = server.get("command")
            if not isinstance(command, str) or not command.strip():
                errors.append(name + ": missing command")
            elif command.startswith("./"):
                target = root / command[2:]
                if not target.resolve().is_relative_to(root) or not target.is_file():
                    errors.append(name + ": unsafe or missing command path")
            elif "/" in command or "\\" in command:
                errors.append(name + ": command must be a bare executable or plugin-relative file")
            if "args" in server and (not isinstance(server["args"], list) or
                    not all(isinstance(x, str) for x in server["args"])):
                errors.append(name + ": args must be strings")
            if "env" in server and (not safe_config_map(server["env"]) or
                    set(server["env"]) & {"PLUGIN_ROOT", "PLUGIN_DATA"}):
                errors.append(name + ": invalid or credential-bearing environment")
            if "cwd" in server:
                cwd = server["cwd"]
                if not isinstance(cwd, str) or not re.match(r"^(?:\./|\$\{PLUGIN_(?:ROOT|DATA)\}(?:/|$))", cwd):
                    errors.append(name + ": invalid cwd")
                elif ".." in cwd.replace("\\", "/").split("/"):
                    errors.append(name + ": escaping cwd")
                elif cwd.startswith("./") and not (root / cwd[2:]).resolve().is_relative_to(root):
                    errors.append(name + ": escaping cwd")
        elif kind in ("streamable-http", "sse"):
            if set(server) - {"type", "url", "headers"}:
                errors.append(name + ": unsupported remote fields")
            url = server.get("url")
            if not isinstance(url, str) or not url.strip():
                errors.append(name + ": missing endpoint URL")
            else:
                try:
                    parsed = urlsplit(url)
                    if parsed.scheme not in ("https", "http") or not parsed.hostname or parsed.username or parsed.password:
                        errors.append(name + ": invalid or credential-bearing endpoint URL")
                except ValueError:
                    errors.append(name + ": invalid endpoint URL")
            if "headers" in server and not safe_config_map(server["headers"]):
                errors.append(name + ": invalid or credential-bearing headers")
        else:
            errors.append(name + ": unsupported transport")
    return errors


def validate(root):
    errors, warnings = [], []
    root = root.resolve()
    manifest = root / "plugin.json"
    if not manifest.is_file() or manifest.is_symlink():
        return ["missing or unsafe plugin.json"], warnings
    try:
        data = read_json(manifest)
    except (ValueError, OSError) as exc:
        return ["invalid plugin.json: " + str(exc)], warnings
    if not isinstance(data, dict):
        return ["plugin.json must be an object"], warnings
    if set(data) - FIELDS:
        errors.append("nonportable manifest fields: " + ", ".join(sorted(set(data) - FIELDS)))
    if data.get("$schema") != PREFIX + "plugin.schema.json":
        errors.append("production manifest must declare Agent Plugins 1.0.0")
    name = data.get("name")
    if not isinstance(name, str) or len(name) > 64 or not NAME.fullmatch(name):
        errors.append("invalid plugin name")
    for key in ("version", "description", "homepage", "repository", "license"):
        if key in data and not isinstance(data[key], str):
            errors.append(key + " must be a string")
    if "author" in data and (not string_map(data["author"]) or set(data["author"]) - {"name", "email", "url"}):
        errors.append("invalid author")
    if "keywords" in data and (not isinstance(data["keywords"], list) or
            not all(isinstance(x, str) for x in data["keywords"])):
        errors.append("keywords must be strings")
    if "extensions" in data and (not isinstance(data["extensions"], dict) or
            not all(isinstance(v, dict) for v in data["extensions"].values())):
        errors.append("extensions must contain namespace objects")
    skills = root / "skills"
    if skills.exists() and (not skills.is_dir() or skills.is_symlink()):
        errors.append("invalid skills directory")
    elif skills.is_dir():
        for folder in sorted(p for p in skills.iterdir() if p.is_dir() or p.is_symlink()):
            if folder.is_symlink() or not (folder / "SKILL.md").is_file() or (folder / "SKILL.md").is_symlink():
                errors.append(folder.name + ": missing or unsafe SKILL.md")
    else:
        warnings.append("no skills component (allowed for other plugin component types)")
    mcp = root / "mcp.json"
    if mcp.exists() or mcp.is_symlink():
        if not mcp.is_file() or mcp.is_symlink():
            errors.append("invalid mcp.json path")
        else:
            try:
                errors.extend(mcp_errors(root, read_json(mcp)))
            except (ValueError, OSError) as exc:
                errors.append("invalid mcp.json: " + str(exc))
    if (root / "hooks.json").exists() or (root / "hooks.json").is_symlink():
        errors.append("portable root hooks are not part of production 1.0.0")
    for path in root.rglob("*"):
        rel = path.relative_to(root)
        if any(part in SKIP for part in rel.parts):
            continue
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            errors.append("unsafe package path: " + rel.as_posix())
        if path.is_file() and (path.name == ".env" or path.name.startswith(".env.") or
                              path.suffix.lower() in {".pem", ".key", ".p12", ".pfx"}):
            errors.append("sensitive package path: " + rel.as_posix())
    return errors, warnings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", default=".")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    root = Path(args.root).resolve()
    errors, warnings = validate(root)
    result = {"status": "FAIL" if errors else "PASS", "root": str(root), "errors": errors,
              "warnings": warnings, "evidence_boundary": "source-only; full normative and host conformance separate"}
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print("Agent Plugin validation:", result["status"])
        for label, values in (("ERROR", errors), ("WARN", warnings)):
            for value in values:
                print(label + ":", value)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())

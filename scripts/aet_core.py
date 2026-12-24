#!/usr/bin/env python3
"""Unified zero-dependency core for AET v2.0 validation, YAML parsing, and AST helpers."""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

MARKETPLACE_PREFIX = "https://agent-plugins.org/schemas/1.0.0/"
RUNTIME_PROFILE = Path("profiles/portable-1.1")
SCHEMA_VERSION = "1.1.0"
PREFIX = f"https://agent-plugins.org/schemas/{SCHEMA_VERSION}/"
MANIFEST_FIELDS = frozenset({
    "$schema", "name", "version", "description", "author", "homepage",
    "repository", "license", "keywords", "extensions",
})
MANIFEST_1_1_FIELDS = frozenset({"displayName", "privacyPolicyUrl", "termsOfServiceUrl"})
SKILL_FIELDS = frozenset({
    "name", "description", "license", "compatibility", "metadata", "allowed-tools",
})
IMPLICIT_SKILLS = frozenset({"software-craft", "python-engineering-harness"})
EXPLICIT_SKILLS = frozenset({"margos", "rethinking", "agent-plugins-author", "repo-sculptor"})
ALL_SKILLS = IMPLICIT_SKILLS | EXPLICIT_SKILLS
EXPECTED_COPILOT_AGENTS = frozenset({
    "margos-scout.agent.md",
    "margos-worker.agent.md",
    "margos-verifier.agent.md",
    "margos-critic.agent.md",
})
PLUGIN_NAME_RE = re.compile(r"(?!.*(?:--|\.\.))[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?")
SKILL_NAME_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
FM_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---(?:\r?\n|\Z)", re.S)
SKIP_DIRS = frozenset({".git", "dist", "build", "__pycache__", ".venv", ".agent-evaluation"})
PLACEHOLDER_RE = re.compile(r"\$\{PLUGIN_(?:ROOT|DATA)\}")
HOOK_EVENTS = frozenset({
    "SessionStart", "PreToolUse", "PostToolUse", "Stop", "UserPromptSubmit",
})
SECRET_KEY_RE = re.compile(r"(?i)(authorization|token|secret|password|api[-_]?key|credential|cookie)")
PLACEHOLDER_VALUE_RE = re.compile(r"(?:Bearer )?\$\{[A-Za-z_][A-Za-z0-9_]*\}")
TIER1_TOKEN_LIMIT = 120
TIER2_TOKEN_LIMIT = 5000
TIER2_TOKEN_TARGET = 2500

# Construct sensitive markers dynamically so this source file never trips its own scan.
_SENSITIVE_MARKERS = (
    "C:\\" + "Users\\" + "onder",
    "/home/" + "onder/",
    "BEGIN OPENSSH " + "PRIVATE KEY",
    "ghp" + "_",
    "sk-" + "proj-",
)


class Unverified(ValueError):
    """Raised when input cannot be verified by the offline parser."""


def estimate_tokens(text: str) -> int:
    stripped = text.strip()
    if not stripped:
        return 0
    return max(1, (len(stripped) + 3) // 4)


def _unique_pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
    output: dict[str, Any] = {}
    for key, value in items:
        if key in output:
            raise ValueError(f"duplicate JSON key: {key}")
        output[key] = value
    return output


def _reject_constant(value: str) -> None:
    raise ValueError(f"nonfinite JSON constant: {value}")


def read_json(path: Path) -> Any:
    return json.loads(
        path.read_text(encoding="utf-8"),
        object_pairs_hook=_unique_pairs,
        parse_constant=_reject_constant,
    )


def _string_map(value: Any) -> bool:
    return isinstance(value, dict) and all(isinstance(k, str) and isinstance(v, str) for k, v in value.items())


def _safe_config_map(value: Any) -> bool:
    if not _string_map(value):
        return False
    for key, item in value.items():
        if SECRET_KEY_RE.search(key) and not PLACEHOLDER_VALUE_RE.fullmatch(item):
            return False
    return True


class FrontmatterParser:
    """Deterministic zero-dependency YAML frontmatter parser.

    Supports plain/quoted scalars, folded/literal block scalars (>, >-, |, |-),
    inline flow lists, block lists, and indentation-nested mappings.
    """

    @classmethod
    def split(cls, text: str) -> tuple[str, str]:
        match = FM_RE.match(text)
        if not match:
            raise ValueError("missing YAML frontmatter")
        return match.group(1), text[match.end():]

    @classmethod
    def parse(cls, text: str) -> dict[str, Any]:
        block, _ = cls.split(text)
        result = cls.parse_yaml_block(block)
        if not isinstance(result, dict):
            raise ValueError("frontmatter must be a mapping")
        return result

    @classmethod
    def parse_yaml_block(cls, block: str) -> Any:
        lines = block.splitlines()
        parsed, idx = cls._parse_mapping(lines, 0, 0)
        while idx < len(lines) and (not lines[idx].strip() or lines[idx].lstrip().startswith("#")):
            idx += 1
        if idx < len(lines):
            raise ValueError(f"unexpected YAML content at line {idx + 1}: {lines[idx]!r}")
        return parsed

    @staticmethod
    def _indent_of(line: str) -> int:
        prefix = line[: len(line) - len(line.lstrip(" "))]
        if "\t" in line[: len(line) - len(line.lstrip())]:
            raise ValueError("tabs are not allowed in YAML indentation")
        return len(prefix)

    @staticmethod
    def _strip_comment(raw: str) -> str:
        in_single = False
        in_double = False
        escaped = False
        for i, ch in enumerate(raw):
            if escaped:
                escaped = False
                continue
            if ch == "\\" and in_double:
                escaped = True
                continue
            if ch == "'" and not in_double:
                in_single = not in_single
            elif ch == '"' and not in_single:
                in_double = not in_double
            elif ch == "#" and not in_single and not in_double and (i == 0 or raw[i - 1].isspace()):
                return raw[:i].rstrip()
        return raw.rstrip()

    @classmethod
    def _parse_scalar(cls, raw: str) -> Any:
        value = cls._strip_comment(raw.strip())
        if not value:
            return ""
        if value[0] in "&*!":
            raise ValueError(f"unsupported YAML syntax: {value!r}")
        if value.startswith('"'):
            parsed = json.loads(value)
            if not isinstance(parsed, str):
                raise ValueError("expected string scalar")
            return parsed
        if value.startswith("'") and value.endswith("'") and len(value) >= 2:
            return value[1:-1].replace("''", "'")
        if value.startswith("[") and value.endswith("]"):
            inner = value[1:-1].strip()
            if not inner:
                return []
            return [cls._parse_scalar(item) for item in cls._split_flow_items(inner)]
        if value.startswith("{") and value.endswith("}"):
            inner = value[1:-1].strip()
            if not inner:
                return {}
            out: dict[str, Any] = {}
            for pair in cls._split_flow_items(inner):
                if ":" not in pair:
                    raise ValueError(f"invalid flow mapping entry: {pair!r}")
                k, v = pair.split(":", 1)
                key = str(cls._parse_scalar(k))
                if key in out:
                    raise ValueError(f"duplicate YAML key: {key}")
                out[key] = cls._parse_scalar(v)
            return out
        low = value.casefold()
        if low == "true":
            return True
        if low == "false":
            return False
        if low in {"null", "~"}:
            return None
        if re.fullmatch(r"[-+]?\d+", value):
            return int(value)
        if re.fullmatch(r"[-+]?\d+\.\d+", value):
            return float(value)
        if ": " in value:
            raise ValueError(f"ambiguous plain scalar containing ': ': {value!r}")
        return value

    @staticmethod
    def _split_flow_items(inner: str) -> list[str]:
        items: list[str] = []
        buf: list[str] = []
        depth = 0
        in_single = False
        in_double = False
        escaped = False
        for ch in inner:
            if escaped:
                buf.append(ch)
                escaped = False
                continue
            if ch == "\\" and in_double:
                buf.append(ch)
                escaped = True
                continue
            if ch == "'" and not in_double:
                in_single = not in_single
            elif ch == '"' and not in_single:
                in_double = not in_double
            elif not in_single and not in_double:
                if ch in "[{":
                    depth += 1
                elif ch in "]}":
                    depth -= 1
                elif ch == "," and depth == 0:
                    items.append("".join(buf).strip())
                    buf = []
                    continue
            buf.append(ch)
        if buf:
            items.append("".join(buf).strip())
        return items

    @classmethod
    def _parse_block_scalar(cls, lines: list[str], idx: int, parent_indent: int, indicator: str) -> tuple[str, int]:
        folded = indicator.startswith(">")
        strip_chomp = indicator.endswith("-")
        collected: list[str] = []
        block_indent: int | None = None
        while idx < len(lines):
            line = lines[idx]
            if not line.strip():
                collected.append("")
                idx += 1
                continue
            indent = cls._indent_of(line)
            if indent <= parent_indent:
                break
            if block_indent is None:
                block_indent = indent
            elif indent < block_indent:
                raise ValueError(f"inconsistent block scalar indentation at line {idx + 1}")
            collected.append(line[block_indent:])
            idx += 1
        while collected and collected[-1] == "" and strip_chomp:
            collected.pop()
        if not folded:
            text = "\n".join(collected)
            return text if strip_chomp else text + ("\n" if collected else ""), idx
        paragraphs: list[str] = []
        current: list[str] = []
        for item in collected:
            if item == "":
                if current:
                    paragraphs.append(" ".join(current))
                    current = []
                paragraphs.append("")
            else:
                current.append(item.strip())
        if current:
            paragraphs.append(" ".join(current))
        parts: list[str] = []
        for para in paragraphs:
            if para == "":
                parts.append("\n")
            else:
                if parts and parts[-1] != "\n":
                    parts.append("\n")
                parts.append(para)
        text = "".join(parts)
        if not strip_chomp and collected:
            text += "\n"
        return text, idx

    @classmethod
    def _parse_list(cls, lines: list[str], idx: int, base_indent: int) -> tuple[list[Any], int]:
        items: list[Any] = []
        while idx < len(lines):
            line = lines[idx]
            if not line.strip() or line.lstrip().startswith("#"):
                idx += 1
                continue
            indent = cls._indent_of(line)
            if indent < base_indent:
                break
            if indent > base_indent:
                raise ValueError(f"unexpected indentation in YAML list at line {idx + 1}")
            stripped = line[indent:]
            if not (stripped == "-" or stripped.startswith("- ")):
                break
            rest = stripped[2:].strip() if stripped.startswith("- ") else ""
            idx += 1
            if not rest:
                next_idx = idx
                while next_idx < len(lines) and (not lines[next_idx].strip() or lines[next_idx].lstrip().startswith("#")):
                    next_idx += 1
                if next_idx < len(lines) and cls._indent_of(lines[next_idx]) > base_indent:
                    child_indent = cls._indent_of(lines[next_idx])
                    if lines[next_idx][child_indent:].startswith("- ") or lines[next_idx][child_indent:] == "-":
                        child, idx = cls._parse_list(lines, next_idx, child_indent)
                    else:
                        child, idx = cls._parse_mapping(lines, next_idx, child_indent)
                    items.append(child)
                else:
                    items.append(None)
            elif rest in {">", ">-", "|", "|-"}:
                val, idx = cls._parse_block_scalar(lines, idx, base_indent, rest)
                items.append(val)
            else:
                items.append(cls._parse_scalar(rest))
        return items, idx

    @classmethod
    def _parse_mapping(cls, lines: list[str], idx: int, base_indent: int) -> tuple[dict[str, Any], int]:
        result: dict[str, Any] = {}
        while idx < len(lines):
            line = lines[idx]
            if not line.strip() or line.lstrip().startswith("#"):
                idx += 1
                continue
            indent = cls._indent_of(line)
            if indent < base_indent:
                break
            if indent > base_indent:
                raise ValueError(f"unexpected YAML indentation at line {idx + 1}: {line!r}")
            stripped = line[indent:]
            match = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_-]*):(?:\s+(.*))?", stripped)
            if not match:
                raise ValueError(f"invalid YAML mapping line {idx + 1}: {stripped!r}")
            key = match.group(1)
            if key in result:
                raise ValueError(f"duplicate metadata key: {key}")
            raw_val = (match.group(2) or "").strip()
            idx += 1
            if raw_val in {">", ">-", "|", "|-"}:
                val, idx = cls._parse_block_scalar(lines, idx, base_indent, raw_val)
                result[key] = val
            elif not raw_val:
                next_idx = idx
                while next_idx < len(lines) and (not lines[next_idx].strip() or lines[next_idx].lstrip().startswith("#")):
                    next_idx += 1
                if next_idx < len(lines) and cls._indent_of(lines[next_idx]) > base_indent:
                    child_indent = cls._indent_of(lines[next_idx])
                    child_stripped = lines[next_idx][child_indent:]
                    if child_stripped == "-" or child_stripped.startswith("- "):
                        val, idx = cls._parse_list(lines, next_idx, child_indent)
                    else:
                        val, idx = cls._parse_mapping(lines, next_idx, child_indent)
                    result[key] = val
                else:
                    result[key] = None
            else:
                result[key] = cls._parse_scalar(raw_val)
        return result, idx


def _check_plugin_root_arg(root: Path, value: str, label: str, errors: list[str]) -> None:
    normalized = value.replace("\\", "/")
    if ".." in normalized.split("/"):
        errors.append(f"{label}: escaping path traversal in argument: {value}")
        return
    if value.startswith("${PLUGIN_ROOT}/"):
        rel = value.removeprefix("${PLUGIN_ROOT}/")
        target = root / rel
        if target.is_symlink() or not target.resolve().is_relative_to(root) or not target.is_file():
            errors.append(f"{label}: missing or unsafe PLUGIN_ROOT target: {rel}")


class PluginSchemaValidator:
    """Local 1.0/1.1 schema subset plus stricter AET filesystem/config policy.

    Native extensions are opaque namespace objects, not portable semantics.
    Use pinned published schemas separately for full JSON Schema validation.
    """

    @staticmethod
    def _extension_map(value: Any) -> bool:
        return isinstance(value, dict) and all(isinstance(v, dict) for v in value.values())

    @classmethod
    def mcp_errors(cls, root: Path, data: Any, expected_prefix: str | None = None) -> list[str]:
        errors: list[str] = []
        root = root.resolve()
        if (
            not isinstance(data, dict)
            or set(data) != {"$schema", "mcpServers"}
            or data.get("$schema") not in {base + "mcp.schema.json" for base in (MARKETPLACE_PREFIX, PREFIX)}
        ):
            return ["invalid Agent Plugins MCP envelope"]
        schema = data["$schema"]
        if expected_prefix is not None and schema != expected_prefix + "mcp.schema.json":
            return ["MCP schema must match manifest schema version"]
        runtime = schema == PREFIX + "mcp.schema.json"
        extension_fields = {"extensions"} if runtime else set()
        if not isinstance(data["mcpServers"], dict):
            return ["mcpServers must be an object"]
        for name, server in data["mcpServers"].items():
            if not isinstance(server, dict):
                errors.append(f"{name}: invalid MCP server")
                continue
            kind = server.get("type")
            if runtime and "extensions" in server and not cls._extension_map(server["extensions"]):
                errors.append(f"{name}: extensions must contain namespace objects")
            if kind == "stdio":
                if set(server) - ({"type", "command", "args", "env", "cwd"} | extension_fields):
                    errors.append(f"{name}: unsupported stdio fields")
                command = server.get("command")
                if not isinstance(command, str) or not command.strip():
                    errors.append(f"{name}: missing command")
                elif PLACEHOLDER_RE.search(command):
                    errors.append(f"{name}: command must not use PLUGIN_ROOT/PLUGIN_DATA expansion")
                elif command.startswith("./"):
                    target = root / command[2:]
                    if not target.resolve().is_relative_to(root) or not target.is_file():
                        errors.append(f"{name}: unsafe or missing command path")
                elif "/" in command or "\\" in command:
                    errors.append(f"{name}: command must be a bare executable or plugin-relative file")
                if "args" in server:
                    if not isinstance(server["args"], list) or not all(isinstance(x, str) for x in server["args"]):
                        errors.append(f"{name}: args must be strings")
                    else:
                        for arg in server["args"]:
                            _check_plugin_root_arg(root, arg, f"{name}: mcp arg", errors)
                if "env" in server and (
                    not _safe_config_map(server["env"])
                    or set(server["env"]) & {"PLUGIN_ROOT", "PLUGIN_DATA"}
                ):
                    errors.append(f"{name}: invalid or credential-bearing environment")
                if "cwd" in server:
                    cwd = server["cwd"]
                    if not isinstance(cwd, str) or not re.match(r"^(?:\./|\$\{PLUGIN_(?:ROOT|DATA)\}(?:/|$))", cwd):
                        errors.append(f"{name}: invalid cwd")
                    elif ".." in cwd.replace("\\", "/").split("/"):
                        errors.append(f"{name}: escaping cwd")
                    elif cwd.startswith("./") and not (root / cwd[2:]).resolve().is_relative_to(root):
                        errors.append(f"{name}: escaping cwd")
            elif kind in ("streamable-http", "sse"):
                if set(server) - ({"type", "url", "headers"} | extension_fields):
                    errors.append(f"{name}: unsupported remote fields")
                url = server.get("url")
                if not isinstance(url, str) or not url.strip():
                    errors.append(f"{name}: missing endpoint URL")
                else:
                    try:
                        parsed = urlsplit(url)
                        if (
                            parsed.scheme not in ("https", "http")
                            or not parsed.hostname
                            or parsed.username
                            or parsed.password
                        ):
                            errors.append(f"{name}: invalid or credential-bearing endpoint URL")
                    except ValueError:
                        errors.append(f"{name}: invalid endpoint URL")
                if "headers" in server and not _safe_config_map(server["headers"]):
                    errors.append(f"{name}: invalid or credential-bearing headers")
            else:
                errors.append(f"{name}: unsupported transport")
        return errors

    @classmethod
    def hooks_errors(cls, root: Path, data: Any) -> list[str]:
        errors: list[str] = []
        root = root.resolve()
        if not isinstance(data, dict) or set(data) != {"$schema", "hooks"}:
            return [f"hooks.json must contain only '$schema' and 'hooks' keys for Agent Plugins {SCHEMA_VERSION}"]
        if data.get("$schema") != PREFIX + "hooks.schema.json":
            errors.append(f"hooks.json must declare Agent Plugins {SCHEMA_VERSION} hooks schema")
        hooks = data.get("hooks")
        if not isinstance(hooks, dict):
            errors.append("hooks must be an object")
            return errors
        for event_name, handlers in hooks.items():
            if event_name not in HOOK_EVENTS:
                errors.append(f"unsupported hook event: {event_name}")
            if not isinstance(handlers, list) or not handlers:
                errors.append(f"{event_name}: handlers must be a non-empty list")
                continue
            for idx, handler in enumerate(handlers):
                label = f"{event_name}[{idx}]"
                if not isinstance(handler, dict):
                    errors.append(f"{label}: handler must be an object")
                    continue
                if set(handler) - {"command", "args", "extensions"}:
                    errors.append(f"{label}: unsupported handler fields")
                command = handler.get("command")
                if not isinstance(command, str) or not command.strip():
                    errors.append(f"{label}: missing command")
                elif PLACEHOLDER_RE.search(command):
                    errors.append(f"{label}: command must not contain PLUGIN_ROOT or PLUGIN_DATA placeholders")
                elif command.startswith("./"):
                    target = root / command[2:]
                    if target.is_symlink() or not target.resolve().is_relative_to(root) or not target.is_file():
                        errors.append(f"{label}: missing or escaping command path: {command}")
                elif "/" in command or "\\" in command:
                    errors.append(f"{label}: command must be a bare executable or plugin-relative file")
                if "args" in handler:
                    args = handler["args"]
                    if not isinstance(args, list) or not all(isinstance(x, str) for x in args):
                        errors.append(f"{label}: args must be a list of strings")
                    else:
                        for arg in args:
                            _check_plugin_root_arg(root, arg, label, errors)
                if "extensions" in handler and not cls._extension_map(handler["extensions"]):
                    errors.append(f"{label}: extensions must contain namespace objects")
        return errors

    @classmethod
    def validate(cls, root: Path) -> tuple[list[str], list[str]]:
        errors: list[str] = []
        warnings: list[str] = []
        root = root.resolve()
        manifest = root / "plugin.json"
        if not manifest.is_file() or manifest.is_symlink():
            return ["missing or unsafe plugin.json"], warnings
        try:
            data = read_json(manifest)
        except (ValueError, OSError) as exc:
            return [f"invalid plugin.json: {exc}"], warnings
        if not isinstance(data, dict):
            return ["plugin.json must be an object"], warnings
        schema = data.get("$schema")
        if schema == MARKETPLACE_PREFIX + "plugin.schema.json":
            expected_prefix = MARKETPLACE_PREFIX
        elif schema == PREFIX + "plugin.schema.json":
            expected_prefix = PREFIX
        else:
            expected_prefix = None
            errors.append("unsupported Agent Plugins manifest schema")
        extra_fields = MANIFEST_1_1_FIELDS if expected_prefix == PREFIX else set()
        unexpected = set(data) - (MANIFEST_FIELDS | extra_fields)
        if unexpected:
            errors.append("nonportable manifest fields: " + ", ".join(sorted(unexpected)))
        name = data.get("name")
        if not isinstance(name, str) or len(name) > 64 or not PLUGIN_NAME_RE.fullmatch(name):
            errors.append("invalid plugin name")
        for key in ("version", "description", "homepage", "repository", "license", *sorted(extra_fields)):
            if key in data and not isinstance(data[key], str):
                errors.append(f"{key} must be a string")
        if "author" in data and (not _string_map(data["author"]) or set(data["author"]) - {"name", "email", "url"}):
            errors.append("invalid author")
        if "keywords" in data and (
            not isinstance(data["keywords"], list) or not all(isinstance(x, str) for x in data["keywords"])
        ):
            errors.append("keywords must be strings")
        if "extensions" in data and (
            not cls._extension_map(data["extensions"])
        ):
            errors.append("extensions must contain namespace objects")
        skills = root / "skills"
        if skills.exists() and (not skills.is_dir() or skills.is_symlink()):
            errors.append("invalid skills directory")
        elif skills.is_dir():
            for folder in sorted(p for p in skills.iterdir() if p.is_dir() or p.is_symlink()):
                if folder.is_symlink() or not (folder / "SKILL.md").is_file() or (folder / "SKILL.md").is_symlink():
                    errors.append(f"{folder.name}: missing or unsafe SKILL.md")
        else:
            warnings.append("no skills component (allowed for other plugin component types)")
        mcp = root / "mcp.json"
        if mcp.exists() or mcp.is_symlink():
            if not mcp.is_file() or mcp.is_symlink():
                errors.append("invalid mcp.json path")
            else:
                try:
                    errors.extend(cls.mcp_errors(root, read_json(mcp), expected_prefix))
                except (ValueError, OSError) as exc:
                    errors.append(f"invalid mcp.json: {exc}")
        hooks = root / "hooks.json"
        if hooks.exists() or hooks.is_symlink():
            if data.get("$schema") == MARKETPLACE_PREFIX + "plugin.schema.json":
                errors.append("portable hooks require an explicit 1.1 runtime profile")
            elif not hooks.is_file() or hooks.is_symlink():
                errors.append("invalid hooks.json path")
            else:
                try:
                    errors.extend(cls.hooks_errors(root, read_json(hooks)))
                except (ValueError, OSError) as exc:
                    errors.append(f"invalid hooks.json: {exc}")
        for path in root.rglob("*"):
            rel = path.relative_to(root)
            if any(part in SKIP_DIRS for part in rel.parts):
                continue
            if path.is_symlink() or not path.resolve().is_relative_to(root):
                errors.append(f"unsafe package path: {rel.as_posix()}")
            if path.is_file() and (
                path.name == ".env"
                or path.name.startswith(".env.")
                or path.suffix.lower() in {".pem", ".key", ".p12", ".pfx"}
            ):
                errors.append(f"sensitive package path: {rel.as_posix()}")
        return errors, warnings


class SkillDesignValidator:
    """Validates skill frontmatter, 3-tier token budgets, and single-level reference links."""

    @classmethod
    def validate(cls, root: Path) -> tuple[list[str], list[str], list[str]]:
        errors: list[str] = []
        warnings: list[str] = []
        unknown: list[str] = []
        skill_root = root / "skills"
        if not skill_root.is_dir():
            return ["missing skills/ directory"], warnings, unknown
        for folder in sorted(p for p in skill_root.iterdir() if p.is_dir() or p.is_symlink()):
            path = folder / "SKILL.md"
            prefix = f"{folder.name}: "
            if folder.is_symlink() or path.is_symlink() or not path.is_file():
                errors.append(prefix + "missing or unsafe SKILL.md")
                continue
            try:
                text = path.read_text(encoding="utf-8")
                _, body = FrontmatterParser.split(text)
                meta = FrontmatterParser.parse(text)
            except Unverified as exc:
                unknown.append(prefix + str(exc))
                continue
            except (OSError, ValueError) as exc:
                errors.append(prefix + str(exc))
                continue
            if not isinstance(meta, dict):
                errors.append(prefix + "metadata must be a mapping")
                continue
            extra = set(meta) - SKILL_FIELDS
            if extra:
                errors.append(prefix + "nonportable metadata fields: " + ", ".join(sorted(extra)))
            name, desc = meta.get("name"), meta.get("description")
            if not isinstance(name, str) or not SKILL_NAME_RE.fullmatch(name) or len(name) > 64 or name != folder.name:
                errors.append(prefix + "name must match directory and portable 1-64 character syntax")
            if not isinstance(desc, str) or not desc.strip() or len(desc) > 1024:
                errors.append(prefix + "description must be a nonempty string of at most 1024 characters")
            else:
                tier1_tokens = estimate_tokens(f"{name or ''} {desc}")
                if tier1_tokens > TIER1_TOKEN_LIMIT:
                    errors.append(prefix + f"Tier 1 metadata exceeds {TIER1_TOKEN_LIMIT} tokens ({tier1_tokens})")
                elif len(desc) < 20:
                    warnings.append(prefix + "review description specificity/context budget")
            for key in ("license", "compatibility", "allowed-tools"):
                if key in meta and not isinstance(meta[key], str):
                    errors.append(prefix + f"{key} must be a string")
            if isinstance(meta.get("compatibility"), str) and not 1 <= len(meta["compatibility"]) <= 500:
                errors.append(prefix + "compatibility must contain 1-500 characters")
            if "metadata" in meta and (
                not isinstance(meta["metadata"], dict)
                or not all(isinstance(k, str) and isinstance(v, str) for k, v in meta["metadata"].items())
            ):
                errors.append(prefix + "metadata must map strings to strings")
            tier2_tokens = estimate_tokens(body)
            if tier2_tokens > TIER2_TOKEN_LIMIT:
                errors.append(prefix + f"Tier 2 SKILL.md body exceeds {TIER2_TOKEN_LIMIT} tokens ({tier2_tokens})")
            elif tier2_tokens > TIER2_TOKEN_TARGET:
                warnings.append(prefix + f"Tier 2 SKILL.md body exceeds target {TIER2_TOKEN_TARGET} tokens ({tier2_tokens})")
            if len(text.splitlines()) > 500:
                warnings.append(prefix + "consider progressive disclosure (over 500 lines)")
            linked_refs: list[Path] = []
            for link in re.findall(r"\]\(((?:\./)?(?:references|scripts|assets)/[^)\s]+)\)", body):
                target = folder / link.split("#", 1)[0]
                if not target.resolve().is_relative_to(folder.resolve()) or target.is_symlink() or not target.is_file():
                    errors.append(prefix + f"broken or escaping local reference: {link}")
                elif target.parent.name == "references" and target.suffix == ".md":
                    linked_refs.append(target)
            for ref_file in linked_refs:
                ref_text = ref_file.read_text(encoding="utf-8")
                chained = re.findall(r"\]\((?:\./)?(?:references/)?([a-zA-Z0-9._-]+\.md)(?:#[^)\s]+)?\)", ref_text)
                if chained:
                    warnings.append(
                        prefix + f"Tier 3 chaining detected in references/{ref_file.name} -> {chained[0]}"
                    )
        return errors, warnings, unknown


def validate_repository(root: Path) -> tuple[list[str], str]:
    root = root.resolve()
    errors: list[str] = []

    def check(cond: bool, msg: str) -> None:
        if not cond:
            errors.append(msg)

    plugin = json.loads((root / "plugin.json").read_text(encoding="utf-8"))
    version = str(plugin.get("version", ""))
    check(plugin.get("license") == "Apache-2.0", "plugin license must be Apache-2.0")
    check(plugin.get("$schema") == MARKETPLACE_PREFIX + "plugin.schema.json", "OpenAI Marketplace source must use 1.0.0")
    check(plugin.get("name") == "agent-engineering-toolkit", "plugin name mismatch")
    check(re.fullmatch(r"\d+\.\d+\.\d+", version) is not None, "plugin version must be semver")
    check((root / "LICENSE").is_file(), "missing LICENSE")
    check(
        plugin.get("extensions", {}).get("com.github.copilot", {}).get("agentsDir") == "com.github.copilot/agents",
        "Copilot extension agentsDir missing",
    )

    skills = {x.name for x in (root / "skills").iterdir() if x.is_dir()}
    check(skills == ALL_SKILLS, f"skill topology mismatch: {sorted(skills)}")
    for name in sorted(ALL_SKILLS):
        skill_dir = root / "skills" / name
        check((skill_dir / "SKILL.md").is_file(), f"{name}: missing SKILL.md")
        meta = skill_dir / "agents/openai.yaml"
        check(meta.is_file(), f"{name}: missing agents/openai.yaml")
        if meta.is_file():
            text = meta.read_text(encoding="utf-8")
            expect = "false" if name in EXPLICIT_SKILLS else "true"
            check(
                re.search(r"allow_implicit_invocation:\s*" + expect + r"\b", text) is not None,
                f"{name}: implicit policy drift",
            )

    codex_manifest = json.loads((root / ".codex-plugin/plugin.json").read_text(encoding="utf-8"))
    for key in ("name", "version", "description", "homepage", "repository", "license"):
        check(plugin.get(key) == codex_manifest.get(key), f"codex parity mismatch: {key}")
    check(
        "keywords" not in codex_manifest,
        "Codex adapter must not override portable keywords. For a Marketplace cache use scripts/validate_installation.py",
    )
    check(codex_manifest.get("skills") == "./skills/", "source Codex skills path must be canonical")
    check(
        all(
            f"AET {version} " in value
            for value in (
                plugin.get("description", ""),
                codex_manifest.get("interface", {}).get("shortDescription", ""),
                codex_manifest.get("interface", {}).get("longDescription", ""),
            )
        ),
        "plugin description version drift",
    )

    listing = codex_manifest.get("interface", {})
    for key, ceiling in (("displayName", 30), ("shortDescription", 30), ("longDescription", 4000),
                         ("developerName", 80)):
        val = listing.get(key)
        check(isinstance(val, str) and 0 < len(val) <= ceiling, f"OpenAI listing {key} exceeds its host budget or is empty")
    prompts = listing.get("defaultPrompt", [])
    check(isinstance(prompts, list) and len(prompts) <= 3 and all(isinstance(p, str) and 0 < len(p) <= 128
                                                                  for p in prompts)
          and len(set(prompts)) == len(prompts), "OpenAI starter prompt count, uniqueness or length")
    for key in ("logo", "composerIcon"):
        check(listing.get(key) == "./assets/aet.svg" and (root / "assets/aet.svg").is_file(),
              f"missing packaged OpenAI {key}")

    pyproject = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    check(pyproject.get("project", {}).get("version") == version, "pyproject version mismatch")
    cff = (root / "CITATION.cff").read_text(encoding="utf-8")
    check(re.search(r"^version:\s*" + re.escape(version) + r"\s*$", cff, re.M) is not None, "CITATION.cff version mismatch")

    prov = json.loads((root / "provenance/imports.json").read_text(encoding="utf-8"))
    check(prov.get("generated_for_release") == version, "provenance release version mismatch")
    check(len(prov.get("imports", [])) >= 3, "provenance imports incomplete for 1.1")

    codex_mkt = json.loads((root / ".agents/plugins/marketplace.json").read_text(encoding="utf-8"))
    centry = codex_mkt.get("plugins", [{}])[0]
    check(centry.get("name") == plugin["name"], "Codex marketplace name mismatch")
    source = centry.get("source", {})
    check(
        source.get("source") == "url" and source.get("url") == plugin["repository"] + ".git" and source.get("ref") == "main",
        "Codex marketplace source mismatch",
    )
    check(
        centry.get("policy") == {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
        "Codex marketplace policy mismatch",
    )

    copilot_mkt = json.loads((root / ".github/plugin/marketplace.json").read_text(encoding="utf-8"))
    gentry = copilot_mkt.get("plugins", [{}])[0]
    check(
        gentry.get("name") == plugin["name"] and gentry.get("version") == version,
        "Copilot marketplace identity mismatch",
    )
    check(gentry.get("source") == ".", "Copilot marketplace source must be repository root")
    check(gentry.get("strict") is True, "Copilot marketplace must keep strict Agent Plugins validation")
    check(gentry.get("license") == "Apache-2.0", "Copilot marketplace license mismatch")
    check(gentry.get("keywords") == plugin.get("keywords"), "Copilot marketplace keywords must come from portable manifest")

    plugin_errors, _ = PluginSchemaValidator.validate(root)
    errors.extend(plugin_errors)
    for name in ("hooks.json", "mcp.json", ".mcp.json", "hooks/hooks.json"):
        check(not (root / name).exists(), f"runtime discovery must be opt-in, not in the Marketplace root: {name}")
    for name, validator in (("hooks.json", PluginSchemaValidator.hooks_errors),
                            ("mcp.json", PluginSchemaValidator.mcp_errors)):
        try:
            errors.extend(validator(root, read_json(root / RUNTIME_PROFILE / name)))
        except (OSError, ValueError) as exc:
            errors.append(f"invalid optional runtime component {name}: {exc}")
    check(plugin.get("extensions", {}).get("com.openai") == {"interface": codex_manifest.get("interface")},
          "OpenAI portable presentation and compatibility adapter differ")
    check((root / "scripts/mcp_skills_server.py").is_file(), "SEP-2640 scripts/mcp_skills_server.py missing")

    agent_root = root / "com.github.copilot/agents"
    check(agent_root.is_dir(), "Copilot MARGOS agent namespace missing")
    if agent_root.is_dir():
        check(
            {x.name for x in agent_root.glob("*.agent.md")} == EXPECTED_COPILOT_AGENTS,
            "Copilot MARGOS agent set mismatch",
        )

    readme = (root / "README.md").read_text(encoding="utf-8")
    check("actions/workflows/ci.yml/badge.svg" in readme, "README CI badge missing")

    try:
        tracked = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-z", "--", ".agent-evaluation"],
            check=True,
            capture_output=True,
        ).stdout
        check(not tracked, "private evaluation evidence must not be tracked")
    except (OSError, subprocess.CalledProcessError):
        pass

    self_path = Path(__file__).resolve()
    for f in root.rglob("*"):
        rel = f.relative_to(root)
        if not f.is_file() or any(part in SKIP_DIRS for part in rel.parts) or f.suffix.lower() == ".zip":
            continue
        if f.resolve() == self_path:
            continue
        if f.name == ".env" or f.suffix.lower() in {".pem", ".key", ".p12", ".pfx"}:
            errors.append(f"unsafe tracked file: {rel}")
        if f.stat().st_size < 2_000_000:
            try:
                text = f.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            for bad in _SENSITIVE_MARKERS:
                if bad in text:
                    errors.append(f"private/sensitive marker {bad!r} in {rel}")
            if "Proprietary" in text and rel.as_posix() != "provenance/imports.json":
                errors.append(f"proprietary marker in public source: {rel}")

    app = (root / "docs/CODEX_FOR_OSS_APPLICATION.md").read_text(encoding="utf-8")
    for heading in ("Why this repository qualifies", "API credits", "Anything else"):
        m = re.search(r"## " + re.escape(heading) + r".*?\n\n(.*?)(?=\n\n## |\Z)", app, re.S)
        if m:
            body = " ".join(
                line.strip() for line in m.group(1).splitlines() if line.strip() and not line.startswith("#")
            )
            check(len(body) <= 500, f"application draft exceeds 500 chars: {heading} ({len(body)})")

    return errors, version


def validate_host_adapters(root: Path) -> list[str]:
    root = root.resolve()
    sys_path_added = False
    scripts_dir = str(root / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
        sys_path_added = True
    try:
        from leaf_contract import validate_leaf
    finally:
        if sys_path_added and scripts_dir in sys.path:
            sys.path.remove(scripts_dir)

    margos = root / "skills/margos"
    copilot = root / "com.github.copilot/agents"
    errors: list[str] = []

    def check(cond: bool, msg: str) -> None:
        if not cond:
            errors.append(msg)

    skill = (margos / "SKILL.md").read_text(encoding="utf-8")
    lower = skill.lower()
    policy_text = "\n".join(line for line in lower.splitlines() if "references/host-claude.md" not in line)
    for signal in ("gpt-", "claude", "anthropic", "gemini", "typesafe", "jev"):
        check(signal not in policy_text, f"MARGOS root must stay provider/model agnostic: {signal}")
    for phrase in ("three layers", "policy always outranks reflex", "host-native"):
        check(phrase in lower, f"MARGOS root missing vNext invariant: {phrase}")

    refs = (
        "decision-model.md", "model-routing.md", "policy-layer.md", "reflex-layer.md",
        "reflex-confidence.md", "reflex-provider.md", "execution-layer.md",
        "host-codex.md", "host-claude.md", "host-copilot.md", "host-boundaries.md", "external-effects.md",
    )
    for ref in refs:
        check((margos / "references" / ref).is_file(), f"missing MARGOS reference: {ref}")
        check(f"references/{ref}" in skill, f"MARGOS root does not route {ref}")

    check((margos / "scripts/ast_prescout.py").is_file(), "missing MARGOS 1.3 ast_prescout.py")
    check(
        (margos / "references/sense-before-act-schema.json").is_file(),
        "missing MARGOS 1.3 sense-before-act-schema.json",
    )

    for name in ("question-set-v2.json", "threshold-policy-v2.json"):
        path = margos / "contracts" / name
        check(path.is_file(), f"missing MARGOS contract: {name}")
        if path.is_file():
            try:
                json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                errors.append(f"invalid contract {name}: {exc}")

    question_doc = json.loads((margos / "contracts/question-set-v2.json").read_text(encoding="utf-8"))
    for question in question_doc.get("questions", []):
        check(
            isinstance(question.get("instructions"), str)
            and "`" in question["instructions"]
            and "`state." not in question["instructions"],
            f"question lacks a state-relative structured path: {question.get('id')}",
        )
        if question.get("kind") == "choice":
            check(
                set(question.get("criteria", {})) == set(question.get("choices", [])),
                f"Choice criteria are not exhaustive: {question.get('id')}",
            )
        elif question.get("kind") == "score":
            check(
                len(question.get("criteria", [])) == len(question.get("levels", [])),
                f"Score criteria do not cover levels: {question.get('id')}",
            )
            check(
                "criterion" in question and "instructions" in question,
                f"Score semantics are incomplete: {question.get('id')}",
            )
        elif question.get("kind") == "noul":
            check(
                isinstance(question.get("true"), str) and isinstance(question.get("false"), str),
                f"Noul criteria are incomplete: {question.get('id')}",
            )

    for name in (
        "routing-state-v2.schema.json", "reflex-request-v2.schema.json",
        "reflex-result-v2.schema.json", "route-decision-v1.schema.json",
        "route-receipt-v2.schema.json", "jev-calibration-binding-v2.schema.json",
    ):
        path = margos / "schemas" / name
        check(path.is_file(), f"missing MARGOS schema: {name}")
        if path.is_file():
            try:
                json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                errors.append(f"invalid schema {name}: {exc}")

    kernel = margos / "scripts/margos_decide.py"
    check(kernel.is_file(), "missing deterministic MARGOS decision kernel")
    if kernel.is_file():
        text = kernel.read_text(encoding="utf-8").lower()
        for token in (
            "coordination", "disposition", "computetier", "role", "reflexprovider",
            "margos-pol-001", "decision_authority", "--reflex-provider",
            "ambiguity_escalation", "verification_escalation", "direct_escalation",
            "threshold_policy_sha256", "admit_reflex",
        ):
            check(token in text, f"MARGOS decision kernel missing {token}")
        for forbidden in ("import requests", "import httpx", "urllib.request", "typesafe", "api_key"):
            check(forbidden not in text, f"phase-2 kernel must not add remote provider coupling: {forbidden}")

    adapter = margos / "scripts/margos_reflex_jev.py"
    check(adapter.is_file(), "missing optional Jev Reflex adapter")
    if adapter.is_file():
        text = adapter.read_text(encoding="utf-8")
        check("https://api.typesafe.ai" in text, "Jev adapter default endpoint mismatch")
        check("TYPESAFE_API_KEY" in text, "Jev adapter must read runtime key from environment")
        check("urllib.request" in text, "Jev adapter must remain stdlib-only")
        check(
            "import requests" not in text and "import httpx" not in text,
            "Jev adapter must not add third-party HTTP dependencies",
        )
        for token in ("ROUTING_PROJECTION_VERSION", "CONTEXT_PROJECTION_VERSION", "CALIBRATION_BINDING_VERSION", "candidates["):
            check(token in text, f"Jev adapter missing v2 contract: {token}")
        check("state.candidates[" not in text, "Jev adapter must not emit state-prefixed structured paths")

    check((root / "scripts/benchmark_margos_routing.py").is_file(), "missing MARGOS routing benchmark")
    check((root / "docs/MARGOS_RESEARCH.md").is_file(), "missing MARGOS research record")
    check((root / "docs/MARGOS_EVALUATION.md").is_file(), "missing MARGOS evaluation record")

    routing = (margos / "references/model-routing.md").read_text(encoding="utf-8")
    for token in ("ECONOMY_READ", "BALANCED_EXEC", "FRONTIER_REASONING", "INDEPENDENT_CRITIC", "failed verification"):
        check(token.lower() in routing.lower(), f"model-routing.md missing {token}")
    check("role, not a compute tier" in routing.lower(), "critic role must be separate from compute")
    check("do not escalate merely because" in routing.lower(), "routing must reject keyword/length escalation")

    decision = (margos / "references/decision-model.md").read_text(encoding="utf-8")
    for token in ("DIRECT", "TRANSFER", "DELEGATED", "SERIALIZED", "PROCEED", "FALLBACK_DIRECT", "HALT"):
        check(token in decision, f"decision-model.md missing {token}")

    codex_ref = (margos / "references/host-codex.md").read_text(encoding="utf-8").lower()
    check("native subagent" in codex_ref, "Codex adapter must use native subagents")
    check("mcp server" in codex_ref, "Codex adapter must preserve no-MCP boundary")
    copilot_ref = (margos / "references/host-copilot.md").read_text(encoding="utf-8").lower()
    check("com.github.copilot/agents" in copilot_ref, "Copilot namespace must be documented")
    check("model: auto" in copilot_ref, "Copilot model selection must remain host-owned")

    actual = {p.name for p in copilot.glob("*.agent.md")} if copilot.is_dir() else set()
    check(actual == EXPECTED_COPILOT_AGENTS, f"Copilot MARGOS agents mismatch: {sorted(actual)}")
    for p in sorted(copilot.glob("*.agent.md")):
        try:
            validate_leaf(p.name.removesuffix(".agent.md"), p.read_text(encoding="utf-8"))
        except ValueError as exc:
            errors.append(f"{p.name}: {exc}")

    scout = copilot / "margos-scout.agent.md"
    if scout.is_file():
        check("ast_prescout.py" in scout.read_text(encoding="utf-8"), "margos-scout must reference ast_prescout.py")
    worker = copilot / "margos-worker.agent.md"
    if worker.is_file():
        check("allowed_write_paths" in worker.read_text(encoding="utf-8"), "margos-worker must enforce allowed_write_paths")

    mcp_path = root / RUNTIME_PROFILE / "mcp.json"
    if mcp_path.is_file():
        try:
            mcp_doc = read_json(mcp_path)
            errors.extend(PluginSchemaValidator.mcp_errors(root, mcp_doc))
            servers = mcp_doc.get("mcpServers", {})
            for sname, cfg in servers.items():
                check(cfg.get("type") == "stdio", f"MCP server {sname} must stay local stdio")
        except (ValueError, OSError) as exc:
            errors.append(f"invalid mcp.json: {exc}")

    return errors


def validate_python_harness(root: Path) -> None:
    harness_dir = root / "skills/python-engineering-harness"
    scripts_dir = harness_dir / "scripts"

    def run(*args: Path | str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, *map(str, args)], text=True, capture_output=True, check=True)

    run(scripts_dir / "repo_index.py", harness_dir)
    run(scripts_dir / "impact_analysis.py", "Python", "--root", harness_dir)
    with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False, encoding="utf-8") as fh:
        fh.write("pkg/mod.py:12: failure\n")
        temp_log = Path(fh.name)
    try:
        out = run(scripts_dir / "fault_localize.py", temp_log)
        if "pkg/mod.py" not in out.stdout:
            raise RuntimeError("fault_localize output missing expected module")
    finally:
        temp_log.unlink(missing_ok=True)
    min_audit = scripts_dir / "py_minimize_audit.py"
    if min_audit.is_file():
        audit_out = run(min_audit, "--root", harness_dir, "--format", "json")
        json.loads(audit_out.stdout)


def main_cli(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print("usage: aet_core.py <validate-repo|validate-host-adapters|validate-agent-plugin|validate-skill-design|python-self-test> [args...]", file=sys.stderr)
        return 2
    cmd, rest = args[0], args[1:]
    default_root = Path(__file__).resolve().parents[1]

    if cmd == "validate-repo":
        parser = argparse.ArgumentParser(prog="validate_repository.py")
        parser.add_argument("root", nargs="?", default=str(default_root))
        ns = parser.parse_args(rest)
        errors, version = validate_repository(Path(ns.root))
        if errors:
            print("Repository validation: FAIL")
            for err in errors:
                print("ERROR:", err)
            return 1
        print("Repository validation: PASS")
        print("version:", version)
        print("skills:", ", ".join(sorted(ALL_SKILLS)))
        print("evidence boundary: source-only")
        return 0

    if cmd == "validate-host-adapters":
        parser = argparse.ArgumentParser(prog="validate_margos_host_adapters.py")
        parser.add_argument("root", nargs="?", default=str(default_root))
        ns = parser.parse_args(rest)
        errors = validate_host_adapters(Path(ns.root))
        if errors:
            print("MARGOS host-adapter validation: FAIL")
            for err in errors:
                print("ERROR:", err)
            return 1
        print("MARGOS host-adapter validation: PASS")
        print("vNext boundary: deterministic Policy + optional typed Reflex provider + host-native Execution")
        return 0

    if cmd == "validate-agent-plugin":
        parser = argparse.ArgumentParser(prog="validate_agent_plugin.py")
        parser.add_argument("root", nargs="?", default=".")
        parser.add_argument("--json", action="store_true")
        ns = parser.parse_args(rest)
        root = Path(ns.root).resolve()
        errors, warnings = PluginSchemaValidator.validate(root)
        result = {
            "status": "FAIL" if errors else "PASS",
            "root": str(root),
            "errors": errors,
            "warnings": warnings,
            "evidence_boundary": "source-only; full normative and host conformance separate",
        }
        if ns.json:
            print(json.dumps(result, indent=2))
        else:
            print("Agent Plugin validation:", result["status"])
            for label, values in (("ERROR", errors), ("WARN", warnings)):
                for value in values:
                    print(f"{label}: {value}")
        return 1 if errors else 0

    if cmd == "validate-skill-design":
        parser = argparse.ArgumentParser(prog="validate_skill_design.py")
        parser.add_argument("root", nargs="?", default=".")
        parser.add_argument("--json", action="store_true")
        ns = parser.parse_args(rest)
        errors, warnings, unknown = SkillDesignValidator.validate(Path(ns.root).resolve())
        status = "FAIL" if errors else "UNVERIFIED" if unknown else "PASS"
        if ns.json:
            print(json.dumps({
                "status": status,
                "errors": errors,
                "warnings": warnings,
                "unverified": unknown,
                "evidence_boundary": "source metadata only",
            }, indent=2))
        else:
            print("Skill design validation:", status)
            for label, values in (("ERROR", errors), ("WARN", warnings), ("UNVERIFIED", unknown)):
                for value in values:
                    print(f"{label}: {value}")
        return 1 if errors else 2 if unknown else 0

    if cmd == "python-self-test":
        validate_python_harness(default_root)
        print("python-engineering-harness self-test: PASS")
        return 0

    print(f"unknown aet_core command: {cmd}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main_cli())

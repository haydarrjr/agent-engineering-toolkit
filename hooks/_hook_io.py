#!/usr/bin/env python3
"""Shared stdlib I/O, state persistence, and AST metric helpers for AET runtime hooks."""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import sys
import os
import sqlite3
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Any


def read_hook_input() -> dict[str, Any]:
    raw = sys.stdin.read()
    if not raw or not raw.strip():
        return {}
    data = json.loads(raw)
    return data if isinstance(data, dict) else {}


def emit_and_exit(payload: dict[str, Any] | None = None) -> int:
    if payload is not None:
        sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
        sys.stdout.flush()
    return 0


def event_root(payload: dict[str, Any], event: str) -> Path | None:
    """Agent Plugins 1.1 common input; host cwd is NOT handler process cwd."""
    cwd = payload.get("cwd")
    session = payload.get("session_id")
    if payload.get("hook_event_name") != event or not isinstance(session, str) or not isinstance(cwd, str):
        return None
    root = Path(cwd)
    return root.resolve() if root.is_absolute() and root.is_dir() and session else None


def parse_state_dir(payload: dict[str, Any], root: Path, argv: list[str] | None = None) -> Path | None:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--state-dir", default=os.environ.get("PLUGIN_DATA", ""))
    ns, _ = parser.parse_known_args(argv)
    if not ns.state_dir or not Path(ns.state_dir).is_absolute():
        return None
    identity = json.dumps([payload["session_id"], str(root)], ensure_ascii=False)
    path = Path(ns.state_dir) / hashlib.sha256(identity.encode("utf-8")).hexdigest()
    path.mkdir(parents=True, exist_ok=True)
    return path


@contextmanager
def state_db(state_dir: Path):
    """Coordinate independently launched hook processes and overlapping tool calls."""
    with sqlite3.connect(state_dir / "verification.sqlite3", timeout=10) as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS edits (
            call_id TEXT NOT NULL, path TEXT NOT NULL, before_hash TEXT,
            metrics TEXT, completed_hash TEXT, completed INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (call_id, path))""")
        db.execute("""CREATE TABLE IF NOT EXISTS checks (
            call_id TEXT PRIMARY KEY, command TEXT NOT NULL, edits TEXT NOT NULL)""")
        yield db


def file_digest(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except FileNotFoundError:
        return "missing"
    except OSError:
        return None


def profile_data(payload: dict[str, Any], name: str) -> dict[str, Any] | None:
    profile = payload.get("tool_profile")
    if isinstance(profile, dict) and profile.get("name") == name and isinstance(profile.get("input"), dict):
        return profile
    return None


def tool_id(payload: dict[str, Any]) -> str | None:
    value = payload.get("tool_use_id")
    return value if isinstance(value, str) and value else None


def python_paths(payload: dict[str, Any], root: Path) -> list[Path]:
    profile = profile_data(payload, "file.modify")
    operations = profile["input"].get("operations") if profile else None
    if not isinstance(operations, list):
        return []
    paths = set()
    for op in operations:
        if not isinstance(op, dict):
            continue
        kind = op.get("kind")
        keys = ("from", "to") if kind == "move" else ("path",) if kind in ("edit", "write", "delete") else ()
        for key in keys:
            value = op.get(key)
            if not isinstance(value, str):
                continue
            path = Path(value)
            if path.is_absolute() and path.suffix.lower() in (".py", ".pyi"):
                resolved = path.resolve()
                if resolved.is_relative_to(root):
                    paths.add(resolved)
    return sorted(paths)


def extract_command(payload: dict[str, Any]) -> str:
    profile = profile_data(payload, "shell")
    command = profile["input"].get("command") if profile else None
    return command if isinstance(command, str) else ""


def verification_candidate(command: str, root: Path) -> bool:
    """Recognize a narrow, explicit repository test invocation.

    Shell projections do not carry cwd or tool environment. Never use a bare
    test command, lint alone, or compound shell command as repository evidence.
    This is an observed test invocation, not proof of semantic coverage.
    """
    import shlex

    try:
        if any(char in command for char in ";|&<>\n\r`$"):
            return False
        args = shlex.split(command)
    except ValueError:
        return False
    prefixes = (
        ["pytest"], ["python", "-m", "pytest"], ["python3", "-m", "pytest"],
        ["python", "-m", "unittest", "discover", "-s"],
        ["python3", "-m", "unittest", "discover", "-s"],
    )
    for prefix in prefixes:
        if args[:len(prefix)] == prefix and len(args) == len(prefix) + 1:
            target = Path(args[-1])
            return target.is_absolute() and target.resolve() in (root, root / "tests")
    return False


def load_json_state(path: Path, default: Any) -> Any:
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def save_json_state(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def cyclomatic_complexity(node: ast.AST) -> int:
    complexity = 1
    for child in ast.walk(node):
        if isinstance(child, (ast.If, ast.While, ast.For, ast.AsyncFor, ast.ExceptHandler, ast.With, ast.AsyncWith, ast.IfExp)):
            complexity += 1
        elif isinstance(child, ast.BoolOp):
            complexity += max(1, len(child.values) - 1)
        elif isinstance(child, ast.comprehension):
            complexity += 1 + len(child.ifs)
    return complexity


def net_loc(source: str) -> int:
    count = 0
    for line in source.splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            count += 1
    return count


def imported_names(tree: ast.AST) -> dict[str, int]:
    imports: dict[str, int] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                local = alias.asname or alias.name.split(".", 1)[0]
                imports.setdefault(local, node.lineno)
        elif isinstance(node, ast.ImportFrom):
            if node.module == "__future__":
                continue
            for alias in node.names:
                if alias.name == "*":
                    continue
                local = alias.asname or alias.name
                imports.setdefault(local, node.lineno)
    return imports


def used_names(tree: ast.AST) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            names.add(node.id)
    return names


def single_method_wrapper_classes(tree: ast.AST) -> list[str]:
    wrappers: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        if node.bases or node.decorator_list:
            continue
        methods = [
            item for item in node.body
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name != "__init__"
        ]
        public_methods = [m for m in methods if not m.name.startswith("_")]
        if len(public_methods) == 1 and len(methods) == 1:
            wrappers.append(node.name)
    return wrappers


def analyze_python_source(source: str) -> dict[str, Any]:
    tree = ast.parse(source)
    top_symbols = [
        node.name
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    ]
    max_cc = 0
    complex_fns: dict[str, int] = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            cc = cyclomatic_complexity(node)
            max_cc = max(max_cc, cc)
            complex_fns[node.name] = cc
    imports = imported_names(tree)
    refs = used_names(tree)
    unused = {name: line for name, line in imports.items() if name not in refs}
    return {
        "bytes": len(source.encode("utf-8")),
        "net_loc": net_loc(source),
        "top_symbols": len(top_symbols),
        "import_count": len(imports),
        "imports": imports,
        "unused_imports": unused,
        "max_complexity": max_cc,
        "complex_functions": complex_fns,
        "single_method_classes": single_method_wrapper_classes(tree),
    }

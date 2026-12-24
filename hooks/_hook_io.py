#!/usr/bin/env python3
"""Shared stdlib I/O, state persistence, and AST metric helpers for AET runtime hooks."""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import sys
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


def parse_state_dir(argv: list[str] | None = None) -> Path:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--state-dir", default="")
    ns, _ = parser.parse_known_args(argv)
    if ns.state_dir:
        path = Path(ns.state_dir)
    else:
        path = Path.cwd() / ".aet_state"
    path.mkdir(parents=True, exist_ok=True)
    return path


def load_json_state(path: Path, default: Any) -> Any:
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def save_json_state(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def file_key(path: Path) -> str:
    return hashlib.sha256(str(path.resolve()).encode("utf-8")).hexdigest()[:16]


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


def extract_target_path(payload: dict[str, Any]) -> Path | None:
    tool_input = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
    for source in (payload, tool_input):
        for key in ("path", "file_path", "target_file", "Path", "TargetFile"):
            val = source.get(key)
            if isinstance(val, str) and val.strip():
                return Path(val)
    return None


def extract_command(payload: dict[str, Any]) -> str:
    tool_input = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
    for source in (payload, tool_input):
        for key in ("command", "CommandLine", "cmd"):
            val = source.get(key)
            if isinstance(val, str) and val.strip():
                return val
    return ""

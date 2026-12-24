#!/usr/bin/env python3
"""Zero-token AST pre-scout: compact module, signature, import-graph and test map."""
from __future__ import annotations

import argparse
import ast
import json
from collections import Counter
from pathlib import Path

SKIP = {".git", "venv", ".venv", "build", "dist", "node_modules", "__pycache__", ".agent-evaluation"}


def python_files(root: Path) -> list[Path]:
    return sorted(
        p for p in root.rglob("*.py")
        if not SKIP.intersection(p.relative_to(root).parts)
    )


def module_name(root: Path, path: Path) -> str:
    parts = list(path.relative_to(root).with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts) or path.stem


def signature(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    returns = f" -> {ast.unparse(node.returns)}" if node.returns else ""
    return f"{prefix} {node.name}({ast.unparse(node.args)}){returns}:"


def exported(tree: ast.Module) -> list[str]:
    out: list[str] = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
            out.append(signature(node))
        elif isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
            bases = f"({', '.join(ast.unparse(b) for b in node.bases)})" if node.bases else ""
            out.append(f"class {node.name}{bases}:")
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and not item.name.startswith("_"):
                    out.append("    " + signature(item))
    return out


def imports_of(tree: ast.Module) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
    return found


def matching_tests(root: Path, path: Path) -> list[str]:
    stem = path.stem
    return sorted(
        t.relative_to(root).as_posix()
        for t in root.rglob(f"test_{stem}*.py")
        if not SKIP.intersection(t.relative_to(root).parts)
    )


def prescout(root: Path) -> dict:
    root = root.resolve()
    modules: dict[str, dict] = {}
    parsed: dict[str, ast.Module] = {}
    errors: list[str] = []
    for path in python_files(root):
        name = module_name(root, path)
        try:
            source = path.read_text(encoding="utf-8")
            tree = ast.parse(source)
        except (OSError, SyntaxError, UnicodeDecodeError) as exc:
            errors.append(f"{path.relative_to(root).as_posix()}: {exc}")
            continue
        parsed[name] = tree
        modules[name] = {
            "path": path.relative_to(root).as_posix(),
            "loc": sum(1 for line in source.splitlines() if line.strip()),
            "exports": exported(tree),
            "tests": matching_tests(root, path),
        }
    known = set(modules)
    graph: dict[str, list[str]] = {}
    for name, tree in parsed.items():
        deps = set()
        for imp in imports_of(tree):
            for candidate in known:
                if imp == candidate or imp.endswith("." + candidate) or candidate.endswith("." + imp):
                    if candidate != name:
                        deps.add(candidate)
        graph[name] = sorted(deps)
    inbound = Counter(dep for deps in graph.values() for dep in deps)
    return {
        "root": root.name,
        "module_count": len(modules),
        "total_loc": sum(m["loc"] for m in modules.values()),
        "modules": modules,
        "import_graph": graph,
        "hubs": [{"module": m, "dependents": c} for m, c in inbound.most_common(5)],
        "parse_errors": errors,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args()
    print(json.dumps(prescout(args.root), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

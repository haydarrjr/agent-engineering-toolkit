#!/usr/bin/env python3
"""Deterministic Python structural-bloat audit (stdlib ast) with optional external tools."""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import tomllib
from collections import defaultdict
from pathlib import Path

SKIP = {".git", "venv", ".venv", "build", "dist", "node_modules", "__pycache__", ".agent-evaluation"}
ENTRY_DECORATORS = {"route", "get", "post", "put", "delete", "command", "group", "task", "fixture", "app", "on_event"}
HEAVY_MODULES = {
    "numpy", "pandas", "scipy", "torch", "tensorflow", "matplotlib", "requests",
    "yaml", "sqlalchemy", "jinja2", "PIL", "sklearn", "httpx", "boto3",
}
MIN_CLONE_LINES = 8


def python_files(root: Path) -> list[Path]:
    return sorted(p for p in root.rglob("*.py") if not SKIP.intersection(p.relative_to(root).parts)
                  and p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(root))


def is_test_file(rel: str) -> bool:
    name = Path(rel).name
    return name.startswith("test_") or name.endswith("_test.py") or "tests" in Path(rel).parts


def load_pyproject(root: Path) -> dict:
    path = root / "pyproject.toml"
    if not path.is_file():
        return {}
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return {}


def min_python_minor(requires: str | None) -> int | None:
    if not requires:
        return None
    if not isinstance(requires, str) or not re.fullmatch(r">=\s*3\.\d+(?:\.\d+)?(?:\s*,\s*(?:<|<=|!=)\s*\d+(?:\.\d+)*(?:\.\*)?)*", requires.strip()):
        return None
    match = re.match(r">=\s*3\.(\d+)", requires.strip())
    return int(match.group(1)) if match else None


def decorator_names(node: ast.AST) -> set[str]:
    names: set[str] = set()
    for dec in getattr(node, "decorator_list", []):
        target = dec.func if isinstance(dec, ast.Call) else dec
        if isinstance(target, ast.Attribute):
            names.add(target.attr)
        elif isinstance(target, ast.Name):
            names.add(target.id)
    return names


class _Canon(ast.NodeTransformer):
    def visit_Name(self, node: ast.Name) -> ast.AST:
        return ast.copy_location(ast.Name(id="_", ctx=node.ctx), node)

    def visit_arg(self, node: ast.arg) -> ast.AST:
        return ast.copy_location(ast.arg(arg="_", annotation=None), node)


def canonical_hash(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    body = list(fn.body)
    if body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant) \
            and isinstance(body[0].value.value, str):
        body = body[1:]
    module = ast.Module(body=body, type_ignores=[])
    canon = _Canon().visit(ast.parse(ast.unparse(module)))
    return hashlib.sha256(ast.dump(canon).encode("utf-8")).hexdigest()


def audit(root: Path) -> dict:
    root = root.resolve()
    pyproject = load_pyproject(root)
    requires = pyproject.get("project", {}).get("requires-python")
    minor = min_python_minor(requires)
    script_targets: set[str] = set()
    for target in pyproject.get("project", {}).get("scripts", {}).values():
        script_targets.add(str(target).split(":")[-1].strip())

    trees: dict[str, ast.Module] = {}
    sources: dict[str, str] = {}
    parse_errors: list[str] = []
    for path in python_files(root):
        rel = path.relative_to(root).as_posix()
        try:
            text = path.read_text(encoding="utf-8")
            trees[rel] = ast.parse(text)
            sources[rel] = text
        except (OSError, SyntaxError, UnicodeDecodeError) as exc:
            parse_errors.append(f"{rel}: {exc}")

    refs: defaultdict[str, int] = defaultdict(int)
    exported_names: set[str] = set()
    for rel, tree in trees.items():
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                refs[node.id] += 1
            elif isinstance(node, ast.Attribute):
                refs[node.attr] += 1
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                for alias in node.names:
                    refs[alias.name.split(".")[-1]] += 1
            elif isinstance(node, ast.Assign):
                for tgt in node.targets:
                    if isinstance(tgt, ast.Name) and tgt.id == "__all__" and isinstance(node.value, (ast.List, ast.Tuple)):
                        exported_names.update(
                            e.value for e in node.value.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)
                        )

    dead: list[dict] = []
    single_method: list[dict] = []
    wrappers: list[dict] = []
    stdlib: list[dict] = []
    clones: defaultdict[str, list[dict]] = defaultdict(list)
    total_loc = 0

    for rel, tree in trees.items():
        total_loc += sum(1 for line in sources[rel].splitlines() if line.strip() and not line.strip().startswith("#"))
        in_tests = is_test_file(rel)
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = node.name
                protected = (
                    in_tests
                    or name in exported_names
                    or name in script_targets
                    or name.startswith("test_")
                    or (name.startswith("__") and name.endswith("__"))
                    or decorator_names(node) & ENTRY_DECORATORS
                    or (isinstance(node, ast.ClassDef) and any(
                        "TestCase" in ast.unparse(b) or ast.unparse(b) in {"Protocol", "ABC"} for b in node.bases))
                )
                own_refs = refs.get(name, 0)
                if not protected and own_refs == 0:
                    dead.append({
                        "file": rel, "line": node.lineno, "symbol": name,
                        "confidence": "candidate-only",
                    })
            if isinstance(node, ast.ClassDef):
                methods = [m for m in node.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))]
                non_init = [m for m in methods if m.name != "__init__"]
                if (not node.bases and not node.decorator_list and len(non_init) == 1
                        and not non_init[0].name.startswith("_") and not in_tests):
                    single_method.append({
                        "file": rel, "line": node.lineno, "class": node.name, "method": non_init[0].name,
                        "suggestion": "Review state, public API and callers before considering flattening.",
                    })
                if (not node.bases and not node.decorator_list and methods
                        and {m.name for m in methods} <= {"__init__", "__repr__", "__eq__"}):
                    stdlib.append({"file": rel, "line": node.lineno, "kind": "dataclass",
                                   "detail": f"{node.name}: use @dataclass(slots=True, frozen=True)"})
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                body = [s for s in node.body
                        if not (isinstance(s, ast.Expr) and isinstance(getattr(s, "value", None), ast.Constant))]
                if len(body) == 1 and isinstance(body[0], ast.Return) and isinstance(body[0].value, ast.Call):
                    call = body[0].value
                    params = [a.arg for a in node.args.args]
                    passed = [a.id for a in call.args if isinstance(a, ast.Name)]
                    if params and params == passed and len(call.args) == len(params) and not call.keywords \
                            and refs.get(node.name, 0) <= 1 and not in_tests and not node.decorator_list:
                        wrappers.append({"file": rel, "line": node.lineno, "function": node.name,
                                         "suggestion": "Review public API, semantics and callers before considering inlining."})
                length = (node.end_lineno or node.lineno) - node.lineno + 1
                if length >= MIN_CLONE_LINES and not in_tests:
                    clones[canonical_hash(node)].append({"file": rel, "line": node.lineno, "function": node.name})
            elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "os" \
                    and node.attr == "path":
                stdlib.append({"file": rel, "line": node.lineno, "kind": "pathlib", "detail": "os.path use; prefer pathlib.Path"})
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                mod = node.module if isinstance(node, ast.ImportFrom) else None
                names = [a.name for a in node.names] if isinstance(node, ast.Import) else [mod or ""]
                if "tomli" in names and minor is not None and minor >= 11:
                    stdlib.append({"file": rel, "line": node.lineno, "kind": "tomllib", "detail": "replace tomli with tomllib"})

    ast_clones = [
        {"hash": h[:12], "locations": locs}
        for h, locs in sorted(clones.items())
        if len(locs) > 1 and len({l["file"] for l in locs}) > 1
    ]

    candidates: list[dict] = []
    for rel, tree in trees.items():
        if is_test_file(rel):
            continue
        for node in tree.body:
            names = []
            if isinstance(node, ast.Import):
                names = [a.name.split(".")[0] for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                names = [node.module.split(".")[0]]
            for n in names:
                if n in HEAVY_MODULES:
                    candidates.append({"file": rel, "line": node.lineno, "module": n})
    if minor is not None and minor >= 15:
        pep810 = {"allowed": True, "strategy": "lazy import for subcommand-only heavy modules",
                  "test_note": "also run tests with PYTHON_LAZY_IMPORTS=none", "candidates": candidates}
    else:
        pep810 = {"allowed": False,
                  "strategy": "never emit PEP 810 syntax; use function-local imports or if TYPE_CHECKING:",
                  "candidates": candidates}
    pep810["requires_python"] = requires
    pep810["evidence_boundary"] = "Version gate only; verify supported Python versions, startup, import side effects and eager-mode tests before editing."

    return {
        "root": root.name,
        "evidence_boundary": "Static candidates only; dynamic uses, external callers and behavior require review. Parse errors make coverage incomplete.",
        "python_files_scanned": len(trees),
        "net_loc": total_loc,
        "dead_symbols": dead,
        "single_method_classes": single_method,
        "trivial_wrappers": wrappers,
        "ast_clones": ast_clones,
        "stdlib_replacements": stdlib,
        "pep810": pep810,
        "parse_errors": parse_errors,
        "external": {},
        "minimization_receipt_template": {
            "net_loc_before": total_loc, "net_loc_after": None, "symbols_removed": 0,
            "packages_removed": 0, "tests_passed": None,
        },
    }


def run_external(root: Path) -> dict:
    results: dict[str, dict] = {}
    plans = {
        "ruff": ["ruff", "check", "--output-format", "json", "--select",
                 "F401,F811,F841,ERA001,SIM,PIE,UP,C4,FURB,TC", str(root)],
        "vulture": ["vulture", str(root), "--min-confidence", "80"],
        "ty": ["ty", "check"],
    }
    with tempfile.TemporaryDirectory() as tmp:
        deptry_out = Path(tmp) / "deptry.json"
        plans["deptry"] = ["deptry", str(root), "--json-output", str(deptry_out)]
        for tool, cmd in plans.items():
            if shutil.which(tool) is None:
                results[tool] = {"status": "unavailable"}
                continue
            try:
                proc = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=300)
            except (OSError, subprocess.TimeoutExpired) as exc:
                results[tool] = {"status": "error", "detail": str(exc)}
                continue
            entry = {"status": {0: "ok", 1: "findings"}.get(proc.returncode, "error"), "exit_code": proc.returncode}
            if tool == "deptry" and deptry_out.is_file():
                try:
                    entry["output"] = json.loads(deptry_out.read_text(encoding="utf-8"))
                except json.JSONDecodeError:
                    pass
            elif tool == "ruff":
                try:
                    entry["output"] = json.loads(proc.stdout or "[]")
                except json.JSONDecodeError:
                    entry["output"] = proc.stdout[:2000]
            else:
                entry["output"] = (proc.stdout + proc.stderr)[:4000]
            results[tool] = entry
    return results


def to_markdown(report: dict) -> str:
    lines = [f"# Python minimization audit: {report['root']}", "",
             f"Files scanned: {report['python_files_scanned']}; net LOC: {report['net_loc']}", ""]
    for key in ("dead_symbols", "single_method_classes", "trivial_wrappers", "ast_clones", "stdlib_replacements"):
        items = report[key]
        lines.append(f"## {key} ({len(items)})")
        lines.extend(f"- `{json.dumps(i, sort_keys=True)}`" for i in items)
        lines.append("")
    lines.append(f"## pep810\n- `{json.dumps(report['pep810'], sort_keys=True)}`")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--format", choices=("json", "markdown"), default="json")
    parser.add_argument("--run-external", action="store_true")
    args = parser.parse_args()
    report = audit(args.root)
    if args.run_external:
        report["external"] = run_external(args.root.resolve())
    print(json.dumps(report, indent=2) if args.format == "json" else to_markdown(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

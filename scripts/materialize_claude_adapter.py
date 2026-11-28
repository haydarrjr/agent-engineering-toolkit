#!/usr/bin/env python3
"""Generate a native Claude Code package without changing the portable source."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPLICIT = {"margos", "rethinking", "agent-plugins-author"}
SKIP = {"__pycache__", ".git", ".venv", ".agent-evaluation", "dist", "build"}


def ensure(condition, message):
    if not condition:
        raise ValueError(message)


def source_files(root, directory):
    folder = root / directory
    ensure(folder.is_dir() and not folder.is_symlink(), f"missing/unsafe source directory: {directory}")
    for path in sorted(folder.rglob("*")):
        rel = path.relative_to(root)
        if any(p in SKIP for p in rel.parts):
            continue
        ensure(not path.is_symlink() and path.resolve().is_relative_to(root), f"unsafe path: {rel}")
        if path.is_file():
            ensure(not (path.name == ".env" or path.name.startswith(".env.") or path.suffix.lower() in {".pem", ".key", ".p12", ".pfx"}), f"sensitive source path: {rel}")
            yield rel, path.read_bytes()


def expected_package(root):
    root = root.resolve()
    portable = json.loads((root / "plugin.json").read_text(encoding="utf-8"))
    ensure(portable.get("$schema") == "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json",
           "unexpected portable schema")
    native = {k: portable[k] for k in ("name", "version", "description", "author", "homepage", "repository", "license")
              if k in portable}
    files = {Path(".claude-plugin/plugin.json"): (json.dumps(native, indent=2, ensure_ascii=False) + "\n").encode("utf-8")}
    found = set()
    for rel, data in source_files(root, "skills"):
        if rel.parts[-2:] == ("agents", "openai.yaml"):
            continue
        if len(rel.parts) == 3 and rel.name == "SKILL.md":
            name = rel.parts[1]
            found.add(name)
            text = data.decode("utf-8")
            ensure(text.startswith("---\n") and "\n---\n" in text[4:], f"invalid skill frontmatter: {name}")
            ensure(not re.search(r"^disable-model-invocation:", text, re.M), "native flag leaked into portable source")
            if name in EXPLICIT:
                text = text.replace("---\n", "---\ndisable-model-invocation: true\n", 1)
                data = text.encode("utf-8")
        files[rel] = data
    ensure(EXPLICIT <= found, "missing explicit-only skill")
    # Preserve the full-package evaluation helpers and reference/fixture context.
    for directory in ("scripts", "docs", "provenance", "tests/fixtures"):
        for rel, data in source_files(root, directory):
            files[rel] = data
    for name in ("LICENSE", "NOTICE", "README.md", "CHANGELOG.md"):
        path = root / name
        ensure(path.is_file() and not path.is_symlink(), f"missing/unsafe {name}")
        files[Path(name)] = path.read_bytes()
    return files


def materialize(root, output, check=False):
    root = root.resolve()
    ensure(not output.is_symlink(), "output cannot be a symlink")
    output = output.resolve()
    ensure(output != root and not root.is_relative_to(output), "output must not contain source")
    ensure(not output.is_relative_to(root) or output.is_relative_to(root / "dist"),
           "in-repository output must be under dist/")
    expected = expected_package(root)
    if check:
        ensure(output.is_dir(), "adapter output missing")
        actual = {}
        for path in output.rglob("*"):
            ensure(not path.is_symlink() and path.resolve().is_relative_to(output), "unsafe generated path")
            if path.is_file():
                actual[path.relative_to(output)] = path.read_bytes()
        ensure(actual == expected, "Claude adapter drift")
    else:
        ensure(not output.exists(), "refusing to overwrite existing adapter; use --check or a new directory")
        output.mkdir(parents=True, exist_ok=False)
        for rel, data in expected.items():
            path = output / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as stream:
                stream.write(data)
    return {"status": "PASS", "files": len(expected), "explicit_only": sorted(EXPLICIT),
            "evidence_boundary": "generated source parity only; Claude host validation/discovery/runtime NOT_RUN"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    try:
        print(json.dumps(materialize(args.root, args.output, args.check), indent=2))
        return 0
    except (OSError, ValueError, KeyError) as exc:
        print(json.dumps({"status": "FAIL", "error": str(exc)}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

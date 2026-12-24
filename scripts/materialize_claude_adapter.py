#!/usr/bin/env python3
"""Generate a native Claude Code or Copilot package from verified portable sources."""
from __future__ import annotations

import argparse
import json
import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPLICIT = {"margos", "rethinking", "agent-plugins-author", "repo-sculptor"}
BUILDER = ROOT / "skills/agent-plugins-author/scripts/build_package.py"
spec = importlib.util.spec_from_file_location("aet_package_builder", BUILDER)
package_builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(package_builder)


def ensure(condition, message):
    if not condition:
        raise ValueError(message)


def expected_package(root, source_manifest=None, target="claude"):
    root = root.resolve()
    ensure(target in {"claude", "copilot"}, "unsupported adapter target")
    _, snapshot = package_builder.source_snapshot(root, source_manifest)
    portable = json.loads(snapshot["plugin.json"])
    ensure(portable.get("$schema") == "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json",
           "unexpected portable schema")
    native = {k: portable[k] for k in ("name", "version", "description", "author", "homepage", "repository", "license")
              if k in portable}
    manifest_path = ".claude-plugin/plugin.json" if target == "claude" else "plugin.json"
    files = {Path(manifest_path): (json.dumps(native, indent=2, ensure_ascii=False) + "\n").encode("utf-8")}
    found = set()
    for name, data in snapshot.items():
        rel = Path(name)
        if rel.parts[0] != "skills":
            continue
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
    for name, data in snapshot.items():
        if name == "scripts/materialize_margos_agents.py":
            continue  # This opt-in generator requires the canonical full-package role sources.
        if name.startswith(("scripts/", "docs/", "provenance/", "tests/fixtures/")) or name in (
                "LICENSE", "NOTICE", "README.md", "CHANGELOG.md"):
            files[Path(name)] = data
        if target == "copilot" and name.startswith("com.github.copilot/agents/"):
            files[Path(name.removeprefix("com.github.copilot/"))] = data
    if target == "copilot":
        ensure(len([p for p in files if p.parts[0] == "agents"]) == 4, "missing Copilot leaf agents")
    return files


def materialize(root, output, check=False, source_manifest=None, target="claude"):
    root = root.resolve()
    ensure(not output.is_symlink(), "output cannot be a symlink")
    output = output.resolve()
    ensure(output != root and not root.is_relative_to(output), "output must not contain source")
    ensure(not output.is_relative_to(root) or output.is_relative_to(root / "dist"),
           "in-repository output must be under dist/")
    expected = expected_package(root, source_manifest, target)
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
            "target": target, "evidence_boundary": "generated source parity only; host validation/discovery/runtime NOT_RUN"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--target", choices=("claude", "copilot"), default="claude")
    parser.add_argument("--source-manifest", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(materialize(args.root, args.output, args.check, args.source_manifest, args.target), indent=2))
        return 0
    except (OSError, ValueError, KeyError) as exc:
        print(json.dumps({"status": "FAIL", "error": str(exc)}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

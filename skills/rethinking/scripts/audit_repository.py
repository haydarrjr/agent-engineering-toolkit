#!/usr/bin/env python3
"""Read-only source inventory. Never infer live host discovery from a file."""
import argparse
import json
import re
import subprocess
from collections import defaultdict
from pathlib import Path

SKIP = {".git", "dist", "build", "__pycache__", ".venv", ".agent-evaluation"}
SIGNALS = [
    ("blanket-reading", re.compile(r"(?i)read\s+(all|every)\s+.*(file|doc)")),
    ("approval-pause", re.compile(r"(?i)(ask|request).*(approval|confirmation).*(before|prior)")),
    ("generic-expertise", re.compile(r"(?i)best practices|write clean code|be an expert")),
]


def classify(path):
    name = path.name
    if name in {"AGENTS.md", "AGENTS.override.md", "CLAUDE.md", "copilot-instructions.md"} or name.endswith(".instructions.md"):
        return "instructions"
    if path.match(".github/workflows/*.yml") or path.match(".github/workflows/*.yaml"):
        return "workflows"
    if path.match(".codex/agents/*.toml") or name.endswith(".agent.md") or path.match(".claude/agents/*.md"):
        return "agents"
    if path.match(".codex/config.toml") or path.match(".claude/settings.json") or path.match(".claude/settings.local.json"):
        return "configuration"
    if name in {"plugin.json", "marketplace.json", "openai.yaml"}:
        return "metadata"
    if "tests" in path.parts or "fixtures" in path.parts:
        return "tests" if path.suffix in {".py", ".md"} else None
    if name == "SKILL.md":
        return "skills"
    if path.suffix == ".py" and "scripts" in path.parts:
        return "scripts"
    if name.endswith(".prompt.md"):
        return "prompts"
    if name == "CONTRIBUTING.md" or path.suffix == ".md" and {"skills", "docs", ".github", ".claude"} & set(path.parts):
        return "references"
    return None


def inventory(root, scope="."):
    root = root.resolve()
    target = (root / scope).resolve()
    if not target.is_relative_to(root) or not target.is_dir():
        raise ValueError("scope must be a directory inside the repository")
    try:
        proc = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "--", "."],
                              capture_output=True, check=True)
        paths = [root / p for p in proc.stdout.decode("utf-8").split("\0") if p]
        mode = "tracked"
    except (OSError, subprocess.CalledProcessError, UnicodeError):
        paths = root.rglob("*")
        mode = "archive_fallback"
    files, findings, nonempty = [], [], set()
    groups = defaultdict(list)
    for p in sorted(paths):
        rel = p.relative_to(root)
        key = rel.as_posix()
        if SKIP.intersection(rel.parts):
            continue
        if p.is_symlink() or not p.resolve().is_relative_to(root):
            findings.append({"path": key, "signal": "unsafe-path"})
            continue
        group = classify(rel)
        if not group or not p.is_file():
            continue
        files.append(key)
        groups[group].append(key)
        # Index configuration, fixtures and implementation by name only.
        if group in {"tests", "scripts", "configuration", "metadata", "workflows"}:
            continue
        try:
            data = p.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            findings.append({"path": key, "signal": "unreadable"})
            continue
        if data.strip():
            nonempty.add(rel)
        if group == "skills" and len(data.splitlines()) > 500:
            findings.append({"path": key, "signal": "large-entrypoint"})
        prose = re.sub(r"!?\[[^\]\n]*\]\([^\n)]*\)", "", data)
        for label, pattern in SIGNALS:
            if pattern.search(prose):
                findings.append({"path": key, "signal": label})

    relative = target.relative_to(root)
    chain = []
    for directory in (*reversed(relative.parents), relative):
        for name in ("AGENTS.override.md", "AGENTS.md"):
            candidate = directory / name
            if candidate in nonempty:
                chain.append(candidate.as_posix())
                break
    return {"inventory_mode": mode, "instruction_files": files, "by_kind": dict(groups),
            "scope": relative.as_posix(), "codex_project_candidates": chain, "findings": findings,
            "status": "REVIEW" if findings else "NO_HEURISTIC_SIGNALS",
            "evidence_boundary": "Source candidates only. Verify host loading, global rules, fallback names and byte limits separately."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--scope", default=".", help="working directory relative to the project root")
    parser.add_argument("--format", choices=("json", "text"), default="json")
    args = parser.parse_args()
    try:
        result = inventory(args.root, args.scope)
    except ValueError as exc:
        parser.error(str(exc))
    if args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        print("ReThinking discovery:", result["status"])
        for kind, paths in sorted(result["by_kind"].items()):
            print(kind, len(paths))
        print("Codex project candidates:", result["codex_project_candidates"])
        for finding in result["findings"]:
            print("-", finding["path"], finding["signal"])


if __name__ == "__main__":
    main()

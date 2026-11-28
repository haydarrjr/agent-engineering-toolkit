#!/usr/bin/env python3
"""Read-only heuristic inventory; no runtime-conformance claim."""
import argparse
import json
import re
import subprocess
from pathlib import Path

NAMES = {"AGENTS.md", "CLAUDE.md", "SKILL.md", "plugin.json", "marketplace.json",
         "openai.yaml", "copilot-instructions.md", "CONTRIBUTING.md"}
SKIP = {".git", "dist", "build", "__pycache__", ".venv", ".agent-evaluation"}
SIGNALS = [
    ("blanket-reading", re.compile(r"(?i)read\s+(all|every)\s+.*(file|doc)")),
    ("approval-pause", re.compile(r"(?i)(ask|request).*(approval|confirmation).*(before|prior)")),
    ("generic-expertise", re.compile(r"(?i)best practices|write clean code|be an expert")),
]


def inventory(root):
    try:
        proc = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "--", "."],
                              capture_output=True, check=True)
        paths = [root / p for p in proc.stdout.decode("utf-8").split("\0") if p]
        mode = "tracked"
    except (OSError, subprocess.CalledProcessError, UnicodeError):
        paths = sorted(root.rglob("*"))
        mode = "archive_fallback"
    files, findings = [], []
    for p in sorted(paths):
        rel = p.relative_to(root)
        if any(part in SKIP for part in rel.parts):
            continue
        if p.is_symlink() or not p.resolve().is_relative_to(root):
            findings.append({"path": rel.as_posix(), "signal": "unsafe-path"})
            continue
        if not p.is_file():
            continue
        candidate = (p.name in NAMES or p.name.endswith((".agent.md", ".instructions.md"))
                     or p.suffix.lower() == ".md" and any(part in ("skills", "docs", ".claude", ".github")
                                                           for part in rel.parts)
                     or p.suffix == ".py" and any(part in ("scripts", "tests") for part in rel.parts))
        if not candidate:
            continue
        try:
            data = p.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            findings.append({"path": rel.as_posix(), "signal": "unreadable"})
            continue
        files.append(rel.as_posix())
        if p.name == "SKILL.md" and len(data.splitlines()) > 500:
            findings.append({"path": rel.as_posix(), "signal": "large-entrypoint"})
        for label, pattern in SIGNALS:
            if pattern.search(data):
                findings.append({"path": rel.as_posix(), "signal": label})
    return {"inventory_mode": mode, "instruction_files": files, "findings": findings,
            "status": "REVIEW" if findings else "NO_HEURISTIC_SIGNALS",
            "evidence_boundary": "heuristic discovery only; inspect scoped instructions and applicable host/provider sources"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--format", choices=("json", "text"), default="json")
    args = parser.parse_args()
    result = inventory(args.root.resolve())
    if args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        print("ReThinking discovery:", result["status"])
        print("instruction files:", len(result["instruction_files"]))
        for f in result["findings"]:
            print("-", f["path"], f["signal"])


if __name__ == "__main__":
    main()

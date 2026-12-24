#!/usr/bin/env python3
"""Read-only source inventory. Never infer live host discovery from a file."""
import argparse
import hashlib
import json
import re
import subprocess
from collections import defaultdict
from pathlib import Path

SKIP = {".aet-tailoring", ".git", "dist", "build", "__pycache__", ".venv", ".agent-evaluation"}
SIGNALS = [
    ("blanket-reading", re.compile(r"(?i)read\s+(all|every)\s+.*(file|doc)")),
    ("approval-pause", re.compile(r"(?i)(ask|request).*(approval|confirmation).*(before|prior)")),
    ("generic-expertise", re.compile(r"(?i)best practices|write clean code|be an expert")),
]


def classify(path):
    name = path.name
    parts = path.parts
    # Fixture names may intentionally imitate host files; never treat them as live policy.
    if {"tests", "fixtures"} & set(parts):
        return "tests"
    if (name in {"AGENTS.md", "AGENTS.override.md", "CLAUDE.md", "CLAUDE.local.md",
                 "copilot-instructions.md"} or name.endswith(".instructions.md") or
            path.suffix == ".md" and parts[:2] in {(".claude", "rules"), ("com.github.copilot", "rules")}):
        return "instructions"
    if parts[:2] == (".github", "workflows") and len(parts) == 3 and path.suffix in {".yml", ".yaml"}:
        return "workflows"
    if path.match(".codex/agents/*.toml") or name.endswith(".agent.md") or path.match(".claude/agents/*.md"):
        return "agents"
    if (path.as_posix() in {".codex/config.toml", ".claude/settings.json", ".claude/settings.local.json",
                            ".github/copilot/settings.json", ".vscode/settings.json", ".vscode/mcp.json"} or
            name.endswith(".code-workspace") or path.as_posix() in {".mcp.json", "mcp.json", "hooks.json"}):
        return "configuration"
    if name in {"plugin.json", "marketplace.json", "openai.yaml"}:
        return "metadata"
    if name == "SKILL.md":
        return "skills"
    if path.suffix == ".py" and "scripts" in parts:
        return "scripts"
    if name.endswith(".prompt.md"):
        return "prompts"
    if name == "CONTRIBUTING.md" or path.suffix == ".md" and {"skills", "docs", ".github", ".claude"} & set(parts):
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
        if (root / ".git").exists() or (root / ".git").is_symlink():
            raise ValueError("tracked inventory unavailable for Git root; refusing silent archive fallback")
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


PREREAD = re.compile(r"(?i)\b(read|review|load)\s+(all|every|the entire)\b.*\b(files?|docs?|documentation)\b")
VERIFY_LOOP = re.compile(r"(?i)(every|each)\s+(line|change|edit).*\b(all|full|entire)\b.*\btests?\b|\b(\d+|three|twice)\s+times\b.*\btests?\b|\btests?\b.*\b(\d+|three|twice)\s+times\b")
LAZY_PROCEDURE = re.compile(r"(?i)\b(release|deploy|publish|migration|changelog)\b")
COMMAND = re.compile(r"`((?:python3?|uv|pytest|npm|pnpm|yarn|cargo|go|make|ruff|ty|tox)\b[^`]*)`")
INSTRUCTION_FILES = ("AGENTS.md", "AGENTS.override.md", "CLAUDE.md", "CLAUDE.local.md", ".github/copilot-instructions.md")


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "general"


def split_sections(text):
    """Return (preamble_lines, [(heading, [lines])]) split on markdown headings."""
    preamble, sections, current = [], [], None
    fence = None
    for line in text.splitlines():
        marker = re.match(r"^\s{0,3}(`{3,}|~{3,})", line)
        was_fenced = fence is not None
        if marker:
            token = marker[1]
            if fence is None:
                fence = token
            elif token[0] == fence[0] and len(token) >= len(fence):
                fence = None
        if not was_fenced and not marker and re.match(r"#{1,6}\s", line):
            if current is not None:
                sections.append(current)
            current = (re.sub(r"^#+\s*", "", line).strip(), [])
        elif current is None:
            preamble.append(line)
        else:
            current[1].append(line)
    if current is not None:
        sections.append(current)
    return preamble, sections


def build_plan(root):
    root = root.resolve()
    plan = {"schema": "aet.rethinking.tailoring-plan.v1", "sources": [], "tier1": {"commands": [], "summary": ""},
            "tier2": [], "tier3": [], "antipatterns": []}
    for name in INSTRUCTION_FILES:
        path = root / name
        if not path.is_file():
            continue
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            raise ValueError(f"unsafe source: {name}")
        text = path.read_text(encoding="utf-8")
        plan["sources"].append({"path": name, "lines": len(text.splitlines())})
        preamble, sections = split_sections(text)
        body = [l for l in preamble if l.strip()]
        if body and not plan["tier1"]["summary"]:
            plan["tier1"]["summary"] = " ".join(body)[:300]
        for line in text.splitlines():
            for m in COMMAND.finditer(line):
                if m[1] not in plan["tier1"]["commands"]:
                    plan["tier1"]["commands"].append(m[1])
            if PREREAD.search(line):
                plan["antipatterns"].append({"path": name, "kind": "unconditional-preread", "line": line.strip()})
            if VERIFY_LOOP.search(line):
                plan["antipatterns"].append({"path": name, "kind": "excess-verification-loop", "line": line.strip()})
        for heading, lines in sections:
            content = "\n".join(lines).strip()
            if not content:
                continue
            entry = {"source": name, "heading": heading, "slug": slugify(heading), "lines": len(lines)}
            if LAZY_PROCEDURE.search(heading):
                plan["tier3"].append(entry)
            else:
                plan["tier2"].append(entry)
    return plan


def write_proposal(root, files):
    """Write to a non-discoverable stage. Refuse to replace differing existing files."""
    stage = root / ".aet-tailoring"
    for name, content in files.items():
        target = stage / name
        if not target.resolve().is_relative_to(root) or any(
                p.is_symlink() for p in (target, *target.parents) if p != root):
            raise ValueError(f"unsafe proposal path: {name}")
        if target.exists() and (not target.is_file() or target.read_bytes() != content.encode("utf-8")):
            raise ValueError(f"proposal already exists with different content: {name}; move it aside first")
    for name, content in files.items():
        target = stage / name
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("x", encoding="utf-8", newline="\n") as f:
                f.write(content)
    return sorted((stage / name).relative_to(root).as_posix() for name in files)


def tailor(root):
    """Compile a review-only proposal; never change effective project instructions."""
    root = root.resolve()
    plan = build_plan(root)
    plan["scope"] = "Root host instruction candidates only; audit nested instructions separately before activation."
    files, domain_rows, skill_rows = {}, [], []
    for source in plan["sources"]:
        name = source["path"]
        path = root / name
        text = path.read_text(encoding="utf-8")
        files[f"originals/{name}.txt"] = text
        preamble, sections = split_sections(text)
        if any(line.strip() for line in preamble):
            sections.insert(0, ("Preamble", preamble))
        for number, (heading, lines) in enumerate(sections, 1):
            content = "\n".join(lines).strip()
            if not content:
                continue
            # Unique, source-qualified identifiers protect repeated headings across hosts.
            slug = f"{slugify(name)}-{number}-{slugify(heading)}"
            if LAZY_PROCEDURE.search(heading):
                target = f"skills/{slug}.md"
                skill_rows.append(f"- {heading} ({name}): review {target} when triggered.")
            else:
                target = f"guides/{slug}.md"
                domain_rows.append(f"- {heading} ({name}): review {target} when relevant.")
            files[target] = f"# {heading}\n\nSource: {name}\n\n{content}\n"
    lines = ["# Proposed repository instruction map (not active)", "",
             "Review the source-specific authority and every relocation before applying. Do not replace host-specific policy automatically.", "",
             "## Verification commands (candidates, not replacements)", ""]
    lines += [f"- `{c}`" for c in plan["tier1"]["commands"]] or ["- Inspect verified repository test commands."]
    lines += ["", "## Safe Autonomy", "", "Retain existing host, sandbox and approval boundaries. Propose scoped local checks only where authorized.",
              "", "## Stop / Escalation Boundary", "", "Retain repository-specific stop and approval rules; resolve conflicts before activation.",
              "", "## Read when relevant", "", *domain_rows,
              "", "## On-demand candidate procedures", "", *skill_rows,
              "", "## Complete source snapshots", "", *[f"- originals/{s['path']}.txt" for s in plan["sources"]]]
    # Budgets are review targets, not a reason to discard guidance.
    map_text = "\n".join(lines).rstrip() + "\n"
    files["AGENTS.proposed.md"] = map_text
    plan["proposal"] = {"not_active": True, "map_lines": len(map_text.splitlines()),
                        "within_line_budget": len(map_text.splitlines()) <= 100,
                        "token_budget": "UNVERIFIED",
                        "source_sha256": {s["path"]: hashlib.sha256((root / s["path"]).read_bytes()).hexdigest()
                                          for s in plan["sources"]}}
    files["TAILORING_PLAN.json"] = json.dumps(plan, indent=2) + "\n"
    return {"status": "PROPOSAL_WRITTEN", "written": write_proposal(root, files),
            "agents_md_lines": plan["proposal"]["map_lines"],
            "antipatterns_requiring_review": len(plan["antipatterns"]),
            "active_instructions_changed": False, "within_line_budget": plan["proposal"]["within_line_budget"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--scope", default=".", help="working directory relative to the project root")
    parser.add_argument("--format", choices=("json", "text"), default="json")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--audit", action="store_true", help="read-only inventory (default)")
    mode.add_argument("--emit-plan", action="store_true", help="write a staged TAILORING_PLAN.json")
    mode.add_argument("--tailor", action="store_true", help="compile a nonactivated tiered proposal")
    args = parser.parse_args()
    if args.emit_plan:
        plan = build_plan(args.root)
        written = write_proposal(args.root.resolve(), {"PLAN.json": json.dumps(plan, indent=2) + "\n"})
        print(json.dumps({"status": "PLAN_WRITTEN", "path": written[0], "antipatterns": len(plan["antipatterns"])}))
        return
    if args.tailor:
        print(json.dumps(tailor(args.root), indent=2))
        return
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

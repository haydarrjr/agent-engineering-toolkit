#!/usr/bin/env python3
"""Opt-in local project role definitions; does not invoke or verify a host."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROLE_NAMES = ("scout", "worker", "critic", "verifier")
HOSTS = {
    "codex": (".codex", ".toml", frozenset({"none", "minimal", "low", "medium", "high", "xhigh", "max", "ultra"})),
    "claude": (".claude", ".md", frozenset({"low", "medium", "high", "xhigh", "max"})),
}
CLAUDE_TOOLS = {
    "scout": ("Read", "Glob", "Grep", "WebSearch", "WebFetch"),
    "worker": ("Read", "Glob", "Grep", "Edit", "Write", "Bash", "PowerShell"),
    "critic": ("Read", "Glob", "Grep", "WebSearch", "WebFetch"),
    "verifier": ("Read", "Glob", "Grep", "Bash", "PowerShell"),
}


def parse_bindings(host: str, values: list[str]) -> dict[str, tuple[str, str]]:
    bindings = {}
    for binding in values:
        role, sep, value = binding.partition("=")
        model, at, effort = value.rpartition("@")
        if not sep or not at or role not in ROLE_NAMES or role in bindings:
            raise ValueError("provide one ROLE=MODEL@EFFORT binding for each of scout, worker, critic, verifier")
        # Require a concrete, explicitly selected model identifier, not an
        # inherited setting or moving family alias. Entitlement is host state.
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{1,255}", model) or model.lower() in {
            "auto", "default", "inherit", "opus", "sonnet", "haiku", "fable",
        }:
            raise ValueError(f"{role}: expected an explicit host model identifier")
        if effort not in HOSTS[host][2]:
            raise ValueError(f"{role}: unsupported {host} effort spelling")
        bindings[role] = (model, effort)
    if set(bindings) != set(ROLE_NAMES):
        raise ValueError("all four role bindings are required; nothing is inferred from a model label")
    return bindings


def role_source(role: str) -> tuple[str, str]:
    text = (ROOT / "com.github.copilot" / "agents" / f"margos-{role}.agent.md").read_text(encoding="utf-8")
    _, frontmatter, body = text.split("---", 2)
    description = next(line.removeprefix("description: ") for line in frontmatter.splitlines()
                       if line.startswith("description: "))
    instructions = body.strip() + (
        "\n\nThe configured model and effort are requests, not a runtime receipt. "
        "Do not self-attest an effective model or claim that your report proves an isolated native run. "
        "The parent must record host-observed identity and evidence, preserving any unavailable fields."
    )
    return json.loads(description), instructions


def render(host: str, role: str, model: str, effort: str) -> str:
    name = f"margos-{role}"
    description, instructions = role_source(role)
    quote = lambda text: json.dumps(text, ensure_ascii=False)
    if host == "codex":
        lines = [
            f"name = {quote(name)}", f"description = {quote(description)}",
            f"model = {quote(model)}", f"model_reasoning_effort = {quote(effort)}",
            f"developer_instructions = {quote(instructions)}",
        ]
        if role in ("scout", "critic"):
            lines += ["", "[features]", "shell_tool = false", "request_permissions_tool = false"]
        return "\n".join(lines) + "\n"
    lines = [
        "---", f"name: {quote(name)}", f"description: {quote(description)}",
        f"model: {quote(model)}", f"effort: {quote(effort)}",
        "tools: " + ", ".join(CLAUDE_TOOLS[role]), "---", "", instructions,
    ]
    return "\n".join(lines) + "\n"


def build_plan(project: Path, host: str, bindings: dict[str, tuple[str, str]]) -> dict[Path, str]:
    project = project.resolve(strict=True)
    # Limit writes to an explicit Git project, not a home/global config.
    if project == Path.home().resolve() or not (project / ".git").exists():
        raise ValueError("--project must name a Git project root or worktree (not the home directory)")
    folder, extension, _ = HOSTS[host]
    directory = project / folder / "agents"
    for candidate in (directory.parent, directory):
        if candidate.is_symlink() or candidate.resolve() != candidate:
            raise ValueError(f"refusing redirected project config directory: {candidate}")
        if candidate.exists() and not candidate.is_dir():
            raise ValueError(f"not a directory: {candidate}")
    plan = {}
    for role in ROLE_NAMES:
        path = directory / f"margos-{role}{extension}"
        if path.exists() or path.is_symlink():
            raise FileExistsError(f"refusing to overwrite existing agent: {path}")
        plan[path] = render(host, role, *bindings[role])
    return plan


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--host", choices=HOSTS, required=True)
    ap.add_argument("--project", type=Path, required=True)
    ap.add_argument("--binding", action="append", required=True, metavar="ROLE=MODEL@EFFORT")
    ap.add_argument("--write", action="store_true", help="create new project files; default is a preview")
    args = ap.parse_args()
    try:
        plan = build_plan(args.project, args.host, parse_bindings(args.host, args.binding))
        if args.write:
            for path, contents in plan.items():
                path.parent.mkdir(parents=True, exist_ok=True)
                # Exclusive mode prevents overwriting even if a target appeared
                # after preview/preflight. Existing project files are untouched.
                with path.open("x", encoding="utf-8", newline="\n") as stream:
                    stream.write(contents)
        print(json.dumps({
            "host": args.host, "status": "WRITTEN" if args.write else "PREVIEW",
            "runtime_status": "UNVERIFIED",
            "files": [
                {"path": str(path), "sha256": hashlib.sha256(contents.encode("utf-8")).hexdigest()}
                for path, contents in plan.items()
            ],
        }, indent=2))
        return 0
    except (ValueError, OSError) as exc:
        print(f"Native agent materialization failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

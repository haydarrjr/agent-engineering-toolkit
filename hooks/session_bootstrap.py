#!/usr/bin/env python3
"""SessionStart hook: compute repository fingerprint and instruction budget hints."""
from __future__ import annotations

import re
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _hook_io import emit_and_exit, read_hook_input, save_json_state, parse_state_dir

MARKER_FILES = (
    ("python", "pyproject.toml"),
    ("python", "requirements.txt"),
    ("uv", "uv.lock"),
    ("node", "package.json"),
    ("rust", "Cargo.toml"),
    ("go", "go.mod"),
)


def _detect_requires_python(root: Path) -> str | None:
    pyproject = root / "pyproject.toml"
    if not pyproject.is_file():
        return None
    try:
        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return None
    val = data.get("project", {}).get("requires-python")
    return val if isinstance(val, str) else None


def _pep810_eligible(requires_python: str | None) -> bool:
    if not requires_python:
        return False
    match = re.search(r">=\s*3\.(\d+)", requires_python)
    return bool(match and int(match.group(1)) >= 15)


def _instruction_stats(root: Path) -> dict[str, dict[str, int]]:
    stats: dict[str, dict[str, int]] = {}
    for name in ("AGENTS.md", "CLAUDE.md"):
        path = root / name
        if path.is_file():
            text = path.read_text(encoding="utf-8", errors="replace")
            stats[name] = {
                "lines": len(text.splitlines()),
                "estimated_tokens": max(1, (len(text.strip()) + 3) // 4) if text.strip() else 0,
            }
    return stats


def main() -> int:
    payload = read_hook_input()
    state_dir = parse_state_dir()
    if payload.get("is_subagent") is True:
        return emit_and_exit()

    cwd_raw = payload.get("cwd") or payload.get("workspace")
    root = Path(cwd_raw).resolve() if isinstance(cwd_raw, str) and cwd_raw.strip() else Path.cwd().resolve()

    languages: list[str] = []
    manifests: list[str] = []
    for label, filename in MARKER_FILES:
        if (root / filename).is_file():
            if label not in languages:
                languages.append(label)
            manifests.append(filename)

    requires_python = _detect_requires_python(root)
    instructions = _instruction_stats(root)
    fingerprint = {
        "root": str(root),
        "languages": languages,
        "manifests": manifests,
        "requires_python": requires_python,
        "pep810_eligible": _pep810_eligible(requires_python),
        "instructions": instructions,
    }
    save_json_state(state_dir / "repo_fingerprint.json", fingerprint)

    suggestions = [
        f"{name} ({info['lines']} lines, ~{info['estimated_tokens']} tokens)"
        for name, info in instructions.items()
        if info["lines"] > 100 or info["estimated_tokens"] > 800
    ]
    if suggestions:
        return emit_and_exit({
            "additionalContext": (
                "AET SessionStart notice: Oversized instruction file(s) detected: "
                + ", ".join(suggestions)
                + ". Consider running $rethinking --tailor to compact Tier 1 instructions."
            )
        })
    return emit_and_exit()


if __name__ == "__main__":
    raise SystemExit(main())

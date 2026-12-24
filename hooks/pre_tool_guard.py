#!/usr/bin/env python3
"""PreToolUse hook: block destructive shell commands and snapshot pre-edit Python metrics."""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _hook_io import (
    analyze_python_source,
    emit_and_exit,
    extract_command,
    extract_target_path,
    file_key,
    load_json_state,
    parse_state_dir,
    read_hook_input,
    save_json_state,
)

DESTRUCTIVE_PATTERNS = (
    re.compile(r"(?i)\bgit\s+reset\s+--hard\b"),
    re.compile(r"(?i)\bgit\s+clean\s+-[a-z]*f[a-z]*d[a-z]*x|\bgit\s+clean\s+-[a-z]*x[a-z]*f|\bgit\s+clean\s+-fdx\b"),
    re.compile(r"(?i)\brm\s+-[a-z]*r[a-z]*f[a-z]*\s+(?:/\s*$|/\s|\*/|\.\.)"),
    re.compile(r"(?i)\brm\s+-[a-z]*f[a-z]*r[a-z]*\s+(?:/\s*$|/\s|\*/|\.\.)"),
)


def main() -> int:
    payload = read_hook_input()
    state_dir = parse_state_dir()
    profile = payload.get("tool_profile", "")

    if profile == "shell":
        command = extract_command(payload)
        for pattern in DESTRUCTIVE_PATTERNS:
            if pattern.search(command):
                return emit_and_exit({
                    "decision": "deny",
                    "reason": (
                        "Destructive command blocked by AET PreToolUse guard. "
                        "Announce intent and use targeted safe alternatives."
                    ),
                })
        return emit_and_exit()

    if profile == "file.modify":
        target = extract_target_path(payload)
        if target is None or target.suffix.lower() != ".py":
            return emit_and_exit()
        resolved = target.resolve()
        dirty_path = state_dir / "dirty_python_files.json"
        dirty = load_json_state(dirty_path, [])
        if not isinstance(dirty, list):
            dirty = []
        norm = str(resolved)
        if norm not in dirty:
            dirty.append(norm)
            save_json_state(dirty_path, dirty)

        if resolved.is_file():
            try:
                source = resolved.read_text(encoding="utf-8")
                metrics = analyze_python_source(source)
                metrics["path"] = norm
                all_metrics_path = state_dir / "pre_edit_metrics.json"
                all_metrics = load_json_state(all_metrics_path, {})
                if not isinstance(all_metrics, dict):
                    all_metrics = {}
                all_metrics[file_key(resolved)] = metrics
                save_json_state(all_metrics_path, all_metrics)
            except (OSError, SyntaxError, UnicodeDecodeError):
                pass
        return emit_and_exit()

    return emit_and_exit()


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""PreToolUse hook: block destructive shell commands and snapshot pre-edit Python metrics."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _hook_io import (
    analyze_python_source,
    emit_and_exit,
    event_root,
    extract_command,
    file_digest,
    parse_state_dir,
    python_paths,
    read_hook_input,
    state_db,
    tool_id,
    verification_candidate,
)

DESTRUCTIVE_PATTERNS = (
    re.compile(r"(?i)\bgit\s+reset\s+--hard\b"),
    re.compile(r"(?i)\bgit\s+clean\s+-[a-z]*f[a-z]*d[a-z]*x|\bgit\s+clean\s+-[a-z]*x[a-z]*f|\bgit\s+clean\s+-fdx\b"),
    re.compile(r"(?i)\brm\s+-[a-z]*r[a-z]*f[a-z]*\s+(?:/\s*$|/\s|\*/|\.\.)"),
    re.compile(r"(?i)\brm\s+-[a-z]*f[a-z]*r[a-z]*\s+(?:/\s*$|/\s|\*/|\.\.)"),
)


def main() -> int:
    payload = read_hook_input()
    root = event_root(payload, "PreToolUse")
    call_id = tool_id(payload)
    if root is None or call_id is None:
        return emit_and_exit()
    command = extract_command(payload)
    # Advisory guard for recognized command patterns; not a sandbox.
    for pattern in DESTRUCTIVE_PATTERNS:
        if command and pattern.search(command):
            return emit_and_exit({
                "decision": "deny",
                "reason": (
                    "Destructive command blocked by AET PreToolUse guard. "
                    "Announce intent and use targeted safe alternatives."
                ),
            })

    state_dir = parse_state_dir(payload, root)
    if state_dir is None:
        return emit_and_exit()
    if command and verification_candidate(command, root):
        with state_db(state_dir) as db:
            snapshot = [
                [edit_id, path, digest]
                for edit_id, path in db.execute("SELECT call_id, path FROM edits WHERE completed = 1")
                if (digest := file_digest(Path(path))) is not None
            ]
            db.execute("INSERT OR REPLACE INTO checks VALUES (?, ?, ?)", (call_id, command, json.dumps(snapshot)))
        return emit_and_exit()

    targets = python_paths(payload, root)
    if targets:
        with state_db(state_dir) as db:
            for target in targets:
                digest = file_digest(target)
                metrics = {}
                try:
                    metrics = analyze_python_source(target.read_text(encoding="utf-8"))
                except (OSError, SyntaxError, UnicodeDecodeError):
                    pass
                db.execute(
                    "INSERT OR IGNORE INTO edits (call_id, path, before_hash, metrics) VALUES (?, ?, ?, ?)",
                    (call_id, str(target), digest, json.dumps(metrics)),
                )
    return emit_and_exit()


if __name__ == "__main__":
    raise SystemExit(main())

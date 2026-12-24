#!/usr/bin/env python3
"""PostToolUse hook: check Python AST syntax, entropy delta, and verification clears."""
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
    profile_data,
    python_paths,
    read_hook_input,
    state_db,
    tool_id,
    verification_candidate,
)

COMPLEXITY_LIMIT = 12


def observed_passing_test(command: str, result: object) -> bool:
    if not isinstance(result, dict):
        return False
    code = result.get("exit_code")
    output = result.get("output")
    if type(code) is not int or code != 0 or not isinstance(output, str):
        return False
    # unittest discovery reports status 0 even when it runs zero tests.
    if "unittest" in command:
        return bool(re.search(r"(?m)^Ran [1-9]\d* tests? in ", output))
    return bool(re.search(r"\b[1-9]\d* passed\b", output))


def warnings_for(target: Path, before: dict) -> list[str]:
    try:
        source = target.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return []
    try:
        after = analyze_python_source(source)
    except SyntaxError as exc:
        return [f"AST syntax error in {target.name} at line {exc.lineno}, column {exc.offset}: {exc.msg}"]
    warnings: list[str] = []
    if before:
        loc_delta = after["net_loc"] - before.get("net_loc", 0)
        if loc_delta >= 40:
            warnings.append(f"Net LOC increased by +{loc_delta}")
        old_unused = set(before.get("unused_imports", {}).keys())
        new_unused = {
            name: line
            for name, line in after["unused_imports"].items()
            if name not in old_unused
        }
        old_wrappers = set(before.get("single_method_classes", []))
        new_wrappers = [c for c in after["single_method_classes"] if c not in old_wrappers]
        old_complex = before.get("complex_functions", {})
        new_complex = {
            fn: cc
            for fn, cc in after["complex_functions"].items()
            if cc > COMPLEXITY_LIMIT and cc > old_complex.get(fn, 0)
        }
    else:
        new_unused = after["unused_imports"]
        new_wrappers = after["single_method_classes"]
        new_complex = {
            fn: cc for fn, cc in after["complex_functions"].items() if cc > COMPLEXITY_LIMIT
        }

    for name, line in sorted(new_unused.items(), key=lambda kv: kv[1]):
        warnings.append(f"unused import `{name}` at line {line}")
    for cls in new_wrappers:
        warnings.append(
            f"`{cls}` appears to be a single-method class; review whether a pure function is appropriate"
        )
    for fn, cc in sorted(new_complex.items()):
        warnings.append(
            f"function `{fn}` has cyclomatic complexity {cc} (limit {COMPLEXITY_LIMIT})"
        )

    return [f"Entropy review in `{target.as_posix()}`: " + "; ".join(warnings)] if warnings else []


def main() -> int:
    payload = read_hook_input()
    root = event_root(payload, "PostToolUse")
    call_id = tool_id(payload)
    if root is None or call_id is None:
        return emit_and_exit()
    state_dir = parse_state_dir(payload, root)
    if state_dir is None:
        return emit_and_exit()
    profile = profile_data(payload, "shell")
    if profile:
        command = extract_command(payload)
        with state_db(state_dir) as db:
            snapshot = db.execute("SELECT command, edits FROM checks WHERE call_id = ?", (call_id,)).fetchone()
            db.execute("DELETE FROM checks WHERE call_id = ?", (call_id,))
            if snapshot and snapshot[0] == command and verification_candidate(command, root) and observed_passing_test(command, profile.get("result")):
                for edit_id, path, digest in json.loads(snapshot[1]):
                    if file_digest(Path(path)) == digest:
                        db.execute(
                            "DELETE FROM edits WHERE call_id = ? AND path = ? AND completed = 1",
                            (edit_id, path),
                        )
        return emit_and_exit()

    profile = profile_data(payload, "file.modify")
    if not profile or not isinstance(profile.get("result"), dict):
        return emit_and_exit()
    warnings: list[str] = []
    with state_db(state_dir) as db:
        for target in python_paths(payload, root):
            prior = db.execute(
                "SELECT before_hash, metrics FROM edits WHERE call_id = ? AND path = ?", (call_id, str(target))
            ).fetchone()
            digest = file_digest(target)
            if prior and digest is not None and prior[0] == digest:
                db.execute("DELETE FROM edits WHERE call_id = ? AND path = ?", (call_id, str(target)))
                continue
            # Error results may have partially modified files; compare actual bytes.
            before = json.loads(prior[1]) if prior and prior[1] else {}
            db.execute(
                """INSERT INTO edits (call_id, path, completed_hash, completed)
                    VALUES (?, ?, ?, 1)
                    ON CONFLICT(call_id, path) DO UPDATE SET completed_hash = excluded.completed_hash, completed = 1""",
                (call_id, str(target), digest),
            )
            warnings.extend(warnings_for(target, before))
    return emit_and_exit({"additional_context": "\n".join(warnings)}) if warnings else emit_and_exit()


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""PostToolUse hook: check Python AST syntax, entropy delta, and verification clears."""
from __future__ import annotations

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

COMPLEXITY_LIMIT = 12
VERIFY_CMD_RE = re.compile(
    r"(?i)\b(pytest|unittest|validate_repository\.py|ruff\s+check|ty\s+check)\b"
)


def _command_succeeded(payload: dict) -> bool:
    for key in ("exit_code", "exitCode", "returncode"):
        if key in payload:
            return payload[key] == 0
    result = payload.get("tool_response") or payload.get("result")
    if isinstance(result, dict):
        for key in ("exit_code", "exitCode", "returncode"):
            if key in result:
                return result[key] == 0
    return False


def main() -> int:
    payload = read_hook_input()
    state_dir = parse_state_dir()
    profile = payload.get("tool_profile", "")

    if profile == "shell":
        command = extract_command(payload)
        if VERIFY_CMD_RE.search(command) and _command_succeeded(payload):
            save_json_state(state_dir / "dirty_python_files.json", [])
        return emit_and_exit()

    if profile != "file.modify":
        return emit_and_exit()

    target = extract_target_path(payload)
    if target is None or target.suffix.lower() != ".py":
        return emit_and_exit()
    resolved = target.resolve()
    if not resolved.is_file():
        return emit_and_exit()

    try:
        source = resolved.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return emit_and_exit()

    try:
        after = analyze_python_source(source)
    except SyntaxError as exc:
        return emit_and_exit({
            "additionalContext": (
                f"AST syntax error in {target.name} at line {exc.lineno}, column {exc.offset}: "
                f"{exc.msg}. Fix the syntax error before continuing."
            )
        })

    all_metrics = load_json_state(state_dir / "pre_edit_metrics.json", {})
    before = all_metrics.get(file_key(resolved), {}) if isinstance(all_metrics, dict) else {}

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
            f"`{cls}` appears to be a single-method stateless class; flatten into a pure function"
        )
    for fn, cc in sorted(new_complex.items()):
        warnings.append(
            f"function `{fn}` has cyclomatic complexity {cc} (limit {COMPLEXITY_LIMIT})"
        )

    if warnings:
        return emit_and_exit({
            "additionalContext": (
                f"Entropy warning in `{target.as_posix()}`: "
                + "; ".join(warnings)
                + "."
            )
        })
    return emit_and_exit()


if __name__ == "__main__":
    raise SystemExit(main())

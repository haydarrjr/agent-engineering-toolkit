#!/usr/bin/env python3
"""Stop hook: prevent premature completion when Python edits or mandatory receipts are unverified."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _hook_io import emit_and_exit, load_json_state, parse_state_dir, read_hook_input


def main() -> int:
    payload = read_hook_input()
    if payload.get("continuation_active") is True:
        return emit_and_exit()

    state_dir = parse_state_dir()
    dirty = load_json_state(state_dir / "dirty_python_files.json", [])
    if isinstance(dirty, list) and dirty:
        return emit_and_exit({
            "decision": "continue",
            "reason": (
                "Modified Python modules have not been verified yet. "
                "Run the targeted test/verification command and record passing status before completing the turn."
            ),
        })

    margos_state = load_json_state(state_dir / "margos_verification_state.json", {})
    if isinstance(margos_state, dict) and margos_state.get("active") is True:
        receipt = margos_state.get("verification_receipt")
        if not isinstance(receipt, dict) or receipt.get("mandatory_by_policy") is not True or receipt.get("passed") is not True:
            return emit_and_exit({
                "decision": "continue",
                "reason": (
                    "Active MARGOS task is missing a passing Verification Governor receipt "
                    "(mandatory_by_policy=true). Complete verification before ending the turn."
                ),
            })

    return emit_and_exit()


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Stop hook: prevent premature completion when Python edits or mandatory receipts are unverified."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _hook_io import emit_and_exit, event_root, file_digest, load_json_state, parse_state_dir, read_hook_input, state_db


def main() -> int:
    payload = read_hook_input()
    if payload.get("continuation_active") is True:
        return emit_and_exit()

    root = event_root(payload, "Stop")
    if root is None or payload.get("continuation_active") is not False:
        return emit_and_exit()
    state_dir = parse_state_dir(payload, root)
    if state_dir is None:
        return emit_and_exit()
    with state_db(state_dir) as db:
        dirty = any(
            completed or before is None or file_digest(Path(path)) != before
            for path, before, completed in db.execute("SELECT path, before_hash, completed FROM edits")
        )
    if dirty:
        return emit_and_exit({
            "decision": "continue",
            "reason": (
                "Modified Python modules have no observed repository-bound passing test run. "
                f"Run the relevant suite with an absolute repository/test-root path (e.g. python -m pytest \"{root}\"), "
                "check targeted coverage, and report any remaining limitations. AET cannot establish semantic coverage from hooks."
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

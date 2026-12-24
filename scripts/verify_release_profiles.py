#!/usr/bin/env python3
"""Verify both extracted distributions with trusted source-side code, on the built revision."""
import argparse
import json
import subprocess
import tempfile
from pathlib import Path

from aet_core import ALL_SKILLS, MARKETPLACE_PREFIX, PREFIX, PluginSchemaValidator
from materialize_claude_adapter import package_builder

ROOT = Path(__file__).resolve().parents[1]


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def verify(root, prefix, revision, expected):
    root = root.resolve()
    pin, files = package_builder.source_snapshot(root, root / package_builder.MANIFEST)
    require(pin == revision, "archive does not match the requested revision")
    actual = {f.relative_to(root).as_posix() for f in root.rglob("*") if f.is_file()}
    require(actual == set(files) | {package_builder.MANIFEST}, "archive inventory differs")
    require(files == expected, "archive bytes differ from the independently checked source projection")
    plugin = json.loads(files["plugin.json"])
    require(plugin["$schema"] == prefix + "plugin.schema.json", "wrong host profile")
    errors, _ = PluginSchemaValidator.validate(root)
    require(not errors, errors)
    skills = {p.name for p in (root / "skills").iterdir() if (p / "SKILL.md").is_file()}
    require(skills == ALL_SKILLS, "skill inventory differs")
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("marketplace", type=Path)
    parser.add_argument("runtime", type=Path)
    parser.add_argument("--revision", required=True)
    args = parser.parse_args()
    # The trusted Git snapshot is independent of either ZIP's self-declared checksums.
    pin, source = package_builder.source_snapshot(ROOT)
    require(pin == args.revision, "checkout differs from expected revision")
    market = verify(args.marketplace, MARKETPLACE_PREFIX, pin, source)
    from build_release import render_profile
    runtime = verify(args.runtime, PREFIX, pin, render_profile(source, "runtime"))
    for path in ("hooks.json", "mcp.json", ".mcp.json", "hooks/hooks.json"):
        require(path not in market, "runtime metadata leaked to the Marketplace")
    require("com.openai" not in json.loads(runtime["plugin.json"])["extensions"], "runtime claims OpenAI support")
    require({n for n in runtime if n.startswith("skills/")} == {n for n in market if n.startswith("skills/")},
            "skills differ between releases")
    runtime_root = args.runtime.resolve()
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp, "AGENTS.md").write_text("Public test instruction.\n" * 110, encoding="utf-8")
        handler, = json.loads(runtime["hooks.json"])["hooks"]["SessionStart"]
        argv = [handler["command"]] + [arg.replace("${PLUGIN_ROOT}", str(runtime_root)).replace("${PLUGIN_DATA}", tmp)
                                       for arg in handler["args"]]
        event = {"hook_event_name": "SessionStart", "cwd": tmp, "session_id": "package-smoke", "source": "startup"}
        process = subprocess.run(argv, input=json.dumps(event), capture_output=True, cwd=runtime_root,
                                 text=True, timeout=15, check=True)
        require(isinstance(json.loads(process.stdout).get("additional_context"), str), "hook response missing context")
    print(f"Both release profiles verified at {pin} ({len(ALL_SKILLS)} identical skills); host UI untested.")


if __name__ == "__main__":
    main()

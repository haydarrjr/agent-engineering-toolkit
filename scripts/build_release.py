#!/usr/bin/env python3
"""Reproduce the Marketplace source and the opt-in Agent Plugins 1.1 runtime ZIPs."""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from materialize_claude_adapter import package_builder as builder

ROOT = Path(__file__).resolve().parents[1]
PROFILE = "profiles/portable-1.1/"


def render_profile(snapshot, profile):
    files = dict(snapshot)
    if profile == "runtime":
        identity = json.loads(files["plugin.json"])
        identity["$schema"] = "https://agent-plugins.org/schemas/1.1.0/plugin.schema.json"
        identity["extensions"].pop("com.openai", None)
        files["plugin.json"] = (json.dumps(identity, ensure_ascii=False, indent=2) + "\n").encode()
        for name in ("hooks.json", "mcp.json"):
            files[name] = files.pop(PROFILE + name)
        files = {name: value for name, value in files.items()
                 if not name.startswith((".agents/", ".codex-plugin/", ".github/"))}
    elif profile != "marketplace":
        raise ValueError(f"unknown profile: {profile}")
    return files


def build(profile, out, manifest=None):
    revision, snapshot = builder.source_snapshot(ROOT, manifest)
    files = render_profile(snapshot, profile)
    files[builder.MANIFEST] = builder.manifest_bytes(revision, files)
    if out.is_symlink() or not out.resolve().is_relative_to((ROOT / "dist").resolve()):
        raise ValueError("output must stay under dist/")
    return builder.write_zip(out, files)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-reproducible", action="store_true")
    parser.add_argument("--source-manifest", type=Path)
    args = parser.parse_args()
    subprocess.run([sys.executable, str(ROOT / "scripts/validate_repository.py")], check=True, cwd=ROOT)
    version = json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))["version"]
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    for profile, stem in (("marketplace", "agent-engineering-toolkit"), ("runtime", "aet-runtime-1.1")):
        output = dist / f"{stem}-{version}.zip"
        digest = build(profile, output, args.source_manifest)
        if args.check_reproducible:
            with tempfile.TemporaryDirectory(dir=dist) as tmp:
                if build(profile, Path(tmp) / "repro.zip", args.source_manifest) != digest:
                    raise SystemExit(f"{profile}: reproducibility check failed")
        print(f"{profile}: {digest}  {output.name}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Check a local AET installation without importing code from the inspected tree."""
import argparse
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMPLICIT = {"software-craft", "python-engineering-harness"}
EXPLICIT = {"margos", "rethinking", "agent-plugins-author", "repo-sculptor"}
SKILLS = IMPLICIT | EXPLICIT


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(items):
    obj = {}
    for key, value in items:
        require(key not in obj, f"duplicate JSON key: {key}")
        obj[key] = value
    return obj


def read_object(path):
    obj = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
    require(isinstance(obj, dict), f"expected an object in {path.name}")
    return obj


def check_skill(folder):
    """Check the small, fixed metadata format shipped by AET."""
    name = folder.name
    entry = (folder / "SKILL.md").read_text(encoding="utf-8")
    header = re.fullmatch(r'---\nname: ([a-z-]+)\ndescription: (".*")\n---\n([\s\S]+)', entry)
    require(header and header[1] == name and header[3].strip(), f"{name}: invalid entry point")
    description = json.loads(header[2])
    require(isinstance(description, str) and description.strip(), f"{name}: empty description")
    metadata = (folder / "agents/openai.yaml").read_text(encoding="utf-8")
    policy = re.fullmatch(
        r"interface:\n  display_name: \S.*\n  short_description: \S.*\n"
        r"  default_prompt: (.+)\npolicy:\n  allow_implicit_invocation: (true|false)\n?", metadata)
    require(policy and re.search(r"\$" + re.escape(name) + r"(?![\w-])", policy[1]),
            f"{name}: invalid invocation metadata")
    require((policy[2] == "true") == (name in IMPLICIT), f"{name}: activation policy drift")


def validate(root, expected_version=None, reference=None):
    root = root.resolve()
    for part in ("plugin.json", ".codex-plugin", ".codex-plugin/plugin.json", "skills"):
        require(not (root / part).is_symlink(), f"unexpected symbolic link: {part}")
    portable = read_object(root / "plugin.json")
    codex = read_object(root / ".codex-plugin/plugin.json")
    require(portable.get("$schema") == "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json",
            "this check requires the 1.0.0 Marketplace profile")
    for component in ("hooks.json", "mcp.json", ".mcp.json", "hooks/hooks.json"):
        require(not (root / component).exists(), f"unexpected runtime component: {component}")
    version = portable.get("version")
    require(portable.get("name") == "agent-engineering-toolkit" and
            isinstance(version, str) and re.fullmatch(r"\d+\.\d+\.\d+", version), "invalid AET identity")
    require(expected_version is None or version == expected_version,
            f"expected {expected_version}, found {version}")
    for key in ("name", "version", "description", "author", "homepage", "repository", "license"):
        require(portable.get(key) and portable[key] == codex.get(key), f"manifest mismatch: {key}")
    require(codex.get("skills") in ("./skills/", "./skills"), "unexpected skills path")
    keywords = portable.get("keywords")
    require(isinstance(keywords, list) and keywords and all(isinstance(k, str) and k for k in keywords)
            and codex.get("keywords", keywords) == keywords, "portable keyword mismatch")
    skills = root / "skills"
    require({p.name for p in skills.iterdir() if p.is_dir()} == SKILLS, "expected six AET skills")
    files = {}
    for path in skills.rglob("*"):
        require(not path.is_symlink(), f"unexpected symbolic link: {path.name}")
        if path.is_dir():
            continue
        require(path.is_file(), f"unexpected skill file: {path.name}")
        rel = path.relative_to(root)
        if "__pycache__" not in rel.parts:
            files[rel.as_posix()] = path
    for name in sorted(SKILLS):
        check_skill(skills / name)
    if reference is not None:
        # Use a separately verified release. Never derive trust from the installed cache.
        require(portable == read_object(reference / "plugin.json"), "portable manifest drift")
        canonical = read_object(reference / ".codex-plugin/plugin.json")
        normalized = {**codex, "skills": "./skills/"}
        normalized.pop("keywords", None)
        require(normalized == canonical, "Codex metadata drift")
        hashes = read_object(reference / "SOURCE-MANIFEST.json").get("files")
        require(isinstance(hashes, dict), "invalid reference file map")
        expected = {k: v for k, v in hashes.items() if k.startswith("skills/")}
        require(files.keys() == expected.keys(), "skill file inventory drift")
        for name, path in files.items():
            require(hashlib.sha256(path.read_bytes()).hexdigest() == expected[name],
                    f"skill digest mismatch: {name}")
    return version, len(files)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=Path, default=ROOT)
    parser.add_argument("--expected-version")
    parser.add_argument("--reference", type=Path, help="independently verified, extracted release")
    args = parser.parse_args()
    try:
        version, count = validate(args.root, args.expected_version, args.reference)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Installation validation: FAIL\n{exc}\n")
    print(f"Installation validation: PASS (AET {version})")
    for name in sorted(SKILLS):
        print(f"{name}: readable, {'implicit allowed' if name in IMPLICIT else 'explicit only'}")
    print(f"Verified {count} skill files against release" if args.reference else "Local metadata only")
    print("Host invocation and model execution untested.")


if __name__ == "__main__":
    main()

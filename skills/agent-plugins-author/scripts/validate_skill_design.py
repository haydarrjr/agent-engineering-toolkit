#!/usr/bin/env python3
"""Portable skill metadata and local-link checks, not a behavioral score."""
import argparse
import json
import re
from pathlib import Path

NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
FIELDS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
FM = re.compile(r"\A---\r?\n(.*?)\r?\n---(?:\r?\n|\Z)", re.S)


class Unverified(ValueError):
    pass


def parse_frontmatter(text):
    match = FM.match(text)
    if not match:
        raise ValueError("missing YAML frontmatter")
    block = match[1]
    # The bundled skills use flat string scalars. Arbitrary YAML needs a real parser.
    result = {}
    try:
        for line in block.splitlines():
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            row = re.fullmatch(r"([a-z][a-z0-9-]*):\s+(.+)", line)
            if not row:
                raise Unverified("complex YAML")
            key, value = row.groups()
            if key in result:
                raise ValueError("duplicate metadata key: " + key)
            if value.startswith('"'):
                value = json.loads(value)
                if not isinstance(value, str):
                    raise Unverified("complex YAML")
            elif value.startswith("'") and value.endswith("'"):
                value = value[1:-1].replace("''", "'")
            elif (value[0] in "|>[{&*!?'\"" or ": " in value or " #" in value
                  or value.casefold() in {"true", "false", "null", "yes", "no", "on", "off", "~"}
                  or re.fullmatch(r"[-+]?\d+(?:\.\d+)?", value)):
                raise Unverified("complex YAML")
            result[key] = value
        return result
    except (Unverified, json.JSONDecodeError):
        try:
            import yaml
        except ImportError as exc:
            raise Unverified("complex YAML requires an operator-installed YAML parser") from exc

        class UniqueLoader(yaml.SafeLoader):
            pass

        def mapping(loader, node):
            output = {}
            for k, v in node.value:
                key = loader.construct_object(k, deep=True)
                if not isinstance(key, str) or key in output:
                    raise ValueError("non-string or duplicate YAML key")
                output[key] = loader.construct_object(v, deep=True)
            return output

        UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, mapping)
        try:
            return yaml.load(block, Loader=UniqueLoader)
        except yaml.YAMLError as exc:
            raise ValueError("invalid YAML metadata") from exc


def validate(root):
    errors, warnings, unknown = [], [], []
    skill_root = root / "skills"
    if not skill_root.is_dir():
        return ["missing skills/ directory"], warnings, unknown
    for folder in sorted(p for p in skill_root.iterdir() if p.is_dir() or p.is_symlink()):
        path = folder / "SKILL.md"
        prefix = folder.name + ": "
        if folder.is_symlink() or path.is_symlink() or not path.is_file():
            errors.append(prefix + "missing or unsafe SKILL.md")
            continue
        try:
            text = path.read_text(encoding="utf-8")
            meta = parse_frontmatter(text)
        except Unverified as exc:
            unknown.append(prefix + str(exc))
            continue
        except (OSError, ValueError) as exc:
            errors.append(prefix + str(exc))
            continue
        if not isinstance(meta, dict):
            errors.append(prefix + "metadata must be a mapping")
            continue
        extra = set(meta) - FIELDS
        if extra:
            errors.append(prefix + "nonportable metadata fields: " + ", ".join(sorted(extra)))
        name, desc = meta.get("name"), meta.get("description")
        if not isinstance(name, str) or not NAME.fullmatch(name) or len(name) > 64 or name != folder.name:
            errors.append(prefix + "name must match directory and portable 1-64 character syntax")
        if not isinstance(desc, str) or not desc.strip() or len(desc) > 1024:
            errors.append(prefix + "description must be a nonempty string of at most 1024 characters")
        elif len(desc) > 240 or len(desc) < 20:
            warnings.append(prefix + "review description specificity/context budget (local heuristic)")
        for key in ("license", "compatibility", "allowed-tools"):
            if key in meta and not isinstance(meta[key], str):
                errors.append(prefix + key + " must be a string")
        if isinstance(meta.get("compatibility"), str) and not 1 <= len(meta["compatibility"]) <= 500:
            errors.append(prefix + "compatibility must contain 1-500 characters")
        if "metadata" in meta and (not isinstance(meta["metadata"], dict) or
                not all(isinstance(k, str) and isinstance(v, str) for k, v in meta["metadata"].items())):
            errors.append(prefix + "metadata must map strings to strings")
        if len(text.splitlines()) > 500:
            warnings.append(prefix + "consider progressive disclosure (over 500 lines)")
        for link in re.findall(r"\]\(((?:\./)?(?:references|scripts|assets)/[^)\s]+)\)", text):
            target = folder / link.split("#", 1)[0]
            if not target.resolve().is_relative_to(folder.resolve()) or target.is_symlink() or not target.is_file():
                errors.append(prefix + "broken or escaping local reference: " + link)
    return errors, warnings, unknown


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", default=".")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    errors, warnings, unknown = validate(Path(args.root).resolve())
    status = "FAIL" if errors else "UNVERIFIED" if unknown else "PASS"
    if args.json:
        print(json.dumps({"status": status, "errors": errors, "warnings": warnings,
                          "unverified": unknown, "evidence_boundary": "source metadata only"}, indent=2))
    else:
        print("Skill design validation:", status)
        for label, values in (("ERROR", errors), ("WARN", warnings), ("UNVERIFIED", unknown)):
            for value in values:
                print(label + ":", value)
    return 1 if errors else 2 if unknown else 0


if __name__ == "__main__":
    raise SystemExit(main())

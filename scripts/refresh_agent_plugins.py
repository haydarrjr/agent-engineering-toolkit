#!/usr/bin/env python3
"""Read-only upstream observation and isolated JSON-only draft probe."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = "agentplugins/agent-plugins-spec"
API = "https://api.github.com/repos/" + REPOSITORY
SHA = re.compile(r"[0-9a-f]{40}")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def valid_sha(value):
    return isinstance(value, str) and bool(SHA.fullmatch(value))


def git_blob_sha(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()


def unique_pairs(pairs):
    result = {}
    for k, v in pairs:
        require(k not in result, f"duplicate JSON key: {k}")
        result[k] = v
    return result


def reject_constant(value):
    raise ValueError("nonfinite JSON: " + value)


def parse(data):
    return json.loads(data, object_pairs_hook=unique_pairs, parse_constant=reject_constant)


def fetch(path):
    # Callers construct only fixed API paths or validated hex SHAs.
    request = urllib.request.Request(API + path, headers={"Accept": "application/vnd.github+json",
                                                         "User-Agent": "aet-upstream-observer"})
    with urllib.request.urlopen(request, timeout=20) as response:
        require(response.geturl().startswith(API + "/"), "unexpected upstream redirect")
        data = response.read(4_000_001)
    require(len(data) <= 4_000_000, "upstream response exceeds limit")
    return parse(data)


def blob(sha):
    require(valid_sha(sha), "invalid blob SHA")
    data = fetch("/git/blobs/" + sha)
    require(data.get("sha") == sha and data.get("encoding") == "base64", "blob identity mismatch")
    raw = base64.b64decode(data["content"])
    require(git_blob_sha(raw) == sha, "blob checksum mismatch")
    return raw


def validate_lock(lock):
    require(lock.get("schema_version") == 1 and lock.get("repository") == REPOSITORY, "invalid lock authority")
    require(lock["adopted"]["version"] == "1.0.0" and lock["adopted"]["status"] == "PUBLISHED",
            "production baseline must be published 1.0.0")
    for key in ("adopted", "observed"):
        block = lock[key]
        require(valid_sha(block["commit"]) and valid_sha(block["tree"]), "invalid source identity")
        require(all(valid_sha(sha) for sha in block["blobs"].values()), "invalid blob identity")
    require(all(lock["observed"]["blobs"].get(path) == sha for path, sha in lock["adopted"]["blobs"].items()),
            "recorded published baseline conflict")
    require(any(v == {"version": "1.1.0", "status": "WORKING_DRAFT"} for v in lock["observed"]["versions"]),
            "draft status missing")


def observe(lock):
    ref = fetch("/git/ref/heads/main")["object"]["sha"]
    require(valid_sha(ref), "invalid HEAD identity")
    commit = fetch("/git/commits/" + ref)
    require(commit["sha"] == ref and valid_sha(commit["tree"]["sha"]), "commit/tree identity mismatch")
    tree = commit["tree"]["sha"]
    items = fetch("/git/trees/" + tree + "?recursive=1")
    require(items.get("sha") == tree and not items.get("truncated"), "incomplete or mismatched tree")
    entries = {row["path"]: row["sha"] for row in items["tree"] if row["type"] == "blob"
               and re.fullmatch(r"(?:spec/\d+\.\d+\.\d+\.md|schemas/\d+\.\d+\.\d+/[^/]+\.json)", row["path"])}
    require(all(valid_sha(v) for v in entries.values()), "invalid upstream blob identity")
    versions = []
    for path, sha in sorted(entries.items()):
        match = re.fullmatch(r"spec/(\d+\.\d+\.\d+)\.md", path)
        if match:
            source = blob(sha).decode("utf-8")
            status = re.search(r"\*\*Status: (Published|Working Draft)\*\*", source, re.I)
            require(status is not None, "unknown upstream publication status: " + path)
            versions.append({"version": match[1], "status": status[1].upper().replace(" ", "_")})
    require(any(v == {"version": "1.0.0", "status": "PUBLISHED"} for v in versions), "published baseline missing")
    changed = [path for path, sha in lock["adopted"]["blobs"].items() if entries.get(path) != sha]
    newer = [v["version"] for v in versions if v["status"] == "PUBLISHED" and v["version"] != "1.0.0"]
    status = ("PUBLISHED_CHANGE" if changed or newer else "DRAFT_AVAILABLE"
              if any(v["status"] == "WORKING_DRAFT" for v in versions) else "NO_CHANGE")
    return {"status": status, "freshness": "FETCHED", "commit": ref, "tree": tree, "versions": versions,
            "published_blob_changes": changed, "newer_published": newer, "blobs": entries,
            "production_changed": False}


def draft_probe(lock, package, schema_dir, online):
    package = package.resolve()
    require(package.is_dir() and package != ROOT, "draft package must be isolated")
    require(schema_dir is not None or online, "provide pinned local schemas or explicitly use --online")
    try:
        from jsonschema import Draft202012Validator
    except ImportError as exc:
        raise RuntimeError("optional jsonschema validator is unavailable; no probe performed") from exc
    validated = []
    for filename, schema_name in (("plugin.json", "plugin.schema.json"), ("mcp.json", "mcp.schema.json"),
                                  ("hooks.json", "hooks.schema.json")):
        path = package / filename
        if filename != "plugin.json" and not path.exists() and not path.is_symlink():
            continue
        require(path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(package),
                "unsafe or missing draft component: " + filename)
        key = "schemas/1.1.0/" + schema_name
        expected = lock["observed"]["blobs"][key]
        if schema_dir is not None:
            schema_path = schema_dir / schema_name
            require(schema_path.is_file() and not schema_path.is_symlink(), "missing pinned schema: " + schema_name)
            data = schema_path.read_bytes()
        else:
            data = blob(expected)
        require(git_blob_sha(data) == expected, "draft schema blob mismatch: " + schema_name)
        schema = parse(data)
        require(schema["$id"] == "https://agent-plugins.org/schemas/1.1.0/" + schema_name,
                "draft schema ID mismatch")
        instance = parse(path.read_bytes())
        Draft202012Validator.check_schema(schema)
        # The pinned schemas use local refs; refuse remote resolution.
        def check_refs(value):
            if isinstance(value, dict):
                for k, v in value.items():
                    if k in ("$ref", "$dynamicRef"):
                        require(isinstance(v, str) and v.startswith("#"), "remote schema reference refused")
                    check_refs(v)
            elif isinstance(value, list):
                for v in value:
                    check_refs(v)
        check_refs(schema)
        errors = list(Draft202012Validator(schema).iter_errors(instance))
        require(not errors, f"{filename}: {len(errors)} schema violation(s)")
        validated.append(filename)
    return {"status": "DRAFT_SCHEMA_PASS", "commit": lock["observed"]["commit"],
            "validated": validated, "production_changed": False, "hooks_executed": False,
            "evidence_boundary": "schema-only experimental probe; no semantic or host conformance claim"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--online", action="store_true")
    parser.add_argument("--draft-probe", type=Path)
    parser.add_argument("--schema-dir", type=Path)
    args = parser.parse_args()
    try:
        lock = parse((ROOT / "provenance/agent-plugins-upstream.json").read_bytes())
        validate_lock(lock)
        if args.draft_probe:
            result = draft_probe(lock, args.draft_probe, args.schema_dir, args.online)
        elif args.online:
            result = observe(lock)
        else:
            result = {"status": "DRAFT_AVAILABLE", "freshness": "RECORDED_ONLY", "lock": lock,
                      "production_changed": False}
        print(json.dumps(result, indent=2))
        return 0
    except RuntimeError as exc:
        print(json.dumps({"status": "UNVERIFIED", "reason": str(exc), "production_changed": False}))
        return 2
    except (OSError, ValueError, KeyError, TypeError) as exc:
        status = "SOURCE_UNAVAILABLE" if isinstance(exc, OSError) else "SOURCE_CONFLICT"
        print(json.dumps({"status": status, "reason": str(exc)[:240], "production_changed": False}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

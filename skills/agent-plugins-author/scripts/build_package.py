#!/usr/bin/env python3
"""Build from a committed Git snapshot or an explicitly trusted export manifest."""
import argparse
import hashlib
import json
import re
import subprocess
import zipfile
from pathlib import Path, PurePosixPath

MANIFEST = "SOURCE-MANIFEST.json"
SKIP = {".git", "dist", "build", "__pycache__", ".venv", ".agent-evaluation", ".aet-tailoring",
        ".pytest_cache", ".mypy_cache", ".ruff_cache", ".vscode", ".idea", ".aet"}


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def safe_path(root, name):
    rel = PurePosixPath(name)
    require(name == rel.as_posix() and not rel.is_absolute() and
            not set(rel.parts) & (SKIP | {"..", "."}) and
            not any(re.search(r'[\\:\x00-\x1f\x7f]', part) for part in rel.parts),
            "unsafe package path: " + name)
    require(name != MANIFEST and rel.name != ".env" and not rel.name.startswith(".env.") and
            rel.suffix.lower() not in {".pem", ".key", ".p12", ".pfx", ".db", ".sqlite", ".sqlite3"},
            "sensitive or reserved package path: " + name)
    path = root.joinpath(*rel.parts)
    require(path.resolve().is_relative_to(root) and path.is_file() and
            not any(p.is_symlink() for p in (path, *path.parents) if p != root and p.is_relative_to(root)),
            "unsafe or missing package path: " + name)
    return path


def git(root, *args):
    try:
        return subprocess.run(["git", "-C", str(root), *args], check=True,
                              capture_output=True).stdout
    except (OSError, subprocess.CalledProcessError) as exc:
        raise ValueError("committed Git root required; use --source-manifest for a verified export") from exc


def unique_pairs(items):
    result = {}
    for key, value in items:
        require(key not in result, "duplicate source manifest key")
        result[key] = value
    return result


def source_snapshot(root, source_manifest=None):
    """Read only named, hash-verified regular files; never walk a workspace."""
    root = root.resolve()
    sources = {}
    names = set()
    def add(name, expected, git_blob=False):
        require(isinstance(name, str) and name.casefold() not in names,
                "duplicate or case-colliding package path")
        path = safe_path(root, name)
        data = path.read_bytes()
        if git_blob:
            header = b"blob " + str(len(data)).encode("ascii") + b"\0"
            actual = hashlib.new("sha1" if len(expected) == 40 else "sha256", header + data).hexdigest()
        else:
            actual = sha256(data)
        require(actual == expected, "source digest mismatch: " + name)
        names.add(name.casefold())
        sources[name] = data
    if source_manifest is None:
        require(Path(git(root, "rev-parse", "--show-toplevel").decode().strip()).resolve() == root,
                "package root must be the Git worktree root")
        revision = git(root, "rev-parse", "HEAD").decode().strip()
        require(re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", revision), "invalid source revision")
        entries = git(root, "ls-tree", "-r", "-z", "--full-tree", revision)
        for entry in entries.decode("utf-8").split("\0"):
            if not entry:
                continue
            meta, name = entry.split("\t", 1)
            mode, kind, oid = meta.split()
            require(kind == "blob" and mode in {"100644", "100755"},
                    "unsafe nonregular Git entry: " + name)
            add(name, oid, git_blob=True)
    else:
        manifest = json.loads(Path(source_manifest).read_text(encoding="utf-8"),
                              object_pairs_hook=unique_pairs)
        require(isinstance(manifest, dict) and set(manifest) == {"schema_version", "source_revision", "files"} and
                type(manifest["schema_version"]) is int and manifest["schema_version"] == 1 and
                isinstance(manifest["files"], dict), "invalid source manifest")
        revision = manifest["source_revision"]
        require(revision is None or isinstance(revision, str) and
                re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", revision), "invalid source revision")
        for name, expected in manifest["files"].items():
            require(isinstance(expected, str) and re.fullmatch(r"[0-9a-f]{64}", expected),
                    "invalid source manifest digest")
            add(name, expected)
    require("plugin.json" in sources, "missing source plugin.json")
    return revision, dict(sorted(sources.items()))


def manifest_bytes(revision, sources):
    return (json.dumps({"schema_version": 1, "source_revision": revision,
                        "files": {name: sha256(data) for name, data in sorted(sources.items())}},
                       indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def write_zip(out, sources):
    epoch = (2026, 9, 17, 0, 0, 0)
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, data in sorted(sources.items()):
            info = zipfile.ZipInfo(name, epoch)
            info.external_attr = 0o644 << 16
            archive.writestr(info, data)
    return sha256(out.read_bytes())


def build(root, out, source_manifest=None):
    require(not out.is_symlink(), "output cannot be a symlink")
    root, out = root.resolve(), out.resolve()
    revision, sources = source_snapshot(root, source_manifest)
    require(not out.is_relative_to(root) or out.is_relative_to(root / "dist"),
            "in-repository package output must be under dist/")
    sources[MANIFEST] = manifest_bytes(revision, sources)
    out.parent.mkdir(parents=True, exist_ok=True)
    return write_zip(out, sources)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", default=".")
    parser.add_argument("--out", default="dist/agent-engineering-toolkit.zip")
    parser.add_argument("--source-manifest", type=Path,
                        help="explicitly trusted export manifest (verify its provenance first)")
    args = parser.parse_args()
    root = Path(args.root).resolve()
    out = root / args.out
    try:
        print(build(root, out, args.source_manifest), out)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        parser.exit(1, "Package build refused: " + str(exc) + "\n")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
import argparse
import hashlib
import zipfile
from pathlib import Path

SKIP = {".git", "dist", "build", "__pycache__", ".venv", ".agent-evaluation",
        ".pytest_cache", ".mypy_cache", ".ruff_cache"}


def files(root, exclude=None):
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root)
        if any(part in SKIP for part in rel.parts):
            continue
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            raise ValueError("unsafe package path: " + rel.as_posix())
        if path.is_file() and path.resolve() != exclude:
            if path.name == ".env" or path.name.startswith(".env.") or path.suffix.lower() in {".pem", ".key", ".p12", ".pfx"}:
                raise ValueError("sensitive package path: " + rel.as_posix())
            yield path


def build(root, out):
    root, out = root.resolve(), out.resolve()
    sources = list(files(root, out))
    epoch = (2026, 9, 17, 0, 0, 0)
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sources:
            info = zipfile.ZipInfo(path.relative_to(root).as_posix(), epoch)
            info.external_attr = 0o644 << 16
            archive.writestr(info, path.read_bytes())
    return hashlib.sha256(out.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", nargs="?", default=".")
    parser.add_argument("--out", default="dist/agent-engineering-toolkit.zip")
    args = parser.parse_args()
    root = Path(args.root).resolve()
    out = (root / args.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    print(build(root, out), out)


if __name__ == "__main__":
    main()

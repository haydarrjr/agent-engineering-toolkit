# Releasing

Releases are immutable source snapshots.

1. Update `CHANGELOG.md` and version fields in `plugin.json`, `.codex-plugin/plugin.json`, `pyproject.toml`, `CITATION.cff`, `.github/plugin/marketplace.json`, and `provenance/imports.json`.
2. Render/check the Codex and GitHub Copilot marketplace surfaces independently.
3. Run `python scripts/validate_repository.py`, `python scripts/validate_margos_host_adapters.py`, and the full unit test suite.
4. Run `python scripts/build_release.py --check-reproducible`.
5. Review provenance and secret-hygiene output. For changes to agent behavior, record applicable L2/L3 evidence or explicitly qualify the release as source-only. Never claim live provider compatibility from CI. For Claude Code targets generate and validate the native adapter independently.
6. For an authorized source release, set `.github/release-version` to the reviewed version in the release PR. Leave it unchanged on ordinary merges. Merge through the normal review path.
7. After all three validation jobs pass on main, the release job compares the request with the first parent. A changed request must match the manifest and a populated changelog section. The job tags the merged SHA, publishes the tested archive, checksum and changelog notes, then downloads and compares both assets. On a failed attempt inspect the tag and release before rerunning the job. Never move a published tag or replace assets automatically.

A tag or package build is not proof that any external marketplace or host has installed the release.

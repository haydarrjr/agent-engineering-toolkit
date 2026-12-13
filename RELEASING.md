# Releasing

Releases are immutable source snapshots. Build only from the committed Git root. Each selected regular file must match its Git blob; untracked and ignored files are not enumerated. The archive adds SOURCE-MANIFEST.json with the exact revision and SHA-256 file map. For verified exported releases, explicitly pass --source-manifest SOURCE-MANIFEST.json; verify the release checksum first. No automatic fallback to arbitrary directory traversal. A standalone package may use an independently reviewed manifest with source_revision null; it is not a signed release.

1. Update `CHANGELOG.md` and version fields in `plugin.json`, `.codex-plugin/plugin.json`, `pyproject.toml`, `CITATION.cff`, `.github/plugin/marketplace.json`, and `provenance/imports.json`.
2. Render/check the Codex and GitHub Copilot marketplace surfaces independently.
3. Run `python scripts/validate_repository.py`, `python scripts/validate_margos_host_adapters.py`, and the full unit test suite.
4. Run `python scripts/build_release.py --check-reproducible`. Check the extracted release with `python scripts/validate_installation.py <checkout> --reference <extracted-release>`. After Marketplace sync, repeat with the installed root and a checksum-verified reference. Record live host invocation separately.
5. Review provenance and secret-hygiene output. For changes to agent behavior, record applicable L2/L3 evidence or explicitly qualify the release as source-only. Never claim live provider compatibility from CI. Generate and check the Claude and Copilot native source adapters independently. These are optional target formats, not proof of installation or activation.
6. For an authorized source release, set `.github/release-version` to the reviewed version in the release PR. Leave it unchanged on ordinary merges. Merge through the normal review path.
7. After all three validation jobs pass on main, the release job compares the request with the first parent. A changed request must match the manifest and a populated changelog section. The job tags the merged SHA, publishes the tested archive, checksum and changelog notes, then downloads and compares both assets. On a failed attempt inspect the tag and release before rerunning the job. Never move a published tag or replace assets automatically.

A tag or package build is not proof that any external marketplace or host has installed the release.

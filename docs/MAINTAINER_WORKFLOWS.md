# Maintainer workflows

AET is structured around observable OSS maintenance work rather than one-off prompt files.

## Pull requests

Use Codex or another coding agent for bounded implementation, review assistance, affected-test selection, and release-note drafting. MARGOS may route independent obligations to host-native children when the host proves the capability; the root remains responsible for integration and final evidence. Human maintainers retain merge and release authority.

## Issues

Triage bug reports into reproducible defects, compatibility reports, documentation gaps, or feature requests. Prefer small issues with a concrete completion condition.

## Releases

Use source validation, client-surface reconciliation, and reproducible package checks before tagging. Treat host installation, delegated child execution, exact automatic model selection, and marketplace publication as separate evidence.

## Security

Keep public issue triage separate from private vulnerability handling. Never paste secrets or private downstream configuration into public debugging artifacts.

## Evidence to track

For ecosystem and maintenance reporting, track only real public signals: stars, forks, contributors, external issues/PRs, release downloads where available, installations where a host exposes them, and maintainer activity such as triage/review/release work. Never manufacture or infer adoption.

## Branch maintenance

The separate manual maintenance workflow accepts one reviewed, merged branch and its exact SHA. Only run from main with explicit confirmation. The job checks ancestry and uses a lease to reject a changed branch. Normal CI and release jobs never delete branches.

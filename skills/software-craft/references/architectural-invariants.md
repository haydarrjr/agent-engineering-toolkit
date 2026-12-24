# Architectural invariants

Load only when a change crosses layers, adds a module, or grows large.

## Layer direction

Domain and core modules never import adapters (CLI, HTTP handlers, UI). Dependencies point inward. Where the repository has no test for this, add a small structural test that parses imports with `ast` and fails on an inward-to-outward import.

## Diff budget and gold-plating

Stay inside the requested scope. Do not add abstraction layers, unused optional arguments, speculative configuration, or style changes in unrelated files. Every added line should serve the stated outcome.

## Atomic slicing

If a change exceeds about 400 net LOC or touches more than two independent architectural layers, split it into ordered commits or PRs. Each slice builds and passes its own tests.

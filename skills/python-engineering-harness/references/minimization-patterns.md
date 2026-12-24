# Python minimization patterns

Minimization removes structural entropy, never readability. No single-letter names, no dense nested comprehensions.

## Four stages ("prune first, then flatten")

1. Delete unused imports, unused locals and commented-out code.
2. Delete symbols unreachable from entry points (`__main__`, tests, `[project.scripts]`, `__all__`, framework-decorated handlers).
3. Flatten single-method stateless classes and pass-through wrappers into module-level functions; merge duplicated blocks of eight lines or more.
4. Remove unused dependencies from `pyproject.toml`.

Run the target tests after each wave and revert a wave that breaks them. Record net LOC change, removed symbols and test outcome in `MINIMIZATION_RECEIPT.json`.

## Standard library substitutions

- `os.path` chains become `pathlib.Path`.
- `tomli` becomes `tomllib` on Python 3.11 and newer.
- Boilerplate value classes become `@dataclass(slots=True, frozen=True)`.

## Lazy imports by version

- `requires-python` 3.15 or newer: heavy imports used by one CLI subcommand may use PEP 810 `lazy import`. Add a test pass with `PYTHONLAZYIMPORTS=none`.
- Older targets: never emit PEP 810 syntax. Use a function-local import or an `if TYPE_CHECKING:` block.

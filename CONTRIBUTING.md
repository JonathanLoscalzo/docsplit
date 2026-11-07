# Contributing

1. `uv sync --all-extras && prek install`
2. Make a focused change with tests. New behavior in a stage needs a test next to the others in
   `tests/`; a new stage must keep `tests/test_architecture.py` green.
3. Run `uv run ruff format && uv run ruff check && uv run pyright && uv run pytest`.
4. Use [Conventional Commits](https://www.conventionalcommits.org) (`feat:`, `fix:`, `docs:`,
   `chore:`). `release-please` derives versions and the changelog from them.

## Rules of the house

- A stage reads fields of `State` and returns a `StageResult`; it never calls another stage module.
- Stages and clients depend on `core`, never the other way around.
- Prompts are immutable: add `v2`, don't edit `v1`.
- External tools are never trusted: validate their output and clean up what you create.
- Simulated components (`fake_*`) must stay clearly labeled as simulated.

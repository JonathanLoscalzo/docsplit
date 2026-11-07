# Development

## Setup

```bash
uv sync --all-extras --all-packages     # library, plugins, dev tools
cp .env.example .env                    # only needed for the real (cloud) pipelines
prek install                            # git hooks (pre-commit compatible)
```

Python 3.11+ (3.12 pinned in `.python-version`). `uv` manages the virtualenv in `.venv`.

## Everyday commands

| Task | Command |
|---|---|
| Tests (library + plugin) | `uv run pytest` (add `--cov` for coverage) |
| Format | `uv run ruff format` |
| Lint | `uv run ruff check` (line length 120, rules in `pyproject.toml`) |
| Types | `uv run pyright` and `uv run ty check src plugins tests` |
| Security | `uv run bandit -c pyproject.toml -r src plugins/docsplit-strands/src` |
| All hooks | `prek run --all-files` |
| Compare a saved record with the expected answer | `uv run python scripts/diff_record.py <record.json> <dataset.json>` |
| Re-score saved records (no model calls) | `uv run python scripts/rescore.py <dataset.json> tmp` |
| Regenerate the demo packet | `uv run python scripts/make_example_packet.py` |
| Regenerate the synthetic dataset | `uv run python scripts/gen_sample_dataset.py` |

Ruff is the only formatter and linter (flake8, black and pylint are deliberately not used); VS Code settings in
`.vscode/` turn flake8 off and format on save with ruff.

## Tests

- `tests/` covers the library: architecture rules, stages, pipeline build and run, optimizers (including real
  `qpdf` when installed), the harness and scoring, records, the CLI, HTTP and MCP clients.
- `plugins/docsplit-strands/tests/` runs the **real** Strands `Agent` against a scripted model, so there is no
  network and no credentials. A RapidOCR test is skipped when the `ocr` extra is missing.
- Tests never call a cloud model. Anything that does must be run by hand.
- `tests/test_architecture.py` enforces the layering (see [architecture.md](architecture.md)).

## Repository layout

```text
src/docsplit/        core, stages, pipeline, harness, service, clients (see architecture.md)
plugins/             workspace members; each is an installable package registered through entry points
examples/            pipelines, datasets, a generated demo packet, a custom stage
scripts/             generators and the record diff tool
tests/               library tests
docs/                this documentation
```

`tmp/` (run records, local samples) and `.env` are ignored by git; nothing in them is meant to be committed.

## CI and releases

- GitHub Actions: `ci.yml` runs lint (ruff, pyright, ty, bandit), tests on Python 3.11 to 3.13 with coverage, and a
  package build. `release-please.yml` opens release pull requests.
- Commits follow [Conventional Commits](https://www.conventionalcommits.org) (`feat:`, `fix:`, `docs:`, `chore:`);
  release-please derives the next version and the changelog from them.
- Dependabot updates dependencies and actions weekly.
- A `Dockerfile` builds the HTTP API image.

## Conventions

- Stages and clients depend on `core`, never the reverse; stage modules never import each other.
- Prompts are immutable: add `v2`, do not edit `v1`.
- External tools and models are never trusted: validate and degrade.
- Simulated components (`fake_*`) stay clearly labelled as simulated.
- New behavior needs a test; a new parameter needs a line in [stages.md](stages.md).

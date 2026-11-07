# docsplit

Modular, asyncio-first pipeline for splitting multi-document PDF packets into documents.

A "packet" is one long PDF with many documents inside (forms, annexes, covers). `docsplit` finds
where each one starts and ends and labels it against a **checklist** you provide. The point of the
project is not one clever prompt: it is an architecture where every step is a swappable **stage**,
every stage reports the same **metadata**, and every strategy can be compared on the same **harness**.

```text
Packet ──▶ optimize ──▶ extract ──▶ detect ──▶ validate ──▶ SplitResult + metrics + spans
           (qpdf…)      (text/OCR)  (LLM)      (rules)
              ▲            ▲           ▲
              └── each one: a Protocol, a plugin, optional (`when:`), and fully measured
```

**Documentation:** [docs/README.md](docs/README.md) explains the concepts, pipelines, stages, models, evals,
metrics and how to extend everything.

## Why

- **Try strategies without touching the harness.** Multimodal vs. text+OCR is a YAML diff.
- **Measure everything the same way.** Every stage returns tokens, pages, bytes, cost, retries,
  duration and spans.
- **Many clients, one service.** CLI, HTTP (FastAPI) and MCP are thin wrappers over `SplitService`.
- **Scale later without rewriting.** Stages exchange serializable models and pass blobs by URI, so
  the in-process runner can be replaced by a queue or workflow engine.

## Quick start

```bash
uv sync --all-extras --all-packages
cp .env.example .env            # then edit it (gitignored)
```

**1. Try it without any model** (synthetic dataset, simulated LLM/OCR: no keys, no network)

```bash
uv run docsplit eval examples/pipelines/*.yaml --dataset examples/dataset.json
uv run docsplit compare examples/pipelines/ocr_llm.yaml examples/pipelines/ocr_fallback_llm.yaml \
    --dataset examples/dataset.json
```

**2. Split a PDF** with a real model. `examples/packet/` holds a small synthetic scanned packet (6 image-only
pages: a cover, two forms and an annex), so the OCR path really runs. Needs the Strands pipelines of
[plugins/docsplit-strands](plugins/docsplit-strands/README.md) and a configured `.env`:

```bash
aws sso login --profile "$AWS_PROFILE"
uv run docsplit split examples/packet/packet.pdf \
    --checklist examples/packet/checklist.json \
    --pipeline plugins/docsplit-strands/pipelines/strands_ocr_llm.yaml
```

Replace the three paths with your own PDF, checklist (a list of `{"id": ..., "name": ...}`) and
pipeline. Run from the repo root (the `.env` and relative paths are read from the working directory).
It prints the documents with their page ranges, tokens and time, and saves the full record (see
*Saved results*). Add `--json` for the whole result on stdout. Regenerate the example with
`uv run python scripts/make_example_packet.py`.

**3. Evaluate strategies on real PDFs** against a golden dataset (format below)

```bash
uv run docsplit eval plugins/docsplit-strands/pipelines/*.yaml --dataset examples/packet/dataset.json
uv run docsplit compare a.yaml b.yaml --dataset my_dataset.json
```

**4. Serve it** to other programs

```bash
uv run docsplit serve --pipelines <dir with pipeline YAMLs>   # HTTP, docs at /docs
uv run docsplit mcp   --pipelines <dir with pipeline YAMLs>   # MCP: split_packet, list_pipelines
```

```bash
# call the HTTP API with a real PDF on the server's disk
jq -n --slurpfile c checklist.json \
  '{pipeline: "strands_ocr_llm", checklist: {items: $c[0]},
    packet: {id: "p1", uri: "/abs/path/packet.pdf", page_count: 12}}' \
  | curl -s localhost:8000/v1/split -H 'content-type: application/json' -d @-
```

> The `fake_*` components are **simulated**: their costs, tokens and accuracy are made up to show
> the shape of the trade-offs. Plug a real adapter for any provider by implementing the `LLM` or
> `OcrEngine` protocol (`docsplit.core.llm`) and registering it.

### Golden dataset format

```json
{"cases": [{
  "id": "case-1",
  "packet":    {"id": "case-1", "uri": "/abs/path/packet.pdf", "page_count": 12, "size_bytes": 700000},
  "checklist": {"items": [{"id": "FORM_A", "name": "Identification form"}]},
  "expected":  {"documents": [{"item_id": "FORM_A", "page_start": 1, "page_end": 4}]}
}]}
```

Scoring matches documents by `item_id`; one span per id (a known limit: repeated forms, or two
items sharing the same pages, score as partial matches). If humans labelled only some of the documents, add
`"ground_truth": "partial"` to the case so extra documents on unlabelled pages are reported
(`unlabelled`) instead of lowering precision. Details: [docs/evals.md](docs/evals.md).

## A pipeline is data

```yaml
name: ocr_fallback_llm
stages:
  - optimize: {use: fake_shrink, when: "size_mb > 20"}   # sometimes
  - extract:
      use: ocr_fallback
      min_quality: 0.6
      base: {use: inline}
      engine: {use: fake_ocr}
  - detect:
      use: chunked
      chunk_size: 6
      inner: {use: ocr_llm, llm: {use: fake_text}}
  - validate: {use: coverage}
```

Real optimizers are available too (the `fake_*` ones are only for the demo). Try the fast tool
first and fall back to the robust one, keeping the smallest valid result:

```yaml
- optimize:
    use: chain
    target_mb: 20            # stop as soon as the packet is small enough
    stages: [{use: pdfcpu}, {use: qpdf}]
    when: "size_mb > 20"
```

Each tool writes into a private temp directory that is deleted when the run ends; a result is only
accepted if the tool succeeded, the file shrank and the page count held (`missing` binaries are
reported, never fatal).

Stages declare `needs` / `provides`; the builder rejects a pipeline whose inputs nobody produces.

## Saved results

`serve` and `mcp` save one file per run to `tmp/result_<run_id>_<UTC timestamp>.json` (change it
with `--results-dir` or `DOCSPLIT_RESULTS_DIR`; disable with `--no-save`). `eval` and `compare`
save only with `--save-results`. The HTTP response also carries the file's `record_path`.

```text
{
  "input":    { "packet": {...}, "checklist": {...} },
  "metadata": { "run_id", "pipeline", "spec_digest", "spec", "docsplit_version",
                "started_at", "finished_at", "status", "error",
                "stages": [ per-stage metrics + notes ], "total": {...}, "spans": [...] },
  "output":   { "documents": [...], "unmatched": [...], "violations": [...] }
}
```

A failed save is logged and never fails the run. Failed runs are saved too.

## Layout

```text
src/docsplit/
  core/       contracts: types, Metrics, Context/Tracer/Limits, Stage, LLM/OCR ports, Registry
  stages/     optimize, extract, detect (incl. chunking), validate  — independent of each other
  pipeline/   spec (YAML) → validated Pipeline, conditions, in-process Runner
  harness/    dataset, scoring, evaluate/compare (paired permutation test)
  service.py  SplitService: the one entry point for every client
  clients/    cli.py, api.py (FastAPI), mcp.py (FastMCP)
```

Dependencies only point downwards (`core ← stages ← pipeline ← harness/service ← clients`);
`tests/test_architecture.py` enforces it.

## Writing a plugin

```toml
# in your own package's pyproject.toml
[project.entry-points."docsplit.detectors"]
my_detector = "my_pkg.detectors:MyDetector"
```

Groups: `docsplit.optimizers`, `extractors`, `detectors`, `validators`, `llms`, `ocr_engines`.

## Development

```bash
uv run pytest --cov           # tests (asyncio mode on)
uv run ruff format && uv run ruff check
uv run pyright
uv run bandit -c pyproject.toml -r src
prek install                  # pre-commit hooks (also works with pre-commit)
```

Commits follow [Conventional Commits](https://www.conventionalcommits.org); `release-please` opens
release PRs from them. See [CONTRIBUTING.md](CONTRIBUTING.md) and
[docs/architecture.md](docs/architecture.md).

## License

MIT

# Clients: CLI, HTTP API, MCP

All three call the same `SplitService`, so they behave the same. They contain no pipeline logic.

Run commands **from the repo root**: the CLI reads `.env` and relative paths from the working directory.

## CLI

### Split one PDF

```bash
aws sso login --profile "$AWS_PROFILE"        # only for the real (Bedrock) pipelines
uv run docsplit split examples/packet/packet.pdf \
    --checklist examples/packet/checklist.json \
    --pipeline plugins/docsplit-strands/pipelines/strands_ocr_llm.yaml
```

| Option | Meaning |
|---|---|
| `pdf` | the multi-document PDF |
| `--checklist FILE` | JSON list of `{"id": ..., "name": ...}` (or `{"items": [...]}` to also set `max_pages` / `required`) |
| `--pipeline FILE` | the pipeline YAML |
| `--json` | print the whole `RunResult` as JSON instead of the summary |
| `--results-dir DIR`, `--no-save` | where to save the record, or not to |

Output: the documents with their page ranges, the unmatched pages with the reason, one line per stage (for
`optimize` the bytes before and after, for `extract` how many pages went through OCR, for `detect` model calls and
tokens), the total time and the record path. Exit code 0 if the run succeeded, 1 if it failed, 2 if an input file
was not found.

### Evaluate and compare

```bash
uv run docsplit eval <pipeline.yaml>... --dataset DATASET.json [--save-results] [--results-dir DIR]
uv run docsplit compare A.yaml B.yaml --dataset DATASET.json [--metric precision|recall|iou|exact]
```

See [evals.md](evals.md).

### Serve

```bash
uv run docsplit serve --pipelines DIR [--host 127.0.0.1] [--port 8000] [--results-dir DIR] [--no-save]
uv run docsplit mcp   --pipelines DIR [--results-dir DIR] [--no-save]
```

`--pipelines` is a directory; every `*.yaml` in it becomes a selectable pipeline named after its `name:`. All
pipelines of one server share the same concurrency limits. The first one (alphabetically) is the default.
`serve` needs the `api` extra and `mcp` the `mcp` extra (`uv sync --all-extras` installs both).

## HTTP API

| Method and path | Purpose |
|---|---|
| `GET /healthz` | liveness |
| `GET /v1/pipelines` | name, digest and stages of each pipeline |
| `POST /v1/split` | run a pipeline |

Interactive docs at `/docs`. Request body:

```json
{
  "pipeline": "strands_ocr_llm",
  "packet": {"id": "p1", "uri": "/abs/path/packet.pdf", "page_count": 6, "size_bytes": 610000},
  "checklist": {"items": [{"id": "FORM_A", "name": "Identification form"}]}
}
```

`pipeline` is optional (default pipeline). The response is a `RunResult` ([metrics-and-records.md](metrics-and-records.md))
including `record_path`. An unknown pipeline name returns `404`. **`uri` is a path on the server's disk.** Do not
expose the server to untrusted callers: it would read any file the process can read. Add authentication and
restrict `uri` before a real deployment.

```bash
jq -n --slurpfile c examples/packet/checklist.json \
  '{pipeline: "strands_ocr_llm", checklist: {items: $c[0]},
    packet: {id: "p1", uri: "'"$PWD"'/examples/packet/packet.pdf", page_count: 6}}' \
  | curl -s localhost:8000/v1/split -H 'content-type: application/json' -d @-
```

## MCP

Two tools for an agent: `list_pipelines()` and `split_packet(packet, checklist, pipeline?)`. The returned object is
the `RunResult` without spans. Same trust note as above applies to `packet.uri`.

How to serve several clients with different configurations, or consume from a queue: [deployment.md](deployment.md).

## Environment variables

| Variable | Used for |
|---|---|
| `AWS_PROFILE`, `AWS_REGION` | credentials and region for Bedrock (read by boto3) |
| `DOCSPLIT_MULTIMODAL_MODEL_ID`, `DOCSPLIT_TEXT_MODEL_ID` | model ids the shipped Strands pipelines reference |
| `DOCSPLIT_RESULTS_DIR` | default directory for saved records (default `tmp`) |
| `DOCSPLIT_TRACING`, `DOCSPLIT_TRACING_CONTENT`, `OTEL_*` | tracing and its privacy filter, see [observability.md](observability.md) |
| anything referenced as `${NAME}` in your pipeline YAML | see [pipelines.md](pipelines.md#environment-variables-inside-yaml) |

`.env` is loaded automatically by every CLI command. Real environment variables take precedence.

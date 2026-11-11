# Metrics, results and saved records

## How a stage reports metrics

A stage does **not** write metrics anywhere. It **returns** them, and the pipeline does the rest.

```python
return StageResult(
    update={"page_texts": texts},  # state fields this stage produced
    metrics=Metrics(pages=len(texts)),  # what it measured about itself
    notes={"ocr_pages": [1, 2]},  # free-form facts for humans
)
```

`Metrics` is one shape for every stage (all fields default to 0 and can be added with `+`):

| Field | Unit | Typically set by |
|---|---|---|
| `duration_s` | seconds | **the pipeline** (a stage must not set it) |
| `tokens_in`, `tokens_out`, `tokens_thinking` | tokens | detectors that call a model, from the provider's usage |
| `llm_calls` | count | detectors |
| `retries` | count | detectors, when an answer was invalid and re-asked |
| `cost_usd` | USD | detectors, only if `pricing` is configured |
| `pages` | count | extractors and detectors: pages processed |
| `bytes_in`, `bytes_out` | bytes | optimizers: file size before and after. The Strands multimodal detector uses `bytes_in` for the image bytes sent |
| `models` | list of ids | detectors |

The fields are the same for all stages but their meaning depends on the stage, so compare a field between
pipelines for the *same* stage, not across stages.

Wrapper stages add up what they wrap: `chunked` sums its windows, `ocr_fallback` keeps its base extractor's metrics,
`chain` reports the winning optimizer.

After every stage the pipeline:

1. sets `duration_s` (measured around the stage);
2. adds the metrics to the run total;
3. stores a `StageReport` (name, `use`, skipped, status, metrics, notes);
4. copies the metrics onto the stage's tracing span.

At the end `total.duration_s` is replaced by the **wall-clock time of the whole run**; it is not the sum of the stages
because chunks run in parallel. To add a metric, add a field to `Metrics`: it flows into totals, reports, spans and the
saved JSON automatically.

## The result clients receive: `RunResult`

| Field | Meaning |
|---|---|
| `run_id` | 32-hex unique id of the run |
| `pipeline`, `spec_digest` | which pipeline and which exact configuration |
| `status`, `error` | `ok`, or `failed` with the failing stage and message |
| `result` | the `SplitResult` (documents, unmatched, violations); `null` if no detector produced one |
| `stages` | one `StageReport` per stage, in order |
| `total` | summed `Metrics` |
| `spans` | the trace of the run |
| `started_at`, `finished_at` | UTC ISO 8601 |
| `record_path` | where the saved record is, when a store is configured |

A failing stage stops the run, but you still get this object (with `status: failed`); exceptions do not escape.

## The saved record: `tmp/result_<run_id>_<timestamp>.json`

One JSON file per run, three sections:

```json
{
  "input": {
    "packet": {"id": "...", "uri": "...", "page_count": 6, "size_bytes": 610000, "meta": {}},
    "checklist": {"items": [{"id": "FORM_A", "name": "Identification form"}]}
  },
  "metadata": {
    "run_id": "...", "pipeline": "strands_ocr_llm", "spec_digest": "...",
    "spec": {"name": "...", "steps": [...]},
    "docsplit_version": "0.1.0", "started_at": "...", "finished_at": "...",
    "status": "ok", "error": null,
    "stages": [{"name": "optimize", "use": "chain", "skipped": false, "status": "ok",
                "metrics": {"duration_s": 0.2, "bytes_in": 610000, "bytes_out": 590000, "...": 0},
                "notes": {"status": "ok", "winner": "qpdf",
                          "attempts": [{"use": "pdfcpu", "status": "missing", "size_bytes": null},
                                       {"use": "qpdf", "status": "ok", "size_bytes": 590000}]}}],
    "total": {"duration_s": 5.4, "tokens_in": 1894, "tokens_out": 204, "llm_calls": 1},
    "spans": [{"id": 0, "name": "pipeline", "parent": null, "start": 0.0, "end": 5.4, "attrs": {}, "error": null}]
  },
  "output": {"documents": [], "unmatched": [], "violations": []}
}
```

- **Input** is exactly what the run received, so a record is a reproducible test case.
- **Metadata** holds the pipeline configuration that ran (with environment variables already expanded) and all measurements.
- **Output** is the split.
- The timestamp in the file name is the finish time in UTC (`YYYYMMDDTHHMMSSZ`).
- The file is written atomically (a `.part` file is renamed), so a crash never leaves half a record.
- A record is written for failed runs too. A failure to write it is logged and never fails the run.

Where it is saved: `serve`, `mcp` and `split` save by default; `eval` and `compare` only with `--save-results`.
Directory: `--results-dir`, else `$DOCSPLIT_RESULTS_DIR`, else `./tmp` (ignored by git). Details in [clients.md](clients.md).

Note: `input.packet.meta` is saved as given. If you put page texts there, the record contains them.

## Questions the data answers

| Question | Where to look |
|---|---|
| How much did optimization save? | `stages[optimize].metrics.bytes_in` -> `bytes_out`; `notes.winner`; `notes.attempts[].size_bytes`. `split` prints it. |
| Did a tool fail or get skipped? | `notes.attempts[].status` (`missing`, `grew`, `page_mismatch`...) |
| Which pages were OCR'd? | `stages[extract].notes.ocr_pages` |
| How many model calls, tokens, retries? | `stages[detect].metrics` |
| How long did each step take? | `stages[*].metrics.duration_s`; `total.duration_s` is the wall time |
| Which model answered? | `stages[detect].metrics.models` |
| What config produced this? | `metadata.spec`, `metadata.spec_digest` |

## Tracing backends

Spans go through a `Tracer` port with two methods (`span` and `finished_spans`). The default keeps them in memory and they
end up in `RunResult.spans` and in the saved record. They can also be exported through OpenTelemetry (Langfuse and others),
together with the in-memory ones, with content filtered out by default: see [observability.md](observability.md). The
pipeline adds the stage metrics to the span's attributes just before the span closes, so any adapter can export them.
